# 自研 Redis 替代品：成本评估与最小可行范围

> 评估对象：ELR 网关 + HttpDNS 网关的集群共享状态
> 评估结论（一句话）：**真正要替代的 Redis 能力只有 11 个原语，自研在技术上完全可行；但"把它写出来"只占两成成本，"长期养它"占八成。**
>
> **交付后更新**：第七节的 7.1、7.3 已落地实现（配置分发改为「权威副本 + 版本号 + 启动拉取 + 周期对账」，
> 详见 `ELR网关集群分发与API配置能力说明.md`）；**7.2 仍待碳基决策**。

---

## 一、先看清楚：我们到底要替代什么

当前两套 Redis 实现（`RedisSessionStore` / `RedisInstanceStore` / `RedisConfigChangeBroadcaster`）实际用到的原语，逐条盘点如下。

| # | 原语 | 用在哪 | 用途 |
| --- | --- | --- | --- |
| 1 | `SET key val EX <ttl>` | 会话 | 写会话，带过期时间 |
| 2 | `GET key` | 会话 | 读会话 / 读用户名索引 |
| 3 | `DEL key` | 会话 | 删会话 / 删索引 |
| 4 | `EXISTS key` | 会话 | 判断索引是否指向有效令牌 |
| 5 | `SCAN MATCH <前缀>*` | 会话 | 统计会话数、清理脏索引 |
| 6 | `INCR key` | DNS | 全局唯一的实例 ID |
| 7 | `HSET / HGET` | DNS | 写、读单个实例 / 域名 TTL |
| 8 | `HGETALL / HVALS` | DNS | 拉全部实例、全部域名 |
| 9 | `PUBLISH channel msg` | 网关 | 广播路由变更 |
| 10 | `SUBSCRIBE channel` | 网关 | 订阅其他节点的变更 |
| 11 | (键前缀隔离) | 全部 | `elr:gw:` / `elr:dns:` |

**从这张表能读出四个关键事实：**

1. **只用了 2 种数据结构**：String 和 Hash。List / Set / ZSet / Stream / Bitmap / HyperLogLog / Geo 一个都没用。
2. **TTL 只有一种用法**：写入时带过期时间。没有用到单独的 `EXPIRE`、`PERSIST`、过期回调、过期精度调优。
3. **没用到的重能力**：持久化（RDB/AOF）、主从复制、哨兵、Cluster 分片、事务 `MULTI`、Lua 脚本、内存淘汰策略（LRU/LFU）、RESP3、模块系统、ACL。
4. **广播的消息体极小**：`{origin, reason, ts}` 三个字段。

> 换句话说，我们要的不是"一个 Redis"，而是**"一个带 TTL 的键值表 + 一个哈希表 + 一个原子计数器 + 一条通知通道"**。

---

## 二、四种目标，成本相差近百倍

"自己写 Redis 替代品"这句话，至少有四种截然不同的落点。**先选定层次，再谈成本**。

| 层次 | 目标 | 需要做什么 | 工作量 | 能顶替上表哪些原语 | 何时才选 |
| --- | --- | --- | --- | --- | --- |
| **L0** | 不写服务，复用已有介质 | 只写 3 个实现类，状态落在数据库 / Nacos | **1~2 人日** | 全部（广播用 Nacos，状态用 DB） | **不想引入任何新中间件**，且能接受秒级延迟 |
| **L1** | 自研轻量协调服务（HTTP/JSON） | 一个 Spring Boot 服务：KV+TTL、Hash、INCR、SSE 订阅 | **3~5 人日** | 全部 | 想要一个**能复用的自有中间件**，性价比最高 |
| **L2** | RESP 协议兼容服务 | L1 + 用 Netty 自写 RESP 编解码 + 命令分发 | **额外 5~8 人日**（合计约 2~3 周） | 全部，且 `redis-cli` 可直连 | **必须兼容现成客户端/工具链**时才有价值 |
| **L3** | 生产级 Redis 替代 | L2 + 持久化 + 主从复制 + 故障转移 + 监控 | **1~3 人月**，且需长期运维 | 全部 | **不建议** |

**关键判断：L1 就能满足本项目全部需求。** L2 的唯一增量价值是"生态兼容"——能用 `redis-cli` 调、能用现成监控采集器、能用现成客户端库。如果只是本项目内部使用，这个增量价值并不成立。

