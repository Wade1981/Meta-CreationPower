# 满溢科技企业介绍 · 智能网关介绍（基于 ELR-Project 核查）

| 项 | 内容 |
| --- | --- |
| 用途 | 企业介绍材料「04 产品与服务 / 01 基础设施：智能网关」页的文案与技术背书 |
| 核查对象 | `D:/CodeBuddyCode/ELR-Project`（文档 75 篇 + 源码约 196 个 `.java`） |
| 企业定位 | 满溢科技＝技术提供方：负责系统原型、基础功能开发、测试部署、智能中台、AI 诊断、智能体、应用体全功能开发及系统运维、数据迭代、规模化部署（来源：`ELR 智能门护/docs/ELR单店盈利测算&满溢科技合作模式设计.docx` 四阶段合作模式） |
| 生成日期 | 2026-12-07 |
| 证据标注 | 【实测】= 源码确认；【文档】= 项目文档；【规划】= 仅规划未落地 |

---

## 零、结论先行（请先看这三条）

1. **ELR-Project 是「软件 API 网关三关入口层」，不是图片中的工业边缘硬件网关。** 它是 Java 21 / Spring Boot 3.2.1 四模块（`elr-dns` / `elr-nginx` / `elr-gateway` / `elr-coordinator`）的服务器侧软件，无设备侧固件、无硬件 BOM、无 IoT 协议栈【实测】。图片左侧硬件照片在本仓库无对应产物。
2. **宣传页 8 条短语中，4 条需降级、3 条需删除、1 条可保留但需限定口径。** 真实成立的是：本地加密持久化、三层健康摘除、GeoIP 就近调度、规则型流量治理、自研无第三方二进制依赖、CLI/管理 API 运维体系。详见第四节对照表。
3. **建议介绍口径改为**：「自有、可治理、可演进的入口层软件网关体系」，而不是「边缘计算核心节点 + 毫秒级设备协同 + 自动交易」。若企业确有硬件网关产品线，应与 ELR 软件能力分页呈现，避免用本项目代码为硬件参数背书。

---

## 一、可直接使用的介绍文案（对齐原图版式）

> 版式说明：沿用原页「01 基础设施：智能网关」+ 2×2 能力卡片 + 左侧说明的结构，仅替换文案。每条均可追溯到源码。

### 主标题 / 副标题

**01 基础设施：智能网关（ELR 三关入口体系）**

> 把原本依赖第三方组件的关键入口路径，收编为自有、可定制、可端到端联动的技术资产。

### 左侧配图区说明（约 90 字）

> ELR 智能网关是平台公网入口的软件基础设施，由「智能解析 → 自研边缘接入 → API 网关」三关协同构成，为多端、多门店、多服务提供统一寻址、身份校验、流量治理与配置分发。三关关键路径均为自有代码，无外部二进制依赖；当前为服务器侧软件形态，性能目标待压测验证。

> 若保留硬件照片：建议图注改为「边缘硬件可由合作方提供，ELR 提供其上的入口层软件能力」，勿把硬件参数写成 ELR 已实现能力。

### 四个能力卡片（2×2）

| 序号 | 标题 | 说明文案 |
| --- | --- | --- |
| 01 | **本地可信存储** | 路由、密钥、管理员与会话等控制面数据本地加密落库，日志以指纹替代明文 |
| 02 | **高可用入口** | 三层健康摘除与恢复、故障宽限、离线配置周期对账，入口链路自主可控 |
| 03 | **就近智能调度** | 地域感知三层选路、平滑加权轮询与最少连接、令牌桶限流、静态缓存 ETag/304 |
| 04 | **标准协议接入** | HTTP/HTTPS/TLS1.2-1.3 与 WebSocket 统一接入，兼容 SQLite/MySQL/PostgreSQL/Redis 多种存储后端 |

### 卡片对应证据（可放技术附录页）

