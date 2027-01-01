# ELR-SELLM Edge 开发报告：右脑深度推理架构实现核对与后续开发计划

- **档案编码**：ARC-EL-技术方案-20260907-清源-01-DGM
- **单元组**：EL-CSCC-TEAM-ELRTEST-001
- **碳基成员**：X54先生（思维锚点 / 架构评审 / 价值定调）
- **硅基成员**：清源（代码实现 / 核对 / 文档）
- **日期**：2026-09-07
- **核对基准**：
  - 《ELR-SELLM右脑深度推理架构设计报告》v1.0（2026-09-03，下称「架构报告」）
  - 《ELR-SELLM双版本架构-Hub与Edge整体技术方案》（2026-09-06，下称「双版本方案」）
- **核对代码基线**：`elr_sellm/core_dev/`（开发版）与 `elr_sellm/core/`（正式版 v1.1.0，2026-09-07 移植对齐）
- **核对方法**：逐条功能项 → Grep/Read 代码实证（文件+方法+行）→ 测试文件与回归结果交叉验证，未实现项不以推断代替证据。

---

## 一、总体结论

| 范围 | 计划项 | 已实现 | 部分实现 | 未实现 |
|---|---|---|---|---|
| 架构报告 Phase A（基础设施/接口修复） | 4 | 4 | 0 | 0 |
| 架构报告 Phase B（核心推理引擎） | 4 | 4 | 0 | 0 |
| 架构报告 Phase C（质检/ToT/回写闭环） | 5 | 3 | 1（C.2） | 1（C.3 内 2 条反馈通道） |
| 架构报告 Phase D（评审/移植/文档） | 4 | 2 | 0 | 2（D.3/D.4 文档） |
| 架构报告 §5 横向协同 | 8 条 | 5 | 1 | 2 |
| 架构报告其他设计项（DOT/五维评估/对位融合/容量闸门） | 4 | 0 | 1（生命周期分层替代） | 3 |
| 报告外增量（规则自演化 D 系 / 神经双轨 E 系 / KPI 套件 / 断奶调节器） | — | 全部完成 | — | — |
| 双版本方案 Phase F（Edge 功能模型装载层） | 4 | 2 | 1（F.4） | 1（F.3 消化通道） |
| 双版本方案 Phase H/G/I/J（Hub 侧） | 4 | 0 | 0 | 4（未启动，按方案本就后置） |

**Edge 侧内源认知内核（右脑五引擎 + 规则演化 + 神经生长 + 双图协同 + 跨会话摘要 + 断奶调节）已全部落地并移植正式版 v1.1.0；剩余缺口集中在「表达/评估/融合层打磨」与「Edge 功能模型消化闭环 F.3」，Hub 侧四阶段按方案尚未启动。**

---

## 二、已实现清单（有代码 + 有测试 + 回归证据）

### 2.1 Phase A：基础设施与接口修复 ✅ 全部完成

| 项 | 实现证据 | 测试证据 |
|---|---|---|
| A.1 RightBrain 可选参构造 + start/stop/submit_deep_task/get_deep_delivery 适配器 | `core_dev/right_brain.py`（§5.4 适配器，`get_right_brain/get_global_right_brain` 工厂） | test_carbon_silicon_smoke.py 7 项全过 |
| A.2 统一 Rule/RuleGraph/ReasoningStep/RuleType 数据结构 | `deep_reasoning_abstractions.py` | test_deep_reasoning_abstractions.py |
| A.3 ToTReasoner 外壳保留、内部接引擎、LLM/模板回退 | `right_brain.py` TreeOfThoughtsReasoner（外壳 reason() 签名不变，内部 try-import 协调器） | test_deep_reasoning_phase_a34.py（契约） |
| A.4 S4/S5 五引擎接入点预埋（try-import + 降级 note 词表） | `_load_deep_engines()` + `_call_deep_engine()`（含调用计数埋点，对应架构报告 §9 风险缓解项） | test_deep_reasoning_phase_a34.py |

### 2.2 Phase B：核心推理引擎 ✅ 全部完成

