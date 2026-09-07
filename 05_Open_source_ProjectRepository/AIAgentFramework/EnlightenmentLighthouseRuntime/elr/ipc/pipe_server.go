// Package ipc - 管道服务器实现
// 提供请求路由、并发处理、超时控制等功能
package ipc

import (
	"encoding/json"
	"fmt"
	"io"
	"net"
	"sync"
	"time"
)

// RequestHandler 处理 IPC 请求的函数类型
type RequestHandler func(req *IPCRequest) *IPCResponse

// PipeServer 管道服务器
type PipeServer struct {
	listener   PipeListener
	handlers   map[string]RequestHandler
	handlerMu  sync.RWMutex
	stopCh     chan struct{}
	wg         sync.WaitGroup
	running    bool
	runningMu  sync.Mutex
	dataDir    string
}

// NewPipeServer 创建新的管道服务器
func NewPipeServer(pipeName string, dataDir string) (*PipeServer, error) {
	listener, err := NewPipeListener(pipeName, dataDir)
	if err != nil {
		return nil, err
	}

	return &PipeServer{
		listener: listener,
		handlers: make(map[string]RequestHandler),
		stopCh:   make(chan struct{}),
		dataDir:  dataDir,
	}, nil
}

// RegisterHandler 注册请求处理器
func (s *PipeServer) RegisterHandler(requestType string, handler RequestHandler) {
	s.handlerMu.Lock()
	defer s.handlerMu.Unlock()
	s.handlers[requestType] = handler
}

// UnregisterHandler 注销请求处理器
func (s *PipeServer) UnregisterHandler(requestType string) {
	s.handlerMu.Lock()
	defer s.handlerMu.Unlock()
	delete(s.handlers, requestType)
}

// Start 启动服务器
func (s *PipeServer) Start() error {
	s.runningMu.Lock()
	if s.running {
		s.runningMu.Unlock()
		return fmt.Errorf("server already running")
	}
	s.running = true
	s.runningMu.Unlock()

	// 设置监听超时，让 accept 可以被 stopCh 中断
	if tcpListener, ok := s.listener.(interface{ SetDeadline(time.Time) error }); ok {
		_ = tcpListener.SetDeadline(time.Now().Add(1 * time.Second))
	}

	s.wg.Add(1)
	go s.acceptLoop()

	return nil
}

// Stop 停止服务器
func (s *PipeServer) Stop() error {
	s.runningMu.Lock()
	if !s.running {
		s.runningMu.Unlock()
		return nil
	}
	s.running = false
	s.runningMu.Unlock()

	close(s.stopCh)
	s.listener.Close()
	s.wg.Wait()

	return nil
}

// IsRunning 检查服务器是否在运行
func (s *PipeServer) IsRunning() bool {
	s.runningMu.Lock()
	defer s.runningMu.Unlock()
	return s.running
}

// acceptLoop 接受连接循环
func (s *PipeServer) acceptLoop() {
	defer s.wg.Done()

	for {
		select {
		case <-s.stopCh:
			return
		default:
			// 设置 deadline 以便能被 stopCh 周期性检查
			if tcpListener, ok := s.listener.(interface{ SetDeadline(time.Time) error }); ok {
				_ = tcpListener.SetDeadline(time.Now().Add(500 * time.Millisecond))
			}

			conn, err := s.listener.Accept()
			if err != nil {
				// 检查是否是超时错误，是的话继续循环
				if isTimeoutError(err) {
					continue
				}
				// 检查是否已停止
				select {
				case <-s.stopCh:
					return
				default:
					fmt.Printf("[IPC] Error accepting connection: %v\n", err)
					continue
				}
			}

			s.wg.Add(1)
			go s.handleConnection(conn)
		}
	}
}

// handleConnection 处理单个连接
func (s *PipeServer) handleConnection(conn net.Conn) {
	defer s.wg.Done()
	defer conn.Close()

	// 设置读取超时
	conn.SetDeadline(time.Now().Add(30 * time.Second))

	for {
		// 检查是否停止
		select {
		case <-s.stopCh:
			return
		default:
		}

		// 读取请求
		var req IPCRequest
		decoder := json.NewDecoder(conn)
		if err := decoder.Decode(&req); err != nil {
			if err == io.EOF {
				return // 客户端断开
			}
			fmt.Printf("[IPC] Error decoding request: %v\n", err)
			return
		}

		// 处理请求
		resp := s.dispatch(&req)

		// 发送响应
		conn.SetDeadline(time.Now().Add(10 * time.Second))
		if err := json.NewEncoder(conn).Encode(resp); err != nil {
			fmt.Printf("[IPC] Error sending response: %v\n", err)
			return
		}
	}
}

// dispatch 根据请求类型路由到对应的 handler
func (s *PipeServer) dispatch(req *IPCRequest) *IPCResponse {
	// 内置 ping 处理器
	if req.Type == ReqPing {
		return &IPCResponse{
			Type:      RespPong,
			RequestID: req.RequestID,
			Success:   true,
		}
	}

	// 内置 shutdown 处理器（仅当调用者有权限时使用）
	if req.Type == ReqShutdown {
		go func() {
			time.Sleep(100 * time.Millisecond)
			s.Stop()
		}()
		return NewSuccessResponse(req.RequestID, map[string]interface{}{
			"message": "shutting down",
		})
	}

	// 查找注册的 handler
	s.handlerMu.RLock()
	handler, ok := s.handlers[req.Type]
	s.handlerMu.RUnlock()

	if !ok {
		return NewErrorResponse(req.RequestID, fmt.Sprintf("unknown request type: %s", req.Type))
	}

	// 执行 handler（带 panic 保护）
	defer func() {
		if r := recover(); r != nil {
			fmt.Printf("[IPC] Handler panic for %s: %v\n", req.Type, r)
		}
	}()

	return handler(req)
}

// isTimeoutError 检查是否是超时错误
func isTimeoutError(err error) bool {
	if netErr, ok := err.(net.Error); ok && netErr.Timeout() {
		return true
	}
	return false
}
