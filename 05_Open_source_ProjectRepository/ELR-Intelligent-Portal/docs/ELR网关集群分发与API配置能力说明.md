# ELR 智能门护系统 · 集群分发与 API 配置能力实现说明

> 版本：V1.0
> 模块：`elr-gateway`、`elr-dns`
> 主题：**分布式集群分发** + **API 配置**
> 状态：代码实现完成，两模块离线编译通过（exit 0）

---

## 一、需求与目标

用户明确了两条核心能力定位，本轮据此落地：

| 能力 | 目标 |
| --- | --- |
| **分布式集群分发** | 网关 / DNS 均可多节点集群部署；节点无状态、状态可下沉、配置可在集群内分发 |
| **API 配置** | 路由 / 服务 / 密钥等配置全部支持通过 REST API 下发，且**集群内机器调用方也能用** |

对齐的设计依据：

- `HttpDNS网关需求详细设计`：Redis 集群承载「域名解析缓存 / 服务健康状态 / 配置同步」；
- `优化后ELR智能网关方案`：**「网关无状态化：所有网关节点不存储本地状态（如用户会话、令牌信息），状态全部下沉至分布式缓存」**。

### 部署前置约束

用户确认 **Redis 暂未部署**。因此所有改造都遵循同一条原则：

> **可插拔接口 + 内存兜底 + Redis 插槽，配置开启即用。**

即：默认配置下行为与改造前一致、零外部依赖可运行；一旦 Redis 就绪，只改一行配置即可切换为集群模式。

---

## 二、改造总览

| 编号 | 能力 | 交付物 |
| --- | --- | --- |
| P0-1 | 会话无状态化 | `SessionStore` 抽象 + `InMemorySessionStore` + `RedisSessionStore` |
| P0-2 | API Key 机器认证 | `ApiKeyService` + `ApiKeyPrincipal` + `ApiKeyManagementController` |
| P1-1 | 集群配置分发闭环 | `ConfigChangeBroadcaster` + Redis Pub/Sub 实现 + `RouteConfigChangedEvent` |
| P1-2 | DNS 分布式化 | `InstanceStore` 抽象 + `InMemoryInstanceStore` + `RedisInstanceStore` |

### 新增文件

**elr-gateway**

| 文件 | 说明 |
| --- | --- |
| `service/store/SessionStore.java` | 会话存储抽象 |
| `service/store/InMemorySessionStore.java` | 内存实现（默认） |
| `service/store/RedisSessionStore.java` | Redis 实现（集群共享，SCAN 统计、TTL 与索引双向清理） |
| `config/SessionStoreConfig.java` | 会话存储装配（按配置互斥选择实现） |
| `entity/ApiKeyPrincipal.java` | API Key 认证身份（record） |
| `service/ApiKeyService.java` | API Key 认证 + 生命周期管理 |
| `controller/ApiKeyManagementController.java` | 密钥发放 / 列表 / 启停 / 删除接口 |
| `event/RouteConfigChangedEvent.java` | 路由配置变更事件 |
| `service/cluster/ConfigChangeBroadcaster.java` | 配置变更广播抽象 |
| `service/cluster/LocalConfigChangeBroadcaster.java` | 单节点实现（默认） |
| `service/cluster/RedisConfigChangeBroadcaster.java` | Redis Pub/Sub 实现（**先发布权威副本、再广播版本号**） |
| `service/cluster/ClusterConfigStore.java` | **配置权威副本抽象**（把配置内容下沉到集群共享存储） |
| `service/cluster/RedisClusterConfigStore.java` | 权威副本 Redis 实现（Hash 承载 version / payload / timestamp） |
| `service/cluster/ClusterConfigSynchronizer.java` | 拉取 → 落盘 → 重建的统一链路，含回环抑制与版本管理 |
| `service/cluster/ClusterConfigReconciler.java` | 启动拉取 + 周期对账（兜住 Pub/Sub 丢消息） |
| `config/ClusterSyncConfig.java` | 集群同步装配 |
| `utils/ClusterInstance.java` | 节点标识（用于广播来源判定） |

