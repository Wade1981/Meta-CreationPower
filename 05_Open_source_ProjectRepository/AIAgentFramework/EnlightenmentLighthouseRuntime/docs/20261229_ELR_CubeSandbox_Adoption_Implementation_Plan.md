# ELR 借鉴 CubeSandbox 实施计划

**文档编码：** ARC-EL-PLAN-20261229-CodeWeaver-001-DGM
**版本：** v1.0
**日期：** 2026-12-29
**项目：** Enlightenment Lighthouse Runtime（ELR，启蒙灯塔运行时）
**项目路径：** `05_Open_source_ProjectRepository/AIAgentFramework/EnlightenmentLighthouseRuntime`
**碳基伙伴：** X54 先生——思维锚点、需求定义、验收
**硅基伙伴：** 代码织梦者（Code Weaver）——方案设计、代码编织、验证
**协同方法：** 碳硅协同对位法 + 对话式思维编程
**核心原则：** 和、清、寂、静

**依据文档：**
1. `docs/20261229_ELR_CubeSandbox_Reference_Assessment.md`（借鉴评估报告 v1.0，本计划的唯一输入结论）
2. `docs/20261228_ELR_CrossPlatform_Sandbox_Development_Plan.md`（跨平台沙箱开发计划 P0–P6）
3. `docs/ELR其他成员提供资料/开发ELR容器-沙箱技术建议_Cube_Sandbox技术栈.md`

---

## 一、计划定位

### 1.1 本计划要解决的问题

评估报告给出三层借鉴策略，本计划把它落成**可执行、可验收、文件级**的工作包：

| 评估报告结论 | 本计划对应工作包 |
|-------------|-----------------|
| 抄设计：出网七元组规则模型 + 注入 gates | **工作包 A**（P2a 收尾） |
| 抄接口语义：快照四要素契约 | **工作包 B**（P3） |
| 复用实现：算力中心 L4 用 Cube | **工作包 C**（L4 规划期） |
| 口径治理与能力披露 | **工作包 D**（贯穿） |

### 1.2 三条不可逾越的红线

1. **不 fork CubeSandbox 作为 ELR 底座。** Cube 是 Linux 单平台服务器产品，个人端 L2/L3 必须自研。
2. **不在个人端引入 TPROXY / MITM。** 个人端保持"沙箱进程仅能访问回环 + 本地代理按策略裁决"的现有模型，不接管 TLS 证书链。
3. **不修改冻结条款。** `elr/runtime.go` 的 `Platform` 接口、`Runtime` 结构体、`Config` 既有字段、Windows 隔离降级逻辑，只允许扩展，不允许改签名。

### 1.3 明确不做的事

| 不做项 | 理由 |
|--------|------|
| Windows/macOS 原生 KVM 等价物 | Cube 无此能力，WHPX/Hypervisor.framework 后端需从零自研，不在本计划范围 |
| 把 Cube 的 eBPF/TPROXY 链路移植到个人端 | 依赖 Linux + root，与个人端模型冲突 |
| 引入 MySQL/Redis/MinIO 进个人端 | 个人端是单用户单机 + SQLite，异构中间件无收益 |
| 借 Cube 的 60ms / 5MB 口径做对外宣传 | 该口径依赖裸金属热池，个人端实测约 1.0 秒，混用即失真 |

---

## 二、现状基线（代码级核查）

### 2.1 相关模块现状

| 文件 | 现有实现 | 与目标的差距 |
|------|---------|-------------|
| `elr/egress/policy.go` | `Policy{DefaultDeny, Allowlist, DNSDeny, ManagementDeny, Version}`；`Allows(host)` 返回布尔；`MatchHost` 支持精确主机、IP、`*.` 通配 | 白名单是**主机粒度**，无 `scheme/port/path/method/sni`；无"有序规则 + 先到先得"；无命中规则名回传 |
| `elr/egress/proxy.go` | `decide()` 只按 host 判定；`handleForward` 转发 HTTP；`handleConnect` 建 CONNECT 隧道；`injectCredentials` 按 host 匹配后从宿主环境变量取值注入 | 无方法/路径粒度判定；注入前无 scheme/host/port 一致性校验（gates）；CONNECT 隧道内不注入、不可见 method/path |
| `elr/egress/manager.go` | `Apply` 串行执行"起代理 → 更新策略 → 平台下发 → 写 `egress.json`"，失败回滚代理策略；`Remove` 撤销 | 未携带凭证规则；`Target` 无凭证字段 |
| `elr/egress_service.go` | `newEgressManager` 构造 Manager 并解析 Target；`applyEgressProxyEnv` 向沙箱子进程注入 `HTTP_PROXY/HTTPS_PROXY/ALL_PROXY`；`appendEgressAudit` 写 `egress-audit.jsonl` | **`SetCredentials` 无生产调用方**——凭证注入能力已实现但未接线 |
| `elr/cac/cac.go` | 五态 + 七迁移；`nextSnapshot` 生成 `EgressPolicy`（OPEN 带 allowlist，非 OPEN 置 `DNSDeny`，ROOT_LOCK 置 `ManagementDeny`） | `EgressPolicy` 只有 5 个字段，无法承载规则列表 |
| `elr/cac_service.go` | `cacPolicyApplier.ApplyPolicy` 把 `cac.EgressPolicy` 逐字段映射为 `egress.Policy` 后调用 Manager | 同上，映射层需扩展 |
| `elr/sandbox_provider.go` | `SnapshotProvider` 仅 `Snapshot(containerID)` / `Rollback(snapshotID)` 两方法 | 无 ttl、无 fs-only、无"仅 full 可回滚"约束、无快照元数据 |
| `elr/sandbox_provider_windows.go` | `Capabilities` 已声明 L2 并列出 4 条缺失项 | 未显式声明"不具备 L4 硬件隔离"的结论句 |
| `cli/main.go`、`cli/cac.go` | `elr cac state/close/open/confirm/lock`，`open` 支持 `--allow` 逗号分隔 | 无规则文件入口 |

