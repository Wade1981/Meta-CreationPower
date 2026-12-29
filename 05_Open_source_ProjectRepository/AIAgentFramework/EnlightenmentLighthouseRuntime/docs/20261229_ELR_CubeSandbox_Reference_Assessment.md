# ELR 容器沙箱对 CubeSandbox 借鉴评估报告

**文档编码：** ARC-EL-RPT-20261229-CodeWeaver-001-DGM
**版本：** v1.0
**日期：** 2026-12-29
**项目：** Enlightenment Lighthouse Runtime（ELR，启蒙灯塔运行时）
**项目路径：** `05_Open_source_ProjectRepository/AIAgentFramework/EnlightenmentLighthouseRuntime`
**评估对象：** `05_Open_source_ProjectRepository/CubeSandbox`（腾讯云 TencentCloud/CubeSandbox，Apache-2.0）
**碳基伙伴：** X54 先生——思维锚点、需求定义、验收
**硅基伙伴：** 代码织梦者（Code Weaver）——源码取证、可行性判定、报告编织
**协同方法：** 碳硅协同对位法 + 对话式思维编程
**核心原则：** 和、清、寂、静

**关联文档：**
1. `docs/20261228_ELR_CrossPlatform_Sandbox_Development_Plan.md`（跨平台沙箱开发计划）
2. `docs/ELR其他成员提供资料/开发ELR容器-沙箱技术建议_Cube_Sandbox技术栈.md`（v0.1 技术建议稿）
3. `docs/ELR其他成员提供资料/ELR运行时容器_Cube_Sandbox相关技术专利交底书.md`

---

## 一、报告概要

本报告回答三个问题：ELR 容器沙箱**能否借鉴** CubeSandbox、CubeSandbox **能否在非 Linux 环境部署**、**能否在性能一般的个人机上部署**。结论先行：

| # | 问题 | 结论 | 一句话理由 |
|---|------|------|-----------|
| 1 | ELR 可否借鉴 CubeSandbox | **可以，但分层借鉴**：设计语义照抄，数据面实现仅在算力中心端（L4）复用 | 可移植的是策略/快照/模板的语义模型；不可移植的是 KVM、eBPF、XFS reflink 数据面 |
| 2 | 是否支持非 Linux 环境部署 | **原生不支持**；Windows 唯一可行路径是 WSL2 中运行 Linux，官方仓库有实测样本 | 全仓检索 `cfg(windows)`、`cfg(target_os = "macos")`、`WHPX`、`Hypervisor.framework` 零命中，虚拟化后端只有 KVM |
| 3 | 是否支持低配个人机部署 | **技术上可行，工程上偏重**；官方下限 4 核 / 8GB / 50GB，WSL2 实测创建沙箱约 1.0 秒 | 必须独占 XFS 分区 + 嵌套虚拟化 + 常驻 MySQL/Redis/MinIO，标称 60ms 依赖裸金属热池 |

**对 ELR 的直接影响：**

- 现有"控制面一次编写、数据面按平台注册（L1–L4）"的路线**被证实正确**，无需修改总体架构。
- P2a 出网门控存在一处**可直接补齐的能力缺口**：当前 `egress.Policy` 只有主机粒度白名单，缺少 Cube 已实现的 `scheme / port / sni / host / method / path` 七元组规则模型。
- 个人端（Windows / macOS / Linux 桌面）**必须靠自己实现**，CubeSandbox 无法兜底。

---

## 二、调研方法与取证范围

### 2.1 取证对象规模

| 维度 | 实测值 |
|------|--------|
| 文件总数 | 5354 |
| 仓库体积 | 约 99.8 MB |
| 语言构成（按文件数） | Go 2210、Markdown 640、Rust 558、Shell 329、Python 324 |
| 许可证 | Apache-2.0（允许商用与二次开发） |

### 2.2 已阅读的关键路径