**elr-dns**

| 文件 | 说明 |
| --- | --- |
| `service/store/ServiceInstanceRecord.java` | 可持久化的实例存储模型（record） |
| `service/store/InstanceStore.java` | 域名 / 实例状态存储抽象 |
| `service/store/InMemoryInstanceStore.java` | 内存实现（默认） |
| `service/store/RedisInstanceStore.java` | Redis 实现（跨节点共享 + 统一 ID 分配） |
| `config/InstanceStoreConfig.java` | 存储装配 |

### 修改文件

| 文件 | 改动 |
| --- | --- |
| `elr-gateway/.../service/SessionManager.java` | 委托 `SessionStore`；`SessionInfo` 支持跨节点序列化 |
| `elr-gateway/.../utils/LocalRoutePersistence.java` | 配置落盘成功后发布变更事件；新增 `snapshot()` 与 `applyRemoteRoutes()`（应用集群配置且不触发回环） |
| `elr-gateway/.../service/cluster/RedisConfigChangeBroadcaster.java` | 改为「先发布权威副本、再广播版本号」，通知不再只是空信号 |
| `elr-gateway/.../filter/AuthFilter.java` | 接入 API Key；阻塞校验移出事件循环；白名单支持热重载 |
| `elr-gateway/src/main/resources/application.yml` | 新增 `cluster.config-key` 与 `cluster.reconcile-interval-ms` |
| `elr-gateway/.../filter/LocalEndpointAuthWebFilter.java` | 接入 API Key；凭证校验移出事件循环 |
| `elr-gateway/src/main/resources/application.yml` | 新增 session / cluster / api-key-auth / Redis 配置 |
| `elr-dns/.../service/DnsServiceImpl.java` | 域名 / 实例 / 健康状态委托 `InstanceStore` |
| `elr-dns/pom.xml` | 引入 `spring-boot-starter-data-redis`（Redis 插槽） |
| `elr-dns/src/main/resources/application.yml` | 新增 `elr.dns.store-mode` 与 Redis 连接配置 |

---

## 三、详细设计

### 3.1 会话无状态化（P0-1）

**问题**：`SessionManager` 把会话 / 令牌放在进程内 `ConcurrentHashMap`。集群部署后，Nginx 把同一个用户的请求轮询到不同节点，节点 B 不认识节点 A 签发的令牌 → **随机 401**，这也是“网关无状态化”要求要解决的第一个问题。

**设计**：把会话状态从 `SessionManager` 中抽出为 `SessionStore`：

```
SessionManager（业务语义：创建/校验/销毁会话）
      │ 委托
      ▼
SessionStore ──── InMemorySessionStore（默认，单机）
             └─── RedisSessionStore（集群，多节点共享）
```

Redis 键结构：

```
elr:gw:session:token:<令牌>   -> 会话 JSON（TTL 与会话过期时间对齐，由 Redis 兜底回收）
elr:gw:session:user:<用户名>  -> 当前令牌（反向索引，用于“是否已登录”判断）
```

关键处理：

1. **TTL 对齐**：写入时按 `expireTime - now` 计算 TTL，令牌到期即由 Redis 自动删除；
2. **索引双向清理**：主键与反向索引可能不同步（令牌先过期、索引残留），`cleanupExpired()` 会双向巡检并清理脏数据；
3. **删除不误伤**：删除令牌时，仅当反向索引仍指向该令牌时才移除索引，避免清掉同一用户名的新会话；
4. **统计不阻塞**：`size()` 使用 `SCAN` 而非 `KEYS`，避免大 key 空间下阻塞 Redis；
5. **序列化**：`SessionInfo` 增加 `@JsonCreator` 还原构造器与 `@JsonIgnore`（派生属性 `expired` 不参与序列化），并注册 `JavaTimeModule` 处理 `LocalDateTime`。

> 会话过期时间仍是 15 天，行为与改造前一致；差异只在“状态放哪里”。

### 3.2 API Key 机器认证（P0-2）

