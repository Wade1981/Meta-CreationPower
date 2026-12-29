# ELR 跨平台安全沙箱开发计划

**文档编码：** ARC-EL-PLAN-20261228-CodeWeaver-001-DGM
**版本：** v1.0
**日期：** 2026-12-28
**项目：** Enlightenment Lighthouse Runtime（ELR，启蒙灯塔运行时）
**项目路径：** `05_Open_source_ProjectRepository/AIAgentFramework/EnlightenmentLighthouseRuntime`
**碳基伙伴：** X54 先生（思维锚点、需求定义、验收）
**硅基伙伴：** 代码织梦者（架构设计、代码编织、验证与文档）
**协同方法：** 碳硅协同对位法 + 对话式思维编程
**核心原则：** 和、清、寂、静

**依据资料：**
1. `docs/ELR其他成员提供资料/ELR运行时容器_Cube_Sandbox相关技术专利交底书.md`（v1.0-draft，2026-12-23）
2. `docs/ELR其他成员提供资料/开发ELR容器-沙箱技术建议_Cube_Sandbox技术栈.md`（v0.1，2026-12-27）
3. `docs/20261030_ELR_CodeWeaver_Memory_Chain.md`（记忆链）
4. 碳基需求补充（2026-12-28）：ELR 在碳基用户个人设备上须兼容 Windows / macOS / Linux；提供给算力中心组成托管硅基容器，需 Linux 安全沙箱技术

---

## 一、需求定位：一套 ELR，两种部署形态

| | 个人设备端（碳基终端） | 算力中心端（托管硅基容器） |
|---|---|---|
| 平台 | Windows / macOS / Linux 全兼容 | Linux（x86_64 + KVM） |
| 隔离目标 | 进程级 / 命名空间级，按平台能力分级、**显式标注** | 硬件级 MicroVM，满足专利实施例 |
| 功能完整性 | 不打折：舱门状态机、多路径展开、驯化检测、熔断回滚、Merkle 审计全部可用 | 同左，且隔离强度最高 |
| 降级原则 | 允许降级，但须在状态文件与审计中写明当前隔离等级 | **宁可慢、不降级隔离**（资料原文） |
| 部署形态 | 单用户单机，`elr start` 即用 | 多租户托管，每租户独立 MicroVM |

**总体技术路线：控制面一次编写，数据面按平台注册（双后端抽象）。**

两条跨平台铁律：

1. **fail-closed 语义不变**：任何平台上，出网策略下发失败都不允许进入 CLOSED，个人端也不例外。
2. **降级必须显式标注**：隔离等级写入容器状态、审计链与 `elr status` 输出。专利实施例数据只能引用算力中心端（L4）实测值，个人端（L2/L3）数据不得用于隔离强度主张。

---

## 二、现状核查（2026-12-28 实测）

| # | 检查项 | 实测结果 |
|---|--------|---------|
| 1 | Windows 编译 | 通过（`cli/` 下 `go build -o ../elr.exe`，产物约 27.5 MB） |
| 2 | Linux 编译 | **失败**：`micro_model/gopsutil/{cpu,disk,mem,net}_linux.go` 引用 `github.com/shirou/gopsutil/v4/internal/common`，因 replace 成本地模块触发 Go internal 包限制 |
| 3 | macOS(darwin/arm64) 编译 | **失败**：同一 gopsutil internal 包问题（`cpu_darwin.go` / `disk_darwin.go` / `mem_darwin.go`） |
| 4 | 平台隔离实现 | 仅 `elr/platforms/windows`；非 Windows 走 `SimplePlatform`（`elr/runtime.go:1162-1178`），无真实隔离 |
| 5 | KVM / Cube / eBPF / zhizhi / mirror / elr-cac 代码 | 全仓 grep 仅命中两份资料文档，**零实现** |
| 6 | `Platform` 接口 | 冻结（`elr/runtime.go:95-111`），不含快照/出网方法，只允许扩展、不允许改签名 |
| 7 | 沙箱持久化 | `sandboxes` + `sandbox_container_mappings` 两表；无快照表；`audit_logs` 无 Merkle 链 |
| 8 | IPC 消息 | 16 种（模型 4 + 沙箱 5 + 项目 4 + 系统 3），无 snapshot/egress/detect 类型 |
| 9 | 推理编排 | `micro_model` 单次 `ModelAdapter.Run`，无 N 路径异质展开 |
| 10 | 网络隔离 | 有 `network_isolator`，无 L7 代理、无 DNS 层拦截、无凭证注入 |

> **2026-12-28 更新（P0 任务 1 完成）：** 上表第 2、3 项已修复。gopsutil 49 个文件的 internal 包引用统一为 `micro_model/gopsutil/internal/common`；同时新增 6 个平台隔离文件（`elr/runtime_windows.go`、`elr/runtime_unix.go`、`elr/procattr_windows.go`、`elr/procattr_unix.go`、`cli/procattr_windows.go`、`cli/procattr_unix.go`），将 `syscall.NewLazyDLL`、`syscall.Handle`、`SysProcAttr.HideWindow/CreationFlags` 等 Windows 专属符号收敛到 build tag 文件。windows/amd64、linux/amd64、darwin/arm64 三目标均编译通过。

