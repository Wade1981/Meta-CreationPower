//go:build darwin

package elr

import (
	"fmt"
	"syscall"

	"golang.org/x/sys/unix"
)

// darwinSnapshotFS macOS 使用 APFS clonefile 克隆目录树
// 数据目录不在 APFS 卷上时 modes 为空：直接拒绝创建快照，不退化为全量复制
type darwinSnapshotFS struct {
	root string
}

func defaultSnapshotFS(root string) snapshotFS {
	return darwinSnapshotFS{root: root}
}

func (fs darwinSnapshotFS) modes() []SnapshotMode {
	if !darwinAPFS(fs.root) {
		return nil
	}
	return []SnapshotMode{SnapshotModeFull, SnapshotModeFSOnly}
}

func (fs darwinSnapshotFS) cloneTree(src, dst string) error {
	if err := unix.Clonefile(src, dst, 0); err != nil {
		return fmt.Errorf("snapshot: clonefile %s: %w", src, err)
	}
	return nil
}

// darwinAPFS 探测数据目录所在卷是否为 APFS
func darwinAPFS(root string) bool {
	path := root
	if path == "" {
		path = "."
	}
	var st syscall.Statfs_t
	if err := syscall.Statfs(path, &st); err != nil {
		return false
	}
	return fstypeName(st.Fstypename[:]) == "apfs"
}