**问题**：
1. `gateway_api_keys` 表已建（`key_id / key_secret / permissions / ip_whitelist / expires_at / status …`），但**没有任何鉴权逻辑读取它**；
2. 鉴权层只认 JWT / 会话，而集群内节点、CI/CD、第三方**没有交互式会话**——配置 API 对它们实际不可用。

**设计**：

```
调用方 ──X-API-Key: <keyId>:<keySecret>──▶ AuthFilter / LocalEndpointAuthWebFilter
                                              │
                                              ▼
                                        ApiKeyService.authenticate()
                                              │  1) 短 TTL 本地缓存查行
                                              │  2) status / expires_at 校验
                                              │  3) IP 白名单校验
                                              │  4) 常量时间比对密钥摘要
                                              ▼
                                        ApiKeyPrincipal（含 admin 标记与角色）
```

**凭证方式**（二选一）：

| 方式 | 示例 |
| --- | --- |
| 自定义头 | `X-API-Key: elk_1a2b3c4d5e6f7788:9f8e...` |
| 标准头 | `Authorization: ApiKey elk_1a2b3c4d5e6f7788:9f8e...` |

**安全设计**：

| 项 | 做法 |
| --- | --- |
| 密钥存储 | 数据库只存 `sha256:<salt>:<hash>`，**明文密钥仅在创建响应中返回一次**；兼容历史明文行以便平滑迁移 |
| 密钥比对 | `MessageDigest.isEqual` 常量时间比较，抗时序侧信道 |
| 日志 | 从不打印密钥原文；创建时只记录不可逆指纹 |
| 停用 / 过期 | `status != 1`、`expires_at` 已过一律拒绝 |
| IP 白名单 | 支持精确 IP 与 `10.0.*` 前缀通配；**配置了白名单却拿不到来源 IP 时保守拒绝** |
| 权限 | `permissions` 含 `*` 或配置的 `admin-permissions`（默认 `*`）即视为具备管理权限 |
| 缓存一致性 | 认证结果短 TTL 缓存（默认 30s），**创建 / 停用 / 删除时主动失效**，变更近乎即时生效 |
| 调用统计 | `last_used_at` / `use_count` 仅在缓存未命中时更新，避免每请求写库 |