| 类别 | 路径 |
|------|------|
| 总览 | `README.md`、`README_zh.md`、`AGENTS.md` |
| 部署 | `docs/zh/guide/quickstart.md`、`docs/zh/guide/bare-metal-deploy.md`、`docs/zh/guide/self-build-deploy.md`、`deploy/one-click/online-install.sh`、`Makefile` |
| 开发环境 | `dev-env/README.md`、`dev-env/README_zh.md` |
| 架构与安全 | `docs/zh/architecture/overview.md`、`docs/zh/guide/security-proxy.md`、`docs/zh/guide/snapshot-rollback-clone.md`、`docs/zh/guide/memory-reclaim.md` |
| 代码 | `CubeEgress/lua/access_phase.lua`、`CubeNet/cubevs/netpolicy.go`、`hypervisor/`、`Cubelet/`、`CubeShim/`、`CubeCow/`、`CubeTemplateCenter/`、`guest-init/`、`openapi.yml` |
| 实测样本 | `examples/opencode-plugin-sandbox/README_zh.md`（WSL2 真实部署记录） |

### 2.3 方法说明

采用"文档口径 + 代码反证"双向取证：先用官方文档取得声明值，再用跨平台符号全仓检索做**反证**（找不到 Windows/macOS 分支即为原生不支持的强证据），最后用官方仓库自带的实测样例校准文档中的性能声明。全程只读，未修改 CubeSandbox 任何文件。

---

## 三、CubeSandbox 宿主平台硬依赖

### 3.1 依赖清单

| 依赖项 | 硬性要求 | 证据 | 对 ELR 的含义 |
|--------|---------|------|--------------|
| 虚拟化后端 | RustVMM + KVM，`/dev/kvm` 必须可读写 | `README_zh.md:45` | 无 KVM 即无法运行，无降级路径 |
| 架构 | x86_64（PVM 路径不支持 ARM64）；aarch64 需原生 KVM 物理机 | `docs/zh/guide/quickstart.md:19-28` | ARM 架构 Windows 个人机直接排除 |
| 内核 | Linux ≥ 5.4 | `docs/zh/guide/quickstart.md:20` | 非 Linux 无路径 |
| 文件系统 | `/data/cubelet` 必须为 XFS 且 `reflink=1`，可用空间 ≥50GB | `docs/zh/guide/quickstart.md:38-46` | CoW 快照的物理基础；ext4/NTFS/APFS 均不满足 |
| 运行时库 | glibc ≥ 2.31（二进制基于 Ubuntu 20.04 构建） | `docs/zh/guide/quickstart.md:32-40` | musl/Alpine、macOS 无 |
| 权限 | 全流程 root | `docs/zh/guide/quickstart.md:21,61-67` | 与 ELR 个人端"普通用户可用"目标冲突 |
| 内核特性 | eBPF、DAMON、cgroup v2、nftables | `README_zh.md:195-201` | 全部 Linux 专属 |
| 嵌套虚拟化 | 云主机需 PVM 内核或开启 nested；`REQUIRE_NESTED_KVM` 关闭后"sandboxes won't run" | `dev-env/README.md:34-51,203-205` | 个人机需 BIOS/VBS 层面配合 |

### 3.2 受支持系统矩阵

`docs/zh/guide/quickstart.md:34-40` 给出的官方矩阵：

| 系统 | 状态 |
|------|------|
| OpenCloudOS 9 / TencentOS 4 | 推荐（默认 XFS） |
| Ubuntu 20.04 / 22.04 / 24.04 | 已测试（需手动把 `/data/cubelet` 配为 XFS） |
| 其他 RPM 系（CentOS、RHEL） | 需 glibc ≥2.31 + XFS |
| Debian / WSL | 需 glibc ≥2.31 + XFS |

**注意最后一行**：WSL 被列入"可用但需自行满足 XFS 与 glibc"，这是 Windows 侧唯一的官方口子。

---

