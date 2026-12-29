package elr

import (
	"encoding/json"
	"errors"
	"net/http"
	"time"
)

// snapshotHTTPRequest 快照控制面请求体：按子命令取用其中部分字段
type snapshotHTTPRequest struct {
	ContainerID string       `json:"container_id"`
	SnapshotID  string       `json:"snapshot_id"`
	Mode        SnapshotMode `json:"mode"`
	Name        string       `json:"name"`
	TTLSeconds  int64        `json:"ttl_seconds"`
}

// snapshotManager 懒接线快照管理器：依赖 Runtime 数据目录与已初始化的 sqlite
func (n *NetworkManager) snapshotManager() (SnapshotManager, error) {
	n.snapshotOnce.Do(func() {
		n.snapshotSvc, n.snapshotErr = SnapshotManagerForRuntime(n.runtime)
	})
	return n.snapshotSvc, n.snapshotErr
}

// snapshotRoute 同一路径按方法分流：GET 列表，POST 创建
func (n *NetworkManager) snapshotRoute(w http.ResponseWriter, r *http.Request) {
	switch r.Method {
	case http.MethodGet:
		n.listSnapshots(w, r)
	case http.MethodPost:
		n.createSnapshot(w, r)
	default:
		writeSnapshotError(w, http.StatusMethodNotAllowed, errors.New("method not allowed"))
	}
}

func (n *NetworkManager) createSnapshot(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		writeSnapshotError(w, http.StatusMethodNotAllowed, errors.New("method not allowed"))
		return
	}
	request, ok := decodeSnapshotRequest(w, r)
	if !ok {
		return
	}
	if request.ContainerID == "" {
		writeSnapshotError(w, http.StatusBadRequest, errors.New("container_id is required"))
		return
	}
	manager, err := n.snapshotManager()
	if err != nil {
		writeSnapshotError(w, http.StatusServiceUnavailable, err)
		return
	}
	info, err := manager.CreateSnapshot(request.ContainerID, SnapshotOptions{
		Name:       request.Name,
		Mode:       request.Mode,
		TTLSeconds: request.TTLSeconds,
	})
	if err != nil {
		writeSnapshotError(w, snapshotErrorStatus(err), err)
		return
	}
	writeSnapshotJSON(w, http.StatusOK, map[string]interface{}{
		"success":  true,
		"snapshot": info,
	})
}

func (n *NetworkManager) listSnapshots(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet {
		writeSnapshotError(w, http.StatusMethodNotAllowed, errors.New("method not allowed"))
		return
	}
	manager, err := n.snapshotManager()
	if err != nil {
		writeSnapshotError(w, http.StatusServiceUnavailable, err)
		return
	}
	infos, err := manager.ListSnapshots(r.URL.Query().Get("container_id"))
	if err != nil {
		writeSnapshotError(w, snapshotErrorStatus(err), err)
		return
	}
	writeSnapshotJSON(w, http.StatusOK, map[string]interface{}{
		"success":   true,
		"count":     len(infos),
		"snapshots": infos,
	})
}

func (n *NetworkManager) restoreSnapshot(w http.ResponseWriter, r *http.Request) {
	if !requirePost(w, r) {
		return
	}
	request, ok := decodeSnapshotRequest(w, r)
	if !ok {
		return
	}
	if request.SnapshotID == "" {
		writeSnapshotError(w, http.StatusBadRequest, errors.New("snapshot_id is required"))
		return
	}
	manager, err := n.snapshotManager()
	if err != nil {
		writeSnapshotError(w, http.StatusServiceUnavailable, err)
		return
	}
	containerID, err := manager.RestoreSnapshot(request.SnapshotID)
	if err != nil {
		writeSnapshotError(w, snapshotErrorStatus(err), err)
		return
	}
	writeSnapshotJSON(w, http.StatusOK, map[string]interface{}{
		"success":      true,
		"snapshot_id":  request.SnapshotID,
		"container_id": containerID,
		"cold_start":   true,
	})
}

