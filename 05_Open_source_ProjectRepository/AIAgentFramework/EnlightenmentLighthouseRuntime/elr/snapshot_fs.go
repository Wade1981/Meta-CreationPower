package elr

import (
	"fmt"
	"io"
	"os"
	"path/filepath"
)

// snapshotFS 平台快照原语：模式声明与目录树克隆
// 约定：平台不具备 CoW 能力时 modes 返回空，由调用方直接拒绝，绝不静默退化为全量复制
type snapshotFS interface {
	// modes 返回平台实际支持的模式（诚实披露，不得把降级能力标为 full）
	modes() []SnapshotMode
	// cloneTree 将 src 目录完整克隆到 dst（dst 必须不存在）
	cloneTree(src, dst string) error
}

// snapshotFSModes 判断平台是否声明支持某模式
func snapshotFSModes(fs snapshotFS, mode SnapshotMode) bool {
	for _, supported := range fs.modes() {
		if supported == mode {
			return true
		}
	}
	return false
}

// copyTree 逐文件复制目录树；无 CoW 平台的降级实现，同时作为测试替身
func copyTree(src, dst string) error {
	srcInfo, err := os.Stat(src)
	if err != nil {
		return fmt.Errorf("snapshot: stat %s: %w", src, err)
	}
	if !srcInfo.IsDir() {
		return fmt.Errorf("snapshot: %s is not a directory", src)
	}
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
			return copyRegularFile(path, target, info.Mode().Perm())
		default:
			return fmt.Errorf("snapshot: unsupported file type %s", path)
		}
	})
}

func copyRegularFile(src, dst string, perm os.FileMode) error {
	input, err := os.Open(src)
	if err != nil {
		return err
	}
	defer input.Close()

	output, err := os.OpenFile(dst, os.O_CREATE|os.O_EXCL|os.O_WRONLY, perm)
	if err != nil {
		return err
	}
	if _, err := io.Copy(output, input); err != nil {
		output.Close()
		return err
	}
	return output.Close()
}

// dirSize 统计目录负载字节数（写入快照元数据）
func dirSize(root string) (int64, error) {
	var total int64
	err := filepath.Walk(root, func(_ string, info os.FileInfo, walkErr error) error {
		if walkErr != nil {
			return walkErr
		}
		if info.Mode().IsRegular() {
			total += info.Size()
		}
		return nil
	})
	return total, err
}
