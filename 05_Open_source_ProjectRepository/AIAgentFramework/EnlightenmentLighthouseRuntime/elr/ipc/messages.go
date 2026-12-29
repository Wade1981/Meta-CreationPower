// Package ipc provides inter-process communication for ELR sandbox managers.
// This file defines all IPC message types and constants.
package ipc

// IPC 请求类型常量
const (
	// 模型操作
	ReqModelLoad    = "model.load"
	ReqModelPredict = "model.predict"
	ReqModelStop    = "model.stop"
	ReqModelList    = "model.list"

	// 沙箱操作
	ReqSandboxCreate = "sandbox.create"
	ReqSandboxStart  = "sandbox.start"
	ReqSandboxStop   = "sandbox.stop"
	ReqSandboxDelete = "sandbox.delete"
	ReqSandboxList   = "sandbox.list"

	// 快照操作（P3，契约先行：控制面已按此命名对外暴露）
	ReqSnapshotCreate   = "sandbox.snapshot"
	ReqSnapshotList     = "sandbox.snapshot.list"
	ReqSnapshotRestore  = "sandbox.snapshot.restore"
	ReqSnapshotRollback = "sandbox.rollback"
	ReqSnapshotDelete   = "sandbox.snapshot.delete"
	ReqSnapshotExpire   = "sandbox.snapshot.expire"

	// 项目操作
	ReqProjectDeploy   = "project.deploy"
	ReqProjectUndeploy = "project.undeploy"
	ReqProjectStart    = "project.start"
	ReqProjectStop     = "project.stop"

	// 系统操作
	ReqPing     = "ping"
	ReqShutdown = "shutdown"
)

// IPC 响应类型常量
const (
	RespSuccess = "success"
	RespError   = "error"
	RespPong    = "pong"
)

// IPCRequest 表示一个 IPC 请求
type IPCRequest struct {
	Type      string                 `json:"type"`
	SandboxID string                 `json:"sandbox_id,omitempty"`
	ModelID   string                 `json:"model_id,omitempty"`
	ProjectID string                 `json:"project_id,omitempty"`
	Data      map[string]interface{} `json:"data,omitempty"`
	RequestID string                 `json:"request_id"`
}

// IPCResponse 表示一个 IPC 响应
type IPCResponse struct {
	Type      string                 `json:"type"`
	RequestID string                 `json:"request_id"`
	Success   bool                   `json:"success"`
	Data      map[string]interface{} `json:"data,omitempty"`
	Error     string                 `json:"error,omitempty"`
}

// NewRequest 创建新的 IPC 请求
func NewRequest(reqType, requestID string) *IPCRequest {
	return &IPCRequest{
		Type:      reqType,
		RequestID: requestID,
		Data:      make(map[string]interface{}),
	}
}

// NewResponse 创建新的 IPC 响应
func NewResponse(requestID string, success bool, data map[string]interface{}, errMsg string) *IPCResponse {
	resp := &IPCResponse{
		RequestID: requestID,
		Success:   success,
		Data:      data,
		Error:     errMsg,
	}
	if success {
		resp.Type = RespSuccess
	} else {
		resp.Type = RespError
	}
	return resp
}

// NewErrorResponse 创建错误响应
func NewErrorResponse(requestID, errMsg string) *IPCResponse {
	return NewResponse(requestID, false, nil, errMsg)
}

// NewSuccessResponse 创建成功响应
func NewSuccessResponse(requestID string, data map[string]interface{}) *IPCResponse {
	return NewResponse(requestID, true, data, "")
}
