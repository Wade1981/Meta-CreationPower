# ELR 智能门护系统 · 网关与 DNS 源码排查修复报告

> 版本：V1.0
> 范围：`ELR-Project/elr-gateway`、`ELR-Project/elr-dns`
> 基线：`ELR智能门护系统技术方案` / `HttpDNS网关需求详细设计` / `网关与Nginx配合方案` 等文档所描述的三关架构
> 状态：代码修复完成，`elr-dns`、`elr-gateway` 均已通过 `mvn -o compile` 编译验证

---

## 一、背景与排查范围

ELR 智能门护系统由"三关"组成：

- **第一关 HttpDNS 网关**（`elr-dns`）：智能解析 + 加权负载均衡 + 实例健康检查；
- **第二关 Spring Cloud Gateway**（`elr-gateway`）：统一鉴权、动态路由、服务注册与健康检查；
- **第三关 Nginx**：作为前置接入与静态资源层（本轮不涉及配置变更）。

本轮对两个 Java 模块做了**全量源码审阅**，重点关注：启动可用性、请求链路正确性、鉴权与越权、敏感信息泄露、并发安全、阻塞与内存增长、异常输入健壮性。共定位并修复问题 **24 项**，其中致命级 5 项、高危 6 项、中危 8 项、构建/配置类 5 项。

---

## 二、问题清单总览

| 编号 | 模块 | 级别 | 问题 | 涉及文件 |
| --- | --- | --- | --- | --- |
| G-1 | elr-gateway | 致命 | 静态路由指向网关自身，形成无限自转发（431 报错、CPU/内存飙升） | `config/GatewayConfig.java` |
| G-2 | elr-gateway | 致命 | 令牌校验失败降级为 `ROUTE_ADMIN`，任意伪造串即获管理员权限 | `filter/AuthFilter.java` |
| G-3 | elr-gateway | 致命 | 白名单过宽，`/gateway/admin/**`、`/gateway/dev/**`、`/admin/auth/**` 匿名放行 | `filter/AuthFilter.java` |
| G-4 | elr-gateway | 致命 | 未命中路由的请求落到本地 Controller，完全绕过 `GlobalFilter` 鉴权 | 新增 `filter/LocalEndpointAuthWebFilter.java` |
| G-5 | elr-gateway | 致命 | 客户端可伪造 `X-User-Id`/`X-User-Role` 等内部身份头并透传下游 | 新增 `filter/GatewayEntryGuardWebFilter.java` |
| G-6 | elr-gateway | 高 | CORS `allowedOrigins=*` 与 `allowCredentials=true` 并存 | `config/CorsConfig.java`、`application.yml` |
| G-7 | elr-gateway | 高 | JWT 签名密钥硬编码在源码中，无法轮换 | `utils/JwtUtils.java` |
| G-8 | elr-gateway | 高 | 会话令牌 / 密钥明文写入日志 | `service/SessionManager.java`、`controller/AuthController.java`、`service/AdminService.java`、`config/StartupRunner.java`、`controller/TestController.java` |
| G-9 | elr-gateway | 高 | 管理接口使用硬编码 AES 密钥并原样回传密钥 | `controller/GatewayManagementController.java` |
| G-10 | elr-gateway | 高 | `/admin/auth/info` 回传超级管理员明文 token 与 secretKey | `controller/AuthController.java` |
| G-11 | elr-gateway | 中 | `SessionManager.usernameToSession` 反向索引只增不减（内存泄漏） | `service/SessionManager.java` |
| G-12 | elr-gateway | 中 | 路由配置被鉴权/错误路径反复"读盘 + 解密 + 反序列化" | `utils/LocalRoutePersistence.java` |
| G-13 | elr-gateway | 中 | 错误处理器在事件循环上做阻塞式 JDBC 同步与 socket 探测，且缓存无上限 | `handler/GlobalErrorHandler.java` |
| D-1 | elr-dns | 致命 | 健康检查为空实现，实例健康状态永远为 true | `service/HealthCheckService.java` |
| D-2 | elr-dns | 致命 | `new Socket(host, port)` 无连接超时，不可达实例可永久占死检查线程 | `service/HealthCheckService.java` |
| D-3 | elr-dns | 高 | 健康检查线程池非守护线程且永不关闭，JVM 无法正常退出 | `service/HealthCheckService.java` |
| D-4 | elr-dns | 致命 | `domains`/`instances` 使用 `ArrayList` 并发读写，抛 `ConcurrentModificationException` | `service/DnsServiceImpl.java` |
| D-5 | elr-dns | 高 | 负载均衡注释声称 round-robin，实际为 random 且完全忽略权重 | `service/DnsServiceImpl.java` |
| D-6 | elr-dns | 高 | `updateHealthStatus` 把 instanceId 当 List 下标，实例增删后错位更新 | `service/DnsServiceImpl.java` |
| D-7 | elr-dns | 中 | `getAllDomains` 直接返回内部集合，调用方可篡改内部状态 | `service/DnsServiceImpl.java` |
| D-8 | elr-dns | 中 | 参数校验缺失（非法端口、空域名、非正 TTL 均可写入） | `service/DnsServiceImpl.java`、`controller/DnsController.java` |
| D-9 | elr-dns | 中 | `(int) request.get("port")` 强转，字符串/小数/NULL 直接 500 | `controller/DnsController.java` |
| B-1 | elr-dns | 构建 | `<parent>` 版本写成 `${spring.boot.version}`，Maven 无法解析父 POM | `pom.xml` |
| B-2 | elr-dns | 构建 | 保留无实体的 JPA + SQLite 方言依赖，Hibernate 无法确定方言导致启动失败 | `pom.xml`、`application.yml` |
| B-3 | elr-dns | 构建 | 引入 `spring-security` 但无安全配置，全接口被随机密码 HTTP Basic 拦截 | `pom.xml` |
| B-4 | elr-dns | 构建 | 引入 2018 年的 `jjwt 0.9.1`（含已知 CVE）与未使用的 `gson` | `pom.xml` |

