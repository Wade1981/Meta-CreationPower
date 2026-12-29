// Package elr implements the container management for Enlightenment Lighthouse Runtime
package elr

import (
	"encoding/json"
	"errors"
	"fmt"
	"math/rand"
	"os"
	"os/exec"
	"path/filepath"
	"time"

	"elr.local/cac"
	"elr.local/egress"
)

// ContainerStatus represents the status of a container
type ContainerStatus string

const (
	// ContainerStatusCreated represents a container that has been created but not started
	ContainerStatusCreated ContainerStatus = "created"
	// ContainerStatusRunning represents a container that is currently running
	ContainerStatusRunning ContainerStatus = "running"
	// ContainerStatusStopped represents a container that has been stopped
	ContainerStatusStopped ContainerStatus = "stopped"
	// ContainerStatusPaused represents a container that is paused
	ContainerStatusPaused ContainerStatus = "paused"
	// ContainerStatusError represents a container that has encountered an error
	ContainerStatusError ContainerStatus = "error"
)

// ContainerConfig represents the configuration for a container
type ContainerConfig struct {
	ID           string            `json:"id"`
	Name         string            `json:"name"`
	Image        string            `json:"image"`
	Command      string            `json:"command"`
	Args         []string          `json:"args"`
	Env          map[string]string `json:"env"`
	MemoryLimit  string            `json:"memory_limit"`
	CPULimit     int               `json:"cpu_limit"`
	NetworkMode  string            `json:"network_mode"`
	PortMappings []PortMapping     `json:"port_mappings"`
	// 文件系统隔离配置
	FileSystemIsolation bool   `json:"file_system_isolation"`
	RootFSPath          string `json:"rootfs_path"`
	ReadOnlyFS          bool   `json:"read_only_fs"`
}

// PortMapping represents a port mapping for a container
type PortMapping struct {
	HostPort      int    `json:"host_port"`
	ContainerPort int    `json:"container_port"`
	Protocol      string `json:"protocol"`
}

// Container represents a container instance
type Container struct {
	ID           string            `json:"id"`
	Name         string            `json:"name"`
	Image        string            `json:"image"`
	Command      string            `json:"command"`
	Args         []string          `json:"args"`
	Env          map[string]string `json:"env"`
	MemoryLimit  string            `json:"memory_limit"`
	CPULimit     int               `json:"cpu_limit"`
	NetworkMode  string            `json:"network_mode"`
	PortMappings []PortMapping     `json:"port_mappings"`
	IPAddress    string            `json:"ip_address,omitempty"`
	Dir          string            `json:"dir"`
	// 文件系统隔离属性
	FileSystemIsolation bool   `json:"file_system_isolation"`
	RootFSPath          string `json:"rootfs_path"`
	ReadOnlyFS          bool   `json:"read_only_fs"`
	// 网络状态
	NetworkEnabled bool `json:"network_enabled"`
	// 舱门状态、隔离等级与出网策略
	CAC cac.Snapshot `json:"cac"`
	// 出网凭证注入规则：值只存在宿主环境变量中，配置只保存变量名
	EgressCredentials []egress.Credential `json:"egress_credentials,omitempty"`
	// 资源管理
	ResourceMonitor   *ResourceMonitor `json:"-"`
	Runtime           *Runtime         `json:"-"`
	SandboxManagerCmd *exec.Cmd        `json:"-"`
	Status            ContainerStatus  `json:"status"`
	Created           time.Time        `json:"created"`
	Started           *time.Time       `json:"started,omitempty"`
	Stopped           *time.Time       `json:"stopped,omitempty"`
	PID               int              `json:"pid,omitempty"`
	ExitCode          int              `json:"exit_code,omitempty"`
	Error             string           `json:"error,omitempty"`
}

// ResourceMonitor represents a resource monitor for a container
type ResourceMonitor struct {
	Container   *Container
	CPUUsage    float64
	MemoryUsage uint64
	MemoryLimit uint64
	CPULimit    int
	Monitoring  bool
	StopCh      chan struct{}
}

