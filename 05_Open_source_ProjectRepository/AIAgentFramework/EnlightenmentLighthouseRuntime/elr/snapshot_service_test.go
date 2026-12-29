package elr

import (
	"database/sql"
	"encoding/hex"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
	"time"

	"elr.local/database"

	_ "modernc.org/sqlite"
)

// testSnapshotFS 测试替身：模式可注入，克隆走逐文件复制
type testSnapshotFS struct {
	supported []SnapshotMode
	err       error
}

func (f testSnapshotFS) modes() []SnapshotMode {
	return f.supported
}

func (f testSnapshotFS) cloneTree(src, dst string) error {
	if f.err != nil {
		return f.err
	}
	return copyTree(src, dst)
}

func testFS(modes ...SnapshotMode) func(string) snapshotFS {
	return func(string) snapshotFS { return testSnapshotFS{supported: modes} }
}

type snapshotFixture struct {
	mgr        *snapshotManager
	root       string
	db         *sql.DB
	containers map[string]*Container
	now        time.Time
}

func newSnapshotFixture(t *testing.T, factory func(string) snapshotFS) *snapshotFixture {
	t.Helper()
	root := t.TempDir()
	db, err := sql.Open("sqlite", filepath.Join(root, "elr_data.db"))
	if err != nil {
		t.Fatalf("open sqlite: %v", err)
	}
	t.Cleanup(func() { db.Close() })
	if err := database.EnsureSnapshotSchema(db); err != nil {
		t.Fatalf("ensure snapshot schema: %v", err)
	}

	fixture := &snapshotFixture{
		root:       root,
		db:         db,
		containers: make(map[string]*Container),
		now:        time.Date(2026, 12, 29, 10, 0, 0, 0, time.UTC),
	}
	resolve := func(id string) (*Container, error) {
		container, ok := fixture.containers[id]
		if !ok {
			return nil, errors.New("container not found")
		}
		return container, nil
	}
	fixture.mgr = newSnapshotManager(root, NewDatabaseSnapshotStore(db), resolve, factory(root), func() time.Time {
		return fixture.now
	})
	return fixture
}

func (f *snapshotFixture) addContainer(t *testing.T, id, content string) *Container {
	t.Helper()
	dir := filepath.Join(f.root, "containers", id)
	if err := os.MkdirAll(dir, 0o755); err != nil {
		t.Fatalf("mkdir container: %v", err)
	}
	if err := os.WriteFile(filepath.Join(dir, "data.txt"), []byte(content), 0o644); err != nil {
		t.Fatalf("write data: %v", err)
	}
	config := `{"id":"` + id + `","name":"` + id + `"}`
	if err := os.WriteFile(filepath.Join(dir, "config.json"), []byte(config), 0o644); err != nil {
		t.Fatalf("write config: %v", err)
	}
	container := &Container{ID: id, Dir: dir, RootFSPath: "/srv/rootfs", ReadOnlyFS: false}
	f.containers[id] = container
	return container
}

func readTestFile(t *testing.T, path string) string {
	t.Helper()
	data, err := os.ReadFile(path)
	if err != nil {
		t.Fatalf("read %s: %v", path, err)
	}
	return string(data)
}

