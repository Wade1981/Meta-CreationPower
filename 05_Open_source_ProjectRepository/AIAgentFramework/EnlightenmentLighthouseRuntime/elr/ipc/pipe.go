// Package ipc provides cross-platform IPC communication.
// This file defines the platform-agnostic interface.
// Platform-specific implementations are in pipe_windows.go and pipe_unix.go.
package ipc

import (
	"net"
	"time"
)

// PipeListener 是跨平台的管道监听器接口
// 具体实现由平台决定:
//   - Windows: 命名管道 (\\.\pipe\...)
//   - Unix/Linux/macOS: Unix Domain Socket
type PipeListener interface {
	net.Listener
	// PipeName 返回管道的地址标识
	PipeName() string
}

// PipeDialer 是跨平台的管道拨号接口（客户端连接）
type PipeDialer interface {
	Dial(timeout time.Duration) (net.Conn, error)
}

// NewPipeListener 创建一个管道监听器（服务端）
// Windows: pipeName 格式为 "elr-sandbox-{containerID}"，会被转换为 \\.\pipe\elr\sandbox\{containerID}
// Unix: pipeName 会被转换为 socket 文件路径 {dataDir}/sandbox_manager/{containerID}.sock
func NewPipeListener(pipeName string, dataDir string) (PipeListener, error) {
	return newPlatformListener(pipeName, dataDir)
}

// NewPipeDialer 创建一个管道拨号器（客户端）
// pipeName 与 NewPipeListener 使用相同的逻辑
func NewPipeDialer(pipeName string, dataDir string) PipeDialer {
	return newPlatformDialer(pipeName, dataDir)
}

// BuildPipeName 根据容器ID生成管道名称
// 返回值会被传递给 NewPipeListener / NewPipeDialer
func BuildPipeName(containerID string) string {
	return "elr-sandbox-" + containerID
}