**管理接口**（位于 `/gateway/api-keys`，受管理权限保护）：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/gateway/api-keys` | 列表（**永不返回密钥本体**） |
| POST | `/gateway/api-keys` | 创建，响应中的 `apiKey` 仅此一次可见 |
| POST | `/gateway/api-keys/{keyId}/status` | 启用 / 停用（`{"enabled": true/false}`） |
| DELETE | `/gateway/api-keys/{keyId}` | 删除 |

**过滤链集成**：

- `LocalEndpointAuthWebFilter`（本地端点，`Order=-200`）：**API Key 优先**，其次 JWT / 会话。`/gateway/**`、`/admin/**` 要求管理权限，密钥无管理权限则 403；
- `AuthFilter`（网关路由，`Order=-100`）：API Key 优先，其次 JWT / 会话。带管理权限的 API Key 视为“权限由密钥自身声明”，不再做路径级角色校验；普通密钥仍走原有角色 / 服务权限校验。

### 3.3 集群配置分发闭环（P1-1）

**问题一**：路由配置以本地 `gateway-routes.json` 为主。多节点下，通过 API 在节点 A 修改路由后，节点 B 仍按旧配置转发 → 同一域名在不同节点行为不一致。

**问题二（V1.1 修复）**：初版实现只解决了「通知」，没有解决「内容」。广播消息里只有 `{origin, reason, ts}`，
节点 B 收到后执行「失效缓存 + 重建路由」，重建时读的仍是**节点 B 自己的本地文件**——除非所有节点
共享同一份文件系统，否则节点 A 的修改根本传不过去，「一处修改、全集群生效」实际并不成立。

**设计**：把「配置内容」下沉为**集群权威副本**，广播只负责通知版本变化。

```
【变更方】节点 A
  API 修改路由 → LocalRoutePersistence.saveRoutes()
                        │ 落盘成功
                        ▼
              发布 RouteConfigChangedEvent
                        │
                        ▼
     ConfigChangeBroadcaster.broadcast()
        ├─ 1. ClusterConfigStore.publish(配置快照) ──▶ Redis Hash（权威副本）
        └─ 2. PUBLISH {origin, reason, version}  ──▶ 频道 elr:gw:config:changed

【接收方】节点 B / C
  onMessage() → 忽略自身来源 → 版本号与本地一致则跳过
                        │
                        ▼
              ClusterConfigSynchronizer
                 ├─ ClusterConfigStore.fetch()                 按版本号拉取内容
                 ├─ LocalRoutePersistence.applyRemoteRoutes()  落盘（不触发广播）
                 ├─ DynamicRouteService.refreshRoutes()        重建路由
                 └─ AuthFilter.reloadWhitelist()               重载白名单

【兜底】ClusterConfigReconciler
  ├─ 启动时拉取一次（新节点不必等下一次变更）
  └─ 每 30s 比对版本号，落后则拉取（通知丢失不会永久不一致）
```

要点：

1. **单一发布点**：所有保存路径都经过 `LocalRoutePersistence.saveRoutes()`，因此只需在此处发布事件，无需改动 5 处调用方；
2. **通知里只放版本号、不放内容**：消息体保持轻量（Pub/Sub 不适合传大对象），且顺带解决「新节点启动拉取」——内容常驻权威副本，任何节点任何时候都能按版本号取到，不必寄希望于「恰好收到某次广播」；
3. **对账是必需的，不是锦上添花**：Pub/Sub 不保证投递，节点离线期间错过的通知若不靠对账补回，就会一直按旧配置转发。对账把不一致窗口从「无限长」压缩到一个对账周期，且正常情况下每次只做一次 `HGET`（只读版本号字段），代价极低；
4. **回环抑制（三重）**：
   - 消息携带来源节点标识，来源节点忽略自己的消息；
   - `applyRemoteRoutes()` 是独立写入路径，**不发布变更事件**；
   - 应用期间置 `ClusterConfigSynchronizer.isApplyingRemote()` 线程标记，挡住过程中可能产生的二次保存广播（例如本地配置文件为空时回写默认路由）；
5. **落盘失败不标记版本**：若 `applyRemoteRoutes()` 因文件不可写而失败，则**不更新版本标记**，让下次对账继续重试——否则配置没生效却标记为已同步，就再也不会重试了；
6. **失败不影响写入**：广播、副本发布、对账全部「尽力而为」，异常只记警告——配置已在本地落盘成功，不能因为 Redis 抖动影响写入结果；
7. **顺带修复**：`AuthFilter.reloadWhitelist()` 采用「整体重建 + 整体替换」，`whitelist` 改为 `volatile`，避免多线程下 `ArrayList` 并发读写。

> **部署含义**：`sync-mode=redis` 后，配置的**权威副本在 Redis**，各节点本地 `gateway-routes.json`
> 退化为「缓存 + 离线兜底」。Redis 完全不可用时会退回使用本地文件——保持可用，但不再跨节点同步。

### 3.4 elr-dns 分布式化（P1-2）

**问题**：域名、实例、健康状态全部在进程内存中，而配置 API 与解析请求会被 Nginx 轮询到任意节点——**在节点 A 注册的实例，节点 B 解析不到；节点 A 探得的健康状态，节点 B 继续把流量发给故障实例**。

**设计**：

```
DnsServiceImpl（业务语义：加权轮询 / 参数校验）
      │ 委托
      ▼
InstanceStore ──── InMemoryInstanceStore（默认，单机）
              └─── RedisInstanceStore（集群：域名/实例/健康状态共享）
```

Redis 键结构：

```
elr:dns:instances   Hash   id -> 实例 JSON
elr:dns:domains     Hash   domain -> ttl
elr:dns:instance:id String 全局实例 ID 计数器
```

关键点：

1. **实例 ID 由 Redis 统一递增分配**。若沿用各节点本地自增，多节点会生成重复 ID，导致健康状态更新串到别的实例上——这正是历史实现「把 instanceId 当下标用」的隐患在集群下的放大版；
2. **动态权重保持节点本地**。平滑加权轮询的 `currentWeight` 属于「节点本地轮询节奏」，写入共享存储会让节点间互相干扰，因此仅保留在 `DnsServiceImpl` 的内存中；实例被判为不健康时同步清空其动态权重，避免恢复后因累计负权重被长期冷落；
3. **并发安全**：内存实现用 `ConcurrentHashMap`（键为稳定 ID），遍历天然安全，不会出现 `ConcurrentModificationException`；
4. **封装收敛**：`ServiceInstanceRecord`（存储事实）与 `ServiceInstanceInfo`（对外视图）分离，替换存储实现不牵动 API 契约。

---

## 四、配置开关总表

### elr-gateway

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `gateway.session.store-mode` | `memory` | `memory` 单机 / `redis` 集群共享会话 |
| `gateway.session.key-prefix` | `elr:gw:session:` | Redis 键前缀 |
| `gateway.cluster.sync-mode` | `memory` | `memory` 不广播 / `redis` 集群同步 |
| `gateway.cluster.config-channel` | `elr:gw:config:changed` | 广播频道（**只传版本号，不传内容**） |
| `gateway.cluster.config-key` | `elr:gw:cluster:config` | 权威配置副本的 Redis Hash（version / payload / timestamp） |
| `gateway.cluster.reconcile-interval-ms` | `30000` | 对账间隔；启动拉取 + 定时比对版本号，兜住丢消息 |
| `gateway.security.api-key-auth.enabled` | `true` | 是否启用 API Key 认证 |
| `gateway.security.api-key-auth.admin-permissions` | `*` | 视为管理权限的权限标识 |
| `gateway.security.api-key-auth.admin-role` | `API_ADMIN` | 管理级密钥映射角色 |
| `gateway.security.api-key-auth.client-role` | `API_CLIENT` | 普通密钥映射角色 |
| `gateway.security.api-key-auth.cache-seconds` | `30` | 认证结果缓存秒数，`0` 关闭 |
| `gateway.security.local-endpoint-auth.enabled` | `true` | 本地端点鉴权（**生产严禁关闭**） |
| `spring.data.redis.*` | `127.0.0.1:6379` | 仅上述 redis 模式启用时才建立连接 |

### elr-dns

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `elr.dns.store-mode` | `memory` | `memory` 单机 / `redis` 集群共享 |
| `elr.dns.store.key-prefix` | `elr:dns:` | Redis 键前缀 |
| `spring.data.redis.*` | `127.0.0.1:6379` | 仅 `store-mode=redis` 时使用 |

---

## 五、单机 → 集群启用步骤

**当前（无 Redis）**：全部保持默认，两个服务行为与改造前一致，零外部依赖可运行。

**Redis 就绪后**：

1. 为两个服务配置 Redis 连接（或设置环境变量 `REDIS_HOST` / `REDIS_PORT` / `REDIS_PASSWORD`）；
2. `elr-gateway` 设置：
   ```yaml
   gateway:
     session:
       store-mode: redis     # 会话跨节点共享，消除随机 401
     cluster:
       sync-mode: redis      # 路由变更秒级分发
   ```
3. `elr-dns` 设置：
   ```yaml
   elr:
     dns:
       store-mode: redis     # 域名/实例/健康状态跨节点共享
   ```
4. 给集群内调用方发放 API Key：
   ```bash
   curl -X POST http://<gateway>/gateway/api-keys \
        -H "Authorization: Bearer <管理员Token>" \
        -H "Content-Type: application/json" \
        -d '{"keyName":"ci-deploy","serviceName":"elr-gateway","permissions":"ROUTE_ADMIN"}'
   # 响应中的 data.apiKey 即为 <keyId>:<keySecret>，仅此一次可见
   ```
5. 配置 API 改用 API Key 调用：
   ```bash
   curl -X POST http://<gateway>/gateway/routes \
        -H "X-API-Key: <keyId>:<keySecret>" \
        -H "Content-Type: application/json" -d '{...}'
   ```

---

## 六、验证结果

| 模块 | 命令 | 结果 |
| --- | --- | --- |
| `elr-dns` | `mvn -o -q -DskipTests compile` | ✅ exit 0 |
| `elr-gateway` | `mvn -o -q -DskipTests compile` | ✅ exit 0 |

编译期修复的两个问题：

1. `elr-dns` 未引入 Lombok —— 新增代码改用原生 SLF4J `Logger`，不额外增加依赖；
2. `Cursor.close()` 在当前 Spring Data Redis 版本不声明 `IOException` —— 改为捕获通用异常。

---

## 七、回归自测清单

**API Key**

- [ ] 不带任何凭证请求 `/gateway/api-keys` → `401`
- [ ] 用非管理权限的 API Key 请求 `/gateway/**` → `403`
- [ ] 用管理权限 API Key 请求 `/gateway/routes` → 成功
- [ ] 创建密钥后**立即**使用 → 成功（验证缓存失效逻辑）
- [ ] 停用密钥后**立即**使用 → `401`（验证缓存失效逻辑）
- [ ] 配置了 `ipWhitelist` 且来源不在白名单 → `401`
- [ ] 列表接口响应中不含密钥本体；日志中无密钥原文

**会话无状态化**

- [ ] `store-mode=memory`：行为与改造前一致
- [ ] `store-mode=redis`：在节点 A 登录，携带同一令牌请求节点 B → 成功（不再 401）
- [ ] 会话到期后，Redis 中 `token:` 与 `user:` 键均被清理

**集群配置分发**

- [ ] `sync-mode=memory`：单节点功能正常
- [ ] `sync-mode=redis`：在节点 A 修改路由 → 节点 B 在秒级内生效
- [ ] 观察日志：来源节点不重复刷新；无广播回环刷屏

**DNS 分布式**

- [ ] `store-mode=memory`：解析、注册、健康检查行为与改造前一致
- [ ] `store-mode=redis`：在节点 A 注册实例 → 节点 B 立即能解析到
- [ ] 节点 A 探得实例不健康 → 全集群都不再解析到该 IP
- [ ] 多节点并发注册 → 实例 ID 无重复

---

## 八、风险与限制

1. **Redis 可用性即配置面可用性**：开启 `redis` 模式后，Redis 故障会影响会话校验与配置分发。建议生产使用 Redis 集群 / 主从 + 哨兵，并对 `RedisSessionStore` 增加降级策略（后续可加）。
2. **DNS 解析读路径**：`RedisInstanceStore.listAll()` 为全量读取后过滤，实例规模大时应改为「按域名建索引 Hash」或加本地短 TTL 缓存。
3. **`RedisInstanceStore.updateHealth` 为读改写**，非原子操作。健康检查是唯一的健康状态写入方，冲突概率低；若后续多方写入，应改为 Lua 脚本或 Hash 字段级原子更新。
4. **API Key 明文兼容分支**：为兼容历史明文行保留了明文比对逻辑，待存量数据迁移完毕后应移除该分支。
5. **配置分发为「最终一致」（V1.1 已加固）**：Pub/Sub 不保证投递，节点短暂离线会错过消息。
   现已通过「权威副本 + 版本号 + 启动拉取 + 周期对账」兜底，把不一致窗口从「无限长」压缩到
   一个对账周期（默认 30s）。**残留限制**：对账是周期性而非实时，极端情况下最长仍有一个
   周期的延迟；若需要更强的实时性，可调小 `reconcile-interval-ms`。
6. **权威副本无 TTL、依赖 Redis 高可用**：`elr:gw:cluster:config` 刻意不设过期（配置必须长期存在）。
   若 Redis 数据被清空或整体不可用，各节点会退回各自的本地文件，此时以「最后修改的那份」为准，
   可能出现节点间差异，需人工确认后**再改一次配置**以重新对齐。
6. **`gateway.cluster.sync-mode` 与 `Nacos` 的关系**：当前 Nacos 配置中心仍显式禁用。若后续启用 Nacos，可将其作为另一种 `ConfigChangeBroadcaster` 实现接入，接口无需改动。

---

*文档完*