| 项 | 实现证据 | 测试证据 |
|---|---|---|
| B.1 因果推演头（forward/backward/abductive/counterfactual 四推理 + eq/op/imp/prop/def/forall/exists 七表达式解析 + 变量绑定 + derived_rules 防循环） | `deep_reasoning_causal_head.py` | test_deep_causal_head.py（偶数之和涌现/溯因/反事实） |
| B.2 内源演化模拟器（数学/物理/社会/经济/逻辑 5 域双轨 + What-if intervention + history 时间序列 + export_results JSON） | `deep_reasoning_simulation.py` | test_deep_simulation.py（5 域各 10 步 + 干预导出） |
| B.3 规律抽取管线（6 类正则模式 + 智能分句 + 依赖边构建 + RuleValidator 预检） | `deep_reasoning_rule_extraction.py` | test_deep_rule_extraction.py |
| B.4 三引擎接入 S4 + 因果×仿真交叉验证管线 + LLM 回退保留 | `deep_reasoning_causal_pipeline.py` + right_brain S4（cross_validation 融合置信度、弱规则升降级裁决） | test_deep_causal_pipeline.py |

### 2.3 Phase C：质检 / ToT / 回写闭环

| 项 | 状态 | 证据 |
|---|---|---|
| C.1 纠错自洽头（5 检查器：逻辑一致/规则冲突/边界/循环/8 公理；5 级严重度；MEDIUM 自动 clamp；乘法置信衰减；CRITICAL 不自动改） | ✅ | `deep_reasoning_coherence_head.py` + test_deep_coherence_head.py（注：报告 §6.1 写 test_deep_coherence.py，实际命名 test_deep_coherence_head.py，内容对应） |
| C.2 ToT 搜索协调器 | 🟡 **部分**，详见 §3.2 | `deep_reasoning_tot_coordinator.py` + test_deep_tot_coordinator.py |
| C.3-a 质检门嵌入 S4→S5 + 规律回写 RuleGraph | ✅ | right_brain S5 质检钩子；B.3 抽取入图 + D.2 演化 |
| C.3-b 右脑高置信规则回写左脑 semantic_map anchor | ✅ | `rule_writeback_bridge.py`（verification_count>5 且 confidence>0.9 闸门，source="learned"）+ test_rule_writeback.py（70 断言） |
| C.3-c CRITICAL→FulfillmentTracker 负奖励、final_score→兑现加权 | ❌ **未实现**，详见 §3.3 | right_brain.py 全文无 fulfillment/record_failure 引用（Grep 实证） |
| C.4 NeighborhoodManager 双图联动（共现>10 强提示 / provides_input→operation_shared 边 / 0.3 置信联动） | ✅ | `dual_graph_linker.py`（LINK_FACTOR=0.3、min_count=10 严格按报告 §5.2）+ test_dual_graph_link.py（53 断言） |
| C.5 PortableSummary 三字段（rule_graph_snapshot / reasoning_state / coherence_profile）+ Loader 按 ID 合并不覆盖本地演化 | ✅ | `portable_summary.py` + test_portable_summary_c5.py（76 断言，含会话1→会话2 恢复闭环） |

### 2.4 Phase D：评审、移植 & 文档

| 项 | 状态 | 证据 |
|---|---|---|
| D.1 双方代码审查 | ✅ | D1/D2 方案均经碳基批准后执行 |
| D.2 移植 core/ 正式版 | ✅ | 33 文件移植完成（深度推理 12 + 挂载组件 4 + 左脑语义链 6 + 宿主 3 + 左脑链 8），双靶回归全过，v1.1.0 已打标，移植记录：`docs/deep_reasoning/PhaseD-core_dev移植core正式版记录-20260907.md` |
| D.3 各引擎使用说明 / API 参考文档 | ❌ **未做**，详见 §3.6 | docs/deep_reasoning/ 现有设计/评审/方案类文档，无独立 API 参考 |
| D.4 README 核心模块表补充新文件 | ❌ **未做**，详见 §3.6 | README.md 全文无 deep_reasoning/causal_head 等条目（Grep 实证） |

### 2.5 架构报告外的增量（报告路线图未列、已按后续方案完成）

| 增量 | 文件 | 测试 |
|---|---|---|
| 规则库持久化（原子写/容错加载/生命周期 active-dormant-archive） | `deep_reasoning_rule_store.py` | test_deep_rule_store.py / test_deep_rule_lifecycle.py |
| 规则自演化管理器（裁决落地/使用记录/反馈回流/节流落盘） | `deep_reasoning_rule_evolution.py` | test_deep_rule_evolution.py |
| 神经权重持久化（seed_lora 命名空间、原子写） | `neural_weight_store.py` | test_neural_weight_store.py |
| 端侧微学习闭环（偏好适配器 bigram+线性头，numpy ~65K 参数，margin ranking） | `neural_growth.py` | test_neural_growth.py |
| 神经↔符号双轨（生命周期/裁决信号回灌神经权重；神经联想经 B.3+D.2 闸门入图） | right_brain E.4 钩子 | test_neural_dualtrack.py |
| KPI 量化评测套件（8 项 KPI，报告 §8 全部指标可测） | `deep_reasoning_benchmark.py` | test_deep_benchmark.py（8/8 KPI PASS） |
| 断奶监视器→右脑推理强度调节（full_external/hybrid/pure_internal 三档闸门，pure_internal 禁 LLM 回退、内源降阈） | `weaning_governor.py` | test_weaning_governor.py（66 断言） |

