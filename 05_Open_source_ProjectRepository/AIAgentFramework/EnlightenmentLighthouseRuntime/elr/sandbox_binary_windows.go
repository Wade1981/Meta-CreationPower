//go:build windows

package elr

// sandboxBinaryName Windows 下使用 .exe 后缀。
func sandboxBinaryName() string { return "elr-sandbox.exe" }
