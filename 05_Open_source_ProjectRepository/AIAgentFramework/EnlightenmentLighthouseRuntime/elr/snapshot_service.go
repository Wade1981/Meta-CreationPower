package elr

import (
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"

	"elr.local/database"

	"github.com/google/uuid"
)

// 快照拒绝原因：区分策略性拒绝与内部故障，调用方按 errors.Is 分支处理
var (
	ErrSnapshotNotFound        = errors.New("snapshot: not found")
	ErrSnapshotExpired         = errors.New("snapshot: expired")
	ErrSnapshotNotReady        = errors.New("snapshot: state is not ready")
	ErrSnapshotModeUnsupported = errors.New("snapshot: mode unsupported on this platform")
	ErrSnapshotRollbackFSOnly  = errors.New("snapshot: fs-only snapshot cannot be rolled back")
	ErrSnapshotMountMismatch   = errors.New("snapshot: volume mount mismatch")
	ErrSnapshotInUse           = errors.New("snapshot: referenced by a live derived sandbox")
	ErrSnapshotNameReserved    = errors.New("snapshot: name must not use snap- or tpl- prefix")
	ErrSnapshotIDReserved      = errors.New("snapshot: tpl- ids are templates, not snapshots")
)

const (
	snapshotIDPrefix       = "snap-"
	snapshotTemplatePrefix = "tpl-"
	snapshotMetaSuffix     = ".snapshot.json"
	snapshotAuditFileName  = "snapshot-audit.jsonl"

	snapshotStateCreating = "creating"
	snapshotStateReady    = "ready"
	snapshotStateFailed   = "failed"
	snapshotStateExpired  = "expired"
)

// SnapshotRecord 快照持久化记录：对外元数据加上内部负载目录
type SnapshotRecord struct {
	SnapshotInfo
	Path string
}

// SnapshotStore 快照元数据存储（生产实现为 sqlite DAO，测试与算力中心端可替换）
type SnapshotStore interface {
	Create(record *SnapshotRecord) error
	UpdateState(id, state string, sizeBytes int64) error
	Get(id string) (*SnapshotRecord, error)
	ListByContainer(containerID string) ([]*SnapshotRecord, error)
	ListExpired(now time.Time) ([]*SnapshotRecord, error)
	Delete(id string) error
	AddDerived(snapshotID, containerID string) error
	ListDerived(snapshotID string) ([]string, error)
	RemoveDerived(snapshotID, containerID string) error
}

// snapshotMeta 快照负载旁路元数据：与 DB 记录互证，供 T3 域回溯与指纹复核
type snapshotMeta struct {
	ID          string       `json:"id"`
	Container   string       `json:"container"`
	Parent      string       `json:"parent,omitempty"`
	Mode        SnapshotMode `json:"mode"`
	Mount       string       `json:"mount"`
	Fingerprint string       `json:"fingerprint"`
	CreatedAt   time.Time    `json:"created_at"`
	ExpiresAt   *time.Time   `json:"expires_at,omitempty"`
}

// SnapshotAuditEvent 快照审计事件（snapshot-audit.jsonl，含指纹供 T3 域回溯）
type SnapshotAuditEvent struct {
	Action      string       `json:"action"`
	SnapshotID  string       `json:"snapshot_id"`
	Container   string       `json:"container"`
	Parent      string       `json:"parent,omitempty"`
	Mode        SnapshotMode `json:"mode"`
	State       string       `json:"state"`
	Fingerprint string       `json:"fingerprint,omitempty"`
	Reason      string       `json:"reason,omitempty"`
	At          time.Time    `json:"at"`
}

type snapshotManager struct {
	root    string
	store   SnapshotStore
	resolve func(string) (*Container, error)
	fs      snapshotFS
	now     func() time.Time
	mu      sync.Mutex
}

// NewSnapshotManager 创建快照管理器
// root 为数据目录（负载存放于 root/snapshots）；resolve 按容器 ID 取容器信息，生产传 Runtime.GetContainer
func NewSnapshotManager(root string, store SnapshotStore, resolve func(string) (*Container, error)) SnapshotManager {
	return newSnapshotManager(root, store, resolve, defaultSnapshotFS(root), time.Now)
}

func newSnapshotManager(root string, store SnapshotStore, resolve func(string) (*Container, error), fs snapshotFS, now func() time.Time) *snapshotManager {
	return &snapshotManager{root: root, store: store, resolve: resolve, fs: fs, now: now}
}