// B-1：full 快照回滚后文件恢复，容器 ID 与目录不变
func TestSnapshotFullRollbackRestoresFiles(t *testing.T) {
	fixture := newSnapshotFixture(t, testFS(SnapshotModeFull, SnapshotModeFSOnly))
	container := fixture.addContainer(t, "container-1", "v1")

	info, err := fixture.mgr.CreateSnapshot("container-1", SnapshotOptions{Mode: SnapshotModeFull})
	if err != nil {
		t.Fatalf("create snapshot: %v", err)
	}
	if info.State != snapshotStateReady || info.Mode != SnapshotModeFull {
		t.Fatalf("unexpected info: %+v", info)
	}
	if !strings.HasPrefix(info.ID, snapshotIDPrefix) {
		t.Fatalf("snapshot id %q missing snap- prefix", info.ID)
	}

	if err := os.WriteFile(filepath.Join(container.Dir, "data.txt"), []byte("v2"), 0o644); err != nil {
		t.Fatalf("modify data: %v", err)
	}
	if err := fixture.mgr.RollbackTo(info.ID); err != nil {
		t.Fatalf("rollback: %v", err)
	}
	if got := readTestFile(t, filepath.Join(container.Dir, "data.txt")); got != "v1" {
		t.Fatalf("data.txt = %q, want v1", got)
	}
	// 回滚后容器 ID 与目录不变
	if fixture.containers["container-1"].ID != "container-1" {
		t.Fatal("container id changed after rollback")
	}
	if _, err := os.Stat(filepath.Join(container.Dir, "config.json")); err != nil {
		t.Fatalf("container dir damaged: %v", err)
	}
	// 持久化：重新打开同一 sqlite 文件仍能读到 ready 记录
	reopened, err := sql.Open("sqlite", filepath.Join(fixture.root, "elr_data.db"))
	if err != nil {
		t.Fatalf("reopen sqlite: %v", err)
	}
	defer reopened.Close()
	record, err := database.NewSnapshotDAO(reopened).Get(info.ID)
	if err != nil || record == nil {
		t.Fatalf("read persisted snapshot: %v", err)
	}
	if record.State != snapshotStateReady || record.SizeBytes <= 0 || record.Path == "" {
		t.Fatalf("persisted record: %+v", record)
	}
}

// B-2：fs-only 只能派生新沙箱（冷启动），回滚被明确拒绝
func TestSnapshotFSOnlyDeriveIsColdStart(t *testing.T) {
	fixture := newSnapshotFixture(t, testFS(SnapshotModeFull, SnapshotModeFSOnly))
	fixture.addContainer(t, "container-1", "v1")

	info, err := fixture.mgr.CreateSnapshot("container-1", SnapshotOptions{Mode: SnapshotModeFSOnly})
	if err != nil {
		t.Fatalf("create snapshot: %v", err)
	}

	derivedID, err := fixture.mgr.RestoreSnapshot(info.ID)
	if err != nil {
		t.Fatalf("restore snapshot: %v", err)
	}
	if derivedID == "container-1" || derivedID == "" {
		t.Fatalf("derived id = %q", derivedID)
	}
	derivedDir := filepath.Join(fixture.root, "containers", derivedID)
	if got := readTestFile(t, filepath.Join(derivedDir, "data.txt")); got != "v1" {
		t.Fatalf("derived data = %q", got)
	}
	var config map[string]interface{}
	if err := json.Unmarshal([]byte(readTestFile(t, filepath.Join(derivedDir, "config.json"))), &config); err != nil {
		t.Fatalf("decode derived config: %v", err)
	}
	if config["id"] != derivedID {
		t.Fatalf("derived config id = %v, want %s", config["id"], derivedID)
	}
	if err := fixture.mgr.RollbackTo(info.ID); !errors.Is(err, ErrSnapshotRollbackFSOnly) {
		t.Fatalf("rollback fs-only err = %v", err)
	}
}

// B-3：TTL 过期后不可派生/回滚，已派生的沙箱继续运行
func TestSnapshotExpiryBlocksUseButKeepsDerived(t *testing.T) {
	fixture := newSnapshotFixture(t, testFS(SnapshotModeFull, SnapshotModeFSOnly))
	fixture.addContainer(t, "container-1", "v1")

	info, err := fixture.mgr.CreateSnapshot("container-1", SnapshotOptions{
		Mode:       SnapshotModeFull,
		TTLSeconds: 60,
	})
	if err != nil {
		t.Fatalf("create snapshot: %v", err)
	}
	derivedID, err := fixture.mgr.RestoreSnapshot(info.ID)
	if err != nil {
		t.Fatalf("restore before expiry: %v", err)
	}

	fixture.now = fixture.now.Add(2 * time.Minute)

	if _, err := fixture.mgr.RestoreSnapshot(info.ID); !errors.Is(err, ErrSnapshotExpired) {
		t.Fatalf("restore after expiry err = %v", err)
	}
	if err := fixture.mgr.RollbackTo(info.ID); !errors.Is(err, ErrSnapshotExpired) {
		t.Fatalf("rollback after expiry err = %v", err)
	}
	derivedDir := filepath.Join(fixture.root, "containers", derivedID)
	if got := readTestFile(t, filepath.Join(derivedDir, "data.txt")); got != "v1" {
		t.Fatalf("derived sandbox broken: %q", got)
	}

	reclaimed, err := fixture.mgr.CleanupExpired(fixture.now)
	if err != nil {
		t.Fatalf("cleanup expired: %v", err)
	}
	if len(reclaimed) != 0 {
		t.Fatalf("reclaimed %v, want none while derived sandbox alive", reclaimed)
	}
	if _, err := os.Stat(fixture.mgr.payloadDir(info.ID)); err != nil {
		t.Fatalf("payload removed while derived alive: %v", err)
	}

	// 派生沙箱销毁后，负载才可物理回收
	if err := os.RemoveAll(derivedDir); err != nil {
		t.Fatalf("remove derived: %v", err)
	}
	reclaimed, err = fixture.mgr.CleanupExpired(fixture.now)
	if err != nil {
		t.Fatalf("cleanup expired again: %v", err)
	}
	if len(reclaimed) != 1 || reclaimed[0] != info.ID {
		t.Fatalf("reclaimed = %v, want [%s]", reclaimed, info.ID)
	}
	if _, err := os.Stat(fixture.mgr.payloadDir(info.ID)); !os.IsNotExist(err) {
		t.Fatalf("payload still exists: %v", err)
	}
}

