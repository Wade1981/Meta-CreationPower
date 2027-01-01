# ELR 第二关（elr-nginx）对接第三方网关 elr-gateway 联调记录

> 联调日期：2026-09-13>   
> 结论：**第二关与第三方网关对接成功**，全链路、头治理、限流、热重载、故障自动摘除与恢复均实测通过。>   
> 过程中发现并修复了 2 个**阻塞级缺陷**（非配置问题，是第二关自身代码缺陷），二者原先均无任何测试覆盖。

---

## 一、联调目标

验证 ELR「三关解耦」的核心主张中，**第二关（elr-nginx）能否作为边缘层，直接代理一个与 ELR 同层的第三方业务网关**，而不需要对方做任何改造。

被代理方 `elr-gateway`（Spring Boot 3.2.1 + Spring Cloud Gateway，Java 21）本身具备与 ELR 第三关同源的职能（鉴权、动态路由、身份头注入），因此这是「解耦设计是否成立」的最强验证场景。

---

## 二、拓扑与端口

```
客户端
  │
  ▼
elr-nginx   :8081   ← 第二关：TLS/边缘治理/限流/真实IP/身份头清洗
  │  (代理，plain HTTP)
  ▼
elr-gateway :8080  ← 第三方业务网关（不做任何改造）
  │
  ▼  (业务微服务，本次联调不需要)
```

| 组件               | 端口          | 说明                                  |
| ---------------- | ----------- | ----------------------------------- |
| elr-nginx 边缘入口   | `8081`      | 明文 HTTP；另有 `80` 端口用于 ACME/跳转        |
| elr-nginx 管理面    | `/-/edge/*` | 状态、重载、节点摘除/恢复/权重                    |
| elr-nginx 健康探测   | —           | 主动探测上游 `/actuator/health`           |
| elr-gateway | `8080`      | 需与第三关 elr-gateway 错开部署（两者默认同为 8080） |

**复用便利**：`elr-gateway` 默认监听 8080，与第二关兜底配置里的上游地址一致，因此改造成本仅在配置层。

---

## 三、接入配置（唯一改动点）

第二关的上游是**纯配置文件驱动 + 热重载**，这是「可跟第三方配合」的实现基础。

`ELR-Project/elr-nginx/config/edge-upstreams.json`（运行态配置，启动目录为 `elr-nginx/`）：

```json
{
  "version": 5,
  "defaultUpstream": "elr_gateway",
  "wsPaths": ["/ws/", "/socket/"],
  "routes": [],
  "upstreams": [
    {
      "name": "elr_gateway",
      "policy": "smooth-wrr",
      "maxFails": 3,
      "failTimeoutMs": 5000,
      "healthCheck": {
        "enabled": true,
        "path": "/actuator/health",
        "intervalMs": 5000,
        "timeoutMs": 2000,
        "fails": 2,
        "passes": 2
      },
      "servers": [
        { "host": "127.0.0.1", "port": 8080, "weight": 10, "maxConns": 0, "enabled": true }
      ]
    }
  ]
}
```

**对第三方网关的唯一要求**：提供一个可探活的健康检查端点（此处为 Spring Boot Actuator 的 `/actuator/health`）。

### 启动命令（可复现）

```powershell
# 第三方网关
cd d:/CodeBuddyCode/elr-gateway
java -jar target\elr-gateway-1.0.0.jar

# 第二关（工作目录必须是 elr-nginx，config/edge-upstreams.json 为相对路径）
cd d:/CodeBuddyCode/ELR-Project/elr-nginx
java -jar target\elr-nginx-1.0.0.jar
```

`elr-gateway` 使用 SQLite 本地库（`data/`），无需外部数据库；本次联调不涉及 PG。

---

## 四、联调中发现并修复的阻塞缺陷

> 两个缺陷的表现都是**所有代理请求失败**，但管理面与探活接口正常，极易被误判为「配置不对」。

### 缺陷 1：`INTERNAL_IDENTITY` 重复元素导致类初始化失败

**文件**：`elr-nginx/src/main/java/com/elr/nginx/proxy/ProxyHeaders.java`

`INTERNAL_IDENTITY` 用 `Set.of(...)` 构造，但 `"x-service-id"` 被写了两遍，`Set.of` 遇重复元素**直接抛异常**，导致静态初始化失败。

实测报错：

```
Caused by: java.lang.ExceptionInInitializerError:
  java.lang.IllegalArgumentException: duplicate element: x-service-id
    at java.base/java.util.ImmutableCollections$SetN.<init>
    at java.base/java.util.Set.of(Set.java:706)
    at com.elr.nginx.proxy.ProxyHeaders.<clinit>(ProxyHeaders.java:48)
```

