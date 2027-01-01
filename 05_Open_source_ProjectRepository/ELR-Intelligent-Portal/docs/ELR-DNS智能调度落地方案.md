# ELR-DNS 智能调度落地方案

> 文档性质：硅基交付文档（详细设计）>   
> 对应缺口：价值评估报告 §4.1 / §6.2 —— 第一关"GeoIP 就近解析完全未落地，'智能解析'名不符实">   
> 归属项目：ELR 智能门护系统 · 第一关（`elr-dns`）>   
> 版本 / 日期：V1.0 / 2026-09-12

---

## 一、问题定义（现状实测）

### 1.1 事实核对

| 事实                        | 证据                                                                                                                                                                                                                                              |
| ------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `clientIp` 被接收后**完全丢弃**   | `DnsController.java:34-36` 读 `X-Forwarded-For` → `resolveDomain(domain, clientIp)`；`DnsServiceImpl.java:54` 方法体内**从未引用 `clientIp`**                                                                                                             |
| `region` 字段存在但**不参与任何计算** | `ServiceInstanceRecord.java:24`、`ServiceInstanceInfo.java:21`；`DnsServiceImpl` 全文无 region 比较逻辑                                                                                                                                                  |
| GeoIP 配置项**无代码引用**        | `application.yml:53-55`（`elr.dns.geoip.enabled` / `database-path`），全模块无 `geoip` 相关类                                                                                                                                                             |
| 缓存配置项**无代码引用**            | `application.yml:45-47`（`elr.dns.cache.enabled/ttl`），全模块无缓存类                                                                                                                                                                                    |
| **实例重复累积缺陷**              | `addServiceInstance` 每次 `nextInstanceId()` 新建记录（`DnsServiceImpl.java:148-156`）；而 `elr-nginx` 的 `DnsRegistrar` **每 `interval-ms`（默认 30s）都 POST 一次 `/api/dns/instances`** → 每条记录 ID 不同，`InMemoryInstanceStore` 按 ID 存（`:59`）→ **实例数随时间线性增长，永不合并** |
| 实例无生命周期                   | 无更新、无删除、无心跳时间戳、无过期摘除                                                                                                                                                                                                                            |
| 写接口鉴权已就位                  | `DnsAdminAuthFilter.java` —— 新增 CRUD 接口会自动受保护，无需改鉴权                                                                                                                                                                                             |

### 1.2 结论

> 当前第一关是 **"加权轮询 DNS"**，不是 **"智能解析"**。>   
> 而且由于 1.1 最后一条，**它还会随时间自我劣化**：实例表不断膨胀，`listByDomain` 变慢，同一个 Nginx 节点被注册成几十上百条重复记录，SWRR 把它们当成不同实例各自派发 → **权重语义被彻底破坏**。

因此本方案有两个层次的目标：**先让它正确，再让它智能。**

---

## 二、目标与验收标准

### 2.1 功能目标

| #  | 目标                                             | 验收方式                                       |
| -- | ---------------------------------------------- | ------------------------------------------ |
| F1 | 同一 `(domain, ip, port)` 重复注册**幂等**，ID 稳定不增长    | 连续心跳 100 次后 `GET /api/dns/instances` 条目数不变 |
| F2 | 实例具备生命周期：注册 / 刷新 / 更新 / 摘除 / 恢复 / 自动过期         | 接口联调 + 单测                                  |
| F3 | 按客户端 IP 解析出地域，**同地域优先**，逐级降级到全局                | 单测覆盖 L1/L2/L3 命中                           |
| F4 | 地域解析失败、内网 IP、未知 region 时**行为与现状完全一致**（全局 SWRR） | 回归测试                                       |
| F5 | 新增可观测指标：分层命中数、地域解析命中率、实例数                      | `/actuator/metrics`                        |
| F6 | 调度策略可插拔，为"最小延迟"预留扩展点                           | 接口 + 实现类分离                                 |

### 2.2 性能目标（待压测核定）

| 指标                           | 目标                            |
| ---------------------------- | ----------------------------- |
| `GET /api/dns/resolve` 单节点吞吐 | ≥ 15,000 QPS（8C16G，memory 模式） |
| P99                          | < 5 ms（不含网络）                  |
| 地域解析单次开销                     | < 50 μs（内存前缀表二分查找）            |
| 内存增量                         | < 30 MB（前缀表 + 缓存 + 实例快照）      |

### 2.3 兼容目标（硬约束）

1. **`elr-nginx` 代码零改动** —— `POST /api/dns/instances` 的请求体与响应体保持不变，仅把语义从"新增"改为"upsert"。
2. `GET /api/dns/resolve` 响应结构不变（`domain` / `ip` / `client_ip`），仅追加可选字段 `region`、`tier`（向后兼容）。
3. `store-mode=memory` 时**零外部依赖**可运行，继续保持现状。

---

## 三、总体设计

### 3.1 分层调度模型

核心思想：**先按地域缩小候选集，再在候选集内做平滑加权轮询。** 三层逐级降级，任何一层命中即停止。