// B-4：源沙箱删除后快照仍可派生
func TestSnapshotSurvivesSourceContainerDeletion(t *testing.T) {
	fixture := newSnapshotFixture(t, testFS(SnapshotModeFull, SnapshotModeFSOnly))
	container := fixture.addContainer(t, "container-1", "v1")

	info, err := fixture.mgr.CreateSnapshot("container-1", SnapshotOptions{Mode: SnapshotModeFSOnly})
	if err != nil {
		t.Fatalf("create snapshot: %v", err)
	}
	if err := os.RemoveAll(container.Dir); err != nil {
		t.Fatalf("remove source container: %v", err)
	}
	delete(fixture.containers, "container-1")

	derivedID, err := fixture.mgr.RestoreSnapshot(info.ID)
	if err != nil {
		t.Fatalf("restore after source deletion: %v", err)
	}
	if got := readTestFile(t, filepath.Join(fixture.root, "containers", derivedID, "data.txt")); got != "v1" {
		t.Fatalf("derived data = %q", got)
	}
}

// B-5：卷挂载与快照时不一致时回滚被拒绝
func TestSnapshotRollbackRejectsMountMismatch(t *testing.T) {
	fixture := newSnapshotFixture(t, testFS(SnapshotModeFull, SnapshotModeFSOnly))
	container := fixture.addContainer(t, "container-1", "v1")

	info, err := fixture.mgr.CreateSnapshot("container-1", SnapshotOptions{Mode: SnapshotModeFull})
	if err != nil {
		t.Fatalf("create snapshot: %v", err)
	}
	container.RootFSPath = "/srv/other-rootfs"

	if err := fixture.mgr.RollbackTo(info.ID); !errors.Is(err, ErrSnapshotMountMismatch) {
		t.Fatalf("rollback err = %v", err)
	}
	if got := readTestFile(t, filepath.Join(container.Dir, "data.txt")); got != "v1" {
		t.Fatalf("container touched by rejected rollback: %q", got)
	}
}

// B-6：snap- 与 tpl- 前缀互不误删
func TestSnapshotPrefixReserved(t *testing.T) {
	fixture := newSnapshotFixture(t, testFS(SnapshotModeFull, SnapshotModeFSOnly))
	fixture.addContainer(t, "container-1", "v1")

	for _, name := range []string{"snap-custom", "tpl-custom"} {
		if _, err := fixture.mgr.CreateSnapshot("container-1", SnapshotOptions{Name: name, Mode: SnapshotModeFSOnly}); !errors.Is(err, ErrSnapshotNameReserved) {
			t.Fatalf("create with name %q err = %v", name, err)
		}
	}
	if err := fixture.mgr.DeleteSnapshot("tpl-template-1"); !errors.Is(err, ErrSnapshotIDReserved) {
		t.Fatalf("delete tpl- err = %v", err)
	}
	if err := fixture.mgr.DeleteSnapshot("snap-unknown"); !errors.Is(err, ErrSnapshotNotFound) {
		t.Fatalf("delete unknown err = %v", err)
	}

	info, err := fixture.mgr.CreateSnapshot("container-1", SnapshotOptions{Mode: SnapshotModeFSOnly})
	if err != nil {
		t.Fatalf("create snapshot: %v", err)
	}
	if err := fixture.mgr.DeleteSnapshot(info.ID); err != nil {
		t.Fatalf("delete snapshot: %v", err)
	}
	snapshots, err := fixture.mgr.ListSnapshots("container-1")
	if err != nil {
		t.Fatalf("list: %v", err)
	}
	if len(snapshots) != 0 {
		t.Fatalf("snapshots after delete = %+v", snapshots)
	}
}

