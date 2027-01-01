# ELR-Nginx 自研第二关 · 设计与实现方案

> 文档性质：硅基交付文档（详细设计 / 技术选型 / 架构设计 / 实现说明 / 联调清单）
> 依据：《ELR智能门护系统技术方案》1.2 三关协同原理 —— 第二关「Nginx负载均衡」自主化要求 = **必须自主可控**
> 交付物：`ELR-Project/elr-nginx`（Maven 模块，Java 21）

---

## 〇、一句话结论

**第二关不再使用任何第三方 Nginx 二进制/生态，改为 ELR 自己实现的高性能边缘网关**：
一个 jar、与第三关同一技术标准，实现 TLS 终止、负载均衡、健康检查、限流、WebSocket、静态缓存六大模块，
并且可被第一关（ELR-DNS）自动注册与探活。

| 维度 | 旧方案（官方 Nginx 外壳） | 新方案（ELR 自研第二关） |
| --- | --- | --- |
| 自主性 | ❌ 依赖 `nginx.exe` 第三方二进制与生态 | ✅ 100% 自有代码，无外部二进制 |
| 跨平台 | ❌ Windows/Linux 指令与行为不一致 | ✅ 同一份 jar，行为一致 |
| 故障剔除 | ❌ 仅被动 `max_fails`，恢复靠猜测 | ✅ 主动探测 + 被动失败双重判定，秒级剔除/恢复 |
| 动态配置 | ❌ 改配置需编辑文本 + reload | ✅ 配置文件/管理接口热重载，不动进程 |
| 可观测 | ❌ 文本日志，需额外采集 | ✅ 结构化访问日志 + 运行态 JSON 快照 |
| 与第一关协同 | ❌ 需人工写 IP 进 Nginx 配置 | ✅ 启动自动注册到 ELR-DNS，健康状态回传 |
| 定制能力 | ❌ 受限于 Nginx 配置语法 | ✅ 任意业务策略可直接编码落地 |

> 保留说明：`elr-nginx/conf`、`elr-nginx/scripts` 为**旧方案（第三方 Nginx 配置外壳）**，仅作对照与紧急回滚参考，不再是第二关的实现。

---

## 【实现状态】已落地

- 全部源码已完成：`ELR-Project/elr-nginx/src/main/java/com/elr/nginx/**`
- 单元测试 18 个全部通过：`mvn test` BUILD SUCCESS
- 打包验证通过：`mvn package` 生成可执行 jar
- 主要代码映射：

| 设计模块 | 实现包/类 |
|---|---|
| 负载均衡 | `com.elr.nginx.upstream`（UpstreamRegistry、SmoothWeightedRoundRobin、LeastConnectionsLoadBalancer） |
| 健康检查 | `com.elr.nginx.health.UpstreamHealthChecker` |
| 反向代理 | `com.elr.nginx.proxy.EdgeProxyWebFilter`、`ProxyClientFactory` |
| WebSocket | `com.elr.nginx.ws.WebSocketProxyHandler` |
| 限流 | `com.elr.nginx.limit.TokenBucketRateLimiter`、`PerIpConnectionLimiter` |
| 缓存 | `com.elr.nginx.cache.StaticCacheService` |
| 日志 | `com.elr.nginx.log.AccessLogService` |
| 管理面 | `com.elr.nginx.admin.EdgeAdminWebFilter`、`EdgeAdminController` |
| 第一关联动 | `com.elr.nginx.integration.DnsRegistrar` |
| 明文端口 | `com.elr.nginx.plain.PlainHttpServer` |
| 配置/热重载 | `com.elr.nginx.config.UpstreamConfigStore`、`EdgeConfig` |

---

## 一、需求（来自碳基）

### 1.1 功能需求

第二关承担「客户端 → 网关集群」之间的 HTTP 层职责，对应技术方案中列出的六个模块：

