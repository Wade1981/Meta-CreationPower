# ELR 智能门护系统 · 完整开发报告

> 文档性质：工程全景开发报告（基于全量源码与配置只读核对）  
> 报告对象：`D:\CodeBuddyCode\ELR-Project\ELR-Intelligent-Portal`  
> 覆盖范围：`elr-dns`、`elr-nginx`、`elr-gateway`、`elr-coordinator` 四个模块及 `docs/` 全部专题文档  
> 口径：ELR / ELR 智能门护（出厂与运行态初始命名统一）  
> 日期：2026-12-31

---

## 一、执行摘要

ELR 智能门护系统（**ELR = Entry Layer Router**）是一套面向 ELR 体系与合作项目的自研入口层路由与治理系统。系统由「三关一支撑」构成：第一关 `elr-dns` 负责域名智能解析与实例调度，第二关 `elr-nginx` 负责边缘接入、TLS、限流与缓存，第三关 `elr-gateway` 负责动态路由、认证授权、多项目门户与控制面管理，`elr-coordinator` 作为无 Redis 环境下的轻量共享状态支撑。

本轮核对结果：**4 个可执行 jar、174 个主源码文件、36 个测试类、35,444 行 Java 代码、202 项单元测试 100% 通过**。系统已完成运行态 API 注册/注销、三后缀双认证、多项目运行态配置与报告、以及第二关三处热点锁的无锁化改造和第三关鉴权内存快路径；生产落地仍需按目标环境完成集群存储切换、TLS 与统一域名、正式压测与高可用演练。

---

## 二、工程规模与构建基线

### 2.1 源码与产物统计

| 模块 | 主源码文件 | 主源码行数 | 测试类 | 测试行数 | 产物 jar |
|---|---:|---:|---:|---:|---|
| `elr-gateway` | 105 | 21,784 | 12 | 1,713 | `target/elr-gateway-1.0.0.jar`（76 MB） |
| `elr-nginx` | 27 | 4,498 | 10 | 854 | `target/elr-nginx-1.0.0.jar`（25 MB） |
| `elr-dns` | 35 | 3,889 | 11 | 1,704 | `target/elr-dns-1.0.0.jar`（32 MB） |
| `elr-coordinator` | 7 | 698 | 3 | 304 | `target/elr-coordinator-1.0.0.jar`（19 MB） |
| **合计** | **174** | **30,869** | **36** | **4,575** | **35,444 行** |

工程文件总数 863（含 `target/`、`docs/`、脚本、运行数据与日志）。

### 2.2 技术栈

| 项 | 版本/取值 |
|---|---|
| JDK | 21（四个模块 `pom.xml` 统一 `java.version=21`） |
| Spring Boot | 3.2.1（四模块 parent 统一） |
| Spring Cloud | Gateway 2023.0.x / Alibaba Cloud 2022.0.0.0（第三关） |
| 反应式栈 | Spring WebFlux + Reactor Netty（第二关、第三关） |
| 鉴权 | JJWT 0.12.3 + BCrypt + 自研 `ApiKeyService` 加盐摘要 |
| 持久化 | SQLite (`sqlite-jdbc 3.46.0.0`) / PostgreSQL / Redis / 自研 `elr-coordinator` |
| 观测 | Spring Boot Actuator（`health,info,metrics`）、异步访问日志、`X-Request-Id` |
| 构建 | Maven 3.6+，离线 `mvn -o package` 可全量重建 |

> 说明：`elr-gateway/docker/Dockerfile` 当前基础镜像为 `openjdk:17-jdk-slim`，而工程编译目标为 JDK 21，容器化部署时应同步升级基础镜像（见 §9 风险清单）。

---

## 三、总体架构与请求生命周期

### 3.1 分层职责

| 层 | 组件 | 职责边界 | 不在该层做的事 |
|---|---|---|---|
| 第一关 | `elr-dns` (8082) | 域名→实例解析、GeoIP 分层就近、实例心跳/TTL、健康摘除 | 不转发业务流量、不做应用鉴权 |
| 第二关 | `elr-nginx` (8081/443/80) | TLS 卸载、真实 IP 清洗、每 IP 限流/连接数、静态缓存、上游探活与负载均衡、WebSocket 隧道 | 不做应用级鉴权、不直连业务微服务 |
| 第三关 | `elr-gateway` (8080) | 动态路由、三后缀双认证、API Key/JWT/会话、多项目门户、HttpDNS、服务注册、运行报告 | 不承担 TLS 终止（由第二关负责） |
| 支撑 | `elr-coordinator` (8083) | KV / Hash / Counter 共享存储、过期键清扫、可选快照 | 不参与数据面转发 |
| 业务层 | 各项目微服务 | 业务逻辑与数据 | 不暴露公网直连地址 |

