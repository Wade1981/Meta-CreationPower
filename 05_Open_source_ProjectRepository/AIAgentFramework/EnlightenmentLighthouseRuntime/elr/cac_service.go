package elr

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"sync"

	"elr.local/cac"
	"elr.local/egress"
)

// CACService 将独立状态机接入容器状态文件、审计文件和出网门控。
type CACService struct {
	mu             sync.Mutex
	runtime        *Runtime
	egress         *egress.Manager
	isolationLevel string
}

// NewCACService 创建运行时 CAC 服务。出网门控不可用时迁移一律 fail-closed。
func NewCACService(runtime *Runtime) *CACService {
	platformProvider := GetSandboxProvider()
	service := newCACService(runtime, newEgressManager(runtime), string(platformProvider.Capabilities().IsolationLevel))
	// 熔断器复用同一个 CAC 服务冻结容器，避免另起一套出网代理
	registerCircuitBreaker(runtime, service)
	return service
}

func newCACService(runtime *Runtime, manager *egress.Manager, isolationLevel string) *CACService {
	return &CACService{
		runtime:        runtime,
		egress:         manager,
		isolationLevel: isolationLevel,
	}
}

// State 查询容器舱门状态，不下发出网策略。
func (s *CACService) State(containerID string) (cac.Snapshot, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	container, err := s.runtime.GetContainer(containerID)
	if err != nil {
		return cac.Snapshot{}, err
	}
	return s.currentSnapshot(container), nil
}

// Transition 执行一次容器舱门迁移。
func (s *CACService) Transition(ctx context.Context, containerID string, event cac.Event, allowlist []string, rules []cac.RuleDef) (cac.Snapshot, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	container, err := s.runtime.GetContainer(containerID)
	if err != nil {
		return cac.Snapshot{}, err
	}
	current := s.currentSnapshot(container)
	machine := cac.NewMachine(
		container.ID,
		current,
		&cacPolicyApplier{containerID: container.ID, manager: s.egress},
		&containerCACStore{container: container},
		&cacFileAudit{containerDir: container.Dir},
	)
	snapshot, err := machine.Transition(ctx, event, cac.TransitionOptions{
		Allowlist:      allowlist,
		Rules:          rules,
		IsolationLevel: s.isolationLevel,
	})
	// 即使审计阶段返回错误，只要快照已提交，也必须同步内存状态。
	container.CAC = snapshot.Clone()
	return snapshot, err
}

func (s *CACService) currentSnapshot(container *Container) cac.Snapshot {
	snapshot := container.CAC.Clone()
	if snapshot.State == "" {
		snapshot = cac.InitialSnapshot(s.isolationLevel)
		snapshot.UpdatedAt = container.Created
	}
	if snapshot.IsolationLevel == "" {
		snapshot.IsolationLevel = s.isolationLevel
	}
	return snapshot
}

type cacPolicyApplier struct {
	containerID string
	manager     *egress.Manager
}

func (a *cacPolicyApplier) ApplyPolicy(ctx context.Context, policy cac.EgressPolicy) error {
	if a.manager == nil {
		return fmt.Errorf("current platform has no egress manager; refusing CAC transition")
	}
	if err := ctx.Err(); err != nil {
		return err
	}
	_, err := a.manager.Apply(ctx, a.containerID, egress.Policy{
		DefaultDeny:    policy.DefaultDeny,
		Allowlist:      append([]string(nil), policy.Allowlist...),
		DNSDeny:        policy.DNSDeny,
		ManagementDeny: policy.ManagementDeny,
		Version:        policy.Version,
		Rules:          toEgressRules(policy.Rules),
	})
	return err
}

// toEgressRules 把 provider 无关规则映射为数据面规则；语义一一对应，不做改写。
func toEgressRules(rules []cac.RuleDef) egress.RuleSet {
	if len(rules) == 0 {
		return nil
	}
	result := make(egress.RuleSet, len(rules))
	for index, rule := range rules {
		result[index] = egress.Rule{
			Name: rule.Name,
			Match: egress.Match{
				Scheme: rule.Match.Scheme,
				Port:   rule.Match.Port,
				SNI:    rule.Match.SNI,
				Host:   rule.Match.Host,
				Method: append([]string(nil), rule.Match.Method...),
				Path:   rule.Match.Path,
			},
			Action: egress.Action{Allow: rule.Action.Allow},
		}
	}
	return result
}

type containerCACStore struct {
	container *Container
}

func (s *containerCACStore) Save(ctx context.Context, snapshot cac.Snapshot) error {
	if err := ctx.Err(); err != nil {
		return err
	}
	// 先在副本上持久化，失败时不污染运行时容器对象。
	clone := *s.container
	clone.CAC = snapshot.Clone()
	return clone.saveConfig()
}

type cacFileAudit struct {
	containerDir string
}

func (a *cacFileAudit) AppendAudit(ctx context.Context, event cac.AuditEvent) error {
	if err := ctx.Err(); err != nil {
		return err
	}
	data, err := json.Marshal(event)
	if err != nil {
		return fmt.Errorf("marshal CAC audit event: %w", err)
	}
	file, err := os.OpenFile(filepath.Join(a.containerDir, "cac-audit.jsonl"), os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0600)
	if err != nil {
		return fmt.Errorf("open CAC audit file: %w", err)
	}
	defer file.Close()
	if _, err = file.Write(append(data, '\n')); err != nil {
		return fmt.Errorf("append CAC audit event: %w", err)
	}
	if err = file.Sync(); err != nil {
		return fmt.Errorf("sync CAC audit event: %w", err)
	}
	return nil
}
