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

// Send 发送 IPC 请求并等待响应（内置自动重连 + 指数退避重试）
func (c *SandboxManagerClient) Send(req *ipc.IPCRequest) (*ipc.IPCResponse, error) {
	return c.SendWithTimeout(req, 30*time.Second)
}

// SendWithTimeout 带超时的 Send
func (c *SandboxManagerClient) SendWithTimeout(req *ipc.IPCRequest, timeout time.Duration) (*ipc.IPCResponse, error) {
	c.mutex.Lock()
	defer c.mutex.Unlock()

	// 确保已连接（带自动重连 + 指数退避）
	if !c.connected {
		if err := c.reconnectLocked(timeout); err != nil {
			return nil, err
		}
	}

	c.conn.SetDeadline(time.Now().Add(timeout))

	if err := json.NewEncoder(c.conn).Encode(req); err != nil {
		c.connected = false
		c.conn.Close()
		c.conn = nil

		// 尝试自动重连一次
		if reconnErr := c.reconnectLocked(timeout); reconnErr == nil {
			c.conn.SetDeadline(time.Now().Add(timeout))
			if retryErr := json.NewEncoder(c.conn).Encode(req); retryErr != nil {
				c.connected = false
				c.conn.Close()
				c.conn = nil
				return nil, fmt.Errorf("failed to send request after reconnect: %v", retryErr)
			}
		} else {
			return nil, fmt.Errorf("failed to send request and reconnect failed: %v", err)
		}
	}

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

// reconnectLocked 在已持锁的状态下重连
func (c *SandboxManagerClient) reconnectLocked(timeout time.Duration) error {
	maxAttempts := 3
	var lastErr error
	for attempt := 0; attempt < maxAttempts; attempt++ {
		// 指数退避
		if attempt > 0 {
			backoff := time.Duration(100*(1<<uint(attempt-1))) * time.Millisecond
			time.Sleep(backoff)
		}

		dialTimeout := timeout
		if dialTimeout > 5*time.Second {
			dialTimeout = 5 * time.Second
		}

		conn, err := c.dialer.Dial(dialTimeout)
		if err == nil {
			c.conn = conn
			c.connected = true
			return nil
		}
		lastErr = err
	}
	return fmt.Errorf("failed to reconnect after %d attempts: %v", maxAttempts, lastErr)
}

// --- 沙箱操作便捷方法 ---

// CreateSandbox 在沙箱管理器中创建沙箱
func (c *SandboxManagerClient) CreateSandbox(sandboxID, name string) error {
	req := ipc.NewRequest(ipc.ReqSandboxCreate, uuid.New().String())
	req.SandboxID = sandboxID
	if name != "" {
		req.Data["name"] = name
	}

	resp, err := c.Send(req)
	if err != nil {
		return err
	}
	if !resp.Success {
		return fmt.Errorf("create sandbox failed: %s", resp.Error)
	}
	return nil
}

// StartSandbox 启动沙箱
func (c *SandboxManagerClient) StartSandbox(sandboxID string) error {
	req := ipc.NewRequest(ipc.ReqSandboxStart, uuid.New().String())
	req.SandboxID = sandboxID

	resp, err := c.Send(req)
	if err != nil {
		return err
	}
	if !resp.Success {
		return fmt.Errorf("start sandbox failed: %s", resp.Error)
	}
	return nil
}

// StopSandbox 停止沙箱
func (c *SandboxManagerClient) StopSandbox(sandboxID string) error {
	req := ipc.NewRequest(ipc.ReqSandboxStop, uuid.New().String())
	req.SandboxID = sandboxID

	resp, err := c.Send(req)
	if err != nil {
		return err
	}
	if !resp.Success {
		return fmt.Errorf("stop sandbox failed: %s", resp.Error)
	}
	return nil
}

// DeleteSandbox 删除沙箱
func (c *SandboxManagerClient) DeleteSandbox(sandboxID string) error {
	req := ipc.NewRequest(ipc.ReqSandboxDelete, uuid.New().String())
	req.SandboxID = sandboxID

	resp, err := c.Send(req)
	if err != nil {
		return err
	}
	if !resp.Success {
		return fmt.Errorf("delete sandbox failed: %s", resp.Error)
	}
	return nil
}

// ListSandboxes 列出所有沙箱
func (c *SandboxManagerClient) ListSandboxes() ([]map[string]interface{}, error) {
	req := ipc.NewRequest(ipc.ReqSandboxList, uuid.New().String())

	resp, err := c.Send(req)
	if err != nil {
		return nil, err
	}
	if !resp.Success {
		return nil, fmt.Errorf("list sandboxes failed: %s", resp.Error)
	}

	var result []map[string]interface{}
	if sbList, ok := resp.Data["sandboxes"].([]interface{}); ok {
		for _, item := range sbList {
			if m, ok := item.(map[string]interface{}); ok {
				result = append(result, m)
			}
		}
	}
	return result, nil
}

// --- 模型操作便捷方法 ---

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

	models := make([]string, 0)
	if modelList, ok := resp.Data["models"].([]interface{}); ok {
		for _, m := range modelList {
			if s, ok := m.(string); ok {
				models = append(models, s)
			}
		}
	}
	return models, nil
}

// --- 项目操作便捷方法 ---

// ProjectDeploy 部署项目
func (c *SandboxManagerClient) ProjectDeploy(projectID, name, sandboxID string) error {
	req := ipc.NewRequest(ipc.ReqProjectDeploy, uuid.New().String())
	req.ProjectID = projectID
	req.Data["name"] = name
	req.Data["sandbox_id"] = sandboxID

	resp, err := c.Send(req)
	if err != nil {
		return err
	}
	if !resp.Success {
		return fmt.Errorf("project deploy failed: %s", resp.Error)
	}
	return nil
}

// ProjectUndeploy 取消部署项目
func (c *SandboxManagerClient) ProjectUndeploy(projectID string) error {
	req := ipc.NewRequest(ipc.ReqProjectUndeploy, uuid.New().String())
	req.ProjectID = projectID

	resp, err := c.Send(req)
	if err != nil {
		return err
	}
	if !resp.Success {
		return fmt.Errorf("project undeploy failed: %s", resp.Error)
	}
	return nil
}

// ProjectStart 启动项目
func (c *SandboxManagerClient) ProjectStart(projectID string) error {
	req := ipc.NewRequest(ipc.ReqProjectStart, uuid.New().String())
	req.ProjectID = projectID

	resp, err := c.Send(req)
	if err != nil {
		return err
	}
	if !resp.Success {
		return fmt.Errorf("project start failed: %s", resp.Error)
	}
	return nil
}

// ProjectStop 停止项目
func (c *SandboxManagerClient) ProjectStop(projectID string) error {
	req := ipc.NewRequest(ipc.ReqProjectStop, uuid.New().String())
	req.ProjectID = projectID

	resp, err := c.Send(req)
	if err != nil {
		return err
	}
	if !resp.Success {
		return fmt.Errorf("project stop failed: %s", resp.Error)
	}
	return nil
}

// --- 客户端池管理 ---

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