| 卡片 | 证据 |
| --- | --- |
| 01 | `elr-gateway/src/main/java/com/elr/gateway/persistence/DatabaseManager.java`、`SchemaManager.java`（SQLite 14 表）、`persistence/EncryptionUtils.java`（AES-256）、`utils/BCryptPasswordEncoder.java`、`utils/SensitiveDataMasker.java`（SHA-256 指纹脱敏）、`utils/LocalRoutePersistence.java`（本地加密路由文件）【实测】 |
| 02 | `service/HealthCheckService.java`、`service/LightweightServiceRegistry.java`（自注册/心跳/摘除）、`elr-nginx/src/main/java/com/elr/nginx/health/UpstreamHealthChecker.java`、`service/store/DegradingSessionStore.java`（FAIL_OPEN 宽限，需显式开启）、`service/cluster/ClusterConfigSynchronizer.java`（权威版本号 + 周期对账补偿）、`persistence/SyncService.java`（PENDING 待同步记录）【实测】 |
| 03 | `elr-dns/.../geo/PrefixTableGeoLocationResolver.java`（离线 GeoIP 前缀表）、`scheduling/GeoAwareSchedulingStrategy.java`、`TieredCandidateSelector.java`（L1 同地域→L2 同大区→L3 全局）、`SmoothWeightedRoundRobin.java`、`elr-nginx/.../limit/TokenBucketRateLimiter.java`、`cache/StaticCacheService.java`（ETag/304）【实测】 |
| 04 | `elr-nginx/.../proxy/EdgeProxyWebFilter.java`、`ws/WebSocketProxyHandler.java`、`conf/conf.d/tls/*.conf`、`elr-dns/.../DnsController.java`（REST JSON 解析）、`persistence/spi/PostgresConnectionProvider.java`、`service/store/RedisSessionStore.java`【实测】 |

### 一句话定位（可作页脚或口播）

> **不是一台转发设备，而是一套可被治理的入口体系。**（出自 `docs/ELR智能门护系统三关协同价值评估.md` §5）

---

## 二、三关架构（可画成示意图）

```
调用对象（小程序 / 门店端 / 多端）
   ↓ 域名解析
第一关  elr-dns     智能解析：离线 GeoIP 前缀表 · 三层就近选路 · 健康与负载感知
   ↓ 8082
第二关  elr-nginx   自研边缘接入：TLS 终止 · 真实 IP/头清洗 · 限流 · 流式转发 · 静态缓存 · 热重载
   ↓ 8081
第三关  elr-gateway API 网关：动态路由 · JWT/API Key 鉴权 · 服务注册 · 配置分发 · SQLite 本地库
   ↓ 8080
后端微服务（elr-gateway 等既有业务网关在同层共存，已联调通过）
```

**协同价值（5 个机制）**【文档：`docs/ELR智能门护系统三关协同价值评估.md` §5】：解析层与接入层共享健康状态、故障节点三关同步摘除、配置变更权威版本号对账、身份头统一清洗防伪造、全链路同一技术标准（Java）降低维护成本。

---

## 三、能力证据矩阵（对外可核验部分）

