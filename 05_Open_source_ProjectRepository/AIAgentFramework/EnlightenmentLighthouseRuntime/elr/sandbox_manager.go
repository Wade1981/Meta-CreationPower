package elr

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"sync"
	"time"

	"elr.local/ipc"

	mmconfig "micro_model/config"
	mmodel "micro_model/model"
)

// SandboxState 沙箱状态
type SandboxState struct {
	ID        string    `json:"id"`
	Name      string    `json:"name"`
	Status    string    `json:"status"` // created / running / stopped / deleted
	CreatedAt time.Time `json:"created_at"`
	StartedAt time.Time `json:"started_at,omitempty"`
}

// ProjectState 项目状态
type ProjectState struct {
	ID        string `json:"id"`
	Name      string `json:"name"`
	Status    string `json:"status"` // deployed / running / stopped
	SandboxID string `json:"sandbox_id,omitempty"`
}

// SandboxManager 沙箱管理器
// 运行在独立进程中，通过 IPC 管道与 ELR 主进程通信
type SandboxManager struct {
	containerID  string
	containerDir string
	ipcServer    *ipc.PipeServer
	stopChan     chan struct{}
	mutex        sync.Mutex

	// 本地状态
	loadedModels map[string]*mmodel.ModelAdapter
	sandboxes    map[string]*SandboxState
	projects     map[string]*ProjectState

	// 模型管理器（懒加载）
	modelManager *mmodel.ModelManager
}