### 2.2 三个必须正视的缺口

1. **凭证注入未接线**：`SetCredentials` 仅出现在测试中，生产路径从未调用 → P2a 声称的"凭证注入"处于"能力已实现、链路未闭合"状态。
2. **HTTPS 只有 SNI 粒度**：不做 MITM 就看不到加密后的 method/path。Cube 用自签 CA 解决，ELR 明确不做 → 必须在审计与能力声明中**诚实标注**为 `connect_host_only`。
3. **快照契约过于单薄**：两方法签名无法表达 Cube 已验证的四要素，若不先定契约就写实现，后期必然返工。

---

## 三、工作包 A：出网策略语义升级（P2a 收尾）

**目标：** 把出网策略从"主机名单"升级为"有序规则集"，并闭合凭证注入链路。全部为纯 Go 逻辑，三平台共用，不新增任何平台专属依赖。

### A1 新增规则模型 `elr/egress/rule.go`

新增文件，定义以下类型（字段语义完全对齐 Cube 的 `Match`/`Action` 模型）：

```go
// Match 规则命中条件：出现的字段之间为 AND，未出现的字段视为通配。
type Match struct {
	Scheme string   // "http" / "https"，空=通配
	Port   int      // 目的端口，0=通配；非 0 时必须与 Scheme 同时出现
	SNI    string   // TLS ClientHello SNI，支持 *. 子域通配（不含 apex）
	Host   string   // HTTP Host，语义同 SNI
	Method []string // 列表内 OR，空=通配
	Path   string   // 精确匹配，或以单个 * 结尾的前缀匹配
}

// Action 命中后的动作。
type Action struct {
	Allow        bool
	InjectStrict bool         // 注入闸门失败时是否直接拒绝请求
	Inject       []Credential // 复用现有 Credential，扩展 Gates 字段
}

// Rule 一条有序规则。
type Rule struct {
	Name   string
	Match  Match
	Action Action
}

// RuleSet 有序规则集：先到先得，全部不命中则默认拒绝。
type RuleSet []Rule

// Request 一次出网请求的判定输入。
type Request struct {
	Scheme string
	Host   string
	Port   int
	Method string
	Path   string
	SNI    string
}

// Decide 返回是否放行、命中的规则名与可解释原因。
func (rs RuleSet) Decide(req Request) (allow bool, rule string, reason string)
```

**语义硬约束（逐条对齐 Cube，见评估报告 6.1）：**

- 规则顺序即优先级，第一条命中即决定结果，后续规则不再评估。
- 全部不命中 → 拒绝，原因 `default_deny`。
- `*.example.com` 只命中子域，**不命中** apex `example.com`（与 Cube 一致，避免"通配吃掉主域"）。
- `Path` 默认精确匹配，仅当以单个 `*` 结尾时按前缀匹配（`/v1/*` 命中 `/v1/chat`，不命中 `/v1`）。
- `Port` 非 0 而 `Scheme` 为空 → 视为非法规则，`Normalize` 阶段即报错（与 Cube 的"port 必须搭配 scheme"一致）。

**向后兼容要求：**

- `Policy` 的既有 5 个字段**不删除、不改类型**，保证 P1 已持久化的 `config.json` 与既有测试不受影响。
- `Policy` 增加 `Rules RuleSet` 字段（JSON 标签 `rules,omitempty`）。
- `Policy.Allows(host)` 保留原签名与原行为作为"主机级快速判定"：
  - `Rules` 为空 → 完全走原逻辑；
  - `Rules` 非空 → 退化为"存在任一 host 维度可命中的规则"，仅用于不携带完整请求上下文的调用点。
- `cac` 的 `Allowlist` 语法糖：`--allow a.com,b.com` 在映射阶段自动生成等效的 host-only 规则，追加在显式规则之后。这样 P1 的 CLI 与 HTTP 契约零改动即可工作。

### A2 代理接入规则判定（改 `elr/egress/proxy.go`）