// SnapshotManagerForRuntime 生产接线：数据目录 + sqlite 持久化 + 运行时容器解析
func SnapshotManagerForRuntime(r *Runtime) (SnapshotManager, error) {
	if r == nil || r.Config == nil {
		return nil, errors.New("snapshot: runtime is not ready")
	}
	if r.DBManager == nil || !r.DBManager.IsInitialized() {
		return nil, errors.New("snapshot: database is not initialized")
	}
	return NewSnapshotManager(r.Config.DataDir, NewDatabaseSnapshotStore(r.DBManager.GetDataDB()), r.GetContainer), nil
}

// CreateSnapshot 创建快照：先落 creating 记录，文件操作成功后才置 ready；失败置 failed 并回收半成品
func (m *snapshotManager) CreateSnapshot(containerID string, opts SnapshotOptions) (SnapshotInfo, error) {
	m.mu.Lock()
	defer m.mu.Unlock()

	mode := opts.Mode
	if mode == "" {
		mode = SnapshotModeFSOnly
	}
	if mode != SnapshotModeFull && mode != SnapshotModeFSOnly {
		return SnapshotInfo{}, fmt.Errorf("%w: unknown mode %q", ErrSnapshotModeUnsupported, mode)
	}
	if strings.HasPrefix(opts.Name, snapshotIDPrefix) || strings.HasPrefix(opts.Name, snapshotTemplatePrefix) {
		return SnapshotInfo{}, ErrSnapshotNameReserved
	}
	// 平台能力先行校验：不支持即报错，不产生"看似成功"的快照
	if !snapshotFSModes(m.fs, mode) {
		return SnapshotInfo{}, fmt.Errorf("%w: %s", ErrSnapshotModeUnsupported, mode)
	}

	container, err := m.container(containerID)
	if err != nil {
		return SnapshotInfo{}, err
	}
	if container.Dir == "" {
		return SnapshotInfo{}, fmt.Errorf("snapshot: container %s has no directory", containerID)
	}
	if _, err := os.Stat(container.Dir); err != nil {
		return SnapshotInfo{}, fmt.Errorf("snapshot: container dir %s: %w", container.Dir, err)
	}

	now := m.now()
	info := SnapshotInfo{
		ID:        snapshotIDPrefix + strings.ReplaceAll(uuid.NewString(), "-", ""),
		Container: containerID,
		Mode:      mode,
		CreatedAt: now,
		State:     snapshotStateCreating,
	}
	if opts.TTLSeconds > 0 {
		expiresAt := now.Add(time.Duration(opts.TTLSeconds) * time.Second)
		info.ExpiresAt = &expiresAt
	}
	if err := os.MkdirAll(m.snapshotsDir(), 0o755); err != nil {
		return SnapshotInfo{}, fmt.Errorf("snapshot: prepare dir: %w", err)
	}

	record := &SnapshotRecord{SnapshotInfo: info, Path: m.payloadDir(info.ID)}
	if err := m.store.Create(record); err != nil {
		return SnapshotInfo{}, fmt.Errorf("snapshot: persist creating record: %w", err)
	}

	meta := snapshotMeta{
		ID:        info.ID,
		Container: containerID,
		Mode:      mode,
		Mount:     mountSignature(container),
		CreatedAt: now,
		ExpiresAt: info.ExpiresAt,
	}
	if err := m.fs.cloneTree(container.Dir, record.Path); err != nil {
		m.failCreate(record, meta, err)
		return SnapshotInfo{}, err
	}
	meta.Fingerprint = snapshotFingerprint(meta)
	if err := writeSnapshotMeta(m.metaPath(info.ID), meta); err != nil {
		m.failCreate(record, meta, err)
		return SnapshotInfo{}, err
	}
	size, err := dirSize(record.Path)
	if err != nil {
		m.failCreate(record, meta, err)
		return SnapshotInfo{}, err
	}
	if err := m.store.UpdateState(info.ID, snapshotStateReady, size); err != nil {
		m.failCreate(record, meta, err)
		return SnapshotInfo{}, err
	}

	record.State = snapshotStateReady
	record.SizeBytes = size
	m.audit(SnapshotAuditEvent{
		Action:      "create",
		SnapshotID:  info.ID,
		Container:   containerID,
		Mode:        mode,
		State:       snapshotStateReady,
		Fingerprint: meta.Fingerprint,
		At:          m.now(),
	})
	return record.SnapshotInfo, nil
}