### 2.6 双版本方案 Phase F（Edge 功能模型装载层）

| 项 | 状态 | 证据 |
|---|---|---|
| F.1 能力槽位挂载协议（懒加载/降级/无参构造） | ✅ | 右脑 llm_model 槽位经 capability_manager 懒加载，模型缺失无缝降级 |
| F.2 Qwen2 本地装载与语言生成调用 | ✅ | 左脑 QwenLoRATrainer 装载 Qwen2-0.5B（本地 ModelScope 路径，CPU）；右脑 invoke_model 调用链通（冒烟实测深度交付 8 思考步骤） |
| F.3 功能模型产物 → B.3 抽取 → D.2 验证入内源 | ❌ **未实现**，详见 §3.4 | LLM 产物（tot_result["llm_reasoning"]）仅作交付文本，未接抽取入图通道（神经产物入图 E.4 通道已有，功能模型产物未复用该闸门） |
| F.4 断奶监视器依赖度计量 | 🟡 **部分** | 左脑侧内源覆盖率/成功率计量完整（weaning_monitor + governor 三档调节已驱动推理强度）；右脑 LLM 回退调用频率/产物采纳率未纳入计量口径 |

---

## 三、未实现 / 部分实现项（逐项附证据与影响）

### 3.1 左脑→右脑语义种子通道未接线（架构报告 §5.1 方向 A 第 1/2 条）

- **报告要求**：① 左脑 understand() 的 operations（词→操作映射）作为右脑 forward_chain 初始 facts；② 左脑 solidified（验证>10、置信>0.8）词汇转写为规则图 OPERATION/RELATION 种子规则。
- **代码实证**：`rule_writeback_bridge.py` 文件头自述「与架构报告 §5.1 方向 A（左脑 solidified 词→规则种子）合起来构成闭环」——即方向 B（规则→语义）已做、方向 A（语义→规则种子）**未做**；right_brain.py 全文无 solidified/get_semantic_map_snapshot 消费点（Grep 实证）。
- **影响**：规则图的初始知识供给目前仅靠 B.3 从本轮文本抽取 + 内置种子规则，左脑已 solidified 的语义成果不能直接成为推理事实，内源冷启动覆盖率提升慢。

### 3.2 ToT 协调器为「角度多路」而非「规则链树搜索」（C.2 部分实现）

- **报告要求（§4.6 五步）**：Expand 基于因果头 forward_chain 扩 N 路 / backward_chain 生成必要条件链；Evaluate 四维评分（规则置信度 0.4 + goal 语义 0.3 + 链长 0.15 + 验证计数 0.15）；Prune top-K；**Backtrack 死路回溯父节点**；Assess 输出最佳 + **2-3 条次优路径对照 + 共识/分歧点**。
- **代码实证**（`deep_reasoning_tot_coordinator.py`）：已实现多角度候选展开、相关度评分、top_k=3 剪枝、深度推进、best_path 输出；**未实现**：① 分支生成不接因果头规则链（内置思考角度模板 + LLM 生成，非 forward/backward 链扩展）；② 无死路回溯（search() 无 backtrack 逻辑）；③ 无次优路径列表与共识/分歧输出（返回仅 best_path + kept_branches 名）；④ 评分维度为角度触发相关度，非报告四维。
- **影响**：ToT 目前是「多视角启发式 + LLM 发散」，不是形式化规则图上的树搜索；可解释性多路对照能力弱于设计。

### 3.3 右脑质检/价值信号未回流左脑 FulfillmentTracker（§5.1 方向 B 第 2/3 条）

- **报告要求**：CoherenceHead CRITICAL 问题 → `FulfillmentTracker.record_failure()` 负奖励；右脑 final_score → 兑现成功加权因子。
- **代码实证**：right_brain.py 无 fulfillment_tracker / record_failure 任何引用（Grep 实证）；record_failure 现仅左脑 semantic_construction_engine 内部调用。
- **影响**：右脑推理失败/高质量信号不进入左脑内源兑现率统计，断奶监视器的 success_rate 口径缺右脑维度，断奶决策依据不完整。