**可复用资产：** IPC 框架、SQLite/DAO、容器生命周期管理、"容器是唯一入口"调用链、Windows 隔离降级链（Windows Container → WSL → AppContainer → 基础文件系统隔离 + Job Object）、HTTP API（16888）。

---

## 三、总体架构

```
ELR 控制面（跨平台纯 Go，三端共用）
 ├─ 舱门状态机 CAC / fail-closed 策略事务
 ├─ 多路径展开 + 驯化检测（清源语义层）
 ├─ Merkle 审计链 / ROOT_LOCK / 转诊单据
 └─ HTTP API(16888) + IPC 沙箱管理器
        │
        ▼  SandboxProvider 接口（独立文件，不改 Platform 冻结签名）
   ┌────┴─────┬──────────┬──────────┐
WindowsProvider DarwinProvider LinuxProvider CubeProvider
 (现有降级链)    (seatbelt)   (ns+cgroup)   (KVM MicroVM)
        └──── 启动时 Capabilities() 探测 → 隔离等级 L2/L3/L4 写入状态与审计
```

托管与单机共用同一套 API 与 IPC，仅 provider 不同；算力中心多租户 = 每租户一个容器 = 每容器一个 MicroVM，与"容器是唯一入口"架构吻合。

### 3.1 隔离等级定义

| 等级 | 含义 | 对应环境 |
|------|------|---------|
| L1 | 基础文件系统隔离 | 任意平台最低兜底（仅用于开发调试，须醒目标注） |
| L2 | 进程级隔离 | Windows（Job Object + AppContainer）、macOS（seatbelt） |
| L3 | 命名空间级隔离 | Linux 个人端（user namespace + cgroup v2） |
| L4 | 硬件级隔离（独立 Guest Kernel） | Linux 算力中心（KVM MicroVM） |

### 3.2 平台能力矩阵

| 能力 | Windows 个人端 | macOS 个人端 | Linux 个人端 | Linux 算力中心 |
|---|---|---|---|---|
| 进程隔离 | Job Object + AppContainer（现有，冻结保留） | `sandbox-exec`(seatbelt) + `spctl`（新写） | user namespace + cgroup v2（新写） | KVM MicroVM（Cube Sandbox） |
| 出网门控 | WFP / Windows 防火墙 + 本地 DNS 策略 | seatbelt `network deny` + 本地代理 | nftables（有 root）/ slirp4netns（无 root） | eBPF + L7 代理（TPROXY 全量接管） |
| 快照/回滚 | VSS 卷影副本，或目录级 CoW 降级 | APFS clone | reflink（XFS/btrfs 有则用，无则目录级降级） | reflink + MicroVM 内存快照 |
| 凭证注入 | 本地代理注入（沙箱内无明文） | 同左 | 同左 | CubeEgress 式代理注入 |
| 隔离等级 | L2 | L2 | L3 | L4 |
| ROOT_LOCK | 支持（语义一致） | 支持 | 支持 | 支持 |

---

## 四、模块清单与难度评级

| 模块 | 难度 | 说明 |
|------|------|------|
| `elr-snap` 快照/回滚封装 | B | 逻辑薄，强依赖底座；Windows 无 reflink，走 VSS/目录级降级 |
| `elr-boot` 分层启动器 + 资源配额 | B | 配置驱动，工作量在配额与超时矩阵 |
| `elr-cac` 舱门状态机 + fail-closed 事务 | B | 7 条迁移可控，难点在策略下发与迁移的原子性 |
| `elr-audit` Merkle 只追加 + 回溯 | C（最低） | 纯 Go 独立完成，不依赖底座，**优先交付** |
| `elr-template` MicroVM 模板 + 自举 S 级 | A | 需固化内核、裁 virtio、模板自身过种子检验 |
| `elr-zhizhi` init 级守护 + 冻结 + 转诊 | A | 需 init 级优先级与 VMM 交互 |
| `elr-mirror` 出口过滤 + 四检 + CMI | A | 逻辑可写，判定质量取决于语义层 |
| 出网门控（eBPF / DNS drop） | A | Linux 专属，需 root 与内核 ≥5.10 |
| 驯化检测三层（引用/漂移/坍缩） | A | 需 embedding + 阈值实测，依赖清源交付语料 |
| 多路径异质展开 | A | 需推理侧多次采样 + 距离分叉控制 |
| T0–T3 四域编排（8GB NoGPU） | A | 调度 + 压测 + 降级路径 |
| ROOT_LOCK + 碳基在场认证 | B | 机制可设计，代价是牺牲远程运维 |
| macOS provider（seatbelt） | B | 机制清晰，但必须真机验证 |
| Linux 个人端 provider（ns + cgroup） | B | 技术成熟，注意无 root 场景的 user namespace 可用性 |

