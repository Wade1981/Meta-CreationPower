// Package elr - 沙箱管理器客户端
// 提供 ELR 主进程连接沙箱管理器进程的 IPC 客户端
package elr

import (
	"encoding/json"
	"fmt"
	"io"
	"net"
	"sync"
	"time"

	"elr.local/ipc"

	"github.com/google/uuid"
)

// SandboxManagerClient 沙箱管理器客户端
// 由 ELR 主进程持有，用于与指定容器的沙箱管理器通信
type SandboxManagerClient struct {
	containerID string
	dataDir     string
	dialer      ipc.PipeDialer
	mutex       sync.Mutex
	conn        net.Conn
	connected   bool
}

// NewSandboxManagerClient 创建新的沙箱管理器客户端
func NewSandboxManagerClient(containerID string, dataDir string) *SandboxManagerClient {
	pipeName := ipc.BuildPipeName(containerID)
	dialer := ipc.NewPipeDialer(pipeName, dataDir)

	return &SandboxManagerClient{
		containerID: containerID,
		dataDir:     dataDir,
		dialer:      dialer,
	}
}

// Connect 连接到沙箱管理器
func (c *SandboxManagerClient) Connect(timeout time.Duration) error {
	c.mutex.Lock()
	defer c.mutex.Unlock()

	if c.connected {
		return nil
	}

	conn, err := c.dialer.Dial(timeout)
	if err != nil {
		return fmt.Errorf("failed to connect to sandbox manager %s: %v", c.containerID, err)
	}

	c.conn = conn
	c.connected = true
	return nil
}

// Close 关闭连接
func (c *SandboxManagerClient) Close() error {
	c.mutex.Lock()
	defer c.mutex.Unlock()

	if c.conn != nil {
		err := c.conn.Close()
		c.conn = nil
		c.connected = false
		return err
	}
	return nil
}

// IsConnected 检查是否已连接
func (c *SandboxManagerClient) IsConnected() bool {
	c.mutex.Lock()
	defer c.mutex.Unlock()
	return c.connected
}

// Ping 发送 ping 请求检查连接
func (c *SandboxManagerClient) Ping() (bool, error) {
	resp, err := c.Send(ipc.NewRequest(ipc.ReqPing, uuid.New().String()))
	if err != nil {
		return false, err
	}
	return resp.Success, nil
}

// Send 发送 IPC 请求并等待响应
func (c *SandboxManagerClient) Send(req *ipc.IPCRequest) (*ipc.IPCResponse, error) {
	c.mutex.Lock()
	defer c.mutex.Unlock()

	// 确保已连接
	if !c.connected {
		conn, err := c.dialer.Dial(5 * time.Second)
		if err != nil {
			return nil, fmt.Errorf("not connected and dial failed: %v", err)
		}
		c.conn = conn
		c.connected = true
	}

	// 设置超时
	c.conn.SetDeadline(time.Now().Add(30 * time.Second))

	// 发送请求
	if err := json.NewEncoder(c.conn).Encode(req); err != nil {
		// 连接可能已断开
		c.connected = false
		c.conn.Close()
		c.conn = nil
		return nil, fmt.Errorf("failed to send request: %v", err)
	}

	// 读取响应
	var resp ipc.IPCResponse
	decoder := json.NewDecoder(c.conn)
	if err := decoder.Decode(&resp); err != nil {
		if err == io.EOF {
			c.connected = false
			c.conn = nil
		}
		return nil, fmt.Errorf("failed to read response: %v", err)
	}

	return &resp, nil
}

// --- 高级便捷方法 ---

// LoadModel 加载模型到沙箱管理器
func (c *SandboxManagerClient) LoadModel(modelID, modelPath string, sandboxID string) error {
	req := ipc.NewRequest(ipc.ReqModelLoad, uuid.New().String())
	req.ModelID = modelID
	req.SandboxID = sandboxID
	req.Data["model_path"] = modelPath

	resp, err := c.Send(req)
	if err != nil {
		return err
	}
	if !resp.Success {
		return fmt.Errorf("load model failed: %s", resp.Error)
	}
	return nil
}