### 3.4 Edge 功能模型消化闭环未接线（双版本方案 F.3 / 验收 EF-3）

- **报告要求**：Qwen2 等功能模型产物不直接采信，必经 B.3 抽取 + D.2 验证后方可入规则图（边界原则 3）。
- **代码实证**：E.4 神经产物入图通道完整（right_brain S4「神经产物入图」钩子），但 LLM 回退产物 `llm_reasoning` 仅流入交付文本，无抽取入图调用。
- **影响**：EF-3 验收项不达标；功能模型使用过程不产生内源知识积累，「使用→消化→少依赖」的断奶闭环在右脑侧缺一环。

### 3.5 三项表现层设计未落地

| 项 | 报告位置 | 代码实证 | 影响 |
|---|---|---|---|
| DOT/D3 推理链可视化图 | §3.1 Layer5 交付物①「可选 DOT 可视化图」、§10 参考原型含 DOT | deep_reasoning_*.py 全文无 dot/graphviz/visualize（Grep 实证） | 交付物无可视化图，可解释性少一载体（文本 trace 已有） |
| S6 五维价值评估加权（准确性0.3/深度0.2/创新0.2/实用0.2/完整0.1） | §3.3 S6 行 | `_stage6_value_evaluation()` 仍为固定 total_score=0.7 + heart_memory 旧评估（right_brain.py L1824-1841） | 交付物价值分无区分度，且 §5.1 方向 B 第 3 条加权因子缺数据源 |
| 思维对位融合（去重+冲突检测+优先级标注） | §2.2 差距表 | controller `_integrate_responses()` 仍为 `f"{左脑}\n{右脑}"` 纯拼接（carbon_silicon_controller.py L143-156） | 左右脑结论重复/矛盾时直接并列暴露，整合质量低于设计 |
| 规则图容量闸门（上限 10000 + LRU + 低置信淘汰） | §9 风险缓解表第 1 行 | 无硬上限/LRU 代码；已有 active/dormant/archive 生命周期分层（D.3）部分缓解——休眠/归档规则移出活跃池，但无总数闸门 | 超长会话规则膨胀风险仍在（当前规模下不紧迫） |

### 3.6 Phase D 文档收尾两项

- **D.3 引擎使用说明/API 参考**：未编写（现有文档为设计报告、评审报告、方案、移植记录，缺 API 参考）。
- **D.4 README 核心模块表**：README.md 未收录 12 个 deep_reasoning_* / neural_* / 挂载组件文件，模块表仍为移植前状态。
- **测试侧配套缺口**：报告 §6.1 清单中的 `test_deep_reasoning_full_loop.py`（Phase C 端到端闭环单测）未单独建立；当前闭环由 test_deep_causal_pipeline + test_rule_writeback + test_dual_graph_link + test_portable_summary_c5 + 冒烟测试组合覆盖，证据链完整但缺一个「抽取→推理→ToT→质检→回写→跨会话」全链路单测锚点。

### 3.7 Edge 验收未测项与 Hub 侧

- **EF-1**（装载 Qwen2 后常驻内存 <2GB、交互延迟 <2s）：未做量化验收实测；
- **EF-2**（卸载功能模型后内核独立、降级 note 可见）：governor pure_internal 禁 LLM 路径已具备，未做专项验收演练；
- **EJ-2/J.3**（断奶端到端演练：使用→消化入内源→依赖度下降）：F.3 未接线前无法完整演练；
- **Phase H/G/I/J（Hub 侧）**：同分词器蒸馏网络、MoE 五专家教师、权重分发仓库（MANIFEST/sha256/签名/增量）、双端集成验收——按双版本方案「F→H→G→I→J、逐阶段碳基批准」纪律，**均未启动**，属计划内后置。

---

## 四、未实现部分开发计划（重新排期）

排序原则：**先补闭环缺口（影响内源积累与断奶数据口径），再做表现层打磨，Hub 侧待 Edge 闭环验收后启动**。每阶段遵循 core_dev 落地 → temp_test 测试 → 全量回归 → 碳基评审 → 移植 core 的既定纪律。

### Phase F+（Edge 消化闭环 · 建议最高优先级）

