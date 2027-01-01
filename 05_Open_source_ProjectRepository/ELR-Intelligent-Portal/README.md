# ELR 智能门护系统（ELR Intelligent Portal）

> **ELR = 启蒙灯塔起源团（Enlightenment Lighthouse Rhapsodists，简称 ELR）**，面向 ELR 体系及合作项目的自研入口层路由与治理系统。  
> 把「域名解析 → 边缘接入 → API 网关 → 业务微服务」整条关键路径收编为自有、可定制、运行态可配置的技术资产，不依赖第三方 Nginx 二进制、商业 GSLB 或商业 API 网关。  
> ELR 全称依据《启蒙灯塔起源团（ELR）整体介绍・官方完整正式档案（V1.0）》（ARC-EL-DEF-20260426-ELR-069）。

---

## 一、系统定位与核心理念

微信/小程序、H5、App 及第三方系统只持有**一个统一入口域名**，无需知道后端微服务位于哪台机器。域名解析、TLS 卸载、限流、真实 IP 治理、认证鉴权、动态路由、项目门户切换全部在入口层完成，且可通过管理 API **在运行态注册 / 变更 / 注销**，无需改源码、无需重启。

| 设计原则 | 落地方式 |
|---|---|
| 自主可控 | 三关均为 Java 自有实现，边缘层不依赖官方 Nginx 二进制 |
| 单一入口 | 客户端只认统一域名，服务地址对前端完全不可见 |
| 运行态可配置 | `/gateway/admin/routes`、`/gateway/admin/portal/projects`、`/-/edge/reload` |
| 默认安全 | 管理端点前置鉴权、真实 IP 清洗、身份头覆盖、最小权限前端令牌 |
| 平滑演进 | 单机默认 `memory + sqlite` 零依赖可跑，生产一键切 `redis + postgres` |

---

## 二、三关一支撑架构

```
                         客户端（小程序 / H5 / App / 第三方）
                                        │
                  ① 域名解析（api.elr.com）
                                        ▼
  ┌─────────────────────────────────────────────────────────────────────┐
  │ 第一关 · elr-dns（8082）                                            │
  │ 域名→实例智能解析 · GeoIP 分层就近 · 平滑加权轮询 · 实例心跳/TTL 摘除 │
  └─────────────────────────────────────────────────────────────────────┘
                                        │ ② 返回最优第二关实例 IP
                                        ▼
  ┌─────────────────────────────────────────────────────────────────────┐
  │ 第二关 · elr-nginx（8081 开发态 / 443+80 生产态）                    │
  │ TLS 卸载 · WebSocket 隧道 · 静态缓存 · 每 IP 限流/连接数 · 上游探活   │
  │ 无锁平滑加权轮询 · 真实 IP 清洗 · X-Request-Id · 异步访问日志         │
  └─────────────────────────────────────────────────────────────────────┘
                                        │ ③ Keep-Alive HTTP 转发
                                        ▼
  ┌─────────────────────────────────────────────────────────────────────┐
  │ 第三关 · elr-gateway（8080）                                        │
  │ 动态路由 · 三后缀双认证 · API Key/JWT/会话 · 多项目门户 · 运行报告    │
  │ HTTPDNS · 服务注册 · 集群配置分发 · 管理后台与项目运行总览页          │
  └─────────────────────────────────────────────────────────────────────┘
                                        │ ④ 认证后转发
                                        ▼
                           业务微服务集群（按项目接入）

  支撑 · elr-coordinator（8083）：无 Redis 环境下的 KV / Hash / Counter 共享存储
  可选 · Redis（6379）/ PostgreSQL：多节点会话、集群配置同步、控制面权威库
```

### 模块一览

| 模块 | 端口 | 技术栈 | 主要职责 |
|---|---|---|---|
| `elr-dns` | 8082 | Spring Boot 3.2.1 / Web / Actuator | 第一关：智能解析、GeoIP 分层调度、实例注册与健康摘除 |
| `elr-nginx` | 8081（生产 443 / 80） | Spring WebFlux / Reactor Netty | 第二关：自研边缘接入、TLS、限流、缓存、负载均衡、WS |
| `elr-gateway` | 8080 | Spring Cloud Gateway / WebFlux / JDBC | 第三关：动态路由、认证授权、管理 API、多项目门户 |
| `elr-coordinator` | 8083 | Spring Boot / Web | 支撑组件：轻量共享状态服务（Redis 替代品，用于无 Redis 环境） |

