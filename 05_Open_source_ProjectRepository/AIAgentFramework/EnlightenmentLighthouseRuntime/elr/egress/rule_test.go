package egress

import (
	"strings"
	"testing"
)

func TestRuleSetDecide(t *testing.T) {
	rules := RuleSet{
		{Name: "deny-apex", Match: Match{Scheme: "https", Host: "example.com"}, Action: Action{Allow: false}},
		{Name: "allow-subdomains", Match: Match{Scheme: "https", SNI: "*.example.com"}, Action: Action{Allow: true}},
		{Name: "allow-get-api", Match: Match{Host: "api.other.com", Method: []string{"GET", "HEAD"}, Path: "/v1/*"}, Action: Action{Allow: true}},
		{Name: "allow-port", Match: Match{Scheme: "https", Port: 8443, Host: "internal.corp"}, Action: Action{Allow: true}},
	}

	tests := []struct {
		name      string
		request   Request
		wantAllow bool
		wantRule  string
		wantWhy   string
	}{
		{
			name:      "apex 被显式拒绝",
			request:   Request{Scheme: "https", Host: "example.com", Port: 443, Method: "GET", Path: "/"},
			wantAllow: false,
			wantRule:  "deny-apex",
			wantWhy:   reasonDenyRule,
		},
		{
			name:      "子域被通配放行",
			request:   Request{Scheme: "https", Host: "www.example.com", SNI: "www.example.com", Port: 443},
			wantAllow: true,
			wantRule:  "allow-subdomains",
			wantWhy:   reasonAllowRule,
		},
		{
			name:      "深层子域同样命中通配",
			request:   Request{Scheme: "https", Host: "a.b.example.com", SNI: "a.b.example.com", Port: 443},
			wantAllow: true,
			wantRule:  "allow-subdomains",
			wantWhy:   reasonAllowRule,
		},
		{
			name:      "方法命中且路径前缀命中",
			request:   Request{Scheme: "http", Host: "api.other.com", Port: 80, Method: "GET", Path: "/v1/chat"},
			wantAllow: true,
			wantRule:  "allow-get-api",
			wantWhy:   reasonAllowRule,
		},
		{
			name:      "方法列表为 OR，HEAD 同样命中",
			request:   Request{Scheme: "http", Host: "api.other.com", Port: 80, Method: "head", Path: "/v1/embeddings"},
			wantAllow: true,
			wantRule:  "allow-get-api",
			wantWhy:   reasonAllowRule,
		},
		{
			name:      "方法不符即不命中（AND 语义）",
			request:   Request{Scheme: "http", Host: "api.other.com", Port: 80, Method: "POST", Path: "/v1/chat"},
			wantAllow: false,
			wantRule:  "",
			wantWhy:   reasonNoMatch,
		},
		{
			name:      "路径前缀不越界：/v1/* 不命中 /v1",
			request:   Request{Scheme: "http", Host: "api.other.com", Port: 80, Method: "GET", Path: "/v1"},
			wantAllow: false,
			wantRule:  "",
			wantWhy:   reasonNoMatch,
		},
		{
			name:      "端口精确命中",
			request:   Request{Scheme: "https", Host: "internal.corp", Port: 8443, SNI: "internal.corp"},
			wantAllow: true,
			wantRule:  "allow-port",
			wantWhy:   reasonAllowRule,
		},
		{
			name:      "端口不符即不命中",
			request:   Request{Scheme: "https", Host: "internal.corp", Port: 443, SNI: "internal.corp"},
			wantAllow: false,
			wantRule:  "",
			wantWhy:   reasonNoMatch,
		},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			allow, rule, reason := rules.Decide(test.request)
			if allow != test.wantAllow || rule != test.wantRule || reason != test.wantWhy {
				t.Fatalf("Decide = (%v, %q, %q), want (%v, %q, %q)",
					allow, rule, reason, test.wantAllow, test.wantRule, test.wantWhy)
			}
		})
	}
}