### 3.2 一次完整请求的生命周期

1. 客户端向统一域名发起请求，先经 `elr-dns` 的 `GET /api/dns/resolve` 获得最优第二关实例 IP；
2. 客户端与第二关建立 TLS，第二关 `EdgeProxyWebFilter` 依次执行真实 IP 校验、每 IP 令牌桶、连接数限制、静态缓存查询、上游健康实例选择（`smooth-wrr` / `least-conn`）；
3. 第二关通过 Keep-Alive 连接池把请求转给第三关，附加 `X-Forwarded-*`、`X-Real-IP`、`X-Request-Id`；
4. 第三关 `GatewayEntryGuardWebFilter(-300)` → `LocalEndpointAuthWebFilter(-200)` → `AuthFilter` 依次校验：管理后缀必须管理员登录或管理级 API Key，`/api/**` 必须合法前端令牌或已登录身份，匿名/伪造凭证一律 401；
5. 动态路由按 `pathPattern` 命中，执行 `StripPrefix` 与 `AddRequestHeader`（`X-Gateway-Route`、`X-Gateway-Auth-Mode`），并注入 `X-User-Id` / `X-User-Role` / `X-Service-Id`；
6. 请求转发至业务微服务；第二关异步写访问日志并输出监控指标；
7. 管理员通过 `/gateway/admin/routes` 在运行态增减路由，`POST /gateway/admin/routes/reload` 热重载路由并同步刷新认证白名单；
8. 非技术管理员登录 `/portal.html` 查看当前项目 KPI、接口、运行服务、令牌与脱敏审计报告。

---

## 四、模块设计与关键源码

### 4.1 第一关 `elr-dns`（35 个主类）

| 关注点 | 关键类 | 实现说明 |
|---|---|---|
| 解析入口 | `controller/DnsController` | `/api/dns/resolve`、`/domains`、`/instances`、`/stats`、`/geo/reload` |
| 写保护 | `filter/DnsAdminAuthFilter` | 配置 `ELR_DNS_ADMIN_API_KEY` 时校验 `X-API-Key`；未配置时仅回环可写，读接口匿名 |
| 调度策略 | `service/scheduling/GeoAwareSchedulingStrategy`、`GeoLocationResolver`、`PrefixTableGeoLocationResolver`、`TieredCandidateSelector`、`SmoothWeightedRoundRobin` | `geo` 分层就近 + `weighted` 纯平滑加权；`prefix-table` 离线 GeoIP，数据缺失安全降级为全局加权 |
| 缓存 | `service/cache/RegionLookupCache` | 只缓存「客户端 IP→归属地」（TTL 3600s，100,000 条）；**不缓存「域名→最终 IP」**，保证加权轮询与故障摘除即时生效 |
| 实例存储 | `service/store/{InMemory,Redis,Http}InstanceStore` | `memory/redis/http` 三态；`instance.ttl-seconds: 120` ≥ 3×30s 心跳周期，自动清理幽灵记录 |
| 健康检查 | `service/HealthCheckService` | 30s 周期检测，与上层摘除联动 |

### 4.2 第二关 `elr-nginx`（27 个主类）