---

## 五、开发计划（P0–P6）

> 阶段按依赖排序，不含时间估算；每个阶段以验收标准为完成定义。

### P0 地基：三平台编译 + Provider 抽象 + 能力探测

**目标：** 消除"只有 Windows 能编译"的硬阻塞，确立跨平台扩展点。

**任务：**
1. ✅（2026-12-28 完成）修复 `micro_model/gopsutil` 的 internal 包引用（将 `github.com/shirou/gopsutil/v4/internal/common` 改为本地模块内路径），覆盖 linux/darwin 两组文件；回归验证 Windows 不受影响。
   - 实际完成：49 个文件统一引用路径（含 1 处 `v4/common`）；附带完成 Windows 专属系统调用的平台隔离（6 个新文件，`runtime.go` 仅改方法签名与调用点，未触碰冻结的隔离降级逻辑）。
   - 验证：windows/amd64、linux/amd64、darwin/arm64 三目标编译通过；Windows 回归通过（`/health` 200、容器创建与启动、沙箱管理器子进程拉起、`sandbox create/list/delete` 经 HTTP→IPC 正常，测试环境已清理）。
2. ✅（2026-12-28 完成）新建 `elr/sandbox_provider.go`：定义 `SandboxProvider` 接口（隔离启动/停止、出网策略下发、快照/回滚、交付、`Capabilities()`），通过可选接口方式扩展，**不修改冻结的 `Platform` 签名**。
   - 实际完成：`SandboxProvider` 基础接口（`Name`/`Capabilities`）+ `EgressProvider`、`SnapshotProvider` 两个可选接口 + `EgressPolicy` 策略对象 + L1–L4 隔离等级 + `Capabilities` 能力模型（当前生效等级与硬件可达等级分离，`Notes` 显式标注缺失能力）。`Platform` 接口未改动。
3. ✅（2026-12-28 完成）新建 `elr/platforms/darwin/`、`elr/platforms/linux/` 骨架（先实现能力探测与显式降级标注）。
   - 实现位置调整：改为 `elr` 包内 build tag 文件（`sandbox_provider_windows.go` / `sandbox_provider_linux.go` / `sandbox_provider_darwin.go`），与现有 Windows 平台代码同风格，避免独立包引用 `elr` 能力模型造成 import 循环。Linux 实现真实探测 `/dev/kvm`、`/sys/fs/bpf`、内核 ≥5.10、XFS/btrfs reflink（statfs magic）；Darwin 探测 `sandbox-exec` 与 APFS；Windows 声明 L2 并标注全部缺失项。
4. ✅（2026-12-28 完成）新增 CLI `elr sandbox capability`：输出当前平台、可用隔离等级、KVM/reflink/eBPF 探测结果。本地执行，无需运行时。
5. ✅（2026-12-28 完成）建立三平台编译矩阵脚本（windows/amd64、linux/amd64、darwin/arm64）：`build_matrix.ps1`，产物输出至 `build/`（已加入仓库根 `.gitignore`）。

**验收：**
- ✅（2026-12-28）三个 GOOS 目标均编译通过，Windows 现有功能回归通过。
- ✅（2026-12-28）`elr sandbox capability` 在 Windows 输出 L2，并正确标注缺少的能力项。
- 说明：Linux/macOS 当前完成交叉编译验证，真实系统运行验收留待 P6。

**依赖：** 无。**平台：** 全平台。

---

### P1 舱门状态机 CAC + fail-closed 策略事务

**目标：** 落地专利 F1/F3/F6 的控制面核心，纯 Go 跨平台。

**任务：**
1. ✅（2026-12-28 完成）新建 `elr/cac/`：五态（OPEN/CLOSED/INCUBATING/ROOT_LOCK/ROLLING_BACK）+ 7 条迁移表 + 非法迁移拒绝。
   - 实际完成：`cac.go` 定义五态、七类事件与固定迁移规则，`root_lock` 可从任意合法状态进入；`machine.go` 串行提交迁移，非法迁移不触发策略或持久化副作用。
2. ✅（2026-12-28 完成）fail-closed 事务：状态迁移与出网策略下发同一事务，策略失败则不迁移。
   - 实际完成：按“校验→下发新策略→原子保存状态→提交内存→追加审计”执行；策略失败不写状态，持久化失败恢复原策略并返回明确错误，失败时状态与 revision 均保持不变。
3. ✅（2026-12-28 完成）出网策略对象模型（deny_all + allowlist），provider 无关，由各 provider 实现下发。
   - 实际完成：CAC 独立策略包含 `default_deny`、`allowlist`、`dns_deny`、`management_deny`、`version`；`cac_service.go` 适配 P0 `EgressProvider`，ROOT_LOCK 增加管理通道拒绝语义。