```
                     clientIp
                        │
                        ▼
              ┌─────────────────────┐
              │  RegionResolver     │  ① IP → region（带缓存）
              │  (GeoLocation SPI)  │     失败/内网/未知 → null
              └──────────┬──────────┘
                         │ clientRegion
                         ▼
  全部健康实例 ──► ┌─────────────────────────────┐
                   │  TieredCandidateSelector    │
                   │                             │
                   │  L1 同 region     ──非空──► │──┐
                   │   ↓ 空                      │  │
                   │  L2 同 area 大区   ──非空──► │──┤
                   │   ↓ 空                      │  │
                   │  L3 全部健康实例（兜底）      │──┤
                   └─────────────────────────────┘  │
                                                    ▼
                                    ┌──────────────────────────┐
                                    │ WeightedRoundRobinSelector│  ② 层内 SWRR
                                    │  （现有算法，原样迁移）    │
                                    └────────────┬─────────────┘
                                                 ▼
                                          选中实例 IP
```

**关键设计判断 1**：地域只做**候选集筛选**，不做权重加权。  
理由：若把地域亲和做成"地域系数 × 权重"，会产生"跨地域实例权重被压到极低但永不为零"的长尾流量，且权重调优变成二维难题。用"分层硬降级"语义清晰、可解释、可单测。

**关键设计判断 2**：L2 大区映射用**静态行政区划表**，不做智能计算。  
理由：省级→大区是稳定常识（华东 = 沪苏浙皖闽赣鲁），一次性固化即可，避免引入"地域聚类"这类不可解释逻辑。

### 3.2 组件清单（新增 / 修改）

| 类型 | 类                                | 位置                    | 职责                                                  |
| -- | -------------------------------- | --------------------- | --------------------------------------------------- |
| 新增 | `GeoLocation`                    | `service/geo/`        | record：`country` / `region` / `city` / `source`     |
| 新增 | `GeoLocationResolver`            | `service/geo/`        | SPI 接口：`GeoLocation lookup(String ip)`              |
| 新增 | `PrefixTableGeoLocationResolver` | `service/geo/`        | **默认实现**：纯前缀表 + 二分查找，零依赖                            |
| 新增 | `MaxMindGeoLocationResolver`     | `service/geo/`        | 可选实现：`@ConditionalOnClass`，mmdb 存在时启用               |
| 新增 | `NoopGeoLocationResolver`        | `service/geo/`        | `elr.dns.geoip.enabled=false` 时装配                   |
| 新增 | `RegionMapping`                  | `service/geo/`        | region → area 静态映射 + 校验                             |
| 新增 | `RegionLookupCache`              | `service/cache/`      | IP → region 的 LRU + TTL 缓存                          |
| 新增 | `InstanceSnapshotCache`          | `service/cache/`      | domain → 实例列表短 TTL 缓存（仅非 memory 模式）                 |
| 新增 | `TieredCandidateSelector`        | `service/scheduling/` | 三层降级选层，返回 `(tier, candidates)`                      |
| 新增 | `SchedulingStrategy`             | `service/scheduling/` | 策略 SPI（预留最小延迟）                                      |
| 新增 | `WeightedRoundRobinStrategy`     | `service/scheduling/` | 现有 SWRR 算法**原样迁移**（含 `balanceLock`）                 |
| 新增 | `GeoAwareSchedulingStrategy`     | `service/scheduling/` | 分层 + 委托 SWRR（默认）                                    |
| 新增 | `ResolveOutcome`                 | `service/scheduling/` | 解析结果：ip / tier / clientRegion / 耗时                  |
| 修改 | `DnsServiceImpl`                 | `service/`            | `resolveDomain` 接入调度链；`addServiceInstance` 改 upsert |
| 修改 | `ServiceInstanceRecord`          | `service/store/`      | 增加 `lastSeenEpochMs` 字段                             |
| 修改 | `InstanceStore`                  | `service/store/`      | 增加 `findInstance` / `deleteInstance` / `evictStale` |
| 修改 | 三个 Store 实现                      | `service/store/`      | 同步实现新方法（含 Redis 侧索引键）                               |
| 修改 | `HealthCheckService`             | `service/`            | 每轮顺带执行过期摘除                                          |
| 修改 | `DnsController`                  | `controller/`         | 新增 CRUD 接口；`resolve` 追加 `region`/`tier`             |
| 修改 | `DnsServiceImpl` 统计埋点            | `service/`            | Micrometer Counter                                  |

---

## 四、技术选型：GeoIP 数据源

### 4.1 硬约束（实测）

| 约束          | 事实                                                                                         |
| ----------- | ------------------------------------------------------------------------------------------ |
| 本地 Maven 仓库 | `C:/Users/Administrator/.m2/repository/com/` 下**不存在 `maxmind` 目录**（已实测搜索 `*geoip*` → 0 命中） |
| 现有依赖        | `elr-dns/pom.xml` 仅 web / redis / actuator / test，**无任何 IP 库**                             |
| 项目风格        | 明确偏好"零新增依赖 + 可插拔装配"（见 `InstanceStoreConfig`）                                               |