// B-7：平台不支持时报错，且不留下"看似成功"的快照
func TestSnapshotCreateFailureLeavesNoPayload(t *testing.T) {
	unsupported := newSnapshotFixture(t, testFS())
	unsupported.addContainer(t, "container-1", "v1")
	if _, err := unsupported.mgr.CreateSnapshot("container-1", SnapshotOptions{Mode: SnapshotModeFSOnly}); !errors.Is(err, ErrSnapshotModeUnsupported) {
		t.Fatalf("unsupported mode err = %v", err)
	}
	if snapshots, _ := unsupported.mgr.ListSnapshots(""); len(snapshots) != 0 {
		t.Fatalf("unsupported platform created records: %+v", snapshots)
	}

	broken := newSnapshotFixture(t, func(string) snapshotFS {
		return testSnapshotFS{supported: []SnapshotMode{SnapshotModeFull, SnapshotModeFSOnly}, err: errors.New("reflink unsupported")}
	})
	broken.addContainer(t, "container-1", "v1")
	if _, err := broken.mgr.CreateSnapshot("container-1", SnapshotOptions{Mode: SnapshotModeFull}); err == nil {
		t.Fatal("expected clone failure")
	}
	snapshots, err := broken.mgr.ListSnapshots("container-1")
	if err != nil {
		t.Fatalf("list: %v", err)
	}
	if len(snapshots) != 1 || snapshots[0].State != snapshotStateFailed {
		t.Fatalf("snapshots = %+v", snapshots)
	}
	if _, err := os.Stat(broken.mgr.payloadDir(snapshots[0].ID)); !os.IsNotExist(err) {
		t.Fatalf("half-built payload left on disk: %v", err)
	}
}

// B-8：快照指纹写入审计链，并与 meta 文件一致
func TestSnapshotFingerprintAudit(t *testing.T) {
	fixture := newSnapshotFixture(t, testFS(SnapshotModeFull, SnapshotModeFSOnly))
	fixture.addContainer(t, "container-1", "v1")

	info, err := fixture.mgr.CreateSnapshot("container-1", SnapshotOptions{Mode: SnapshotModeFSOnly})
	if err != nil {
		t.Fatalf("create snapshot: %v", err)
	}
	meta, err := readSnapshotMeta(fixture.mgr.metaPath(info.ID))
	if err != nil {
		t.Fatalf("read meta: %v", err)
	}
	if len(meta.Fingerprint) != hex.EncodedLen(32) {
		t.Fatalf("fingerprint = %q", meta.Fingerprint)
	}

	var event *SnapshotAuditEvent
	for _, line := range strings.Split(strings.TrimSpace(readTestFile(t, filepath.Join(fixture.root, snapshotAuditFileName))), "\n") {
		var candidate SnapshotAuditEvent
		if err := json.Unmarshal([]byte(line), &candidate); err != nil {
			t.Fatalf("decode audit: %v", err)
		}
		if candidate.Action == "create" && candidate.SnapshotID == info.ID {
			event = &candidate
		}
	}
	if event == nil {
		t.Fatal("create audit event missing")
	}
	if event.Fingerprint != meta.Fingerprint {
		t.Fatalf("audit fingerprint %q != meta %q", event.Fingerprint, meta.Fingerprint)
	}
}