| 位置 | 改动 |
|------|------|
| `handleForward` | 组装 `Request{Scheme:"http", Host, Port, Method, Path}` → `Decide` → 按结果放行/拒绝 |
| `handleConnect` | 只能拿到 `Host`/`Port`（无 MITM 看不到内层 method/path）→ 组装 `Request{Scheme:"https", Host, Port, SNI:Host}`，原因固定标注 `connect_host_only` |
| `decide` | 拆分为 `decide(req Request)`，保留薄封装以兼容既有单测调用点 |
| `Event` | 增加 `Scheme`、`Port`、`Path`、`Rule` 四个字段（JSON 新增字段，旧 `egress-audit.jsonl` 仍可混合读取） |
| `record` | 追加规则名与更细的拒绝原因（`default_deny` / `method_mismatch` / `path_mismatch` / `inject_gate_blocked`） |

**诚实披露要求：** CONNECT 隧道的审计事件必须带 `scheme=https` 与 `reason=connect_host_only`，不得让上层误以为做过方法级判定。

### A3 凭证注入闸门（改 `elr/egress/proxy.go` + `elr/egress/rule.go`）

Cube 的 `inject_gates` 解决的是"凭证被注到非预期上游"（重定向、域名混淆导致密钥外泄）。ELR 现有注入只校验 host，缺 scheme/port 维度。

| 改动项 | 内容 |
|--------|------|
| `Credential` 结构 | 增加 `Schemes []string`、`Ports []int`、`Strict bool` |
| `injectCredentials` | 注入前依次校验：scheme 命中 → host 精确/通配命中 → port 命中；任一不满足则**不注入** |
| 审计 | 闸门拦截时写事件 `reason=inject_gate_blocked`，事件体**不含凭证值**（沿用现有约束） |
| 严格模式 | `Strict=true` 时闸门失败直接拒绝请求（403）；默认 `false` 放行但不注入 |

**关键约束：** 凭证值仍然只在运行时从宿主环境变量读取，不落盘、不进沙箱、不进审计。

### A4 闭合凭证接线（新缺口修复）

这是 P2a 遗留的实质缺口，必须在 A 包内解决，否则 A3 的闸门没有对象可校验。

| 改动项 | 内容 |
|--------|------|
| 容器配置 | `config.json` 增加可选 `egress_credentials` 数组：`{host, header, env_var, schemes, ports, strict}` |
| `egress.Target` | 增加 `Credentials []Credential` 字段 |
| `elr/egress_service.go` | `newEgressManager` 的 resolve 回调从容器配置读取凭证并填入 `Target` |
| `elr/egress/manager.go` | `Apply` 在 `UpdatePolicy` 之前调用 `proxy.SetCredentials(target.Credentials)`；凭证变化随策略更新原子生效 |
| 缺失处理 | `env_var` 对应宿主环境变量为空时**不注入**并写审计 `reason=credential_missing`，不阻断请求 |
| 单测 | 覆盖"有凭证注入成功""env 缺失不注入""闸门拦截不注入""凭证值不出现在审计中"四类 |

### A5 CAC 与 API/CLI 暴露

| 层 | 改动 | 兼容性 |
|----|------|--------|
| `elr/cac/cac.go` | `EgressPolicy` 增加 `Rules []RuleDef`；`nextSnapshot` 在 OPEN 态携带规则；其余状态置空规则 | 原 5 字段不变 |
| `elr/cac_service.go` | `cacPolicyApplier.ApplyPolicy` 增加规则映射，并把 `Allowlist` 展开为等效 host-only 规则追加在末尾 | 映射逻辑扩展 |
| HTTP `POST /api/cac/open` | 请求体增加可选 `rules` 数组；无 `rules` 时行为与现在完全一致 | 旧调用方零影响 |
| CLI `elr cac open` | 保留 `--allow`；**新增** `--rule-file <path>` 读取 JSON 规则文件 | 只新增参数 |
| 校验 | 规则数上限（建议 64）、`path` 必须以 `/` 开头、端口 1–65535、`scheme` 仅 `http/https`、`port` 必须配 `scheme` | 失败即报错，不静默丢弃 |

**fail-closed 不变量：** 规则非法 → `ApplyPolicy` 返回错误 → CAC 事务不迁移 → 状态与 `revision` 保持不变。与 P1 已实现的语义完全一致，不得放松。

### A6 验收标准

| # | 验收项 | 判定方式 |
|---|--------|---------|
| A-1 | 七类匹配字段（scheme/port/sni/host/method/path + 组合 AND）全部按语义工作 | 表驱动单测，含边界：apex 不被 `*.` 命中、`/v1/*` 不命中 `/v1`、method 列表 OR |
| A-2 | 先到先得 | 单测：两条冲突规则，前者决定结果 |
| A-3 | 全不命中默认拒绝 | 单测：空规则集 + `DefaultDeny=true` |
| A-4 | 旧策略零回归 | P1 既有 CAC 单测全绿；`--allow` 路径行为不变 |
| A-5 | 凭证注入链路闭合 | 单测：配置凭证 → 命中规则 → 请求头被注入；审计无凭证值 |
| A-6 | 注入闸门拦截 | 单测：scheme/port 不符时 `inject_gate_blocked` 且未注入 |
| A-7 | CONNECT 诚实标注 | 单测：隧道事件 `reason=connect_host_only` |
| A-8 | fail-closed 保持 | 单测：非法规则导致事务不迁移，`revision` 不变 |
| A-9 | 两模块测试全绿 | `elr` 与 `cli` 分别 `go test -p 1 ./...` |
| A-10 | 三平台编译 | windows/amd64、linux/amd64、darwin/arm64 矩阵通过 |
| A-11 | Windows 实测 | 本地起 httptest 上游，验证：规则放行成功、method 不符被拒、path 前缀命中、审计文件含规则名 |