## 四、非 Linux 环境支持情况

### 4.1 原生不支持（反证）

| 检索目标 | 结果 |
|---------|------|
| `cfg(target_os = "macos")` / `cfg(target_os = "windows")` / `cfg(windows)` | **零命中** |
| `Hypervisor.framework` / `WHPX` / `HVF` | **零命中** |
| 虚拟化后端实现 | 仅 KVM（`hypervisor/` 目录） |

结论：CubeSandbox **没有** Windows 或 macOS 的虚拟化后端，也没有相关构建分支。其"跨平台"仅限于 Linux 内部的发行版差异（glibc / 文件系统）。

### 4.2 Windows 的可行性路径：WSL2（有官方实测样本）

官方仓库自带一份真实部署记录，可作为可行性证据（`examples/opencode-plugin-sandbox/README_zh.md:313-322`）：

```
CubeSandbox : v0.6.0（8721dd15，构建于 2026-07-24）
宿主        : WSL2 上的 Ubuntu 24.04.4 LTS，内核 6.18.33.2，glibc 2.39
guest 内核  : 6.6.1199-0009-03_2.0.1
/data/cubelet : XFS，reflink=1
沙箱创建耗时 : 约 1.0 秒
完整 run_code 周期 : 约 2.4 秒
```

该样本同时暴露了 Windows 侧的额外摩擦点（同文档 263-270 行）：WSL 每次启动会重写 `/etc/resolv.conf`，需在 `/etc/wsl.conf` 中固定 DNS，否则 Cube 自带的 CoreDNS 通配域名路由（`*.cube.app`）会失效。

### 4.3 macOS 的可行性

**无可用路径。** macOS 缺少 KVM 这类可用于第三方 VMM 的硬件虚拟化接口（Hypervisor.framework 需要 Cube 侧新写后端），且 APFS 不提供 Cube 依赖的 XFS reflink 语义。要在 macOS 上跑，只能起一台 Linux 虚拟机，再在虚拟机里跑 Cube——这与"支持 macOS"不是一回事。

### 4.4 结论

> CubeSandbox 的跨平台能力 = **Linux 内多发行版适配**，不是 Windows/macOS 支持。ELR 的三平台承诺无法外包给它，必须由 ELR 自己的 L2/L3 provider 兑现。

---

## 五、低配个人机部署可行性

### 5.1 官方配置档位

`docs/zh/guide/quickstart.md:56-59`：

| 配置档 | CPU | 内存 | 磁盘 |
|--------|-----|------|------|
| 功能体验 | ≥4 核 | ≥8 GB | ≥50 GB |
| 推荐 | 32 核 | 64 GB | ≥200 GB |

裸金属路径（`docs/zh/guide/bare-metal-deploy.md:3-20`）要求一致：`/dev/kvm` 可用、Linux ≥5.4、Docker、root、内存 ≥8GB、空余磁盘 ≥50GB。本地构建（`docs/zh/guide/self-build-deploy.md:16-22`）建议 8 核 + 16GB。

### 5.2 单机常驻组件（无 K8s）

一键安装（`docs/zh/guide/quickstart.md:175-202`）装完后的组件构成：

| 层 | 组件 | 运行形态 |
|----|------|---------|
| 接入 | E2B 兼容 REST API（3000 端口）、CubeProxy（TLS + CoreDNS） | 宿主进程 |
| 控制面 | CubeMaster | 宿主进程 |
| 数据面 | Cubelet（内置 network runtime）、CubeShim | 宿主进程 |
| 中间件 | MySQL、Redis、MinIO | Docker Compose（默认启用） |
| 网络/存储 | CubeEgress（出口透明代理）、Cubestor（`cubestord`） | 宿主进程 |

**关键事实：单机部署不依赖 Kubernetes。** K8s 部署是 v0.6 起提供的可选形态，非前置条件。