// Predict 调用模型预测
func (c *SandboxManagerClient) Predict(modelID, input string, sandboxID string) (string, error) {
	req := ipc.NewRequest(ipc.ReqModelPredict, uuid.New().String())
	req.ModelID = modelID
	req.SandboxID = sandboxID
	req.Data["input"] = input

	resp, err := c.Send(req)
	if err != nil {
		return "", err
	}
	if !resp.Success {
		return "", fmt.Errorf("predict failed: %s", resp.Error)
	}

	if output, ok := resp.Data["output"].(string); ok {
		return output, nil
	}
	return "", nil
}

// StopModel 停止模型
func (c *SandboxManagerClient) StopModel(modelID string, sandboxID string) error {
	req := ipc.NewRequest(ipc.ReqModelStop, uuid.New().String())
	req.ModelID = modelID
	req.SandboxID = sandboxID

	resp, err := c.Send(req)
	if err != nil {
		return err
	}
	if !resp.Success {
		return fmt.Errorf("stop model failed: %s", resp.Error)
	}
	return nil
}

// CreateSandbox 在沙箱管理器中创建沙箱
func (c *SandboxManagerClient) CreateSandbox(sandboxID string) error {
	req := ipc.NewRequest(ipc.ReqSandboxCreate, uuid.New().String())
	req.SandboxID = sandboxID

	resp, err := c.Send(req)
	if err != nil {
		return err
	}
	if !resp.Success {
		return fmt.Errorf("create sandbox failed: %s", resp.Error)
	}
	return nil
}

// ListModels 获取沙箱管理器中已加载的模型列表
func (c *SandboxManagerClient) ListModels(sandboxID string) ([]string, error) {
	req := ipc.NewRequest(ipc.ReqModelList, uuid.New().String())
	req.SandboxID = sandboxID

	resp, err := c.Send(req)
	if err != nil {
		return nil, err
	}
	if !resp.Success {
		return nil, fmt.Errorf("list models failed: %s", resp.Error)
	}

	var models []string
	if modelList, ok := resp.Data["models"].([]interface{}); ok {
		for _, m := range modelList {
			if s, ok := m.(string); ok {
				models = append(models, s)
			}
		}
	}
	return models, nil
}

// --- 客户端池管理 ---

// sandboxManagerClientPool 沙箱管理器客户端池
var (
	sandboxManagerClients = make(map[string]*SandboxManagerClient)
	sandboxManagerMu      sync.RWMutex
)

// GetSandboxManagerClient 获取或创建指定容器的客户端
func GetSandboxManagerClient(containerID string, dataDir string) *SandboxManagerClient {
	sandboxManagerMu.RLock()
	if client, ok := sandboxManagerClients[containerID]; ok {
		sandboxManagerMu.RUnlock()
		return client
	}
	sandboxManagerMu.RUnlock()

	sandboxManagerMu.Lock()
	defer sandboxManagerMu.Unlock()

	// Double-check
	if client, ok := sandboxManagerClients[containerID]; ok {
		return client
	}

	client := NewSandboxManagerClient(containerID, dataDir)
	sandboxManagerClients[containerID] = client
	return client
}

// RemoveSandboxManagerClient 移除容器的客户端
func RemoveSandboxManagerClient(containerID string) {
	sandboxManagerMu.Lock()
	defer sandboxManagerMu.Unlock()

	if client, ok := sandboxManagerClients[containerID]; ok {
		client.Close()
		delete(sandboxManagerClients, containerID)
	}
}

// CloseAllSandboxManagerClients 关闭所有客户端
func CloseAllSandboxManagerClients() {
	sandboxManagerMu.Lock()
	defer sandboxManagerMu.Unlock()

	for id, client := range sandboxManagerClients {
		client.Close()
		delete(sandboxManagerClients, id)
	}
}