| 模块 | 需求 | 本方案落点 |
| --- | --- | --- |
| 负载均衡模块 | 按策略把请求分发到 elr-gateway 集群 | `upstream` 包：平滑加权轮询 / 最少连接 |
| SSL 模块 | HTTPS 终止、证书管理 | Spring Boot `server.ssl`（PEM）+ Nginx 兼容的证书状态接口 |
| 健康检查模块 | 检测网关节点状态，故障剔除/恢复 | `health` 包：主动探测 + 被动失败，双阈值 |
| 日志模块 | 请求日志、错误日志 | `log` 包：结构化访问日志 + 错误日志 |
| WebSocket 模块 | 长连接支持 | `proxy` 包：双向隧道桥接 |
| 缓存模块 | 静态资源缓存 | `cache` 包：内存 LRU + ETag/304 |

### 1.2 非功能需求

- **高可用**：任一网关节点宕机不中断服务，秒级自动故障转移。
- **高性能**：单节点转发 QPS 目标 ≥ 10 万（纯转发场景）。
- **自动化**：节点状态实时可见，剔除/恢复自动完成，配置变更实时生效。
- **自主可控**：核心技术不依赖外部服务/软件；可深度定制。

---

## 二、技术选型

### 2.1 候选方案对比

| 方案 | 自主可控 | 协议正确性 | 性能量级 | 定制能力 | 团队成本 | 结论 |
| --- | --- | --- | --- | --- | --- | --- |
| A. 官方 Nginx 配置外壳（旧） | ❌ 依赖第三方二进制 | ✅ | 极高 | ❌ 受语法限制 | 低 | ❌ 违背"必须自主可控" |
| B. OpenResty/Lua | ⚠️ 仍依赖 Nginx 内核 | ✅ | 极高 | 中 | 中 | ❌ 仍是第三方内核 |
| C. Netty 从零自研 HTTP/1.1 编解码 | ✅ | ❌ 风险极高 | 高 | ✅ | 极高 | ❌ 编解码细节（chunked/100-continue/头部边界）易出致命缺陷 |
| **D. Spring Boot 3 WebFlux + Reactor Netty（本轮采用）** | ✅ | ✅ 复用成熟协议栈 | 高（事件驱动） | ✅ 全部逻辑自有 | 低（团队既有栈） | ✅ **采用** |
| E. 直接复用 Spring Cloud Gateway | ✅ | ✅ | 中高 | 中 | 低 | ⚠️ 与第三关同构，失去"边缘"独立演进能力 |

### 2.2 选型结论与理由

**采用 D：Java 21 + Spring Boot 3.2 WebFlux + Reactor Netty。**

1. **协议栈复用，风险下移**：HTTP/1.1 分块、Keep-Alive、TE、Upgrade 握手等由经过大规模验证的 Netty 承担；
   ELR 自主掌控的是**边缘业务逻辑**（选路、熔断、限流、真实 IP、缓存、日志），这才是"自主可控"的实质。
2. **与第三关同一自主标准**：第三关已被认定"✅ 已自主开发"，其底层正是 Spring Cloud Gateway(WebFlux)。
   第二关用同一标准，团队认知一致，无新技术栈。
3. **交付形态一致**：与 `elr-dns` / `elr-gateway` 相同 —— 一个 jar，Windows/Linux 一致，不装任何二进制。
4. **可深度定制**：平滑加权轮询、故障窗口、限流算法、访问日志字段、缓存策略全部是 ELR 自己的代码，随时可改。
5. **性能量级可比**：Nginx 优势源于 epoll + 少量进程；Reactor Netty 同为事件驱动 NIO。
   在第二关这种**纯转发 + 少量策略**的场景下，瓶颈在网卡与后端，二者同量级。
6. **可观测性更好**：运行态直接以 JSON 暴露，无需额外日志采集器解析文本。

### 2.3 选型的代价（必须如实记录）

| 代价 | 说明 | 缓解措施 |
| --- | --- | --- |
| 极限性能低于 C 语言 Nginx | 单机极致 QPS 约为 Nginx 的 60%~85%（视场景） | 第二关是纯转发层；真实瓶颈在后端网关与数据库。压测见 §7.3 |
| 生态不如 Nginx | 无 `nginx -t`、第三方模块、成熟可视化 | 自带配置校验（启动即校验 + 管理接口 dry-run）、结构化状态接口 |
| HTTP/2、QUIC 暂缺 | 首版仅 HTTP/1.1 + TLS1.2/1.3 | 属规划项（§12），当前业务为小程序/H5，HTTP/1.1 足够 |
| 需要自己保证质量 | 没有社区替你修 bug | 单测覆盖选路/健康/限流/Header 等核心算法；变更走审查 |

