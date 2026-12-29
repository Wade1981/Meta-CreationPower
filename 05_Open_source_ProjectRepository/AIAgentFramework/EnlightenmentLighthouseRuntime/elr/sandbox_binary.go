package elr

import (
	"fmt"
	"io"
	"os"
	"path/filepath"
)

// SandboxExecutablePath 返回容器专属沙箱二进制的路径（供出网门控按路径封堵）。
func SandboxExecutablePath(containerDir string) string {
	return filepath.Join(containerDir, "bin", sandboxBinaryName())
}

// ensureSandboxExecutable 确保容器目录下存在独立的沙箱二进制副本并返回其路径。
// 独立副本让平台层可以“只封堵该路径”，避免影响宿主运行时本身。
func ensureSandboxExecutable(containerDir string) (string, error) {
	destination := SandboxExecutablePath(containerDir)
	source, err := os.Executable()
	if err != nil {
		return "", fmt.Errorf("failed to get executable path: %v", err)
	}
	if samePath(source, destination) {
		return destination, nil
	}
	if err = os.MkdirAll(filepath.Dir(destination), 0o755); err != nil {
		return "", fmt.Errorf("failed to create sandbox bin directory: %v", err)
	}

	sourceInfo, err := os.Stat(source)
	if err != nil {
		return "", fmt.Errorf("failed to stat host executable: %v", err)
	}
	if info, statErr := os.Stat(destination); statErr == nil && info.Size() == sourceInfo.Size() {
		return destination, nil
	}

	if err = copyFile(source, destination); err != nil {
		return "", err
	}
	return destination, nil
}

func samePath(a, b string) bool {
	absA, errA := filepath.Abs(a)
	absB, errB := filepath.Abs(b)
	if errA != nil || errB != nil {
		return false
	}
	return filepath.Clean(absA) == filepath.Clean(absB)
}

func copyFile(source, destination string) error {
	input, err := os.Open(source)
	if err != nil {
		return fmt.Errorf("failed to open host executable: %v", err)
	}
	defer input.Close()

	temp, err := os.CreateTemp(filepath.Dir(destination), ".elr-sandbox-*")
	if err != nil {
		return fmt.Errorf("failed to create sandbox executable: %v", err)
	}
	tempPath := temp.Name()
	if _, err = io.Copy(temp, input); err != nil {
		temp.Close()
		os.Remove(tempPath)
		return fmt.Errorf("failed to copy sandbox executable: %v", err)
	}
	if err = temp.Close(); err != nil {
		os.Remove(tempPath)
		return fmt.Errorf("failed to close sandbox executable: %v", err)
	}
	if err = os.Chmod(tempPath, 0o755); err != nil {
		os.Remove(tempPath)
		return fmt.Errorf("failed to set sandbox executable mode: %v", err)
	}
	if err = os.Rename(tempPath, destination); err != nil {
		os.Remove(tempPath)
		return fmt.Errorf("failed to install sandbox executable: %v", err)
	}
	return nil
}
