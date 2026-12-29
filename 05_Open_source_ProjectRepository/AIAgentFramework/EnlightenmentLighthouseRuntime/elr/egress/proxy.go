package egress

import (
	"errors"
	"io"
	"net"
	"net/http"
	"os"
	"strconv"
	"strings"
	"sync"
	"time"
)

// Decision 代理裁决结果。
type Decision string

const (
	DecisionAllow Decision = "allow"
	DecisionDeny  Decision = "deny"
	// DecisionBlocked 表示请求已放行但凭证注入被闸门拦截（区别于整请求被拒）。
	DecisionBlocked Decision = "blocked"
)

// 凭证闸门审计原因。
const (
	reasonInjectGateBlocked = "inject_gate_blocked"
	reasonCredentialMissing = "credential_missing"
)

// Event 出网裁决审计事件（不含凭证值）。
type Event struct {
	ContainerID string    `json:"container_id"`
	Scheme      string    `json:"scheme,omitempty"`
	Host        string    `json:"host"`
	Port        int       `json:"port,omitempty"`
	Method      string    `json:"method"`
	Path        string    `json:"path,omitempty"`
	Rule        string    `json:"rule,omitempty"`
	Decision    Decision  `json:"decision"`
	Reason      string    `json:"reason"`
	Policy      string    `json:"policy_version"`
	Timestamp   time.Time `json:"timestamp"`
}

// AuditFunc 审计回调。
type AuditFunc func(Event)

// Credential 凭证注入规则：仅对匹配的主机/协议/端口注入，值运行时从宿主环境读取。
// Schemes 与 Ports 为空表示不限制；Strict 为真时闸门拦截将直接拒绝请求。
type Credential struct {
	Host    string   `json:"host"`    // 精确主机或 *.domain
	Header  string   `json:"header"`  // 注入的请求头，例如 Authorization
	EnvVar  string   `json:"env_var"` // 宿主环境变量名，明文不进入沙箱
	Schemes []string `json:"schemes,omitempty"`
	Ports   []int    `json:"ports,omitempty"`
	Strict  bool     `json:"strict,omitempty"`
}

// allows 注入闸门：scheme、host、port 三重复核，任一不符即不得注入。
func (c Credential) allows(req Request) bool {
	if c.Header == "" || c.EnvVar == "" || c.Host == "" {
		return false
	}
	if !MatchHost([]string{c.Host}, req.Host) {
		return false
	}
	if len(c.Schemes) > 0 && !containsFold(c.Schemes, req.Scheme) {
		return false
	}
	if len(c.Ports) > 0 {
		matched := false
		for _, port := range c.Ports {
			if port == req.Port {
				matched = true
				break
			}
		}
		if !matched {
			return false
		}
	}
	return true
}

// Proxy 单容器回环出网代理。
type Proxy struct {
	containerID string
	audit       AuditFunc

	mu          sync.RWMutex
	policy      Policy
	credentials []Credential

	listener  net.Listener
	server    *http.Server
	transport *http.Transport
}

// NewProxy 创建代理；审计回调可为空。
func NewProxy(containerID string, audit AuditFunc) *Proxy {
	transport := &http.Transport{
		Proxy:               nil,
		DialContext:         (&net.Dialer{Timeout: 10 * time.Second}).DialContext,
		TLSHandshakeTimeout: 10 * time.Second,
		DisableKeepAlives:   false,
	}
	return &Proxy{
		containerID: containerID,
		audit:       audit,
		policy:      DenyAll("cac-0"),
		transport:   transport,
	}
}

// SetCredentials 设置凭证注入规则。
func (p *Proxy) SetCredentials(credentials []Credential) {
	p.mu.Lock()
	p.credentials = append([]Credential(nil), credentials...)
	p.mu.Unlock()
}

// UpdatePolicy 更新策略，后续请求立即生效。
func (p *Proxy) UpdatePolicy(policy Policy) {
	p.mu.Lock()
	p.policy = policy.Normalize()
	p.mu.Unlock()
}