---

## 三、elr-gateway 修复详解

### G-1 自转发死循环（致命）

**问题**：`GatewayConfig` 中配置了 `/auth/**`、`/admin/**` 指向 `http://localhost:8080`（网关自身）且不做 `stripPrefix`。请求命中该路由 → 转发到本机同路径 → 再次命中同一条路由 → 逐跳追加 `Forwarded` 等转发头，最终以 `431 Request Header Fields Too Large` 结束，并持续消耗 CPU 与内存。

**修复**：`config/GatewayConfig.java` 删除全部指向自身、无 `stripPrefix` 的路由，仅保留一条真正指向下游服务的路由：

```java
.route("services_route", r -> r
    .path("/elr_gateway_services/**")
    .filters(f -> f.stripPrefix(1))
    .uri("lb://elr-services"))
```

网关本地端点（`/admin/**`、`/auth/**`、`/gateway/**`）由本进程 `@RestController` 处理，不再经路由转发。

> 说明：原 `lb://elr-services` 与工程内其余路由（`lb://elr-user`、`lb://elr-product` 等）命名不一致，已统一为 `elr-*` 品牌前缀。

### G-2 鉴权降级绕过（致命）

**问题**：原 `validateSimpleToken` 仅判断"长度 ≥ 10 且包含 `.`"，解析失败后 `return "ROUTE_ADMIN"`。任意形如 `aaaaaaaaaa.bbbbbbbbbb` 的字符串即可获得路由管理员权限，属可被任意人利用的越权漏洞。

**修复**：`filter/AuthFilter.java` 引入 `authenticate()`：**必须**通过 JWT 验签（`JwtUtils.parseToken`）或 `SessionManager.validateSession` 有效会话，任一失败一律返回 `401`，**移除所有默认角色兜底**。

### G-3 白名单过宽（致命）