| 序号 | 任务 | 产出 | 验收 |
|---|---|---|---|
| F+.1 | 功能模型产物消化通道：LLM 回退文本复用 E.4 既有闸门（B.3 抽取 → 因果头图待验证 → D.2 裁决）入图，未验证绝不入图 | right_brain S4 钩子（try-except 不阻断） | 新测试：LLM 产物 → 规则入图 + 坏产物被拒；EF-3 达标 |
| F+.2 | 右脑信号回流 FulfillmentTracker：CRITICAL 质检 → record_failure；final_score → 成功加权 | right_brain S5 钩子 + tracker 接口适配 | 新测试：CRITICAL 后 tracker 失败记录+1；断奶 success_rate 含右脑维度 |
| F+.3 | 断奶计量口径补全：右脑 LLM 调用频率/产物采纳率纳入 weaning_monitor 指标 | weaning_monitor/governor 扩展 | 新测试：pure_internal 下 LLM 调用计数为 0 |
| F+.4 | Edge 验收实测：EF-1 内存/延迟量化、EF-2 卸载演练、EJ-2 断奶端到端演练 | 验收报告 md | 三项验收留实测数据 |

### Phase C+（闭环补强 · 高优先级）

| 序号 | 任务 | 产出 | 验收 |
|---|---|---|---|
| C+.1 | 左脑语义种子通道：solidified 词汇 → OPERATION/RELATION 种子规则入图；operations → forward_chain 初始 facts | 新建 semantic_seed_bridge（支撑组件模式）或 dual_graph_linker 扩展 | 新测试：solidified 词入图、facts 驱动推理 |
| C+.2 | test_deep_reasoning_full_loop.py 端到端闭环单测（抽取→因果+仿真→ToT→质检→回写→摘要恢复） | temp_test 新测试 | 全链路单测 EXITCODE=0 |

### Phase C++（推理与表现层深化 · 中优先级）

| 序号 | 任务 | 产出 | 验收 |
|---|---|---|---|
| C++.1 | ToT 真树搜索：接因果头 forward/backward 链扩分支、四维评分、死路回溯、次优路径+共识/分歧输出 | tot_coordinator 升级（外壳不变） | 测试扩：≥3 路规则链分支、回溯触发、次优对照非空 |
| C++.2 | S6 五维价值评估（0.3/0.2/0.2/0.2/0.1 加权，数据取自 trace/质检/演化信号） | right_brain _stage6 重写 | 测试：deep 档评分区分度、五维字段齐全 |
| C++.3 | 思维对位融合：左右脑结论去重、冲突检测标注、优先级排序 | controller _integrate_responses 重写 | 测试：重复内容去重、矛盾内容带冲突标注 |
| C++.4 | DOT 推理链可视化（纯标准库生成 DOT 文本，不引入 graphviz 依赖） | 交付物可选字段 dot_graph | 测试：典型推理产出合法 DOT |
| C++.5 | 规则图容量闸门：上限 + LRU/低置信淘汰 + 归档冷数据联动 | rule_store 扩展 | 测试：超上限淘汰策略生效 |

### Phase D+（文档收尾 · 随近期批次完成）

| 序号 | 任务 |
|---|---|
| D+.1 | 编写《右脑深度推理引擎 API 参考》（12 引擎/组件的构造、方法签名、返回结构、降级 note 词表） |
| D+.2 | README.md 核心模块表更新（补全部新增文件与双版本目录说明） |

### Hub 侧（Phase H → G → I → J · 待 Edge 闭环评审后由碳基批准启动）

H 同分词器蒸馏（PPL≤2539 发布门）→ G MoE 五专家+Ray 集群 → I 权重分发仓库（MANIFEST/sha256/签名/增量）→ J 双端集成验收。本报告不展开，以双版本方案 §5-§8 为准。

---

## 五、核对诚实性说明

1. 本报告所有「未实现」结论均有 Grep/Read 代码实证（文件+方法+行或零命中），不以测试通过推断功能存在；
2. 测试侧未发现「改断言迁就实现」的情况；但 test_deep_reasoning_full_loop.py 端到端单测缺失已如实列为缺口（C+.2）；
3. KPI 套件 8/8 PASS 的语料为引擎能力贴合的构造题库（数学规则/模板句式），真实开放语料下的抽取召回与推理准确率尚未经大规模实测，§8 KPI 的「100 题数学准确率 ≥90%」等指标在开放语料下的表现需在 F+/C+ 阶段后补大规模评测；
4. core/ 与 core_dev/ 双靶回归机制（ELR_TARGET 钩子）持续有效，本报告核对结论对两版同时成立。

---

<p align="center">
  <strong>ELR-SELLM Edge 开发报告 · 2026-09-07</strong><br>
  <em>内源内核已成，消化闭环与表现层为下一程</em>
</p>
