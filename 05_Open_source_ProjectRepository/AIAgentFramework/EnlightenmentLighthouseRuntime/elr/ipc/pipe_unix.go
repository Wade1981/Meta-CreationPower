//go:build !windows

// Package ipc - Unix/Linux/macOS 平台实现
// 使用 Unix Domain Socket 进行 IPC 通信
package ipc

import (
	"fmt"
	"net"
	"os"
	"path/filepath"
	"time"
)

// unixPipeListener 是 Unix 平台上的管道监听器
type unixPipeListener struct {
	listener   net.Listener
	socketPath string
	pipeName   string
}

// Accept 接受新的连接
func (l *unixPipeListener) Accept() (net.Conn, error) {
	return l.listener.Accept()
}

// Close 关闭监听器并清理 socket 文件
func (l *unixPipeListener) Close() error {
	err := l.listener.Close()
	// 清理 socket 文件
	if l.socketPath != "" {
		os.Remove(l.socketPath)
	}
	return err
}

// Addr 返回监听器地址
func (l *unixPipeListener) Addr() net.Addr {
	return l.listener.Addr()
}

// PipeName 返回原始管道名
func (l *unixPipeListener) PipeName() string {
	return l.pipeName
}

// newPlatformListener 创建 Unix Domain Socket 监听器
func newPlatformListener(pipeName string, dataDir string) (PipeListener, error) {
	socketPath := toUnixSocketPath(pipeName, dataDir)

	// 确保目录存在
	dir := filepath.Dir(socketPath)
	if err := os.MkdirAll(dir, 0750); err != nil {
		return nil, fmt.Errorf("failed to create socket directory %s: %v", dir, err)
	}

	// 如果 socket 文件已存在，删除它
	if _, err := os.Stat(socketPath); err == nil {
		if err := os.Remove(socketPath); err != nil {
			return nil, fmt.Errorf("failed to remove existing socket %s: %v", socketPath, err)
		}
	}

	listener, err := net.Listen("unix", socketPath)
	if err != nil {
		return nil, fmt.Errorf("failed to create unix socket listener %s: %v", socketPath, err)
	}

	// 设置 socket 权限 (仅允许 owner 访问)
	os.Chmod(socketPath, 0600)

	return &unixPipeListener{
		listener:   listener,
		socketPath: socketPath,
		pipeName:   pipeName,
	}, nil
}

// toUnixSocketPath 将管道名转换为 Unix socket 文件路径
func toUnixSocketPath(pipeName, dataDir string) string {
	if dataDir == "" {
		dataDir = "/tmp"
	}
	// 把 "elr-sandbox-xxx" 变成 "elr-sandbox-xxx.sock"
	return filepath.Join(dataDir, pipeName+".sock")
}

// unixPipeDialer 是 Unix 平台上的管道拨号器
type unixPipeDialer struct {
	socketPath string
}

// Dial 连接到 Unix Socket（支持超时）
func (d *unixPipeDialer) Dial(timeout time.Duration) (net.Conn, error) {
	addr, err := net.ResolveUnixAddr("unix", d.socketPath)
	if err != nil {
		return nil, fmt.Errorf("failed to resolve unix address: %v", err)
	}
	if timeout > 0 {
		return net.DialUnix("unix", nil, addr) // Unix socket 连接本身很快，timeout 由上层 Send 控制
	}
	return net.DialUnix("unix", nil, addr)
}

// newPlatformDialer 创建 Unix Socket 拨号器
func newPlatformDialer(pipeName string, dataDir string) PipeDialer {
	socketPath := toUnixSocketPath(pipeName, dataDir)
	return &unixPipeDialer{
		socketPath: socketPath,
	}
}