---

## 四、工作包 B：快照契约与实现骨架（P3）

**目标：** 先按 Cube 已验证的四要素把契约定死，再分平台实现，避免"接口单薄 → 实现返工"。

### B1 契约定稿（只扩展 `elr/sandbox_provider.go`）

新增**独立可选接口**，不改动现有 `SnapshotProvider` 的两个方法签名：

```go
// SnapshotMode 快照模式。
type SnapshotMode string

const (
	SnapshotModeFull   SnapshotMode = "full"    // 文件系统 + 进程/内存状态
	SnapshotModeFSOnly SnapshotMode = "fs-only" // 仅文件系统，恢复为冷启动
)

// SnapshotOptions 创建快照的参数。
type SnapshotOptions struct {
	Name       string
	Mode       SnapshotMode
	TTLSeconds int64 // 0 = 不过期
}

// SnapshotInfo 快照元数据。
type SnapshotInfo struct {
	ID        string
	Parent    string
	Container string
	Mode      SnapshotMode
	CreatedAt time.Time
	ExpiresAt *time.Time
	SizeBytes int64
	State     string // creating / ready / failed / expired
}

// SnapshotManager 扩展快照接口（实现方可选）。
type SnapshotManager interface {
	CreateSnapshot(containerID string, opts SnapshotOptions) (SnapshotInfo, error)
	RestoreSnapshot(snapshotID string) (containerID string, err error)
	RollbackTo(snapshotID string) error
	DeleteSnapshot(snapshotID string) error
	ListSnapshots(containerID string) ([]SnapshotInfo, error)
}
```

**语义四要素（照抄 Cube 已定义并被实测的规则）：**

1. **生命周期独立**：快照不随源沙箱销毁而失效（源容器删除后快照仍可派生新沙箱）。
2. **TTL 过期**：过期后不可用于创建或回滚；**已从该快照派生的沙箱继续正常运行**；物理回收需等引用释放。
3. **双模式**：`full` 可回滚；`fs-only` 只能派生（恢复为冷启动，进程全新），**不可回滚**。
4. **回滚约束**：仅 `full` 可回滚；回滚后容器 ID 不变；要求卷挂载与快照时一致，不一致即拒绝。

**命名约定**：快照 ID 前缀 `snap-`，模板 ID 前缀 `tpl-`，用户自定义名不得占用这两个前缀（与 Cube 一致，消除 ID 撞车）。

### B2 持久化（SQLite）

| 项 | 内容 |
|----|------|
| 新表 | `snapshots(id PK, container_id, parent_id, mode, state, path, size_bytes, created_at, expires_at)` |
| 索引 | `container_id`、`expires_at`、`parent_id` |
| 迁移 | 走既有 DAO 迁移入口，保持与现有 `sandboxes`/`sandbox_container_mappings` 同风格 |
| 一致性 | 快照记录写入与文件系统操作同一事务边界：先落 `creating` → 文件操作成功 → 更新 `ready`；失败置 `failed` 并回收半成品 |

### B3 分平台实现

| 平台 | 实现 | 失败处理 |
|------|------|---------|
| Linux | `reflink`（`FICLONE` ioctl）；启动时探测目标文件系统是否支持 | 不支持直接报错，不静默退化为全量复制 |
| Windows | 目录级 CoW 降级（首次全量 + 后续差异记录）；能力声明 `snapshot=partial` | 卷影副本（VSS）作为后续升级项，不在本阶段实现 |
| macOS | `clonefile`（APFS） | 非 APFS 卷直接报错 |

**诚实披露：** `Capabilities` 中标注 `full` / `fs-only` / `partial` 三档实际支持情况，不得把 Windows 的目录级降级描述为"完整快照"。

### B4 回收与引用

- 过期清理任务：扫描 `expires_at < now` 且无派生沙箱引用的记录 → 删除物理目录 → 置 `expired`。
- 派生引用：派生出的沙箱记录其 `parent_snapshot_id`；沙箱存活期间阻止物理回收。
- 手动删除：`DeleteSnapshot` 只匹配快照，不匹配同名模板别名（与 Cube 的行为对齐）。

### B5 验收标准

| # | 验收项 |
|---|--------|
| B-1 | 创建 full 快照 → 修改容器内文件 → 回滚 → 文件恢复原状且容器 ID 不变 |
| B-2 | fs-only 快照派生新沙箱：文件在、进程是新的；对该快照执行回滚被明确拒绝 |
| B-3 | TTL 过期后：不可创建、不可回滚；此前派生的沙箱仍可运行 |
| B-4 | 源沙箱删除后，快照仍可派生新沙箱 |
| B-5 | 卷挂载不一致时回滚被拒绝并给出明确原因 |
| B-6 | 快照 ID `snap-` 前缀与模板 `tpl-` 前缀互不误删 |
| B-7 | 平台不支持 CoW 时报错，不产生"看似成功"的快照 |
| B-8 | 快照指纹写入审计链（供 T3 域回溯） |