---

## 三、哪些能力可以先砍

| Redis 能力 | 我们是否需要 | 处理方式 |
| --- | --- | --- |
| RESP 协议 / 多语言客户端 | 否（有 Java 接口作为防腐层） | **可砍**（L1 走 HTTP/JSON） |
| List / Set / ZSet / Stream 等结构 | 否 | **可砍 6 种** |
| TTL 过期 | **需要** | 保留，但只需"写得进、读得出、会自动消失" |
| 原子递增 `INCR` | **需要**（DNS 实例 ID） | 保留。集中在单进程时用 `AtomicLong` 即可 |
| 发布订阅 | **需要**（配置分发） | 保留，仅需频道订阅，无需 pattern 订阅 |
| RDB / AOF 持久化 | 否（数据均可重建） | **可砍**（省下最大一块） |
| 主从复制 | 否 | **可砍** |
| 哨兵 / Cluster 高可用 | 否 | **可砍**（省下最大一块） |
| 事务 `MULTI/EXEC` | 否 | 可砍 |
| Lua 脚本 | 否 | 可砍 |
| 内存淘汰策略 LRU/LFU | 否（数据量极小，见第四节） | 可砍 |
| 数据分片 | 否 | 可砍 |
| ACL / 精细权限 | 内网可简化 | 可砍，或只做单令牌认证 |
| 慢查询 / MONITOR / INFO | 否 | 可砍（但建议自补基本指标） |
| RESP3 / 模块系统 | 否 | 可砍 |

**砍完剩下的全部内容**：

> 一个 `ConcurrentHashMap` + 一个定时清扫线程 + 一个 `AtomicLong` + 一份订阅者列表。

这就是最小可行范围的技术本质。

---

## 四、数据量测算：为什么不需要重型特性

| 数据 | 规模假设 | 单条大小 | 占用 |
| --- | --- | --- | --- |
| 会话 | 1 万在线用户 | ~500 B | ~5 MB |
| DNS 实例 | 200 个实例 | ~1 KB | ~200 KB |
| 域名配置 | 几百条 | ~1 KB | ~500 KB |
| API Key | 几千条 | ~200 B | ~600 KB |
| **合计** | | | **< 10 MB** |

**结论**：总量在 10 MB 量级，单机内存绰绰有余。因此——**不需要分片、不需要淘汰策略、不需要持久化、不需要集群模式**。这正是自研可行的根本原因：数据规模小到不需要那些重型能力。

> 反过来说：如果哪天单条数据涨到 GB 级，这个结论立刻失效，那就必须用真正的 Redis 或专业存储。

---

## 五、最小可行范围（MVP）

### 5.1 要做

| 项 | 内容 |
| --- | --- |
| 原语 | 第二节表中 11 个，一个不多 |
| 存储 | `ConcurrentHashMap`（**零新增依赖**；本地 Maven 仓库已确认无 Caffeine / MapDB） |
| 过期 | 惰性删除（读取时判断）+ 定时清扫线程（`ScheduledExecutorService`，如 60s 一次） |
| 计数器 | `AtomicLong` |
| 通知 | L1：SSE / WebSocket 长连接；或用"版本号 + 轮询"退化为最简形态 |
| 协议 | L1：HTTP + JSON（**不做 RESP**） |
| 接口实现 | `SessionStore` / `InstanceStore` / `ConfigChangeBroadcaster` 各一个实现类 |

### 5.2 不做

持久化、复制、哨兵、分片、事务、Lua、多数据结构、淘汰策略、ACL、RESP3、监控看板。

### 5.3 三个接口的确切契约（已冻结）

自研实现必须满足的方法签名（当前代码库现状）：

```java
// elr-gateway: com.elr.gateway.service.store.SessionStore
void save(SessionManager.SessionInfo session);
SessionManager.SessionInfo find(String sessionToken);
void delete(String sessionToken);
SessionManager.SessionInfo findByUsername(String username);
boolean existsByUsername(String username);
int size();
void cleanupExpired();
String mode();

// elr-dns: com.elr.dns.service.store.InstanceStore
long nextInstanceId();
Map<String, Integer> loadDomains();
void saveDomain(String domainName, int ttl);
List<ServiceInstanceRecord> listAll();
List<ServiceInstanceRecord> listByDomain(String domainName);
void saveInstance(ServiceInstanceRecord record);
boolean updateHealth(long instanceId, boolean healthy);
String mode();

// elr-gateway: com.elr.gateway.service.cluster.ConfigChangeBroadcaster
void broadcast(RouteConfigChangedEvent event);   // 实现必须吞掉异常
String mode();
```