> **结论：方案不能依赖 MaxMind 库。** 若强行引入 `com.maxmind.geoip2`，在当前离线/受限网络环境下 `mvn package` 会直接失败。

### 4.2 方案对比

| 方案                       | 新增依赖                    | 离线可用                 | 精度  | 数据体积           | 单次开销      | 结论                        |
| ------------------------ | ----------------------- | -------------------- | --- | -------------- | --------- | ------------------------- |
| **A. 自研前缀表**             | **0**                   | ✅                    | 省级  | 可控（几十 KB~几 MB） | ~1 μs（二分） | ✅ **默认**                  |
| B. MaxMind GeoLite2 mmdb | `geoip2` + `maxmind-db` | ❌（需下载依赖+库文件+license） | 城市级 | ~60 MB         | ~10 μs    | ⚠️ **可选增强**               |
| C. 第三方 IP 定位 HTTP API    | 0                       | ❌（需外网）               | 城市级 | 0              | 10~100 ms | ❌ 否决（延迟不可接受，且解析路径引入外网强依赖） |
| D. 纯真 `qqwry.dat`        | 0（自写解析器）                | ✅                    | 省级  | ~10 MB         | ~2 μs     | ⚠️ 可行，但二进制格式解析自研成本高、易错    |

**选型结论**：**A 为默认，B 为可选**。通过 `GeoLocationResolver` SPI 隔离，两种实现可热切换（改配置即可），且**都不改业务代码**。

### 4.3 方案 A 的数据来源

前缀表文件 `data/geo/region-prefix.csv`，格式：

```csv
# 起始IP,结束IP,region,area     —— 或等价的 CIDR 形式
1.0.1.0,1.0.3.255,CN-FJ,CN-EAST
1.0.8.0,1.0.15.255,CN-GD,CN-SOUTH
...
8.8.8.0,8.8.8.255,US-CA,US-WEST
```

数据可由任一公开 IP 归属库（纯真 / ip2region / 公开 CIDR 列表）**离线导出为 CSV**，一次性生成后随代码入库。若暂无完整数据，**先只录入自有节点所在省份的网段即可**——未命中的 IP 自动降级为"未知 region"，行为等同现状，**不会出错**。

> 这是本方案最重要的工程性质：**数据缺失时功能降级为现有行为，而不是报错**。因此可以"今天先上线空表，明天再补数据"。

---

## 五、详细设计

### 5.1 GeoLocationResolver（SPI）

```java
package com.elr.dns.service.geo;

public interface GeoLocationResolver {
    /** 解析 IP 归属地；无法解析返回 null（调用方降级为全局调度）。 */
    GeoLocation lookup(String ipAddress);

    /** 实现标识：prefix-table / maxmind / noop，用于日志与指标。 */
    String mode();
}

public record GeoLocation(String region, String area, String source) {
    public boolean usable() { return region != null && !region.isBlank(); }
}
```

装配（`GeoLocationConfig`，沿用项目既有风格）：

```java
@Bean
@ConditionalOnProperty(name = "elr.dns.geoip.enabled", havingValue = "false")
public GeoLocationResolver noopGeoLocationResolver() { return GeoLocationResolver.noop(); }

@Bean
@ConditionalOnProperty(name = "elr.dns.geoip.enabled", havingValue = "true", matchIfMissing = true)
@ConditionalOnProperty(name = "elr.dns.geoip.provider", havingValue = "prefix-table", matchIfMissing = true)
public GeoLocationResolver prefixTableGeoLocationResolver(ElrDnsProperties props) { ... }

@Bean
@ConditionalOnProperty(name = "elr.dns.geoip.provider", havingValue = "maxmind")
@ConditionalOnClass(name = "com.maxmind.geoip2.DatabaseReader")
public GeoLocationResolver maxmindGeoLocationResolver(ElrDnsProperties props) { ... }
```

### 5.2 前缀表实现（性能核心）

**数据结构**：把区间表转成两个等长 `int[]`（IPv4 起止地址转 `long`），按起始地址排序，查找用**二分**。

```java
final class PrefixTableGeoLocationResolver implements GeoLocationResolver {

    private final long[] start;      // 升序
    private final long[] end;        // 与 start 同下标
    private final String[] region;
    private final String[] area;

    @Override
    public GeoLocation lookup(String ip) {
        long v = toIpv4Long(ip);           // 非法/IPv6 → -1
        if (v < 0) return null;             // 降级：全局调度
        if (isPrivate(v)) return null;      // 内网/回环 → 无地域语义，直接降级

        int idx = lowerBound(v);            // 第一个 start[i] > v 的位置
        int i = idx - 1;
        if (i >= 0 && v <= end[i]) {
            return new GeoLocation(region[i], area[i], "prefix-table");
        }
        return null;
    }
}
```