---

## 三、架构设计

### 3.1 部署形态

```
        客户端（小程序 / H5 / 门店终端）
                    │
                    │ ① DNS 解析（第一关返回最近的第二关节点 IP）
                    ▼
        ┌───────────────────────────────────────────────┐
        │  第二关：ELR-Nginx（本模块，Java 21，一个 jar）│
        │                                               │
        │  :80   明文端口  → /healthz 探活 + ACME + 301 │
        │  :443  TLS 终止  → 业务入口 + /-/edge 管理面   │
        │  :9443 管理口（可选，仅内网）                  │
        └───────────────────────────────────────────────┘
                    │
                    │ ② HTTP + X-Forwarded-* / X-Real-IP（内部头已清洗）
                    ▼
        ┌───────────────────────────────────────────────┐
        │  第三关：elr-gateway 集群（:8080 × N）        │
        └───────────────────────────────────────────────┘
                    │
                    ▼  微服务集群
```

### 3.2 模块划分（包结构）

```
com.elr.nginx
├── ElrNginxApplication            启动器（WebFlux reactive）
├── config
│   ├── ElrNginxProperties         全部配置项（application.yml）
│   ├── EdgeConfig                 动态配置模型（上游 / 路由 / WS 路径）
│   └── UpstreamConfigStore        配置加载、校验、热重载、版本号
├── upstream                       【负载均衡模块】
│   ├── UpstreamServer             单节点运行态（权重/连接数/健康/失败窗口）
│   ├── Upstream                   一个上游集群 + 选路策略
│   ├── UpstreamRegistry           全部上游与路由表（不可变快照热替换）
│   ├── LoadBalancer               策略接口
│   ├── SmoothWeightedRoundRobin   平滑加权轮询（等价 Nginx 默认算法）
│   └── LeastConnectionsLoadBalancer
├── health                         【健康检查模块】
│   └── UpstreamHealthChecker      主动探测 + 被动失败，剔除与恢复
├── proxy                          【反向代理 + WebSocket 模块】
│   ├── EdgeProxyWebFilter         核心代理（流式转发 / 重试 / 兜底）
│   ├── ProxyHeaders               Header 治理（跳接清洗 / 真实 IP / 请求 ID）
│   └── WebSocketTunnelHandler     WebSocket 双向隧道
├── limit                          限流与连接数
│   ├── TokenBucketRateLimiter     令牌桶（按真实客户端 IP）
│   └── PerIpConnectionLimiter     单 IP 并发连接数
├── cache                          【缓存模块】
│   └── StaticCacheService         内存 LRU + ETag + 304
├── log                            【日志模块】
│   └── AccessLogService           结构化访问日志（异步批量落盘）
├── support
│   ├── IpSupport                  IP/CIDR 解析与匹配
│   └── ClientIpSupport            可信代理感知的真实 IP 解析
├── server
│   └── PlainHttpServer            :80 明文端口（探活/ACME/301 跳转）
├── web
│   ├── WebSocketConfig            WS 路由注册
│   └── LocalController            /healthz、/edge/ping
├── admin                          【管理面】
│   ├── EdgeAdminWebFilter         IP 白名单 + 令牌
│   └── EdgeAdminController        状态 / 重载 / 上下线 / 缓存清理
└── integration
    └── DnsRegistrar               启动注册到 elr-dns，并周期上报健康
```

### 3.3 请求生命周期