> **这是最重要的前提**：因为存在这三层接口，自研版本与 Redis 版本对业务代码完全等价，可随时切换、可比对、可回滚。**如果没有这三层接口，自研成本会成倍上升。**

---

## 六、真实的代价（写代码之外的部分）

这一节是本次评估最重要的内容。**上面的工作量估算只覆盖"写出来"，下面才是长期账单。**

### 6.1 你并没有消灭中间件，只是把它换成了自己的代码

分布式状态的共享，**必须有共享介质**。L1/L2 自研之后，那个服务本身就是一个**需要长期维护的中间件**。

- 用 Redis：省下的是"部署一个成熟中间件的动作"，付出的是"装它"。
- 自研：省下的是"装它"，付出的是"**从此这个组件的 Bug、性能、故障，全部由你负责**"。

这笔交换是否划算，取决于团队是否有能力长期维护一个自研中间件。

### 6.2 你会引入一个新的单点

L1/L2 是单个服务，**它就是新的单点**。Redis 至少有哨兵/Cluster 现成方案，自研的两节点一致性要自己写。

- 会话存储挂了 → **全站所有请求 401**（影响面极大）
- 缓解方案：多实例 + 网关侧故障转移；或网关保留本地内存做 read-through 缓存。

### 6.3 可观测性归零（最容易被低估）

用 Redis 时，你能拿到 `redis-cli`、`INFO`、慢查询日志、现成监控面板与告警规则。自研之后：

- 没有现成的查看工具，排查只能靠日志
- 没有现成的内存/命中率/延迟指标，要自己埋
- 出故障时没有社区答案和先例

### 6.4 并发与过期精度的坑

`size()`、`cleanupExpired()` 在自研实现里容易出错（遍历时修改、过期竞态）。好消息是这两个方法只用于展示和清理，**不影响正确性**，容错空间较大。

### 6.5 安全

内网部署可简化，但"谁能写这个服务"仍需至少一层令牌校验，否则任何能访问端口的进程都能篡改路由与 DNS 配置。

---

## 七、关键设计要点（无论自研还是继续用 Redis，都该做）

这三点是本次评估顺带发现的**架构层面隐患**，与选哪条路线无关。
**当前状态：7.1 与 7.3 已实现；7.2 待决策。**

### 7.1 广播必须"传内容 + 可兜底"（已实现 ✅）

评估时发现这一块有**两层**问题，第二层更根本：

**第一层：通知里不携带配置内容。**
原 `RedisConfigChangeBroadcaster` 只广播"变更了"这个信号，消息体是 `{origin, reason, ts}`。
节点收到后执行「失效缓存 + 重建路由」，而重建时读的**仍然是本节点的本地文件**
（`LocalRoutePersistence.localFilePath` 默认 `config/gateway-routes.json`）——
除非所有节点共享同一份文件系统，否则「一处修改、全集群生效」**并不成立**。

**第二层：通知可能永远丢失。**
节点如果当时不在线（重启、网络抖动、Redis 闪断），就收不到那次通知，
而本地缓存不会自动失效，会**长期使用旧配置**。
Redis Pub/Sub 本身就不保证投递（这是 Redis 的固有特性，不是实现缺陷）。

**已落地的方案**（一次解决上面两个问题）：

| 机制 | 解决 | 落地位置 |
| --- | --- | --- |
| 配置快照作为**集群权威副本**存入 Redis，广播只传版本号 | 第一层：内容真正可跨节点分发 | `ClusterConfigStore` / `RedisClusterConfigStore` |
| **周期版本号对账**（默认 30s） | 第二层：通知丢失后仍能自愈，不一致窗口从"无限长"压缩到一个周期 | `ClusterConfigReconciler` |
| **启动时拉取** + 落盘失败不标记版本 | 新上线节点不必等下一次变更；失败可重试 | `ClusterConfigSynchronizer` |

> **这对自研方案同样成立**：自研并不能让"通知"变得可靠。
> 好消息是，兜底逻辑已经抽在 `ClusterConfigSynchronizer` 里，
> 自研时只需替换底层的「读版本号」与「取快照」两个动作，上层复用，不必重写。