### B6 落地记录（2026-12-29）

**新增/修改文件**

| 文件 | 内容 |
|------|------|
| `elr/sandbox_provider.go` | 新增 `SnapshotMode`/`SnapshotOptions`/`SnapshotInfo`/`SnapshotManager`；`Capabilities` 新增 `SnapshotModes` |
| `elr/database/snapshot_dao.go` | `snapshots` + `snapshot_derived` 表与 DAO；`EnsureSnapshotSchema` 幂等建表 |
| `elr/database/schema.go` | `initDataSchema` 末尾调用 `EnsureSnapshotSchema`，迁移入口与既有表一致 |
| `elr/snapshot_service.go` | `SnapshotManager` 实现（生命周期、TTL、双模式、回滚约束、引用回收、指纹审计）；`NewDatabaseSnapshotStore`、`SnapshotManagerForRuntime` |
| `elr/snapshot_fs.go` | 平台无关原语：`copyTree`（降级/测试替身）、`dirSize` |
| `elr/snapshot_fs_{linux,darwin,windows}.go` | 平台克隆：FICLONE reflink / clonefile / 目录级全量复制（仅 fs-only） |
| `elr/sandbox_provider_{linux,darwin,windows}.go` | 能力声明与 Notes 按实测口径更新（Windows 标 partial） |
| `elr/snapshot_service_test.go` | 8 组单测覆盖 B-1..B-8 |
| `elr/go.mod` | `golang.org/x/sys` 由间接依赖转为直接依赖（linux/darwin 克隆原语使用） |

**与计划的偏差（均为新增，不改既有契约）**

1. `SnapshotManager` 增加第六个方法 `CleanupExpired(now time.Time) ([]string, error)`：B4 要求过期清理任务，若不放进接口，调用方拿不到回收入口。
2. 新增 `snapshot_derived` 表：B4 的“派生引用”需要落库，B2 原表无处记录派生关系。
3. `Capabilities` 的“full / fs-only / partial 三档”用 `SnapshotModes []string` 表达（空=不支持，只含 `fs-only`=partial 降级），不新增枚举字段。
4. 快照指纹与卷挂载签名写入旁路文件 `snapshots/<id>.snapshot.json`，不扩 `snapshots` 表字段（B5 回滚校验与 B8 指纹复核都读该文件）。

**已验证**

- `elr` / `cli` 两模块 `go test -p 1 ./...` 全绿；`go vet ./...` 通过。
- linux/amd64、darwin/arm64、windows/amd64 三平台编译矩阵通过。
- Windows 本机实测目录级降级路径：fs-only 创建 → 派生 → 文件在、config.json 容器 ID 改写为新沙箱；full 模式被 `ErrSnapshotModeUnsupported` 拒绝（B-7）。

**未验证/遗留**

- Linux reflink（XFS/btrfs + FICLONE）与 macOS clonefile 目前仅编译级验证；已补平台自检用例 `TestPlatformSnapshotFSRoundTrip`（按 `defaultSnapshotFS` 实际能力自适应走正例/负例）与 `.github/workflows/snapshot-matrix.yml`（ubuntu ext4 负例 / ubuntu+btrfs 正例 / macos APFS 正例），待推送触发后以 CI 日志作为真机证据。
- VSS 卷影副本、MicroVM 内存快照未实现；当前 `full` 只覆盖文件系统 + 容器配置，进程/内存状态待 L3/L4 后端接入后补齐。
- 快照能力尚未接入 HTTP/CLI 与 IPC；`SnapshotManagerForRuntime` 已提供生产接线入口，等控制面任务接线。（已由 B7 完成）
- 执行 `go fmt ./...` 时 Go 1.25 的 gofmt 顺带重排了 19 个既有文件的注释格式（仅格式，无逻辑改动），评审时可按“格式噪声”过滤。

### B7 控制面与事件级熔断落地记录（2026-12-29）

**新增/修改文件**

| 文件 | 内容 |
|------|------|
| `elr/snapshot_http.go` | 快照控制面：创建/列表/派生/回滚/删除/过期回收；`NetworkManager` 懒接线 `SnapshotManagerForRuntime`（新增字段，未改 `Platform`/`Runtime` 契约） |
| `elr/circuit_breaker.go` | 事件级熔断：`CircuitReason`/`CircuitPolicy`/`CircuitResult`，三段式 `Trip`（冻结 → 证据快照 → 回滚到 S₀）、`Observe` 自动触发、`circuit-audit.jsonl` |
| `elr/circuit_http.go` | 熔断控制面：`circuit/baseline`、`circuit/trip`、`circuit/state` |
| `elr/network.go` | 仅新增 `sync` 导入、三个快照缓存字段与 8 条路由注册 |
| `elr/cac_service.go` | `NewCACService` 末尾尽力注册熔断器（复用同一 CAC 服务冻结，不另起代理） |
| `elr/egress_service.go` | 出网审计回调追加 `CircuitBreaker.Observe`，未接线时静默跳过 |
| `elr/ipc/messages.go` | 新增 `sandbox.snapshot`、`sandbox.snapshot.{list,restore,delete,expire}`、`sandbox.rollback` 常量 |
| `cli/snap.go`、`cli/main.go` | `elr snap create\|list\|restore\|rollback\|delete\|expire\|baseline\|trip\|status`；`main.go` 只新增路由与帮助行 |
| `elr/snapshot_http_test.go`、`elr/circuit_breaker_test.go`、`elr/circuit_http_test.go` | 控制面与熔断单测（9 组） |