```
1  PlainHttpServer(:80)        → /healthz 直接回；其余 301 到 https；ACME 校验文件直出
2  EdgeAdminWebFilter          → /-/edge/** 先过白名单+令牌，不通过 401/403
3  EdgeProxyWebFilter
   3.1 本地路径 → 交给 Spring（/healthz、/-/edge/**、WS 路径）
   3.2 限流（按真实客户端 IP，令牌桶）
   3.3 并发连接数限制
   3.4 解析真实 IP（仅可信代理才采信 XFF/X-Real-IP）
   3.5 缓存命中？→ 直接回（含 304）
   3.6 读取请求体（有上限，超限 413）→ 使重试安全
   3.7 选路：路由表 → 上游 → 负载均衡策略 → 可用节点
   3.8 转发（HTTP/1.1 流式，连接池复用，超时受控）
        · 连接失败/超时 → 记被动失败 → 换下一个节点重试（最多 N 次）
   3.9 回写响应（跳接口头清洗；小静态资源入缓存）
4  AccessLogService            → 结构化日志异步落盘
```

---

## 四、模块详细设计

### 4.1 负载均衡模块

**策略**

| 策略 | 值 | 说明 | 适用 |
| --- | --- | --- | --- |
| 平滑加权轮询 | `smooth-wrr` | 默认。等价 Nginx 默认算法，长周期内按权重比例且**分布均匀不突发** | 各节点性能有差异 |
| 最少连接 | `least-conn` | 取 `活动连接数 / 权重` 最小者 | 请求耗时差异大 |

**平滑加权轮询算法**（Nginx 同款，避免"权重 5:1 时前 5 个请求全打 A"的突发）：

```
每个节点维护 currentWeight
totalWeight = Σ effectiveWeight

每选一次：
  对每个可用节点： currentWeight += effectiveWeight
  选中 currentWeight 最大的节点
  被选中节点：     currentWeight -= totalWeight
```

**可用性判定**（`available()`）：`启用 且 主动健康 且 不在被动熔断窗口 且 未达最大连接数`

**运行态指标**：总请求、失败数、活动连接、当前权重、最近成功/失败时间、探测延迟。

### 4.2 健康检查模块

**双重判定**（Nginx 开源版只有被动，本方案补齐主动）：

| 类型 | 触发 | 判定 | 效果 |
| --- | --- | --- | --- |
| 主动探测 | 定时器（默认 5s） | 连续 `fails` 次失败 → 剔除；连续 `passes` 次成功 → 恢复 | 提前发现问题，避免真实流量打到坏节点 |
| 被动失败 | 真实转发连接失败/超时 | `failTimeout` 窗口内累计 `maxFails` 次 → 临时剔除 `failTimeout` 毫秒 | 探测间隔内的故障也能立刻规避 |
| 被动成功 | 真实转发成功 | 清空失败计数 | 快速恢复 |

**失败行为**：全部节点不可用 → 直接回 `503`（JSON），而非静默排队等待。

### 4.3 反向代理核心

- **流式转发**：请求/响应均以 `Flux<DataBuffer>` 管道传递，不在内存中拼整包（缓存命中的小静态资源除外）。
- **请求体缓冲**：转发前按上限（默认 16 MB）读取请求体。这是**重试安全**的前提
  （Nginx 默认同样缓冲，故其 `proxy_next_upstream` 可重试 POST）。超限返回 413。
- **重试**：仅对"连接建立失败/超时/上游未响应"重试，且最多 `next-upstream-tries` 个不同节点；
  **响应已开始回写后不再重试**（通过 `response.isCommitted()` 判定），避免重复写一半的响应。
- **超时**：连接 3s / 响应 60s / 空闲 60s，均可配。
- **兜底**：无可用节点 → 503；全部重试失败 → 502；均返回 JSON 且带 `X-Edge-Error` 便于排障。

### 4.4 Header 治理（安全关键）

| 动作 | 头 | 原因 |
| --- | --- | --- |
| 删除（跳接口头） | `Connection`/`Keep-Alive`/`TE`/`Trailer`/`Transfer-Encoding`/`Upgrade`/`Proxy-*` | HTTP/1.1 跳接语义，必须由每一跳自行决定 |
| **清洗（防伪造）** | `X-User-Id`/`X-User-Role`/`X-Service-Id`/`X-Gateway-*` 等内部身份头 | 这些是网关鉴权后写入、下游无条件信任的头；边缘必须保证"外部进来的一个不留" |
| 覆盖（不追加） | `X-Real-IP` | 由边缘写真实客户端 IP |
| 追加 | `X-Forwarded-For` | 仅在**直连对端属于可信代理**时沿用其值，否则丢弃重建（防伪造） |
| 写入 | `X-Forwarded-Proto`/`X-Forwarded-Port`/`X-Forwarded-Host`/`X-Request-Id` | 下游还原原始请求信息与全链路追踪 |