### 7.2 存储不可用时的降级策略（已实现 ✅，默认 fail-closed）

存储服务挂掉时，网关是"全部拒绝（安全但不可用）"还是"回退本地缓存（可用但状态可能不一致）"，
必须**显式决策并写进文档**，不能靠默认行为。

**实现方案**：通过配置 `gateway.session.degrade-policy` 切换，默认 `fail-closed`（行为与现有 Redis 模式完全一致）。

| 策略 | 行为 | 适用模式 |
| --- | --- | --- |
| `fail-closed`（默认） | `save()` 抛 `IllegalStateException`；`find()` 返回 `null` → **401** | 全部 |
| `fail-open` | http 模式下，后端不可用时回退到本节点宽限期缓存（默认 300s），让已登录用户继续可用 | 仅 http |

> `fail-open` 仅对 `http` 模式生效，因为需要 `CoordinatorClient` 精确探测后端可用性。
> `redis` / `memory` 模式下若配置 `fail-open` 会记录警告并仍然按 `fail-closed` 处理。

这一设计把"安全优先 vs 可用优先"的决策权交给碳基：不改配置就是原来的保守行为；
若碳基决定接受"状态可能不一致"的代价换取可用性，只需把 `gateway.session.degrade-policy` 改成 `fail-open`。

### 7.3 启动与重连时全量拉取（路由已实现 ✅，DNS / 会话待确认）

节点启动、重连成功后应立即全量同步一次，而不是只等增量通知。

- **网关路由配置**：已实现（`ClusterConfigReconciler` 启动拉取 + 周期对账）；
- **DNS 实例**：仍"仅靠通知"。实例由各节点注册，新节点启动后不会自动获得全量实例列表，
  后续若上集群，需要补一个启动全量拉取；
- **会话**：天然不需要——会话是"按令牌查询"的键值，不存在"本地视图落后"的问题。

---

## 八、建议

按目的分三种情况：

**情况 A：目的只是"不想引入 Redis，但要让集群能跑"**
→ **走 L0，不要自研。** 用 Nacos 做配置广播（`elr-gateway` 依赖已存在，只是被 `exclude` 禁用），用数据库表做会话与 DNS 状态。总投入 1~2 人日，零新增中间件，且把"维护中间件"的成本继续留给成熟产品。

**情况 B：目的同时包含"给团队沉淀一个可复用的自有组件"**
→ **走 L1（HTTP/JSON）。** 3~5 人日拿到一个可跨项目复用的轻量 KV 服务，性价比最高。**不必做 RESP 兼容**，除非确实要对接现成工具链。

**情况 C：必须兼容 `redis-cli` / 现成客户端库**
→ **走 L2。** 但要清楚：多花的 5~8 人日买到的只是"生态兼容"，不是"更强的功能"。

**明确不建议 L3。** 1~3 人月换来的东西，用现成 Redis 一行配置就有。

### 最后一句

> **自研在技术上完全可行**——要替代的只有 11 个原语、10 MB 数据、2 种数据结构。真正的成本不在编码，而在**"这个组件从此由你负责到底"**。
> 如果团队愿意承担这份长期责任，L1 是甜点区；如果只是想少装一个软件，L0 更划算。

---

## 附录：需求侧现状（评估依据）

| 项 | 现状 |
| --- | --- |
| `elr-gateway` Redis 依赖 | 已有 `spring-boot-starter-data-redis-reactive`（原本就在） |
| `elr-gateway` Nacos 依赖 | 已有 discovery + config，但 `application.yml` 中被 `exclude` 禁用 |
| `elr-gateway` 数据库 | 已有 JDBC + MySQL 驱动 + SQLite JDBC，含自研 `DatabaseManager` |
| `elr-dns` 数据库 | **无**（JPA/SQLite 已移除，原因见其 pom 注释）。若走 L0-a 需重新引入 |
| `elr-dns` Redis 依赖 | 已有 `spring-boot-starter-data-redis`（为分布式化预留） |
| 本地 Maven 仓库 | Netty 全套齐全；`spring-data-redis` / lettuce 齐全；**无 Caffeine、无 MapDB** |
| 可插拔接口 | `SessionStore` / `InstanceStore` / `ConfigChangeBroadcaster` 三层已就位 |