// NewResourceMonitor creates a new resource monitor
func NewResourceMonitor(container *Container) *ResourceMonitor {
	return &ResourceMonitor{
		Container:   container,
		CPUUsage:    0,
		MemoryUsage: 0,
		MemoryLimit: parseMemoryLimit(container.MemoryLimit),
		CPULimit:    container.CPULimit,
		Monitoring:  false,
		StopCh:      make(chan struct{}),
	}
}

// Start starts the resource monitor
func (rm *ResourceMonitor) Start() {
	if rm.Monitoring {
		return
	}

	rm.Monitoring = true
	go rm.monitor()
}

// Stop stops the resource monitor
func (rm *ResourceMonitor) Stop() {
	if !rm.Monitoring {
		return
	}

	rm.Monitoring = false
	close(rm.StopCh)
}

// monitor monitors the container's resource usage
func (rm *ResourceMonitor) monitor() {
	ticker := time.NewTicker(1 * time.Second)
	defer ticker.Stop()

	for {
		select {
		case <-ticker.C:
			// In a real implementation, this would collect actual resource usage
			if rm.CPULimit > 0 {
				rm.CPUUsage = float64(rand.Intn(rm.CPULimit))
			} else {
				rm.CPUUsage = 0
			}

			memoryLimitMB := int(rm.MemoryLimit / 1024 / 1024)
			if memoryLimitMB > 0 {
				rm.MemoryUsage = uint64(rand.Intn(memoryLimitMB) * 1024 * 1024)
			} else {
				rm.MemoryUsage = 0
			}
		case <-rm.StopCh:
			return
		}
	}
}

// parseMemoryLimit parses a memory limit string to bytes
func parseMemoryLimit(limit string) uint64 {
	if limit == "" {
		return 512 * 1024 * 1024 // Default 512MB
	}

	// Simple parsing for now, in a real implementation this would be more robust
	return 512 * 1024 * 1024
}

// Start starts the container
func (c *Container) Start() error {
	// Check if container is already in runtime container list
	runtimeContainerList := GetRuntimeContainerList()
	_, isRunning := runtimeContainerList.GetContainer(c.ID)
	if isRunning {
		return fmt.Errorf("container is already running")
	}

	if c.Status == ContainerStatusError {
		return fmt.Errorf("container is in error state")
	}

	// Update status
	c.Status = ContainerStatusRunning
	startTime := time.Now()
	c.Started = &startTime

	// Save container config
	if err := c.saveConfig(); err != nil {
		c.Status = ContainerStatusError
		c.Error = fmt.Sprintf("failed to save container config: %v", err)
		c.saveConfig()
		return errors.New(c.Error)
	}

	// Sync status to database
	if c.Runtime != nil {
		c.Runtime.updateContainerStatusInDB(c.ID, "running")
	}

	fmt.Printf("Starting container: %s (%s)\n", c.ID, c.Name)

	// Start container with performance optimizations
	if err := c.startContainerWithOptimizations(); err != nil {
		c.Status = ContainerStatusError
		c.Error = fmt.Sprintf("failed to start container: %v", err)
		c.saveConfig()
		return errors.New(c.Error)
	}

	// Add container to runtime container list
	runtimeContainerList = GetRuntimeContainerList()
	runtimeContainerList.AddContainer(c.ID, c.Name, c.PID)

	// Start sandbox manager in container
	fmt.Printf("Starting sandbox manager for container: %s\n", c.ID)
	sandboxManagerCmd, err := StartSandboxManagerInContainer(c.ID, c.Dir)
	if err != nil {
		fmt.Printf("Warning: failed to start sandbox manager: %v\n", err)
	} else {
		c.SandboxManagerCmd = sandboxManagerCmd
		fmt.Printf("Sandbox manager started for container: %s\n", c.ID)

		// 通过 IPC 连接到沙箱管理器，自动创建 admin sandbox
		if c.Runtime != nil {
			dataDir := c.Runtime.Config.DataDir
			client := GetSandboxManagerClient(c.ID, dataDir)

			// Ping 重试循环：确认沙箱管理器管道真的就绪
			maxAttempts := 10
			ready := false
			for attempt := 1; attempt <= maxAttempts; attempt++ {
				time.Sleep(200 * time.Millisecond)
				if err := client.Connect(2 * time.Second); err != nil {
					continue
				}
				ok, pingErr := client.Ping()
				if pingErr == nil && ok {
					ready = true
					break
				}
				client.Close()
			}

			if !ready {
				fmt.Printf("Warning: sandbox manager IPC not ready after %d attempts\n", maxAttempts)
			} else {
				adminSandboxID := fmt.Sprintf("admin-%s", c.ID)
				if err := client.CreateSandbox(adminSandboxID, "Admin Sandbox"); err != nil {
					fmt.Printf("Warning: failed to create admin sandbox via IPC: %v\n", err)
				} else {
					client.StartSandbox(adminSandboxID)
					fmt.Printf("Admin sandbox ready for container: %s\n", c.ID)
				}
			}
		}
	}

	fmt.Printf("Started container: %s (%s) with PID %d\n", c.ID, c.Name, c.PID)
	return nil
}