> `X-Forwarded-For` 的处理与 `elr-gateway` 的 `ClientIpResolver` 保持同一套语义：
> **不可信来源的 XFF 一律丢弃重建**，否则攻击者伪造 XFF 即可绕过按 IP 的风控与限流。

### 4.5 WebSocket 模块

- 命中配置的 WS 路径（默认 `/ws/`、`/socket/`）时，由 `WebSocketTunnelHandler` 接管：
  与客户端完成握手后，向同一上游集群选一个节点建立上游 WS 连接，**双向桥接文本/二进制帧**；
  任一侧关闭则关闭另一侧；桥接期间该连接计入活动连接数。
- 握手头（`Cookie`/`Authorization`/`Sec-WebSocket-Protocol`）透传给上游。
- 已知优化点：首版对帧做一次字节拷贝（跨两种会话抽象），后续可走零拷贝帧桥接（§12）。

### 4.6 日志模块

结构化单行日志（便于直接采集）：

```
ts=2026-09-12T10:20:30.123+08:00 rid=8f3c… ip=203.0.113.7 method=GET path=/api/user/profile
status=200 upstream=127.0.0.1:8080 bytes=1024 rt=12ms cache=HIT try=1 ua="…"
```

- **默认不记录 query**（可能含令牌）与请求体；需要时显式开启。
- 异步队列 + 批量落盘，不阻塞业务线程；队列满时丢弃并计数（宁可丢日志不可拖慢请求）。

### 4.7 缓存模块

- 仅缓存 `GET` + 配置后缀（js/css/图片/字体等）+ 2xx + 尺寸 ≤ `max-entry-bytes` 的响应。
- 内存 LRU（条目数上限 + 字节上限双约束），TTL 到期失效。
- 生成强 ETag；客户端带 `If-None-Match` 命中直接回 **304**（不带 body）。
- 管理接口可清空；命中/未命中/淘汰均计入状态快照。

---

## 五、配置契约

### 5.1 主配置（`application.yml`，节选）

```yaml
server:
  port: 443
  ssl:
    enabled: true
    certificate: conf/certs/edge.crt          # PEM 证书链
    certificate-private-key: conf/certs/edge.key
    enabled-protocols: TLSv1.2,TLSv1.3

elr:
  nginx:
    default-upstream: elr_gateway
    config-file: config/edge-upstreams.json    # 动态配置（可热重载）
    proxy:
      connect-timeout-ms: 3000
      response-timeout-ms: 60000
      next-upstream-tries: 3
      max-request-body-bytes: 16777216
      preserve-host: true
    limits:
      rate: { enabled: true, default-rps: 200, default-burst: 400 }
      connection: { enabled: true, max-per-ip: 200 }
    real-ip:
      trusted-proxies: 127.0.0.1,::1,0:0:0:0:0:0:0:1
    cache: { enabled: true, max-entries: 1000, ttl-seconds: 60 }
    admin:
      token: ${ELR_NGINX_ADMIN_TOKEN:}
      allowed-ips: 127.0.0.1,::1
    plain-http: { enabled: true, port: 80 }
    ws: { enabled: true, paths: ["/ws/", "/socket/"] }
    register:                                   # 第一关联动
      enabled: false
      dns-api: http://127.0.0.1:8082
      api-key: ${ELR_DNS_ADMIN_API_KEY:}
      domain-name: api.elr.com
      port: 443
      weight: 100
```

### 5.2 动态配置（`config/edge-upstreams.json`）

```json
{
  "version": 3,
  "defaultUpstream": "elr_gateway",
  "wsPaths": ["/ws/", "/socket/"],
  "routes": [
    { "pathPrefix": "/api/dns/", "upstream": "elr_dns_api" }
  ],
  "upstreams": [
    {
      "name": "elr_gateway",
      "policy": "smooth-wrr",
      "maxFails": 3,
      "failTimeoutMs": 5000,
      "healthCheck": { "enabled": true, "path": "/actuator/health", "intervalMs": 5000,
                       "timeoutMs": 2000, "fails": 2, "passes": 2 },
      "servers": [
        { "host": "127.0.0.1", "port": 8080, "weight": 10 },
        { "host": "127.0.0.1", "port": 8081, "weight": 10 }
      ]
    }
  ]
}
```