| 关注点 | 关键类 | 实现说明 |
|---|---|---|
| 主过滤链 | `proxy/EdgeProxyWebFilter`、`proxy/ProxyClientFactory`、`proxy/ProxyHeaders` | 反应式主链，连接复用、缓冲与重试、头部清洗与真实 IP |
| 负载均衡 | `upstream/SmoothWeightedRoundRobin`、`LeastConnectionsLoadBalancer`、`UpstreamRegistry` | SWRR 已改为 `AtomicReference<State>` 不可变状态 + CAS 循环，彻底移除事件循环上的 `synchronized` |
| 静态缓存 | `cache/StaticCacheService` | `ConcurrentHashMap` 读路径无锁、写/淘汰独立写锁；条目数 1000、单条 2 MB、总 64 MB、TTL 60s |
| 限流 | `limit/TokenBucketRateLimiter`、`PerIpConnectionLimiter` | `ConcurrentHashMap` + 每桶 CAS 令牌桶，超限近似 LRU 批量淘汰；默认 200 rps / burst 400，strict-paths 1~5 rps |
| 上游探活 | `health/UpstreamHealthChecker` | `smooth-wrr` 与 `least-conn` 策略，连续失败摘除、连续成功恢复，支持 drain / resume / clear-eject / weight |
| 动态配置 | `config/UpstreamConfigStore`、`integration/DnsRegistrar` | `config/edge-upstreams.json` 文件监听自动热重载；30s 心跳注册进第一关 |
| 管理面 | `admin/EdgeAdminController`、`admin/EdgeAdminWebFilter` | `/-/edge/status|config|reload|upstreams/...`；默认仅回环访问，可配 `X-Edge-Token` 定长时间比较 |
| 明文端口 | `plain/PlainHttpServer`、`local/LocalController` | 80 提供 `/healthz`、ACME HTTP-01 与 HTTPS 301；WebSocket 隧道 `/ws/`、`/socket/` |
| 日志 | `log/AccessLogService` | 异步队列 8192，默认不记录 query 防令牌泄露 |

### 4.3 第三关 `elr-gateway`（105 个主类）

#### 认证、鉴权与信任边界

| 组件 | 职责 |
|---|---|
| `filter/GatewayEntryGuardWebFilter` (`-300`) | 入口守卫，拦截无路由 `/api/**` 非法访问 |
| `filter/LocalEndpointAuthWebFilter` (`-200`) | `/gateway/**`、`/admin/**` 前置鉴权；匿名仅放行 `/admin/auth/login|refresh|verify|check-session`、`/api/register/**`、`/actuator` |
| `filter/AuthFilter` (`GlobalFilter`) | 命中路由请求的 API Key / JWT / 会话校验；`Mono.defer` 显式处理空凭证返回 401；前端短权限映射 `frontendApiPermissionsConfig`（默认 `ui-config:read=GET:/api/ui-config/**`）；API Key 命中 5s 内存快路径时跳过 `boundedElastic` 切换 |
| `service/ApiKeyService` | 加盐摘要存储、30s `rowCache`、新增 `peekAuthenticated` / `rememberAuthenticated` 5s 身份快缓存（键为密钥指纹+来源 IP，不含明文），`evict()` 与核销联动 |
| `utils/ClientIpResolver` | 仅当直连对端命中 `trusted-proxies` 时采信 `X-Forwarded-For` / `X-Real-IP`，防 IP 伪造 |

**三后缀双认证契约**：

| 后缀 | 调用方 | 认证方式 |
|---|---|---|
| `/gateway/admin/**` | 网关管理员 | 管理员登录 JWT / 管理级 API Key（`API_ADMIN`） |
| `/api/**` | 前端与合作应用 | 管理员签发的最小权限安全令牌（如 `GET:/api/...`、`ui-config:read`） |
| `/gateway/services/**` | 服务节点 / 注册协议 | 服务凭证 / 内部服务注册认证 |

> 严禁给小程序或前端下发 `permissions="*"` 密钥：`"*"` 会被判定为 `API_ADMIN`，可访问管理端点。

#### 动态路由与控制面

| 组件 | 职责 |
|---|---|
| `service/DynamicRouteService` | `routeCache`（`ConcurrentHashMap`）、`buildPredicates()` / `buildFilters()`、`StripPrefix` 段数计算、`AddRequestHeader`、路由热加载 |
| `utils/LocalRoutePersistence` | `config/gateway-routes.json` 加密落盘；基于「文件修改时间 + 大小」缓存失效，发布 `RouteConfigChangedEvent` |
| `controller/GatewayAdminRoutesController` | 新增运行态 `/gateway/admin/routes` CRUD + `POST /reload`（热重载并调用 `authFilter.reloadWhitelist()`），与历史 `/routes/refresh`、`/gateway/routes/reload` 无映射冲突 |
| `controller/GatewayManagementController` | 历史 `/gateway/**` 管理端点（routes、config、db、sync、logs、CLI 欢迎语等） |
| `controller/GatewayAdminApiKeysController` | `/gateway/admin/api-keys` 别名端点，委托 `ApiKeyManagementController` |

#### 持久化与集群