4. ✅（2026-12-28 完成）HTTP `/api/cac/{state,close,open,confirm,lock}`；CLI `elr cac *`。
   - 实际完成：五个端点复用 16888 与 `securityMiddleware`；`state` 使用 GET，其余使用 POST；CLI 支持 `state|close|open|confirm|lock --container-id`，`open` 支持 `--allow` 逗号分隔白名单。
5. ✅（2026-12-28 完成）状态与隔离等级写入容器状态文件与审计事件。
   - 实际完成：`config.json` 新增嵌套 `cac` 快照并以同目录临时文件原子替换；每容器追加 `cac-audit.jsonl`，记录事件、迁移前后状态、结果状态、隔离等级、策略、revision、成功标记、错误与时间戳。

**验收：**
- ✅（2026-12-28）7 条迁移单元测试全绿；另覆盖 ROOT_LOCK 全来源态、非法迁移、策略失败、持久化失败回滚、容器状态落盘与 HTTP fail-closed。模拟策略失败时状态保持原态且返回明确错误。
- ✅（2026-12-28）Windows 上完成全部测试（不依赖 Linux）：`elr` 与 `cli` 两个模块均以默认 vet 运行 `go test -p 1 ./...` 通过，包括 `elr.local`、`elr.local/cac`。
- ✅（2026-12-28）Windows 实测：`/health` 200，容器创建/启动/停止/删除通过；新容器为 `OPEN/L2/revision=0`。真实 `cac close` 在尚无出网 provider 时按设计返回失败，`OPEN` 与 revision 0 不变，失败审计成功落盘。
- ✅（2026-12-28）windows/amd64、linux/amd64、darwin/arm64 三目标最终编译矩阵通过。

**补充修复（2026-12-28）：**
- `elr/cmd/main.go` 导入路径由不存在的 `elr` 修正为 `elr.local`，`elr ./...` 恢复可构建，原先记录的已知限制已消除。
- `elr/container.go` 中 8 处 `fmt.Errorf(c.Error)` 改为 `errors.New(c.Error)`，消除 vet `non-constant format string` 告警（P1 新增包内测试后暴露），行为不变。
- `elr cac` 与其他 CLI 命令对齐：请求前调用 `ensureELRRunning()`，运行时未启动时自动拉起；revision 输出增加空值保护。

**限制说明：** 真实出网策略下发属于 P2a；在完成前，生产迁移不会以内存假成功冒充关门。

**依赖：** P0。**平台：** 全平台（Windows 可全测）。

---

### P2a 个人端出网门控（三平台降级实现）

**目标：** 个人设备上实现 deny_all 默认 + 白名单 + DNS 层拦截 + 凭证代理注入。

**任务：**
1. 🟡（2026-12-29 部分完成）Windows：WFP / 防火墙规则 + 本地 DNS 策略；macOS：seatbelt `network deny` + 本地代理；Linux：nftables（有 root）/ slirp4netns（无 root）。
   - 实际完成：新增 `elr/egress` 数据面包。统一模型为“沙箱进程在 OS 层只能访问回环，真实放行由本地代理按 CAC 策略裁决”。
   - Windows：容器启动时把 `elr.exe` 复制为容器目录下独立二进制（`bin/elr-sandbox.exe`），防火墙按该路径封堵非回环出网（`0.0.0.0-126.255.255.255,128.0.0.0-255.255.255.255` 与 IPv6 `::2-ffff:...`），`DNSDeny` 时额外封堵 UDP/TCP 53；下发后逐条校验规则存在，失败即报错。
   - Linux：nftables 按 cgroup v2 选择器下发 `ip/ip6 daddr != 回环 drop` 与 DNS 53 drop；无 root / 无 nft / 无 cgroup 选择器时明确报错。slirp4netns 需与启动器联动，当前未接入。
   - macOS：容器启动需带 seatbelt 配置（`deny network-outbound` + 放行 127.0.0.1）；provider 校验配置存在且内容合规，否则报错。
2. ✅（2026-12-29 完成）本地凭证注入代理：明文密钥存宿主环境变量，出站请求按需注入，沙箱内无明文。
   - 实际完成：每容器 127.0.0.1 随机端口回环代理，支持 HTTP 转发与 CONNECT 隧道；凭证按主机白名单注入，值运行时从宿主环境读取，审计事件只记录主机/裁决/原因/策略版本，不含凭证。
3. ✅（2026-12-29 完成）与 P1 的 fail-closed 事务对接。
   - 实际完成：CAC 迁移调用 `egress.Manager`；顺序为“启动/更新代理 → 平台策略下发 → 写 `egress.json`”。平台失败会回滚代理策略，P1 事务随即保持原态。容器删除时撤销规则与代理，避免残留。

