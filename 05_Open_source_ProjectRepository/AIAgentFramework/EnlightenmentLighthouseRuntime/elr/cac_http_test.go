package elr

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestCACHTTPFailClosedAndState(t *testing.T) {
	runtime, container := newCACServiceTestContainer(t)
	manager := &NetworkManager{
		runtime:    runtime,
		cacService: newCACService(runtime, nil, "L2"),
	}

	request := httptest.NewRequest(http.MethodPost, "/api/cac/close", strings.NewReader(`{"container_id":"container-1"}`))
	response := httptest.NewRecorder()
	manager.closeCAC(response, request)
	if response.Code != http.StatusServiceUnavailable {
		t.Fatalf("close status = %d, body = %s", response.Code, response.Body.String())
	}
	var failure map[string]interface{}
	if err := json.Unmarshal(response.Body.Bytes(), &failure); err != nil {
		t.Fatalf("decode close response: %v", err)
	}
	if failure["state"] != "OPEN" || failure["success"] != false || !strings.Contains(failure["error"].(string), "state remains OPEN") {
		t.Fatalf("close response = %+v", failure)
	}

	request = httptest.NewRequest(http.MethodGet, "/api/cac/state?container_id="+container.ID, nil)
	response = httptest.NewRecorder()
	manager.getCACState(response, request)
	if response.Code != http.StatusOK {
		t.Fatalf("state status = %d, body = %s", response.Code, response.Body.String())
	}
	var state map[string]interface{}
	if err := json.Unmarshal(response.Body.Bytes(), &state); err != nil {
		t.Fatalf("decode state response: %v", err)
	}
	if state["state"] != "OPEN" || state["revision"] != float64(0) || state["isolation_level"] != "L2" {
		t.Fatalf("state response = %+v", state)
	}
}