| 设计点   | 说明                                                       |
| ----- | -------------------------------------------------------- |
| 内存    | 10 万条区间 ≈ `10万 × (8+8+8+8) B` ≈ 3.2 MB，可忽略               |
| 复杂度   | O(log n)，实测目标 < 1 μs                                     |
| 热更新   | 监听文件 `lastModified`，变更时**整体替换引用**（`volatile` 引用切换，读路径无锁） |
| IPv6  | 一律返回 `null`（降级为全局），不做前缀表；如后续需要，按同一思路加 128 位区间表           |
| 内网/回环 | 显式返回 `null`——**内网客户端没有"就近"语义**，强行匹配会误判                   |
| 异常    | 任何异常兜住并返回 `null`，**解析路径绝不允许因 GeoIP 失败而 5xx**             |

### 5.3 Region 命名与大区映射

| 项            | 规范                                                            |
| ------------ | ------------------------------------------------------------- |
| region 格式    | `<国家>-<省/州>`，如 `CN-FJ`、`CN-GD`、`US-CA`；不支持细分到市（无必要）           |
| area 格式      | `<国家>-<大区>`，如 `CN-EAST`、`CN-SOUTH`                            |
| 实例 region    | `elr-nginx` 的 `register.region` 填同规范值；**空值保持现状（→ `default`）** |
| `default` 语义 | 视为"未指定地域"，**不参与 L1/L2 匹配**，仅在 L3 兜底中参与                        |

`CN` 大区映射（静态表，`RegionMapping`）：

| area              | 包含省级 code                  |
| ----------------- | -------------------------- |
| `CN-EAST` 华东      | SH, JS, ZJ, AH, FJ, JX, SD |
| `CN-NORTH` 华北     | BJ, TJ, HE, SX, NM         |
| `CN-SOUTH` 华南     | GD, GX, HI                 |
| `CN-CENTRAL` 华中   | HA, HB, HN                 |
| `CN-SOUTHWEST` 西南 | CQ, SC, GZ, YN, XZ         |
| `CN-NORTHWEST` 西北 | SN, GS, QH, NX, XJ         |
| `CN-NORTHEAST` 东北 | LN, JL, HL                 |
| `CN-HMT` 港澳台      | HK, MO, TW                 |

> **重要前置**：L1/L2 要真正生效，必须给每个 `elr-nginx` 节点配置正确的 `register.region`（当前默认空 → `default`）。>   
> 若未配置，全部实例 region 都是 `default` → L1/L2 永不命中 → **自动退化为全局 SWRR，即现状行为**。这是安全的设计，但"就近"也就无从谈起。


### 5.4 分层选层算法

```java
record TierSelection(int tier, List<ServiceInstanceRecord> candidates) {}

final class TieredCandidateSelector {

    TierSelection select(List<ServiceInstanceRecord> healthy, String clientRegion, String clientArea) {
        // L1：同 region
        if (clientRegion != null) {
            List<ServiceInstanceRecord> l1 = filterByRegion(healthy, clientRegion);
            if (!l1.isEmpty()) return new TierSelection(1, l1);

            // L2：同 area
            if (clientArea != null) {
                List<ServiceInstanceRecord> l2 = healthy.stream()
                        .filter(r -> clientArea.equals(RegionMapping.areaOf(r.region())))
                        .toList();
                if (!l2.isEmpty()) return new TierSelection(2, l2);
            }
        }
        // L3：全局兜底
        return new TierSelection(3, healthy);
    }
}
```

**边界情形处理表**（逐条给单测）：

| 输入                               | 期望行为              | 层       |
| -------------------------------- | ----------------- | ------- |
| `clientIp` 为内网 `10.x`            | 跳过地域，全局 SWRR      | L3      |
| `clientIp` 为 `127.0.0.1`（默认值）    | 跳过地域，全局 SWRR      | L3      |
| `clientIp` 非法/为空                 | 跳过地域，全局 SWRR      | L3      |
| IP 未在前缀表中                        | 跳过地域，全局 SWRR      | L3      |
| 命中 region，但同 region 无健康实例        | 尝试同 area          | L2 或 L3 |
| 命中 region，同 region 有实例但**全部不健康** | 尝试同 area          | L2 或 L3 |
| 全部实例 region=`default`            | 全局 SWRR（**现状行为**） | L3      |
| `geoip.enabled=false`            | 全局 SWRR           | L3      |
| 无任何健康实例                          | 返回 `FALLBACK_IP`  | —       |

### 5.5 缓存设计（含一处语义修正）

**关键设计判断 3：绝不缓存最终解析出的 IP。**

`application.yml:45-47` 现有 `elr.dns.cache.ttl: 3600`，若按字面理解为"缓存域名→IP 结果 3600 秒"，会造成两个严重后果：

1. **SWRR 失效** —— 3600 秒内所有客户端拿到同一个 IP，负载均衡完全丧失；
2. **故障摘除失效** —— 实例挂掉后，最长 1 小时内仍可能下发死 IP。

因此把缓存拆成两类，并把 `cache.ttl` 的语义**显式修正**：

