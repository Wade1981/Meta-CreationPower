//go:build linux

package egress

import (
	"fmt"
	"os"
	"os/exec"
	"strings"
)

// NewOSProvider 返回当前平台的出网强制实现。
func NewOSProvider(runner Runner) OSProvider {
	if runner == nil {
		runner = ExecRunner{}
	}
	return &linuxProvider{runner: runner}
}

// linuxProvider 通过 nftables 按 cgroup v2 匹配封堵沙箱进程的非回环出网。
// 无 root 或缺少 nft/cgroup v2 时返回明确错误，由 CAC 事务保持原态。
type linuxProvider struct {
	runner Runner
}

func (p *linuxProvider) Name() string { return "linux-nftables" }

func (p *linuxProvider) Apply(containerID string, target Target, policy Policy) error {
	if os.Geteuid() != 0 {
		return fmt.Errorf("nftables egress control requires root; slirp4netns 集成需在容器启动器中完成（当前未接入）")
	}
	if _, err := exec.LookPath("nft"); err != nil {
		return fmt.Errorf("nft binary not found: %v", err)
	}
	if strings.TrimSpace(target.CgroupPath) == "" {
		return fmt.Errorf("container %s has no cgroup v2 selector; cannot scope egress rules", containerID)
	}

	if err := p.ensureTable(); err != nil {
		return err
	}
	if err := p.Remove(containerID); err != nil {
		return err
	}

	chain := chainName(containerID)
	level, path := cgroupSelector(target.CgroupPath)
	if _, err := p.runner.Run("nft", "add", "chain", "inet", "elr_egress", chain,
		"{", "type", "filter", "hook", "output", "priority", "-10", ";", "policy", "accept", ";", "}"); err != nil {
		return fmt.Errorf("create nft chain %s: %v", chain, err)
	}

	match := []string{"socket", "cgroupv2", "level", fmt.Sprint(level), path}
	rules := [][]string{
		append(append([]string{}, match...), "ip", "daddr", "!=", "127.0.0.1", "drop"),
		append(append([]string{}, match...), "ip6", "daddr", "!=", "::1", "drop"),
	}
	if policy.DNSDeny {
		rules = append(rules,
			append(append([]string{}, match...), "udp", "dport", "53", "drop"),
			append(append([]string{}, match...), "tcp", "dport", "53", "drop"),
		)
	}
	for _, rule := range rules {
		args := append([]string{"add", "rule", "inet", "elr_egress", chain}, rule...)
		if _, err := p.runner.Run("nft", args...); err != nil {
			_ = p.Remove(containerID)
			return fmt.Errorf("add nft rule in %s: %v", chain, err)
		}
	}
	return nil
}

func (p *linuxProvider) Remove(containerID string) error {
	chain := chainName(containerID)
	_, _ = p.runner.Run("nft", "flush", "chain", "inet", "elr_egress", chain)
	_, _ = p.runner.Run("nft", "delete", "chain", "inet", "elr_egress", chain)
	return nil
}

func (p *linuxProvider) ensureTable() error {
	if _, err := p.runner.Run("nft", "list", "table", "inet", "elr_egress"); err == nil {
		return nil
	}
	if _, err := p.runner.Run("nft", "add", "table", "inet", "elr_egress"); err != nil {
		return fmt.Errorf("create nft table: %v", err)
	}
	return nil
}

func chainName(containerID string) string {
	replacer := strings.NewReplacer("-", "_", ".", "_", "/", "_", ":", "_")
	return "out_" + replacer.Replace(containerID)
}

// cgroupSelector 将 cgroup 路径拆成 nft 需要的层级与路径。
func cgroupSelector(cgroupPath string) (int, string) {
	trimmed := strings.Trim(cgroupPath, "/")
	if trimmed == "" {
		return 0, "/"
	}
	return len(strings.Split(trimmed, "/")), "/" + trimmed
}
