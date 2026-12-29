package elr

import (
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"

	"elr.local/egress"
)

// egressAuditFileName 每容器出网裁决审计文件名。
const egressAuditFileName = "egress-audit.jsonl"

// newEgressManager 构造出网门控管理器：平台强制 + 每容器本地代理。
func newEgressManager(runtime *Runtime) *egress.Manager {
	return egress.NewManager(
		egress.NewOSProvider(nil),
		func(containerID string) (egress.Target, error) {
			container, err := runtime.GetContainer(containerID)
			if err != nil {
				return egress.Target{}, err
			}
			return egress.Target{
				ContainerID: container.ID,
				WorkDir:     container.Dir,
				Executable:  SandboxExecutablePath(container.Dir),
				CgroupPath:  readSandboxCgroup(container.Dir),
				Seatbelt:    filepath.Join(container.Dir, "bin", "sandbox.sb"),
				Credentials: append([]egress.Credential(nil), container.EgressCredentials...),
			}, nil
		},
		func(event egress.Event) {
			appendEgressAudit(runtime, event)
			// 熔断触发：未接线时静默跳过，不影响出网审计
			if breaker := circuitBreakerFor(runtime); breaker != nil {
				breaker.Observe(event)
			}
		},
	)
}

// applyEgressProxyEnv 为沙箱管理器子进程注入本地代理环境变量。
// 存在代理时，即使容器处于 OPEN 且带白名单，外部访问也只能经代理按策略放行。
func applyEgressProxyEnv(cmd *exec.Cmd, containerDir string) {
	endpoint, err := egress.ReadEndpoint(containerDir)
	if err != nil || endpoint.Proxy == "" {
		return
	}
	proxyURL := "http://" + endpoint.Proxy
	env := cmd.Env
	if len(env) == 0 {
		env = os.Environ()
	}
	env = append(env,
		"HTTP_PROXY="+proxyURL,
		"HTTPS_PROXY="+proxyURL,
		"ALL_PROXY="+proxyURL,
		"NO_PROXY=127.0.0.1,localhost,::1",
	)
	cmd.Env = env
}

// appendEgressAudit 将出网裁决事件追加到容器审计文件（不含凭证值）。
func appendEgressAudit(runtime *Runtime, event egress.Event) {
	if event.ContainerID == "" {
		return
	}
	container, err := runtime.GetContainer(event.ContainerID)
	if err != nil || container.Dir == "" {
		return
	}
	data, err := json.Marshal(event)
	if err != nil {
		return
	}
	file, err := os.OpenFile(filepath.Join(container.Dir, egressAuditFileName), os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o600)
	if err != nil {
		return
	}
	defer file.Close()
	_, _ = file.Write(append(data, '\n'))
}