// RestoreSnapshot 从快照派生新沙箱：新目录 + 新容器 ID，进程为全新冷启动
func (m *snapshotManager) RestoreSnapshot(snapshotID string) (string, error) {
	m.mu.Lock()
	defer m.mu.Unlock()

	record, err := m.readySnapshot(snapshotID)
	if err != nil {
		return "", err
	}
	if err := os.MkdirAll(m.containersDir(), 0o755); err != nil {
		return "", fmt.Errorf("snapshot: prepare containers dir: %w", err)
	}

	newID := "c-" + strings.ReplaceAll(uuid.NewString(), "-", "")[:12]
	dir := filepath.Join(m.containersDir(), newID)
	meta, _ := readSnapshotMeta(m.metaPath(snapshotID))
	if err := m.fs.cloneTree(record.Path, dir); err != nil {
		os.RemoveAll(dir)
		m.audit(SnapshotAuditEvent{
			Action: "derive", SnapshotID: snapshotID, Container: newID, Parent: record.Container,
			Mode: record.Mode, State: snapshotStateFailed, Fingerprint: meta.Fingerprint, Reason: err.Error(), At: m.now(),
		})
		return "", err
	}
	if err := rebindContainerConfig(dir, newID); err != nil {
		os.RemoveAll(dir)
		return "", err
	}
	if err := m.store.AddDerived(snapshotID, newID); err != nil {
		os.RemoveAll(dir)
		return "", fmt.Errorf("snapshot: record derived sandbox: %w", err)
	}

	m.audit(SnapshotAuditEvent{
		Action: "derive", SnapshotID: snapshotID, Container: newID, Parent: record.Container,
		Mode: record.Mode, State: snapshotStateReady, Fingerprint: meta.Fingerprint, At: m.now(),
	})
	return newID, nil
}

// RollbackTo 原地回滚：容器 ID 不变，仅 full 快照可用，卷挂载必须与快照时一致
func (m *snapshotManager) RollbackTo(snapshotID string) error {
	m.mu.Lock()
	defer m.mu.Unlock()

	record, err := m.readySnapshot(snapshotID)
	if err != nil {
		return err
	}
	if record.Mode != SnapshotModeFull {
		return fmt.Errorf("%w: %s", ErrSnapshotRollbackFSOnly, snapshotID)
	}

	container, err := m.container(record.Container)
	if err != nil {
		return fmt.Errorf("snapshot: rollback target: %w", err)
	}
	meta, err := readSnapshotMeta(m.metaPath(snapshotID))
	if err != nil {
		return err
	}
	current := mountSignature(container)
	if meta.Mount != current {
		m.audit(SnapshotAuditEvent{
			Action: "rollback", SnapshotID: snapshotID, Container: record.Container, Mode: record.Mode,
			State: record.State, Fingerprint: meta.Fingerprint, Reason: "mount_mismatch", At: m.now(),
		})
		return fmt.Errorf("%w: snapshot=%s current=%s", ErrSnapshotMountMismatch, meta.Mount, current)
	}

	// 先克隆到同卷临时目录，成功后再原子替换，避免克隆失败破坏容器目录
	tmp := filepath.Join(filepath.Dir(container.Dir), "."+snapshotID+".rollback-"+shortSuffix())
	if err := m.fs.cloneTree(record.Path, tmp); err != nil {
		os.RemoveAll(tmp)
		return err
	}
	backup := container.Dir + ".pre-rollback-" + shortSuffix()
	if err := os.Rename(container.Dir, backup); err != nil {
		os.RemoveAll(tmp)
		return fmt.Errorf("snapshot: detach container dir: %w", err)
	}
	if err := os.Rename(tmp, container.Dir); err != nil {
		os.RemoveAll(tmp)
		_ = os.Rename(backup, container.Dir)
		return fmt.Errorf("snapshot: attach rollback dir: %w", err)
	}
	os.RemoveAll(backup)

	m.audit(SnapshotAuditEvent{
		Action: "rollback", SnapshotID: snapshotID, Container: record.Container, Parent: record.Parent,
		Mode: record.Mode, State: record.State, Fingerprint: meta.Fingerprint, At: m.now(),
	})
	return nil
}