// NewSandboxManager 创建新的沙箱管理器
func NewSandboxManager(containerID, containerDir string) *SandboxManager {
	return &SandboxManager{
		containerID:  containerID,
		containerDir: containerDir,
		stopChan:     make(chan struct{}),
		loadedModels: make(map[string]*mmodel.ModelAdapter),
		sandboxes:    make(map[string]*SandboxState),
		projects:     make(map[string]*ProjectState),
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

	sm.registerHandlers()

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
	sm.ipcServer.RegisterHandler(ipc.ReqSandboxList, sm.handleSandboxList)

	// 模型操作
	sm.ipcServer.RegisterHandler(ipc.ReqModelLoad, sm.handleModelLoad)
	sm.ipcServer.RegisterHandler(ipc.ReqModelPredict, sm.handleModelPredict)
	sm.ipcServer.RegisterHandler(ipc.ReqModelStop, sm.handleModelStop)
	sm.ipcServer.RegisterHandler(ipc.ReqModelList, sm.handleModelList)

	// 项目操作
	sm.ipcServer.RegisterHandler(ipc.ReqProjectDeploy, sm.handleProjectDeploy)
	sm.ipcServer.RegisterHandler(ipc.ReqProjectUndeploy, sm.handleProjectUndeploy)
	sm.ipcServer.RegisterHandler(ipc.ReqProjectStart, sm.handleProjectStart)
	sm.ipcServer.RegisterHandler(ipc.ReqProjectStop, sm.handleProjectStop)
}

// --- 沙箱操作处理器 ---

func (sm *SandboxManager) handleSandboxCreate(req *ipc.IPCRequest) *ipc.IPCResponse {
	sandboxID := req.SandboxID
	if sandboxID == "" {
		return ipc.NewErrorResponse(req.RequestID, "sandbox_id is required")
	}

	sm.mutex.Lock()
	defer sm.mutex.Unlock()

	if _, exists := sm.sandboxes[sandboxID]; exists {
		return ipc.NewErrorResponse(req.RequestID, fmt.Sprintf("sandbox %s already exists", sandboxID))
	}

	name, _ := req.Data["name"].(string)
	if name == "" {
		name = sandboxID
	}

	sb := &SandboxState{
		ID:        sandboxID,
		Name:      name,
		Status:    "created",
		CreatedAt: time.Now(),
	}
	sm.sandboxes[sandboxID] = sb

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

	sm.mutex.Lock()
	defer sm.mutex.Unlock()

	sb, exists := sm.sandboxes[sandboxID]
	if !exists {
		return ipc.NewErrorResponse(req.RequestID, fmt.Sprintf("sandbox %s not found", sandboxID))
	}

	if sb.Status == "running" {
		return ipc.NewSuccessResponse(req.RequestID, map[string]interface{}{
			"sandbox_id": sandboxID,
			"status":     "running",
			"message":    "already running",
		})
	}

	sb.Status = "running"
	sb.StartedAt = time.Now()

	fmt.Printf("[SandboxManager] Sandbox %s started in container %s\n", sandboxID, sm.containerID)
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

	sm.mutex.Lock()
	defer sm.mutex.Unlock()

	sb, exists := sm.sandboxes[sandboxID]
	if !exists {
		return ipc.NewErrorResponse(req.RequestID, fmt.Sprintf("sandbox %s not found", sandboxID))
	}

	if sb.Status == "stopped" {
		return ipc.NewSuccessResponse(req.RequestID, map[string]interface{}{
			"sandbox_id": sandboxID,
			"status":     "stopped",
			"message":    "already stopped",
		})
	}

	sb.Status = "stopped"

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

	if _, exists := sm.sandboxes[sandboxID]; !exists {
		return ipc.NewErrorResponse(req.RequestID, fmt.Sprintf("sandbox %s not found", sandboxID))
	}

	delete(sm.sandboxes, sandboxID)

	fmt.Printf("[SandboxManager] Sandbox %s deleted from container %s\n", sandboxID, sm.containerID)
	return ipc.NewSuccessResponse(req.RequestID, map[string]interface{}{
		"sandbox_id": sandboxID,
	})
}

func (sm *SandboxManager) handleSandboxList(req *ipc.IPCRequest) *ipc.IPCResponse {
	sm.mutex.Lock()
	defer sm.mutex.Unlock()

	sandboxList := make([]map[string]interface{}, 0, len(sm.sandboxes))
	for _, sb := range sm.sandboxes {
		item := map[string]interface{}{
			"id":         sb.ID,
			"name":       sb.Name,
			"status":     sb.Status,
			"created_at": sb.CreatedAt.Format(time.RFC3339),
		}
		if !sb.StartedAt.IsZero() {
			item["started_at"] = sb.StartedAt.Format(time.RFC3339)
		}
		sandboxList = append(sandboxList, item)
	}

	return ipc.NewSuccessResponse(req.RequestID, map[string]interface{}{
		"sandboxes": sandboxList,
		"count":     len(sandboxList),
	})
}

// --- 模型操作处理器 ---

func (sm *SandboxManager) handleModelLoad(req *ipc.IPCRequest) *ipc.IPCResponse {
	modelID := req.ModelID
	if modelID == "" {
		return ipc.NewErrorResponse(req.RequestID, "model_id is required")
	}

	modelPath, _ := req.Data["model_path"].(string)

	adapter, err := sm.loadModelAdapter(modelID, modelPath)
	if err != nil {
		return ipc.NewErrorResponse(req.RequestID, fmt.Sprintf("failed to load model %s: %v", modelID, err))
	}

	sm.mutex.Lock()
	sm.loadedModels[modelID] = adapter
	sm.mutex.Unlock()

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
	adapter, loaded := sm.loadedModels[modelID]
	sm.mutex.Unlock()

	if !loaded || adapter == nil {
		return ipc.NewErrorResponse(req.RequestID, fmt.Sprintf("model %s is not loaded", modelID))
	}

	// 调用 micro_model 真实推理（适配器内部执行模型 predict）
	output, err := adapter.Run(input)
	if err != nil {
		return ipc.NewErrorResponse(req.RequestID, fmt.Sprintf("model %s predict failed: %v", modelID, err))
	}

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
	delete(sm.loadedModels, modelID)
	mm := sm.modelManager
	sm.mutex.Unlock()

	if mm != nil {
		// 尽力卸载，模型未加载时忽略错误
		_ = mm.UnloadModel(modelID)
	}

	fmt.Printf("[SandboxManager] Model %s stopped in container %s\n", modelID, sm.containerID)
	return ipc.NewSuccessResponse(req.RequestID, map[string]interface{}{
		"model_id": modelID,
		"status":   "stopped",
	})
}

func (sm *SandboxManager) handleModelList(req *ipc.IPCRequest) *ipc.IPCResponse {
	sm.mutex.Lock()
	defer sm.mutex.Unlock()

	models := make([]string, 0, len(sm.loadedModels))
	for id := range sm.loadedModels {
		models = append(models, id)
	}

	return ipc.NewSuccessResponse(req.RequestID, map[string]interface{}{
		"models": models,
		"count":  len(models),
	})
}

// getModelManager 懒加载 micro_model 模型管理器
func (sm *SandboxManager) getModelManager() (*mmodel.ModelManager, error) {
	sm.mutex.Lock()
	if sm.modelManager != nil {
		mm := sm.modelManager
		sm.mutex.Unlock()
		return mm, nil
	}
	sm.mutex.Unlock()

	cfg, err := mmconfig.LoadConfig()
	if err != nil {
		cfg = &mmconfig.Config{}
		cfg.Model.ModelDir = filepath.Join(sm.containerDir, "models")
	}

	mm, err := mmodel.NewModelManager(cfg)
	if err != nil {
		return nil, err
	}

	sm.mutex.Lock()
	if sm.modelManager == nil {
		sm.modelManager = mm
	} else {
		mm = sm.modelManager
	}
	sm.mutex.Unlock()
	return mm, nil
}

// loadModelAdapter 加载模型适配器：优先使用显式模型路径，否则通过 micro_model 模型管理器加载
func (sm *SandboxManager) loadModelAdapter(modelID, modelPath string) (*mmodel.ModelAdapter, error) {
	if modelPath != "" {
		info, err := os.Stat(modelPath)
		if err != nil {
			return nil, fmt.Errorf("model path %s is not accessible: %v", modelPath, err)
		}
		if !info.IsDir() {
			return nil, fmt.Errorf("model path %s is not a directory", modelPath)
		}

		properties, err := mmodel.LoadModelProperties(modelPath)
		if err != nil {
			// 允许缺少属性文件，使用默认属性
			properties = &mmodel.ModelProperties{ModelName: modelID}
		}

		return mmodel.NewModelAdapter(properties, &mmodel.Model{
			ID:   modelID,
			Name: modelID,
			Path: modelPath,
		}), nil
	}

	mm, err := sm.getModelManager()
	if err != nil {
		return nil, err
	}

	if err := mm.LoadModel(modelID); err != nil {
		return nil, err
	}

	return mm.GetModelAdapter(modelID)
}

// --- 项目操作处理器 ---

func (sm *SandboxManager) handleProjectDeploy(req *ipc.IPCRequest) *ipc.IPCResponse {
	projectID := req.ProjectID
	if projectID == "" {
		return ipc.NewErrorResponse(req.RequestID, "project_id is required")
	}

	sandboxID, _ := req.Data["sandbox_id"].(string)

	sm.mutex.Lock()
	defer sm.mutex.Unlock()

	if _, exists := sm.projects[projectID]; exists {
		return ipc.NewErrorResponse(req.RequestID, fmt.Sprintf("project %s already deployed", projectID))
	}

	name, _ := req.Data["name"].(string)
	if name == "" {
		name = projectID
	}

	sm.projects[projectID] = &ProjectState{
		ID:        projectID,
		Name:      name,
		Status:    "deployed",
		SandboxID: sandboxID,
	}

	fmt.Printf("[SandboxManager] Project %s deployed to container %s\n", projectID, sm.containerID)
	return ipc.NewSuccessResponse(req.RequestID, map[string]interface{}{
		"project_id": projectID,
		"status":     "deployed",
	})
}

func (sm *SandboxManager) handleProjectUndeploy(req *ipc.IPCRequest) *ipc.IPCResponse {
	projectID := req.ProjectID
	if projectID == "" {
		return ipc.NewErrorResponse(req.RequestID, "project_id is required")
	}

	sm.mutex.Lock()
	defer sm.mutex.Unlock()

	if _, exists := sm.projects[projectID]; !exists {
		return ipc.NewErrorResponse(req.RequestID, fmt.Sprintf("project %s not found", projectID))
	}

	delete(sm.projects, projectID)

	fmt.Printf("[SandboxManager] Project %s undeployed from container %s\n", projectID, sm.containerID)
	return ipc.NewSuccessResponse(req.RequestID, map[string]interface{}{
		"project_id": projectID,
	})
}

func (sm *SandboxManager) handleProjectStart(req *ipc.IPCRequest) *ipc.IPCResponse {
	projectID := req.ProjectID
	if projectID == "" {
		return ipc.NewErrorResponse(req.RequestID, "project_id is required")
	}

	sm.mutex.Lock()
	defer sm.mutex.Unlock()

	proj, exists := sm.projects[projectID]
	if !exists {
		return ipc.NewErrorResponse(req.RequestID, fmt.Sprintf("project %s not found", projectID))
	}

	proj.Status = "running"

	fmt.Printf("[SandboxManager] Project %s started in container %s\n", projectID, sm.containerID)
	return ipc.NewSuccessResponse(req.RequestID, map[string]interface{}{
		"project_id": projectID,
		"status":     "running",
	})
}

func (sm *SandboxManager) handleProjectStop(req *ipc.IPCRequest) *ipc.IPCResponse {
	projectID := req.ProjectID
	if projectID == "" {
		return ipc.NewErrorResponse(req.RequestID, "project_id is required")
	}

	sm.mutex.Lock()
	defer sm.mutex.Unlock()

	proj, exists := sm.projects[projectID]
	if !exists {
		return ipc.NewErrorResponse(req.RequestID, fmt.Sprintf("project %s not found", projectID))
	}

	proj.Status = "stopped"

	fmt.Printf("[SandboxManager] Project %s stopped in container %s\n", projectID, sm.containerID)
	return ipc.NewSuccessResponse(req.RequestID, map[string]interface{}{
		"project_id": projectID,
		"status":     "stopped",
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
	// 使用容器独立二进制副本：平台出网门控据此路径封堵，不影响宿主运行时本身。
	execPath, err := ensureSandboxExecutable(containerDir)
	if err != nil {
		return nil, err
	}

	args := []string{"sandbox-manager", containerID, containerDir}

	cmd := exec.Command(execPath, args...)
	applyEgressProxyEnv(cmd, containerDir)
	setDetachedProcAttr(cmd)

	stdout, err := cmd.StdoutPipe()
	if err != nil {
		return nil, fmt.Errorf("failed to create stdout pipe: %v", err)
	}

	stderr, err := cmd.StderrPipe()
	if err != nil {
		return nil, fmt.Errorf("failed to create stderr pipe: %v", err)
	}

	if err := cmd.Start(); err != nil {
		return nil, fmt.Errorf("failed to start sandbox manager: %v", err)
	}
	if cmd.Process != nil {
		_ = writeSandboxPid(containerDir, cmd.Process.Pid)
	}

	// 异步读取子进程输出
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

	// 注意：不做固定 sleep — 由调用方通过 IPC Ping 重试来检测管道就绪
	// 这样避免在慢速机器上因 sleep 不够而失败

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

	manager := NewSandboxManager(containerID, containerDir)

	if err := manager.Start(); err != nil {
		fmt.Printf("[SandboxManager] Failed to start: %v\n", err)
		os.Exit(1)
	}

	// 等待信号退出
	select {}
}