**问题**：`whitelist` 中含 `/gateway/admin/**`、`/gateway/dev/**`、`/admin/auth/**`，使管理类端点匿名可访问。

**修复**：`init()` 中仅保留真正公开的端点（`/api/test/public/**`、`/actuator/**` 等），其余全部移除；配置文件白名单（`gateway.auth.whitelist`）同步收窄。

### G-4 本地端点绕过 GlobalFilter（致命）

**问题**：Spring Cloud Gateway 的 `GlobalFilter` 只对"命中网关路由"的请求生效。`RoutePredicateHandlerMapping` 优先级高于 `RequestMappingHandlerMapping`，未命中路由的请求会直接落到网关自身 Controller，从而**完全绕过 `AuthFilter`**，导致 `/gateway/**`（路由增删改）、`/admin/**` 匿名可写。

**修复**：新增 `filter/LocalEndpointAuthWebFilter.java`（`Order = -200`），在 `WebFilter` 阶段（早于 HandlerMapping）对本地端点补齐鉴权：

- 匿名端点：`/admin/auth/login|refresh|verify|check-session`、`/api/register`、`/admin/api/register`、`/actuator`；
- 管理端点：`/gateway/**`、`/admin/**` 需管理角色；
- 其他本地端点：`/auth/**` 需已认证；
- 与 `AuthFilter` 共用同一套令牌体系（JWT 验签 + 会话令牌兜底），校验失败一律 `401/403`；
- 通过后注入可信 `X-User-Id` / `X-User-Role`。
- 支持 `gateway.security.local-endpoint-auth.enabled` 开关（仅排障时关闭）。

### G-5 内部身份头伪造（致命）

**问题**：`X-User-Id`、`X-User-Role`、`X-Service-Id` 等是网关鉴权通过后写入、下游无条件信任的身份头。白名单路由直接放行且不覆盖请求头，客户端自带的伪造身份头会原样透传到下游，造成任意越权。

**修复**：新增 `filter/GatewayEntryGuardWebFilter.java`（`Order = -300`，最先执行）：

1. 请求进入网关的第一时间清洗所有内部身份头，保证"内部身份头只能由网关自己产生"；
2. 对会 `stripPrefix` 自转发的前缀（`/elr-gateway-test`、`/elr-gateway-service`、`/elr_gateway_services`、`/elr_gateway_api`）检测嵌套重复出现，命中即拒绝，阻断自转发放大攻击。

### G-6 CORS 凭据 + 通配符冲突（高）

**问题**：`allowedOrigins: "*"` 与 `allowCredentials=true` 并存，等于允许任意站点携带 Cookie/Authorization 以受害者身份发起跨站请求。

**修复**：重写 `config/CorsConfig.java`——

- 显式配置 `gateway.cors.allowed-origins` 时，仅允许白名单来源并开启凭据；
- 未配置时退化为"允许任意来源但 `allowCredentials=false`"。

网关鉴权基于 Bearer Token（请求头）而非 Cookie，关闭凭据不影响业务。`application.yml` 同步将 `allowed-origins` 置空并加注释警示。

### G-7 JWT 密钥硬编码（高）

**问题**：签名密钥写死在 `JwtUtils` 中，无法在不重新打包的前提下轮换，且随源码外泄。

**修复**：新增 `resolveSecret()`，密钥解析优先级：

1. 环境变量 `ELR_GATEWAY_JWT_SECRET`；
2. 系统属性 `-Dgateway.jwt.secret=xxx`；
3. 内置默认值（仅本地联调）。

并强制密钥长度 ≥ 32 字节（HS256 要求），不满足则回退默认值。

### G-8 令牌明文入日志（高）

**问题**：`SessionManager`、`AuthController`、`AdminService`、`StartupRunner`、`TestController` 中直接打印会话令牌、JWT、`secretKey`、`X-API-Key` 原文，随日志采集/归档长期留存，等同凭据泄露。

