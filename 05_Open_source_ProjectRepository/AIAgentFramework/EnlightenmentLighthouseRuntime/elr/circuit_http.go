package elr

import (
	"encoding/json"
	"errors"
	"net/http"
)

// circuitHTTPRequest 熔断控制面请求体
type circuitHTTPRequest struct {
	ContainerID string        `json:"container_id"`
	Reason      CircuitReason `json:"reason"`
	Detail      string        `json:"detail"`
}

func (n *NetworkManager) ensureCircuitBaseline(w http.ResponseWriter, r *http.Request) {
	request, ok := decodeCircuitRequest(w, r)
	if !ok {
		return
	}
	breaker := circuitBreakerFor(n.runtime)
	if breaker == nil {
		writeSnapshotError(w, http.StatusServiceUnavailable, ErrCircuitNotArmed)
		return
	}
	info, err := breaker.EnsureBaseline(request.ContainerID)
	if err != nil {
		writeSnapshotError(w, circuitErrorStatus(err), err)
		return
	}
	writeSnapshotJSON(w, http.StatusOK, map[string]interface{}{
		"success":  true,
		"baseline": info,
	})
}

func (n *NetworkManager) tripCircuit(w http.ResponseWriter, r *http.Request) {
	request, ok := decodeCircuitRequest(w, r)
	if !ok {
		return
	}
	breaker := circuitBreakerFor(n.runtime)
	if breaker == nil {
		writeSnapshotError(w, http.StatusServiceUnavailable, ErrCircuitNotArmed)
		return
	}
	if request.Reason == "" {
		request.Reason = CircuitReasonManual
	}
	result, err := breaker.Trip(r.Context(), CircuitEvent{
		ContainerID: request.ContainerID,
		Reason:      request.Reason,
		Trigger:     "manual",
		Detail:      request.Detail,
	})
	if err != nil {
		writeSnapshotJSON(w, circuitErrorStatus(err), map[string]interface{}{
			"success": false,
			"error":   err.Error(),
			"result":  result,
		})
		return
	}
	writeSnapshotJSON(w, http.StatusOK, map[string]interface{}{
		"success": true,
		"result":  result,
	})
}

func (n *NetworkManager) getCircuitState(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet {
		writeSnapshotError(w, http.StatusMethodNotAllowed, errors.New("method not allowed"))
		return
	}
	containerID := r.URL.Query().Get("container_id")
	if containerID == "" {
		writeSnapshotError(w, http.StatusBadRequest, errors.New("container_id is required"))
		return
	}
	breaker := circuitBreakerFor(n.runtime)
	if breaker == nil {
		writeSnapshotError(w, http.StatusServiceUnavailable, ErrCircuitNotArmed)
		return
	}
	snapshot, err := n.cacService.State(containerID)
	if err != nil {
		writeSnapshotError(w, http.StatusNotFound, err)
		return
	}

	payload := map[string]interface{}{
		"success":         true,
		"container_id":    containerID,
		"armed":           true,
		"state":           snapshot.State,
		"isolation_level": snapshot.IsolationLevel,
		"revision":        snapshot.Revision,
		"policy": map[string]interface{}{
			"deny_threshold": breaker.policy.DenyThreshold,
			"window_seconds": int64(breaker.policy.Window.Seconds()),
		},
	}
	if baseline, err := breaker.baseline(containerID); err == nil {
		payload["baseline"] = baseline
	} else {
		payload["baseline"] = nil
	}
	writeSnapshotJSON(w, http.StatusOK, payload)
}

func decodeCircuitRequest(w http.ResponseWriter, r *http.Request) (circuitHTTPRequest, bool) {
	var request circuitHTTPRequest
	if r.Method != http.MethodPost {
		writeSnapshotError(w, http.StatusMethodNotAllowed, errors.New("method not allowed"))
		return request, false
	}
	if err := json.NewDecoder(r.Body).Decode(&request); err != nil {
		writeSnapshotError(w, http.StatusBadRequest, errors.New("invalid request body"))
		return request, false
	}
	if request.ContainerID == "" {
		writeSnapshotError(w, http.StatusBadRequest, errors.New("container_id is required"))
		return request, false
	}
	return request, true
}

// circuitErrorStatus 熔断失败一律 fail-closed：只有"未接线/内部故障"才是 503，策略性拒绝为 409
func circuitErrorStatus(err error) int {
	switch {
	case errors.Is(err, ErrCircuitNotArmed):
		return http.StatusServiceUnavailable
	case errors.Is(err, ErrCircuitBaselineMissing),
		errors.Is(err, ErrSnapshotRollbackFSOnly),
		errors.Is(err, ErrSnapshotMountMismatch),
		errors.Is(err, ErrSnapshotExpired),
		errors.Is(err, ErrSnapshotNotReady):
		return http.StatusConflict
	default:
		return http.StatusServiceUnavailable
	}
}
