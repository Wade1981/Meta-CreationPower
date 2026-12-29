//go:build !windows

package elr

// jobHandle 在非 Windows 平台没有 Job Object 概念，仅作占位类型以保持签名一致
type jobHandle = uintptr

// windowsVersionString 在非 Windows 平台不会被实际调用（WindowsPlatform 仅在 Windows 实例化）
func windowsVersionString() string {
	return "unsupported"
}