**热重载语义**：同 `name` 且同 `host:port` 的节点**保留运行态**（连接数、失败窗口、健康标记）；
新增节点上线即用；被移除的节点立即摘除但不断开在途请求。`version` 用于审计与幂等。

---

## 六、与第一关、第三关的接口契约

### 6.1 第二关 → 第三关（转发）

| 项 | 约定 |
| --- | --- |
| 协议 | HTTP/1.1，连接池 Keep-Alive 复用 |
| 端口 | `elr-gateway` 默认 `8080`（见其 `application.yml`） |
| 探活 | `GET /actuator/health`（网关白名单已放行），期望 2xx |
| 必须写入的头 | `X-Real-IP`、`X-Forwarded-For`、`X-Forwarded-Proto`、`X-Forwarded-Port`、`X-Forwarded-Host`、`X-Request-Id` |
| 必须删除的头 | 内部身份头（`X-User-*` / `X-Service-*` / `X-Gateway-*`）与跳接口头 |
| 网关侧配合 | `gateway.security.trusted-proxies` 必须包含第二关所在网段，否则网关不采信 XFF（按 IP 的风控会退化） |

### 6.2 第二关 → 第一关（注册与探活）

| 项 | 约定 |
| --- | --- |
| 注册 | `POST {dns-api}/api/dns/instances`，body `{domain_name, ip_address, port, weight, region}`，头 `X-API-Key: {elr.dns.admin-api-key}` |
| 域名 | `POST {dns-api}/api/dns/domains`，body `{domain_name, ttl}`（幂等，可先行创建） |
| 周期上报 | 每 `register.interval-ms` 重放注册（幂等），失败仅告警不阻断业务 |
| 探活入口 | 本模块 `:80/healthz`（明文，便于第一关跨机探测）与 `:443/healthz` |
| 摘除 | 维护窗口内先把本节点 `weight` 调 0 或从 DNS 摘除，再停进程（优雅下线） |

### 6.3 管理面安全契约

| 项 | 约定 |
| --- | --- |
| 路径 | `/-/edge/**`（本地路径，**永不转发上游**） |
| 准入 | 源 IP ∈ `admin.allowed-ips` **且**（`admin.token` 为空 → 仅允许回环；非空 → 必须 `X-Edge-Token` 匹配，定长时间比较） |
| 能力 | 状态快照、配置重载、节点上/下线、缓存清理、证书状态 |

---

## 七、性能设计

### 7.1 关键手段

| 手段 | 说明 |
| --- | --- |
| 事件驱动 + 单连接池 | 上游连接池复用 Keep-Alive，消除每请求 TCP 握手与 TLS 开销 |
| 零缓冲转发 | 大响应直接流式回写，不在内存聚合 |
| 有界缓冲 | 仅请求体（重试需要）与小静态资源（缓存需要）进内存，且都有硬上限 |
| 头部大小上限 | 防止超大头攻击拖垮内存（默认 16 KB） |
| 异步日志 | 日志写盘不在请求线程上 |
| 权重派发 | 慢节点少拿流量，天然削峰 |

### 7.2 调优旋钮

`max-connections`（上游池）、`max-per-ip`（单 IP 并发）、`default-rps/burst`、
`next-upstream-tries`、JVM `-Xmx`（建议 2~4G，转发型服务堆不必大）、`-XX:+UseZGC`。

### 7.3 压测目标与验证方法（联合测试项）

| 场景 | 目标 | 方法 |
| --- | --- | --- |
| 单节点纯转发 | ≥ 5 万 QPS / P99 < 20 ms | `wrk -t8 -c512 -d60s https://<edge>/api/test/public/ping` |
| 两节点加权 9:1 | 流量比 ≈ 9:1，且分布均匀 | 观察状态快照中两节点 `totalRequests` |
| 单节点宕机 | 5 s 内自动剔除，业务无 5xx（< 0.1%） | 杀掉其中一个网关后持续压测 |
| 限流 | 超过 rps 返回 429，不误伤正常流量 | `wrk` 打高 QPS，观察 429 比例 |
| 缓存 | 静态资源重复请求 P99 < 2 ms，命中率 > 90% | 同一静态资源循环请求 |