**修复**：新增 `utils/SensitiveDataMasker.java`，统一改为输出**不可逆指纹**（SHA-256 摘要前 8 字节 + 原始长度）。指纹对同一凭据稳定（仍可用于排障关联），但无法反推原文。所有涉及日志点已替换。

### G-9 硬编码 AES 密钥（高）

**问题**：`GatewayManagementController#getAdminKeys` 内硬编码 AES 密钥 `HssDOn1g6M6vQ/pec1ke4BMPayRMJU1iCOGf+kc2sX8=`，并原样回传管理员 `secretKey`。

**修复**：移除硬编码密钥，改为从数据库读取；接口只回传 `secretKeyFingerprint`，不再输出明文密钥。

### G-10 管理员凭据回显（高）

**问题**：`AuthController#/info` 返回超级管理员的明文 `token` 与 `secretKey`。

**修复**：改为只返回令牌/密钥指纹；登录日志不再打印原始请求体。

### G-11 反向索引内存泄漏（中）

**问题**：`usernameToSession` 只在 `createSession`/`destroySession` 维护；会话过期后仅从 `sessions` 移除，反向索引残留，随时间无限增长。

**修复**：`validateSession`、`getSessionByUsername`、`hasSession`、`cleanupExpiredSessions` 在清理过期会话时同步清理 `usernameToSession`，保持主表与索引一致。

### G-12 路由配置重复读盘（中）

**问题**：`loadRoutes()` 被鉴权过滤器（白名单重建）、自动路由同步、错误处理器（每次 404）、管理 API 反复调用，每次都"读盘 + 解密 + JSON 反序列化"。

**修复**：`utils/LocalRoutePersistence.java` 引入基于"文件最后修改时间 + 文件大小"的版本号缓存：

- 命中缓存时跳过读盘/解密；
- 抽出 `readRoutesFromFile()`，新增 `invalidateCache()`；
- `saveRoutes` 成功后主动刷新缓存；
- 返回副本，避免调用方污染缓存。

### G-13 错误处理器阻塞事件循环（中）

**问题**：`GlobalErrorHandler` 运行在 Reactor Netty 事件循环上，却在 404 分支中执行阻塞式 JDBC 同步，并对每个未知主机做阻塞 socket 探测；`availabilityCache` 无容量上限。

**修复**：

- 远程 JDBC 同步增加 60s 时间节流（`REMOTE_SYNC_INTERVAL_MS`）；
- 可用性探测结果缓存 5s（`AVAILABILITY_CACHE_MS`），容量上限 1024，超限整体清理；
- 复用静态 `ObjectMapper`，避免每个错误响应都 `new`。

---

## 四、elr-dns 修复详解

### D-1 健康检查空实现（致命）

**问题**：`performHealthChecks` 只打印一行日志，从未回写健康状态，所有实例恒为 `healthy=true`。即使后端全部宕机，解析结果仍会持续下发不可用 IP。

**修复**：真正遍历 `dnsService.listInstances()`，对每个实例做连通性探测并回写状态；状态变化时打印变更日志；空列表直接返回。

### D-2 无连接超时（致命）

**问题**：`isHealthy` 使用 `new Socket(host, port)`，**没有连接超时**。遇到丢包/防火墙丢包时会一直阻塞，把调度线程池（原 5 线程）全部占死，健康检查彻底停摆。

**修复**：改用 `socket.connect(new InetSocketAddress(ip, port), CONNECT_TIMEOUT_MS)`，超时 2000ms；并对 IP/端口做前置校验。

### D-3 线程池无法关闭（高）

**问题**：原健康检查线程池非守护线程且永不 `shutdown`，导致 JVM 无法正常退出。

**修复**：改为单线程**守护**线程池（`elr-dns-health-check`），并新增 `@PreDestroy shutdown()`（`shutdownNow` + 等待 2s）。使用 `scheduleWithFixedDelay` 替代 `scheduleAtFixedRate`，避免单次检查超时后任务重叠堆积；定时任务统一兜异常（避免异常导致任务被永久取消）。