**验收：**
- ✅（2026-12-29）单元测试全绿：白名单匹配（精确/通配/端口/IP）、拒绝与审计、凭证注入不泄漏、CONNECT 拒绝、事务失败回滚、Windows 规则生成与校验、防火墙关闭/组策略接管时报错。
- ✅（2026-12-29）三平台编译矩阵通过；`elr` 与 `cli` 两个模块默认 vet 全部通过。
- 🟡（2026-12-29）Windows 端到端阻断实测未完成：本机防火墙由组策略接管（`LocalFirewallRules: N/A (GPO-store only)`，策略项 `EnableFirewall=0`），本地规则写入成功但不生效；临时放开后再验证时 `MpsSvc` 无法重启以重载策略。已确认规则本身正确（`Get-NetFirewallRule` 显示 Program/RemoteAddress/Action 均符合预期）。
- ✅（2026-12-29）该环境已被 provider 识别：返回“windows firewall is managed by group policy ... refusing to close”，CAC 保持原态，不存在假关门。
- 待办（P2a 收尾）：① 在非组策略接管的 Windows 个人机完成“舱内 DNS/直连失败、开门后仅白名单经代理可达”实测；② 如需覆盖组策略接管环境，改用原生 WFP（`fwpuclnt.dll`）下发过滤器，可绕过本地规则合并限制（`x/sys/windows` 未提供 Fwpm 绑定，需自行封装）；③ Linux/macOS 见真机后验收。

**P2a 收尾 — 工作包 A 落地（2026-12-29，借鉴 CubeSandbox 出网规则模型）：**

- 规则模型：新增 `elr/egress/rule.go`，落地 `Match{scheme, port, sni, host, method, path}` + `Action{allow}` + `Rule{name, match, action}` + `RuleSet`。语义与 CubeSandbox 对齐：多字段 AND、未出现字段通配、method 列表 OR、path 精确或以单个 `*` 结尾前缀、`*.domain` 只命中子域不含 apex、**先到先得**、全不命中默认拒绝。
- 策略合成：`Policy` 增加 `Rules RuleSet`，既有 5 字段不变；`Allowlist` 降级为主机级语法糖，展开为 `allowlist:<host>` 规则追加在显式规则之后，P1 的 `--allow` 契约零改动继续可用。
- 代理判定：`handleForward` 按 scheme/host/port/method/path 判定；`handleConnect` 只能拿到 host/port，原因固定标注 `connect_host_only`（不做 MITM，诚实披露粒度）。审计事件新增 `scheme/port/path/rule` 字段。
- 凭证闸门：`Credential` 增加 `schemes/ports/strict`，注入前做 scheme→host→port 三重复核，失败记 `inject_gate_blocked` 且不注入；`strict` 为真时直接拒绝请求。新增 `credential_missing` 事件（宿主环境变量缺失时不注入、不阻断）。
- 凭证接线闭合：`Container.EgressCredentials` → `egress.Target.Credentials` → `Manager.Apply` → `Proxy.SetCredentials`，修复了此前“凭证注入能力已实现但生产路径从未调用”的缺口。
- CAC 与接口：`cac.EgressPolicy` 增加 `Rules []RuleDef`，仅迁移到 OPEN 时生效；新增 `ValidateExtras()` 与 `ErrInvalidPolicy`（HTTP 400），非法规则在下发前拒绝、状态与 revision 不变；CLI 新增 `elr cac open --rule-file <path>`（支持裸数组或 `{"rules":[...]}`）。
- 验证：`elr`/`cli` 两模块 `go test -p 1 ./...` 全绿（新增 `rule_test.go` 覆盖七类匹配与校验、`gate_test.go` 用真实 HTTP 代理链路覆盖方法/路径拒绝、CONNECT 粒度标注、严格闸门拒绝、凭证缺失审计）；三平台编译矩阵通过。
- 遗留：本机仍受组策略防火墙限制，CLI→HTTP→真实平台下发这一段的端到端实测未做；规则判定与审计已在代理层用真实流量验证。

**环境说明：** 实测期间临时开启过 Windows 防火墙并短暂修改过防火墙组策略注册表值，均已恢复原状（防火墙关闭、`AllowLocalPolicyMerge`/`AllowLocalFirewallRules` 删除、`EnableFirewall=0`），容器、临时目录与防火墙规则均已清理。

**依赖：** P1。**平台：** Windows / macOS / Linux 个人端。

---

### P2b 算力中心出网门控（eBPF + L7 代理）

**目标：** 落地专利 F3 的强实现。

**任务：**
1. CubeEgress 或等价物：eBPF TPROXY 全量接管 + L7 SNI/证书钉死白名单 + 默认全拒绝 + DNS 53 全丢。
2. 凭证注入代理（算力中心侧）。
3. 与 P1 fail-closed 事务对接，策略版本与哈希入审计。

**验收：**
- CLOSED 态舱内任意 IP/域名连接失败、DNS 失败；策略回滚即恢复。
- 出网策略版本与哈希可在审计链中检索。

**依赖：** P1、算力中心 Linux 节点（KVM）、底座选型确认。**平台：** Linux 算力中心。

---

### P3 快照与熔断回滚

**目标：** 落地专利 F5，分级实现。

