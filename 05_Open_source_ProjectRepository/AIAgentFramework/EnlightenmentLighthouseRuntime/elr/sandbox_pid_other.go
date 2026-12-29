//go:build !linux

package elr

// writeSandboxPid 非 Linux 平台无需记录 cgroup 依据。
func writeSandboxPid(containerDir string, pid int) error { return nil }

// readSandboxCgroup 非 Linux 平台不使用 cgroup 选择器。
func readSandboxCgroup(containerDir string) string { return "" }