| 缓存                      | 键          | 值                             | 建议 TTL  | 说明                                     |
| ----------------------- | ---------- | ----------------------------- | ------- | -------------------------------------- |
| `RegionLookupCache`     | `clientIp` | `region`/`area`（含 null 负缓存）   | 3600 s  | 同 IP 地域稳定，可长缓存                         |
| `InstanceSnapshotCache` | `domain`   | `List<ServiceInstanceRecord>` | **1 s** | 仅在 `store-mode != memory` 时启用，降低远端存储调用 |
| ~~最终 IP 缓存~~            | —          | —                             | **禁止**  | 会破坏 SWRR 与故障摘除                         |

配置项修正（`application.yml`）：

```yaml
elr:
  dns:
    cache:
      enabled: true
      # 【语义修正】原 ttl:3600 → 拆分为两个明确语义的 TTL
      # 注意：不存在"解析结果缓存"，最终 IP 永不缓存（否则破坏 SWRR 与故障摘除）
      region-ttl-seconds: 3600      # IP → 地域
      snapshot-ttl-seconds: 1       # 域名 → 实例快照（非 memory 模式）
      region-max-entries: 100000    # LRU 上限，防海量 IP 打爆内存
      snapshot-max-domains: 1000
```

`RegionLookupCache` 实现：`ConcurrentHashMap` + 近似 LRU（超限时按插入序批量淘汰 10%，避免高频写锁）+ 惰性 TTL。**不引入 Caffeine**（本地仓库无该依赖，见 `自研Redis替代品成本评估` 附录）。

### 5.6 幂等注册与心跳（修复 1.1 实例膨胀缺陷）

**目标：`elr-nginx` 零改动即可修复。**

改动点：`DnsServiceImpl.addServiceInstance` 从"总是新建"改为"**存在则更新，不存在则新建**"。

```java
@Override
public void addServiceInstance(String domainName, String ip, int port, int weight, String region) {
    // ... 参数校验不变 ...

    String normalizedRegion = normalize(region);
    String effectiveRegion = normalizedRegion == null ? DEFAULT_REGION : normalizedRegion;
    long now = System.currentTimeMillis();

    instanceStore.findInstance(normalizedDomain, normalizedIp, port).ifPresentOrElse(
        existing -> {
            // 幂等刷新：保留 id 与 healthy（健康状态由健康检查线程负责，心跳不得重置为 true）
            instanceStore.saveInstance(new ServiceInstanceRecord(
                    existing.id(), existing.domainName(), existing.ipAddress(), existing.port(),
                    Math.max(weight, DEFAULT_WEIGHT), effectiveRegion,
                    existing.healthy(), now));
        },
        () -> instanceStore.saveInstance(new ServiceInstanceRecord(
                instanceStore.nextInstanceId(), normalizedDomain, normalizedIp, port,
                Math.max(weight, DEFAULT_WEIGHT), effectiveRegion, true, now)));
}
```

| 设计点                        | 理由                                                     |
| -------------------------- | ------------------------------------------------------ |
| 幂等键 = `(domain, ip, port)` | 一个节点在一个域名下只应有一条记录；换端口视为不同实例                            |
| 心跳**不重置** `healthy`        | 否则坏事：实例刚被探活判死，一个心跳就把它"复活"，健康检查形同虚设。**健康状态只能由健康检查线程改写** |
| 刷新 `lastSeenEpochMs`       | 过期摘除的依据                                                |
| 权重/地域**允许心跳更新**            | 支持不重启节点即调整权重（改 `register.weight` 后下一轮生效）               |

### 5.7 实例生命周期与过期摘除

| 状态       | 触发                                               |
| -------- | ------------------------------------------------ |
| 注册       | 首次 `POST /api/dns/instances` → 新建                |
| 刷新       | 后续同 `(domain,ip,port)` 的 POST → 更新 `lastSeen`    |
| 摘除       | 健康检查连续失败（现有机制）→ `healthy=false`                  |
| 恢复       | 健康检查成功 → `healthy=true`                          |
| 手动摘除     | `DELETE /api/dns/instances/{id}`                 |
| **过期摘除** | `now - lastSeen > instance-ttl` → 直接删除记录（幽灵实例清理） |

```yaml
elr:
  dns:
    instance:
      # 心跳有效期：应 ≥ 3 × elr-nginx 的 register.interval-ms（默认 30s）
      ttl-seconds: 120
```

`HealthCheckService.performHealthChecks()` 末尾追加：

```java
int evicted = dnsService.evictStaleInstances(instanceTtlSeconds);
if (evicted > 0) { log.info("清理过期实例: {} 个", evicted); }
```

> **为什么必须有这一条**：`elr-nginx` 节点被下线/缩容后，如果只靠健康检查摘除，那条记录会**永久留在实例表里**（`healthy=false` 但永不删除），实例表只增不减。加上过期摘除，缩容才真正生效。

### 5.8 API 契约（新增接口）