**表现**：`/healthz`、`/-/edge/status` 正常（不走代理路径），但任何转发请求连接被直接关闭。

**为什么没被测出来**：`ProxyHeaders` 的类注释明确写着「单独成类并配单元测试」，但仓库中**并不存在**该测试类；`mvn test` 全绿，掩盖了缺陷。

**修复**：删除重复行。

### 缺陷 2：`X-Request-Id` 缺失时透传 null 给 Netty

**文件**：`elr-nginx/src/main/java/com/elr/nginx/proxy/EdgeProxyWebFilter.java`

```java
// 修复前：只从客户端读取，无兜底
this.requestId = request.getHeaders().getFirst(properties.getProxy().getRequestIdHeader());
```

该值随后被写入上游请求头；客户端（浏览器 / curl / 普通小程序请求）通常不带 `X-Request-Id`，于是 `null` 被写入 Netty 头：

实测报错：

```
java.lang.NullPointerException: value
    at io.netty.util.internal.ObjectUtil.checkNotNull
    at io.netty.handler.codec.DefaultHeaders.fromObject(DefaultHeaders.java:1117)
    at io.netty.handler.codec.DefaultHeaders.setObject(DefaultHeaders.java:519)
```

**表现**：**所有**代理请求返回 502。缺陷 1 修好后立刻暴露出来（连接不再被关闭，而是变成 502）。

**设计语义冲突**：ELR 设计规定请求ID 由「首个入口」生成并全链路透传，而第二关通常**就是**首个入口，因此缺失时必须自己生成——原实现与设计不符。

**修复**：新增 `sanitizeRequestId` / `newRequestId`，缺失或全非法时生成 32 位十六进制（与 Nginx `$request_id` 一致），并过滤控制字符、限长 64：

```java
this.requestId = sanitizeRequestId(
        request.getHeaders().getFirst(properties.getProxy().getRequestIdHeader()));
```

### 新增回归测试

| 测试类                                | 用例数 | 覆盖                                              |
| ---------------------------------- | --- | ----------------------------------------------- |
| `proxy/ProxyHeadersRegressionTest` | 8   | 集合可初始化、无重复元素、关键身份头在列、大小写不敏感、可转发性判定、XFF 可信/不可信分支 |
| `proxy/EdgeProxyRequestIdTest`     | 5   | 缺失兜底生成、全空白兜底、合法值沿用、CR/LF 剥离（防头注入）、超长截断          |

**测试结果**：`mvn test` → **31 项全绿**（原 18 项 + 新增 13 项）。

---

## 五、验证清单与实测结果

### 5.1 主链路转发

```
GET http://127.0.0.1:8081/api/test/public/ping
→ HTTP 200
{"authRequired":false,"data":"Hello from public test API","success":true,
 "message":"Public test API is working","timestamp":1789300532091}
```

直连 `8080` 与经第二关 `8081` 结果一致 → 转发语义无损。

### 5.2 上游健康探测

```
"servers":[{"id":"127.0.0.1:8080","status":"UP","weight":10,
            "activeConnections":0,"totalRequests":1,"totalFailures":0,
            "probeLatencyMs":8,"lastError":null}]
"healthCheck":{"probeFailed":0,"inFlight":0,"probeTotal":5}
```

第二关按 5s 间隔主动探测第三方网关的 `/actuator/health`，判定为 `UP`。

### 5.3 转发头治理（安全关键）

以「客户端伪造 `X-Forwarded-For` / `X-Real-IP` / `X-User-Id` / `X-User-Role` / `X-Service-Id`」发起请求，观察上游实收请求头。

| 场景                                              | `X-Forwarded-For`              | `X-Real-IP`                   | 身份头      |
| ----------------------------------------------- | ------------------------------ | ----------------------------- | -------- |
| 来源 `127.0.0.1`（在 `trusted-proxies` 内，视为可信直连）    | `1.2.3.4, 1.2.3.4`（沿用并追加）      | `1.2.3.4`（采信前置代理写入值）          | **全部剥离** |
| 来源 `192.168.19.145`（不在 `trusted-proxies`，不可信直连） | `192.168.19.145`（**丢弃伪造值并重建**） | `192.168.19.145`（**覆盖为真实来源**） | **全部剥离** |

**结论**：