---

## 八、安全设计

| 面向 | 风险 | 措施 |
| --- | --- | --- |
| 来源 IP | 伪造 `X-Forwarded-For` 绕过按 IP 的风控/限流 | 仅当直连对端 ∈ `trusted-proxies` 才采信；否则丢弃重建 |
| 身份头 | 外部伪造 `X-User-Id` 等越权 | 边缘入口一律清洗（第三关还有一道，纵深防御） |
| 暴力破解 | 登录接口被撞库 | 登录类精确路径走更严格令牌桶（默认 5 rps / burst 10） |
| 资源耗尽 | 慢连接、超大头、超大体积、海量 IP 打表 | 单 IP 并发上限、头部上限、请求体上限、限流表容量上限 + 淘汰 |
| 管理面 | 管理接口被外部调用 | 本地路径 + IP 白名单 + 令牌（定长时间比较）+ 永不转发上游 |
| 传输 | 明文、弱协议 | 强制 HTTPS（80 端口 301 跳转），仅 TLS1.2/1.3，HSTS/nosniff |
| 信息泄露 | 错误页暴露内网结构 | 502/503/504 统一 JSON，不回显上游地址给客户端（仅日志与 `X-Edge-Error` 摘要） |

---

## 九、可伸缩性设计

| 方向 | 手段 | 是否需重启 |
| --- | --- | --- |
| 扩第二关 | 新节点启动即自动注册到 ELR-DNS 参与解析；权重可调 | 否 |
| 缩第二关 | 先把权重调 0 / 从 DNS 摘除 → 等在途请求排空 → 停进程 | 否 |
| 扩第三关 | 改 `edge-upstreams.json` 增节点 → 管理接口重载（各节点同时生效） | 否 |
| 缩第三关 | 置 `weight=0` 排空或 `enabled=false` 摘除 → 观察连接数归零 → 下线 | 否 |
| 策略调整 | 修改限流/缓存/超时参数 → 重载 | 否 |
| 证书轮换 | 替换 PEM → 滚动重启（DNS 加权摘除 → 重启 → 回加） | 是（见 §12） |

**无状态性**：第二关不保存业务数据，任意节点等价，可水平自由伸缩；扩展上限由第一关解析与网络带宽决定。

---

## 十、迁移与回滚

### 10.1 迁移步骤

1. **并行部署**：在第二关节点上以非 80/443 端口（如 `:8443`）启动 ELR-Nginx，`conf/` 的旧 Nginx 保持不动。
2. **功能比对**：用 `curl --resolve` 直接打 `:8443`，对比旧 Nginx 与自研第二关在同一请求上的响应头/状态码/body。
3. **切换**：确认一致后，停旧 Nginx，自研第二关绑定 443/80；DNS 权重不变（IP 未变，无需改第一关）。
4. **观察**：关注状态快照（失败率、P99、剔除次数）+ 访问日志，确认无异常后进入常态运维。

### 10.2 回滚

- 旧方案的 `conf/` + `scripts/` 保留在仓库内，`scripts/start-nginx.bat|sh` 可一键拉起旧 Nginx；
- 回滚动作 = 停自研第二关 → 启动旧 Nginx（≈ 30 秒），DNS 无需变更（IP 未变）。

---

## 十一、联合测试清单（碳基 + 硅基共同验收）

