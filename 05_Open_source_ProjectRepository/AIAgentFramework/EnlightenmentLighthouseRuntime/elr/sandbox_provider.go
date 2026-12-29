package elr

import (
	"sync"
	"time"
)

// IsolationLevel 沙箱隔离等级
// L1: 基础文件系统隔离（最低兜底，仅用于开发调试）
// L2: 进程级隔离（Windows Job Object/AppContainer、macOS seatbelt）
// L3: 命名空间级隔离（Linux user namespace + cgroup）
// L4: 硬件级隔离（KVM MicroVM，独立 Guest Kernel）
type IsolationLevel string

const (
	IsolationLevelL1 IsolationLevel = "L1"
	IsolationLevelL2 IsolationLevel = "L2"
	IsolationLevelL3 IsolationLevel = "L3"
	IsolationLevelL4 IsolationLevel = "L4"
)

// Capabilities 沙箱能力探测结果
// 原则：诚实披露——当前生效能力与硬件可达能力分开声明，缺失能力必须在 Notes 中显式标注
type Capabilities struct {
	Platform            string         `json:"platform"`             // windows / linux / darwin
	IsolationLevel      IsolationLevel `json:"isolation_level"`      // 当前生效隔离等级
	MaxIsolationLevel   IsolationLevel `json:"max_isolation_level"`  // 当前硬件可达最高隔离等级
	KVM                 bool           `json:"kvm"`                  // /dev/kvm 可用（硬件级隔离前提）
	Reflink             bool           `json:"reflink"`              // 数据目录所在文件系统支持 CoW 快照
	EBPF                bool           `json:"ebpf"`                 // eBPF 出网门控可用
	Snapshot            bool           `json:"snapshot"`             // 快照/回滚能力已接入
	EgressPolicy        bool           `json:"egress_policy"`        // 出网策略下发能力已接入
	CredentialInjection bool           `json:"credential_injection"` // 凭证代理注入能力已接入
	// SnapshotModes 平台实际支持的快照模式（full / fs-only）
	// 空表示不支持任何快照；Windows 目录级降级只声明 fs-only，不得标为 full
	SnapshotModes []string `json:"snapshot_modes,omitempty"`
	Notes         []string `json:"notes"` // 显式降级与缺失能力标注
}

// SandboxProvider 沙箱数据面提供者基础接口
// 所有平台必须实现能力声明；具体隔离、出网、快照能力通过下方的可选接口扩展
type SandboxProvider interface {
	Name() string
	Capabilities() Capabilities
}

// EgressPolicy 出网策略（P1 舱门状态机使用，fail-closed 事务的下发对象）
type EgressPolicy struct {
	DefaultDeny    bool     `json:"default_deny"`    // deny_all：默认全拒绝
	Allowlist      []string `json:"allowlist"`       // 白名单域名 / SNI
	DNSDeny        bool     `json:"dns_deny"`        // DNS 53 全丢
	ManagementDeny bool     `json:"management_deny"` // ROOT_LOCK：管理通道亦拒绝
	Version        string   `json:"version"`         // 策略版本（审计链使用）
}

// EgressProvider 出网门控可选接口（P1/P2 实现）
// 实现要求：下发失败必须返回错误，由调用方保证状态不迁移（fail-closed）
type EgressProvider interface {
	ApplyEgressPolicy(containerID string, policy *EgressPolicy) error
	RemoveEgressPolicy(containerID string) error
}

// SnapshotProvider 快照/回滚可选接口（P3 实现）
type SnapshotProvider interface {
	Snapshot(containerID string) (snapshotID string, err error)
	Rollback(snapshotID string) error
}

// SnapshotMode 快照模式
// full: 文件系统 + 容器配置/运行参数，可原地回滚
// fs-only: 仅文件系统，只能派生新沙箱（派生即冷启动），不可回滚
type SnapshotMode string

const (
	SnapshotModeFull   SnapshotMode = "full"
	SnapshotModeFSOnly SnapshotMode = "fs-only"
)

// SnapshotOptions 创建快照的参数
type SnapshotOptions struct {
	Name       string       `json:"name,omitempty"`
	Mode       SnapshotMode `json:"mode"`
	TTLSeconds int64        `json:"ttl_seconds"` // 0 表示不过期
}

// SnapshotInfo 快照元数据
type SnapshotInfo struct {
	ID        string       `json:"id"`
	Parent    string       `json:"parent,omitempty"`
	Container string       `json:"container"`
	Mode      SnapshotMode `json:"mode"`
	CreatedAt time.Time    `json:"created_at"`
	ExpiresAt *time.Time   `json:"expires_at,omitempty"`
	SizeBytes int64        `json:"size_bytes"`
	State     string       `json:"state"` // creating / ready / failed / expired
}

// SnapshotManager 扩展快照接口（平台实现可选，与 SnapshotProvider 并存不替换）
// 语义四要素：
//  1. 生命周期独立：源沙箱删除后快照仍可派生新沙箱；
//  2. TTL 过期：过期后不可派生或回滚，已派生的沙箱继续运行，物理回收需等引用释放；
//  3. 双模式：仅 full 可回滚，fs-only 只能派生；
//  4. 回滚约束：容器 ID 不变，卷挂载与快照时不一致即拒绝。
type SnapshotManager interface {
	CreateSnapshot(containerID string, opts SnapshotOptions) (SnapshotInfo, error)
	RestoreSnapshot(snapshotID string) (containerID string, err error)
	RollbackTo(snapshotID string) error
	DeleteSnapshot(snapshotID string) error
	ListSnapshots(containerID string) ([]SnapshotInfo, error)
	// CleanupExpired 回收已过期且无存活派生的快照，返回被物理回收的快照 ID
	CleanupExpired(now time.Time) (reclaimed []string, err error)
}

var (
	providerOnce sync.Once
	provider     SandboxProvider
)

// GetSandboxProvider 获取当前平台的沙箱提供者
func GetSandboxProvider() SandboxProvider {
	providerOnce.Do(func() {
		provider = newPlatformProvider()
	})
	return provider
}
