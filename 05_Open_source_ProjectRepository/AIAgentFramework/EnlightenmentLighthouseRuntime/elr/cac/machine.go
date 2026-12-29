package cac

import (
	"context"
	"errors"
	"fmt"
	"sync"
	"time"
)

var (
	// ErrPolicyApply 表示策略下发失败，迁移必须保持原态。
	ErrPolicyApply = errors.New("cac: fail-closed policy apply failed")
	// ErrStatePersist 表示状态持久化失败，迁移必须保持原态。
	ErrStatePersist = errors.New("cac: state persistence failed")
	// ErrInvalidPolicy 表示策略本身非法，迁移必须在不触碰数据面的情况下拒绝。
	ErrInvalidPolicy = errors.New("cac: invalid egress policy")
)

// PolicyApplier 向平台数据面下发策略。
type PolicyApplier interface {
	ApplyPolicy(ctx context.Context, policy EgressPolicy) error
}

// StateStore 原子持久化已准备提交的舱门快照。
type StateStore interface {
	Save(ctx context.Context, snapshot Snapshot) error
}

// AuditSink 追加舱门审计事件。
type AuditSink interface {
	AppendAudit(ctx context.Context, event AuditEvent) error
}

// AuditEvent 舱门审计事件；Merkle 链在 P4 中接入。
type AuditEvent struct {
	ContainerID    string       `json:"container_id"`
	Event          Event        `json:"event"`
	From           State        `json:"from"`
	To             State        `json:"to,omitempty"`
	ResultState    State        `json:"result_state"`
	IsolationLevel string       `json:"isolation_level"`
	Policy         EgressPolicy `json:"policy"`
	Revision       uint64       `json:"revision"`
	Success        bool         `json:"success"`
	Error          string       `json:"error,omitempty"`
	Timestamp      time.Time    `json:"timestamp"`
}

// Machine 串行执行状态、策略和持久化事务。
type Machine struct {
	mu          sync.Mutex
	containerID string
	snapshot    Snapshot
	applier     PolicyApplier
	store       StateStore
	audit       AuditSink
	now         func() time.Time
}

// NewMachine 创建状态机。生产路径必须提供 applier、store 和 audit。
func NewMachine(containerID string, initial Snapshot, applier PolicyApplier, store StateStore, audit AuditSink) *Machine {
	if initial.State == "" {
		initial = InitialSnapshot(initial.IsolationLevel)
	}
	return &Machine{
		containerID: containerID,
		snapshot:    initial.Clone(),
		applier:     applier,
		store:       store,
		audit:       audit,
		now:         func() time.Time { return time.Now().UTC() },
	}
}

// Snapshot 返回当前已提交快照。
func (m *Machine) Snapshot() Snapshot {
	m.mu.Lock()
	defer m.mu.Unlock()
	return m.snapshot.Clone()
}

// Transition 按“校验→下发策略→持久化→提交内存→审计”顺序执行。
// 策略失败不会写状态；持久化失败会恢复原策略，且内存快照始终保持原态。
func (m *Machine) Transition(ctx context.Context, event Event, options TransitionOptions) (Snapshot, error) {
	m.mu.Lock()
	defer m.mu.Unlock()

	from := m.snapshot.Clone()
	next, err := nextSnapshot(from, event, options)
	if err != nil {
		return from, m.failure(ctx, event, from, State(""), from.Policy, err)
	}
	// 策略非法时不得下发到数据面，状态保持原态（fail-closed）。
	if err = next.Policy.ValidateExtras(); err != nil {
		return from, m.failure(ctx, event, from, next.State, next.Policy, fmt.Errorf("%w: %v", ErrInvalidPolicy, err))
	}
	next.Policy.Version = fmt.Sprintf("cac-%d", next.Revision)
	next.UpdatedAt = m.now()

	if m.applier == nil {
		err = fmt.Errorf("%w: no policy applier configured; state remains %s", ErrPolicyApply, from.State)
		return from, m.failure(ctx, event, from, next.State, next.Policy, err)
	}
	if m.store == nil {
		err = fmt.Errorf("%w: no state store configured; state remains %s", ErrStatePersist, from.State)
		return from, m.failure(ctx, event, from, next.State, next.Policy, err)
	}

	if err = m.applier.ApplyPolicy(ctx, next.Policy); err != nil {
		err = fmt.Errorf("%w: %v; state remains %s", ErrPolicyApply, err, from.State)
		return from, m.failure(ctx, event, from, next.State, next.Policy, err)
	}

	if err = m.store.Save(ctx, next); err != nil {
		persistErr := err
		rollbackErr := m.applier.ApplyPolicy(ctx, from.Policy)
		if rollbackErr != nil {
			err = fmt.Errorf("%w: %v; policy rollback failed: %v; state remains %s", ErrStatePersist, persistErr, rollbackErr, from.State)
		} else {
			err = fmt.Errorf("%w: %v; previous policy restored; state remains %s", ErrStatePersist, persistErr, from.State)
		}
		return from, m.failure(ctx, event, from, next.State, next.Policy, err)
	}

	m.snapshot = next.Clone()
	if err = m.appendAudit(ctx, event, from, next.State, next, next.Policy, true, nil); err != nil {
		return next, fmt.Errorf("cac: transition committed but audit append failed: %w", err)
	}
	return next, nil
}

func (m *Machine) failure(ctx context.Context, event Event, from Snapshot, to State, policy EgressPolicy, transitionErr error) error {
	auditErr := m.appendAudit(ctx, event, from, to, from, policy, false, transitionErr)
	if auditErr != nil {
		return fmt.Errorf("%w; audit append also failed: %v", transitionErr, auditErr)
	}
	return transitionErr
}

func (m *Machine) appendAudit(ctx context.Context, event Event, from Snapshot, to State, result Snapshot, policy EgressPolicy, success bool, transitionErr error) error {
	if m.audit == nil {
		return nil
	}
	record := AuditEvent{
		ContainerID:    m.containerID,
		Event:          event,
		From:           from.State,
		To:             to,
		ResultState:    result.State,
		IsolationLevel: result.IsolationLevel,
		Policy:         policy.Clone(),
		Revision:       result.Revision,
		Success:        success,
		Timestamp:      m.now(),
	}
	if transitionErr != nil {
		record.Error = transitionErr.Error()
	}
	return m.audit.AppendAudit(ctx, record)
}

func (p EgressPolicy) Clone() EgressPolicy {
	p.Allowlist = append([]string(nil), p.Allowlist...)
	p.Rules = cloneRuleDefs(p.Rules)
	return p
}