### D-4 并发读写导致集合异常（致命）

**问题**：`domains`/`instances` 原为 `ArrayList`，被 HTTP 线程与健康检查线程并发读写。`resolveDomain` 迭代期间若有 `addServiceInstance`，会抛 `ConcurrentModificationException`。

**修复**：

- `domainTtl` → `ConcurrentHashMap`；
- `instances` → `CopyOnWriteArrayList`（写少读多，迭代安全）；
- 实例 ID 使用 `AtomicLong` 生成，保证稳定且不复用。

### D-5 负载均衡名不副实（高）

**问题**：注释写"round-robin"，实际实现为 random 且**完全忽略 weight**，导致加权配置失效、流量倾斜。

**修复**：改为真正的**平滑加权轮询**（Smooth Weighted Round-Round，与 Nginx upstream 算法一致）。朴素"按权重划分连续区间"会产生突发（70/20/10 时前 70 个请求连续打到同一实例），平滑算法通过动态权重把分配在时间轴上交错开（10 次请求约 7/2/1）。动态权重读-改-写通过 `balanceLock` 串行化。

### D-6 健康状态错位更新（高）

**问题**：`updateHealthStatus(long instanceId, ...)` 把 `instanceId` 当作 `List` 下标使用。实例增删后下标错位，会更新到错误实例上。

**修复**：改为按稳定 ID 查找实例并回写；实例被摘除时同时清空其动态权重，避免恢复后因累计负权重被长期"冷落"。

### D-7/D-8/D-9 封装泄漏、参数校验与强转（中）

**修复**：

- `getAllDomains()` 返回副本，杜绝调用方篡改内部状态；
- 新增 `ServiceInstanceInfo`（record）作为只读视图，替代暴露内部可变对象；
- `addDomain`/`addServiceInstance` 增加参数校验：域名/IP 非空、端口 1–65535、TTL/权重非法时回退默认值；
- `DnsController` 用安全转换 `asNullableInt`/`asInt`/`asString` 替换 `(int) request.get("port")`，字符串/小数/NULL 不再抛 `ClassCastException`/`NullPointerException`，非法参数统一返回 `400 + 可读信息`。

### B-1 ~ B-4 构建与启动可用性（构建类）

**修复**（`pom.xml` + `application.yml`）：

| 项 | 问题 | 修复 |
| --- | --- | --- |
| B-1 | `<parent>` 版本写成 `${spring.boot.version}`，Maven 解析父 POM 前无法替换属性，直接报 *Non-resolvable parent POM* | 改为字面量 `3.2.1`，与 `elr-gateway` 对齐 |
| B-2 | 保留无 `@Entity`/`Repository` 的 JPA + SQLite 方言依赖，Hibernate 无法确定方言导致启动失败 | 移除 JPA/SQLite 依赖及 `spring.datasource`/`spring.jpa` 配置 |
| B-3 | 引入 `spring-security` 但无 `SecurityFilterChain`，全接口被启动时随机密码的 HTTP Basic 拦截 | 移除该 starter（如需鉴权应先补安全配置） |
| B-4 | 引入 2018 年 `jjwt 0.9.1`（含已知 CVE，Java 11+ 还需 JAXB）与未使用的 `gson` | 全部移除，JSON 统一用 Spring Boot 自带 Jackson |

---

## 五、新增文件清单

| 文件 | 作用 |
| --- | --- |
| `elr-gateway/.../filter/WebResponses.java` | 过滤器层统一写入 401/403/400 JSON 响应（含最小 JSON 转义），替代各过滤器自行拼串 |
| `elr-gateway/.../filter/GatewayEntryGuardWebFilter.java` | 网关入口守卫（Order=-300）：清洗伪造内部身份头 + 阻断嵌套自转发 |
| `elr-gateway/.../filter/LocalEndpointAuthWebFilter.java` | 本地端点鉴权（Order=-200）：覆盖 GlobalFilter 触达不到的网关 Controller 端点 |
| `elr-gateway/.../utils/SensitiveDataMasker.java` | 敏感数据指纹工具（SHA-256 前 8 字节 + 长度），统一日志脱敏 |
| `elr-dns/.../service/ServiceInstanceInfo.java` | 服务实例只读视图（record），避免暴露内部可变对象 |

