//go:build !windows

package main

import (
	"os/exec"
	"syscall"
)

// setDetachedProcAttr 以独立进程组方式启动子进程（Unix）
func setDetachedProcAttr(cmd *exec.Cmd) {
	cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
}

// setNewProcessGroupProcAttr 将子进程放入新进程组（Unix）
func setNewProcessGroupProcAttr(cmd *exec.Cmd) {
	cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
}
