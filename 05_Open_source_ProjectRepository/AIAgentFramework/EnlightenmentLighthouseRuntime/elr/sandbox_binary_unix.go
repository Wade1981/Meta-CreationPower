//go:build !windows

package elr

// sandboxBinaryName 非 Windows 平台无扩展名后缀。
func sandboxBinaryName() string { return "elr-sandbox" }
