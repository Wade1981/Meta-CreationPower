package elr

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"elr.local/egress"
)

// freezeRecorder 冻结回调替身：记录调用次数并可注入失败
type freezeRecorder struct {
	calls int
	err   error
}

func (f *freezeRecorder) freeze(ctx context.Context, containerID string) error {
	f.calls++
	return f.err
}

type circuitFixture struct {
	snapshots *snapshotFixture
	runtime   *Runtime
	breaker   *CircuitBreaker
	freeze    *freezeRecorder
	container *Container
}

// newCircuitFixture 组装熔断夹具：同步执行触发（launch 内联），便于断言
func newCircuitFixture(t *testing.T) *circuitFixture {
	t.Helper()
	snapshots := newSnapshotFixture(t, testFS(SnapshotModeFull, SnapshotModeFSOnly))
	container := snapshots.addContainer(t, "container-1", "v1")
	runtime := &Runtime{
		Config:     &Config{DataDir: snapshots.root},
		Containers: map[string]*Container{container.ID: container},
	}
	recorder := &freezeRecorder{}
	breaker := NewCircuitBreaker(runtime, snapshots.mgr, recorder.freeze, DefaultCircuitPolicy())
	breaker.now = func() time.Time { return snapshots.now }
	breaker.launch = func(run func()) { run() }
	return &circuitFixture{snapshots: snapshots, runtime: runtime, breaker: breaker, freeze: recorder, container: container}
}

func (f *circuitFixture) tamper(t *testing.T, content string) {
	t.Helper()
	if err := os.WriteFile(filepath.Join(f.container.Dir, "data.txt"), []byte(content), 0o644); err != nil {
		t.Fatalf("tamper container: %v", err)
	}
}

func (f *circuitFixture) readData(t *testing.T) string {
	t.Helper()
	return readTestFile(t, filepath.Join(f.container.Dir, "data.txt"))
}

// D-1：熔断按 冻结 → 取证 → 回滚 顺序执行，容器内容恢复为 S₀
func TestCircuitTripRollsBackToBaseline(t *testing.T) {
	fixture := newCircuitFixture(t)
	baseline, err := fixture.breaker.EnsureBaseline("container-1")
	if err != nil {
		t.Fatalf("ensure baseline: %v", err)
	}
	if baseline.Mode != SnapshotModeFull || baseline.State != snapshotStateReady {
		t.Fatalf("unexpected baseline: %+v", baseline)
	}

	fixture.tamper(t, "tampered")
	result, err := fixture.breaker.Trip(context.Background(), CircuitEvent{
		ContainerID: "container-1",
		Reason:      CircuitReasonResourceBreach,
		Trigger:     "manual",
	})
	if err != nil {
		t.Fatalf("trip: %v", err)
	}
	if !result.Froze || !result.RolledBack || result.Degraded || result.Evidence == "" {
		t.Fatalf("unexpected result: %+v", result)
	}
	if fixture.freeze.calls != 1 {
		t.Fatalf("freeze calls = %d, want 1", fixture.freeze.calls)
	}
	if content := fixture.readData(t); content != "v1" {
		t.Fatalf("container content = %q, want v1", content)
	}
	if got := len(result.Steps); got != 3 {
		t.Fatalf("steps = %d, want 3: %+v", got, result.Steps)
	}

	audit := readTestFile(t, filepath.Join(fixture.runtime.Config.DataDir, circuitAuditFileName))
	if !strings.Contains(audit, `"rolled_back":true`) || !strings.Contains(audit, string(CircuitReasonResourceBreach)) {
		t.Fatalf("circuit audit = %s", audit)
	}
}

// D-2：冻结失败即 fail-closed——不取证、不回滚
func TestCircuitFreezeFailureIsFailClosed(t *testing.T) {
	fixture := newCircuitFixture(t)
	if _, err := fixture.breaker.EnsureBaseline("container-1"); err != nil {
		t.Fatalf("ensure baseline: %v", err)
	}
	fixture.tamper(t, "tampered")
	fixture.freeze.err = errors.New("cac transition rejected")

	result, err := fixture.breaker.Trip(context.Background(), CircuitEvent{ContainerID: "container-1", Reason: CircuitReasonAuditAnomaly})
	if err == nil {
		t.Fatal("expected trip failure when freeze fails")
	}
	if result.Froze || result.RolledBack || result.Evidence != "" {
		t.Fatalf("unexpected result: %+v", result)
	}
	if content := fixture.readData(t); content != "tampered" {
		t.Fatalf("container must stay untouched, got %q", content)
	}
	infos, err := fixture.snapshots.mgr.ListSnapshots("container-1")
	if err != nil {
		t.Fatalf("list snapshots: %v", err)
	}
	if len(infos) != 1 {
		t.Fatalf("no evidence snapshot expected, got %d", len(infos))
	}
}

