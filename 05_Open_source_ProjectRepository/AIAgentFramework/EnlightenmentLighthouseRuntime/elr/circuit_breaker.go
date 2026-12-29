package elr

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"sync"
	"time"

	"elr.local/cac"
	"elr.local/egress"
)

// 熔断相关错误：区分"未接线""基线缺失"与其他内部故障
var (
	ErrCircuitNotArmed        = errors.New("circuit: breaker is not configured")
	ErrCircuitBaselineMissing = errors.New("circuit: baseline snapshot S0 missing")
)

const circuitAuditFileName = "circuit-audit.jsonl"

// CircuitReason 熔断触发原因（P3 任务 2 的事件分类）
type CircuitReason string

const (
	CircuitReasonEgressHighRisk CircuitReason = "egress_high_risk" // 命中显式拒绝规则的高危出网尝试
	CircuitReasonEgressBurst    CircuitReason = "egress_burst"     // 窗口内出网拒绝次数突破阈值
	CircuitReasonResourceBreach CircuitReason = "resource_breach"  // 资源阈值突破
	CircuitReasonAuditAnomaly   CircuitReason = "audit_anomaly"    // 审计链异常
	CircuitReasonManual         CircuitReason = "manual"           // 人工或外部守护强制触发
)

// CircuitPolicy 自动触发阈值：显式拒绝规则命中立即熔断，其余按窗口内拒绝次数累计
type CircuitPolicy struct {
	DenyThreshold int           // 窗口内出网拒绝次数阈值，<=0 表示不按次数触发
	Window        time.Duration // 计数窗口
}

// DefaultCircuitPolicy 默认阈值：一分钟内 5 次出网拒绝即熔断
func DefaultCircuitPolicy() CircuitPolicy {
	return CircuitPolicy{DenyThreshold: 5, Window: time.Minute}
}

// CircuitEvent 熔断触发事件
type CircuitEvent struct {
	ContainerID string        `json:"container_id"`
	Reason      CircuitReason `json:"reason"`
	Trigger     string        `json:"trigger"` // observe / manual
	Rule        string        `json:"rule,omitempty"`
	Detail      string        `json:"detail,omitempty"`
	At          time.Time     `json:"at"`
}

// CircuitStep 熔断单步结果，供审计与失败定位
type CircuitStep struct {
	Name   string `json:"name"`   // freeze / evidence / rollback
	Status string `json:"status"` // ok / failed / skipped
	Detail string `json:"detail,omitempty"`
}

// CircuitResult 熔断结果；Degraded 表示已冻结但未能回滚到 S₀
type CircuitResult struct {
	ContainerID string        `json:"container_id"`
	Reason      CircuitReason `json:"reason"`
	Trigger     string        `json:"trigger"`
	Froze       bool          `json:"froze"`
	Evidence    string        `json:"evidence,omitempty"`
	Baseline    string        `json:"baseline,omitempty"`
	RolledBack  bool          `json:"rolled_back"`
	Degraded    bool          `json:"degraded"`
	Steps       []CircuitStep `json:"steps"`
	At          time.Time     `json:"at"`
}

// CircuitAuditEvent 熔断审计事件（circuit-audit.jsonl）
type CircuitAuditEvent struct {
	CircuitResult
	Rule  string `json:"rule,omitempty"`
	Error string `json:"error,omitempty"`
}

// CircuitBreaker 事件级熔断：冻结 → 证据快照 → 回滚到 S₀
// 顺序不可交换：未冻结则不动文件；未取证则不回滚，避免破坏现场。
type CircuitBreaker struct {
	mu        sync.Mutex
	runtime   *Runtime
	freeze    func(ctx context.Context, containerID string) error
	snapshots SnapshotManager
	policy    CircuitPolicy
	denies    map[string][]time.Time
	tripping  map[string]bool
	now       func() time.Time
	launch    func(func())
}

// NewCircuitBreaker 组装熔断器；freeze 由调用方提供（生产为 CAC 迁移到 ROOT_LOCK）
func NewCircuitBreaker(runtime *Runtime, snapshots SnapshotManager, freeze func(ctx context.Context, containerID string) error, policy CircuitPolicy) *CircuitBreaker {
	return &CircuitBreaker{
		runtime:   runtime,
		freeze:    freeze,
		snapshots: snapshots,
		policy:    policy,
		denies:    make(map[string][]time.Time),
		tripping:  make(map[string]bool),
		now:       time.Now,
		launch:    func(run func()) { go run() },
	}
}

// EnsureBaseline 建立 S₀ 基线快照；已存在最早一条 full 快照时直接复用
func (b *CircuitBreaker) EnsureBaseline(containerID string) (SnapshotInfo, error) {
	if b == nil {
		return SnapshotInfo{}, ErrCircuitNotArmed
	}
	if containerID == "" {
		return SnapshotInfo{}, errors.New("circuit: container_id is required")
	}
	if existing, err := b.baseline(containerID); err == nil {
		return existing, nil
	} else if !errors.Is(err, ErrCircuitBaselineMissing) {
		return SnapshotInfo{}, err
	}
	return b.createSnapshot(containerID, SnapshotModeFull)
}

