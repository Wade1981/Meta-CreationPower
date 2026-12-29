//go:build windows

package elr

import (
	"fmt"
	"syscall"
	"unsafe"
)

// jobHandle 是 Windows Job Object 的句柄类型
type jobHandle = syscall.Handle

// windowsVersionString 通过 kernel32 GetVersionExW 获取 Windows 版本号
func windowsVersionString() string {
	var versionInfo struct {
		OSVersionInfoSize uint32
		MajorVersion      uint32
		MinorVersion      uint32
		BuildNumber       uint32
		PlatformID        uint32
		CSDVersion        [128]uint16
	}

	versionInfo.OSVersionInfoSize = uint32(unsafe.Sizeof(versionInfo))
	syscall.Syscall(syscall.NewLazyDLL("kernel32.dll").NewProc("GetVersionExW").Addr(), 1, uintptr(unsafe.Pointer(&versionInfo)), 0, 0)

	return fmt.Sprintf("%d.%d.%d", versionInfo.MajorVersion, versionInfo.MinorVersion, versionInfo.BuildNumber)
}
