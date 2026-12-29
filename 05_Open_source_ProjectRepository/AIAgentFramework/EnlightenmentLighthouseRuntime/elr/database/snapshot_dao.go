package database

import (
	"database/sql"
	"time"
)

// Snapshot 快照元数据记录（与 elr.SnapshotInfo 对齐，Path 为负载目录）
type Snapshot struct {
	ID          string
	ContainerID string
	ParentID    string
	Mode        string
	State       string
	Path        string
	SizeBytes   int64
	CreatedAt   time.Time
	ExpiresAt   time.Time // 零值表示不过期
}

// snapshotSchema 快照表与索引；initDataSchema 与独立初始化共用同一份 DDL
var snapshotSchema = []string{
	`CREATE TABLE IF NOT EXISTS snapshots (
		id TEXT PRIMARY KEY,
		container_id TEXT NOT NULL,
		parent_id TEXT,
		mode TEXT NOT NULL,
		state TEXT NOT NULL,
		path TEXT,
		size_bytes INTEGER DEFAULT 0,
		created_at TIMESTAMP,
		expires_at TIMESTAMP
	)`,

	`CREATE TABLE IF NOT EXISTS snapshot_derived (
		id INTEGER PRIMARY KEY AUTOINCREMENT,
		snapshot_id TEXT NOT NULL,
		container_id TEXT NOT NULL,
		created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
		UNIQUE (snapshot_id, container_id)
	)`,

	`CREATE INDEX IF NOT EXISTS idx_snapshots_container_id ON snapshots(container_id)`,
	`CREATE INDEX IF NOT EXISTS idx_snapshots_expires_at ON snapshots(expires_at)`,
	`CREATE INDEX IF NOT EXISTS idx_snapshots_parent_id ON snapshots(parent_id)`,
	`CREATE INDEX IF NOT EXISTS idx_snapshot_derived_snapshot_id ON snapshot_derived(snapshot_id)`,
}

// EnsureSnapshotSchema 幂等创建快照表与索引
func EnsureSnapshotSchema(db *sql.DB) error {
	for _, stmt := range snapshotSchema {
		if _, err := db.Exec(stmt); err != nil {
			return err
		}
	}
	return nil
}

type SnapshotDAO struct {
	*BaseDAO
}

func NewSnapshotDAO(db *sql.DB) *SnapshotDAO {
	return &SnapshotDAO{BaseDAO: NewBaseDAO(db)}
}

const snapshotColumns = `id, container_id, parent_id, mode, state, path, size_bytes, created_at, expires_at`

func (dao *SnapshotDAO) Create(snapshot *Snapshot) error {
	query := `INSERT INTO snapshots (` + snapshotColumns + `) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)`
	_, err := dao.Exec(query,
		snapshot.ID,
		snapshot.ContainerID,
		nullString(snapshot.ParentID),
		snapshot.Mode,
		snapshot.State,
		nullString(snapshot.Path),
		snapshot.SizeBytes,
		formatTime(snapshot.CreatedAt),
		nullTime(snapshot.ExpiresAt),
	)
	return err
}

func (dao *SnapshotDAO) UpdateState(id, state string, sizeBytes int64) error {
	query := `UPDATE snapshots SET state = ?, size_bytes = ? WHERE id = ?`
	_, err := dao.Exec(query, state, sizeBytes, id)
	return err
}

func (dao *SnapshotDAO) Get(id string) (*Snapshot, error) {
	query := `SELECT ` + snapshotColumns + ` FROM snapshots WHERE id = ?`
	row := dao.QueryRow(query, id)
	snapshot, err := scanSnapshot(row)
	if err != nil {
		if err == sql.ErrNoRows {
			return nil, nil
		}
		return nil, err
	}
	return snapshot, nil
}

// ListByContainer containerID 为空时返回全部快照
func (dao *SnapshotDAO) ListByContainer(containerID string) ([]*Snapshot, error) {
	var (
		rows *sql.Rows
		err  error
	)
	if containerID == "" {
		rows, err = dao.Query(`SELECT ` + snapshotColumns + ` FROM snapshots ORDER BY created_at DESC`)
	} else {
		rows, err = dao.Query(`SELECT `+snapshotColumns+` FROM snapshots WHERE container_id = ? ORDER BY created_at DESC`, containerID)
	}
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var snapshots []*Snapshot
	for rows.Next() {
		snapshot, err := scanSnapshot(rows)
		if err != nil {
			return nil, err
		}
		snapshots = append(snapshots, snapshot)
	}
	return snapshots, rows.Err()
}

// ListExpired 返回已过期（含已标记 expired 但负载未回收）的快照
// 时间比较在 Go 侧完成，避免 SQLite 文本时间的时区偏差
func (dao *SnapshotDAO) ListExpired(now time.Time) ([]*Snapshot, error) {
	rows, err := dao.Query(`SELECT ` + snapshotColumns +
		` FROM snapshots WHERE expires_at IS NOT NULL`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var snapshots []*Snapshot
	for rows.Next() {
		snapshot, err := scanSnapshot(rows)
		if err != nil {
			return nil, err
		}
		if snapshot.ExpiresAt.IsZero() || snapshot.ExpiresAt.After(now) {
			continue
		}
		snapshots = append(snapshots, snapshot)
	}
	return snapshots, rows.Err()
}

func (dao *SnapshotDAO) Delete(id string) error {
	_, err := dao.Exec(`DELETE FROM snapshots WHERE id = ?`, id)
	return err
}

func (dao *SnapshotDAO) AddDerived(snapshotID, containerID string) error {
	query := `INSERT OR IGNORE INTO snapshot_derived (snapshot_id, container_id, created_at) VALUES (?, ?, ?)`
	_, err := dao.Exec(query, snapshotID, containerID, formatTime(time.Now()))
	return err
}

func (dao *SnapshotDAO) ListDerived(snapshotID string) ([]string, error) {
	rows, err := dao.Query(`SELECT container_id FROM snapshot_derived WHERE snapshot_id = ?`, snapshotID)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var containerIDs []string
	for rows.Next() {
		var containerID sql.NullString
		if err := rows.Scan(&containerID); err != nil {
			return nil, err
		}
		containerIDs = append(containerIDs, fromNullString(containerID))
	}
	return containerIDs, rows.Err()
}

func (dao *SnapshotDAO) RemoveDerived(snapshotID, containerID string) error {
	_, err := dao.Exec(`DELETE FROM snapshot_derived WHERE snapshot_id = ? AND container_id = ?`, snapshotID, containerID)
	return err
}

type snapshotScanner interface {
	Scan(dest ...interface{}) error
}

func scanSnapshot(row snapshotScanner) (*Snapshot, error) {
	snapshot := &Snapshot{}
	var (
		parentID, path, createdAt, expiresAt sql.NullString
		sizeBytes                            sql.NullInt64
	)
	err := row.Scan(
		&snapshot.ID,
		&snapshot.ContainerID,
		&parentID,
		&snapshot.Mode,
		&snapshot.State,
		&path,
		&sizeBytes,
		&createdAt,
		&expiresAt,
	)
	if err != nil {
		return nil, err
	}
	snapshot.ParentID = fromNullString(parentID)
	snapshot.Path = fromNullString(path)
	snapshot.SizeBytes = fromNullInt64(sizeBytes)
	snapshot.CreatedAt = parseTime(createdAt.String)
	snapshot.ExpiresAt = fromNullTime(expiresAt)
	return snapshot, nil
}