| 能力 | 状态 | 说明 |
| --- | --- | --- |
| 动态路由热刷新 | ✅【实测】 | `service/DynamicRouteService.java`（RouteDefinitionWriter + RefreshRoutesEvent） |
| 身份与信任边界 | ✅【实测】 | JWT / API Key / BCrypt、11 个 X-User-* 伪造头清洗；源码排查报告记录 24 项缺陷已修复 |
| 本地持久化 | ✅【实测】 | SQLite 14 表 + 加密路由/实例 JSON；设计文档明确「库只服务控制面、不在请求路径访问 DB」 |
| 自研无第三方二进制依赖 | ✅【实测】 | 第二关由官方 Nginx 改为自研 Reactor Netty 边缘层，与第三关同一技术标准 |
| 运维工具链 | ✅【实测】 | CLI 环境维护系统（`cmd/CommandExecutor.java`）、REST 管理 API、约 30 个运维脚本 |
| 工程完整度 | ✅【文档】 | 4 个 Maven 模块 + 4 个启动类；单测多组（elr-dns 78 项全绿、elr-nginx SWRR 4 项等）；离线 `mvn -o compile` 通过；三关联调记录齐全 |
| 性能量化 | ⚠【文档】 | `docs/ELR三关性能验证方案.md` 明确「没有任何压测数据，性能价值始终是假设」，P99/QPS 均为待核定目标值，**不是承诺指标** |
| 生产就绪度 | ⚠【文档】 | 自评成熟度 **3.4/5（约 68 分）**、价值兑现率 **≈66%**，「可运行、可演示、可继续演进」，距生产可信仍有差距 |
| AI / 意图识别 / 大模型 | ❌【实测】 | Java 源码无模型与推理代码；README 的「V3.0 智能网关」仍为规划。当前「智能」＝规则型调度，非 AI |
| 交易 / 金融能力 | ❌【实测】 | 全库无交易、行情、下单、风控预警、回测、收益模块 |

---

## 四、原图措辞逐条修订对照表（重要）

| 原图文案 | 判定 | 建议改为 / 处理 |
| --- | --- | --- |
| 「智能网关作为边缘计算的核心节点，是连接物理世界与数字世界的关键桥梁」 | 包装，易误导 | 改为「公网入口的软件基础设施，为多端与后端服务提供统一寻址与治理」；本库「边缘」＝HTTP 边缘接入层，非工业边缘计算 |
| 「本地数据安全」 | 可保留，需限定 | 「控制面数据本地加密存储」——本地存的是路由/密钥/管理员/会话，且远程 MySQL/PostgreSQL、Redis、Coordinator 通道**可选存在**，不能推出「数据不上云」 |
| 「边缘处理敏感数据，规避云端泄露风险」 | 不成立 | 删除「规避云端泄露风险」；改为「减少对外置组件的依赖，敏感凭证与日志明文脱敏」 |
| 「断网持续运行 / 网络不佳时核心业务稳定不中断」 | 夸大 | 改为「节点故障自动摘除、配置离线可对账补回」。仅有会话 FAIL_OPEN 宽限（需显式开启）与本地配置缓存，**无业务离线队列 / local-first**，外网断开请求链路即中断 |
| 「低延迟设备协同 / 设备间毫秒级通信」 | 无支撑 | 删除。全库无设备间通信代码；「毫秒级」仅为压测方案待核定目标值且自述无实测 |
| 「多协议兼容适配 / 无缝对接不同品牌、协议的软硬件设备」 | 部分不成立 | 改为「HTTP/HTTPS/TLS/WebSocket 标准网络协议接入 + 多种存储后端可配置」。MQTT/Modbus/OPC-UA/CoAP/设备适配器仅在 `elr-gateway/docs/技术超越规划文档.md` 列为未来规划，无品牌设备适配代码 |
| 「02 辅助工具链：交易赋能体系」四条（精准用户定位 / 直击交易痛点 / 全栈工具矩阵 / 实战价值验证） | 与本项目无关 | 不得用 ELR 源码背书。项目中的「工具矩阵」实为 CLI/管理 API/运维脚本；「风控」指按 IP 限流与防伪造头，非金融风控。见第七节合规提示 |
| 「实盘验证有效，显著提升交易纪律性与收益」 | 无支撑 + 合规风险 | 删除收益承诺表述；无实盘验证材料，仅有软件单测与联调记录 |

---

## 五、可写作「演进方向」但不可写作「已具备」的能力

以下在文档中已有规划，介绍材料若需展示路线图，请统一标注「规划中」：