// Trip 执行一次熔断，返回逐步结果；失败时调用方必须按 fail-closed 处置（保持冻结）
func (b *CircuitBreaker) Trip(ctx context.Context, event CircuitEvent) (CircuitResult, error) {
	if b == nil {
		return CircuitResult{}, ErrCircuitNotArmed
	}
	if event.ContainerID == "" {
		return CircuitResult{}, errors.New("circuit: container_id is required")
	}
	if event.Reason == "" {
		event.Reason = CircuitReasonManual
	}
	if event.Trigger == "" {
		event.Trigger = "manual"
	}
	at := b.now()
	if event.At.IsZero() {
		event.At = at
	}

	b.mu.Lock()
	if b.tripping[event.ContainerID] {
		b.mu.Unlock()
		// 同一容器已在熔断流程中，重复事件不再叠加回滚
		return CircuitResult{ContainerID: event.ContainerID, Reason: event.Reason, Trigger: event.Trigger, At: at}, nil
	}
	b.tripping[event.ContainerID] = true
	b.mu.Unlock()
	defer func() {
		b.mu.Lock()
		delete(b.tripping, event.ContainerID)
		b.mu.Unlock()
	}()

	result := CircuitResult{ContainerID: event.ContainerID, Reason: event.Reason, Trigger: event.Trigger, At: at}
	if _, err := b.runtime.GetContainer(event.ContainerID); err != nil {
		return result, b.finish(result, event, fmt.Errorf("circuit: container %s: %w", event.ContainerID, err))
	}

	// 1. 冻结：失败即终止，不取证、不回滚
	if b.freeze == nil {
		result.Steps = append(result.Steps, CircuitStep{Name: "freeze", Status: "failed", Detail: "freeze callback is not configured"})
		return result, b.finish(result, event, errors.New("circuit: freeze callback is not configured"))
	}
	if err := b.freeze(ctx, event.ContainerID); err != nil {
		result.Steps = append(result.Steps, CircuitStep{Name: "freeze", Status: "failed", Detail: err.Error()})
		return result, b.finish(result, event, fmt.Errorf("circuit: freeze: %w", err))
	}
	result.Froze = true
	result.Steps = append(result.Steps, CircuitStep{Name: "freeze", Status: "ok"})

	// 2. 证据快照：取证失败即停止，保留现场等待人工处置
	evidence, err := b.createSnapshot(event.ContainerID, SnapshotModeFull)
	if err != nil {
		result.Steps = append(result.Steps, CircuitStep{Name: "evidence", Status: "failed", Detail: err.Error()})
		return result, b.finish(result, event, fmt.Errorf("circuit: evidence snapshot: %w", err))
	}
	result.Evidence = evidence.ID
	result.Steps = append(result.Steps, CircuitStep{Name: "evidence", Status: "ok", Detail: evidence.ID})

	// 3. 回滚到 S₀：基线缺失或平台不支持回滚时保持冻结并降级上报
	baseline, err := b.baselineExcept(event.ContainerID, evidence.ID)
	if err != nil {
		result.Degraded = true
		result.Steps = append(result.Steps, CircuitStep{Name: "rollback", Status: "skipped", Detail: err.Error()})
		return result, b.finish(result, event, err)
	}
	result.Baseline = baseline.ID
	if err := b.snapshots.RollbackTo(baseline.ID); err != nil {
		result.Degraded = true
		result.Steps = append(result.Steps, CircuitStep{Name: "rollback", Status: "failed", Detail: err.Error()})
		return result, b.finish(result, event, fmt.Errorf("circuit: rollback to %s: %w", baseline.ID, err))
	}
	result.RolledBack = true
	result.Steps = append(result.Steps, CircuitStep{Name: "rollback", Status: "ok", Detail: baseline.ID})
	return result, b.finish(result, event, nil)
}

// Observe 消费出网裁决事件，返回是否触发熔断
// 显式拒绝规则命中视为高危尝试立即触发；其余拒绝按窗口计数，达到阈值后触发
func (b *CircuitBreaker) Observe(event egress.Event) bool {
	if b == nil || event.ContainerID == "" || event.Decision != egress.DecisionDeny {
		return false
	}
	now := b.now()
	if event.Rule != "" {
		b.trigger(CircuitEvent{
			ContainerID: event.ContainerID,
			Reason:      CircuitReasonEgressHighRisk,
			Trigger:     "observe",
			Rule:        event.Rule,
			Detail:      event.Method + " " + event.Host,
			At:          now,
		})
		return true
	}
	if b.policy.DenyThreshold <= 0 {
		return false
	}

	b.mu.Lock()
	cutoff := now.Add(-b.policy.Window)
	entries := b.denies[event.ContainerID]
	kept := entries[:0]
	for _, seen := range entries {
		if seen.After(cutoff) {
			kept = append(kept, seen)
		}
	}
	kept = append(kept, now)
	b.denies[event.ContainerID] = kept
	count := len(kept)
	if count >= b.policy.DenyThreshold {
		delete(b.denies, event.ContainerID)
	}
	b.mu.Unlock()

	if count < b.policy.DenyThreshold {
		return false
	}
	b.trigger(CircuitEvent{
		ContainerID: event.ContainerID,
		Reason:      CircuitReasonEgressBurst,
		Trigger:     "observe",
		Detail:      fmt.Sprintf("%d denies within %s", count, b.policy.Window),
		At:          now,
	})
	return true
}