另有一个必须先跨过的门槛：**模板必须预构建**。安装完成后需执行 `cubemastercli tpl create-from-image ...` 制作模板（`docs/zh/guide/quickstart.md:207-216`），之后才能创建沙箱。Cube 不接受"裸镜像直接跑"。

### 5.3 真实瓶颈分析

| 瓶颈 | 具体表现 | 严重度 |
|------|---------|--------|
| 独占 XFS 分区 | 50GB 起，Windows 下还必须落在 WSL2 虚拟磁盘内；个人笔记本腾挪困难 | 高 |
| 嵌套虚拟化 | 需 BIOS 开启 VT-x/AMD-V、Windows 启用虚拟机监控程序平台；与 Hyper-V、Docker Desktop、WSL2 争用同一套 VT-x | 高 |
| 常驻中间件 | 为跑沙箱额外养 MySQL + Redis + MinIO 三件套，8GB 机器固定开销显著 | 中 |
| 性能预期落差 | 标称 60ms 依赖"资源池化预置"热池；个人机冷池实测创建约 1.0 秒（约 16 倍差距） | 中 |
| 单机密度 | 厂商口径为单机高密度，但个人机 8GB 下建议活跃 MicroVM 数量应远低于服务器场景（关联资料建议 ≤20） | 中 |

### 5.4 结论

> **技术上可行，工程上偏重。** 可作为 ELR 的"开发者自选实验环境"，不能作为 ELR 个人端的默认交付形态。

---

## 六、可借鉴清单

评估原则：**区分"语义可移植"与"实现可移植"**。语义是 Go 可以直接落地的设计；实现重度绑定 Linux 内核特性，照搬会把 ELR 个人端拖成 Linux-only。

### 6.1 出网策略规则模型（最高价值）

| 项 | 内容 |
|----|------|
| 证据 | `docs/zh/guide/security-proxy.md:69-109`、`CubeEgress/lua/access_phase.lua:133-170` |
| 模型 | 每条规则 = `match`（命中条件）+ `action`（放行/拒绝/注入）；**规则先到先得**，全部不命中则**默认拒绝** |
| 匹配字段 | `scheme`（http/https）、`port`（1-65535，必须与 scheme 同时出现）、`sni`（TLS ClientHello，支持 `*.` 子域通配、不含 apex）、`host`（HTTP Host 头，语义同 sni）、`method`（列表内 OR）、`path`（精确或以单个 `*` 结尾的前缀匹配）；字段之间 AND，未出现的字段视为通配 |
| 解决什么问题 | 把"白名单"从"能不能连某主机"细化到"能不能以某方法访问某主机的某路径的某端口" |
| ELR 现状差距 | `elr/egress/policy.go` 的 `Policy` 仅有 `DefaultDeny / Allowlist []string / DNSDeny / ManagementDeny / Version`，白名单是**主机粒度**，无端口、无路径、无方法 |
| 映射阶段 | **P2a（可立即补齐）** |
| 可移植性 | 纯逻辑，Go 易实现，与平台无关 |

### 6.2 凭证注入的"落地闸门"（gates）机制

| 项 | 内容 |
|----|------|
| 证据 | `docs/zh/guide/security-proxy.md:195-220`、`CubeEgress/lua/access_phase.lua:174-221` |
| 模型 | 规则命中后按 `Inject(secret=..., format="Bearer ${SECRET}")` 渲染并追加 header；渲染前由 `inject_gates` 校验 scheme 与 Host/SNI 是否与规则一致，不一致则**丢弃注入**并可选标记安全事件 |
| 解决什么问题 | 防止"凭证被注到非预期上游"——这是纯注入方案最容易出的安全漏洞（重定向/域名混淆导致密钥外泄） |
| ELR 现状差距 | P2a 已实现按主机白名单注入凭证、值运行时从宿主环境读取、审计只记主机与裁决；**缺注入前的 gates 二次校验** |
| 映射阶段 | **P2a（小改动，安全收益高）** |
| 可移植性 | 纯逻辑 |