// Policy 返回当前策略副本（规则集深拷贝，避免调用方改写影响运行时）。
func (p *Proxy) Policy() Policy {
	p.mu.RLock()
	defer p.mu.RUnlock()
	return p.policy.clone()
}

// clone 返回不共享切片的策略副本。
func (p Policy) clone() Policy {
	p.Allowlist = append([]string(nil), p.Allowlist...)
	p.Rules = cloneRuleSet(p.Rules)
	return p
}

// Start 在回环上监听并开始服务。
func (p *Proxy) Start() (string, error) {
	listener, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		return "", err
	}
	p.listener = listener
	p.server = &http.Server{Handler: p, ReadHeaderTimeout: 10 * time.Second}
	go func() {
		_ = p.server.Serve(listener)
	}()
	return listener.Addr().String(), nil
}

// Addr 返回监听地址；未启动时为空字符串。
func (p *Proxy) Addr() string {
	if p.listener == nil {
		return ""
	}
	return p.listener.Addr().String()
}

// Close 停止监听。
func (p *Proxy) Close() error {
	if p.server != nil {
		_ = p.server.Close()
	}
	if p.transport != nil {
		p.transport.CloseIdleConnections()
	}
	if p.listener != nil {
		return p.listener.Close()
	}
	return nil
}

// ServeHTTP 同时处理 CONNECT 隧道与普通 HTTP 转发。
func (p *Proxy) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	if r.Method == http.MethodConnect {
		p.handleConnect(w, r)
		return
	}
	p.handleForward(w, r)
}

func (p *Proxy) handleConnect(w http.ResponseWriter, r *http.Request) {
	host := canonicalHost(r.Host)
	if host == "" {
		http.Error(w, "egress: missing host", http.StatusBadRequest)
		return
	}
	// CONNECT 隧道内层流量已加密，判定粒度只能到主机/端口；Method/Path 留空，原因显式标注。
	request := Request{Scheme: schemeHTTPS, Host: host, Port: requestPort(r.Host, schemeHTTPS), SNI: host}
	if !p.authorize(w, r, request) {
		return
	}

	target, err := net.DialTimeout("tcp", r.Host, 10*time.Second)
	if err != nil {
		http.Error(w, "egress: upstream unreachable", http.StatusBadGateway)
		return
	}

	hijacker, ok := w.(http.Hijacker)
	if !ok {
		target.Close()
		http.Error(w, "egress: hijacking unsupported", http.StatusInternalServerError)
		return
	}
	client, _, err := hijacker.Hijack()
	if err != nil {
		target.Close()
		return
	}
	if _, err = client.Write([]byte("HTTP/1.1 200 Connection Established\r\n\r\n")); err != nil {
		client.Close()
		target.Close()
		return
	}

	go func() {
		defer target.Close()
		defer client.Close()
		_, _ = io.Copy(target, client)
	}()
	defer target.Close()
	defer client.Close()
	_, _ = io.Copy(client, target)
}

func (p *Proxy) handleForward(w http.ResponseWriter, r *http.Request) {
	target := r.URL.Host
	if target == "" {
		target = r.Host
	}
	host := canonicalHost(target)
	if host == "" {
		http.Error(w, "egress: missing host", http.StatusBadRequest)
		return
	}
	request := Request{
		Scheme: schemeHTTP,
		Host:   host,
		Port:   requestPort(target, schemeHTTP),
		Method: r.Method,
		Path:   r.URL.Path,
	}
	if !p.authorize(w, r, request) {
		return
	}

	outbound := r.Clone(r.Context())
	outbound.RequestURI = ""
	outbound.URL.Scheme = "http"
	if outbound.URL.Host == "" {
		outbound.URL.Host = r.Host
	}
	removeHopByHopHeaders(outbound.Header)
	if err := p.injectCredentials(outbound, request); err != nil {
		http.Error(w, "egress denied by credential gate: "+reasonInjectGateBlocked, http.StatusForbidden)
		return
	}

	response, err := p.transport.RoundTrip(outbound)
	if err != nil {
		http.Error(w, "egress: upstream unreachable", http.StatusBadGateway)
		return
	}
	defer response.Body.Close()
	removeHopByHopHeaders(response.Header)
	for key, values := range response.Header {
		for _, value := range values {
			w.Header().Add(key, value)
		}
	}
	w.WriteHeader(response.StatusCode)
	_, _ = io.Copy(w, response.Body)
}