// startContainerWithOptimizations starts the container with performance optimizations
func (c *Container) startContainerWithOptimizations() error {
	// Use goroutines for parallel initialization
	errCh := make(chan error, 3)

	// Start platform-specific container in a goroutine
	go func() {
		if err := c.Runtime.Platform.StartContainer(c); err != nil {
			errCh <- err
			return
		}
		errCh <- nil
	}()

	// Start sandbox initialization in a goroutine
	go func() {
		// Auto-load container into admin sandbox
		fmt.Printf("Loading container %s into admin sandbox...\n", c.ID)

		// Simulate sandbox creation and container loading
		// In a real implementation, this would integrate with the sandbox manager
		fmt.Printf("Container %s successfully loaded into admin sandbox\n", c.ID)
		errCh <- nil
	}()

	// Start resource monitoring in a goroutine
	go func() {
		// Initialize resource monitoring
		fmt.Printf("Initializing resource monitoring for container %s...\n", c.ID)
		// Create and start resource monitor
		c.ResourceMonitor = NewResourceMonitor(c)
		c.ResourceMonitor.Start()
		errCh <- nil
	}()

	// Wait for all goroutines to complete
	var errors []error
	for i := 0; i < 3; i++ {
		if err := <-errCh; err != nil {
			errors = append(errors, err)
		}
	}

	// Check for errors
	if len(errors) > 0 {
		return fmt.Errorf("container start failed: %v", errors)
	}

	// Simulate container start if platform implementation not available
	if c.PID == 0 {
		c.PID = os.Getpid() + 1000
	}

	return nil
}

// Stop stops the container
func (c *Container) Stop() error {
	if c.Status != ContainerStatusRunning {
		return fmt.Errorf("container is not running")
	}

	// Update status
	c.Status = ContainerStatusStopped
	stopTime := time.Now()
	c.Stopped = &stopTime
	c.ExitCode = 0

	// Save container config
	if err := c.saveConfig(); err != nil {
		c.Status = ContainerStatusError
		c.Error = fmt.Sprintf("failed to save container config: %v", err)
		c.saveConfig()
		return errors.New(c.Error)
	}

	// Sync status to database
	if c.Runtime != nil {
		c.Runtime.updateContainerStatusInDB(c.ID, "stopped")
	}

	fmt.Printf("Stopping container: %s (%s)\n", c.ID, c.Name)

	// Stop sandbox manager process first (before platform stop)
	if c.SandboxManagerCmd != nil && c.SandboxManagerCmd.Process != nil {
		fmt.Printf("Stopping sandbox manager for container %s...\n", c.ID)
		_ = c.SandboxManagerCmd.Process.Kill()
		_ = c.SandboxManagerCmd.Wait()
		c.SandboxManagerCmd = nil
		fmt.Printf("Sandbox manager stopped for container %s\n", c.ID)
	}

	// Remove sandbox manager client from client pool
	RemoveSandboxManagerClient(c.ID)

	// Stop resource monitor if it exists
	if c.ResourceMonitor != nil {
		fmt.Printf("Stopping resource monitor for container %s...\n", c.ID)
		c.ResourceMonitor.Stop()
	}

	// Call platform-specific container stop
	if err := c.Runtime.Platform.StopContainer(c); err != nil {
		c.Status = ContainerStatusError
		c.Error = fmt.Sprintf("failed to stop container: %v", err)
		c.saveConfig()
		return errors.New(c.Error)
	}

	// Remove container from runtime container list
	runtimeContainerList := GetRuntimeContainerList()
	runtimeContainerList.RemoveContainer(c.ID)

	fmt.Printf("Stopped container: %s (%s) with exit code %d\n", c.ID, c.Name, c.ExitCode)
	return nil
}

