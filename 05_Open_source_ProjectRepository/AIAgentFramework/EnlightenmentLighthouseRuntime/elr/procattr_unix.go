//go:build !windows

package elr

import (
	"os/exec"
	"syscall"
)

// setDetachedProcAttr 以独立进程组方式启动子进程（Unix）
func setDetachedProcAttr(cmd *exec.Cmd) {
	cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
}