// authorize 按规则集判定请求并写审计；CONNECT 放行原因固定标注为主机粒度。
func (p *Proxy) authorize(w http.ResponseWriter, r *http.Request, request Request) bool {
	policy := p.Policy()
	allowed, rule, reason := policy.Decide(request)
	if allowed && request.Scheme == schemeHTTPS {
		reason = reasonConnectHostOnly
	}
	p.record(request, rule, allowed, reason, policy.Version)
	if !allowed {
		http.Error(w, "egress denied by CAC policy: "+reason, http.StatusForbidden)
		return false
	}
	return true
}

// injectCredentials 按注入闸门校验后注入凭证。
// 返回错误表示严格模式下闸门拦截，调用方必须拒绝请求；非严格模式仅记录审计并放行。
func (p *Proxy) injectCredentials(r *http.Request, request Request) error {
	p.mu.RLock()
	credentials := append([]Credential(nil), p.credentials...)
	policyVersion := p.policy.Version
	p.mu.RUnlock()

	for _, credential := range credentials {
		if !credential.allows(request) {
			if credential.Host != "" && MatchHost([]string{credential.Host}, request.Host) {
				p.recordBlocked(request, reasonInjectGateBlocked, policyVersion)
				if credential.Strict {
					return errInjectGateBlocked
				}
			}
			continue
		}
		secret := os.Getenv(credential.EnvVar)
		if secret == "" {
			p.recordBlocked(request, reasonCredentialMissing, policyVersion)
			continue
		}
		r.Header.Set(credential.Header, secret)
	}
	return nil
}

// errInjectGateBlocked 表示严格模式下凭证闸门拦截，请求必须失败。
var errInjectGateBlocked = errors.New("egress: credential gate blocked")

func (p *Proxy) record(request Request, rule string, allowed bool, reason, version string) {
	if p.audit == nil {
		return
	}
	decision := DecisionDeny
	if allowed {
		decision = DecisionAllow
	}
	event := p.baseEvent(request, decision, reason, version)
	event.Rule = rule
	p.audit(event)
}

// recordBlocked 记录"请求已放行但凭证未注入"的事件，与整请求被拒区分开。
func (p *Proxy) recordBlocked(request Request, reason, version string) {
	if p.audit == nil {
		return
	}
	p.audit(p.baseEvent(request, DecisionBlocked, reason, version))
}

func (p *Proxy) baseEvent(request Request, decision Decision, reason, version string) Event {
	return Event{
		ContainerID: p.containerID,
		Scheme:      request.Scheme,
		Host:        request.Host,
		Port:        request.Port,
		Method:      request.Method,
		Path:        request.Path,
		Decision:    decision,
		Reason:      reason,
		Policy:      version,
		Timestamp:   time.Now().UTC(),
	}
}

// requestPort 从 host:port 解析端口；缺省时按协议取默认端口。
func requestPort(hostPort, scheme string) int {
	if _, port, err := net.SplitHostPort(hostPort); err == nil {
		if value, convErr := strconv.Atoi(port); convErr == nil {
			return value
		}
	}
	if scheme == schemeHTTPS {
		return 443
	}
	return 80
}

func removeHopByHopHeaders(header http.Header) {
	for _, key := range []string{
		"Connection", "Proxy-Connection", "Keep-Alive", "Proxy-Authenticate",
		"Proxy-Authorization", "Te", "Trailer", "Transfer-Encoding", "Upgrade",
	} {
		header.Del(key)
	}
}

// ParseAllowlist 将逗号分隔的白名单拆分为切片。
func ParseAllowlist(value string) []string {
	if strings.TrimSpace(value) == "" {
		return nil
	}
	return NormalizeAllowlist(strings.Split(value, ","))
}
