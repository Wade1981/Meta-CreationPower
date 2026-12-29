//go:build windows

package egress

import (
	"fmt"
	"os"
	"strings"
	"syscall"
	"unsafe"

	"golang.org/x/sys/windows/registry"
)

const (
	windowsNonLoopbackV4 = "0.0.0.0-126.255.255.255,128.0.0.0-255.255.255.255"
	windowsNonLoopbackV6 = "::2-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff"
)

var (
	kernel32        = syscall.NewLazyDLL("kernel32.dll")
	getLongPathName = kernel32.NewProc("GetLongPathNameW")
)

// resolveProgramPath 将 8.3 短路径转换为长路径；netsh 无法解析短路径形式的程序名。
func resolveProgramPath(path string) string {
	pointer, err := syscall.UTF16PtrFromString(path)
	if err != nil {
		return path
	}
	buffer := make([]uint16, 1024)
	length, _, _ := getLongPathName.Call(
		uintptr(unsafe.Pointer(pointer)),
		uintptr(unsafe.Pointer(&buffer[0])),
		uintptr(len(buffer)),
	)
	if length == 0 || length > uintptr(len(buffer)) {
		return path
	}
	return syscall.UTF16ToString(buffer[:length])
}

// NewOSProvider 返回当前平台的出网强制实现。
func NewOSProvider(runner Runner) OSProvider {
	if runner == nil {
		runner = ExecRunner{}
	}
	return &windowsProvider{runner: runner, checkPolicy: localRulesPolicyCheck}
}

// windowsProvider 通过 Windows 防火墙按每容器独立沙箱二进制路径封堵出网。
// 沙箱进程只被允许访问回环（本地代理），真实外部访问全部由代理由策略放行。
type windowsProvider struct {
	runner      Runner
	checkPolicy func() error // 为空时跳过组策略校验（仅供单元测试注入）
}

// firewallRule 单条防火墙规则描述。
type firewallRule struct {
	name  string
	extra []string
}

func (p *windowsProvider) Name() string { return "windows-firewall" }

func (p *windowsProvider) Apply(containerID string, target Target, policy Policy) error {
	if target.Executable == "" {
		return fmt.Errorf("sandbox executable path is empty")
	}
	if p.checkPolicy != nil {
		if err := p.checkPolicy(); err != nil {
			return err
		}
	}
	if err := p.ensureLocalRulesEffective(); err != nil {
		return err
	}
	if err := p.ensureFirewallEnabled(); err != nil {
		return err
	}
	program := resolveProgramPath(target.Executable)
	if _, err := os.Stat(program); err != nil {
		return fmt.Errorf("sandbox executable unavailable: %v", err)
	}
	if err := p.Remove(containerID); err != nil {
		return err
	}

	rules := []firewallRule{
		{ruleName(containerID, "V4"), []string{"protocol=any", "remoteip=" + windowsNonLoopbackV4}},
		{ruleName(containerID, "V6"), []string{"protocol=any", "remoteip=" + windowsNonLoopbackV6}},
	}
	if policy.DNSDeny {
		rules = append(rules,
			firewallRule{ruleName(containerID, "DNS-UDP"), []string{"protocol=udp", "remoteport=53", "remoteip=any"}},
			firewallRule{ruleName(containerID, "DNS-TCP"), []string{"protocol=tcp", "remoteport=53", "remoteip=any"}},
		)
	}

	for _, rule := range rules {
		args := []string{
			"advfirewall", "firewall", "add", "rule",
			"name=" + rule.name,
			"dir=out",
			"action=block",
			"program=" + program,
			"enable=yes",
			"profile=any",
		}
		args = append(args, rule.extra...)
		if output, err := p.runner.Run("netsh", args...); err != nil {
			return fmt.Errorf("add firewall rule %s: %v: %s", rule.name, err, strings.TrimSpace(decodeConsoleOutput(output)))
		}
		if err := p.verify(rule.name); err != nil {
			return err
		}
	}
	return nil
}

func (p *windowsProvider) Remove(containerID string) error {
	for _, suffix := range []string{"V4", "V6", "DNS-UDP", "DNS-TCP"} {
		name := ruleName(containerID, suffix)
		// 删除不存在的规则会返回非零，这里只要求最终状态无规则。
		_, _ = p.runner.Run("netsh", "advfirewall", "firewall", "delete", "rule", "name="+name)
	}
	return nil
}

