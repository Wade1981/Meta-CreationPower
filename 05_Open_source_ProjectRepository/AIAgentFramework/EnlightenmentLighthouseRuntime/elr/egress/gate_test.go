package egress

import (
	"bufio"
	"net"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"sync"
	"testing"
	"time"
)

// auditRecorder 收集代理审计事件，供断言使用。
type auditRecorder struct {
	mu     sync.Mutex
	events []Event
}

func (r *auditRecorder) record(event Event) {
	r.mu.Lock()
	r.events = append(r.events, event)
	r.mu.Unlock()
}

func (r *auditRecorder) snapshot() []Event {
	r.mu.Lock()
	defer r.mu.Unlock()
	return append([]Event(nil), r.events...)
}

func startTestProxy(t *testing.T, recorder *auditRecorder, policy Policy, credentials []Credential) string {
	t.Helper()
	proxy := NewProxy("gate-test", recorder.record)
	addr, err := proxy.Start()
	if err != nil {
		t.Fatalf("start proxy: %v", err)
	}
	t.Cleanup(func() { _ = proxy.Close() })
	proxy.SetCredentials(credentials)
	proxy.UpdatePolicy(policy)
	return addr
}

func proxyClient(t *testing.T, addr string) *http.Client {
	t.Helper()
	proxyURL, err := url.Parse("http://" + addr)
	if err != nil {
		t.Fatalf("parse proxy url: %v", err)
	}
	return &http.Client{
		Timeout:   5 * time.Second,
		Transport: &http.Transport{Proxy: http.ProxyURL(proxyURL)},
	}
}

func TestProxyRuleMethodAndPath(t *testing.T) {
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Write([]byte("ok"))
	}))
	defer upstream.Close()

	recorder := &auditRecorder{}
	addr := startTestProxy(t, recorder, Policy{
		DefaultDeny: true,
		Version:     "cac-7",
		Rules: RuleSet{
			{Name: "allow-get-v1", Match: Match{Host: "127.0.0.1", Method: []string{"GET"}, Path: "/v1/*"}, Action: Action{Allow: true}},
		},
	}, nil)

	client := proxyClient(t, addr)

	response, err := client.Get(upstream.URL + "/v1/chat")
	if err != nil {
		t.Fatalf("GET 被放行时不应报错: %v", err)
	}
	response.Body.Close()
	if response.StatusCode != http.StatusOK {
		t.Fatalf("GET /v1/chat status = %d, want 200", response.StatusCode)
	}

	postResponse, err := client.Post(upstream.URL+"/v1/chat", "application/json", strings.NewReader("{}"))
	if err != nil {
		t.Fatalf("POST 请求应返回拒绝而非网络错误: %v", err)
	}
	postResponse.Body.Close()
	if postResponse.StatusCode != http.StatusForbidden {
		t.Fatalf("POST /v1/chat status = %d, want 403", postResponse.StatusCode)
	}

	pathResponse, err := client.Get(upstream.URL + "/other")
	if err != nil {
		t.Fatalf("路径不符应返回拒绝而非网络错误: %v", err)
	}
	pathResponse.Body.Close()
	if pathResponse.StatusCode != http.StatusForbidden {
		t.Fatalf("GET /other status = %d, want 403", pathResponse.StatusCode)
	}

	var allowedEvent *Event
	for _, event := range recorder.snapshot() {
		if event.Decision == DecisionAllow {
			matched := event
			allowedEvent = &matched
		}
	}
	if allowedEvent == nil || allowedEvent.Rule != "allow-get-v1" || allowedEvent.Path != "/v1/chat" || allowedEvent.Method != "GET" {
		t.Fatalf("放行事件缺少规则/路径信息: %+v", recorder.snapshot())
	}
}

func TestProxyConnectAuditsHostOnly(t *testing.T) {
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {}))
	defer upstream.Close()

	recorder := &auditRecorder{}
	addr := startTestProxy(t, recorder, Policy{
		DefaultDeny: true,
		Version:     "cac-8",
		Rules: RuleSet{
			{Name: "allow-host", Match: Match{Host: "127.0.0.1"}, Action: Action{Allow: true}},
		},
	}, nil)

	conn, err := net.DialTimeout("tcp", addr, 3*time.Second)
	if err != nil {
		t.Fatalf("dial proxy: %v", err)
	}
	defer conn.Close()
	target := strings.TrimPrefix(upstream.URL, "http://")
	if _, err = conn.Write([]byte("CONNECT " + target + " HTTP/1.1\r\nHost: " + target + "\r\n\r\n")); err != nil {
		t.Fatalf("write CONNECT: %v", err)
	}
	statusLine, err := bufio.NewReader(conn).ReadString('\n')
	if err != nil {
		t.Fatalf("read status: %v", err)
	}
	if !strings.Contains(statusLine, "200") {
		t.Fatalf("CONNECT status = %q, want 200", strings.TrimSpace(statusLine))
	}

	events := recorder.snapshot()
	if len(events) == 0 {
		t.Fatal("CONNECT 未产生审计事件")
	}
	last := events[len(events)-1]
	if last.Reason != reasonConnectHostOnly || last.Scheme != schemeHTTPS || last.Port == 0 {
		t.Fatalf("CONNECT 审计未标注主机粒度: %+v", last)
	}
	if last.Method != "" || last.Path != "" {
		t.Fatalf("CONNECT 不应声称看到方法/路径: %+v", last)
	}
}

