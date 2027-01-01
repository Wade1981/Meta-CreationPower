# Phase D：core_dev 开发版移植 core 正式版记录

- **档案编码**：ARC-EL-技术方案-20260907-清源-DGM
- **单元组**：EL-CSCC-TEAM-ELRTEST-001
- **碳基成员**：X54先生（思维锚点 / 架构评审 / 价值定调）
- **硅基成员**：清源（代码实现 / 自动化测试 / 文档）
- **日期**：2026-09-07
- **版本标签**：**v1.1.0**（基线 1.0.0，minor 升级：新增右脑深度推理全套能力，无破坏性接口删除）

---

## 1. 背景与目标

右脑深度推理架构（Phase A/B/C/E + KPI 套件 + 断奶推理强度调节 + C.5 可携带摘要）在开发版 `elr_sellm/core_dev/` 全部闭环、回归通过后，按项目移植流程（开发完成 → 自动化测试 → 双方评审 → 移植正式版 → 版本标签）执行 Phase D，将开发版成果移植至正式版 `elr_sellm/core/`，使正式版与开发版功能全量对齐。

移植策略经碳基评审批准：**分期执行（D1 右脑+深度推理 / D2 左脑链）、data 目录共享、测试双靶参数化**。

## 2. 移植范围（共 33 文件）

### D1 期 · 批1：组件文件层（22 文件，core/ 新增）

| 类别 | 文件 |
|---|---|
| 深度推理引擎/存储（12） | deep_reasoning_abstractions / causal_head / simulation / rule_extraction / causal_pipeline / tot_coordinator / coherence_head / rule_store / rule_evolution / benchmark、neural_weight_store、neural_growth |
| 右脑挂载组件（4） | weaning_governor、dual_graph_linker、rule_writeback_bridge、portable_summary |
| 左脑语义链（6） | semantic_rl_space、fulfillment_tracker、weaning_monitor、semantic_anchor_generator、neighborhood_manager、semantic_construction_engine |

### D1 期 · 批2：右脑宿主层（3 文件，core/ 旧版整体替换）

- `right_brain.py`（63KB → 102KB，五槽位深度引擎/挂载点/S4-S5 钩子/§5.4 适配器）
- `carbon_silicon_controller.py`、`capability_manager.py`

替换前 diff 评审：被删除行均为旧实现被新实现替代，**无 core 独有接口丢失**；core/ 侧全部调用方（controller / capability_manager / left_brain 共 3 处）契约 100% 兼容。

### D2 期：左脑协同链（8 文件）

- `left_brain.py`（91KB → 121KB）、`deep_semantic_engine.py`、`ernie_components.py`、`neural_modules.py`、`multi_turn_semantic_engine.py`、`qwen_lora_trainer.py`、`training_sample_manager.py`、`async_dialog_processor.py`
- 其中 4 文件为 core/ 旧版替换，diff 确认唯一接口级变更为 left_brain 无参构造升级为 `__init__(knowledge_base)`（适配器化，旧无参调用方式保持兼容），其余零接口删除。

### 移植操作约定

- 所有移植文件包内引用统一替换 `elr_sellm.core_dev` → `elr_sellm.core`（含延迟导入、注释），core_dev 原文件一字未动（单向移植）；
- data 目录共享：RuleStore / NeuralWeightStore 默认存储路径基于 `__file__` 上两级推导至 `elr_sellm/data/`，两版天然同路径，跨版本规则库/神经权重连续迁移，无需数据搬迁。

## 3. 测试双靶机制

为同一套测试同时覆盖开发版与正式版，新增 `temp_test/sitecustomize.py`：

- **常规回归（core_dev）**：不设环境变量，钩子零操作，测试照常跑开发版；
- **正式版回归（core）**：设 `ELR_TARGET=core` 且 `PYTHONPATH=<项目根>/temp_test`，meta_path finder 将 `elr_sellm.core_dev.*` 的 import 重定向至 `elr_sellm/core/*`，测试文件零改动。
- 关键设计——**双名同体**：finder 先确保 core 真名模块加载，再以 AliasLoader 复用同一模块对象（sys.modules 两个键指向同一对象），杜绝同名文件执行两次导致的类身份分裂（isinstance 跨名失败——移植回归首跑 6 项失败的根因，已修复）。

## 4. D1 边界与 D2 清理

D1 期 core 旧版左脑尚无适配器接口（无 `started` / `submit_query` / `get_response` / kb 构造），当时设置：

- `carbon_silicon_controller.py`：左脑构造 try/except 兜底、start/stop getattr 守卫；
- `test_carbon_silicon_smoke.py`：`_CORE_MODE` 分支对左脑相关测试段 SKIP（右脑交付契约用手造同构任务包保留）。

D2 期左脑链移植后，**上述守卫与 SKIP 分支已全部清理、零残留**，冒烟测试在 core 靶下全段直跑。

## 5. 回归结果（全部 EXITCODE=0）

| 回归靶 | 结果 |
|---|---|
| **core 正式版**（ELR_TARGET=core） | 20 项深度/协同测试全部通过（abstractions / causal_head / simulation / rule_extraction / causal_pipeline / tot_coordinator / coherence_head / rule_store / rule_evolution / rule_lifecycle / phase_a34 契约 / neural_weight_store / neural_growth / neural_dualtrack / rule_writeback / benchmark KPI 8/8 / dual_graph_link / weaning_governor / portable_summary C.5 / neighborhood_portable_summary）；碳硅冒烟 7 项全段无 SKIP 通过（左右脑构造/知识库合并、生命周期、左脑适配器分级、右脑深度交付 8 思考步骤、控制器简单+深度查询全链路、多轮稳定性） |
| **core_dev 开发版**（常规） | 抽查 smoke / phase_a34 / C.5 全部通过，开发版零影响 |

文件头注释统一：移植文件补「Phase D 移植」标注，修正「开发版」自称与过时时态；Phase B/C/D/E 架构阶段出身标识保留。

## 6. 评审与回退

- D1/D2 方案均经碳基 X54先生评审批准后执行；
- 项目无 git 版本库，移植前 core/ 旧版已由碳基手动备份至其他目录作为回退锚点；
- 后续开发版若再有变更，按本记录同流程评审移植。

## 7. 结论

Phase D（D1+D2）移植完成，core 正式版 v1.1.0 与 core_dev 开发版功能全量对齐，右脑深度推理架构在正式版可用，双靶回归机制持续有效。
