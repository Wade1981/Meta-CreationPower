package elr

import (
	"fmt"
	"os"
	"os/exec"
	"sync"
	"syscall"
	"time"

	"elr.local/ipc"
)

// SandboxManager 沙箱管理器
// 运行在独立进程中，通过 IPC 管道与 ELR 主进程通信
type SandboxManager struct {
	containerID  string
	containerDir string
	ipcServer    *ipc.PipeServer
	stopChan     chan struct{}
	mutex        sync.Mutex

	// 本地状态：已加载的沙箱和模型
	loadedModels  map[string]bool
	loadedSandbox map[string]bool
}

// NewSandboxManager 创建新的沙箱管理器
func NewSandboxManager(containerID, containerDir string) *SandboxManager {
	return &SandboxManager{
		containerID:   containerID,
		containerDir:  containerDir,
		stopChan:      make(chan struct{}),
		loadedModels:  make(map[string]bool),
		loadedSandbox: make(map[string]bool),
	}
}

// Start 启动沙箱管理器（创建跨平台 IPC 管道服务器）
func (sm *SandboxManager) Start() error {
	pipeName := ipc.BuildPipeName(sm.containerID)

	server, err := ipc.NewPipeServer(pipeName, sm.containerDir)
	if err != nil {
		return fmt.Errorf("failed to create IPC pipe server: %v", err)
	}
	sm.ipcServer = server

	// 注册请求处理器
	sm.registerHandlers()

	// 启动服务器
	if err := server.Start(); err != nil {
		return fmt.Errorf("failed to start IPC server: %v", err)
	}

	fmt.Printf("[SandboxManager] Started for container %s on pipe %s\n", sm.containerID, pipeName)
	return nil
}

// registerHandlers 注册所有 IPC 请求处理器
func (sm *SandboxManager) registerHandlers() {
	if sm.ipcServer == nil {
		return
	}

	// 沙箱操作
	sm.ipcServer.RegisterHandler(ipc.ReqSandboxCreate, sm.handleSandboxCreate)
	sm.ipcServer.RegisterHandler(ipc.ReqSandboxStart, sm.handleSandboxStart)
	sm.ipcServer.RegisterHandler(ipc.ReqSandboxStop, sm.handleSandboxStop)
	sm.ipcServer.RegisterHandler(ipc.ReqSandboxDelete, sm.handleSandboxDelete)

	// 模型操作
	sm.ipcServer.RegisterHandler(ipc.ReqModelLoad, sm.handleModelLoad)
	sm.ipcServer.RegisterHandler(ipc.ReqModelPredict, sm.handleModelPredict)
	sm.ipcServer.RegisterHandler(ipc.ReqModelStop, sm.handleModelStop)
	sm.ipcServer.RegisterHandler(ipc.ReqModelList, sm.handleModelList)
}

// --- 沙箱操作处理器 ---

func (sm *SandboxManager) handleSandboxCreate(req *ipc.IPCRequest) *ipc.IPCResponse {
	sandboxID := req.SandboxID
	if sandboxID == "" {
		return ipc.NewErrorResponse(req.RequestID, "sandbox_id is required")
	}

	sm.mutex.Lock()
	defer sm.mutex.Unlock()

	sm.loadedSandbox[sandboxID] = true

	fmt.Printf("[SandboxManager] Sandbox %s created in container %s\n", sandboxID, sm.containerID)
	return ipc.NewSuccessResponse(req.RequestID, map[string]interface{}{
		"sandbox_id": sandboxID,
		"status":     "created",
	})
}

func (sm *SandboxManager) handleSandboxStart(req *ipc.IPCRequest) *ipc.IPCResponse {
	sandboxID := req.SandboxID
	if sandboxID == "" {
		return ipc.NewErrorResponse(req.RequestID, "sandbox_id is required")
	}

	fmt.Printf("[SandboxManager] Sandbox %s starting in container %s\n", sandboxID, sm.containerID)
	return ipc.NewSuccessResponse(req.RequestID, map[string]interface{}{
		"sandbox_id": sandboxID,
		"status":     "running",
	})
}

func (sm *SandboxManager) handleSandboxStop(req *ipc.IPCRequest) *ipc.IPCResponse {
	sandboxID := req.SandboxID
	if sandboxID == "" {
		return ipc.NewErrorResponse(req.RequestID, "sandbox_id is required")
	}

	fmt.Printf("[SandboxManager] Sandbox %s stopped in container %s\n", sandboxID, sm.containerID)
	return ipc.NewSuccessResponse(req.RequestID, map[string]interface{}{
		"sandbox_id": sandboxID,
		"status":     "stopped",
	})
}

func (sm *SandboxManager) handleSandboxDelete(req *ipc.IPCRequest) *ipc.IPCResponse {
	sandboxID := req.SandboxID
	if sandboxID == "" {
		return ipc.NewErrorResponse(req.RequestID, "sandbox_id is required")
	}

	sm.mutex.Lock()
	defer sm.mutex.Unlock()

	delete(sm.loadedSandbox, sandboxID)

	fmt.Printf("[SandboxManager] Sandbox %s deleted from container %s\n", sandboxID, sm.containerID)
	return ipc.NewSuccessResponse(req.RequestID, map[string]interface{}{
		"sandbox_id": sandboxID,
	})
}

// --- 模型操作处理器 ---