func TestRuleSetFirstMatchWins(t *testing.T) {
	rules := RuleSet{
		{Name: "deny-first", Match: Match{Host: "api.example.com"}, Action: Action{Allow: false}},
		{Name: "allow-second", Match: Match{Host: "api.example.com"}, Action: Action{Allow: true}},
	}
	allow, rule, reason := rules.Decide(Request{Scheme: "https", Host: "api.example.com", Port: 443})
	if allow || rule != "deny-first" || reason != reasonDenyRule {
		t.Fatalf("先到先得被破坏: (%v, %q, %q)", allow, rule, reason)
	}
}

func TestRuleSetValidate(t *testing.T) {
	valid := RuleSet{
		{Name: "ok", Match: Match{Scheme: "https", Port: 443, Host: "a.com", Path: "/v1/*"}, Action: Action{Allow: true}},
	}
	if err := valid.Validate(); err != nil {
		t.Fatalf("合法规则被拒: %v", err)
	}

	invalid := []RuleSet{
		{{Name: "port-without-scheme", Match: Match{Port: 443}}},
		{{Name: "bad-scheme", Match: Match{Scheme: "ftp"}}},
		{{Name: "bad-path", Match: Match{Path: "v1/*"}}},
		{{Name: "bad-port", Match: Match{Scheme: "https", Port: 70000}}},
	}
	for _, rules := range invalid {
		if err := rules.Validate(); err == nil {
			t.Fatalf("非法规则未被拒: %+v", rules)
		}
	}

	tooMany := make(RuleSet, maxRules+1)
	if err := tooMany.Validate(); err == nil || !strings.Contains(err.Error(), "too many") {
		t.Fatalf("规则数超限未被拒: %v", err)
	}
}

func TestPolicyDecide(t *testing.T) {
	open := Policy{}
	if allow, _, reason := open.Decide(Request{Host: "anything.example"}); !allow || reason != reasonDefaultAllow {
		t.Fatalf("DefaultDeny=false 必须放行: (%v, %q)", allow, reason)
	}

	closed := DenyAll("cac-1")
	if allow, _, reason := closed.Decide(Request{Host: "anything.example"}); allow || reason != reasonDefaultDeny {
		t.Fatalf("deny-all 必须拒绝: (%v, %q)", allow, reason)
	}

	// Allowlist 是主机级语法糖，展开为兜底规则；显式规则仍先到先得。
	sugar := Policy{
		DefaultDeny: true,
		Allowlist:   []string{"ok.example"},
		Rules: RuleSet{
			{Name: "deny-blocked", Match: Match{Host: "blocked.example"}, Action: Action{Allow: false}},
		},
	}
	if allow, rule, _ := sugar.Decide(Request{Scheme: "http", Host: "ok.example", Port: 80}); !allow || rule != "allowlist:ok.example" {
		t.Fatalf("allowlist 语法糖失效: (%v, %q)", allow, rule)
	}
	if allow, rule, _ := sugar.Decide(Request{Scheme: "http", Host: "blocked.example", Port: 80}); allow || rule != "deny-blocked" {
		t.Fatalf("显式规则未优先: (%v, %q)", allow, rule)
	}
	if allow, _, reason := sugar.Decide(Request{Scheme: "http", Host: "other.example", Port: 80}); allow || reason != reasonDefaultDeny {
		t.Fatalf("未命中必须默认拒绝: (%v, %q)", allow, reason)
	}
}

func TestCredentialGate(t *testing.T) {
	credential := Credential{
		Host:    "api.example.com",
		Header:  "Authorization",
		EnvVar:  "ELR_GATE_TEST",
		Schemes: []string{"https"},
		Ports:   []int{443},
	}
	if !credential.allows(Request{Scheme: "https", Host: "api.example.com", Port: 443}) {
		t.Fatal("完全匹配时应允许注入")
	}
	cases := []struct {
		name    string
		request Request
	}{
		{"协议不符", Request{Scheme: "http", Host: "api.example.com", Port: 443}},
		{"端口不符", Request{Scheme: "https", Host: "api.example.com", Port: 8443}},
		{"主机不符", Request{Scheme: "https", Host: "evil.example.com", Port: 443}},
	}
	for _, test := range cases {
		if credential.allows(test.request) {
			t.Fatalf("%s 时不得注入", test.name)
		}
	}
	if (Credential{Host: "api.example.com"}).allows(Request{Scheme: "https", Host: "api.example.com", Port: 443}) {
		t.Fatal("缺少 header/env_var 的凭证配置必须视为无效")
	}
}