- `persistence/DatabaseManager`、`SchemaManager`、`StorageEngine`、`dialect/{Sqlite,Postgres}Dialect`、`spi/{Sqlite,Postgres}ConnectionProvider`：SQLite（WAL、`busy-timeout-ms: 5000`、禁止网络文件系统）与 PostgreSQL 双后端，支持启动校验与 DDL 自动建表。
- `service/store/{InMemory,Redis,Http,Degrading}SessionStore`：`memory / redis / http` 会话存储，`fail-closed` 默认安全策略。
- `service/cluster/*`：Redis/HTTP 配置存储与变更广播，30s 周期对账（`reconcile-interval-ms: 30000`）弥补 Pub/Sub 丢消息与新增节点启动同步。

#### 多项目门户与运行报告

- `service/PortalProjectStore`：项目档案 `elr.portal.project/v1`，`config/portal-projects.json` 原子写 + 文件锁；**出厂内置仅 `elr` 一个自有项目**，合作项目由运行态 API 按需创建。
- `service/PortalProjectService`：项目 CRUD、激活切换（`/activate`）、仅应用网关配置（`/apply`）、按 `route-<项目>-` 前缀对账路由、脱敏运行报告与操作审计。
- `controller/GatewayAdminPortalController`：`/gateway/admin/portal/projects`、active、report、audit。
- `static/portal.html`：非技术管理员登录后的中文项目运行总览页（KPI、接口列表、运行服务、令牌状态、审计）；`static/admin.html`、`index.html`、`test-auth.html` 为管理后台与测试页。

#### 其他能力
- `controller/AuthController`：管理员登录、令牌校验/刷新、登出、管理员 CRUD、角色类型、页面配置、超级令牌等（`/admin/auth/**`）。
- `controller/HttpdnsController`、`service/HttpdnsService`：`/gateway/httpdns/domains|instances|resolve/{domain}`。
- `controller/RegistryController`、`service/LightweightServiceRegistry`：`/api/register/**` 服务/客户端注册与心跳（Nacos 默认关闭）。
- `cmd/GatewayCommandLine`、`cmd/CommandExecutor`：交互式命令行（help/status/routes/add-route/del-route/reload/config/set-port/db/sync/log/exit）。

### 4.4 支撑组件 `elr-coordinator`（7 个主类）
- `web/CoordinatorController`：`/api/kv/**`、`/api/hash/**`、`/api/counter/{key}/incr`、`/api/health`、`/api/stats`。
- `web/TokenAuthFilter`：`COORDINATOR_TOKEN` 令牌鉴权。
- `store/CoordinatorStore`、`SnapshotService`：过期键清扫（60s）与可选快照持久化。

---

## 五、数据面与控制面存储设计

| 数据类别 | 默认（开发态） | 生产切换 | 说明 |
|---|---|---|---|
| 网关控制面（管理员、密钥、路由、服务、环境） | SQLite `data/elr-gateway_db.odb`（WAL） | PostgreSQL `gateway.storage.backend=postgres` | 11 张表：`gateway_role_types`、`gateway_permission_granules`、`gateway_admin`、`sync_record`、`gateway_routes`、`gateway_routes_history`、`gateway_api_keys`、`gateway_services`、`gateway_clients`、`gateway_client_routes`、`gateway_registry_config` |
| 路由文件副本 | `config/gateway-routes.json`（加密） | 同左 | 由 `LocalRoutePersistence` 自动维护，勿手工编辑 |
| 项目档案 | `config/portal-projects.json` | 挂载持久化卷 | 原子写 + 锁，脱敏报告 |
| 会话 | `memory` | `redis` / `http` | 多节点必须外置，否则随机 401 |
| 集群配置 | `memory` | `redis` / `http` + 30s 对账 | 运行态路由跨节点生效的前提 |
| 第一关实例状态 | `memory` | `redis` / `http` | 心跳 TTL 120s |

> SQLite 硬约束：数据库文件必须位于本地文件系统，**严禁 NFS / SMB / CIFS 等网络共享**（`allow-network-file-system: false`），否则文件锁失效会导致数据静默损坏。

---

## 六、安全模型与信任边界