### 6.3 快照/回滚语义边界

| 项 | 内容 |
|----|------|
| 证据 | `docs/zh/guide/snapshot-rollback-clone.md:52-63,100-102,226-252` |
| 语义要点 | ① 快照生命周期**独立于沙箱**（源沙箱 kill 后快照仍可用）；② 支持 `ttl_seconds` 自动过期，且过期后已被克隆的沙箱仍正常运行；③ 双模式：全量（文件系统 + 内存）与 `fs-only`（只抓文件系统、期间 guest 不暂停，但用其创建的沙箱是冷启动、进程全新）；④ 回滚约束：仅 full 快照可回滚、沙箱 ID 不变、要求卷挂载一致 |
| 解决什么问题 | 明确"快照能做什么、不能做什么"，避免上层误以为可随意回滚；同时用 ttl + 引用计数解决快照垃圾回收 |
| ELR 现状差距 | ELR 尚无快照表与 `SnapshotProvider` 实现（P0 仅定义可选接口） |
| 映射阶段 | **P2b / P3**（接口语义可直接照抄，实现需按平台降级） |
| 可移植性 | 语义可移植；实现上 Linux 用 reflink、Windows 用 VSS 或目录级 CoW、macOS 用 APFS clone |

### 6.4 模板流水线与命名约束

| 项 | 内容 |
|----|------|
| 证据 | `docs/zh/guide/quickstart.md:207-216`、`docs/zh/guide/snapshot-rollback-clone.md:52,63` |
| 要点 | 模板由 OCI 镜像构建（`tpl create-from-image`，可指定可写层大小、暴露端口、探针端口）；`tpl-` 与 `snap-` 为保留前缀，用户自定义名称不得使用；快照删除接口只匹配快照、不误删同名模板别名；名称匹配多个对象时返回 409 而非随机删除 |
| 解决什么问题 | 把不可信输入挡在**模板构建期**，运行期只做克隆，缩短冷启动路径；同时用前缀命名空间消除"模板/快照 ID 撞车"这一类低级事故 |
| 映射阶段 | `elr-template`（原计划 A 级难度，借鉴后可显著降本） |
| 可移植性 | 设计可抄；实现绑 Linux（内核裁剪、virtio 精简） |

### 6.5 网络策略的数据结构

| 项 | 内容 |
|----|------|
| 证据 | `CubeNet/cubevs/netpolicy.go:27-52` |
| 要点 | Go 侧用 `allowOutPolicyEntry` / `denyOutPolicyEntry` / `netPolicyPlan` 组织策略，落地为 LPM trie 做高效前缀匹配 |
| 解决什么问题 | 策略在控制面是结构化对象、在数据面是前缀树，两侧解耦 |
| 映射阶段 | 算力中心端（L4） |
| 可移植性 | 数据结构可抄；执行依赖 eBPF，不可移植 |

### 6.6 出网透明代理的完整链路（不建议照搬）

| 项 | 内容 |
|----|------|
| 证据 | `docs/zh/guide/security-proxy.md:34-64` |
| 链路 | eBPF 打 mark → iptables → TPROXY 转发到 8080/8443 → L7 决策与 `proxy_pass` → leaf 证书链根为 CubeEgress root CA（模板构建时已烘进沙箱 rootfs 的系统 CA） |
| 优点 | 业务无感（TLS 客户端看不到 MITM）、无法绕过（内核态截获）、可读写请求响应做内容级判定 |
| **为何不照搬** | 强依赖 Linux + eBPF + root + TPROXY；与 ELR 个人端"沙箱进程仅能访问回环、真实放行由本地代理裁决"的现有模型冲突。个人端引入 MITM 还会带来证书分发与信任根管理成本 |
| 结论 | **不采用**。个人端保持回环代理模型；算力中心端如需 L7 内容级管控，再考虑该链路 |

