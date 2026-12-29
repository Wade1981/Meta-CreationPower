//go:build windows

package elr

// windowsSnapshotFS Windows 目录级降级实现：无 CoW 原语，按全量复制落地（能力声明 partial）
// 只声明 fs-only：无法捕获进程状态，full 显式报错而不是冒充完整快照
type windowsSnapshotFS struct{}

func defaultSnapshotFS(string) snapshotFS {
	return windowsSnapshotFS{}
}

func (windowsSnapshotFS) modes() []SnapshotMode {
	return []SnapshotMode{SnapshotModeFSOnly}
}

func (windowsSnapshotFS) cloneTree(src, dst string) error {
	return copyTree(src, dst)
}