**关键语义**

1. 熔断顺序不可交换：冻结失败即终止（不取证、不动文件）；取证失败则不回滚（保住现场）；基线缺失或平台不支持回滚时保持冻结并标 `degraded`。
2. S₀ 定义：该容器最早一条 `ready` 的 `full` 快照；本次取证快照被显式排除，避免“回滚到证据”。
3. 自动触发：显式 deny 规则命中视为高危尝试立即熔断；其余出网拒绝按窗口计数（默认 1 分钟 5 次）达阈值触发；`allow`/`blocked` 不计数；触发在独立 goroutine 执行，代理判定路径不被克隆阻塞。
4. 未接线（数据库未就绪）时控制面返回 503，不伪装成功。

**未验证/遗留**

- 资源阈值突破、审计链异常两类事件仅有 `Trip` 入口（HTTP/CLI/内部调用），尚未接入资源监控采样与 P4 审计链自动触发。
- S₀ 基线需显式调用 `elr snap baseline`（避免改动冻结的容器启动路径），后续可在 P1 状态机迁移点挂钩。
- Windows 本机只支持 fs-only：熔断可冻结取证但无法原地回滚，实测走 `degraded` 分支。

---

## 五、工作包 C：L4 CubeProvider（算力中心，规划期）

**目标：** 算力中心端的硬件级隔离复用 CubeSandbox，但**以 API 对接为主，不把 Cube 代码嵌入 ELR 进程**。

### C1 集成方式决策

| 方案 | 评价 | 结论 |
|------|------|------|
| Fork Cube 源码改造 | 可行（Apache-2.0），但引入 Rust + Lua/OpenResty + MySQL/Redis/MinIO 异构栈，运维成本与 ELR 纯 Go 栈差异过大 | ✗ |
| 进程内嵌 hypervisor | 需跨语言 FFI，崩溃隔离性差 | ✗ |
| **通过 Cube 的 E2B 兼容 REST API 对接** | ELR 只做客户端适配，Cube 独立部署独立运维；ELR 侧无新增语言依赖 | ✓ 采用 |

### C2 实现位置与接口

| 项 | 内容 |
|----|------|
| 位置 | `elr/platforms/cube/`（独立包，仅 linux build tag），避免与 `elr` 包循环引用 |
| 实现接口 | `SandboxProvider` + `EgressProvider` + `SnapshotManager`（工作包 B 的接口） |
| 能力声明 | 探测 `/dev/kvm`、XFS reflink、eBPF、内核 ≥5.10 全部满足才声明 L4；任一不满足即降级到 L3 并写明缺失项 |
| 配置 | Cube API 地址、模板 ID、超时、重试；凭证不进配置文件，走宿主环境变量 |

### C3 语义映射

| ELR 概念 | Cube 对应 | 注意 |
|---------|----------|------|
| CAC 五态 | 出网规则集（`Match`/`Action`） | 我的规则模型与 Cube 同构，映射近乎 1:1 |
| `DefaultDeny` | 规则兜底拒绝 | 必须确认 Cube 侧"无规则命中即拒绝"是默认行为 |
| 凭证注入 | CubeEgress `Action.inject` | 二者可择一：ELR 本地代理注入，或用 CubeEgress 注入。**优先 ELR 本地代理**，保持凭证信任根在 ELR |
| `SnapshotModeFull` | Cube full 快照 | 语义一致 |
| `SnapshotModeFSOnly` | Cube `fs-only` | 语义一致 |
| 回滚约束 | Cube 回滚四约束 | 直接复用 |
| 隔离等级 | MicroVM（独立 Guest Kernel） | 即 L4 |

### C4 必须单列的运维成本

| 成本项 | 说明 |
|--------|------|
| 中间件 | MySQL、Redis、MinIO 三件套常驻 |
| 宿主要求 | XFS 独立分区 ≥50GB、`/dev/kvm`、root |
| 模板流水线 | 必须预构建模板（`tpl create-from-image`），不能拿裸镜像直接跑 |
| 版本锁定 | Cube 迭代快（评估时 v0.9.0），需锁定目标版本并维护升级回归清单 |
| K8s | 可选，非前置；但规模化多节点时会产生 K8s 相关成本 |

### C5 API 兼容性自测清单（不可假设一致）

Cube 官方明确"E2B 兼容不等于行为一致"，以下语义必须逐项实测后才能接入：

1. 模板创建与删除
2. 文件上传/下载
3. 命令执行与超时
4. 沙箱创建/暂停/恢复
5. 快照创建/派生/回滚
6. 网络规则生效时机
7. 错误码与错误体结构