---

## 七、不宜借鉴或需谨慎的部分

| 项 | 原因 |
|----|------|
| 以 Cube 作为 ELR 唯一沙箱底座 | Cube 仅 Linux，与 ELR 三平台承诺直接冲突；且引入 Rust + Go + Lua/OpenResty + MySQL/Redis/MinIO 异构栈，与 ELR 现有纯 Go 轻量栈差异过大 |
| 60ms 冷启动、<5MB 单实例开销等性能口径 | 属于"裸金属 + 热池"条件；WSL2 实测创建约 1.0 秒。**不得**将服务器口径数据用于个人端或跨平台场景的任何对外主张 |
| DAMON 内存回收 | Linux 内核特性，个人端无对应能力 |
| E2B SDK 行为一致性假设 | 官方明确"兼容不等于行为一致"，模板/文件/命令/超时/快照语义必须自测 |
| 单机多租户模型 | Cube 的控制面假设 Redis 为唯一真相源、状态外置；ELR 个人端是单用户单机、SQLite 本地持久化，模型不同 |

---

## 八、与 ELR 现有架构的冲突检查

| 检查项 | 结论 |
|--------|------|
| `elr/runtime.go` 的 `Platform` 接口与 `Config` 字段（冻结） | **无冲突**。借鉴内容全部落在 `SandboxProvider` 可选接口与 `egress` 包内，不触碰冻结签名 |
| Windows 隔离降级链（冻结，只可扩展） | **无冲突**。不引入 Cube 的 Windows 路径（其不存在），继续沿用 Job Object + AppContainer |
| L1–L4 隔离等级体系 | **一致**。Cube 恰好对应 L4（硬件级、独立 Guest Kernel）；本报告不改变等级定义，只强化"L4 专属 Linux 算力中心"的边界 |
| P1 CAC fail-closed 事务 | **无冲突**。出网规则模型细化后仍由 provider 统一下发，失败即不迁移的语义不变 |
| P2a 出网门控现状（回环代理 + 平台封堵） | **有增强空间**。补七元组规则与注入 gates，不改变"仅回环 + 代理裁决"的数据面模型 |
| 专利实施例数据口径 | **需守住**。L2/L3 实测数据不得用于隔离强度主张，Cube 的 L4 数据也只能在算力中心端条件下引用 |

---

## 九、结论与建议

### 9.1 三层借鉴策略

| 层级 | 做什么 | 时机 | 成本 |
|------|--------|------|------|
| **抄设计（立即）** | ① `egress.Policy` 由主机粒度升级为 `{scheme, port, host, sni, path, method}` 规则模型，先到先得 + 默认拒绝；② 凭证注入补 gates 二次校验 | P2a 收尾 | 低，纯 Go，与平台无关 |
| **抄接口语义（P2b）** | `SnapshotProvider` 按"生命周期独立 / ttl 过期 / full 与 fs-only 双模式 / 回滚四约束"定义契约 | P2b–P3 | 中，接口先行，实现按平台降级 |
| **复用实现（L4）** | 算力中心 MicroVM 后端采用 CubeSandbox（Apache-2.0，可商用改造），作为 `CubeProvider` 实现 | L4 阶段 | 高，需单列异构栈的运维成本 |

### 9.2 明确建议

1. **借鉴，但不 fork 当底座。** Cube 是 Linux 单平台的服务器级产品，ELR 是三平台个人端 + Linux 算力中心端。把 Cube 塞进个人端等于放弃跨平台承诺。
2. **非 Linux 不做期待。** 不要规划"等 Cube 支持 Windows/macOS"，其虚拟化后端只有 KVM。个人端 L2/L3 provider 是**必须自研**的部分。
3. **个人机不作为默认形态。** 若确需在个人 Windows 上体验，明确定义为"开发者自选实验模式"，前置条件写清：WSL2 + 嵌套虚拟化 + 50GB XFS + glibc ≥2.31；并在 `elr sandbox capability` 与审计中如实报告当前隔离等级与缺失能力。
4. **性能口径分离。** 对外文档与专利材料中，服务器（L4，Cube 热池）与个人端（L2/L3）的性能数据必须分表列出、不得混用。
5. **优先落地 6.1 与 6.2。** 这两项是当前 P2a 唯一能立刻补强的实质缺口，且不依赖任何 Linux 特性。