func (sm *SandboxManager) handleModelLoad(req *ipc.IPCRequest) *ipc.IPCResponse {
	modelID := req.ModelID
	if modelID == "" {
		return ipc.NewErrorResponse(req.RequestID, "model_id is required")
	}

	modelPath, _ := req.Data["model_path"].(string)

	sm.mutex.Lock()
	defer sm.mutex.Unlock()

	sm.loadedModels[modelID] = true

	fmt.Printf("[SandboxManager] Model %s loaded in container %s (path: %s)\n", modelID, sm.containerID, modelPath)
	return ipc.NewSuccessResponse(req.RequestID, map[string]interface{}{
		"model_id": modelID,
		"status":   "loaded",
	})
}

func (sm *SandboxManager) handleModelPredict(req *ipc.IPCRequest) *ipc.IPCResponse {
	modelID := req.ModelID
	if modelID == "" {
		return ipc.NewErrorResponse(req.RequestID, "model_id is required")
	}

	input, _ := req.Data["input"].(string)

	sm.mutex.Lock()
	_, loaded := sm.loadedModels[modelID]
	sm.mutex.Unlock()

	if !loaded {
		return ipc.NewErrorResponse(req.RequestID, fmt.Sprintf("model %s is not loaded", modelID))
	}

	// 这里应该调用真正的模型进行预测
	// 目前返回占位响应，后续接入 micro_model 系统
	output := fmt.Sprintf("[SandboxManager] Predicted: %q from model %s in sandbox %s",
		input, modelID, req.SandboxID)

	return ipc.NewSuccessResponse(req.RequestID, map[string]interface{}{
		"model_id": modelID,
		"input":    input,
		"output":   output,
	})
}

func (sm *SandboxManager) handleModelStop(req *ipc.IPCRequest) *ipc.IPCResponse {
	modelID := req.ModelID
	if modelID == "" {
		return ipc.NewErrorResponse(req.RequestID, "model_id is required")
	}

	sm.mutex.Lock()
	defer sm.mutex.Unlock()

	delete(sm.loadedModels, modelID)

	fmt.Printf("[SandboxManager] Model %s stopped in container %s\n", modelID, sm.containerID)
	return ipc.NewSuccessResponse(req.RequestID, map[string]interface{}{
		"model_id": modelID,
		"status":   "stopped",
	})
}

func (sm *SandboxManager) handleModelList(req *ipc.IPCRequest) *ipc.IPCResponse {
	sm.mutex.Lock()
	defer sm.mutex.Unlock()

	var models []string
	for id := range sm.loadedModels {
		models = append(models, id)
	}

	return ipc.NewSuccessResponse(req.RequestID, map[string]interface{}{
		"models": models,
		"count":  len(models),
	})
}

// Stop 停止沙箱管理器
func (sm *SandboxManager) Stop() {
	close(sm.stopChan)

	if sm.ipcServer != nil {
		sm.ipcServer.Stop()
	}

	fmt.Printf("[SandboxManager] Stopped for container %s\n", sm.containerID)
}

// IsRunning 检查是否在运行
func (sm *SandboxManager) IsRunning() bool {
	return sm.ipcServer != nil && sm.ipcServer.IsRunning()
}

// --- 子进程启动/停止辅助函数 ---

// StartSandboxManagerInContainer 在容器中启动沙箱管理器子进程
func StartSandboxManagerInContainer(containerID, containerDir string) (*exec.Cmd, error) {
	// 获取当前可执行文件路径
	execPath, err := os.Executable()
	if err != nil {
		return nil, fmt.Errorf("failed to get executable path: %v", err)
	}

	// 构建命令参数
	args := []string{"sandbox-manager", containerID, containerDir}

	// 启动子进程
	cmd := exec.Command(execPath, args...)

	// 设置子进程属性，隐藏窗口（Windows）
	cmd.SysProcAttr = &syscall.SysProcAttr{
		HideWindow:    true,
		CreationFlags: 0x08000000, // CREATE_NEW_PROCESS_GROUP
	}

	// 重定向输出到父进程
	stdout, err := cmd.StdoutPipe()
	if err != nil {
		return nil, fmt.Errorf("failed to create stdout pipe: %v", err)
	}

	stderr, err := cmd.StderrPipe()
	if err != nil {
		return nil, fmt.Errorf("failed to create stderr pipe: %v", err)
	}

	// 启动进程
	if err := cmd.Start(); err != nil {
		return nil, fmt.Errorf("failed to start sandbox manager: %v", err)
	}

	// 异步读取输出
	go func() {
		buf := make([]byte, 1024)
		for {
			n, err := stdout.Read(buf)
			if err != nil {
				break
			}
			if n > 0 {
				fmt.Printf("[SandboxManager] %s", string(buf[:n]))
			}
		}
	}()

	go func() {
		buf := make([]byte, 1024)
		for {
			n, err := stderr.Read(buf)
			if err != nil {
				break
			}
			if n > 0 {
				fmt.Printf("[SandboxManager Error] %s", string(buf[:n]))
			}
		}
	}()

	// 等待管道就绪
	time.Sleep(800 * time.Millisecond)

	return cmd, nil
}

// RunSandboxManager 运行沙箱管理器（子进程入口）
func RunSandboxManager() {
	if len(os.Args) < 4 {
		fmt.Println("Usage: elr sandbox-manager <container-id> <container-dir>")
		os.Exit(1)
	}

	containerID := os.Args[2]
	containerDir := os.Args[3]

	fmt.Printf("[SandboxManager] Initializing for container %s...\n", containerID)

	// 创建沙箱管理器
	manager := NewSandboxManager(containerID, containerDir)

	// 启动
	if err := manager.Start(); err != nil {
		fmt.Printf("[SandboxManager] Failed to start: %v\n", err)
		os.Exit(1)
	}

	// 等待信号退出
	select {}
}
