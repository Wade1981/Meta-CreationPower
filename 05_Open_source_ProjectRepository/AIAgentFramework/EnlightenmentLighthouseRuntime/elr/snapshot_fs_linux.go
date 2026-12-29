//go:build linux

package elr

import (
	"fmt"
	"os"
	"path/filepath"
	"syscall"

	"golang.org/x/sys/unix"
)

// linuxSnapshotFS Linux 使用 reflink(FICLONE) 克隆目录树
// 文件系统不是 XFS/btrfs 时 modes 为空：直接拒绝创建快照，不静默退化为全量复制
type linuxSnapshotFS struct {
	root string
}

func defaultSnapshotFS(root string) snapshotFS {
	return linuxSnapshotFS{root: root}
}

func (fs linuxSnapshotFS) modes() []SnapshotMode {
	if !linuxReflinkSupported(fs.root) {
		return nil
	}
	return []SnapshotMode{SnapshotModeFull, SnapshotModeFSOnly}
}

func (fs linuxSnapshotFS) cloneTree(src, dst string) error {
	return filepath.Walk(src, func(path string, info os.FileInfo, walkErr error) error {
		if walkErr != nil {
			return walkErr
		}
		rel, err := filepath.Rel(src, path)
		if err != nil {
			return err
		}
		target := filepath.Join(dst, rel)
		switch {
		case info.IsDir():
			return os.MkdirAll(target, info.Mode().Perm())
		case info.Mode()&os.ModeSymlink != 0:
			link, err := os.Readlink(path)
			if err != nil {
				return err
			}
			return os.Symlink(link, target)
		case info.Mode().IsRegular():
			return reflinkFile(path, target, info.Mode().Perm())
		default:
			return fmt.Errorf("snapshot: unsupported file type %s", path)
		}
	})
}

// reflinkFile 用 FICLONE 让目标文件与源文件共享数据块；失败即报错
func reflinkFile(src, dst string, perm os.FileMode) error {
	input, err := os.Open(src)
	if err != nil {
		return err
	}
	defer input.Close()

	output, err := os.OpenFile(dst, os.O_CREATE|os.O_EXCL|os.O_WRONLY, perm)
	if err != nil {
		return err
	}
	if err := unix.IoctlFileClone(int(output.Fd()), int(input.Fd())); err != nil {
		output.Close()
		os.Remove(dst)
		return fmt.Errorf("snapshot: reflink %s: %w", src, err)
	}
	return output.Close()
}

// linuxReflinkSupported 探测数据目录所在文件系统是否为 XFS/btrfs
func linuxReflinkSupported(root string) bool {
	path := root
	if path == "" {
		path = "."
	}
	var st syscall.Statfs_t
	if err := syscall.Statfs(path, &st); err != nil {
		return false
	}
	switch uint64(st.Type) {
	case xfsSuperMagic, btrfsSuperMagic:
		return true
	default:
		return false
	}
}