func (n *NetworkManager) rollbackSnapshot(w http.ResponseWriter, r *http.Request) {
	if !requirePost(w, r) {
		return
	}
	request, ok := decodeSnapshotRequest(w, r)
	if !ok {
		return
	}
	if request.SnapshotID == "" {
		writeSnapshotError(w, http.StatusBadRequest, errors.New("snapshot_id is required"))
		return
	}
	manager, err := n.snapshotManager()
	if err != nil {
		writeSnapshotError(w, http.StatusServiceUnavailable, err)
		return
	}
	if err := manager.RollbackTo(request.SnapshotID); err != nil {
		writeSnapshotError(w, snapshotErrorStatus(err), err)
		return
	}
	writeSnapshotJSON(w, http.StatusOK, map[string]interface{}{
		"success":     true,
		"snapshot_id": request.SnapshotID,
	})
}

func (n *NetworkManager) deleteSnapshot(w http.ResponseWriter, r *http.Request) {
	if !requirePost(w, r) {
		return
	}
	request, ok := decodeSnapshotRequest(w, r)
	if !ok {
		return
	}
	if request.SnapshotID == "" {
		writeSnapshotError(w, http.StatusBadRequest, errors.New("snapshot_id is required"))
		return
	}
	manager, err := n.snapshotManager()
	if err != nil {
		writeSnapshotError(w, http.StatusServiceUnavailable, err)
		return
	}
	if err := manager.DeleteSnapshot(request.SnapshotID); err != nil {
		writeSnapshotError(w, snapshotErrorStatus(err), err)
		return
	}
	writeSnapshotJSON(w, http.StatusOK, map[string]interface{}{
		"success":     true,
		"snapshot_id": request.SnapshotID,
	})
}

func (n *NetworkManager) expireSnapshots(w http.ResponseWriter, r *http.Request) {
	if !requirePost(w, r) {
		return
	}
	manager, err := n.snapshotManager()
	if err != nil {
		writeSnapshotError(w, http.StatusServiceUnavailable, err)
		return
	}
	reclaimed, err := manager.CleanupExpired(time.Now())
	if err != nil {
		writeSnapshotError(w, snapshotErrorStatus(err), err)
		return
	}
	writeSnapshotJSON(w, http.StatusOK, map[string]interface{}{
		"success":   true,
		"reclaimed": reclaimed,
		"count":     len(reclaimed),
	})
}

func requirePost(w http.ResponseWriter, r *http.Request) bool {
	if r.Method != http.MethodPost {
		writeSnapshotError(w, http.StatusMethodNotAllowed, errors.New("method not allowed"))
		return false
	}
	return true
}

// decodeSnapshotRequest 解析请求体；空体按空请求处理，交由各子命令校验必填项
func decodeSnapshotRequest(w http.ResponseWriter, r *http.Request) (snapshotHTTPRequest, bool) {
	var request snapshotHTTPRequest
	if r.Body == nil {
		return request, true
	}
	if err := json.NewDecoder(r.Body).Decode(&request); err != nil {
		writeSnapshotError(w, http.StatusBadRequest, errors.New("invalid request body"))
		return request, false
	}
	return request, true
}

// snapshotErrorStatus 把快照错误映射为 HTTP 状态码：策略性拒绝与内部故障分开
func snapshotErrorStatus(err error) int {
	switch {
	case errors.Is(err, ErrSnapshotNotFound):
		return http.StatusNotFound
	case errors.Is(err, ErrSnapshotNotReady),
		errors.Is(err, ErrSnapshotExpired),
		errors.Is(err, ErrSnapshotInUse),
		errors.Is(err, ErrSnapshotRollbackFSOnly),
		errors.Is(err, ErrSnapshotMountMismatch):
		return http.StatusConflict
	case errors.Is(err, ErrSnapshotModeUnsupported),
		errors.Is(err, ErrSnapshotNameReserved),
		errors.Is(err, ErrSnapshotIDReserved):
		return http.StatusBadRequest
	default:
		return http.StatusInternalServerError
	}
}

func writeSnapshotJSON(w http.ResponseWriter, status int, payload map[string]interface{}) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	json.NewEncoder(w).Encode(payload)
}

func writeSnapshotError(w http.ResponseWriter, status int, err error) {
	writeSnapshotJSON(w, status, map[string]interface{}{
		"success": false,
		"error":   err.Error(),
	})
}