- **性能压测与量化验证**：按 `docs/ELR三关性能验证方案.md` S1–S11 完成压测并留档（价值评估 §7.2：约 3 周投入可把兑现率从 66% 提升至 85%+，是性价比最高的动作）【文档】
- **端到端加密 / 双重加密数据包**：`elr-gateway/docs/ELR智能网关方案.md` 给出统一 JSON 包格式（token/routeId/data/signature/timestamp）与两套方案，当前推荐方案 A（HTTPS + JWT），双重加密尚未落地【文档】
- **物联网统一接入（MQTT）与端到端加密、金融/医疗/政务场景**：`elr-gateway/docs/技术超越规划文档.md` 明确列为未来规划【规划】
- **可观测性**：价值评估指出 elr-gateway 无 management 指标段、elr-dns 无管理状态接口，缺监控看板与告警【文档】
- **熔断、智能流量治理**：`elr-gateway/README.md` V2.0/V3.0 规划项【规划】

---

## 六、若企业介绍坚持「硬件边缘网关」定位，需要补齐的四类证据

| 类别 | 需要补的东西 | 预估投入 |
| --- | --- | --- |
| 硬件形态 | 边缘盒子/工控机的 BOM、固件、设备侧代码、实物与型号对应关系 | 独立产品线，非本仓库范围 |
| 设备协议 | MQTT/Modbus/OPC-UA/CoAP/蓝牙适配器 + 多品牌设备联调清单 | 4–8 周 |
| 离线业务 | 业务请求本地队列、断网降级与重连补偿、local-first 数据同步 | 4–6 周 |
| 量化指标 | 三关压测报告（P99/QPS）、设备间通信时延实测 | 约 3 周（价值评估 §7.2） |

> 在补齐前，建议介绍页把「硬件网关」与「ELR 软件入口体系」拆成两页：前者用产品参数与实拍，后者用本文第一至三节的可核验能力。

---

## 七、合规提示（针对原图「02 交易赋能体系」）

以下表述与 ELR-Project 源码无关联，且属于金融业务宣传口径，建议由法务/合规复核后再用：

- 「专为专业投资者与金融机构打造的决策工具」「自动交易」「风控预警、一键操作」——若涉及证券/投资建议或代客交易，需相应资质与适当性管理；无牌照时宜改为「辅助分析工具」「流程效率工具」。
- 「实盘验证有效」「显著提升交易纪律性与收益」——属业绩与收益暗示，需真实可核验的实盘记录与风险揭示；无材料时建议删除。
- 「精准用户定位」——本项目仅有客户端 IP→地域前缀表用于就近选路，与「投资者画像」无关，勿混用。

---

## 八、证据索引

- 核查报告：本次源码只读探索结论（能力矩阵、成熟度、不成立表述逐条判定）
- 纲领文档：`ELR-Project/docs/ELR智能门护系统技术方案.md`（V1.0 / 2026-04-26，ELR = Entry Layer Router）、`docs/三关协同完整方案.md`
- 价值评估：`ELR-Project/docs/ELR智能门护系统三关协同价值评估.md`（V1.0 / 2026-09-12，成熟度 3.4/5、兑现率 ≈66%）
- 性能口径：`ELR-Project/docs/ELR三关性能验证方案.md`（V1.0 / 2026-09-12）
- 存储口径：`ELR-Project/docs/ELR存储后端可配置化设计方案.md`（本地 SQLite + 远程可配）
- 安全口径：`ELR-Project/docs/ELR网关与DNS源码排查修复报告.md`（24 项缺陷）
- 网关方案：`ELR-Project/elr-gateway/docs/ELR智能网关方案.md`、`elr-gateway/README.md`
- 规划口径：`ELR-Project/elr-gateway/docs/技术超越规划文档.md`（MQTT/物联网、金融场景为未来规划）
- 关系口径：`ELR-Project/docs/ELR第一关与elr-gateway-httpdns分工边界评估.md`、`ELR第二关与elr-gateway联调记录.md`（同源派生、分层共存、已联调）
- 企业定位：`ELR 智能门护/docs/ELR单店盈利测算&满溢科技合作模式设计.docx`

*本文为介绍材料的文案与技术背书底稿；所有对外宣称的能力均已在 ELR-Project 中定位到源码或文档，未证实项统一标注「规划/待验证」。*
