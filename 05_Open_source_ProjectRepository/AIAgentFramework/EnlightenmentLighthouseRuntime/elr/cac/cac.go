// Package cac 实现舱门状态机及 provider 无关的出网策略模型。
package cac

import (
	"errors"
	"fmt"
	"strings"
	"time"
)

// State 舱门状态。
type State string

const (
	StateOpen        State = "OPEN"
	StateClosed      State = "CLOSED"
	StateIncubating  State = "INCUBATING"
	StateRootLock    State = "ROOT_LOCK"
	StateRollingBack State = "ROLLING_BACK"
)

// Valid 判断状态是否属于五态模型。
func (s State) Valid() bool {
	switch s {
	case StateOpen, StateClosed, StateIncubating, StateRootLock, StateRollingBack:
		return true
	default:
		return false
	}
}

// Event 舱门状态迁移事件。
type Event string

const (
	EventIntuition        Event = "intuition"
	EventBeginIncubation  Event = "begin_incubation"
	EventDomestication    Event = "domestication"
	EventRollbackComplete Event = "rollback_complete"
	EventOpen             Event = "open"
	EventRootLock         Event = "root_lock"
	EventHumanConfirm     Event = "human_confirm"
)

// RuleMatch 规则命中条件（provider 无关镜像模型）：出现的字段之间为 AND，未出现的字段视为通配。
type RuleMatch struct {
	Scheme string   `json:"scheme,omitempty"`
	Port   int      `json:"port,omitempty"`
	SNI    string   `json:"sni,omitempty"`
	Host   string   `json:"host,omitempty"`
	Method []string `json:"method,omitempty"`
	Path   string   `json:"path,omitempty"`
}

// RuleAction 命中后的动作。
type RuleAction struct {
	Allow bool `json:"allow"`
}

// RuleDef 一条有序出网规则；顺序即优先级，先到先得。
type RuleDef struct {
	Name   string     `json:"name"`
	Match  RuleMatch  `json:"match"`
	Action RuleAction `json:"action"`
}

// maxPolicyRules 单个策略允许的规则上限。
const maxPolicyRules = 64

// EgressPolicy provider 无关的出网策略。
// Allowlist 为兼容 P1 保留的主机级语法糖；Rules 为有序规则集，二者在数据面合并生效。
type EgressPolicy struct {
	DefaultDeny    bool      `json:"default_deny"`
	Allowlist      []string  `json:"allowlist"`
	DNSDeny        bool      `json:"dns_deny"`
	ManagementDeny bool      `json:"management_deny"`
	Version        string    `json:"version"`
	Rules          []RuleDef `json:"rules,omitempty"`
}

// ValidateExtras 校验规则集合法性；非法规则必须在下发前拒绝。
func (p EgressPolicy) ValidateExtras() error {
	if len(p.Rules) > maxPolicyRules {
		return fmt.Errorf("too many rules: %d > %d", len(p.Rules), maxPolicyRules)
	}
	for index, rule := range p.Rules {
		scheme := strings.ToLower(strings.TrimSpace(rule.Match.Scheme))
		switch scheme {
		case "", "http", "https":
		default:
			return fmt.Errorf("rule[%d] %q: unsupported scheme %q", index, rule.Name, rule.Match.Scheme)
		}
		if rule.Match.Port < 0 || rule.Match.Port > 65535 {
			return fmt.Errorf("rule[%d] %q: port %d out of range", index, rule.Name, rule.Match.Port)
		}
		if rule.Match.Port != 0 && scheme == "" {
			return fmt.Errorf("rule[%d] %q: port requires scheme", index, rule.Name)
		}
		if rule.Match.Path != "" && !strings.HasPrefix(rule.Match.Path, "/") {
			return fmt.Errorf("rule[%d] %q: path %q must start with /", index, rule.Name, rule.Match.Path)
		}
	}
	return nil
}

// Snapshot 一次已提交舱门状态的持久化快照。
type Snapshot struct {
	State          State        `json:"state"`
	IsolationLevel string       `json:"isolation_level"`
	Policy         EgressPolicy `json:"policy"`
	Revision       uint64       `json:"revision"`
	UpdatedAt      time.Time    `json:"updated_at"`
}

// Clone 返回不与原快照共享白名单与规则切片的副本。
func (s Snapshot) Clone() Snapshot {
	s.Policy.Allowlist = append([]string(nil), s.Policy.Allowlist...)
	s.Policy.Rules = cloneRuleDefs(s.Policy.Rules)
	return s
}

// cloneRuleDefs 深拷贝规则列表，避免共享 Method 切片。
func cloneRuleDefs(rules []RuleDef) []RuleDef {
	if rules == nil {
		return nil
	}
	cloned := make([]RuleDef, len(rules))
	for index, rule := range rules {
		rule.Match.Method = append([]string(nil), rule.Match.Method...)
		cloned[index] = rule
	}
	return cloned
}

// InitialSnapshot 新容器默认处于 OPEN；策略仅在状态迁移时下发。
func InitialSnapshot(isolationLevel string) Snapshot {
	return Snapshot{
		State:          StateOpen,
		IsolationLevel: isolationLevel,
		Policy: EgressPolicy{
			Version: "cac-0",
		},
		UpdatedAt: time.Now().UTC(),
	}
}

// TransitionOptions 单次迁移的参数。
type TransitionOptions struct {
	Allowlist      []string
	Rules          []RuleDef
	IsolationLevel string
}

// ErrInvalidTransition 表示迁移不在七条规则内。
var ErrInvalidTransition = errors.New("cac: invalid transition")

type transitionKey struct {
	from  State
	event Event
}

var transitionTable = map[transitionKey]State{
	{StateOpen, EventIntuition}:               StateClosed,
	{StateClosed, EventBeginIncubation}:       StateIncubating,
	{StateIncubating, EventDomestication}:     StateRollingBack,
	{StateRollingBack, EventRollbackComplete}: StateClosed,
	{StateIncubating, EventOpen}:              StateOpen,
	{StateRootLock, EventHumanConfirm}:        StateClosed,
}

func nextSnapshot(current Snapshot, event Event, options TransitionOptions) (Snapshot, error) {
	if !current.State.Valid() {
		return current, fmt.Errorf("%w: unknown source state %q", ErrInvalidTransition, current.State)
	}

	target, ok := transitionTable[transitionKey{current.State, event}]
	if event == EventRootLock {
		target, ok = StateRootLock, true
	}
	if !ok {
		return current, fmt.Errorf("%w: %s --%s--> rejected", ErrInvalidTransition, current.State, event)
	}

	next := current.Clone()
	next.State = target
	next.Revision++
	next.Policy = EgressPolicy{
		DefaultDeny: true,
		DNSDeny:     target != StateOpen,
	}
	if target == StateOpen {
		next.Policy.Allowlist = normalizeAllowlist(options.Allowlist)
		next.Policy.Rules = cloneRuleDefs(options.Rules)
	}
	if target == StateRootLock {
		next.Policy.ManagementDeny = true
	}
	if options.IsolationLevel != "" {
		next.IsolationLevel = options.IsolationLevel
	}
	return next, nil
}

func normalizeAllowlist(allowlist []string) []string {
	seen := make(map[string]struct{}, len(allowlist))
	result := make([]string, 0, len(allowlist))
	for _, item := range allowlist {
		item = strings.TrimSpace(item)
		if item == "" {
			continue
		}
		if _, exists := seen[item]; exists {
			continue
		}
		seen[item] = struct{}{}
		result = append(result, item)
	}
	return result
}