// Windows 目录级降级：诚实声明只有 fs-only，full 显式报错
func TestDefaultSnapshotFSWindowsDeclaresFSOnly(t *testing.T) {
	if runtime.GOOS != "windows" {
		t.Skip("仅在 Windows 目录级降级实现上断言")
	}
	fs := defaultSnapshotFS(t.TempDir())
	if snapshotFSModes(fs, SnapshotModeFull) {
		t.Fatal("Windows 目录级降级不得声明 full")
	}
	if !snapshotFSModes(fs, SnapshotModeFSOnly) {
		t.Fatal("Windows 应声明 fs-only")
	}

	fixture := newSnapshotFixture(t, defaultSnapshotFS)
	fixture.addContainer(t, "container-1", "v1")
	if _, err := fixture.mgr.CreateSnapshot("container-1", SnapshotOptions{Mode: SnapshotModeFull}); !errors.Is(err, ErrSnapshotModeUnsupported) {
		t.Fatalf("full mode on Windows err = %v", err)
	}
	info, err := fixture.mgr.CreateSnapshot("container-1", SnapshotOptions{Mode: SnapshotModeFSOnly})
	if err != nil {
		t.Fatalf("create fs-only: %v", err)
	}
	derivedID, err := fixture.mgr.RestoreSnapshot(info.ID)
	if err != nil {
		t.Fatalf("derive fs-only: %v", err)
	}
	if got := readTestFile(t, filepath.Join(fixture.root, "containers", derivedID, "data.txt")); got != "v1" {
		t.Fatalf("derived data = %q", got)
	}
}

// 真机平台自检：直接使用 defaultSnapshotFS，按实际文件系统能力走正例或负例
// CI 矩阵（Linux ext4 负例 / Linux btrfs 正例 / macOS APFS 正例）以此输出实测证据
func TestPlatformSnapshotFSRoundTrip(t *testing.T) {
	fixture := newSnapshotFixture(t, defaultSnapshotFS)
	container := fixture.addContainer(t, "container-1", "v1")

	modes := fixture.mgr.fs.modes()
	t.Logf("平台 %s 快照能力: %v", runtime.GOOS, modes)

	if len(modes) == 0 {
		if _, err := fixture.mgr.CreateSnapshot("container-1", SnapshotOptions{Mode: SnapshotModeFull}); !errors.Is(err, ErrSnapshotModeUnsupported) {
			t.Fatalf("无 CoW 文件系统创建快照 err = %v", err)
		}
		if snapshots, err := fixture.mgr.ListSnapshots(""); err != nil || len(snapshots) != 0 {
			t.Fatalf("无 CoW 文件系统产生记录: %+v err=%v", snapshots, err)
		}
		t.Logf("B-7 真机负例通过：无 CoW 直接拒绝，无残留记录与负载")
		return
	}

	if snapshotFSModes(fixture.mgr.fs, SnapshotModeFull) {
		full, err := fixture.mgr.CreateSnapshot("container-1", SnapshotOptions{Mode: SnapshotModeFull})
		if err != nil {
			t.Fatalf("真机 full 快照失败: %v", err)
		}
		if full.State != snapshotStateReady || full.SizeBytes <= 0 {
			t.Fatalf("真机 full 快照元数据异常: %+v", full)
		}
		if err := os.WriteFile(filepath.Join(container.Dir, "data.txt"), []byte("v2"), 0o644); err != nil {
			t.Fatalf("modify data: %v", err)
		}
		if err := fixture.mgr.RollbackTo(full.ID); err != nil {
			t.Fatalf("真机回滚失败: %v", err)
		}
		if got := readTestFile(t, filepath.Join(container.Dir, "data.txt")); got != "v1" {
			t.Fatalf("真机回滚后文件 = %q", got)
		}
		t.Logf("B-1 真机正例通过：full 快照 %s（%d 字节）回滚后文件恢复", full.ID, full.SizeBytes)
	}

	fsOnly, err := fixture.mgr.CreateSnapshot("container-1", SnapshotOptions{Mode: SnapshotModeFSOnly})
	if err != nil {
		t.Fatalf("真机 fs-only 快照失败: %v", err)
	}
	derivedID, err := fixture.mgr.RestoreSnapshot(fsOnly.ID)
	if err != nil {
		t.Fatalf("真机派生失败: %v", err)
	}
	if got := readTestFile(t, filepath.Join(fixture.root, "containers", derivedID, "data.txt")); got != "v1" {
		t.Fatalf("派生沙箱文件 = %q", got)
	}
	if err := fixture.mgr.RollbackTo(fsOnly.ID); !errors.Is(err, ErrSnapshotRollbackFSOnly) {
		t.Fatalf("fs-only 回滚 err = %v", err)
	}
	t.Logf("B-2 真机正例通过：fs-only 快照 %s 派生 %s，回滚被明确拒绝", fsOnly.ID, derivedID)
}