// trigger 异步执行熔断：代理判定路径不得被冻结与克隆阻塞
func (b *CircuitBreaker) trigger(event CircuitEvent) {
	b.launch(func() {
		_, _ = b.Trip(context.Background(), event)
	})
}

// baseline 取最早一条 ready 的 full 快照作为 S₀（只有 full 可原地回滚）
func (b *CircuitBreaker) baseline(containerID string) (SnapshotInfo, error) {
	return b.baselineExcept(containerID, "")
}

// baselineExcept 排除本次取证快照：S₀ 必须是熔断发生前就存在的基线
func (b *CircuitBreaker) baselineExcept(containerID, excludeID string) (SnapshotInfo, error) {
	infos, err := b.snapshots.ListSnapshots(containerID)
	if err != nil {
		return SnapshotInfo{}, err
	}
	var earliest *SnapshotInfo
	for index := range infos {
		info := infos[index]
		if info.ID == excludeID || info.State != snapshotStateReady || info.Mode != SnapshotModeFull {
			continue
		}
		if earliest == nil || info.CreatedAt.Before(earliest.CreatedAt) {
			candidate := info
			earliest = &candidate
		}
	}
	if earliest == nil {
		return SnapshotInfo{}, fmt.Errorf("%w: container %s", ErrCircuitBaselineMissing, containerID)
	}
	return *earliest, nil
}

// createSnapshot 优先 full，平台不支持时降级 fs-only 并如实上报模式
func (b *CircuitBreaker) createSnapshot(containerID string, mode SnapshotMode) (SnapshotInfo, error) {
	info, err := b.snapshots.CreateSnapshot(containerID, SnapshotOptions{Mode: mode})
	if err == nil || mode != SnapshotModeFull || !errors.Is(err, ErrSnapshotModeUnsupported) {
		return info, err
	}
	return b.snapshots.CreateSnapshot(containerID, SnapshotOptions{Mode: SnapshotModeFSOnly})
}

// finish 写审计并返回原始错误，保证每个出口都有留痕
func (b *CircuitBreaker) finish(result CircuitResult, event CircuitEvent, cause error) error {
	audit := CircuitAuditEvent{CircuitResult: result, Rule: event.Rule}
	if cause != nil {
		audit.Error = cause.Error()
	}
	b.audit(audit)
	return cause
}

// audit 追加熔断审计事件；审计失败不影响熔断动作本身
func (b *CircuitBreaker) audit(event CircuitAuditEvent) {
	if b.runtime == nil || b.runtime.Config == nil || b.runtime.Config.DataDir == "" {
		return
	}
	data, err := json.Marshal(event)
	if err != nil {
		return
	}
	file, err := os.OpenFile(filepath.Join(b.runtime.Config.DataDir, circuitAuditFileName), os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o600)
	if err != nil {
		return
	}
	defer file.Close()
	_, _ = file.Write(append(data, '\n'))
}

var (
	circuitRegistry sync.Map // *Runtime -> *CircuitBreaker
	circuitServices sync.Map // *Runtime -> *CACService
	circuitArmMu    sync.Mutex
)

// registerCircuitBreaker 记录 CAC 服务并尽力接线熔断器
// 启动顺序上 NetworkManager 先于数据库初始化，因此未就绪时留待首次访问补挂
func registerCircuitBreaker(runtime *Runtime, service *CACService) {
	if runtime == nil || service == nil {
		return
	}
	circuitServices.Store(runtime, service)
	armCircuitBreaker(runtime, service)
}

// armCircuitBreaker 用快照管理器与 CAC 冻结能力组装熔断器；数据库未就绪返回 nil
func armCircuitBreaker(runtime *Runtime, service *CACService) *CircuitBreaker {
	snapshots, err := SnapshotManagerForRuntime(runtime)
	if err != nil {
		return nil
	}
	breaker := NewCircuitBreaker(runtime, snapshots, func(ctx context.Context, containerID string) error {
		_, err := service.Transition(ctx, containerID, cac.EventRootLock, nil, nil)
		return err
	}, DefaultCircuitPolicy())
	circuitRegistry.Store(runtime, breaker)
	return breaker
}

// circuitBreakerFor 取运行时对应的熔断器；未接线时尝试补挂一次，仍失败返回 nil
func circuitBreakerFor(runtime *Runtime) *CircuitBreaker {
	if runtime == nil {
		return nil
	}
	if value, ok := circuitRegistry.Load(runtime); ok {
		return value.(*CircuitBreaker)
	}
	circuitArmMu.Lock()
	defer circuitArmMu.Unlock()
	if value, ok := circuitRegistry.Load(runtime); ok {
		return value.(*CircuitBreaker)
	}
	service, ok := circuitServices.Load(runtime)
	if !ok {
		return nil
	}
	return armCircuitBreaker(runtime, service.(*CACService))
}