### C6 验收标准

| # | 验收项 |
|---|--------|
| C-1 | `elr sandbox capability` 在算力中心节点输出 L4，并列出探测依据 |
| C-2 | CAC 五态在 L4 端到端可用：OPEN→CLOSED→INCUBATING→ROLLING_BACK→CLOSED |
| C-3 | 规则级放行/拒绝在 MicroVM 内生效，审计贯通 |
| C-4 | 快照创建 → 派生 → 回滚全链路可用 |
| C-5 | 凭证不出现在 MicroVM 内（`env` 与环境变量检查） |
| C-6 | 个人端（L2/L3）与算力中心端（L4）共用同一套 HTTP API 与 IPC，无分支逻辑泄漏到控制面 |

---

## 六、工作包 D：能力披露与口径治理（贯穿）

**目标：** 让"当前到底有多强的隔离"这件事在任何输出里都不含糊。

### D1 `Capabilities` 增补字段（`elr/sandbox_provider.go`，只加字段）

| 新字段 | 含义 |
|--------|------|
| `HardwareIsolation bool` | 是否具备独立 Guest Kernel（即真正 L4） |
| `EgressGranularity string` | `host` / `host+path` / `host+path+method` / `l7`，如实反映规则模型能力 |
| `SnapshotModes []string` | 实际支持的模式集合：`full` / `fs-only` / `partial` |
| `ConnectTunnelLimited bool` | 是否因不做 MITM 而只能按主机粒度管 HTTPS |

### D2 CLI 输出强化（`cli/main.go` 的 `sandbox capability` 分支）

在现有输出后追加结论段：

```
隔离结论：当前平台不具备硬件级隔离（L4）；L4 仅 Linux + KVM 算力中心节点可提供。
出网粒度：host+path+method（HTTPS 隧道受限于 host/SNI 粒度，未做 TLS 解密）。
快照能力：未接入（P3 交付后更新）。
```

### D3 文档口径规则

1. 性能数据分表：**算力中心 L4** 与 **个人端 L2/L3** 必须分开列，禁止混用。
2. 专利实施例只引用 L4 实测值；个人端数据不得用于隔离强度主张。
3. 引用 Cube 官方数值时必须标注条件（裸金属 + 热池 + 单机 K8s 无关）。

### D4 验收标准

| # | 验收项 |
|---|--------|
| D-1 | 三平台 `elr sandbox capability` 输出的等级、粒度、快照能力与实际实现一致 |
| D-2 | Windows 明确输出"不具备 L4"及原因，不含模糊表述 |
| D-3 | 任一对外文档中的性能数值可追溯到平台与测试条件 |

---

## 七、阶段映射与依赖顺序

| 工作包 | 归属阶段 | 前置依赖 | 说明 |
|--------|---------|---------|------|
| A | P2a 收尾 | 无 | 纯 Go，三平台可测，Windows 本机即可全量验证 |
| D1/D2 | P2a 收尾 | A | 规则模型落地后，能力披露才能如实填写粒度 |
| B | P3 | 无（可与 A 并行） | 契约先行，实现分平台；Windows 走目录级降级 |
| C | L4 规划期 | B（契约定稿） | Cube 集成必须复用 B 定的 `SnapshotManager` 语义 |
| D3 | 贯穿 | 无 | 文档侧规则，随各阶段产出同步执行 |

**执行顺序建议：A → D1/D2 → B → C → D3 收尾。** 理由：A 能在当前 Windows 环境完整验证并立即补上真实安全缺口；B 的契约决定 C 的接口形态，必须先定。

---

## 八、验收与回归矩阵

| 工作包 | Windows | Linux | macOS | 验证方式 |
|--------|---------|-------|-------|---------|
| A 规则判定 | 真实运行 | 交叉编译 + 单测 | 交叉编译 + 单测 | `go test -p 1 ./...` + 本机 httptest |
| A 平台下发 | 真实防火墙（需管理员） | nftables（需 root） | seatbelt 静态 | 单测 + 平台实测（Linux 待真机） |
| B 快照 | 目录级降级实测 | reflink（待真机） | clonefile（待真机） | 单测 + 文件一致性校验 |
| C Cube 集成 | 不适用 | 算力中心节点实测 | 不适用 | C5 兼容性清单全项 |
| D 能力披露 | 真实输出 | 交叉编译 | 交叉编译 | `elr sandbox capability` 输出比对 |

**统一回归门槛：** `elr` 与 `cli` 两个模块分别执行 `go test -p 1 ./...` 通过；三平台编译矩阵通过；Windows 实测无残留（规则撤销、代理关闭、容器删除后无残留防火墙规则与监听端口）。

---

## 九、风险与缓解

