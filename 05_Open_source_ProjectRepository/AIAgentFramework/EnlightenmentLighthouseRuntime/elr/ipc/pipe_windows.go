//go:build windows

// Package ipc - Windows 命名管道实现
// Windows 平台使用命名管道 (Named Pipes) 进行 IPC 通信
package ipc

import (
	"fmt"
	"net"
	"time"

	"gopkg.in/natefinch/npipe.v2"
)

// windowsPipeListener 是 Windows 上的管道监听器
type windowsPipeListener struct {
	listener net.Listener
	pipeName string // 原始管道名如 "elr-sandbox-xxx"
	fullName string // 完整路径如 "\\.\pipe\elr\sandbox\xxx"
}

// Accept 接受新的连接
func (l *windowsPipeListener) Accept() (net.Conn, error) {
	return l.listener.Accept()
}

// Close 关闭监听器
func (l *windowsPipeListener) Close() error {
	return l.listener.Close()
}

// Addr 返回监听器地址
func (l *windowsPipeListener) Addr() net.Addr {
	return l.listener.Addr()
}

// PipeName 返回原始管道名
func (l *windowsPipeListener) PipeName() string {
	return l.pipeName
}

// newPlatformListener 创建 Windows 命名管道监听器
func newPlatformListener(pipeName string, dataDir string) (PipeListener, error) {
	fullName := toWindowsPipePath(pipeName)

	listener, err := npipe.Listen(fullName)
	if err != nil {
		return nil, fmt.Errorf("failed to create named pipe listener %s: %v", fullName, err)
	}

	return &windowsPipeListener{
		listener: listener,
		pipeName: pipeName,
		fullName: fullName,
	}, nil
}

// toWindowsPipePath 将管道名转换为 Windows 命名管道完整路径
// 输入: "elr-sandbox-{containerID}"
// 输出: "\\.\pipe\elr\sandbox\{containerID}"
func toWindowsPipePath(pipeName string) string {
	// 从 "elr-sandbox-xxx" 提取 containerID
	// 直接用管道名构建路径
	return fmt.Sprintf(`\\.\pipe\%s`, pipeName)
}

// windowsPipeDialer 是 Windows 上的管道拨号器
type windowsPipeDialer struct {
	fullName string
	pipeName string
}

// Dial 连接到命名管道
func (d *windowsPipeDialer) Dial(timeout time.Duration) (net.Conn, error) {
	return npipe.DialTimeout(d.fullName, timeout)
}

// newPlatformDialer 创建 Windows 命名管道拨号器
func newPlatformDialer(pipeName string, dataDir string) PipeDialer {
	fullName := toWindowsPipePath(pipeName)
	return &windowsPipeDialer{
		fullName: fullName,
		pipeName: pipeName,
	}
}