全部为写操作 → **自动被现有 `DnsAdminAuthFilter` 保护**（`WRITE_METHODS` 已含 PUT/DELETE），无需改动鉴权。

| 方法       | 路径                               | 请求体                  | 响应                                      | 说明                            |
| -------- | -------------------------------- | -------------------- | --------------------------------------- | ----------------------------- |
| `GET`    | `/api/dns/resolve`               | —                    | `{domain, ip, client_ip, region, tier}` | 追加 `region`/`tier`（兼容）        |
| `GET`    | `/api/dns/instances`             | —                    | `{instances:[...]}`                     | **新增**，暴露现有 `listInstances()` |
| `GET`    | `/api/dns/stats`                 | —                    | 见 5.9                                   | **新增**                        |
| `PUT`    | `/api/dns/domains/{name}`        | `{ttl}`              | `{message}`                             | **新增**                        |
| `DELETE` | `/api/dns/domains/{name}`        | —                    | `{message, removed_instances}`          | **新增**，级联删实例                  |
| `PUT`    | `/api/dns/instances/{id}`        | `{weight?, region?}` | `{message}`                             | **新增**，热调权重/地域                |
| `DELETE` | `/api/dns/instances/{id}`        | —                    | `{message}`                             | **新增**，手动摘除（物理删除）             |
| `POST`   | `/api/dns/instances/{id}/enable` | —                    | `{message}`                             | **新增**，强制恢复健康                 |

`GET /api/dns/resolve` 响应示例：

```json
{
  "domain": "api.elr.com",
  "ip": "10.0.1.12",
  "client_ip": "112.5.20.33",
  "region": "CN-FJ",
  "tier": 1
}
```

### 5.9 可观测性

`management.endpoints.web.exposure.include` 由 `health` 改为 `health,metrics,info`（actuator 已在依赖中，Micrometer 随 actuator 引入，**零新增依赖**）。

| 指标                          | 类型      | 标签                                 | 用途                         |
| --------------------------- | ------- | ---------------------------------- | -------------------------- |
| `elr.dns.resolve.total`     | Counter | `tier`(1/2/3/4)、`store-mode`       | 分层命中分布 —— **验证"就近"是否真的生效** |
| `elr.dns.resolve.fallback`  | Counter | —                                  | 兜底 IP 下发次数（应为 0）           |
| `elr.dns.resolve.latency`   | Timer   | `tier`                             | 解析耗时分布                     |
| `elr.dns.geo.lookup`        | Counter | `result`(hit/miss/private/invalid) | 地域解析命中率 + 数据覆盖率            |
| `elr.dns.geo.cache`         | Gauge   | —                                  | 缓存条目数                      |
| `elr.dns.instances`         | Gauge   | `health`(up/down)                  | 实例规模与健康分布                  |
| `elr.dns.instances.evicted` | Counter | `reason`(stale/offline)            | 过期清理量                      |

`GET /api/dns/stats` 返回人可读快照（便于运维巡检，不必接 Prometheus）：

```json
{
  "store_mode": "memory",
  "geo_mode": "prefix-table",
  "geo_enabled": true,
  "domains": 3,
  "instances": { "total": 6, "healthy": 5 },
  "resolve": { "total": 1283421, "tier": {"1": 800, "2": 0, "3": 400, "4": 3} },
  "geo": { "hit": 1180, "miss": 20, "private": 3, "cache_entries": 902 },
  "scheduling": "geo-aware"
}
```

### 5.10 存储层扩展

`InstanceStore` 新增三个方法（`interface` 变更 → 三个实现必须同步）：

```java
/** 按业务幂等键查找实例。 */
Optional<ServiceInstanceRecord> findInstance(String domainName, String ipAddress, int port);

/** 物理删除实例。 */
boolean deleteInstance(long instanceId);

/** 物理删除域名下所有实例，返回删除数量。 */
int deleteInstancesByDomain(String domainName);

/** 清理 lastSeen 早于阈值（毫秒时间戳）的实例，返回清理数量。 */
int evictStale(long lastSeenBeforeEpochMs);
```