### 9.3 待办建议（不改变既有阶段排序）

| 序号 | 事项 | 归属阶段 |
|------|------|---------|
| 1 | 出网策略升级为七元组规则模型（含 `*` 子域通配、`path` 前缀匹配、`method` 列表 OR） | P2a |
| 2 | 凭证注入增加 scheme/Host 一致性校验，不一致即丢弃注入并记安全事件 | P2a |
| 3 | `SnapshotProvider` 契约按 6.3 四要素定稿 | P2b |
| 4 | `elr sandbox capability` 输出中补充"是否具备 L4 硬件级隔离"的明确结论与缺失项 | P2a / P6 |
| 5 | 在算力中心端设计文档中单列 Cube 引入的异构栈运维成本评估 | L4 规划期 |

---

## 十、诚实披露的边界

1. **本报告基于静态源码与官方文档取证，未在真实环境中部署 CubeSandbox。** 性能数值（60ms、1.0 秒、<5MB）均引自官方文档或官方仓库样例，未经本机复现。
2. **WSL2 样本来自官方仓库的示例文档，硬件配置未披露。** 该样本证明"路径存在"，不证明"任何低配机都能达到 1.0 秒"。
3. **Cube 版本演进较快**（评估时最新为 v0.9.0，样例环境为 v0.6.0），本报告的组件清单与参数以评估时点为准，落地前需复核目标版本。
4. **借鉴的是设计，不是代码。** 本报告未复制 Cube 任何源码；若后续在 L4 直接引用或改造其代码，须遵守 Apache-2.0 的署名与变更声明义务。
5. **Cube 引入不能消除侧信道风险。** MicroVM 独立内核降低了逃逸面，但 SMT、缓存时序类侧信道仍然存在；ELR 的种子检验、知止熔断等语义层能力**不在** Cube 能力范围内，仍需自研。

---

## 附录 A：证据文件索引

