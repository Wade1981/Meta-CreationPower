package elr

import (
	"net/http"
	"os"
	"path/filepath"
	"testing"
)

// E-1：熔断控制面——建立基线、触发熔断、查询状态
func TestCircuitHTTPControlPlane(t *testing.T) {
	snapshots := newSnapshotFixture(t, testFS(SnapshotModeFull, SnapshotModeFSOnly))
	container := snapshots.addContainer(t, "container-1", "v1")
	runtime := &Runtime{
		Config:     &Config{DataDir: snapshots.root},
		Containers: map[string]*Container{container.ID: container},
	}
	freeze := &freezeRecorder{}
	breaker := NewCircuitBreaker(runtime, snapshots.mgr, freeze.freeze, DefaultCircuitPolicy())
	circuitRegistry.Store(runtime, breaker)
	t.Cleanup(func() { circuitRegistry.Delete(runtime) })

	manager := &NetworkManager{runtime: runtime, cacService: newCACService(runtime, nil, "L2")}

	code, baseline := snapshotHTTPCall(t, manager.ensureCircuitBaseline, http.MethodPost, "/api/sandbox/circuit/baseline",
		`{"container_id":"container-1"}`)
	if code != http.StatusOK || baseline["success"] != true {
		t.Fatalf("baseline: code=%d body=%+v", code, baseline)
	}
	info, _ := baseline["baseline"].(map[string]interface{})
	if info["mode"] != string(SnapshotModeFull) {
		t.Fatalf("baseline payload = %+v", info)
	}

	tamper := func() {
		if err := os.WriteFile(filepath.Join(container.Dir, "data.txt"), []byte("tampered"), 0o644); err != nil {
			t.Fatalf("tamper: %v", err)
		}
	}
	tamper()
	code, tripped := snapshotHTTPCall(t, manager.tripCircuit, http.MethodPost, "/api/sandbox/circuit/trip",
		`{"container_id":"container-1","reason":"resource_breach","detail":"cpu 100%"}`)
	result, _ := tripped["result"].(map[string]interface{})
	if code != http.StatusOK || result["rolled_back"] != true || result["froze"] != true {
		t.Fatalf("trip: code=%d body=%+v", code, tripped)
	}
	if content := readTestFile(t, filepath.Join(container.Dir, "data.txt")); content != "v1" {
		t.Fatalf("rollback content = %q, want v1", content)
	}

	code, state := snapshotHTTPCall(t, manager.getCircuitState, http.MethodGet, "/api/sandbox/circuit/state?container_id=container-1", "")
	if code != http.StatusOK || state["armed"] != true || state["baseline"] == nil {
		t.Fatalf("state: code=%d body=%+v", code, state)
	}

	// 未接线时 fail-closed：明确返回 503，而不是伪装成功
	circuitRegistry.Delete(runtime)
	code, unarmed := snapshotHTTPCall(t, manager.tripCircuit, http.MethodPost, "/api/sandbox/circuit/trip",
		`{"container_id":"container-1"}`)
	if code != http.StatusServiceUnavailable || unarmed["success"] != false {
		t.Fatalf("unarmed trip: code=%d body=%+v", code, unarmed)
	}
}