// DeleteSnapshot 删除快照：只匹配快照表，tpl- 前缀属模板，直接拒绝
func (m *snapshotManager) DeleteSnapshot(snapshotID string) error {
	m.mu.Lock()
	defer m.mu.Unlock()

	if strings.HasPrefix(snapshotID, snapshotTemplatePrefix) {
		return fmt.Errorf("%w: %s", ErrSnapshotIDReserved, snapshotID)
	}
	record, err := m.store.Get(snapshotID)
	if err != nil {
		return err
	}
	if record == nil {
		return fmt.Errorf("%w: %s", ErrSnapshotNotFound, snapshotID)
	}
	live, err := m.liveDerived(snapshotID)
	if err != nil {
		return err
	}
	if live > 0 {
		return fmt.Errorf("%w: %d sandbox(es)", ErrSnapshotInUse, live)
	}

	meta, _ := readSnapshotMeta(m.metaPath(snapshotID))
	os.RemoveAll(record.Path)
	os.Remove(m.metaPath(snapshotID))
	if err := m.store.Delete(snapshotID); err != nil {
		return err
	}
	m.audit(SnapshotAuditEvent{
		Action: "delete", SnapshotID: snapshotID, Container: record.Container, Parent: record.Parent,
		Mode: record.Mode, State: "deleted", Fingerprint: meta.Fingerprint, At: m.now(),
	})
	return nil
}

// ListSnapshots 列出快照；containerID 为空表示全部。TTL 到期但未回收时按逻辑过期上报
func (m *snapshotManager) ListSnapshots(containerID string) ([]SnapshotInfo, error) {
	records, err := m.store.ListByContainer(containerID)
	if err != nil {
		return nil, err
	}
	now := m.now()
	infos := make([]SnapshotInfo, 0, len(records))
	for _, record := range records {
		info := record.SnapshotInfo
		if info.State == snapshotStateReady && snapshotExpired(info, now) {
			info.State = snapshotStateExpired
		}
		infos = append(infos, info)
	}
	return infos, nil
}

// CleanupExpired 回收过期快照：存在存活派生沙箱时只标记过期，保留负载等待引用释放
func (m *snapshotManager) CleanupExpired(now time.Time) ([]string, error) {
	m.mu.Lock()
	defer m.mu.Unlock()

	records, err := m.store.ListExpired(now)
	if err != nil {
		return nil, err
	}
	var reclaimed []string
	for _, record := range records {
		if _, statErr := os.Stat(record.Path); statErr != nil {
			// 负载已回收，只剩状态标记
			continue
		}
		live, err := m.liveDerived(record.ID)
		if err != nil {
			return reclaimed, err
		}
		meta, _ := readSnapshotMeta(m.metaPath(record.ID))
		if live > 0 {
			if err := m.store.UpdateState(record.ID, snapshotStateExpired, record.SizeBytes); err != nil {
				return reclaimed, err
			}
			m.audit(SnapshotAuditEvent{
				Action: "expire", SnapshotID: record.ID, Container: record.Container, Mode: record.Mode,
				State: snapshotStateExpired, Fingerprint: meta.Fingerprint, Reason: "derived sandboxes alive", At: m.now(),
			})
			continue
		}
		os.RemoveAll(record.Path)
		os.Remove(m.metaPath(record.ID))
		if err := m.store.UpdateState(record.ID, snapshotStateExpired, record.SizeBytes); err != nil {
			return reclaimed, err
		}
		reclaimed = append(reclaimed, record.ID)
		m.audit(SnapshotAuditEvent{
			Action: "expire", SnapshotID: record.ID, Container: record.Container, Mode: record.Mode,
			State: snapshotStateExpired, Fingerprint: meta.Fingerprint, Reason: "reclaimed", At: m.now(),
		})
	}
	return reclaimed, nil
}

// readySnapshot 取可用于派生/回滚的快照：必须 ready 且在有效期内
func (m *snapshotManager) readySnapshot(snapshotID string) (*SnapshotRecord, error) {
	if !strings.HasPrefix(snapshotID, snapshotIDPrefix) {
		return nil, fmt.Errorf("%w: %s", ErrSnapshotNotFound, snapshotID)
	}
	record, err := m.store.Get(snapshotID)
	if err != nil {
		return nil, err
	}
	if record == nil {
		return nil, fmt.Errorf("%w: %s", ErrSnapshotNotFound, snapshotID)
	}
	if record.State != snapshotStateReady {
		return nil, fmt.Errorf("%w: %s", ErrSnapshotNotReady, record.State)
	}
	if snapshotExpired(record.SnapshotInfo, m.now()) {
		return nil, fmt.Errorf("%w: %s", ErrSnapshotExpired, snapshotID)
	}
	if _, err := os.Stat(record.Path); err != nil {
		return nil, fmt.Errorf("snapshot: payload missing: %w", err)
	}
	return record, nil
}