Java 21，Maven 构建，四个可执行 jar 版本均为 `1.0.0`。

### 跨机部署与端口说明

三关**不必须同机部署**，生产环境推荐按职责分机并横向扩容；默认开发态所有地址指向 `127.0.0.1`，直接拆机前需先改地址与状态存储。

![ELR 三关跨机部署拓扑](docs/assets/elr-multi-host-topology.png)

#### 端口与公网 / 内网的边界

**端口数字本身不决定「公网还是内网」**。决定能否从公网访问的是云安全组 / 防火墙放行、监听网卡地址、域名与证书配置。8080 常被视为公网端口，只是因为 Tomcat / Spring Boot 默认监听 8080，许多演示项目直接将其暴露到公网，并非协议规定。

| 端口 | 默认归属 | 面向 | 说明 |
|---|---|---|---|
| 80 / 443 | 第二关 `elr-nginx` | 公网 | HTTP→HTTPS 跳转、TLS 卸载、限流、真实 IP 清洗、缓存与上游负载均衡 |
| 8081 | 第二关 `elr-nginx` | 本机 | 开发态明文 HTTP，仅本地联调 |
| 8080 | 第三关 `elr-gateway` | 内网 | 认证鉴权、动态路由、管理 API 与项目门户 |
| 8082 | 第一关 `elr-dns` | 内网 | HttpDNS 解析、实例注册与健康摘除 |
| 8083 | `elr-coordinator` | 内网 | 轻量共享状态服务 |

**为什么推荐把 80/443 留给第二关、8080 放在内网**：若把第三关 8080 直接暴露公网，会绕过第二关的 TLS、限流、真实 IP 治理与缓存；同时网关直连对端变为公网 IP，不在 `trusted-proxies` 可信代理列表内，网关将忽略一切转发头，导致按 IP 限流与 IP 绑定令牌失真，`/gateway/admin/**` 管理面也直接暴露在公网。

**端口均可改，与三关架构无关**：第二关可改为监听 8080 并提供 HTTPS，客户端访问 `https://域名:8080`；第三关改为 18080 时只需同步修改 `elr-nginx/config/edge-upstreams.json` 中 `servers.port`。微信小程序服务器域名支持配置端口（如 `https://example.com:8080`），但配置后只能请求该带端口地址；不配置端口时请求 URL 中也不能带端口（含默认 `:443`），且域名须完成 ICP 备案、不可使用 IP。因此对小程序 / H5 / App 共用的统一入口，默认 443 最稳妥。

**分机时的公网 IP 要求**：只有部署第二关的机器需要公网 IP，公网安全组仅放行 80/443；第一关、第三关与协调服务使用私有 IP、内网互通即可。三关同机部署、仅放行 80/443 同样成立，只是没有横向扩展与故障隔离。

**跨机前必改的地址与状态**：`edge-upstreams.json` 上游内网 IP、`elr-gateway` 的 `gateway.security.trusted-proxies` 追加第二关内网网段、`elr-nginx/config/application-prod.yml` 的 `register.dns-api` 与 `ELR_DNS_ADMIN_API_KEY`、`elr-dns` 写接口令牌；任一关多实例时按第六节切换 `redis + postgres` 并修正 `coordinator-url`。硬约束：`8080 / 8082 / 8083` 不暴露公网，第二关只转发第三关，不直连业务微服务。

---

## 三、核心能力

### 第一关 `elr-dns`
- 域名 CRUD（`GET/POST/PUT/DELETE /api/dns/domains`）、实例注册/启停/删除、解析统计 `/api/dns/stats`。
- 调度模式 `geo`（分层就近，默认）与 `weighted`（纯平滑加权，可配置回滚）；`prefix-table` 离线 GeoIP 前缀表 + IP→归属地缓存，支持 `/api/dns/geo/reload` 热加载。
- 实例 TTL 120s 自动清理幽灵记录；`memory / redis / http` 三种状态存储。
- 写接口保护 `DnsAdminAuthFilter`：配置 `ELR_DNS_ADMIN_API_KEY` 后须带 `X-API-Key`，未配置时仅回环可写。