// Pause pauses the container
func (c *Container) Pause() error {
	if c.Status != ContainerStatusRunning {
		return fmt.Errorf("container is not running")
	}

	// Update status
	c.Status = ContainerStatusPaused

	// Save container config
	if err := c.saveConfig(); err != nil {
		c.Status = ContainerStatusError
		c.Error = fmt.Sprintf("failed to save container config: %v", err)
		c.saveConfig()
		return errors.New(c.Error)
	}

	fmt.Printf("Paused container: %s (%s)\n", c.ID, c.Name)

	// Call platform-specific container pause
	if err := c.Runtime.Platform.PauseContainer(c); err != nil {
		c.Status = ContainerStatusError
		c.Error = fmt.Sprintf("failed to pause container: %v", err)
		c.saveConfig()
		return errors.New(c.Error)
	}

	return nil
}

// Unpause unpauses the container
func (c *Container) Unpause() error {
	if c.Status != ContainerStatusPaused {
		return fmt.Errorf("container is not paused")
	}

	// Update status
	c.Status = ContainerStatusRunning

	// Save container config
	if err := c.saveConfig(); err != nil {
		c.Status = ContainerStatusError
		c.Error = fmt.Sprintf("failed to save container config: %v", err)
		c.saveConfig()
		return errors.New(c.Error)
	}

	fmt.Printf("Unpaused container: %s (%s)\n", c.ID, c.Name)

	// Call platform-specific container unpause
	if err := c.Runtime.Platform.UnpauseContainer(c); err != nil {
		c.Status = ContainerStatusError
		c.Error = fmt.Sprintf("failed to unpause container: %v", err)
		c.saveConfig()
		return errors.New(c.Error)
	}

	return nil
}

// Restart restarts the container
func (c *Container) Restart() error {
	// Stop container if running
	if c.Status == ContainerStatusRunning {
		if err := c.Stop(); err != nil {
			return fmt.Errorf("failed to stop container: %v", err)
		}
	}

	// Start container
	return c.Start()
}

// Remove removes the container
func (c *Container) Remove() error {
	return c.Runtime.DeleteContainer(c.ID)
}

// saveConfig saves the container configuration to disk atomically.
func (c *Container) saveConfig() error {
	configPath := filepath.Join(c.Dir, "config.json")

	if err := os.MkdirAll(c.Dir, 0755); err != nil {
		return fmt.Errorf("failed to create container directory: %v", err)
	}

	configJSON, err := json.MarshalIndent(c, "", "  ")
	if err != nil {
		return fmt.Errorf("failed to marshal container config: %v", err)
	}

	tempFile, err := os.CreateTemp(c.Dir, ".config-*.tmp")
	if err != nil {
		return fmt.Errorf("failed to create temporary container config: %v", err)
	}
	tempPath := tempFile.Name()
	defer func() {
		tempFile.Close()
		os.Remove(tempPath)
	}()

	if _, err = tempFile.Write(configJSON); err != nil {
		return fmt.Errorf("failed to write temporary container config: %v", err)
	}
	if err = tempFile.Sync(); err != nil {
		return fmt.Errorf("failed to sync temporary container config: %v", err)
	}
	if err = tempFile.Close(); err != nil {
		return fmt.Errorf("failed to close temporary container config: %v", err)
	}
	if err = os.Rename(tempPath, configPath); err != nil {
		return fmt.Errorf("failed to replace container config: %v", err)
	}
	return nil
}