// liveDerived 统计仍存活的派生沙箱；目录已消失的引用顺手释放
func (m *snapshotManager) liveDerived(snapshotID string) (int, error) {
	containerIDs, err := m.store.ListDerived(snapshotID)
	if err != nil {
		return 0, err
	}
	live := 0
	for _, containerID := range containerIDs {
		if _, statErr := os.Stat(filepath.Join(m.containersDir(), containerID)); statErr == nil {
			live++
			continue
		}
		if err := m.store.RemoveDerived(snapshotID, containerID); err != nil {
			return live, err
		}
	}
	return live, nil
}

func (m *snapshotManager) container(containerID string) (*Container, error) {
	if m.resolve == nil {
		return nil, errors.New("snapshot: no container resolver configured")
	}
	container, err := m.resolve(containerID)
	if err != nil {
		return nil, fmt.Errorf("snapshot: container %s: %w", containerID, err)
	}
	if container == nil {
		return nil, fmt.Errorf("snapshot: container %s not found", containerID)
	}
	return container, nil
}

func (m *snapshotManager) failCreate(record *SnapshotRecord, meta snapshotMeta, cause error) {
	os.RemoveAll(record.Path)
	os.Remove(m.metaPath(record.ID))
	_ = m.store.UpdateState(record.ID, snapshotStateFailed, 0)
	m.audit(SnapshotAuditEvent{
		Action: "create", SnapshotID: record.ID, Container: record.Container, Mode: record.Mode,
		State: snapshotStateFailed, Fingerprint: meta.Fingerprint, Reason: cause.Error(), At: m.now(),
	})
}

func (m *snapshotManager) snapshotsDir() string {
	return filepath.Join(m.root, "snapshots")
}

func (m *snapshotManager) payloadDir(id string) string {
	return filepath.Join(m.snapshotsDir(), id)
}

func (m *snapshotManager) metaPath(id string) string {
	return filepath.Join(m.snapshotsDir(), id+snapshotMetaSuffix)
}

func (m *snapshotManager) containersDir() string {
	return filepath.Join(m.root, "containers")
}

// audit 追加审计事件；审计失败不影响快照事务本身
func (m *snapshotManager) audit(event SnapshotAuditEvent) {
	if m.root == "" {
		return
	}
	data, err := json.Marshal(event)
	if err != nil {
		return
	}
	file, err := os.OpenFile(filepath.Join(m.root, snapshotAuditFileName), os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o600)
	if err != nil {
		return
	}
	defer file.Close()
	_, _ = file.Write(append(data, '\n'))
}

// mountSignature 卷挂载特征：回滚前必须与快照时一致
func mountSignature(c *Container) string {
	return fmt.Sprintf("rootfs=%s;readonly=%t;isolation=%t", c.RootFSPath, c.ReadOnlyFS, c.FileSystemIsolation)
}

// snapshotFingerprint 快照指纹：写入审计链供 T3 域回溯
func snapshotFingerprint(meta snapshotMeta) string {
	sum := sha256.Sum256([]byte(strings.Join([]string{
		meta.ID,
		meta.Container,
		meta.Parent,
		string(meta.Mode),
		meta.Mount,
		meta.CreatedAt.UTC().Format(time.RFC3339Nano),
	}, "|")))
	return hex.EncodeToString(sum[:])
}

func snapshotExpired(info SnapshotInfo, now time.Time) bool {
	return info.ExpiresAt != nil && !now.Before(*info.ExpiresAt)
}

func shortSuffix() string {
	return strings.ReplaceAll(uuid.NewString(), "-", "")[:8]
}

func writeSnapshotMeta(path string, meta snapshotMeta) error {
	data, err := json.MarshalIndent(meta, "", "  ")
	if err != nil {
		return fmt.Errorf("snapshot: encode meta: %w", err)
	}
	return os.WriteFile(path, data, 0o600)
}

func readSnapshotMeta(path string) (snapshotMeta, error) {
	var meta snapshotMeta
	data, err := os.ReadFile(path)
	if err != nil {
		return meta, fmt.Errorf("snapshot: read meta: %w", err)
	}
	if err := json.Unmarshal(data, &meta); err != nil {
		return meta, fmt.Errorf("snapshot: decode meta: %w", err)
	}
	return meta, nil
}