| 主题 | 文件 : 行号 | 关键内容 |
|------|------------|---------|
| 技术底座 | `CubeSandbox/README_zh.md:45` | 基于 RustVMM 与 KVM 构建 |
| Linux 特性 | `CubeSandbox/README_zh.md:195-201` | Linux DAMON 内存回收、eBPF 内核态隔离 |
| 部前置条件 | `CubeSandbox/docs/zh/guide/quickstart.md:17-28` | x86_64、Linux ≥5.4、root、可联网；ARM64 与 PVM 限制 |
| 系统矩阵 / glibc / XFS | `CubeSandbox/docs/zh/guide/quickstart.md:30-46` | glibc ≥2.31；`/data/cubelet` 必须 XFS reflink，≥50GB；WSL 需自行满足 |
| 配置档位 | `CubeSandbox/docs/zh/guide/quickstart.md:56-59` | 体验 4 核/8GB/50GB；推荐 32 核/64GB/200GB |
| 一键安装与组件 | `CubeSandbox/docs/zh/guide/quickstart.md:175-202` | 宿主进程 + Docker Compose 中间件清单，无需 K8s |
| 模板构建 | `CubeSandbox/docs/zh/guide/quickstart.md:205-222` | `tpl create-from-image`、可写层、探针、Multi-Arch 限制 |
| 开发环境要求 | `CubeSandbox/dev-env/README.md:34-51` | Linux x86_64/aarch64、`/dev/kvm`、嵌套虚拟化 |
| 嵌套 KVM 硬约束 | `CubeSandbox/dev-env/README.md:203-205` | 关闭 `REQUIRE_NESTED_KVM` 后沙箱无法运行 |
| 裸金属要求 | `CubeSandbox/docs/zh/guide/bare-metal-deploy.md:3-20` | `/dev/kvm`、Linux ≥5.4、Docker、root、≥8GB、≥50GB |
| 出网规则模型 | `CubeSandbox/docs/zh/guide/security-proxy.md:69-109` | `match`/`action`、先到先得、默认拒绝、七类匹配字段 |
| 出网链路 | `CubeSandbox/docs/zh/guide/security-proxy.md:34-64` | eBPF mark + TPROXY + L7 + 模板烘焙的 CA 信任链 |
| 凭证注入 | `CubeSandbox/docs/zh/guide/security-proxy.md:195-220` | `Inject(secret, format)`、密钥不进沙箱 |
| 规则匹配实现 | `CubeSandbox/CubeEgress/lua/access_phase.lua:133-170` | 按 sni/host/method/path/port/scheme 评估 |
| 注入与 gates | `CubeSandbox/CubeEgress/lua/access_phase.lua:174-221` | `${SECRET}` 渲染与 scheme/Host 校验 |
| 快照语义 | `CubeSandbox/docs/zh/guide/snapshot-rollback-clone.md:52-63` | `create_snapshot`、生命周期独立、ttl |
| fs-only 模式 | `CubeSandbox/docs/zh/guide/snapshot-rollback-clone.md:100-102` | 只抓文件系统、冷启动恢复 |
| 回滚约束 | `CubeSandbox/docs/zh/guide/snapshot-rollback-clone.md:226-252` | 仅 full 可回滚、ID 不变、卷一致 |
| 网络策略结构 | `CubeSandbox/CubeNet/cubevs/netpolicy.go:27-52` | allow/deny 策略项与 LPM trie 规划 |
| WSL2 实测 | `CubeSandbox/examples/opencode-plugin-sandbox/README_zh.md:313-322` | WSL2 宿主、XFS reflink、创建约 1.0 秒 |
| WSL DNS 摩擦 | `CubeSandbox/examples/opencode-plugin-sandbox/README_zh.md:263-270` | WSL 重写 `resolv.conf` 需 `wsl.conf` 固定 |

## 附录 B：ELR 侧对照现状

| 模块 | 现状 | 与 Cube 的差距 |
|------|------|---------------|
| `elr/egress/policy.go` | `Policy{DefaultDeny, Allowlist, DNSDeny, ManagementDeny, Version}`；`MatchHost` 支持精确主机、IP、`*.` 通配 | 缺 `scheme/port/path/method/sni` 维度；规则为"集合"而非"有序列表 + 先到先得" |
| 凭证注入 | 每容器 127.0.0.1 随机端口回环代理，HTTP 转发 + CONNECT 隧道，凭证按主机白名单注入，审计不含凭证 | 缺注入前 gates 校验 |
| 平台出网封堵 | Windows 路径级防火墙（每容器独立 `elr-sandbox.exe`）+ DNS 53 封堵；Linux nftables + cgroup v2；macOS seatbelt 静态仅回环 | 与 Cube 的 TPROXY 链路定位不同（ELR 刻意不 MITM） |
| 快照 | 仅 P0 定义可选 `SnapshotProvider` 接口，无实现、无表 | 缺完整契约（独立性、ttl、双模式、回滚约束） |
| 隔离等级 | 三平台编译通过；Windows 声明 L2 并标注缺失项；Linux/Darwin 走上线探测 | L4（KVM MicroVM）为零实现，Cube 可作该档实现参考 |

---

*本报告为调研评估结论文档，所有结论基于评估时点的源码与文档取证，未修改评估对象任何文件。*

*生成于碳硅协同环境，报告内容须经碳基终审（X54 先生）确认后方可作为开发依据。*