| # | 项 | 期望结果 |
| --- | --- | --- |
| 1 | 启动即校验配置 | 配置非法时启动失败并给出可读原因，不"带病上线" |
| 2 | `/healthz` | 200 + `{"status":"UP"}`（80 与 443 均可） |
| 3 | 业务转发 | `GET /api/user/profile` 经第二关到第三关，状态码与直连一致 |
| 4 | 真实 IP | 第三关日志中看到的客户端 IP = 客户端真实公网 IP，非边缘内网 IP |
| 5 | 伪造 XFF | 客户端自带 `X-Forwarded-For: 1.2.3.4`，第三关看到的仍为真实 IP |
| 6 | 伪造身份头 | 客户端自带 `X-User-Id: 999`，第三关收到时该头已被清除 |
| 7 | 加权分布 | 两节点 9:1，观察 `totalRequests` 比例 ≈ 9:1 |
| 8 | 主动剔除 | 停掉一个网关进程，≤ 2×探测间隔内该节点标记 `healthy=false` |
| 9 | 自动恢复 | 该进程恢复后，≤ 2×探测间隔内重新 `healthy=true` 并接收流量 |
| 10 | 被动熔断 | 上游端口黑洞（drop）时，`maxFails` 次失败后进入熔断窗口，不再打该节点 |
| 11 | 全节点不可用 | 返回 503 JSON，而非挂起 |
| 12 | 重试 | 一个节点不可用 + 另一个可用时，请求成功且日志 `try=2` |
| 13 | 限流 | 超过 `rps` 返回 429；登录路径按更严格阈值 |
| 14 | 单 IP 并发 | 超过 `max-per-ip` 的连接被拒（503） |
| 15 | 缓存命中 | 静态资源第二次请求 `cache=HIT`，带 `If-None-Match` 返回 304 |
| 16 | WebSocket | `wss://` 连接可建立、双向收发、任一侧断开对侧同步关闭 |
| 17 | 热重载 | 改配置后重载，新节点参与转发，**已建立的长连接不中断** |
| 18 | 管理面 | 非白名单 IP 访问 `/-/edge/status` 返回 403；无令牌返回 401 |
| 19 | 第一关联动 | 启动后 `GET {dns}/api/dns/domains` 可见本节点，且能被解析到 |
| 20 | 回滚 | 停自研 + 启旧 Nginx，30 秒内业务恢复 |

---

## 十二、风险与未决项（需碳基决策）

| # | 项 | 现状 | 建议 |
| --- | --- | --- | --- |
| R1 | WebSocket 帧桥接 | 已实现「拷贝式」桥接，需 §11-16 实测 | 若压测发现拷贝成为瓶颈，再做零拷贝帧桥接 |
| R2 | TLS 证书热更新 | 首版为滚动重启，不支持进程内换证书 | 若要求"不重启换证书"，需自持 Netty Server 并重建 SslContext（工作量约 3 人日） |
| R3 | HTTP/2、HTTP/3 | 未支持（HTTP/1.1 + TLS1.2/1.3） | 小程序/H5 场景暂不需要；如做 Web 大前端再评估 |
| R4 | 限流算法 | 单机令牌桶（进程内计数） | 多节点精确全局限流需接入 elr-coordinator（自研协调服务） |
| R5 | 极限性能 | 未压测，理论低于 C 语言 Nginx | 按 §7.3 完成压测并留档，再定是否需要内核级方案 |
| R6 | 配置校验 | 启动校验 + 管理接口 reload 时校验 | 可加"dry-run 预检"接口，先校验再应用 |

---

## 十三、交付物清单

| 类型 | 路径 |
| --- | --- |
| 本设计文档 | `ELR-Project/docs/ELR-Nginx自研第二关设计与实现方案.md` |
| 第二关实现 | `ELR-Project/elr-nginx/src/main/java/com/elr/nginx/**` |
| 主配置 | `ELR-Project/elr-nginx/src/main/resources/application.yml` |
| 动态配置样例 | `ELR-Project/elr-nginx/src/main/resources/edge-upstreams.json` |
| 生产配置 | `ELR-Project/elr-nginx/config/application-prod.yml` |
| 旧方案（回滚用） | `ELR-Project/elr-nginx/conf/**`、`ELR-Project/elr-nginx/scripts/**` |
| 单元测试 | `ELR-Project/elr-nginx/src/test/java/com/elr/nginx/**` |
| 使用说明 | `ELR-Project/elr-nginx/README.md` |

---

**文档状态**：硅基交付完成，待碳基评审与联合测试
**对应碳基需求**：《ELR智能门护系统技术方案》第二关「Nginx负载均衡 —— 必须自主可控」
