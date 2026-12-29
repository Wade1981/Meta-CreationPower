//go:build linux

package elr

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

// sandboxPidFileName 沙箱管理器 PID 文件名（Linux 出网门控按 cgroup 选择）。
const sandboxPidFileName = "sandbox.pid"

// writeSandboxPid 记录沙箱管理器 PID。
func writeSandboxPid(containerDir string, pid int) error {
	return os.WriteFile(filepath.Join(containerDir, sandboxPidFileName), []byte(fmt.Sprint(pid)), 0o600)
}

// readSandboxCgroup 读取沙箱管理器的 cgroup v2 路径；不可用时返回空。
func readSandboxCgroup(containerDir string) string {
	data, err := os.ReadFile(filepath.Join(containerDir, sandboxPidFileName))
	if err != nil {
		return ""
	}
	pid := strings.TrimSpace(string(data))
	if pid == "" {
		return ""
	}
	cgroup, err := os.ReadFile(filepath.Join("/proc", pid, "cgroup"))
	if err != nil {
		return ""
	}
	for _, line := range strings.Split(string(cgroup), "\n") {
		// cgroup v2 单行格式：0::/path
		if strings.HasPrefix(line, "0::") {
			return strings.TrimPrefix(line, "0::")
		}
	}
	return ""
}