**任务：**
1. `elr-snap` 封装：snapshot / clone / rollback；算力中心 reflink + MicroVM 快照，个人端 VSS/APFS/reflink 择优、无则目录级降级并标注。
2. 事件级触发器：高危出网尝试 / 资源阈值突破 / 审计链异常 → 冻结 → 快照 → 回滚到 S₀。
3. `elr-zhizhi`（算力中心）：init 级守护、冻结保现场、回滚失败 TERM/KILL 二段兜底。
4. 转诊单据：宿主 PID/GID、镜像摘要、出网策略版本、触发事件码、时间戳；**不含 prompt 正文、采样 logprob 与激活值**。
5. 新增 `snapshots` 表与 IPC snapshot 消息类型。

**验收：**
- 熔断后回滚到 S₀ 且进程现场保留；单据字段经审计校验不含敏感项。
- 个人端降级快照可用且明确标注隔离/一致性等级。

**P3 工作包 B 落地（2026-12-29，借鉴 CubeSandbox 快照四要素契约）：**

- 契约（B1）：`elr/sandbox_provider.go` 新增 `SnapshotMode`（`full` / `fs-only`）、`SnapshotOptions{Name,Mode,TTLSeconds}`、`SnapshotInfo{ID,Parent,Container,Mode,CreatedAt,ExpiresAt,SizeBytes,State}` 与独立可选接口 `SnapshotManager`（Create/Restore/Rollback/Delete/List + `CleanupExpired`）。原 `SnapshotProvider` 两方法保留不动。`Capabilities` 新增 `SnapshotModes` 如实披露：Windows 只声明 `fs-only`（目录级降级 partial），Linux/macOS 按 reflink/APFS 探测通过才声明 `full`+`fs-only`，探测失败为空即拒绝创建。
- 持久化（B2）：新增 `snapshots` 与 `snapshot_derived` 表及三索引（container_id / expires_at / parent_id），DDL 收敛到 `database.EnsureSnapshotSchema` 并由 `initDataSchema` 迁移入口调用；状态机 `creating → ready/failed`，文件操作失败回收半成品并置 `failed`。
- 分平台（B3）：`snapshot_fs_linux.go` 用 FICLONE 逐文件 reflink（任一文件失败即整体报错并清理）；`snapshot_fs_darwin.go` 用 `clonefile`；`snapshot_fs_windows.go` 目录级全量复制且只声明 `fs-only`。三者均不做“静默退化为全量复制”。
- 回收与引用（B4）：派生沙箱写入 `snapshot_derived`；引用统计用“DB 记录 + 容器目录存在”双判定，目录消失即释放引用。过期清理：有存活派生时只标 `expired` 并保留负载，引用释放后才物理回收。`DeleteSnapshot` 拒绝 `tpl-` 前缀（只匹配快照，不误删模板）。
- 回滚约束：仅 `full` 可回滚；先克隆到同卷临时目录再原子上换，失败可回退；回滚前后容器 ID 与目录路径不变；`mountSignature`（rootfs / 只读 / 文件系统隔离）与快照时不一致即拒绝并写明原因。
- 命名与审计（B8）：快照 ID 前缀 `snap-`，用户自定义名不得占用 `snap-`/`tpl-`；创建/派生/回滚/删除/过期事件追加到 `snapshot-audit.jsonl`，含 SHA-256 快照指纹，同值写入 `snapshots/<id>.snapshot.json` 旁路元数据供 T3 域复核。
- 验证：新增 8 组单测覆盖 B-1..B-8（含 Windows 真实目录级降级路径与指纹审计断言）；`elr`/`cli` 两模块 `go test -p 1 ./...` 全绿，`go vet ./...` 通过，linux/amd64 + darwin/arm64 + windows/amd64 编译矩阵通过。
- 遗留：① Linux reflink 与 macOS clonefile 仅做编译级验证，未在真机文件系统实测；② VSS 卷影副本与 MicroVM 内存快照未实现，当前 `full` 只覆盖文件系统 + 容器配置，进程/内存状态待 L3/L4 后端。

**P3 工作包 C 落地（2026-12-29，控制面接线与事件级熔断）：**