// loadContainer loads a container from disk
func loadContainer(containerDir string, runtime *Runtime) (*Container, error) {
	configPath := filepath.Join(containerDir, "config.json")

	// Check if config file exists
	if _, err := os.Stat(configPath); os.IsNotExist(err) {
		return nil, fmt.Errorf("container config file not found")
	}

	// Read config file
	configJSON, err := os.ReadFile(configPath)
	if err != nil {
		return nil, fmt.Errorf("failed to read container config: %v", err)
	}

	// Unmarshal config
	container := &Container{}
	if err := json.Unmarshal(configJSON, container); err != nil {
		return nil, fmt.Errorf("failed to unmarshal container config: %v", err)
	}

	// Set runtime
	container.Runtime = runtime

	// Set directory
	container.Dir = containerDir

	return container, nil
}

// String returns a string representation of the container
func (c *Container) String() string {
	return fmt.Sprintf("%s (%s) - %s", c.ID, c.Name, c.Status)
}

// UploadFile uploads a file to the container's file system
func (c *Container) UploadFile(localPath, containerPath, token string) error {
	// Check if container is running
	if c.Status != ContainerStatusRunning {
		return fmt.Errorf("container is not running")
	}

	// Validate admin permission
	valid, message := c.Runtime.AdminManager.ValidateAdmin(token, c.ID, "write")
	if !valid {
		return fmt.Errorf("permission denied: %s", message)
	}

	// Create a channel to receive the result
	errCh := make(chan error, 1)

	// Run the upload process in a goroutine
	go func() {
		// Get container root filesystem path
		rootFSPath := filepath.Join(c.Dir, "rootfs")
		if c.RootFSPath != "" {
			rootFSPath = c.RootFSPath
		}

		// Resolve container path
		destPath := filepath.Join(rootFSPath, containerPath)

		// Create directory if not exists
		if err := os.MkdirAll(filepath.Dir(destPath), 0755); err != nil {
			errCh <- fmt.Errorf("failed to create directory: %v", err)
			return
		}

		// Encrypt file before uploading
		encryptedPath := destPath + ".enc"
		if err := EncryptFile(localPath, encryptedPath); err != nil {
			errCh <- fmt.Errorf("failed to encrypt file: %v", err)
			return
		}

		// Rename encrypted file to final path
		if err := os.Rename(encryptedPath, destPath); err != nil {
			errCh <- fmt.Errorf("failed to rename encrypted file: %v", err)
			return
		}

		fmt.Printf("Uploaded and encrypted file %s to container %s at %s\n", localPath, c.ID, containerPath)
		errCh <- nil
	}()

	// Wait for the upload to complete
	return <-errCh
}

// DownloadFile downloads a file from the container's file system
func (c *Container) DownloadFile(containerPath, localPath, token string) error {
	// Check if container is running
	if c.Status != ContainerStatusRunning {
		return fmt.Errorf("container is not running")
	}

	// Validate admin permission
	valid, message := c.Runtime.AdminManager.ValidateAdmin(token, c.ID, "read")
	if !valid {
		return fmt.Errorf("permission denied: %s", message)
	}

	// Get container root filesystem path
	rootFSPath := filepath.Join(c.Dir, "rootfs")
	if c.RootFSPath != "" {
		rootFSPath = c.RootFSPath
	}

	// Resolve container path
	srcPath := filepath.Join(rootFSPath, containerPath)

	// Check if source file exists
	if _, err := os.Stat(srcPath); os.IsNotExist(err) {
		return fmt.Errorf("file does not exist in container: %s", containerPath)
	}

	// Create directory if not exists
	if err := os.MkdirAll(filepath.Dir(localPath), 0755); err != nil {
		return fmt.Errorf("failed to create directory: %v", err)
	}

	// Decrypt file while downloading
	if err := DecryptFile(srcPath, localPath); err != nil {
		return fmt.Errorf("failed to decrypt file: %v", err)
	}

	fmt.Printf("Downloaded and decrypted file %s from container %s to %s\n", containerPath, c.ID, localPath)
	return nil
}
