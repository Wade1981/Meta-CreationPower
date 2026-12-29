//go:build windows

package main

import (
	"os/exec"
	"syscall"
)

// setDetachedProcAttr 以后台分离进程组方式启动子进程（Windows）
func setDetachedProcAttr(cmd *exec.Cmd) {
	cmd.SysProcAttr = &syscall.SysProcAttr{
		HideWindow:    true,
		CreationFlags: 0x08000000, // CREATE_NEW_PROCESS_GROUP
	}
}

// setNewProcessGroupProcAttr 将子进程放入新进程组（Windows）
func setNewProcessGroupProcAttr(cmd *exec.Cmd) {
	cmd.SysProcAttr = &syscall.SysProcAttr{
		CreationFlags: syscall.CREATE_NEW_PROCESS_GROUP,
	}
}
