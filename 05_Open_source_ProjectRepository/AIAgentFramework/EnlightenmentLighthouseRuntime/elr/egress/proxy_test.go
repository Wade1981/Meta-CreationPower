package egress

import (
	"bufio"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"sync"
	"testing"
	"time"
)

func newTestClient(t *testing.T, proxyAddr string) *http.Client {
	t.Helper()
	proxyURL, err := url.Parse("http://" + proxyAddr)
	if err != nil {
		t.Fatalf("parse proxy url: %v", err)
	}
	return &http.Client{
		Timeout:   5 * time.Second,
		Transport: &http.Transport{Proxy: http.ProxyURL(proxyURL)},
	}
}

func TestProxyDeniesWhenPolicyClosed(t *testing.T) {
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Write([]byte("should-not-reach"))
	}))
	defer upstream.Close()

	var mu sync.Mutex
	var events []Event
	proxy := NewProxy("c1", func(event Event) {
		mu.Lock()
		events = append(events, event)
		mu.Unlock()
	})
	addr, err := proxy.Start()
	if err != nil {
		t.Fatalf("start proxy: %v", err)
	}
	defer proxy.Close()
	proxy.UpdatePolicy(DenyAll("cac-1"))

	response, err := newTestClient(t, addr).Get(upstream.URL)
	if err != nil {
		t.Fatalf("proxy request error: %v", err)
	}
	defer response.Body.Close()
	if response.StatusCode != http.StatusForbidden {
		t.Fatalf("status = %d, want 403", response.StatusCode)
	}
	body, _ := io.ReadAll(response.Body)
	if strings.Contains(string(body), "should-not-reach") {
		t.Fatal("closed policy leaked upstream content")
	}

	mu.Lock()
	defer mu.Unlock()
	if len(events) != 1 || events[0].Decision != DecisionDeny || events[0].Host != "127.0.0.1" {
		t.Fatalf("audit events = %+v", events)
	}
	if events[0].Reason == "" || events[0].Policy != "cac-1" {
		t.Fatalf("audit event missing reason/version: %+v", events[0])
	}
}

func TestProxyAllowsAllowlistedAndInjectsCredential(t *testing.T) {
	t.Setenv("ELR_TEST_EGRESS_SECRET", "s3cr3t-value")

	var received string
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		received = r.Header.Get("Authorization")
		w.Write([]byte("ok"))
	}))
	defer upstream.Close()

	proxy := NewProxy("c1", nil)
	proxy.SetCredentials([]Credential{{Host: "127.0.0.1", Header: "Authorization", EnvVar: "ELR_TEST_EGRESS_SECRET"}})
	addr, err := proxy.Start()
	if err != nil {
		t.Fatalf("start proxy: %v", err)
	}
	defer proxy.Close()
	proxy.UpdatePolicy(Policy{DefaultDeny: true, Allowlist: []string{"127.0.0.1"}, Version: "cac-2"})

	response, err := newTestClient(t, addr).Get(upstream.URL)
	if err != nil {
		t.Fatalf("proxy request error: %v", err)
	}
	defer response.Body.Close()
	body, _ := io.ReadAll(response.Body)
	if response.StatusCode != http.StatusOK || string(body) != "ok" {
		t.Fatalf("status = %d body = %s", response.StatusCode, body)
	}
	if received != "s3cr3t-value" {
		t.Fatalf("credential not injected, got %q", received)
	}
	if strings.Contains(string(body), "s3cr3t-value") {
		t.Fatal("credential leaked into response")
	}
}

func TestProxyConnectDeniedWithoutAllowlist(t *testing.T) {
	proxy := NewProxy("c1", nil)
	addr, err := proxy.Start()
	if err != nil {
		t.Fatalf("start proxy: %v", err)
	}
	defer proxy.Close()
	proxy.UpdatePolicy(DenyAll("cac-1"))

	conn, err := net.DialTimeout("tcp", addr, 3*time.Second)
	if err != nil {
		t.Fatalf("dial proxy: %v", err)
	}
	defer conn.Close()
	if _, err = conn.Write([]byte("CONNECT blocked.example:443 HTTP/1.1\r\nHost: blocked.example:443\r\n\r\n")); err != nil {
		t.Fatalf("write CONNECT: %v", err)
	}
	reader := bufio.NewReader(conn)
	statusLine, err := reader.ReadString('\n')
	if err != nil {
		t.Fatalf("read status: %v", err)
	}
	if !strings.Contains(statusLine, "403") {
		t.Fatalf("CONNECT status = %q, want 403", strings.TrimSpace(statusLine))
	}
}

func TestParseAllowlist(t *testing.T) {
	got := ParseAllowlist(" a.com, *.b.com ,a.com, ")
	if len(got) != 2 || got[0] != "*.b.com" || got[1] != "a.com" {
		t.Fatalf("ParseAllowlist = %v", got)
	}
	if ParseAllowlist("  ") != nil {
		t.Fatal("empty allowlist must be nil")
	}
}