### 第二关 `elr-nginx`
- 动态上游配置 `config/edge-upstreams.json`，文件变更自动热重载或 `POST /-/edge/reload`。
- 上游策略 `smooth-wrr`（无锁 CAS 平滑加权）与 `least-conn`；健康检查 `/actuator/health`，连续失败摘除、连续成功恢复。
- 每 IP 令牌桶限流（默认 `200 rps / burst 400`，登录/注册/验证码 `strict-paths` 收紧至 `1~5 rps`）、单 IP 并发连接限制、静态资源缓存（条目数/字节数/TTL 三重约束）。
- 真实 IP 清洗 `trusted-proxies`、身份头重写、`X-Request-Id` 全链路追踪、异步访问日志（默认不记 query 防令牌泄露）。
- 明文 80 端口提供 `/healthz`、ACME HTTP-01 校验与 HTTPS 301 跳转。

### 第三关 `elr-gateway`
- **动态路由运行态管理**：`/gateway/admin/routes`（GET/POST/PUT/DELETE）与 `POST /gateway/admin/routes/reload`（热重载并同步刷新认证白名单）；另有历史兼容端点 `/gateway/routes` 与 `/gateway/admin/routes/refresh`。
- **三后缀双认证契约**：`/gateway/admin/**`（管理员登录认证）→ `/api/**`（管理员签发的最小权限安全令牌）→ `/gateway/services/**`（服务凭证）；匿名/伪造凭证一律 401，越权 403，令牌核销即时失效。
- **多项目门户**：项目档案 `elr.portal.project/v1`，出厂仅含 `elr`；通过 `/gateway/admin/portal/projects` 运行态创建/更新/激活/应用，提供脱敏中文运行报告与操作审计。
- **管理页面**：`/portal.html`（项目运行总览，供非技术管理员）、`/admin.html`（网关管理后台）、`/index.html`、`/test-auth.html`。
- **控制面存储**：SQLite（默认，WAL）或 PostgreSQL；路由文件加密落盘；`memory / redis / http` 会话与集群同步，30s 周期对账。
- **管理 API 与协议**：管理员登录 `/admin/auth/login`、密钥 `/gateway/admin/api-keys` 与 `/gateway/api-keys`、HttpDNS `/gateway/httpdns/**`、服务注册 `/api/register/**`、CLI 与日志 `/gateway/**`。

---

## 四、快速启动

### 环境要求
- JDK **21**（运行与编译）；Maven 3.6+（仅构建时需要）
- 最少 1 GB 可用内存；Redis 仅在切换集群模式时需要

### 构建
```bash
cd D:/CodeBuddyCode/ELR-Project/ELR-Intelligent-Portal
for m in elr-coordinator elr-dns elr-gateway elr-nginx; do
  (cd "$m" && mvn -o package)
done
```

### 启动顺序
> 建议顺序：支撑 → 第一关 → 第三关 → 第二关，避免边缘层探活初期出现短暂失败。

```bash
cd elr-coordinator && java -Dfile.encoding=UTF-8 -jar target/elr-coordinator-1.0.0.jar
cd elr-dns        && java -Dfile.encoding=UTF-8 -jar target/elr-dns-1.0.0.jar
cd elr-gateway    && java -Dfile.encoding=UTF-8 -jar target/elr-gateway-1.0.0.jar
cd elr-nginx      && java -Dfile.encoding=UTF-8 -jar target/elr-nginx-1.0.0.jar
```

Windows 也可使用各模块根目录的 `start.ps1` / `start-gateway.bat` / `elr-nginx/scripts/start-elr-nginx.bat`。

### 首次验证
```bash
curl http://127.0.0.1:8080/actuator/health
curl http://127.0.0.1:8081/healthz
curl http://127.0.0.1:8081/-/edge/status
curl http://127.0.0.1:8082/api/dns/resolve?domain=api.elr.com
curl -I http://127.0.0.1:8080/portal.html
```

管理员登录并查看运行态：
```bash
TOKEN=$(curl -s -X POST -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"<你的管理员口令>"}' \
  http://127.0.0.1:8080/admin/auth/login | python -c "import sys,json;print(json.load(sys.stdin).get('token',''))")

curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8080/gateway/admin/routes
curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8080/gateway/admin/portal/projects
```

> 出厂 SQLite 种子含 `SUPER_ADMIN` 账户 `admin`，生产部署前必须修改默认口令并通过环境变量注入所有密钥。

---

## 五、测试与质量