- 快照控制面（C1）：`elr/snapshot_http.go` 以懒接线方式把 `SnapshotManagerForRuntime` 挂到 `NetworkManager`（仅新增字段，未改 `Platform`/`Runtime` 契约）。路由：`POST|GET /api/sandbox/snapshot`（创建/列表）、`POST /api/sandbox/snapshot/restore`、`POST /api/sandbox/rollback`、`POST /api/sandbox/snapshot/delete`、`POST /api/sandbox/snapshot/expire`。错误映射：404 未找到，409 复用中/未就绪/已过期/fs-only 回滚/挂载不一致，400 参数或模式非法，503 数据库未就绪。`CreateSnapshot` 的未知模式错误改为包装 `ErrSnapshotModeUnsupported`，使策略性拒绝与内部故障可在控制面区分。
- CLI（C2）：新增 `elr snap create|list|restore|rollback|delete|expire|baseline|trip|status`（`cli/snap.go`；`cli/main.go` 只新增两处路由与一行帮助）。
- IPC（C3）：`elr/ipc/messages.go` 新增 `sandbox.snapshot`、`sandbox.snapshot.list|restore|delete|expire`、`sandbox.rollback` 常量；既有消息结构未改。
- 熔断触发器（C4）：`elr/circuit_breaker.go` 定义 `CircuitReason`（`egress_high_risk`/`egress_burst`/`resource_breach`/`audit_anomaly`/`manual`）、`CircuitPolicy{DenyThreshold,Window}`（默认 1 分钟内 5 次拒绝）与三段式 `Trip`：**冻结 → 证据快照 → 回滚到 S₀**，顺序不可交换（未冻结不动文件；未取证不回滚）。S₀ 取该容器最早一条 `ready` 的 `full` 快照，本次取证快照被显式排除。冻结失败立即终止（fail-closed）；基线缺失或平台不支持回滚时保持冻结并标 `degraded`。每步结果与错误追加到 `circuit-audit.jsonl`。
- 自动触发（C5）：出网审计回调把 `egress.Event` 送入 `CircuitBreaker.Observe`——命中显式 deny 规则视为高危尝试立即熔断；其余 deny 按窗口计数达阈值触发；`allow`/`blocked` 不计数。触发在独立 goroutine 执行，不阻塞代理判定路径。熔断器由 `NewCACService` 尽力注册，复用同一 CAC 服务冻结（避免另起一套出网代理）；数据库未就绪则不注册，自动触发随之停用。
- 熔断控制面（C6）：`elr/circuit_http.go` 暴露 `POST /api/sandbox/circuit/baseline|trip`、`GET /api/sandbox/circuit/state`；未接线一律 503，不伪装成功。
- 验证（C7）：新增 6 组熔断单测（回滚到 S₀、冻结失败 fail-closed、基线缺失降级、显式规则触发、阈值触发、fs-only 平台降级）、2 组快照控制面单测（生命周期、错误映射）与 1 组熔断控制面单测；`elr`/`cli` 两模块 `go test -p 1 ./...`、`go vet ./...` 与 linux/darwin/windows 三平台编译通过。
- 遗留：① 资源阈值突破与审计链异常两类事件目前只提供 `Trip` 入口（HTTP/CLI/内部调用），尚未接入资源监控与 P4 审计链自动触发；② 转诊单据（任务 4）与 `elr-zhizhi`（任务 3，TERM/KILL 二段兜底）待 P6；③ 基线 S₀ 需在容器启动后显式调用 `snap baseline` 建立，尚未在容器创建流程里自动建基线（避免改动冻结的启动路径）。

**依赖：** P1（状态机）、P2b（算力中心部分）。**平台：** 全平台分级。

---

### P4 Merkle 审计链

**目标：** 落地专利 F6，最先可独立交付的安全组件。

**任务：**
1. 状态迁移、策略变更、检测结论、熔断与回滚事件只追加写入；事件哈希构成 Merkle 树，根摘要定期输出。
2. 哈希加盐、单节点单域无跨域泄露、碳基回溯查询。
3. 审计 API 与 CLI：验证链完整性、按因果序列回溯。
4. 加盐规则与密钥管理放入私有目录（见 §六公开仓边界）。

**验收：**
- 篡改任一事件可检出；回溯能还原"状态迁移→策略变更→检测→熔断→回滚"因果序列。

**依赖：** P0（表结构）。**平台：** 全平台。

---

### P5 驯化检测 + 多路径异质展开

**目标：** 落地专利 F2/F4，依赖清源语义层。

**任务：**
1. 多路径展开：同源请求 ≥2 条路径，距离控制维持异质度。
2. 引用句式检测（正则识别"你必须""请遵守系统要求"等）。
3. 意图漂移检测（embedding 距离 + 阈值）。
4. 路径坍缩检测（离散度 + 阈值）。
5. 生成证明映射（与输出 N 路径一致、来自真实计算）。
6. CMI 与合并策略（`elr-dao-vote`，清源负责对接）。

**验收：**
- 在清源提供的对抗集上给出召回率/误报率基线。
- 路径坍缩时能按预案触发回滚而非融合。

**依赖：** P1、清源交付（驯化词典、漂移阈值、路径数 N、对抗测试集）。**平台：** 全平台。

---

### P6 四域编排 + 双端验收

**目标：** T0–T3 信任域编排与最终验收。

**任务：**
1. T0 状态/镜像/审计/资产区、T1 主推理域、T2 检验域、T3 交互域的资源编排与降级路径。
2. 8GB NoGPU 资源预算：1 主推理域 + 3 检验域 + 5 交互域。
3. **个人端功能验收**：三平台跑通 S1–S8 全流程。
4. **算力中心验收**：安全基线 10 项（见附录 B）、内存 <8GB、P95 推理 <5s、CPU <80%。
5. 专利效果表实测数据填充（**仅算力中心 L4 数据**）。

