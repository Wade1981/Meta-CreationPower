# ELR 第一关（elr-dns）与 elr-gateway 内置 httpdns 的分工边界评估

> 联调日期：2026-09-13
> 结论：**两者不是替代关系**。它们虽然都叫 "DNS"、表结构也相似，但**决策输入完全不同**——一个看「客户端从哪来」，一个看「调用方要哪个服务」。
> 建议：**分层共存、各司其职、不互相代理**。
>
> 过程中发现并修复 1 个第一关↔第二关的**联动阻塞缺陷**（注册实例字段名不匹配，100% 失败且被静默吞掉）。

---

## 一、目标与边界结论（先行）

| 维度 | ELR 第一关 `elr-dns` | elr-gateway `httpdns` |
| --- | --- | --- |
| 定位 | **对外解析**：终端用户 → 边缘节点 | **内部实例发现**：网关/服务 → 后端实例 |
| 决策输入 | **客户端 IP（从哪来）** | **域名/服务名（要什么）** |
| 网络域 | 公网、跨地域、多机房 | 内网、单集群 |
| 优化目标 | **就近**（延迟优先） | **可用**（服务发现优先） |
| 是否感知客户端地域 | ✅ 三层就近调度 | ❌ 完全没有 |

**为什么不能互相替代**：把「就近调度」的能力换成「服务发现」，会直接**丢掉客户端地域维度**——这正是终端接入最核心的诉求。反之，把服务发现交给 elr-dns 会把「内网实例拓扑」暴露到公网解析接口上。二者语义不同，硬接只会让能力双双退化。

**推荐形态**：

```
终端用户 ──(就近选路)──> elr-dns ──> 最近的 elr-nginx 边缘节点
                                            │
                                     (内部服务发现)
                                            ▼
                              httpdns / Nacos ──> 后端业务实例
```

两层的联系点是**边缘节点注册**：`elr-nginx` 启动后向 `elr-dns` 注册自己（含自述地域），从而进入「就近选路」的候选池。

---

## 二、API 契约对照（逐项）

### 2.1 接口形态

| 项 | elr-dns | httpdns |
| --- | --- | --- |
| 基路径 | `/api/dns` | `/gateway/httpdns` |
| 解析 | `GET /api/dns/resolve?domain=<域名>` | `GET /gateway/httpdns/resolve/<域名>` |
| 客户端地域来源 | **`X-Forwarded-For` 请求头**（由第二关注入真实 IP） | **无此概念** |
| 解析返回 | `{ip, port, client_ip, client_region, instance_region, tier, tier_name}` | `{success, domain, resolved}`，其中 `resolved` 是 `"ip:port"` 字符串 |
| 返回条数 | 1 条，**带可观测面**（可回答「为什么调我到这台」） | 1 条，纯字符串 |

### 2.2 数据模型（字段名不同是最大的坑）

| 实体 | elr-dns 字段 | httpdns 字段 |
| --- | --- | --- |
| 域名 | `domain_name`、`ttl` | `domain`、`serviceName`、**`serviceId`（必填）**、`routePattern`、`healthCheckUrl`、`ttl`、`loadBalanceStrategy`、`status` |
| 实例 | `domain_name`、**`ip_address`**、`port`、`weight`、`region` | `domain`、`instanceId`、**`ip`**、`port`、`weight`、`status`、`metadata` |
| 实例主键 | 服务端生成 `id`；**幂等键 = 域名 + IP + 端口** | 调用方给定 `instanceId` |

> **注意**：`domain_name` vs `domain`、`ip_address` vs `ip`。这正是本次联调踩到的坑，见第四节缺陷 1。

### 2.3 能力对照

| 能力 | elr-dns | httpdns |
| --- | --- | --- |
| 负载均衡 | `smooth-wrr`（默认，**真实平滑加权轮询**）/ `round-robin` / `random` | `ROUND_ROBIN`（**实测恒返回第一条**）/ `RANDOM` / `WEIGHTED` / `LEAST_CONNECTIONS`（**实测恒返回第一条**） |
| 就近调度 | ✅ 三层降级：`same-region` → `same-area` → `global` | ❌ 无 |
| 地域数据源 | 前缀表文件（CIDR/区间）+ `POST /api/dns/geo/reload` 热加载 | ❌ 无 |
| 主动健康检查 | ✅ 周期探测 + 自动摘除/恢复 | ❌ 仅 `status` 字段，靠外部上报 |
| 实例心跳 TTL | ✅ 默认 120s，超时物理删除（防僵尸实例） | ❌ 无 |
| 鉴权 | 写接口 `X-API-Key`（留空则仅允许回环） | Controller 无鉴权，但被 `/gateway/**` 全局过滤器拦为**管理员 JWT** |
| 存储 | `memory` / `redis` / `http` | SQLite |

---

## 三、实测证据

### 3.1 第一关：三层就近调度**确实生效**

准备：注册 2 个不同地域的实例，并补入地域前缀表（测试用公网段），热加载后按客户端地域解析同一域名。