func TestProxyInjectGateBlocksCredential(t *testing.T) {
	t.Setenv("ELR_TEST_GATE_SECRET", "gate-secret")

	var received string
	var calls int
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls++
		received = r.Header.Get("Authorization")
		w.Write([]byte("ok"))
	}))
	defer upstream.Close()

	recorder := &auditRecorder{}
	addr := startTestProxy(t, recorder, Policy{
		DefaultDeny: true,
		Version:     "cac-9",
		Rules: RuleSet{
			{Name: "allow-host", Match: Match{Host: "127.0.0.1"}, Action: Action{Allow: true}},
		},
	}, []Credential{{
		Host:    "127.0.0.1",
		Header:  "Authorization",
		EnvVar:  "ELR_TEST_GATE_SECRET",
		Schemes: []string{"https"}, // 本请求为明文 http，闸门必须拦截
	}})

	response, err := proxyClient(t, addr).Get(upstream.URL + "/v1/chat")
	if err != nil {
		t.Fatalf("非严格模式应放行请求: %v", err)
	}
	defer response.Body.Close()
	if response.StatusCode != http.StatusOK || calls != 1 {
		t.Fatalf("status = %d calls = %d, want 200/1", response.StatusCode, calls)
	}
	if received != "" {
		t.Fatalf("闸门拦截后仍注入了凭证: %q", received)
	}

	found := false
	for _, event := range recorder.snapshot() {
		if event.Decision == DecisionBlocked && event.Reason == reasonInjectGateBlocked {
			found = true
		}
		if strings.Contains(event.Reason, "gate-secret") {
			t.Fatal("审计事件中出现了凭证值")
		}
	}
	if !found {
		t.Fatalf("未记录注入闸门拦截事件: %+v", recorder.snapshot())
	}
}

func TestProxyInjectGateStrictRejectsRequest(t *testing.T) {
	t.Setenv("ELR_TEST_STRICT_SECRET", "strict-secret")

	var calls int
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls++
		w.Write([]byte("ok"))
	}))
	defer upstream.Close()

	addr := startTestProxy(t, &auditRecorder{}, Policy{
		DefaultDeny: true,
		Version:     "cac-10",
		Rules: RuleSet{
			{Name: "allow-host", Match: Match{Host: "127.0.0.1"}, Action: Action{Allow: true}},
		},
	}, []Credential{{
		Host:   "127.0.0.1",
		Header: "Authorization",
		EnvVar: "ELR_TEST_STRICT_SECRET",
		Ports:  []int{1}, // 端口必然不匹配
		Strict: true,
	}})

	response, err := proxyClient(t, addr).Get(upstream.URL)
	if err != nil {
		t.Fatalf("严格模式拒绝应返回 403 而非网络错误: %v", err)
	}
	defer response.Body.Close()
	if response.StatusCode != http.StatusForbidden {
		t.Fatalf("status = %d, want 403", response.StatusCode)
	}
	if calls != 0 {
		t.Fatalf("严格模式拦截后仍访问了上游: calls = %d", calls)
	}
}

func TestProxyCredentialMissingIsAudited(t *testing.T) {
	var received string
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		received = r.Header.Get("Authorization")
		w.Write([]byte("ok"))
	}))
	defer upstream.Close()

	recorder := &auditRecorder{}
	addr := startTestProxy(t, recorder, Policy{
		DefaultDeny: true,
		Version:     "cac-11",
		Rules: RuleSet{
			{Name: "allow-host", Match: Match{Host: "127.0.0.1"}, Action: Action{Allow: true}},
		},
	}, []Credential{{
		Host:   "127.0.0.1",
		Header: "Authorization",
		EnvVar: "ELR_TEST_ABSENT_SECRET", // 宿主未设置该变量
	}})

	response, err := proxyClient(t, addr).Get(upstream.URL)
	if err != nil {
		t.Fatalf("凭证缺失不应阻断请求: %v", err)
	}
	defer response.Body.Close()
	if response.StatusCode != http.StatusOK || received != "" {
		t.Fatalf("status = %d received = %q, want 200/空", response.StatusCode, received)
	}

	found := false
	for _, event := range recorder.snapshot() {
		if event.Decision == DecisionBlocked && event.Reason == reasonCredentialMissing {
			found = true
		}
	}
	if !found {
		t.Fatalf("未记录凭证缺失事件: %+v", recorder.snapshot())
	}
}
