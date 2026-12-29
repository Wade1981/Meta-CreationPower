package egress

import (
	"fmt"
	"strings"
)

// maxRules 单个策略允许的规则上限，防止规则集失控拖垮判定路径。
const maxRules = 64

// 判定原因常量（写入审计，便于回溯"为什么放行/拒绝"）。
const (
	reasonAllowRule       = "allow_rule"
	reasonDenyRule        = "deny_rule"
	reasonNoMatch         = "no_match"
	reasonDefaultAllow    = "default_allow"
	reasonDefaultDeny     = "default_deny"
	reasonConnectHostOnly = "connect_host_only"
)

// 协议常量。
const (
	schemeHTTP  = "http"
	schemeHTTPS = "https"
)

// Match 规则命中条件：出现的字段之间为 AND 关系，未出现的字段视为通配。
type Match struct {
	Scheme string   `json:"scheme,omitempty"` // http / https，空表示通配
	Port   int      `json:"port,omitempty"`   // 目的端口，0 表示通配；非 0 时必须同时给出 scheme
	SNI    string   `json:"sni,omitempty"`    // TLS ClientHello SNI，支持 *. 子域通配（不含 apex）
	Host   string   `json:"host,omitempty"`   // HTTP Host，语义同 SNI
	Method []string `json:"method,omitempty"` // 列表内为 OR 关系，空表示通配
	Path   string   `json:"path,omitempty"`   // 精确匹配，或以单个 * 结尾的前缀匹配
}

// Action 命中后的动作。
type Action struct {
	Allow bool `json:"allow"`
}

// Rule 一条有序规则。
type Rule struct {
	Name   string `json:"name"`
	Match  Match  `json:"match"`
	Action Action `json:"action"`
}

// RuleSet 有序规则集：先到先得，第一条命中即决定结果。
type RuleSet []Rule

// Request 一次出网请求的判定输入。
// 说明：CONNECT 隧道看不到加密后的方法与路径，Method/Path 留空，判定粒度退化为主机级。
type Request struct {
	Scheme string
	Host   string
	Port   int
	Method string
	Path   string
	SNI    string
}

// Validate 校验规则集合法性；非法规则必须在下发前拒绝，不得静默丢弃。
func (rs RuleSet) Validate() error {
	if len(rs) > maxRules {
		return fmt.Errorf("too many rules: %d > %d", len(rs), maxRules)
	}
	for index, rule := range rs {
		if err := rule.validate(); err != nil {
			return fmt.Errorf("rule[%d] %q: %w", index, rule.Name, err)
		}
	}
	return nil
}

func (r Rule) validate() error {
	switch strings.ToLower(strings.TrimSpace(r.Match.Scheme)) {
	case "", schemeHTTP, schemeHTTPS:
	default:
		return fmt.Errorf("unsupported scheme %q", r.Match.Scheme)
	}
	if r.Match.Port < 0 || r.Match.Port > 65535 {
		return fmt.Errorf("port %d out of range", r.Match.Port)
	}
	if r.Match.Port != 0 && strings.TrimSpace(r.Match.Scheme) == "" {
		return fmt.Errorf("port requires scheme")
	}
	if r.Match.Path != "" && !strings.HasPrefix(r.Match.Path, "/") {
		return fmt.Errorf("path %q must start with /", r.Match.Path)
	}
	return nil
}

// Decide 按先到先得返回判定结果、命中的规则名与原因。
// 全部规则不命中时返回 (false, "", reasonNoMatch)，由调用方按默认策略处置。
func (rs RuleSet) Decide(req Request) (allow bool, rule string, reason string) {
	for index, item := range rs {
		if !item.matches(req) {
			continue
		}
		name := item.Name
		if name == "" {
			name = fmt.Sprintf("rule-%d", index)
		}
		if item.Action.Allow {
			return true, name, reasonAllowRule
		}
		return false, name, reasonDenyRule
	}
	return false, "", reasonNoMatch
}

func (r Rule) matches(req Request) bool {
	match := r.Match
	if match.Scheme != "" && !strings.EqualFold(strings.TrimSpace(match.Scheme), req.Scheme) {
		return false
	}
	if match.Port != 0 && match.Port != req.Port {
		return false
	}
	if match.SNI != "" && !MatchHost([]string{match.SNI}, req.SNI) {
		return false
	}
	if match.Host != "" && !MatchHost([]string{match.Host}, req.Host) {
		return false
	}
	if len(match.Method) > 0 && !matchMethod(match.Method, req.Method) {
		return false
	}
	if match.Path != "" && !matchPath(match.Path, req.Path) {
		return false
	}
	return true
}

// matchMethod 方法列表为 OR 关系，大小写不敏感。
func matchMethod(methods []string, method string) bool {
	return containsFold(methods, method)
}

// containsFold 判断列表中是否存在大小写不敏感相等的项。
func containsFold(candidates []string, value string) bool {
	for _, item := range candidates {
		if strings.EqualFold(strings.TrimSpace(item), value) {
			return true
		}
	}
	return false
}

// matchPath 默认精确匹配；仅当以单个 * 结尾时按前缀匹配（/v1/* 不命中 /v1）。
func matchPath(pattern, path string) bool {
	if strings.HasSuffix(pattern, "*") {
		return strings.HasPrefix(path, strings.TrimSuffix(pattern, "*"))
	}
	return pattern == path
}

// cloneRuleSet 深拷贝规则集，避免共享 Method 切片。
func cloneRuleSet(rules RuleSet) RuleSet {
	if rules == nil {
		return nil
	}
	cloned := make(RuleSet, len(rules))
	for index, rule := range rules {
		rule.Match.Method = append([]string(nil), rule.Match.Method...)
		cloned[index] = rule
	}
	return cloned
}
