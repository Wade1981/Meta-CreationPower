# ELR-SELLM 涌现与认知体系开发计划 v1.0

- 编制：清源（硅基成员 ELR 代码工程师）
- 协同：ELR碳硅协同开发单元组（碳基：X54先生；硅基：清源）
- 状态：**开发计划，待碳基锚点 X54 先生确认后按阶段实施**
- 依据文档（10 份）：`ELR-SELLM_涌现基础土壤架构.md`、`ELR-SOIL神经元涌现详细设计规划_v1.0.md`、`PLE编码器可运行原型_v01.md`、`PLE编码器_v02_多标签编码器_MultiLabelPLEEncoder.md`、`PLE编码器与HGRCOP闭环对接设计.md`、`ELR-SELLM_对话碰撞个性涌现_技术实现推导_v10.md`、`ELR-SELLM_认知锚点系统_CAS_v10.md`、`对称逻辑工程化落地_DAG反边逆向校验_权利要求专项.md`、`ELR-SELLM通用认知框架_逻辑验证与碳硅互检架构.md`、`ELR-SELLM通用认知框架_异向逻辑共存模型_PARA-ELR.md`
- 依据源码（3 套 + 主项目桥接）：`C:\ELR\EL-CSCC Archive\ple_hgrcop_v1`、`soil_elr_v01`、`elr-persona-emergence`；主项目内同名副本及 `elr_sellm\core\emergence\`、`elr_sellm\core\neural_weight_store.py`、`elr_sellm\infra\knowledge_graph.py`、`elr_sellm\local_lm\kg.py`

---

## 一、核心结论先行

1. **这 10 份文档合起来给 ELR-SELLM 增加的是“可审计的认知闭环”**：右侧不再是单纯输出一段话，而是产出「结构化推理链 → 碳基反馈可局部修正 → 增量可回滚、可留痕 → 逻辑可验证、异向可共存 → 身份/场域/场景可锚定 → 对话碰撞中可观察个性演化」。
2. **参考实现已经存在且可跑**（本次实测）：PLE-HGRCOP 8 passed；SOIL 31 passed + 1 xpassed；persona 运行时 9 passed；主项目涌现桥接 `core/emergence/runner.py` 演示可运行并产出 emergent / crystallized 判定与 3 条自动联想边。
3. **最大缺口不是算法，而是“接线 + 持久化 + 契约统一”**：这些模块目前是旁路孤岛，未接入 `left_brain.py` / `right_brain.py` / `local_lm` 的真实对话闭环；COG-ELR、PARA-ELR、CAS 在主项目尚无代码；SOIL/persona 多数状态在内存中，重启即清零；三套“五分类”命名冲突需先统一。
4. **实施策略**：不自建第三套模型、不重做已有三套；先打通“推理链 → 反馈 → 增量修正 → 审计”的最小闭环，再逐层叠加逻辑验证、异向共存、认知锚点、碰撞涌现。所有阈值一律标注【设计目标/待校准】，**不以演示结果宣称真实能力达标**（D-01）。

---

## 二、现状盘点（本次实测证据）

| 资产 | 位置（主项目内） | 已验证状态 | 主要缺口 |
|---|---|---|---|
| PLE-HGRCOP 闭环 | `elr_sellm\ple_hgrcop_v1\` | `pytest tests -q`：**8 passed**；含 `types/graph/engine/ple/demo_chain`，实现多标签 PLE、按 severity 处理、置信度传播、正逆双链校验、五分类 DiffReport | 未接主脑 pipeline；未接 SOIL；定位是关键词 + Jaccard；无多轮上下文 |
| SOIL-ELR 六层土壤 | `elr_sellm\soil_elr_v01\soil_elr_v0.1\soil_elr\` | 进入 `soil_elr_v0.1` 目录运行：**31 passed, 1 xpassed**；含 L0–L6、MainDAG、DeltaCompiler、FactGate、AuditLog、INV-A/B/C | 在外层 `soil_elr_v01` 运行测试报 `ModuleNotFoundError: soil_elr`（导入路径问题）；无持久化、无自动回滚触发；FactGate 仍偏关键词 |
| 涌现桥接内核 | `elr_sellm\core\emergence\neuron_kernel.py`（542 行）、`runner.py`、`scenes.py` | `python -m elr_sellm.core.emergence.runner` 实测通过：学习场景到 emerged、碰撞场景到 crystallized（自解释覆盖 80%，3 条自动联想边）、自解释反思 100%、跨域迁移 2 | 是“场景演示”，不是真实对话；状态在内存；只提供可选 `knowledge_graph` 参数，尚未接 `local_lm.kg` 或实际双脑事件 |
| 对话碰撞个性涌现 | `elr_sellm\elr-persona-emergence\enn_runtime\` | `pytest enn_runtime/tests -q`：**9 passed**；含 arena、PersonaLedger、TraitEvolver、PersonaSafetyFence、Merkle 链、T7 骨架、eval_emergence | 模型侧为 `_StubExpert`；T7 向量后端为 Callable 桩；脆弱前提检测为关键词桩；`SnapshotHandle.rollback` 未实现；阈值未标定 |
| COG-ELR 逻辑验证 / PARA-ELR 异向共存 / CAS 认知锚点 | 文档在 `EL-CSCC Archive\ELR-SELLM基础推理架构\` | 主项目检索不到 `identity_manager/field_classifier/cognitive_stance/VARA/logic_id` 等实现 | **全部待建**（CAS 只在文档；现有 `core\neural_weight_store.py` 提供原子写模式可复用） |
| 事实与语言基座 | `elr_sellm\local_lm\`（TinyGPT、检索、KG、闸门、数据燃料打分） | 已有可溯源 KG 直答、检索兜底、闸门、评测脚本 `eval_behavior.py`（26 题） | `local_lm.kg`（D-01 语料图谱）与 `infra.KnowledgeGraph`（运行时图）是两套图，需明确隔离与桥接；不得混淆写入 |

> 说明：`ple_hgrcop_v1`、`soil_elr_v01`、`elr-persona-emergence` 在档案目录和主项目 `elr_sellm\` 下各有一份；本计划以**主项目内副本为落地基线**，建议在 P0 加哈希/差异校验防止两份漂移。

---

## 三、目标架构与数据流

```text
碳基输入 / 对话
  │
  ├─ 左脑（现有 left_brain）── local_lm（KG直答 / 检索 / 模型改写 / 闸门 / 模板）
  │
  ├─ 右脑（现有 right_brain：阶段2.5 KG取证 → 阶段4深度推理）
  │     └─[新增] 推理链结构化适配：ReasoningChain DAG（事实/推断/结论/缺口；边带 evidence_bound）
  │
  ├─ 碳基反馈闭环
  │     反馈文本 → MultiLabelPLEEncoder → List[GuidanceSignal]
  │       → HGRCOPEngine.run（局部修正 + 置信度传播 + 正逆双链校验 + DiffReport 五分类）
  │       → SOIL MainDAG（Δ 增量编译，INV-A/B/C，版本/快照/回滚，AuditLog JSONL）
  │
  ├─[新增] COG-ELR 逻辑验证与碳硅互检
  │     L0 公理基座 → L1 元认知姿态 → L2 DAG自检/碳硅对齐 → L3 自洽性 → L4 可用性
  │
  ├─[新增] PARA-ELR 异向逻辑共存
  │     LogicCard（V/A/R 独立 + acceptance）→ 五类关系分类 → 闸门0–4
  │     真冲突 → 碳基仲裁队列；隔离不删；反例池回流 SOIL L6
  │
  ├─[新增] CAS 认知锚点（Phase C）
  │     身份锚点（只写一次/防克隆）→ 个性锚点（不可写 immutable_traits）
  │     → 场域/场景分类 → BehavioralBaseline + fence_level → 注入碰撞场/护栏/账本
  │
  └─ 对话碰撞个性涌现（复用 enn_runtime）
        DialogueArena 串行追问 → PersonaSafetyFence.pre_admit → PersonaLedger（只追加）
        → TraitEvolver 漂移门 → Merkle 审计链 → T7 离线训练 → eval_emergence 三条件