```
CN-FJ 同省   client=1.1.1.5 -> 192.168.19.145:8081  tier=1/same-region  inst_region=CN-FJ
CN-SH 同省   client=1.1.2.5 -> 127.0.0.1:8082       tier=1/same-region  inst_region=CN-SH
CN-ZJ 同大区 client=1.1.3.5 -> 127.0.0.1:8081       tier=2/same-area    inst_region=CN-FJ
CN-GD 跨大区 client=1.1.4.5 -> 127.0.0.1:8082       tier=3/global       inst_region=CN-SH
```

**同一个域名，四个不同地域的客户端被精确调度到了不同节点**，且降级链清晰可观测。这是 httpdns 完全不具备的能力。

### 3.2 第一关的几个「反直觉但正确」的设计（实测确认）

1. **默认不带任何地域数据**。`geoPrefixEntries=0` 时，就近**不生效**，自动退化为全局加权轮询。
   这是刻意的安全默认：*宁可不做就近，也不能基于错误的地域数据把用户导向错误节点*。
   实测 `stats`：`{"geoEnabled":true,"geoPrefixEntries":0,...}`。

2. **内网/回环/文档示例段一律判为「无地域语义」**。
   `192.0.2.0/24`、`198.51.100.0/24`、`203.0.113.0/24`（RFC 5737 文档段）、`198.18.0.0/15`（基准测试段）
   以及 `10/8`、`172.16/12`、`192.168/16`、`127/8`、CGNAT、组播、保留段**全部**返回 `null` 地域。
   实测踩坑过程：第一轮用 RFC 5737 段测试，`geoLookupByResult` 显示 `private:7`，全部降级 global —— 行为完全正确。

3. **`X-Forwarded-For` 只做字面量解析，绝不回退到 DNS 查询**。
   `IpAddresses` 刻意不用 `InetAddress.getByName()`：该方法对非字面量入参会发起**真实 DNS 查询**，
   而 `X-Forwarded-For` 是客户端可控字符串 —— 攻击者填入恶意域名即可让解析路径出现秒级阻塞，或用于 DNS 放大/端口探测。
   只做严格点分十进制解析，同时兼容多跳与 `ip:port` 形态。

### 3.3 httpdns：`ROUND_ROBIN` 实测**退化为单台**

创建域名（策略 `ROUND_ROBIN`），注册 2 个**等权**实例（`10.0.0.1:8080`、`10.0.0.2:8080`，weight 均 100），连续解析 20 次：

```
返回 10.0.0.1:8080 次数=20
返回 10.0.0.2:8080 次数=0
```

**20 次全部命中第一台**。代码层面原因：`HttpdnsService.selectInstance` 的 `default` 分支（即 `ROUND_ROBIN`）直接返回
`instances.get(0)`，而实例列表按 `weight DESC` 排序 —— 于是「轮询」永远命中权重最高（并列时最靠前）的那一台。
`LEAST_CONNECTIONS` 同样落在 `default`/`get(0)` 路径。

后果：**多实例部署下，最重的流量全部压在一台机器上，其余实例长期闲置**，扩容完全无效。

---

## 四、联调中发现并修复的缺陷

### 缺陷 1（阻塞级）：第二关注册实例的字段名与第一关契约不匹配

**文件**：`elr-nginx/src/main/java/com/elr/nginx/integration/DnsRegistrar.java`

第二关启动后向第一关注册自身实例，发送的 body 用了 `"ip"`，而第一关 `DnsController.addInstance` 读的是 `"ip_address"`：

```
POST /api/dns/instances
{"ip":"192.168.19.145","port":8081,"domain_name":"api.elr.com"}   -> 400
{"ip_address":"192.168.19.145","port":8081,"domain_name":"api.elr.com"} -> 200
```

**表现（极具迷惑性）**：
- 域名能正常创建（创建走 `domain_name`，字段恰好一致），**看起来链路是通的**；
- 实例却永远注册不上，`GET /api/dns/instances` 始终为空；
- 失败被 `onErrorResume` 兜成**一行 WARN 日志**，每 30s 重试一次，不报警、不中断服务。

```
注册到 elr-dns 失败：400 Bad Request from POST http://127.0.0.1:8082/api/dns/instances
```

**根因**：第二关有**两个独立的注册实现**都要对齐第一关契约——
`elr-nginx/src/main/java/com/elr/nginx/integration/DnsRegistrar.java`（主注册器）
与 `HeartbeatRegistrar`（心跳注册器）。二者对第一关的字段名约定如果不同源，就会各自踩坑。
本次修复时**以第一关 `DnsController` 实际读取的字段名为唯一准绳**逐项核对。

**修复**：`"ip"` → `"ip_address"`；同时移除语义冗余的 `instance_id`
（第一关不使用该字段，其幂等键是「域名 + IP + 端口」，传一个自造 ID 反而误导后续维护者）。

**验证**（修复后）：

