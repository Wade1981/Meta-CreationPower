package elr

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// newSnapshotHTTPManager 复用快照夹具构造 NetworkManager：跳过 Runtime 接线，直接注入管理器
func newSnapshotHTTPManager(t *testing.T, fixture *snapshotFixture) *NetworkManager {
	t.Helper()
	manager := &NetworkManager{runtime: &Runtime{Config: &Config{DataDir: fixture.root}}}
	manager.snapshotOnce.Do(func() {})
	manager.snapshotSvc = fixture.mgr
	return manager
}

func snapshotHTTPCall(t *testing.T, handler http.HandlerFunc, method, target, body string) (int, map[string]interface{}) {
	t.Helper()
	var request *http.Request
	if body == "" {
		request = httptest.NewRequest(method, target, nil)
	} else {
		request = httptest.NewRequest(method, target, strings.NewReader(body))
	}
	response := httptest.NewRecorder()
	handler(response, request)
	var payload map[string]interface{}
	if err := json.Unmarshal(response.Body.Bytes(), &payload); err != nil {
		t.Fatalf("decode %s %s response: %v (body %s)", method, target, err, response.Body.String())
	}
	return response.Code, payload
}

// C-1：控制面全链路——创建、列表、派生、删除、过期回收
func TestSnapshotHTTPLifecycle(t *testing.T) {
	fixture := newSnapshotFixture(t, testFS(SnapshotModeFull, SnapshotModeFSOnly))
	fixture.addContainer(t, "container-1", "v1")
	manager := newSnapshotHTTPManager(t, fixture)

	code, created := snapshotHTTPCall(t, manager.snapshotRoute, http.MethodPost, "/api/sandbox/snapshot",
		`{"container_id":"container-1","mode":"full","name":"tick-1","ttl_seconds":0}`)
	if code != http.StatusOK || created["success"] != true {
		t.Fatalf("create snapshot: code=%d body=%+v", code, created)
	}
	snapshot, _ := created["snapshot"].(map[string]interface{})
	snapshotID, _ := snapshot["id"].(string)
	if !strings.HasPrefix(snapshotID, snapshotIDPrefix) || snapshot["mode"] != string(SnapshotModeFull) {
		t.Fatalf("unexpected snapshot payload: %+v", snapshot)
	}

	code, listed := snapshotHTTPCall(t, manager.snapshotRoute, http.MethodGet, "/api/sandbox/snapshot?container_id=container-1", "")
	if code != http.StatusOK || listed["count"] != float64(1) {
		t.Fatalf("list snapshots: code=%d body=%+v", code, listed)
	}

	code, restored := snapshotHTTPCall(t, manager.restoreSnapshot, http.MethodPost, "/api/sandbox/snapshot/restore",
		`{"snapshot_id":"`+snapshotID+`"}`)
	derived, _ := restored["container_id"].(string)
	if code != http.StatusOK || derived == "" || derived == "container-1" || restored["cold_start"] != true {
		t.Fatalf("restore snapshot: code=%d body=%+v", code, restored)
	}

	// 存在存活派生沙箱时删除必须被拒绝
	code, _ = snapshotHTTPCall(t, manager.deleteSnapshot, http.MethodPost, "/api/sandbox/snapshot/delete",
		`{"snapshot_id":"`+snapshotID+`"}`)
	if code != http.StatusConflict {
		t.Fatalf("delete snapshot with derived sandbox: code=%d", code)
	}

	if err := os.RemoveAll(filepath.Join(fixture.root, "containers", derived)); err != nil {
		t.Fatalf("drop derived sandbox: %v", err)
	}
	code, deleted := snapshotHTTPCall(t, manager.deleteSnapshot, http.MethodPost, "/api/sandbox/snapshot/delete",
		`{"snapshot_id":"`+snapshotID+`"}`)
	if code != http.StatusOK || deleted["success"] != true {
		t.Fatalf("delete snapshot: code=%d body=%+v", code, deleted)
	}

	code, expired := snapshotHTTPCall(t, manager.expireSnapshots, http.MethodPost, "/api/sandbox/snapshot/expire", "")
	if code != http.StatusOK || expired["count"] != float64(0) {
		t.Fatalf("expire snapshots: code=%d body=%+v", code, expired)
	}
}

// C-2：错误映射——400 缺参、404 未找到、409 fs-only 回滚、400 未知模式
func TestSnapshotHTTPErrorMapping(t *testing.T) {
	fixture := newSnapshotFixture(t, testFS(SnapshotModeFull, SnapshotModeFSOnly))
	fixture.addContainer(t, "container-1", "v1")
	manager := newSnapshotHTTPManager(t, fixture)

	cases := []struct {
		name    string
		handler http.HandlerFunc
		method  string
		target  string
		body    string
		want    int
	}{
		{"create without container", manager.snapshotRoute, http.MethodPost, "/api/sandbox/snapshot", `{}`, http.StatusBadRequest},
		{"create unknown mode", manager.snapshotRoute, http.MethodPost, "/api/sandbox/snapshot", `{"container_id":"container-1","mode":"memory"}`, http.StatusBadRequest},
		{"restore unknown snapshot", manager.restoreSnapshot, http.MethodPost, "/api/sandbox/snapshot/restore", `{"snapshot_id":"snap-missing"}`, http.StatusNotFound},
		{"rollback unknown snapshot", manager.rollbackSnapshot, http.MethodPost, "/api/sandbox/rollback", `{"snapshot_id":"snap-missing"}`, http.StatusNotFound},
		{"delete unknown snapshot", manager.deleteSnapshot, http.MethodPost, "/api/sandbox/snapshot/delete", `{"snapshot_id":"snap-missing"}`, http.StatusNotFound},
		{"rollback without id", manager.rollbackSnapshot, http.MethodPost, "/api/sandbox/rollback", `{}`, http.StatusBadRequest},
		{"list wrong method", manager.snapshotRoute, http.MethodDelete, "/api/sandbox/snapshot", "", http.StatusMethodNotAllowed},
	}
	for _, testCase := range cases {
		code, payload := snapshotHTTPCall(t, testCase.handler, testCase.method, testCase.target, testCase.body)
		if code != testCase.want {
			t.Fatalf("%s: code=%d want=%d body=%+v", testCase.name, code, testCase.want, payload)
		}
		if payload["success"] != false {
			t.Fatalf("%s: expected success=false, got %+v", testCase.name, payload)
		}
	}

	// fs-only 快照只能派生，不允许原地回滚
	info, err := fixture.mgr.CreateSnapshot("container-1", SnapshotOptions{Mode: SnapshotModeFSOnly})
	if err != nil {
		t.Fatalf("create fs-only snapshot: %v", err)
	}
	code, payload := snapshotHTTPCall(t, manager.rollbackSnapshot, http.MethodPost, "/api/sandbox/rollback",
		`{"snapshot_id":"`+info.ID+`"}`)
	if code != http.StatusConflict {
		t.Fatalf("rollback fs-only snapshot: code=%d body=%+v", code, payload)
	}
}