// rebindContainerConfig 把克隆出的 config.json 中的容器 ID 改写为派生沙箱 ID
func rebindContainerConfig(containerDir, newID string) error {
	path := filepath.Join(containerDir, "config.json")
	data, err := os.ReadFile(path)
	if err != nil {
		if os.IsNotExist(err) {
			return nil
		}
		return err
	}
	var config map[string]interface{}
	if err := json.Unmarshal(data, &config); err != nil {
		return fmt.Errorf("snapshot: decode derived container config: %w", err)
	}
	config["id"] = newID
	updated, err := json.MarshalIndent(config, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(path, updated, 0o644)
}

// databaseSnapshotStore 用 sqlite DAO 实现 SnapshotStore
type databaseSnapshotStore struct {
	dao *database.SnapshotDAO
}

// NewDatabaseSnapshotStore 基于 sqlite 数据连接构造快照存储
func NewDatabaseSnapshotStore(db *sql.DB) SnapshotStore {
	return &databaseSnapshotStore{dao: database.NewSnapshotDAO(db)}
}

func (s *databaseSnapshotStore) Create(record *SnapshotRecord) error {
	return s.dao.Create(&database.Snapshot{
		ID:          record.ID,
		ContainerID: record.Container,
		ParentID:    record.Parent,
		Mode:        string(record.Mode),
		State:       record.State,
		Path:        record.Path,
		SizeBytes:   record.SizeBytes,
		CreatedAt:   record.CreatedAt,
		ExpiresAt:   derefTime(record.ExpiresAt),
	})
}

func (s *databaseSnapshotStore) UpdateState(id, state string, sizeBytes int64) error {
	return s.dao.UpdateState(id, state, sizeBytes)
}

func (s *databaseSnapshotStore) Get(id string) (*SnapshotRecord, error) {
	snapshot, err := s.dao.Get(id)
	if err != nil || snapshot == nil {
		return nil, err
	}
	return fromDatabaseSnapshot(snapshot), nil
}

func (s *databaseSnapshotStore) ListByContainer(containerID string) ([]*SnapshotRecord, error) {
	snapshots, err := s.dao.ListByContainer(containerID)
	if err != nil {
		return nil, err
	}
	records := make([]*SnapshotRecord, 0, len(snapshots))
	for _, snapshot := range snapshots {
		records = append(records, fromDatabaseSnapshot(snapshot))
	}
	return records, nil
}

func (s *databaseSnapshotStore) ListExpired(now time.Time) ([]*SnapshotRecord, error) {
	snapshots, err := s.dao.ListExpired(now)
	if err != nil {
		return nil, err
	}
	records := make([]*SnapshotRecord, 0, len(snapshots))
	for _, snapshot := range snapshots {
		records = append(records, fromDatabaseSnapshot(snapshot))
	}
	return records, nil
}

func (s *databaseSnapshotStore) Delete(id string) error {
	return s.dao.Delete(id)
}

func (s *databaseSnapshotStore) AddDerived(snapshotID, containerID string) error {
	return s.dao.AddDerived(snapshotID, containerID)
}

func (s *databaseSnapshotStore) ListDerived(snapshotID string) ([]string, error) {
	return s.dao.ListDerived(snapshotID)
}

func (s *databaseSnapshotStore) RemoveDerived(snapshotID, containerID string) error {
	return s.dao.RemoveDerived(snapshotID, containerID)
}

func fromDatabaseSnapshot(snapshot *database.Snapshot) *SnapshotRecord {
	record := &SnapshotRecord{
		SnapshotInfo: SnapshotInfo{
			ID:        snapshot.ID,
			Parent:    snapshot.ParentID,
			Container: snapshot.ContainerID,
			Mode:      SnapshotMode(snapshot.Mode),
			CreatedAt: snapshot.CreatedAt,
			SizeBytes: snapshot.SizeBytes,
			State:     snapshot.State,
		},
		Path: snapshot.Path,
	}
	if !snapshot.ExpiresAt.IsZero() {
		expiresAt := snapshot.ExpiresAt
		record.ExpiresAt = &expiresAt
	}
	return record
}

func derefTime(t *time.Time) time.Time {
	if t == nil {
		return time.Time{}
	}
	return *t
}