| 风险类型 | 封堵机制 | 关键实现 |
|---|---|---|
| 客户端伪造来源 IP | 只有直连对端命中 `trusted-proxies` 时才采信 `X-Forwarded-For` / `X-Real-IP`，否则丢弃重建 | `ClientIpResolver`、`ClientIpSupport` |
| 伪造内部身份头 | 网关认证后覆盖 `X-User-Id` / `X-User-Role` / `X-Service-Id` / `X-Gateway-Route` | `AuthFilter`、`DynamicRouteService.buildFilters` |
| 管理端点匿名可写 | 更早阶段的 `WebFilter` 前置鉴权，且管理端点严禁加入白名单 | `GatewayEntryGuardWebFilter`、`LocalEndpointAuthWebFilter`、`EdgeAdminWebFilter`、`DnsAdminAuthFilter` |
| 前端令牌越权 | 最小权限短权限名映射 `/api/**`，非管理级 API Key 不得访问 `/gateway/admin/**` | `AuthFilter.hasFrontendApiPermission` |
| 空凭证绕过鉴权 | `Mono.fromCallable` 返回 null 被 Reactor 视为 empty Mono 会跳过 `authorize`；已改 `Mono.defer` 显式返回 401 | `AuthFilter` |
| 密钥泄露 | API Key 加盐摘要、明文仅创建时返回一次、缓存仅存指纹与 IP、运行报告脱敏、`evict()` 即时核销 | `ApiKeyService`、`PortalProjectService` |
| 日志泄露 | 登录日志不打印明文密码/令牌；第二关访问日志默认 `include-query: false` | `AuthController`、`AccessLogService` |

---

## 七、并发与运行态能力演进

### 7.1 已完成的等价并发优化（原功能语义不变）

1. **第二关三把热点锁去锁化**
   - `SmoothWeightedRoundRobin`：`synchronized pick()` → `AtomicReference<State>` + CAS，配置热变更自动重建状态，权重分布等价；
   - `StaticCacheService`：`synchronized(entries)` → `ConcurrentHashMap` 读路径无锁，独立写锁保护淘汰；
   - `TokenBucketRateLimiter`：全局 `synchronizedMap` + 每桶 `synchronized` → `ConcurrentHashMap` + CAS 状态，超限近似 LRU 批量淘汰。
2. **第三关鉴权快速路径**
   - `ApiKeyService.peekAuthenticated` / `rememberAuthenticated` 提供 5s 身份缓存（密钥指纹 + 来源 IP 绑定）；
   - `AuthFilter` 命中快路径直接在事件循环执行原 `authorize()`，跳过 `boundedElastic` 线程切换；未命中仍走原慢路径，401/403 语义不变。
3. **两项运行期缺陷修复**
   - 修复新增 `/gateway/admin/routes/refresh` 与原控制器映射冲突（增强端点改 `/gateway/admin/routes/reload`，原端点完全不动）；
   - 修复 `AuthFilter` 空凭证被 Reactor 空 Mono 跳过鉴权（返回 200 空响应 → 显式 401）。

### 7.2 历史价值评估缺口闭环对照

`docs/ELR智能门护系统三关协同价值评估.md`（V1.0 / 2026-09-12）为历史基线，其列出的部分缺口已由后续实现闭环：

| 历史缺口 | 当前状态 |
|---|---|
| GeoIP 就近解析空壳、缓存未实现、测试覆盖极低 | **已闭环**：`prefix-table` GeoIP + `RegionLookupCache` + `StaticCacheService`；单测从个位数增至 202 项 |
| 第二关事件循环串行锁 | **已闭环**：三处热点锁无锁化 + 并发专项测试 |
| 空凭证鉴权绕过、管理端点映射冲突 | **已闭环**：`Mono.defer` 显式 401 + `/reload` 端点拆分 |
| 多项目门户与运行报告 | **已闭环**：`PortalProjectStore/Service` + `/portal.html` + 审计 |
| 生产压测数据与 HA 演练 | **未闭环**：仓库内 `docs/ELR三关性能验证方案.md` 仍为设计基线，需在目标环境实测 |
| 多节点精确全局限流 | **未闭环**：当前为单节点令牌桶，N 台第二关时每 IP 配额为 `200×N` |

---

## 八、测试矩阵与质量证据

| 模块 | 测试类 | 用例 | 覆盖重点 |
|---|---:|---:|---|
| `elr-gateway` | 12 | 60 | 三后缀双认证、前端短权限、API Key 缓存与快路径、路由热重载、门户项目与报告、异常映射 |
| `elr-nginx` | 10 | 43 | 原 38 项（限流、缓存、负载均衡、探活、配置热重载、真实 IP）+ 新增 5 项并发专项 |
| `elr-dns` | 11 | 78 | 分层调度、GeoIP 前缀表、缓存语义、实例 TTL、存储实现、写保护、统计指标 |
| `elr-coordinator` | 3 | 21 | KV / Hash / Counter、过期清扫、令牌鉴权 |
| **合计** | **36** | **202** | **0 失败 / 0 错误 / 0 跳过** |