| # | 风险 | 影响 | 缓解 |
|---|------|------|------|
| R1 | 规则模型变复杂导致"该通的被拒"，用户排查困难 | 可用性下降 | 每条审计事件带 `rule` 名与可解释 `reason`；`--allow` 语法糖保持最简路径可用 |
| R2 | 误以为 HTTPS 也做了 method/path 级管控 | 安全认知偏差 | 审计固定标注 `connect_host_only`；`Capabilities.ConnectTunnelLimited` 如实声明；文档明确 |
| R3 | Windows 无 reflink，目录级降级性能差且占空间 | 快照体验差 | 能力标 `partial`，文档说明"完整快照需 Linux/macOS" |
| R4 | 凭证漏配导致业务静默失败 | 排障成本 | `credential_missing` 显式审计；配置校验阶段提示宿主环境变量未设置 |
| R5 | Cube 版本漂移导致集成失效 | L4 端不可用 | 锁定目标版本 + C5 自测清单纳入升级回归 |
| R6 | 引入 Cube 后运维复杂度上升 | 算力中心成本 | 仅 L4 使用；个人端零依赖；C4 成本单列 |
| R7 | 快照契约先行但实现滞后，出现"声明支持实际不支持" | 信任损伤 | `Capabilities.SnapshotModes` 由实现方填实际值；未实现即列空 |
| R8 | 触动冻结条款导致控制面回归 | 架构破坏 | 全部改动限于新增文件/新增字段/新增可选接口；改动前对照附录 B 逐条核对 |

---

## 十、交付物清单

| 工作包 | 新增文件 | 修改文件 |
|--------|---------|---------|
| A | `elr/egress/rule.go`、`elr/egress/rule_test.go` | `elr/egress/policy.go`、`elr/egress/proxy.go`、`elr/egress/manager.go`、`elr/egress_service.go`、`elr/cac/cac.go`、`elr/cac_service.go`、`cli/cac.go`、`cli/main.go`（仅新增参数与帮助行） |
| B | `elr/snapshot*.go`、平台实现文件、`snapshots` 表迁移脚本 | `elr/sandbox_provider.go`（仅新增类型与接口）、DAO 迁移入口 |
| C | `elr/platforms/cube/*.go` | `elr/sandbox_provider_linux.go`（能力探测接入 L4 判定） |
| D | 无 | `elr/sandbox_provider.go`（新增字段）、`elr/sandbox_provider_{windows,linux,darwin}.go`（填值）、`cli/main.go`（输出强化） |

**文档交付：** 各工作包完成后，按既有惯例追加到 `docs/20261228_ELR_CrossPlatform_Sandbox_Development_Plan.md` 的对应阶段条目与 `docs/20261228_ELR_Container_Development_Report.md` 的迭代记录中。

---

## 附录 A：规则语义对照表（Cube → ELR）

| 维度 | CubeSandbox | ELR 落地 | 差异 |
|------|-------------|---------|------|
| 规则结构 | `Rule{name, match, action}` | `Rule{Name, Match, Action}` | 一致 |
| 匹配字段 | scheme / port / sni / host / method / path | 同 | 一致 |
| 字段关系 | 多字段 AND，缺省通配 | 同 | 一致 |
| method | 列表内 OR | 同 | 一致 |
| path | 精确，或以单个 `*` 结尾前缀 | 同 | 一致 |
| 通配 | `*.example.com` 命中子域不含 apex | 同 | 一致 |
| 优先级 | 先到先得 | 同 | 一致 |
| 兜底 | 全不命中默认拒绝 | 同 | 一致 |
| port 约束 | 必须与 scheme 同时出现 | 同（`Normalize` 阶段校验） | 一致 |
| 凭证注入 | 规则命中后 `Inject(secret, format)` + `inject_gates` 校验 | 规则命中后注入 + scheme/host/port 三重复核 | ELR 值取自宿主环境变量，无 `${SECRET}` 模板语法 |
| HTTPS 内容级判定 | 自签 CA + MITM，可见 method/path | **不做 MITM**，只能 host/SNI 粒度，显式标注 | 有意的能力差异 |
| 拦截实现 | eBPF + TPROXY + OpenResty | 平台防火墙封堵非回环 + 回环代理裁决 | 有意的实现差异 |

## 附录 B：冻结条款逐条核对

| 冻结项 | 本计划是否触碰 | 核对说明 |
|--------|--------------|---------|
| `elr/runtime.go` 的 `Platform` 接口 | 否 | 全部新能力走 `SandboxProvider` 与可选接口 |
| `Runtime` 结构体字段 | 否 | 未新增/删除字段需求 |
| `Config` 既有字段 | 否 | 新增配置均为可选（`egress_credentials`、规则文件路径） |
| Windows 隔离降级逻辑（只可扩展） | 否 | 不改降级链，只在 `Capabilities` 增补字段 |
| `elr/runtime.go` 平台接口签名 | 否 | `SnapshotProvider` 原两方法保留，扩展走新增独立接口 |
| `cli/main.go` 只新增 | 是（符合） | 仅新增 `--rule-file` 与 capability 输出段落 |
| P1 CAC 七迁移与 fail-closed 事务 | 否 | 策略对象扩展，迁移表与事务顺序不变 |

---

*本计划为实施方案文档，所有改动点均已定位到具体文件与函数。执行时以"验收标准"为完成定义，不以代码行数或阶段时长衡量进度。*

*计划内容须经碳基终审（X54 先生）确认后方可进入实现；GitHub 提交仍按既有门控，未获明确通知前不执行 commit / push。*