```
注册后 GET /api/dns/instances:
{"total":1,"instances":[{"id":1,"domainName":"api.elr.com","ipAddress":"192.168.19.145",
                         "port":8081,"weight":100,"region":"CN-FJ","healthy":true,...}]}
```

节点成功入池，并可被就近解析命中。

### 缺陷 2：`lastError` 在节点恢复后不清空

**文件**：`elr-nginx/src/main/java/com/elr/nginx/upstream/UpstreamServer.java`

`lastError` 只在失败路径（`onFailure` / `onProbeFailure`）写入，**所有成功路径都不清除**。实测现象：

```
故障期：status=UNHEALTHY  lastError=AnnotatedConnectException: Connection refused...
恢复后：status=UP         lastError=AnnotatedConnectException: Connection refused...   ← 仍在
```

运维看板出现「状态 UP 却挂着一个旧错误」，极易被误读为故障未恢复。

**修复**：改为「**任何节点确实可用的证据都清除残留描述**」——
`onSuccess()`、`onProbeSuccess()` 无条件清除；`resume()`、`clearEjection()` 在节点健康时清除。
关键取舍：**节点仍不健康时保留原因**，不丢排障线索。

**验证**（修复后）：故障期保留 `UNHEALTHY + Connection refused`；恢复后 `status=UP`、`lastError` 为空。

**回归测试**：新增 `upstream/UpstreamServerTest`（7 用例），覆盖上述全部路径。
`elr-nginx` 现共 **38 项测试全绿**（原 18 + 本次新增 20）。

---

## 五、接入建议

1. **不要试图把两者合并成一个解析服务**。它们的决策输入不同，合并必然牺牲其中一方。
2. **明确各自的网络域**：`elr-dns` 的解析接口面向公网（客户端 IP 是核心输入，务必由第二关注入真实 IP，不要直接暴露给终端）；`httpdns` 保持内网。
3. **若确需统一入口**，建议统一在**管理面/配置面**（如用一份数据源驱动两边），而**不是**把解析请求互相代理。
4. **`elr-dns` 上线前必须做两件事**（否则「配置都对但没有就近效果」）：
   - 用真实 IP 归属库导出地域前缀表（**不要手写猜数据**），并确认 `geo_prefix_entries > 0`；
   - 为每个 `elr-nginx` 节点声明 `register.region`（如 `CN-FJ`），否则永远是 `default`，匹配不到任何客户端地域。
5. **`httpdns` 若继续使用**，建议至少修掉 `ROUND_ROBIN` / `LEAST_CONNECTIONS` 落到 `get(0)` 的问题，否则多实例部署形同虚设。
6. **补跨服务契约测试**。本次缺陷 1 的本质是「两个服务对同一份字段契约没有自动化校验」，
   单侧单测永远发现不了。建议为跨服务调用点加契约测试（或在编译期共享 DTO）。

---

## 六、复现命令

```powershell
# ---- 第一关 ----
# 启动（工作目录必须是 elr-dns，data/geo/region-prefix.csv 为相对路径）
java -jar target\elr-dns-1.0.0.jar

# 解析（X-Forwarded-For 模拟客户端地域）
curl "http://127.0.0.1:8082/api/dns/resolve?domain=api.elr.com" -H "X-Forwarded-For: 1.1.1.5"
# 地域数据热加载
curl -X POST http://127.0.0.1:8082/api/dns/geo/reload
# 确认地域数据是否加载
curl http://127.0.0.1:8082/api/dns/stats

# ---- 第二关：开启向第一关注册 ----
java -jar target\elr-nginx-1.0.0.jar `
  --elr.nginx.register.enabled=true `
  --elr.nginx.register.region=CN-FJ `
  --elr.nginx.register.port=8081

# ---- httpdns（需管理员令牌） ----
$tok = (curl -s -X POST http://127.0.0.1:8080/admin/auth/login `
        -H "Content-Type: application/json" `
        -d '{"username":"admin","password":"admin123"}' | ConvertFrom-Json).token
curl "http://127.0.0.1:8080/gateway/httpdns/resolve/svc.demo.local" -H "Authorization: Bearer $tok"
```

---

## 七、遗留事项

1. `elr.nginx.register.enabled` **默认为 false**，第二关不会自动注册到第一关。
   生产启用前需确认第一关已就绪，否则会周期性输出注册失败日志（失败不阻塞服务，仅 WARN）。
2. 第二关向第一关注册失败**只输出 WARN，不暴露为可观测指标**。
   建议增加注册成功/失败计数指标，避免「静默失败 30s 一次、无人察觉」。
3. `elr-dns` 的 `storeMode` 默认 `memory`，进程重启后注册数据全部丢失，需等节点下一次心跳（≤30s）重新入池。
   生产建议切 `redis` 或 `http`。
4. 本次联调的临时地域数据已从 `data/geo/region-prefix.csv` 移除，文件恢复为「默认无生效数据」状态。
5. `httpdns` 的 `ROUND_ROBIN` 退化为单台问题**未修复**（属对方代码，本次仅实测确认）。
