package egress

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"sync"
	"time"
)

// ErrOSEnforcement 表示平台层策略下发失败，调用方必须保持 CAC 原态。
var ErrOSEnforcement = errors.New("egress: os enforcement failed")

// Target 单个容器的门控目标（由 elr 层解析）。
type Target struct {
	ContainerID string
	WorkDir     string
	Executable  string       // 每容器独立沙箱二进制，防火墙按此路径封堵
	CgroupPath  string       // Linux cgroup v2 路径
	Seatbelt    string       // macOS seatbelt 配置文件路径
	Credentials []Credential // 凭证注入规则；值只在宿主环境变量中
}

// OSProvider 平台层强制手段。
type OSProvider interface {
	Name() string
	Apply(containerID string, target Target, policy Policy) error
	Remove(containerID string) error
}

// Runner 命令执行抽象，便于单元测试。
type Runner interface {
	Run(name string, args ...string) ([]byte, error)
}

// ExecRunner 真实命令执行。
type ExecRunner struct{}

// Run 执行命令并返回合并输出。
func (ExecRunner) Run(name string, args ...string) ([]byte, error) {
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	command := exec.CommandContext(ctx, name, args...)
	return command.CombinedOutput()
}

// Endpoint 写入容器目录的代理端点信息，供沙箱内进程使用。
type Endpoint struct {
	Proxy     string    `json:"proxy"`
	Version   string    `json:"policy_version"`
	UpdatedAt time.Time `json:"updated_at"`
}

const endpointFileName = "egress.json"

type running struct {
	proxy       *Proxy
	addr        string
	policy      Policy
	credentials []Credential
}

// Manager 编排“每容器代理 + 平台强制”两条腿。
type Manager struct {
	mu       sync.Mutex
	provider OSProvider
	resolve  func(containerID string) (Target, error)
	audit    AuditFunc
	proxies  map[string]*running
}

// NewManager 创建管理器；provider 为空时所有下发都会失败（fail-closed）。
func NewManager(provider OSProvider, resolve func(string) (Target, error), audit AuditFunc) *Manager {
	return &Manager{
		provider: provider,
		resolve:  resolve,
		audit:    audit,
		proxies:  make(map[string]*running),
	}
}

// Apply 启动/更新代理并下发平台策略。
// 任一步失败都会回滚代理策略并返回错误，保证 CAC 状态不迁移。
func (m *Manager) Apply(ctx context.Context, containerID string, policy Policy) (string, error) {
	if err := ctx.Err(); err != nil {
		return "", err
	}
	if m.provider == nil {
		return "", fmt.Errorf("%w: no os provider for current platform", ErrOSEnforcement)
	}
	target, err := m.resolve(containerID)
	if err != nil {
		return "", fmt.Errorf("%w: %v", ErrOSEnforcement, err)
	}
	if target.Executable == "" {
		return "", fmt.Errorf("%w: container %s has no per-container sandbox executable", ErrOSEnforcement, containerID)
	}

	m.mu.Lock()
	defer m.mu.Unlock()

	policy = policy.Normalize()
	current, exists := m.proxies[containerID]
	created := false
	if !exists {
		proxy := NewProxy(containerID, m.audit)
		addr, startErr := proxy.Start()
		if startErr != nil {
			return "", fmt.Errorf("%w: start egress proxy: %v", ErrOSEnforcement, startErr)
		}
		current = &running{proxy: proxy, addr: addr, policy: DenyAll("cac-0")}
		m.proxies[containerID] = current
		created = true
	}

	previous := current.policy
	previousCredentials := current.credentials
	current.proxy.UpdatePolicy(policy)
	current.proxy.SetCredentials(target.Credentials)

	if err = m.provider.Apply(containerID, target, policy); err != nil {
		current.proxy.UpdatePolicy(previous)
		current.proxy.SetCredentials(previousCredentials)
		if created {
			_ = current.proxy.Close()
			delete(m.proxies, containerID)
		}
		return "", fmt.Errorf("%w: %v", ErrOSEnforcement, err)
	}

	current.policy = policy
	current.credentials = append([]Credential(nil), target.Credentials...)
	if writeErr := writeEndpoint(target.WorkDir, Endpoint{Proxy: current.addr, Version: policy.Version, UpdatedAt: time.Now().UTC()}); writeErr != nil {
		// 平台策略已生效，端点文件失败不改变门控结果，但需要显式暴露。
		return current.addr, fmt.Errorf("egress: policy applied but endpoint write failed: %w", writeErr)
	}
	return current.addr, nil
}

// Remove 撤销平台策略并停止代理。
func (m *Manager) Remove(ctx context.Context, containerID string) error {
	if err := ctx.Err(); err != nil {
		return err
	}
	m.mu.Lock()
	defer m.mu.Unlock()

	target, resolveErr := m.resolve(containerID)
	var providerErr error
	if m.provider != nil {
		providerErr = m.provider.Remove(containerID)
	}
	if current, ok := m.proxies[containerID]; ok {
		_ = current.proxy.Close()
		delete(m.proxies, containerID)
	}
	if resolveErr == nil && target.WorkDir != "" {
		_ = os.Remove(filepath.Join(target.WorkDir, endpointFileName))
	}
	if providerErr != nil {
		return fmt.Errorf("%w: %v", ErrOSEnforcement, providerErr)
	}
	return nil
}

// ProxyAddress 返回容器代理地址；未启动时为空。
func (m *Manager) ProxyAddress(containerID string) string {
	m.mu.Lock()
	defer m.mu.Unlock()
	if current, ok := m.proxies[containerID]; ok {
		return current.addr
	}
	return ""
}

// ApplyPolicy 供测试观察代理当前策略。
func (m *Manager) ApplyPolicy(containerID string) (Policy, bool) {
	m.mu.Lock()
	defer m.mu.Unlock()
	if current, ok := m.proxies[containerID]; ok {
		return current.policy, true
	}
	return Policy{}, false
}

// ProviderName 返回当前平台 provider 名称。
func (m *Manager) ProviderName() string {
	if m.provider == nil {
		return "none"
	}
	return m.provider.Name()
}

func writeEndpoint(workDir string, endpoint Endpoint) error {
	if workDir == "" {
		return nil
	}
	if err := os.MkdirAll(workDir, 0o755); err != nil {
		return err
	}
	data, err := json.MarshalIndent(endpoint, "", "  ")
	if err != nil {
		return err
	}
	temp, err := os.CreateTemp(workDir, ".egress-*.tmp")
	if err != nil {
		return err
	}
	tempPath := temp.Name()
	defer os.Remove(tempPath)
	if _, err = temp.Write(data); err != nil {
		temp.Close()
		return err
	}
	if err = temp.Close(); err != nil {
		return err
	}
	return os.Rename(tempPath, filepath.Join(workDir, endpointFileName))
}

// ReadEndpoint 读取容器目录中的代理端点信息。
func ReadEndpoint(workDir string) (Endpoint, error) {
	var endpoint Endpoint
	data, err := os.ReadFile(filepath.Join(workDir, endpointFileName))
	if err != nil {
		return endpoint, err
	}
	err = json.Unmarshal(data, &endpoint)
	return endpoint, err
}