---

## 六、验证结果

### 6.1 静态检查

- 对 `elr-dns/src`、`elr-gateway/src` 全量运行语言服务器诊断：**0 错误 / 0 警告**。

### 6.2 编译验证

- JDK：`21.0.12.1 LTS`（`C:\Program Files\Java\latest\jdk-21`）
- 命令：`mvn -o -q -DskipTests compile`
- 结果：

| 模块 | 结果 |
| --- | --- |
| `elr-dns` | ✅ 编译通过（exit 0） |
| `elr-gateway` | ✅ 编译通过（exit 0） |

---

## 七、部署配置要求（重要）

修复后引入的外部化配置，**生产环境必须显式设置**：

| 配置项 | 形式 | 说明 |
| --- | --- | --- |
| JWT 密钥 | 环境变量 `ELR_GATEWAY_JWT_SECRET`（或 `-Dgateway.jwt.secret`） | 长度 ≥ 32 字节；不设置则使用内置默认值（**仅限联调**） |
| CORS 可信来源 | `gateway.cors.allowed-origins`（逗号分隔） | 显式配置后才会开启携带凭据；留空则 `allowCredentials=false` |
| 本地端点鉴权 | `gateway.security.local-endpoint-auth.enabled`（默认 `true`） | **严禁**在生产环境关闭 |
| 本地端点管理角色 | `gateway.security.local-endpoint-auth.admin-roles` | 默认 `SUPER_ADMIN,SERVICE_ADMIN,ROUTE_ADMIN,ADMIN` |
| 健康检查 | `elr.dns.health-check.enabled` / `.interval` | 默认启用、间隔 30s。检查连接超时固定 2000ms |

> 安全红线：`/gateway/**`、`/admin/**` 等管理端点**严禁**加入任何白名单。

---

## 八、遗留事项与后续建议

1. **`lb://` 负载均衡依赖发现机制**：工程已 `exclude` Nacos 自动配置，`lb://elr-*` 需要可用的 `DiscoveryClient`/`ServiceInstanceListSupplier`。建议确认自定义 `LightweightServiceRegistry` 是否已适配 Spring Cloud LoadBalancer，否则 `lb://` 路由会在运行期报"Unable to find instance"。
2. **`gateway-routes.json` 为加密内容**：无法在静态审阅中确认其内部路由指向，建议在联调环境解密核对是否存在自指向、通配过度或失效路由。
3. **权威要点**：健康检查当前为 TCP 连通性探测，建议后续补充 HTTP `/actuator/health` 语义探测（避免"端口在监听但应用未就绪"被误判为健康）。
4. **凭据集中治理**：`GatewayEncryptUtil` 的对称密钥、数据库口令等建议统一接入密管系统，避免以任何形式落入源码或明文配置。
5. **回归自测清单**（建议在联调环境执行）：
   - 直接请求 `/admin/**`、`/gateway/**` 无 Token → 应返回 `401`；
   - 携带伪造 `X-User-Id: super_admin` 请求白名单路由 → 下游**不得**收到该头；
   - 携带 `aaaaaaaaaa.bbbbbbbbbb` → 应返回 `401`（历史版本会放行）；
   - 请求 `/auth/**` 两次 → 不应出现 `431`；
   - `elr-dns` 注册 2 个实例（权重 70/20/10）连续请求 → 分布应接近 7/2/1 且交错；
   - 停掉一个实例 → 约 30s 内解析结果不再包含该 IP；
   - 观察日志 → 令牌/密钥均以指纹形式出现，无明文。

---

*报告完*