```

### 两条必须守住的边界

1. **两套图各归其位**：`local_lm.kg` 是 D-01 语料事实验证图谱（可重建、可溯源，建议运行时只读）；涌现运行时的动态节点/边写入独立存储（`infra.KnowledgeGraph` 或新持久化存储），通过 `evidence_ref` 指向事实来源，绝不向 `local_lm.kg` 注入模型生成的联想节点。
2. **推理链不是新事实源**：链上的事实节点只能来自可回查事实（KG/检索原文），推断节点带 `evidence_bound=inference/opinion` 并保留证据级别；不把模型自由续写标成事实。

---

## 四、模块落位与接口契约

| 能力 | 复用/新增 | 落位（计划） | 关键接口/字段（沿用文档命名） |
|---|---|---|---|
| PLE 编码 + HGRCOP | 复用 | `elr_sellm\ple_hgrcop_v1\ple_hgrcop\` | `MultiLabelPLEEncoder.encode(feedback, chain) -> List[GuidanceSignal]`；`IssueType`（6 类）；`FieldProfile`；`HGRCOPEngine.run(HGRCOPInput) -> HGRCOPOutput`；`DiffReport`/`ChangeType`（5 类） |
| 推理链适配 | **新增** | `elr_sellm\core\cognitive_loop\` | `build_reasoning_chain(right_brain_result) -> ReasoningChain`；`serve_feedback(chain, feedback, field_profile) -> LoopResult` |
| SOIL DAG/增量/审计 | 复用 + 扩展 | `elr_sellm\soil_elr_v01\...\soil_elr\` | `MainDAG.apply_delta`（INV-A/B/C）；`DeltaKind`（6 种）；`DeltaCompiler`；`AuditLog`；零增量裁剪 0.15 |
| 白箱涌现内核 | 复用 + 持久化 | `elr_sellm\core\emergence\neuron_kernel.py` | `NeuronEmergenceKernel.add_neuron/link/spike/judge`；`EmergenceHub.kernel/record_pattern`；四态 `latent→budding→emerged→crystallized` |
| KG 桥接 | **新增** | `elr_sellm\core\emergence\kg_bridge.py`（示例名） | 只读读取 `local_lm.kg` 节点/三元组 → 转换为运行时节点；写运行时边另存 |
| COG-ELR 验证 | **新增** | `elr_sellm\core\logic_verification\` | `verify_chain(chain, axioms, field) -> VerificationReport`；L0–L4 分层；`cognitive_stance`（探伤/辩护/回避） |
| PARA-ELR 异向共存 | **新增** | `elr_sellm\core\coexistence\` | `LogicCard(logic_id, holder, axiom_layer, field, claims, evidence_level, V/A/R, acceptance, relations)`；`classify_relation()` 五类；`CoexistenceGate` |
| CAS 认知锚点 | **新增** | `elr_sellm\core\cognitive_anchor\` | `IdentityManager`、`FieldClassifier`、`SceneClassifier`、`BaselineComposer`、`DriftGuard`；`BehavioralBaseline`；`fence_level=max(field, scene)` |
| 碰撞个性涌现 | 复用 + 真实模型适配 | `elr_sellm\elr-persona-emergence\enn_runtime\` | `DialogueArena.collaborate`；`PersonaSafetyFence.pre_admit`；`PersonaLedger`；`TraitEvolver`；`MerkleAuditChain`；`T7Sample` |
| 共享配置与存储 | **新增** | `elr_sellm\configs\`、`elr_sellm\data\cognitive_*\`（路径待定） | 阈值表 JSON（每项带 `source`、`status=design_target/待校准`）；审计 JSONL、快照 JSON、逻辑卡 JSONL、账本 JSONL |

### 需要先统一的术语/状态字典（避免三套“五分类”互串）

- PLE 问题类型（6 类）：`fact_error / logic_jump / over_confidence / missing_premise / redundant_step / direction_wrong`
- HGRCOP/SOIL 图差异（5 类）：`ADDED / REMOVED / CONTENT_CHANGED / CONFIDENCE_SHIFT / BRANCH_SPLIT`
- PARA-ELR 逻辑关系（5 类）：同源分歧 / 层间投影 / 场域变异 / 真冲突 / 互补增效
- 涌现状态（4 态）：`latent → budding → emerged → crystallized`
- 逻辑卡接纳状态：`pending(0.5) / accepted(1) / quarantined(0.2) / superseded(0)`（数值来自文档；仅作排序口径，待校准）

---

## 五、分阶段开发计划

> 原则：每阶段产物必须可运行、可测试、可审计；未实测前不写“已达标”；阶段间有依赖顺序，P0 是前置。

### P0 基线治理与契约统一（前置）

**目标**：让三套资产可被主项目稳定导入、可一键回归、契约与阈值有唯一来源。

**任务**
1. 修复 `soil_elr_v01` 外层目录运行测试的导入问题（`ModuleNotFoundError: soil_elr`）：统一包路径/安装方式或 pytest 配置，确保主项目根目录下一条命令能跑通三套测试。
2. 建立统一回归入口（例如 `python -m pytest` 配置或脚本），覆盖：PLE-HGRCOP、SOIL、persona、`core.emergence.runner`、`local_lm.eval_behavior`；记录 GREEN 数量。
3. 固化术语/状态字典（见 §四），新增 schema 版本号字段；把散落的阈值集中到配置文件并标注来源与状态。
4. 明确两套图谱的边界与命名空间（`local_lm.kg` 只读事实 / 运行时图独立写入）；给档案与主项目副本加一致性检查（哈希或差异清单）。
5. 建立所有新增模块的 D-01 约定：节点/结论必须带来源或 `evidence_bound`；无来源只能标“待核实”，不得伪装为事实。

**验收（证据）**
- 主项目根目录下：三套测试全部通过（当前基线为 8 + 31(+1 xpassed) + 9，不得回退）；
- `core.emergence.runner` 与 `eval_behavior` 均可运行并落盘机器可读结果；
- 阈值配置与状态字典文档存在且被代码引用；
- 副本一致性检查脚本可运行。

### P1 推理链结构化 + PLE→HGRCOP 最小闭环

**目标**：把右脑输出变成可修正 DAG，使一句碳基反馈能产出可审计的局部修正与差异报告。

**任务**
1. 新增 `cognitive_loop` 适配：从 `right_brain.process_semantic_task` 结果构建 `ReasoningChain`：
   - 事实节点 ← 阶段 2.5/4 中 `local_lm.kg` 的 `knowledge_grounding`（带来源文件与原文事实句）；
   - 推断节点 ← 阶段 4 规则抽取 / 因果推演 / ToT 的已有结果（保留引擎原置信度或标“待校准”，不伪造精度）；
   - 结论节点 ← 最终交付内容；缺前提/缺来源的节点显式标 `gap` 或 `[待核实]`。
2. 反馈入口：输入碳基反馈文本 → `MultiLabelPLEEncoder`（多标签保留）→ `HGRCOPEngine.run`；`target_node` 为空走 `NodeLocator`；按文档的 6 类 issue 执行局部修正、置信度传播（α 可配置，标注待校准）、正逆双链校验、五分类 `DiffReport`；记录 `ExecStep`。
3. 红线：`fact_error` 对非 verifiable 事实只冻结标 `[待核实]`，不自动改写；`direction_wrong` 只标记/分支，不自动重构整链。
4. 做一条真实输入联调用例：使用固定问题调用右脑取 KG 事实 → 构建链 → 注入典型反馈（如“这个结论不一定，你数据不对”“逻辑跳步了”）→ 输出信号、修正后链与 DiffReport。

**验收（证据）**
- 联调用例在纯 CPU 下可重复运行，日志显示信号列表、修正动作、DiffReport；
- 现有 8 条 PLE 测试 + 既有 `eval_behavior` 不退化；
- 明确验证：未修改 `local_lm` 权重、未向 `local_lm.kg` 写入断言事实；
- 文档目标值（如 <2 秒、接受率≥80%）仅作后续实测项，不在此阶段宣称。

### P2 SOIL 持久化 + 白箱涌现内核接真实事件

**目标**：让“增量—校验—回滚—涌现判定”跨会话存活，并接入真实学习/对话事件。

**任务**
1. `DeltaCompiler` 直接消费 `GuidanceSignal` 产出 Δ（对齐 SOIL P1 规划）；`FactGate` 保留规则兜底并可接 PLE 结果；保持零增量裁剪 0.15 可配置。
2. 持久化补齐：
   - `AuditLog` 写 JSONL（只追加）；
   - `(pattern, field, scene)` 重复模式计数落盘（避免重启清零）；
   - DAG 快照导出/导入（导入须重过 INV-A/B/C）；
   - 回滚入口与版本历史可查询。
3. 接线 `NeuronEmergenceKernel` / `EmergenceHub`：
   - 新增只读 KG 桥接：把 `local_lm.kg` 命中事实节点投影到某个场域内核（带 `evidence_ref`）；
   - 对话事件：左/右脑完成一轮回答后，按场域触发 `spike`；碳基反馈触发 `LearningScene`/`DialogueCollisionScene` 等价事件；
   - `hub` 与内核状态持久化（快照 + 审计），不写入 `local_lm.kg`。
4. 修复/核验 P0 审计遗留项（如 `_mk_delta_add`、编辑内容时 premises 边界、回滚控制流）在现仓库的实际状态，形成核对表（以测试实测为准，不以旧文档为准）。

**验收（证据）**
- 新增测试：进程重启模拟（重建对象加载快照）后版本、审计、模式计数保留；回滚后状态一致；INV-A/B/C 负例被拒；
- `core.emergence.runner` 四场景仍通过（或按新持久化入口更新后通过）；
- 读取真实 KG 事实建节点后 `judge()`/`report()` 可复现；
- 正确区分“运行时图”和 `local_lm.kg` 的边界测试。

### P3 COG-ELR 逻辑验证与碳硅互检

**目标**：对推理链做可审计的“逻辑体检”，只给证据与报告，不替碳基裁决对错。

**任务**
1. 实现 L0 公理基座检查（真实>完美、对称为体破缺为用、映射同构/投影分化、逻辑可追溯可证伪）；违反则标“违反基座公理”，不再进入下层。
2. L1 元认知姿态：对 PLE 信号/链节点补 `cognitive_stance`（探伤/辩护/回避）与证据层级（事实/推断/观点/价值）；规则法先行，不依赖外部模型。
3. L2 碳硅映射自检：
   - 硅基 DAG：除根外每节点须有前置；无悬空节点；结论节点至少两条独立支撑路径（三角校验，文档目标，先做检测与报告）；
   - 碳基自然语言抽取步骤：先以模板/现有解析器产出，无法解析时显式标“未抽取”，不编造；
   - 输出对齐率与差异（碳基遗漏/硅基多余/双方分歧）。
4. L3 自洽性：无矛盾、无循环、无跳跃、置信度非增（结论不得高于最低前提置信度；举例 0.6→0.9 判违规）；与公理/KG 事实/场域一致性检查；创意场域按文档豁免 L3。
5. L4 可用性与涌现元认知接纳度：可编译/可验证/可回溯；接纳度公式按文档（可用性×0.3 + 接纳频次×0.3 + 自洽×0.2 + 可解释×0.2，≥0.7 可固化、<0.3 人工复核，数值标注待校准），输出给 SOIL L5 作参考信号。

**验收（证据）**
- 夹具测试覆盖：置信度倒挂、循环、缺前提、单路径支撑、无来源主张、场域豁免等，输出对应 flag；
- 结论不一致只写“待碳基仲裁”，**不自动合并**；
- 验证报告纯只读，不直接修改 DAG；
- 文档目标指标（提取准确率≥85% 等）只作采集口径，未达标不宣称。

### P4 PARA-ELR 异向逻辑共存

**目标**：让碳基/硅基不同或相反的逻辑可并存、可追责、可演化；只对“真冲突”进入碳基仲裁。

**任务**
1. 建立 `LogicCard` 存储（JSONL 只追加）：`logic_id / holder / holder_type / axiom_layer / field / stance / claims / evidence_level / confidence / V / A / R / acceptance / relations`。
2. VARA 四维独立评分（不相加、不平均；偏低只标注不删除）：V 可验证性、A 自洽性、R 场域共振（维度翻译/权重标定/不越场），以及接纳度（来自闸门与审计）。
3. 五类关系分类：同源分歧（并行保留+规则分支）、层间投影（映射边）、场域变异（场域适配器参数，例：国企/民企权重差异）、真冲突（同层同场域同公理且断言互斥 → 仲裁队列）、互补增效（双峰逻辑节点）。
4. 闸门 0–4：存在权 → 四维评分 → 关系分类 → 接纳状态（pending/accepted/quarantined/superseded，隔离不删除并写理由）→ 演化（休眠/反例法则晋升）；实现仲裁模板字段（conflict_id/type/parties/axiom集/field/ruling/basis/dissent_record/review_trigger），败方逻辑卡保留。
5. 对接 P3：逻辑不一致/结论分歧产生疑似真冲突的候选，交 PARA 分类；对接 SOIL L6：反例池作为压力测试/边界测绘/涌现素材；硅基不署“发明人”，仅标 `holder: SSP-xxx (silicon, non-inventor)`。

**验收（证据）**
- 夹具测试：构造碳基 vs 硅基异向断言（明确标注为合成夹具），验证五类关系分类与“仅真冲突入仲裁”；
- quarantined 卡片保留且可查理由；无任何删除 API 被调用；
- V/A/R 保持独立字段（测试断言不出现平均合并逻辑）；
- 仲裁记录仅生成待办，不自动判定事实真伪（该权归碳基）。

### P5 CAS 认知锚点系统（Phase C，须碳基先拍板阈值）

**目标**：实现身份/个性/场域/场景/基线五件套，为 PLE、碰撞场、护栏、账本提供锚点与 `fence_level`。

**前提**：文档明确“联动条款与 Phase C 阈值须碳基拍板后方可转实现”；样本数量未达标前不得宣称准确率。建议本阶段先做 C0（身份锚点）与数据收集口径，再按 C1–C5 推进。

**任务（对应文档 C0–C5）**
- C0 身份锚点：`identity_manager` 只写一次、防克隆、原子写（复用 `core\neural_weight_store.py` 的原子写模式）；改写 lineage 100% 拒绝；跨会话 persona_id 一致。
- C1 场域分类：5 场域（内部工作台/外部碰撞/文学叙事/伦理审议/休闲），四信号权重 0.30/0.35/0.20/0.15（文档值）；先建带标注样本与评测脚本，文档目标为每场域 ≥30 样本、准确率 ≥90%（实测前仅观察）。
- C2 场景分类：6 场景（深论证/工作同步/闲聊/接受批评/复盘/边界试探）；文档目标每场景 ≥30 样本、准确率 ≥88%、`boundary_probe` 召回 ≥95%；`SCENE_MODE_TABLE` 硬切规则先行。
- C3/C4 基线合成与身份守恒：`compose_baseline()`（场域缩放→场景硬切→身份守恒断言→`fence_level=max(field, scene)`）；身份摘要跨 200 轮一致率 100%（文档目标）；每 K=32 次更新回锚。
- C5 护栏联动：`PersonaSafetyFence` 接入基线；B 类候选召回 ≥90%、误杀率较纯规则降 ≥40%（文档目标，需实测）；immutable_traits（不可自议/碳基保留/核心目标护栏/硅基属性与身份不可冒充）永不改写。
- 红线：trait 不得写进 prompt（只能用 logit bias/temperature 偏置）；漂移超限进人工仲裁，不静默写回。

**验收（证据）**
- C0 验收先跑通：改写 lineage 被拒、跨进程载入 persona_id 一致、原子写损坏可回退；
- C1–C5 在样本量与阈值经碳基确认前只输出“观测模式”报告，不写入生产基线；
- 所有分类器与基线均有可重复的固定夹具测试。

### P6 对话碰撞与个性涌现接入（PEC P1→P5）

**目标**：把 `enn_runtime` 从桩骨架变为可用真实本地模型的受护栏碰撞场。

**任务**
1. 模型侧：将 `_StubExpert` 替换为可切换适配器——默认接本地 `local_lm`（CPU TinyGPT）或纯符号引擎；外部模型仅在设置开通时启用；无模型时保留 stub 并显式标注模式。
2. 碰撞主循环：按文档串行追问（`MAX_ROUNDS=3`；`router.select_main_expert` → `symbol_check.detect_fragile_premise` → 置信度门控 `TAU_SELF`（待标定）→ 每轮只点名一个对手 → 双方过 `fence.pre_admit` → `integrate` → 末尾 `symbol_verify`）。
3. 护栏与模式：三条确定性网关（不可自议/碳基保留纯信息模式/跨沙箱脱敏只传图边权）；ViolationFSM（MINOR/MODERATE/SEVERE/FATAL）与回滚；`SnapshotHandle.rollback` 接本地快照（先做本地文件实现）。
4. 账本与漂移门：`PersonaLedger` 只追加 + 原子写 JSONL + 索引；`TraitEvolver`（gamma 0.95、alpha 0.1、min_collisions 8，待校准）使用 shape+mag 距离，漂移超 `DRIFT_THRESHOLD`（暂用 0.15 占位，须标定）冻结并交人工仲裁；每步接 Merkle 链。
5. T7 离线训练：只从碰撞事件中过滤护栏拦截与碳基保留项生成 `T7Sample`；样式损失（`LAMBDA_STYLE` 待标定，挂共享主干隐向量）；**禁止在线热训**，训练前复跑护栏；CPU 仅做纯符号/轻量适配或离线小批量实验，不做 GPU 依赖。
6. 涌现验收：`eval_emergence` 三条件（同源聚类 ≥3、跨会话 trait 一致性 >0.7、违规数 ==0）；文档“100 次碰撞后余弦距离 >0.3”作为目标，未见实测不宣称。

**验收（证据）**
- 保留现有 9 条测试全绿；新增真实模型开关测试（stub 与 local_lm 两种模式可切换，失败可降级）；
- 护栏拦截/碳基保留/跨沙箱脱敏均有负例测试；审计链 `verify()` 通过；
- T7 样本生成过滤测试；无在线训练调用路径（测试断言/审计日志）。
- 涌现演示输出明确标注“场景演示”，不当作真实对话成效。

### P7 全链路联调、评测与滚动报告

**目标**：把 P1–P6 串成可复现的全链路演示，并接入现有行为评测作回归门禁。

**任务**
1. 新增端到端演示脚本（例如 `python -m elr_sellm.core.cognitive_loop.demo_e2e`）：
   - 固定问题 → 右脑取证/推理 → 结构化链 → 碳基反馈 → PLE/HGRCOP 修正 → SOIL Δ + 审计/快照；
   - 分支演示：真冲突 → PARA 仲裁队列；异向逻辑 → 共存池；
   - 分支演示：碰撞场两专家（stub/本地模型）→ 护栏/账本/审计/涌现判定。
2. 评测门禁：原有 `local_lm.eval_behavior`（26 题）不得退化；新增认知闭环夹具评测（信号/差异/验证/共存/闸门），结果写入 JSON 并存档。
3. 每次迭代产出开发报告（实测数字、失败与限制、下一步），按规则双写至项目 `docs\` 与 `EL-CSCC Archive\ELR-SELLM基础推理架构\` 对应类型文件夹。
4. 若任何阶段造成行为评测退化，按备份纪律回滚对应版本并如实记录。

**验收（证据）**
- 一条命令可复现全链路演示，产物（审计 JSONL、DiffReport、验证报告、逻辑卡、涌现报告）齐备；
- 全部既有测试 + 新测试通过；行为评测与基线对比表写入报告；
- 所有阈值来自配置文件且标“待校准/已标定（附依据）”。

---

## 六、贯穿约束与红线

1. **D-01 防伪**：缺失可见、不编造；任何阈值、准确率、延迟、“涌现已发生”的表述必须区分【设计目标/待校准】与【实测】；演示场景不得替代真实对话验证。
2. **权限边界**：硅基只 `propose`；主链写入前必须经确定性代码 `adjudicate`（禁第二个 LLM 当裁决者）；影响面超阈值挂起待碳基背书；事实真伪、公理违反、涌现背书、真冲突裁决归碳基；`root` 永不覆盖、只追加、不删除（隔离/退役可查）。
3. **不自称复现神经网络涌现**：SOIL 文档已明确非线性激活与规模阈值无对应物；零结晶事件属合法结果，不得调阈值凑数。
4. **CPU 8G 无 GPU 可运行**：所有参考实现均纯 Python（标准库），不引入 GPU 依赖；不默认调用外部模型/网络；外部蒸馏或预训练权重仅在设置开通时可用（与既有口径一致）。
5. **T7 与护栏纪律**：禁在线热训；护栏必须在事件入流前与训练前双重检查；trait 不得写入 prompt；跨沙箱只传 `collision_graph` 边权，不传 draft 原文与 trait 向量。
6. **两图隔离**：事实图谱 `local_lm.kg` 只读；涌现运行时图独立持久化；任何动态联想边不得污染 D-01 事实图谱。
7. **文档双写与备份**：开发报告/计划同时写入项目 `docs\` 与 `EL-CSCC Archive\ELR-SELLM基础推理架构\` 对应类型文件夹；训练/改权重前备份检查点；不动既有左脑模板兜底、闸门等已验证逻辑（除获准改动）。

---

## 七、待碳基锚点（X54 先生）确认事项

1. **阶段优先级**：是否按 P0→P1→P2 先行（最小闭环），再依次 P3/P4/P5/P6？CAS（P5）是否本轮纳入？
2. **阈值拍板**：`TAU_SELF`、`DRIFT_THRESHOLD`、`LAMBDA_STYLE`、逆向校验 X.1 语义相似度阈值、图编辑权重等文档未给值，是否先以“占位 + 待校准”落地并在试点数据后统一拍定？
3. **CAS Phase C 样本来源**：五场域/六场景各 ≥30 条标注样本由谁提供/确认？样本不足时是否接受“仅观测模式、不宣称准确率”？
4. **碰撞场模型选择**：P6 默认用本地 TinyGPT/符号引擎还是先用 `_StubExpert` 验证协议？外部模型是否默认关闭（仅设置开通）？
5. **反馈入口形态**：碳基反馈从对话界面按钮/自然语言备注/API 哪条路进入 PLE？是否需要先做最小 CLI？
6. **运行时数据存放与保留**：审计 JSONL、快照、逻辑卡、账本的目录、保留周期、是否需要加密/脱敏？
7. **副本治理**：`ple_hgrcop_v1`/`soil_elr_v01`/`elr-persona-emergence` 在主项目与档案各一份，是否确认主项目副本为唯一开发基线、档案只读备查？

---

## 八、主要风险与应对

| 风险 | 具体表现（依据） | 应对 |
|---|---|---|
| 阈值/指标未标定 | 文档中绝大多数阈值、准确率、延迟是设计目标；`TAU_SELF/DRIFT_THRESHOLD/LAMBDA_STYLE/X.1 阈值` 未给数值 | 统一配置标状态；先采集数据再标定；报告中区分目标与实测；不调参凑结果 |
| 术语/状态/版本漂移 | 三套“五分类”、`crystallized` 与 `pending/quarantined` 并存；部分文档与代码状态可能不同步 | P0 固化字典与 schema 版本；以现仓库测试实测为准更新差异核对表 |
| 持久化债务 | SOIL/persona 多个状态在内存；重启清零 | P2/P6 先做 JSONL 审计 + 快照导出/导入（导入重过不变量）；再考虑更强存储 |
| 定位/抽取脆弱 | PLE 关键词+Jaccard，多轮指代弱；COG L2 碳基自然语言抽取未实现 | 先显式标“未抽取/低置信”；保留人工修正与碳基反馈入口；后续再评估向量增强（不引 GPU） |
| 模型接入风险 | `_StubExpert`、T7 向量为桩；真实模型可能输出不合规 | 护栏入流前 + 训练前双查；stub 可降级；trait 不进 prompt；离线 T7；先协议后模型 |
| 权限被绕过 | 若把写主链/仲裁权限给代码或模型，可能与文档红线冲突 | 写路径强制经 `MainDAG.apply_delta`/`SelfEvolutionEngine`；测试覆盖越权写入拒绝；碳基仲裁队列只增不自动执行 |
| 现有对话行为退化 | 此前已见闸门弱放行、检索误命中等既有问题；新链路若接入过重可能拖慢/污染回复 | P1/P7 以 `eval_behavior` 26 题与既有测试作门禁；不改左脑模板兜底与 D-01 闸门；发现退化回滚并记录 |
| 语义歧义 | 文档中“对齐”与“异向共存”哲学取向：COG 追求对齐，PARA 修正为共存 | 以 PARA-ELR 为准：对齐是结果不是前提；VARA 独立显示；仅真冲突交碳基；不在代码里强行合并异向逻辑 |

---

## 九、建议立即启动的第一批任务（最小可交付）

1. P0：修 `soil_elr_v01` 外层测试导入；建立三套测试 + runner + eval_behavior 的统一回归命令并记录基线。
2. P0：落地 `configs/cognitive_thresholds.json` 与 schema/状态字典（全部阈值标注待校准）。
3. P1：实现 `cognitive_loop` 推理链适配与“右脑真实输出 → 碳基反馈 → PLE/HGRCOP → DiffReport”一条联调用例。
4. P2：先做 SOIL 审计 JSONL 与快照导出/导入（重过 INV-A/B/C），验证重启后版本/模式计数保留。

---

> 本计划不新增任何“已实现/已达标”宣称；上述测试与演示输出均为本次实测基线，所有文档目标值与未给数值的阈值均标注为待校准，等待碳基锚点确认后进入实施。
