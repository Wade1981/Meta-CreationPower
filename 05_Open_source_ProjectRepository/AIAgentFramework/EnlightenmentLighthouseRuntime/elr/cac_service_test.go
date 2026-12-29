package elr

import (
	"context"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"testing"

	"elr.local/cac"
	"elr.local/egress"
)

type fakeOSProvider struct {
	policies []egress.Policy
	err      error
}

func (f *fakeOSProvider) Name() string { return "fake" }

func (f *fakeOSProvider) Apply(_ string, _ egress.Target, policy egress.Policy) error {
	clone := policy
	clone.Allowlist = append([]string(nil), policy.Allowlist...)
	f.policies = append(f.policies, clone)
	return f.err
}

func (f *fakeOSProvider) Remove(_ string) error { return nil }

// newTestEgressManager 构造测试用门控管理器。
func newTestEgressManager(containerDir string, provider egress.OSProvider) *egress.Manager {
	return egress.NewManager(provider, func(containerID string) (egress.Target, error) {
		return egress.Target{
			ContainerID: containerID,
			WorkDir:     containerDir,
			Executable:  filepath.Join(containerDir, "bin", "elr-sandbox.exe"),
		}, nil
	}, nil)
}

func newCACServiceTestContainer(t *testing.T) (*Runtime, *Container) {
	t.Helper()
	runtime := &Runtime{
		Config:     &Config{DataDir: t.TempDir()},
		Containers: make(map[string]*Container),
	}
	container := &Container{
		ID:      "container-1",
		Name:    "cac-test",
		Dir:     filepath.Join(runtime.Config.DataDir, "containers", "container-1"),
		Runtime: runtime,
		CAC:     cac.InitialSnapshot("L2"),
	}
	runtime.Containers[container.ID] = container
	if err := container.saveConfig(); err != nil {
		t.Fatalf("save initial config: %v", err)
	}
	return runtime, container
}

func TestCACServicePersistsStateAndAudit(t *testing.T) {
	runtime, container := newCACServiceTestContainer(t)
	provider := &fakeOSProvider{}
	service := newCACService(runtime, newTestEgressManager(container.Dir, provider), "L2")
	defer service.egress.Remove(context.Background(), container.ID)

	snapshot, err := service.Transition(context.Background(), container.ID, cac.EventIntuition, nil, nil)
	if err != nil {
		t.Fatalf("close CAC: %v", err)
	}
	if snapshot.State != cac.StateClosed || snapshot.Revision != 1 || snapshot.IsolationLevel != "L2" {
		t.Fatalf("unexpected snapshot: %+v", snapshot)
	}
	if container.CAC.State != cac.StateClosed || container.CAC.Revision != 1 {
		t.Fatalf("runtime container was not updated: %+v", container.CAC)
	}
	if len(provider.policies) != 1 || !provider.policies[0].DefaultDeny || !provider.policies[0].DNSDeny {
		t.Fatalf("provider policy = %+v", provider.policies)
	}

	loaded, err := loadContainer(container.Dir, runtime)
	if err != nil {
		t.Fatalf("load persisted config: %v", err)
	}
	if loaded.CAC.State != cac.StateClosed || loaded.CAC.IsolationLevel != "L2" || loaded.CAC.Policy.Version != "cac-1" {
		t.Fatalf("persisted CAC = %+v", loaded.CAC)
	}

	data, err := os.ReadFile(filepath.Join(container.Dir, "cac-audit.jsonl"))
	if err != nil {
		t.Fatalf("read audit: %v", err)
	}
	var event cac.AuditEvent
	if err = json.Unmarshal(data, &event); err != nil {
		t.Fatalf("decode audit: %v", err)
	}
	if !event.Success || event.ResultState != cac.StateClosed || event.IsolationLevel != "L2" || event.Revision != 1 {
		t.Fatalf("audit event = %+v", event)
	}
}