| 实现                      | 增量改造                                                                                       |    |                             |
| ----------------------- | ------------------------------------------------------------------------------------------ | -- | --------------------------- |
| `InMemoryInstanceStore` | 新增 `Map<String, Long> index`（\`domain                                                      | ip | port\` → id）维护幂等键；删除时同步清理索引 |
| `RedisInstanceStore`    | 需要额外的**幂等键索引 Hash**（`elr:dns:idx`）与域名索引 Set；`evictStale` 用 `HGETALL` 后本地过滤（数据量 < 10MB，可接受） |    |                             |
| `HttpInstanceStore`     | 走 `CoordinatorClient` 新增对应端点；`elr-coordinator` 侧同步实现                                       |    |                             |

```java
public record ServiceInstanceRecord(
        long id,
        String domainName,
        String ipAddress,
        int port,
        int weight,
        String region,
        boolean healthy,
        long lastSeenEpochMs) {          // ← 新增字段
    // 兼容旧调用：保留 7 参构造器，lastSeen 默认 0
}
```

> **兼容提示**：`RedisInstanceStore` 若用 JSON 序列化，新增字段对旧数据反序列化为 `0` → 会在首轮过期摘除时被清掉。上线前需确认：要么先清空 Redis 中的 `elr:dns:` 键，要么首轮把 `lastSeen==0` 视为"不过期"（推荐后者，更安全）。

---

## 六、正确性验证（单测清单）

因核心是算法，**单测是本方案的验收主战场**。建议新增 4 个测试类：

| 测试类                                  | 用例                                               | 断言                            |
| ------------------------------------ | ------------------------------------------------ | ----------------------------- |
| `WeightedRoundRobinStrategyTest`     | 权重 70/20/10，连续 10 次                              | 分配 7/2/1                      |
|                                      | 权重 1/1/1，连续 9 次                                  | 3/3/3 且无突发（连续同 IP ≤ 2）        |
|                                      | 实例摘除后恢复                                          | 动态权重已清空，无"冷落"                 |
| `PrefixTableGeoLocationResolverTest` | 命中区间（含边界 start/end）                              | region 正确                     |
|                                      | 区间空隙、逆序、重叠                                       | 返回 null 或首个匹配（不抛异常）           |
|                                      | `10.x` / `192.168.x` / `127.0.0.1`               | 返回 null                       |
|                                      | IPv6 / 非法字符串 / null                              | 返回 null                       |
|                                      | 10 万条区间查找 10 万次                                  | < 1 s（≈10 μs/次上限）             |
| `TieredCandidateSelectorTest`        | 覆盖 5.4 边界表全部 9 行                                 | 层号与候选集正确                      |
| `DnsServiceImplRegistrationTest`     | 同 `(domain,ip,port)` 注册 100 次                    | `listAll().size() == 1`，ID 不变 |
|                                      | 心跳发生在 `healthy=false` 之后                         | `healthy` 仍为 false（**不被复活**）  |
|                                      | 修改 weight 后心跳                                    | weight 已更新                    |
|                                      | `evictStale` 清掉超期实例                              | 数量正确，索引同步清理                   |
| `DnsTierIntegrationTest`             | `@SpringBootTest` + `MockMvc`，region 全 `default` | 响应 `tier == 3`（回归现状）          |
|                                      | 配置 2 个 FJ 实例 + 1 个 GD 实例，clientIp 属 FJ           | `tier == 1`，且 IP 落在 FJ 两台中    |

---

## 七、实施步骤（每步可独立验收）

| 步骤            | 内容                                                                            | 交付物         | 估算           |
| ------------- | ----------------------------------------------------------------------------- | ----------- | ------------ |
| **P0-1 修正确性** | 幂等 upsert + `lastSeen` + 过期摘除 + 存储层三实现 + 单测                                   | 实例不再膨胀      | 1 人日         |
| **P0-2 抽策略**  | SWRR 迁移为 `WeightedRoundRobinStrategy`（**行为不变**）+ 单测                           | 纯重构，零行为变更   | 0.5 人日       |
| **P0-3 接地域**  | `GeoLocationResolver` SPI + 前缀表 + 缓存 + 装配                                     | 地域解析可用（可空表） | 1 人日         |
| **P0-4 分层调度** | `TieredCandidateSelector` + `GeoAwareSchedulingStrategy` + 接入 `resolveDomain` | 分层生效 + 单测   | 1 人日         |
| **P1 运维面**    | CRUD 接口 + `/stats` + Micrometer 指标 + yml 语义修正                                 | 可运维         | 0.5~1 人日     |
| **P1 数据**     | 生成 `region-prefix.csv`；给各 `elr-nginx` 节点配 `register.region`                   | 就近真正生效      | 0.5 人日       |
| **合计**        |                                                                               |             | **约 4~5 人日** |

> 与价值评估报告 §7.2 的"3~~4 人日"基本一致，略高 0.5~~1 人日，差额来自"实例膨胀缺陷修复"这一项**原本未计入的必要前置**。

---

## 八、开关、兼容与回滚

| 开关                        | 取值            | 行为                         |
| ------------------------- | ------------- | -------------------------- |
| `elr.dns.scheduling.mode` | `weighted`    | 完全等于现状（纯 SWRR）             |
|                           | `geo`（**默认**） | 分层就近；数据为空时自动等价于 `weighted` |
| `elr.dns.geoip.enabled`   | `false`       | 不做地域解析，等价于 `weighted`      |
|                           | `true`（默认）    | 启用                         |

**回滚方案**：把 `elr.dns.scheduling.mode` 改回 `weighted` 并重启即可，**无需回滚代码**（所有新逻辑都在该分支之后）。

**灰度方案**：先在单节点开启 `geo`，观察 `elr.dns.resolve.total{tier}` 分布；确认 L1 命中率符合预期（如 FJ 客户端 → tier=1 占比 ≥ 90%）后再全量。


## 十、与三关协同的关系

| 联动点   | 说明                                                                                                      |
| ----- | ------------------------------------------------------------------------------------------------------- |
| 与第二关  | `elr-nginx` **零改动**；仅需在 yml 填 `register.region`。这让"水平扩展第二关"从"能注册"升级为"按地域注册"                             |
| 与第三关  | 无直接耦合。第一关只负责"把用户送到最近的第二关"，第三关的流量治理是独立问题                                                                 |
| 与协调服务 | `store-mode=http/redis` 的 `findInstance` / `evictStale` 需要 `elr-coordinator` 配套端点 —— 列为集群化前置，不与本次 P0 耦合 |

---

## 附录：文档变更记录

| 版本   | 日期         | 变更                                                                 |
| ---- | ---------- | ------------------------------------------------------------------ |
| V1.0 | 2026-09-12 | 首版：问题定义、GeoIP 选型（离线约束）、分层调度、幂等注册修复、缓存语义修正、CRUD 与指标、单测清单、4~5 人日实施计划 |
| V1.1 | 2026-09-12 | 追加「实施交付记录」：P0-1 ~ P1 全部落地，全量单测 78 项通过；记录实施中发现的 4 处真实缺陷及其修复         |

---

## 附录 B：实施交付记录（V1.1）

### B.1 落地范围与验收对照

| 目标        | 落地情况                                                   | 验收证据                                                                    |
| --------- | ------------------------------------------------------ | ----------------------------------------------------------------------- |
| F1 幂等注册   | `addServiceInstance` 按「域名+IP+端口」upsert，保留 id 与 healthy | `DnsServiceImplRegistrationTest`：连续注册 100 次仍为 1 条、ID 不变                 |
| F2 实例生命周期 | 注册 / 刷新 / 更新 / 摘除 / 恢复 / 过期摘除全链路                       | `DnsServiceImplRegistrationTest` + `InMemoryInstanceStoreTest`          |
| F3 分层就近   | `TieredCandidateSelector` L1/L2/L3 候选集硬降级              | `TieredCandidateSelectorTest`（9 例）+ `DnsTierIntegrationTest`（L1/L2 接口级） |
| F4 安全降级   | 内网 IP / 数据缺失 / 未声明 region 均退化为全局 SWRR                  | `DnsTierIntegrationTest`：`tier==3` 回归用例                                 |
| F5 可观测性   | `elr.dns.resolve.total{tier}` 等指标 + `/api/dns/stats`   | `DnsServiceImplRegistrationTest.shouldExposeStatsSnapshot`              |
| F6 可插拔策略  | `SchedulingStrategy` SPI（`weighted` / `geo`）           | `SchedulingConfig` 按配置装配                                                |

### B.2 实施中发现并修复的真实缺陷（超出原方案范围）

| # | 缺陷                                                                        | 后果                                                          | 修复                  |
| - | ------------------------------------------------------------------------- | ----------------------------------------------------------- | ------------------- |
| 1 | `application.yml` 中 `key-prefix: elr:dns:` 未加引号                           | YAML 解析报 `mapping values are not allowed here`，**应用完全无法启动** | 值改为 `"elr:dns:"`    |
| 2 | `GeoAwareSchedulingStrategy` 未把已解析的 `clientLocation` 回填 `SelectionResult` | 响应/指标中 `client_region` 恒为 `null`，就近调度退化为黑盒                  | 回填 `clientLocation` |
| 3 | `IpAddresses` 中链路本地段下界误写为 `0xA9FEA000`（169.254.160.0）                     | `169.254.x.x` 未被识别为特殊地址，可能被当作公网 IP 匹配地域                     | 修正为 `0xA9FE0000`    |
| 4 | 原单测 `evictStale` 阈值与「严格早于」语义自相矛盾                                          | 边界语义未被真实验证                                                  | 改为「恰好等于阈值必须保留」的边界用例 |

### B.3 验证结果

```
mvn -o test
Tests run: 78, Failures: 0, Errors: 0, Skipped: 0
BUILD SUCCESS
```

- 环境：JDK 21、离线仓库（零新增依赖）。
- 测试类 9 个：`DnsTierIntegrationTest`、`DnsServiceImplRegistrationTest`、`RegionLookupCacheTest`、    
  `IpAddressesTest`、`PrefixTableGeoLocationResolverTest`、`RegionMappingTest`、    
  `SmoothWeightedRoundRobinTest`、`TieredCandidateSelectorTest`、`InMemoryInstanceStoreTest`（含 `HttpInstanceStoreTest` 沿用）。

### B.4 上线前仍需人工完成（非代码项）

1. 生成并核对 `data/geo/region-prefix.csv` 真实数据（当前仓库内为空表，就近不会生效但行为安全）。
2. 为各 `elr-nginx` 节点配置 `register.region`，否则 L1/L2 永不命中。
3. 确认 `8082` 仅内网可达（防 `X-Forwarded-For` 伪造）。
4. 灰度：单节点 `geo` 起步，观察 `elr.dns.resolve.total{tier}` 的 L1 占比。

*方案完*
