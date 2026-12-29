//go:build darwin

package egress

import (
	"fmt"
	"os"
	"strings"
)

// NewOSProvider 返回当前平台的出网强制实现。
func NewOSProvider(runner Runner) OSProvider {
	if runner == nil {
		runner = ExecRunner{}
	}
	return &darwinProvider{runner: runner}
}

// darwinProvider 依赖容器启动时以 seatbelt 配置把沙箱管理器限制为“仅回环”，
// 策略变更通过本地代理动态生效；若容器未以 seatbelt 启动，则明确报错。
type darwinProvider struct {
	runner Runner
}

func (p *darwinProvider) Name() string { return "darwin-seatbelt" }

func (p *darwinProvider) Apply(containerID string, target Target, policy Policy) error {
	if strings.TrimSpace(target.Seatbelt) == "" {
		return fmt.Errorf("container %s has no seatbelt profile; cannot enforce egress", containerID)
	}
	data, err := os.ReadFile(target.Seatbelt)
	if err != nil {
		return fmt.Errorf("read seatbelt profile: %v", err)
	}
	profile := string(data)
	if !strings.Contains(profile, "deny network-outbound") {
		return fmt.Errorf("seatbelt profile %s does not deny outbound network", target.Seatbelt)
	}
	if !strings.Contains(profile, "127.0.0.1") {
		return fmt.Errorf("seatbelt profile %s does not allow loopback proxy", target.Seatbelt)
	}
	return nil
}

func (p *darwinProvider) Remove(containerID string) error {
	// seatbelt 为进程启动时静态生效，撤销策略由 CAC 状态与代理策略承担。
	return nil
}