// D-3：S₀ 缺失时保持冻结并降级上报，不做无基线回滚
func TestCircuitMissingBaselineDegrades(t *testing.T) {
	fixture := newCircuitFixture(t)
	fixture.tamper(t, "tampered")

	result, err := fixture.breaker.Trip(context.Background(), CircuitEvent{ContainerID: "container-1", Reason: CircuitReasonEgressHighRisk})
	if !errors.Is(err, ErrCircuitBaselineMissing) {
		t.Fatalf("trip error = %v, want ErrCircuitBaselineMissing", err)
	}
	if !result.Froze || !result.Degraded || result.RolledBack || result.Evidence == "" {
		t.Fatalf("unexpected result: %+v", result)
	}
	if content := fixture.readData(t); content != "tampered" {
		t.Fatalf("container must stay frozen in place, got %q", content)
	}
}

// D-4：显式拒绝规则命中即触发熔断，放行事件不触发
func TestCircuitObserveHighRiskRule(t *testing.T) {
	fixture := newCircuitFixture(t)
	if _, err := fixture.breaker.EnsureBaseline("container-1"); err != nil {
		t.Fatalf("ensure baseline: %v", err)
	}
	fixture.tamper(t, "tampered")

	if fixture.breaker.Observe(egress.Event{ContainerID: "container-1", Decision: egress.DecisionAllow, Rule: "allow-api"}) {
		t.Fatal("allow decision must not trip the breaker")
	}
	if !fixture.breaker.Observe(egress.Event{ContainerID: "container-1", Decision: egress.DecisionDeny, Rule: "deny-exfil", Host: "evil.example"}) {
		t.Fatal("explicit deny rule must trip the breaker")
	}
	if content := fixture.readData(t); content != "v1" {
		t.Fatalf("container content = %q, want v1 after rollback", content)
	}
	audit := readTestFile(t, filepath.Join(fixture.runtime.Config.DataDir, circuitAuditFileName))
	if !strings.Contains(audit, string(CircuitReasonEgressHighRisk)) || !strings.Contains(audit, "deny-exfil") {
		t.Fatalf("circuit audit = %s", audit)
	}
}

// D-5：无显式规则时按窗口内拒绝次数累计，达到阈值才熔断
func TestCircuitObserveDenyThreshold(t *testing.T) {
	fixture := newCircuitFixture(t)
	if _, err := fixture.breaker.EnsureBaseline("container-1"); err != nil {
		t.Fatalf("ensure baseline: %v", err)
	}
	fixture.tamper(t, "tampered")

	threshold := DefaultCircuitPolicy().DenyThreshold
	for index := 1; index < threshold; index++ {
		if fixture.breaker.Observe(egress.Event{ContainerID: "container-1", Decision: egress.DecisionDeny}) {
			t.Fatalf("tripped early at deny %d", index)
		}
	}
	if !fixture.breaker.Observe(egress.Event{ContainerID: "container-1", Decision: egress.DecisionDeny}) {
		t.Fatalf("expected trip at deny %d", threshold)
	}
	if content := fixture.readData(t); content != "v1" {
		t.Fatalf("container content = %q, want v1 after rollback", content)
	}
	audit := readTestFile(t, filepath.Join(fixture.runtime.Config.DataDir, circuitAuditFileName))
	if !strings.Contains(audit, string(CircuitReasonEgressBurst)) {
		t.Fatalf("circuit audit = %s", audit)
	}
}

// D-6：平台只支持 fs-only 时基线降级，熔断保持冻结并标记 degraded
func TestCircuitFSOnlyPlatformDegrades(t *testing.T) {
	snapshots := newSnapshotFixture(t, testFS(SnapshotModeFSOnly))
	container := snapshots.addContainer(t, "container-1", "v1")
	runtime := &Runtime{
		Config:     &Config{DataDir: snapshots.root},
		Containers: map[string]*Container{container.ID: container},
	}
	recorder := &freezeRecorder{}
	breaker := NewCircuitBreaker(runtime, snapshots.mgr, recorder.freeze, DefaultCircuitPolicy())

	baseline, err := breaker.EnsureBaseline("container-1")
	if err != nil {
		t.Fatalf("ensure baseline: %v", err)
	}
	if baseline.Mode != SnapshotModeFSOnly {
		t.Fatalf("baseline mode = %s, want fs-only", baseline.Mode)
	}

	result, err := breaker.Trip(context.Background(), CircuitEvent{ContainerID: "container-1", Reason: CircuitReasonResourceBreach})
	if !errors.Is(err, ErrCircuitBaselineMissing) {
		t.Fatalf("trip error = %v, want ErrCircuitBaselineMissing (no full baseline)", err)
	}
	if !result.Froze || !result.Degraded || result.RolledBack {
		t.Fatalf("unexpected result: %+v", result)
	}
}
