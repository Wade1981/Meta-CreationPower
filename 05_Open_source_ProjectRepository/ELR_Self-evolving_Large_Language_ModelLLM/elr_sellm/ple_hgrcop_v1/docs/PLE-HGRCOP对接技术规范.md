# PLE ↔ HGRCOP 对接技术规范 v0.1

**文档性质**：工程实施规范（内部工作台）
**所属体系**：ELR工程化社会学 · 碳硅协同工具链
**关联资产**：PLE编码器 v0.2 / HGRCOP协议 / 认知锚点系统 / 差异报告五分类
**日期**：2026-10-30
**状态**：原型验证阶段，指标栏未实测一律留【待填】

---

## 1. 目标

把碳基用户的**非形式化感知反馈**（"太武断了""跳了一步""数据不对"）
经 PLE 编码器转为 `List[GuidanceSignal]`，
输入 HGRCOP 引擎完成**节点级局部修正 + 置信度拓扑传播 + 正逆双链校验**，
输出修正后推理链与差异报告，形成可迭代闭环。

> 设计红线：fact_error 只冻结标记、不自动改写事实；direction_wrong 只打标、不自动重构。
> 判断权始终留在碳基侧。

## 2. 数据流

```
反馈文本
  │ ① MultiLabelPLEEncoder.encode()
  ▼
List[GuidanceSignal]
  │ ② 按 severity 降序、confidence 降序排序
  ▼
HGRCOPEngine.run(HGRCOPInput)
  │ ③ 逐信号派发图编辑动作
  │ ④ 置信度沿依赖边传播（α，短板效应）
  │ ⑤ 正向校验（孤立/环） + 逆向校验（前提可追溯）
  ▼
HGRCOPOutput { modified_chain, diff_report, execution_log, version }
```

## 3. 接口契约

### 3.1 HGRCOPInput

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| chain | ReasoningChain | 是 | 当前推理链 DAG |
| signals | List[GuidanceSignal] | 是 | PLE 输出，允许空（仍跑校验） |
| field_profile | string | 否 | 场域名，默认 deep_analysis |
| alpha | float | 否 | 传播因子，默认 0.5 |

### 3.2 HGRCOPOutput

| 字段 | 类型 | 说明 |
|---|---|---|
| modified_chain | ReasoningChain | 修正后推理链 |
| diff_report | DiffReport | 图编辑距离 + 差异节点五分类 |
| execution_log | List[ExecStep] | 每步执行记录，可审计 |
| version | int | 链版本号，每次图编辑自增 |

### 3.3 GuidanceSignal（沿用 PLE v0.2）

`target_node / issue_type / description / suggestion / severity / confidence`

## 4. 修正动作派发表

| issue_type | 引擎动作 | 置信度传播 |
|---|---|---|
| fact_error | 内容标 `[待核实]`，冻结 | 否（等人审） |
| logic_jump | 目标前插 `[待填充]` 中间节点 | 是（新节点 0.8） |
| over_confidence | 节点置信度 ×0.6 | 是 |
| missing_premise | 目标前插前提节点 | 是 |
| redundant_step | 删节点并重连上下游 | 是 |
| direction_wrong | 打标，交人工重构 | 否 |

## 5. 置信度传播

```
new_c(n) = old_c(n) × (1 − α × (1 − parent_conf))
下游取所有父节点中最低置信度作驱动源（短板效应）
```

| 场域 | α | 含义 |
|---|---|---|
| deep_analysis | 0.7 | 敏感，错一步传到底 |
| urgent_decision | 0.3 | 波动小、快 |
| casual_chat / creative | 0.4 | 宽松 |

## 6. 差异节点五分类

`added / removed / content_changed / confidence_shift / branch_split`

`branch_split` 专用于双向校验发现的前提不可追溯与结构异常（孤立节点、环）。

## 7. 场域适配（读认知锚点）

| 场域 | α | 校验强度 | 差异报告粒度 |
|---|---|---|---|
| deep_analysis | 0.7 | 正逆全跑 | 逐节点 |
| urgent_decision | 0.3 | 仅关键节点 | 结论+置信度 |
| casual_chat | 0.4 | 宽松 | 总结性 |
| creative | 0.4 | 宽松，允许隐喻 | 总结性 |

## 8. 验证指标

| 指标 | 设计目标 | 实测 |
|---|---|---|
| 单轮闭环耗时 | < 2s | 【待填】 |
| 用户接受率 | ≥ 80% | 【待填】 |
| 达成共识轮次 | ≤ 3 | 【待填】 |
| 内耗率下降 | ≥ 15% | 【待填，需先定义测量公式】 |

> 纪律：指标栏未实测一律留【待填】，不把设计目标当效果写。

## 9. 已知限制

1. 逆向校验为**启发式**（靠边结构与节点类型判前提完备），不是语义级证明。
2. fact_error 只冻结、不改写，避免硅基自作主张。
3. direction_wrong 不自动重构，必须碳基给新起点。
4. 节点定位在短反馈、无显式 ID 时仍弱；v0.3 计划做**按意图分段定位**。
5. 本次原型为单进程内存 DAG，未接持久化版本库与外部 LLM；属"闭环逻辑验证"，非生产级。

---

## 10. 配套文件

| 文件 | 作用 |
|---|---|
| `ple_hgrcop/__init__.py` | 包导出 |
| `ple_hgrcop/types.py` | 数据结构（IssueType / GuidanceSignal / ReasoningChain） |
| `ple_hgrcop/graph.py` | DAG：拓扑、传播、局部修正、正逆校验、diff |
| `ple_hgrcop/engine.py` | HGRCOPEngine：信号派发 + 闭环输出 |
| `ple_hgrcop/ple.py` | PLE 编码器 v0.2（多标签 + 节点定位 + 领域提示） |
| `ple_hgrcop/demo_chain.py` | 试点场景推理链 |
| `run_pilot.py` | 社区垃圾站议事会试点模拟 |
| `tests/test_closed_loop.py` | 闭环单元测试 |
| `pilot_audit.json` | 试点运行后自动生成的审计日志 |