1. **只要直连对端不在 `trusted-proxies` 中，客户端伪造的来源 IP 一律被丢弃重建**——按 IP 的限流与风控无法被绕过。
2. 客户端伪造的 `X-User-Id` / `X-User-Role` / `X-Service-Id` 在两种场景下**均被无条件剥离**，未出现在上游请求头中（实测响应中完全没有这些头）。这是第二关对第三关鉴权体系的纵深防御。
3. `X-Request-Id` 由第二关生成（实测 `38d3b3e6a4fb47919736078d976af1dd`，32 位十六进制）。
4. `X-Forwarded-Proto` / `X-Forwarded-Port` / `X-Forwarded-Host` 均由第二关正确覆写。

> **配置前提**：`trusted-proxies` 默认为 `127.0.0.1,::1`。本机联调时客户端恰好也在回环，故出现「沿用」行为；生产环境若第二关直接面向公网，该列表应保持不含公网段。

### 5.4 严格路径限流

`/api/user/send-code` 配置为 `rps: 1, burst: 3`，连续 12 次请求：

```
HTTP 404 x 3     ← 前 3 次放行（透传到上游，上游无此接口）
HTTP 429 x 9     ← 超出突发额度被拒
"rateLimit":{"allowed":8,"rejected":9,"evicted":0,"trackedKeys":4}
```

### 5.5 人工摘除与恢复

```
POST /-/edge/upstreams/elr_gateway/servers/127.0.0.1:8080/drain
→ {"id":"127.0.0.1:8080","success":true,"status":"DRAINED"}
请求主链路 → HTTP 503

POST /-/edge/upstreams/elr_gateway/servers/127.0.0.1:8080/resume
→ {"id":"127.0.0.1:8080","success":true,"status":"UP"}
请求主链路 → HTTP 200
```

### 5.6 配置热重载

修改 `edge-upstreams.json` 的 `version` 字段（2 → 3），不重启进程：

```
version=3  appliedAt=1789300558727
source=D:\CodeBuddyCode\ELR-Project\elr-nginx\config\edge-upstreams.json
```

改动自动生效。管理面也提供 `POST /-/edge/reload` 手动触发。

### 5.7 上游真实故障 → 自动摘除与自动恢复（最有价值的一项）

直接停掉 `elr-gateway` 进程：

```
{"id":"127.0.0.1:8080","status":"UNHEALTHY","probeLatencyMs":11,
 "lastError":"AnnotatedConnectException: Connection refused: getsockopt: /127.0.0.1:8080"}
"healthCheck":{"probeFailed":3,"probeTotal":16}
请求主链路 → HTTP 503          ← 未把流量打到死节点
```

重启 `elr-gateway`（8s 就绪）后，无需人工干预：

```
{"id":"127.0.0.1:8080","status":"UP","probeLatencyMs":17}
请求主链路 → HTTP 200 + 正确业务响应
```

**意义**：第三方网关的发布、重启、崩溃不会导致边缘层持续打洞，第二关自动完成故障隔离与流量接回。

---

## 六、遗留事项

1. ~~**`lastError` 在节点恢复后仍保留历史值**~~ — **已修复**。改为「任何节点确实可用的证据都清除残留描述」：`onSuccess()` / `onProbeSuccess()` 无条件清除，`resume()` / `clearEjection()` 在节点健康时清除；**节点仍不健康时保留原因**，不丢排障线索。新增 `upstream/UpstreamServerTest`（7 用例）防回归，`elr-nginx` 测试总数达 **38 项全绿**。详见《ELR第一关与elr-gateway-httpdns分工边界评估.md》第四节缺陷 2。
2. **生产环境需把默认上游改回第三关**。当前配置指向第三方网关（联调态）；正式部署时 `defaultUpstream` 应指回 `elr-gateway`。
3. **`/actuator/health` 的暴露范围**。健康检查依赖该端点，生产环境应限制其仅对第二关所在的来源可见。
4. **第三关 elr-gateway 与 elr-gateway 默认端口同为 8080**，同机部署需调整端口——这也印证二者属同层替代关系，不应串接。
5. 联调期间用于校验请求头的临时回显探针已删除；`elr-nginx/temp/` 下遗留 `probe.err.log`、`probe.out.log` 两个空日志（受本机安全删除策略限制未能移除），可手工删除。

---

## 七、对「三关解耦」的验证结论

本次联调证明：

- 第二关的**上游完全由配置文件描述**（`host:port` + 健康检查路径），不包含任何对第三关的编译期依赖；
- 一个**未经任何改造**的第三方 Spring Cloud Gateway 可以直接作为第二关的上游，并获得 TLS 终止、边缘限流、真实 IP 写入、身份头清洗、故障摘除、配置热重载等全部边缘能力；
- 因此第二关确实是三关中**对外配合能力最强、耦合最低**的一关，可作为 ELR 对外输出/接入既有系统的第一入口。
