// Package egress 实现个人端出网门控的数据面：本地代理 + 平台策略下发。
// 设计要点：沙箱进程在 OS 层只被允许访问回环（代理），代理按 CAC 策略执行
// 默认拒绝、白名单、DNS 拒绝与凭证注入，因此不存在“状态显示关门、网络实际放行”。
package egress

import (
	"net"
	"sort"
	"strings"
)

// Policy 出网策略（由 CAC 状态迁移产生）。
// Rules 与 Allowlist 并存：Allowlist 是主机级语法糖，展开为等效规则追加在显式规则之后，
// 因此 P1 的 --allow 契约无需改动即可继续工作。
type Policy struct {
	DefaultDeny    bool
	Allowlist      []string
	DNSDeny        bool
	ManagementDeny bool
	Version        string
	Rules          RuleSet
}

// DenyAll 构造全拒绝策略。
func DenyAll(version string) Policy {
	return Policy{DefaultDeny: true, DNSDeny: true, Version: version}
}

// Allows 判断目标主机是否允许连接。
func (p Policy) Allows(host string) bool {
	if !p.DefaultDeny {
		return true
	}
	return MatchHost(p.Allowlist, host)
}

// Normalize 返回去重、去空白并排序的白名单副本，同时深拷贝规则集（规则顺序即优先级，不排序）。
func (p Policy) Normalize() Policy {
	p.Allowlist = NormalizeAllowlist(p.Allowlist)
	p.Rules = cloneRuleSet(p.Rules)
	return p
}

// Decide 按规则集判定一次出网请求，返回是否放行、命中的规则名与可解释原因。
// 语义：显式规则先到先得；未命中时追加的 allowlist 规则兜底；仍不命中则按 DefaultDeny 处置。
func (p Policy) Decide(req Request) (allow bool, rule string, reason string) {
	if rules := p.effectiveRules(); len(rules) > 0 {
		allow, rule, reason = rules.Decide(req)
		if reason != reasonNoMatch {
			return allow, rule, reason
		}
	}
	if !p.DefaultDeny {
		return true, "", reasonDefaultAllow
	}
	return false, "", reasonDefaultDeny
}

// effectiveRules 把 Allowlist 展开为主机级放行规则，追加在显式规则之后。
func (p Policy) effectiveRules() RuleSet {
	if len(p.Rules) == 0 && len(p.Allowlist) == 0 {
		return nil
	}
	rules := make(RuleSet, 0, len(p.Rules)+len(p.Allowlist))
	rules = append(rules, p.Rules...)
	for _, host := range NormalizeAllowlist(p.Allowlist) {
		rules = append(rules, Rule{
			Name:   "allowlist:" + host,
			Match:  Match{Host: host},
			Action: Action{Allow: true},
		})
	}
	return rules
}

// NormalizeAllowlist 去空白、去重并保持稳定顺序。
func NormalizeAllowlist(allowlist []string) []string {
	seen := make(map[string]struct{}, len(allowlist))
	result := make([]string, 0, len(allowlist))
	for _, item := range allowlist {
		entry := normalizeEntry(item)
		if entry == "" {
			continue
		}
		if _, ok := seen[entry]; ok {
			continue
		}
		seen[entry] = struct{}{}
		result = append(result, entry)
	}
	sort.Strings(result)
	return result
}

func normalizeEntry(entry string) string {
	return canonicalHost(entry)
}

// MatchHost 按白名单匹配主机，支持精确主机、IP 与 *.example.com 通配。
func MatchHost(allowlist []string, host string) bool {
	host = canonicalHost(host)
	if host == "" {
		return false
	}
	for _, raw := range allowlist {
		entry := normalizeEntry(raw)
		if entry == "" {
			continue
		}
		if strings.HasPrefix(entry, "*.") {
			suffix := entry[1:] // ".example.com"
			if strings.HasSuffix(host, suffix) && len(host) > len(suffix) {
				return true
			}
			continue
		}
		if strings.HasPrefix(entry, ".") {
			if strings.HasSuffix(host, entry) && len(host) > len(entry) {
				return true
			}
			continue
		}
		if host == entry {
			return true
		}
	}
	return false
}

// canonicalHost 归一化主机名：小写、去端口、去结尾点。
func canonicalHost(host string) string {
	host = strings.TrimSpace(strings.ToLower(host))
	if host == "" {
		return ""
	}
	if h, _, err := net.SplitHostPort(host); err == nil {
		host = h
	}
	return strings.TrimSuffix(host, ".")
}