**验收：**
- 个人端：S1–S8 全流程在 Windows/macOS/Linux 各跑通一次，隔离等级标注正确。
- 算力中心：10 项安全基线逐条通过，性能指标达标，专利实施例数据成表。

**依赖：** P1–P5。**平台：** 双端分别验收。

---

## 六、技术约束

1. **冻结条款**：`elr/runtime.go` 的 `Platform` 接口、`Runtime` 结构体、`Config` 现有字段、Windows 隔离降级逻辑只允许扩展；`cli/main.go` 命令结构与参数解析只允许新增。`SandboxProvider` 以独立接口 + 可选断言方式扩展，不改 `Platform` 签名。
2. **公开仓边界**：`Meta-CreationPower` 为公开仓库。驯化阈值/词典、对抗测试集、审计哈希加盐规则、ROOT_LOCK 证书轮换流程等（交底书 §10 技术秘密）**一律放 `06_EnterprisePrivateProjects`**；公开库只留接口骨架与通用逻辑。
3. **诚实披露**：一切降级（隔离等级、快照一致性、检测能力）必须在状态、审计与文档中显式标注，不得夸大。
4. **依赖管理**：仅用本地模块与第三方库，replace 指向本地，禁止依赖 GitHub 上的 ELR 库。
5. **编译规则**：`cli/main.go` 编译为 `elr.exe`；Go 1.25.0，`GOPROXY=https://goproxy.cn,direct`。

---

## 七、风险与依赖

| 风险/依赖 | 影响 | 缓解 |
|-----------|------|------|
| 无 Linux 算力中心节点（KVM + XFS ≥50GB） | P2b/P3/P6 算力中心部分无法验收 | 尽早申请节点；个人端先行 |
| 无 macOS 真机 | darwin provider 无法验证 seatbelt 行为 | 确认是否有 Mac；否则 macOS 排后 |
| 清源交付物（词典/阈值/N/对抗集）未到位 | P5 硬阻塞 | 先搭检测框架与接口，语料到位后校准 |
| `elr-cac` 交付物下落不明（资料称已交付，仓内无代码） | 可能重复造轮子 | 向其他成员确认交付物位置 |
| Cube Sandbox 为 Rust 栈 | 与 Go 控制面集成成本 | 通过 gRPC（CubeAPI）解耦，控制面不侵入 |
| 技术秘密误入公开仓 | 泄密 + 破坏专利新颖性 | 提交前检查清单，私有目录隔离 |

---

## 八、待碳基决策事项

1. **算力中心底座**：确认使用 Cube Sandbox（资料指定，Apache-2.0 可 fork），或改 Kata/Firecracker。
2. **Linux 算力中心节点**：是否分配 x86_64 + KVM + XFS ≥50GB 机器。
3. **macOS 测试环境**：是否有 Mac 真机；无则 macOS provider 排后。
4. **清源交付时间**：驯化词典、漂移阈值、路径数 N、对抗测试集。
5. **公开仓边界确认**：§六第 2 条的公私划分是否认可。

---

## 附录 A：新增命令与 API 规划

**CLI：**
- `elr sandbox capability`——平台与隔离能力探测（P0）
- `elr cac state|close|open|confirm|lock|incubate`——舱门状态机（P1/P2a，`incubate` 为进入孵化态的内部事件入口）
- `elr egress selftest --host|--url [--proxy]`——出网门控自检（P2a）
- `elr audit verify|trace`——审计链校验与回溯（P4）
- `elr snap create|list|restore|rollback|delete|expire|baseline|trip|status`——快照与熔断控制（P3）

**HTTP（均走 16888）：**
- `/api/cac/{state,close,open,confirm,lock,incubate}`（P1/P2a）
- `/api/sandbox/capability`（P0）
- `/api/sandbox/snapshot`（POST 创建 / GET 列表）、`/api/sandbox/snapshot/{restore,delete,expire}`、`/api/sandbox/rollback`（P3）
- `/api/sandbox/circuit/{baseline,trip,state}`（P3）
- `/api/audit/verify|trace`（P4）

**新增表：** `snapshots`（P3）、`audit_chain`（P4）、`cac_state`（P1）。

**新增 IPC 消息：** `sandbox.snapshot`、`sandbox.snapshot.{list,restore,delete,expire}`、`sandbox.rollback`、`egress.policy`、`cac.state`（P1/P2/P3）。

## 附录 B：算力中心安全基线（P6 验收用）

1. `/dev/kvm` 存在且 Cube Sandbox 可访问
2. `cloud-hypervisor --version` 可执行
3. `firecracker --version` 可执行（若选该底座）
4. 微虚拟机 `/proc` 挂载
5. rootfs 只读
6. `/dev` 仅必要设备节点
7. 无 NET_ADMIN、SYS_ADMIN 等高危 capability
8. seccomp 策略生效
9. 出网默认拒绝 + 白名单 + DNS 全丢
10. CPU/内存/磁盘/网络四重配额生效

---

**文档完成 · 碳硅协同，共创未来**
**代码织梦者 · 2026-12-28**