| 模块 | 测试类数 | 用例数 | 结果 |
|---|---:|---:|---|
| `elr-gateway` | 12 | 60 | PASS |
| `elr-nginx` | 10 | 43 | PASS（含 5 项并发专项） |
| `elr-dns` | 11 | 78 | PASS |
| `elr-coordinator` | 3 | 21 | PASS |
| **合计** | **36** | **202** | **202/202 PASS，0 失败 / 0 错误 / 0 跳过** |

全量回归：
```bash
for m in elr-gateway elr-nginx elr-dns elr-coordinator; do
  (cd "$m" && mvn -o test)
done
```

---

## 六、生产集群化配置要点

默认配置为「单机开发态」，直接横向扩容会出状态不一致。生产必须完成以下切换（详见 `docs/` 下各专题文档）：

| 项 | 开发默认 | 生产建议 |
|---|---|---|
| 第三关控制面库 | `gateway.storage.backend: sqlite` | `postgres`，`DB_HOST/DB_PORT/DB_USERNAME/DB_PASSWORD/DB_NAME` 注入 |
| 第三关会话 | `gateway.session.store-mode: memory` | `redis` 或 `http`（coordinator） |
| 第三关集群同步 | `gateway.cluster.sync-mode: memory` | `redis` 或 `http`，`reconcile-interval-ms: 30000` |
| 可信代理 | 仅回环 | `gateway.security.trusted-proxies` 追加第二关内网网段（禁止 `*`） |
| 第二关注册 | `elr.nginx.register.enabled: false` | `true`，30s 心跳注册至第一关；`ELR_DNS_ADMIN_API_KEY` 注入 |
| 第二关上游 | 单节点 `127.0.0.1:8080` | `edge-upstreams.json` 填多台第三关地址，`smooth-wrr` + 健康检查 |
| 第二关性能 | `proxy.max-connections: 1024` | `4096`；`access-log.queue-capacity: 32768` 或采样 |
| TLS | 8081 明文 HTTP | `config/application-prod.yml`（443 + 80 跳转 + 证书） |
| 第一关状态 | `elr.dns.store-mode: memory` | `redis` 或 `http` |

> 第二关的定位是入口层边缘代理，转发目标应保持为**第三关 `elr-gateway`**，不要直连业务微服务，否则会绕过双认证契约。

---

## 七、目录结构

```
ELR-Intelligent-Portal/
├── README.md                 中文总览（本文件）
├── README_EN.md              英文总览
├── DEVELOPMENT_REPORT.md     完整开发报告
├── USER_GUIDE.md             使用与运维指南
├── docs/                     三关协同技术方案、价值评估、性能验证、部署等专题文档
├── elr-dns/                  第一关：智能解析
├── elr-nginx/                第二关：自研边缘接入（含 scripts/ 运维脚本与 conf/ 历史参考）
├── elr-gateway/              第三关：API 网关（含 config/、sql/、docker/、static/、docs/）
└── elr-coordinator/          支撑组件：轻量共享状态服务
```

> `elr-nginx/conf/` 下的官方 Nginx 配置仅作历史参考，已废弃；生产运行的是自研 `elr-nginx` Java 服务。

---

## 八、文档导航

| 文档 | 用途 |
|---|---|
| `USER_GUIDE.md` | 安装、启动、登录、API 注册、多项目门户、运维与排障 |
| `DEVELOPMENT_REPORT.md` | 工程规模、架构设计、关键源码、安全模型、测试矩阵、已知限制与路线图 |
| `docs/三关协同完整方案.md` | 三关职责与信任边界契约 |
| `docs/ELR智能门护系统技术方案.md` | 系统目标指标与总体设计 |
| `docs/ELR-Nginx自研第二关设计与实现方案.md` | 第二关自研设计与实现 |
| `docs/ELR三关性能验证方案.md` | 分层压测基线与验收目标 |
| `docs/ELR智能门护系统三关协同价值评估.md` | 架构价值与缺口评估（历史基线 V1.0） |
| `elr-gateway/docs/快速开始指南.md`、`命令行使用手册.md` | 网关命令行与快速上手 |

---

## 九、状态说明

本工程已完成三关协同与运行态配置能力、并发热点无锁化改造与全量单测回归；生产落地仍需按目标环境完成 TLS 证书、统一域名、集群化存储切换、正式压测与高可用演练。文档与配置口径统一为 **ELR / ELR 智能门护**。