复现命令：
```bash
for m in elr-gateway elr-nginx elr-dns elr-coordinator; do
  (cd "$m" && JAVA_HOME=/path/to/jdk-21 mvn -o package)
done
```

---

## 九、已知限制与风险清单

| # | 项 | 影响 | 建议 |
|---|---|---|---|
| R1 | 默认 `memory + sqlite` 单机态 | 直接扩容会随机 401、运行态路由不同步、SQLite 写冲突 | 生产必须切换 `postgres + redis/http`，见 §5 与 `README.md` §6 |
| R2 | `trusted-proxies` 默认仅回环 | 第二关独立部署时不追加其网段，会导致全站按第二关 IP 聚合限流被 429 | 追加第二关内网 CIDR，严禁 `*` |
| R3 | 全局精确限流未下沉共享存储 | N 台第二关时每 IP 配额变成 `200×N` | 需要跨节点精确配额时下沉 Redis Lua 原子脚本或 `elr-coordinator` |
| R4 | `DynamicRouteService.buildPredicates()` 中 `Method` 谓词参数名为 `method` | Spring Cloud Gateway 实际键为 `methods`，方法级路由谓词可能不生效 | 列为 P2 修复项；当前由管理端点 405 与认证过滤器守口 |
| R5 | `SecurityConfig` 为 `permitAll` 占位 | 安全完全依赖自研过滤器链顺序与匹配，顺序出错即裸奔 | 保持过滤器顺序单测覆盖，变更时做越权回归 |
| R6 | `docker/Dockerfile` 使用 `openjdk:17-jdk-slim` | 与 JDK 21 编译目标不一致，容器运行可能类版本不兼容 | 升级基础镜像至 JDK 21，并复核 `docker-compose.yml` 中 Nacos/Sentinel 可选依赖 |
| R7 | 第二关 TLS 证书热更新 | 目前仅支持滚动重启 | 生产配合证书轮转流程与负载均衡摘流 |
| R8 | 缺生产压测与高可用演练 | 单实例容量、P99 与 N+1 冗余无实测依据 | 按 `docs/ELR三关性能验证方案.md` 分层压测 |

---

## 十、后续路线图

**P0 · 生产集群化（上线门槛）**：PostgreSQL + Redis/HTTP 会话与集群同步、`trusted-proxies` 校准、第二关多实例注册进第一关、`edge-upstreams.json` 多上游、生产 TLS 与统一域名。

**P1 · 容量与可观测性**：按性能验证方案完成 333 → 1500 → 3000 → 6000 QPS 逐级压测与 N+1 摘除演练；校准 `proxy.max-connections`、`access-log.queue-capacity` 与每 IP 限流阈值；必要时把精确限流下沉共享存储。

**P2 · 能力补齐**：修复 `buildPredicates()` 方法谓词键名；容器镜像升级 JDK 21；证书热更新与统一配置中心接入；完善第三关细粒度限流与熔断职责划分。

---

## 十一、交付物与文档索引

| 文件 | 说明 |
|---|---|
| `README.md` | 中文工程总览与快速启动 |
| `README_EN.md` | 纯英文工程总览 |
| `DEVELOPMENT_REPORT.md` | 本开发报告 |
| `USER_GUIDE.md` | 使用、运维与排障指南 |
| `docs/` | 三关协同完整方案、技术方案、价值评估、性能验证、部署与域名配置等 24+ 篇专题文档 |
| `elr-gateway/docs/` | 网关快速开始、命令行手册、部署清单、表结构说明、开发日志等 40+ 篇文档 |
| `elr-nginx/docs/`、`elr-nginx/scripts/` | 第二关部署协同文档与启停/证书/冒烟/注册脚本 |
| `elr-gateway/sql/`、`src/main/resources/db/`、`elr-dns/src/main/resources/db/` | 数据库初始化与建表脚本 |
| `elr-gateway/docker/` | Dockerfile 与 docker-compose 模板 |

> 本报告为工程源码核对结果，生产上线参数仍须以目标环境压测与碳基拍板为准。