// TestCACServicePublishesRules 验证规则集经 CAC 事务下发到数据面，且 Allowlist 语法糖仍生效。
func TestCACServicePublishesRules(t *testing.T) {
	runtime, container := newCACServiceTestContainer(t)
	provider := &fakeOSProvider{}
	service := newCACService(runtime, newTestEgressManager(container.Dir, provider), "L2")
	defer service.egress.Remove(context.Background(), container.ID)

	// OPEN -> CLOSED -> INCUBATING -> OPEN，最后一步携带规则。
	if _, err := service.Transition(context.Background(), container.ID, cac.EventIntuition, nil, nil); err != nil {
		t.Fatalf("close: %v", err)
	}
	if _, err := service.Transition(context.Background(), container.ID, cac.EventBeginIncubation, nil, nil); err != nil {
		t.Fatalf("incubate: %v", err)
	}
	rules := []cac.RuleDef{
		{
			Name:   "allow-api-v1",
			Match:  cac.RuleMatch{Scheme: "https", Host: "api.example.com", Path: "/v1/*"},
			Action: cac.RuleAction{Allow: true},
		},
	}
	snapshot, err := service.Transition(context.Background(), container.ID, cac.EventOpen, []string{"legacy.example.com"}, rules)
	if err != nil {
		t.Fatalf("open: %v", err)
	}
	if snapshot.State != cac.StateOpen {
		t.Fatalf("state = %s, want OPEN", snapshot.State)
	}

	last := provider.policies[len(provider.policies)-1]
	if len(last.Rules) != 1 || last.Rules[0].Name != "allow-api-v1" || !last.Rules[0].Action.Allow {
		t.Fatalf("数据面未收到规则: %+v", last.Rules)
	}
	// 规则与 Allowlist 合并生效：显式规则优先，白名单作为兜底。
	if allow, rule, _ := last.Decide(egress.Request{Scheme: "https", Host: "api.example.com", Port: 443, Path: "/v1/chat"}); !allow || rule != "allow-api-v1" {
		t.Fatalf("显式规则未生效: (%v, %q)", allow, rule)
	}
	if allow, rule, _ := last.Decide(egress.Request{Scheme: "https", Host: "legacy.example.com", Port: 443}); !allow || rule != "allowlist:legacy.example.com" {
		t.Fatalf("allowlist 语法糖未生效: (%v, %q)", allow, rule)
	}
	if allow, _, _ := last.Decide(egress.Request{Scheme: "https", Host: "unknown.example.com", Port: 443}); allow {
		t.Fatal("未命中规则必须默认拒绝")
	}
}

// TestCACServiceRejectsInvalidRules 验证非法规则在下发前被拒，状态与 revision 保持不变。
func TestCACServiceRejectsInvalidRules(t *testing.T) {
	runtime, container := newCACServiceTestContainer(t)
	provider := &fakeOSProvider{}
	service := newCACService(runtime, newTestEgressManager(container.Dir, provider), "L2")
	defer service.egress.Remove(context.Background(), container.ID)

	// 规则仅在迁移到 OPEN 时生效，因此先走到 INCUBATING。
	if _, err := service.Transition(context.Background(), container.ID, cac.EventIntuition, nil, nil); err != nil {
		t.Fatalf("close: %v", err)
	}
	if _, err := service.Transition(context.Background(), container.ID, cac.EventBeginIncubation, nil, nil); err != nil {
		t.Fatalf("incubate: %v", err)
	}
	before := container.CAC.Clone()
	appliedBefore := len(provider.policies)

	invalid := []cac.RuleDef{
		{Name: "port-without-scheme", Match: cac.RuleMatch{Port: 443}, Action: cac.RuleAction{Allow: true}},
	}
	snapshot, err := service.Transition(context.Background(), container.ID, cac.EventOpen, nil, invalid)
	if !errors.Is(err, cac.ErrInvalidPolicy) {
		t.Fatalf("error = %v, want ErrInvalidPolicy", err)
	}
	if snapshot.State != before.State || snapshot.Revision != before.Revision || container.CAC.Revision != before.Revision {
		t.Fatalf("非法规则导致状态迁移: %+v", snapshot)
	}
	if len(provider.policies) != appliedBefore {
		t.Fatalf("非法策略不应下发到数据面: %+v", provider.policies[appliedBefore:])
	}
}

func TestCACServiceWithoutProviderFailsClosed(t *testing.T) {
	runtime, container := newCACServiceTestContainer(t)
	service := newCACService(runtime, nil, "L2")

	snapshot, err := service.Transition(context.Background(), container.ID, cac.EventIntuition, nil, nil)
	if !errors.Is(err, cac.ErrPolicyApply) {
		t.Fatalf("error = %v, want ErrPolicyApply", err)
	}
	if snapshot.State != cac.StateOpen || snapshot.Revision != 0 || container.CAC.Revision != 0 {
		t.Fatalf("fail-closed snapshot = %+v", snapshot)
	}

	loaded, loadErr := loadContainer(container.Dir, runtime)
	if loadErr != nil {
		t.Fatalf("load config: %v", loadErr)
	}
	if loaded.CAC.State != cac.StateOpen || loaded.CAC.Revision != 0 {
		t.Fatalf("persisted state changed: %+v", loaded.CAC)
	}
}
