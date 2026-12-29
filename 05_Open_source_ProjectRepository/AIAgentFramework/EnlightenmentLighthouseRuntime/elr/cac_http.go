package elr

import (
	"encoding/json"
	"errors"
	"net/http"

	"elr.local/cac"
)

type cacHTTPRequest struct {
	ContainerID string        `json:"container_id"`
	Allowlist   []string      `json:"allowlist"`
	Rules       []cac.RuleDef `json:"rules"`
}

func (n *NetworkManager) getCACState(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet {
		writeCACError(w, http.StatusMethodNotAllowed, "method not allowed", "", cac.Snapshot{})
		return
	}
	containerID := r.URL.Query().Get("container_id")
	if containerID == "" {
		writeCACError(w, http.StatusBadRequest, "container_id is required", "", cac.Snapshot{})
		return
	}
	snapshot, err := n.cacService.State(containerID)
	if err != nil {
		writeCACError(w, http.StatusNotFound, err.Error(), containerID, cac.Snapshot{})
		return
	}
	writeCACSnapshot(w, http.StatusOK, containerID, snapshot)
}

func (n *NetworkManager) closeCAC(w http.ResponseWriter, r *http.Request) {
	n.handleCACTransition(w, r, cac.EventIntuition)
}

func (n *NetworkManager) openCAC(w http.ResponseWriter, r *http.Request) {
	n.handleCACTransition(w, r, cac.EventOpen)
}

func (n *NetworkManager) confirmCAC(w http.ResponseWriter, r *http.Request) {
	n.handleCACTransition(w, r, cac.EventHumanConfirm)
}

func (n *NetworkManager) lockCAC(w http.ResponseWriter, r *http.Request) {
	n.handleCACTransition(w, r, cac.EventRootLock)
}

// incubateCAC 进入孵化态（内部事件入口，供推演流程与白名单验收使用）。
func (n *NetworkManager) incubateCAC(w http.ResponseWriter, r *http.Request) {
	n.handleCACTransition(w, r, cac.EventBeginIncubation)
}

func (n *NetworkManager) handleCACTransition(w http.ResponseWriter, r *http.Request, event cac.Event) {
	if r.Method != http.MethodPost {
		writeCACError(w, http.StatusMethodNotAllowed, "method not allowed", "", cac.Snapshot{})
		return
	}
	var request cacHTTPRequest
	if err := json.NewDecoder(r.Body).Decode(&request); err != nil {
		writeCACError(w, http.StatusBadRequest, "invalid request body", "", cac.Snapshot{})
		return
	}
	if request.ContainerID == "" {
		writeCACError(w, http.StatusBadRequest, "container_id is required", "", cac.Snapshot{})
		return
	}
	if _, err := n.runtime.GetContainer(request.ContainerID); err != nil {
		writeCACError(w, http.StatusNotFound, err.Error(), request.ContainerID, cac.Snapshot{})
		return
	}

	snapshot, err := n.cacService.Transition(r.Context(), request.ContainerID, event, request.Allowlist, request.Rules)
	if err != nil {
		status := http.StatusInternalServerError
		switch {
		case errors.Is(err, cac.ErrInvalidTransition):
			status = http.StatusConflict
		case errors.Is(err, cac.ErrInvalidPolicy):
			status = http.StatusBadRequest
		case errors.Is(err, cac.ErrPolicyApply):
			status = http.StatusServiceUnavailable
		}
		writeCACError(w, status, err.Error(), request.ContainerID, snapshot)
		return
	}
	writeCACSnapshot(w, http.StatusOK, request.ContainerID, snapshot)
}

func writeCACSnapshot(w http.ResponseWriter, status int, containerID string, snapshot cac.Snapshot) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	json.NewEncoder(w).Encode(map[string]interface{}{
		"success":         true,
		"container_id":    containerID,
		"state":           snapshot.State,
		"isolation_level": snapshot.IsolationLevel,
		"policy":          snapshot.Policy,
		"revision":        snapshot.Revision,
		"updated_at":      snapshot.UpdatedAt,
	})
}

func writeCACError(w http.ResponseWriter, status int, message, containerID string, snapshot cac.Snapshot) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	response := map[string]interface{}{
		"success":      false,
		"error":        message,
		"container_id": containerID,
	}
	if snapshot.State != "" {
		response["state"] = snapshot.State
		response["isolation_level"] = snapshot.IsolationLevel
		response["policy"] = snapshot.Policy
		response["revision"] = snapshot.Revision
		response["updated_at"] = snapshot.UpdatedAt
	}
	json.NewEncoder(w).Encode(response)
}