// localRulesPolicyCheck 校验组策略是否接管防火墙。
// 组策略接管后本地规则会被忽略（表现为 LocalFirewallRules: N/A (GPO-store only)），
// 此时必须明确失败，否则会出现“规则已写入但不生效”的假关门。
func localRulesPolicyCheck() error {
	for _, profile := range []string{"DomainProfile", "PrivateProfile", "PublicProfile"} {
		key, err := registry.OpenKey(registry.LOCAL_MACHINE,
			`SOFTWARE\Policies\Microsoft\WindowsFirewall\`+profile, registry.QUERY_VALUE)
		if err != nil {
			continue
		}
		merge, _, mergeErr := key.GetIntegerValue("AllowLocalPolicyMerge")
		enabled, _, enabledErr := key.GetIntegerValue("EnableFirewall")
		key.Close()
		if mergeErr == nil && merge == 0 {
			return fmt.Errorf("windows firewall policy is managed by group policy (AllowLocalPolicyMerge=0); local egress rules are ignored")
		}
		if enabledErr == nil && enabled == 0 {
			return fmt.Errorf("windows firewall is disabled by group policy (EnableFirewall=0); egress rules cannot take effect")
		}
	}
	return nil
}

// decodeConsoleOutput 兼容 netsh 在管道下输出的 UTF-16LE 编码。
func decodeConsoleOutput(data []byte) string {
	if len(data) >= 2 && data[1] == 0 {
		builder := make([]rune, 0, len(data)/2)
		for i := 0; i+1 < len(data); i += 2 {
			builder = append(builder, rune(uint16(data[i])|uint16(data[i+1])<<8))
		}
		return string(builder)
	}
	return string(data)
}

// ensureLocalRulesEffective 校验本地防火墙规则是否被组策略忽略。
func (p *windowsProvider) ensureLocalRulesEffective() error {
	output, err := p.runner.Run("netsh", "advfirewall", "show", "allprofiles")
	if err != nil {
		return fmt.Errorf("query windows firewall policy store: %v: %s", err, strings.TrimSpace(decodeConsoleOutput(output)))
	}
	if strings.Contains(decodeConsoleOutput(output), "GPO-store only") {
		return fmt.Errorf("windows firewall is managed by group policy (LocalFirewallRules: GPO-store only); local egress rules would be ignored, refusing to close")
	}
	return nil
}

// ensureFirewallEnabled 校验 Windows 防火墙已启用；未启用时规则不会生效，
// 必须明确失败，避免出现“状态关门、网络放行”。
func (p *windowsProvider) ensureFirewallEnabled() error {
	output, err := p.runner.Run("netsh", "advfirewall", "show", "allprofiles", "state")
	if err != nil {
		return fmt.Errorf("query windows firewall state: %v: %s", err, strings.TrimSpace(decodeConsoleOutput(output)))
	}
	enabled, disabled := 0, 0
	for _, line := range strings.Split(decodeConsoleOutput(output), "\n") {
		normalized := strings.ToUpper(strings.TrimSpace(line))
		if !strings.Contains(normalized, "STATE") {
			continue
		}
		switch {
		case strings.HasSuffix(normalized, "OFF"):
			disabled++
		case strings.HasSuffix(normalized, "ON"):
			enabled++
		}
	}
	if enabled == 0 || disabled > 0 {
		return fmt.Errorf("windows firewall is not fully enabled (on=%d off=%d); egress rules cannot take effect, enable it via 'netsh advfirewall set allprofiles state on'", enabled, disabled)
	}
	return nil
}

func (p *windowsProvider) verify(name string) error {
	output, err := p.runner.Run("netsh", "advfirewall", "firewall", "show", "rule", "name="+name)
	if err != nil {
		return fmt.Errorf("verify firewall rule %s: %v", name, err)
	}
	if !strings.Contains(decodeConsoleOutput(output), name) {
		return fmt.Errorf("verify firewall rule %s: rule not found after add", name)
	}
	return nil
}

func ruleName(containerID, suffix string) string {
	return "ELR-CAC-" + sanitizeRulePart(containerID) + "-" + suffix
}

func sanitizeRulePart(value string) string {
	replacer := strings.NewReplacer(`\`, "-", `/`, "-", ":", "-", " ", "-")
	return replacer.Replace(value)
}
