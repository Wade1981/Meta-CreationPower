# ELR-SELLM 右脑深度推理架构设计报告

> **文档定位**：右脑深度推理子系统的架构设计、集成方案与实施路线图。基于 `docs/deep_reasoning/` 目录下6份参考实现（规律抽取管线、因果推演头、内源演化模拟器、纠错自洽头、高级推理引擎1.1/1.2）+ 现有 `core_dev/right_brain.py` 的6阶段流水线骨架设计。
>
> **团队归属**：ELR碳硅协同开发单元组（EL-CSCC-TEAM-ELRTEST-001）
> **设计日期**：2026-09-03
> **硅基成员**：清源（架构实现）
> **碳基成员**：X54先生（思维锚点/评审）

---

## 一、架构目标与设计原则

### 1.1 架构目标

在现有 `RightBrain` 6阶段流水线骨架之上，集成 docs/deep_reasoning/ 中已完成原型验证的五大核心推理引擎，使 ELR-SELLM 右脑从**LLM+模板驱动的浅层推理器**升级为**基于形式化规则图的多路径并行深度推理引擎**，具备：

| 目标 | 达成标准 |
|------|---------|
| **可推理** | 从规则图上做正向链/反向链/溯因/反事实四种推理，而非模板句子替换 |
| **可追溯** | 每步结论都能追溯到 rule_id + 输入变量绑定 + 推导链，可审计可回溯 |
| **可自洽** | 结论输出前经过 5 维度质检：逻辑一致/规则冲突/边界违规/推理链循环/公理合规 |
| **可演化** | 从对话语料/文档/记忆中抽取规律形成 RuleGraph，推理后动态更新置信度，支持知识涌现 |
| **可仿真** | 对数学/物理/社会/经济/逻辑五域做离散时间动态演化，支持 What-if 干预实验 |
| **可协同** | 与左脑语义理解引擎（EnhancedSemanticConstructionEngine）、邻域管理器（NeighborhoodManager）、可携带摘要（PortableSummary）形成闭环 |

### 1.2 设计原则

1. **骨架复用**：不推翻现有 RightBrain 6 阶段流水线，而是把新引擎嵌入到各阶段内部。保证现有接口不破坏。
2. **渐进替换**：现有能力（模板ToT/知识库/LLM回退）作为最低档保留，新引擎作为最高档插入，引擎不可用时自动降级。
3. **数据结构统一**：Rule/Ruleraph/ReasoningStep 数据结构全系统对齐，参考 docs/deep_reasoning 6个py文件的通用字段。
4. **纵深防御**：从规律抽取（预检查）→ 推理阶段（防循环集合）→ 质检关（5检查器+置信度衰减），三级拦截问题。
5. **理论有根**：架构设计严格对应「压缩即智能」「Othello-GPT世界模型」「思维链=暂存内存」三大LLM理论命题（参见语义理解和生成.md）。

### 1.3 设计约束（与项目规则对齐）

- **运行时约束**：8GB 内存、纯 CPU（训练/推理）、可选 NN 模块（PyTorch 等用 try-import 方式接入，不可用时自动降级）
- **代码位置**：开发版代码写入 `core_dev/`，评审通过后移植 `core/`
- **测试规则**：每新增一个核心引擎，配套独立测试脚本，测试文件放入 `temp_test/`
- **文档规则**：本 md 文档与相关设计文档存放于 `docs/deep_reasoning/`

---

## 二、现状评估与差距分析

### 2.1 现有右脑（RightBrain）已有能力

现有 `core_dev/right_brain.py` 与 `core/right_brain.py` 代码相同，已实现：

| 能力 | 说明 |
|------|------|
| 6 阶段流水线骨架 | Token处理 → 上下文维护 → 思考安排 → 深度推理 → 交付物 → 价值评估，这是**不丢的骨架** |
| 标准化任务包协议 | 与左脑定义了 analyze_complexity 握手 + submit_task_packet 任务包 + 返回格式，接口清晰 |
| 语义包队列 + 线程安全标记 | 最大 5 包，FIFO 调度 |
| 复杂度 4 档分级 | simple / medium / deep / deliverable |
| 3 级推理回退 | 并行引擎 → LLM → 规则模板 |
| 4 级交付物回退 | LLM → 知识库 → 联想灵感 → 启发式 |
| 联想灵感涌现接口 | 接入深语义 Transformer，规则联想回退 |
| 伙伴画像方案评分 | 正负关键词加权 |
| 成本闸门 | evaluate_cost() 决定 local / cloud / hybrid |
| 知识蒸馏接口 | learn_from_qwen_teacher() |
| 多记忆系统接入点 | 全部 try-import（Token 系统/神经元记忆/心域记忆/神经网络引擎...） |

### 2.2 关键差距（与高级推理引擎对比）

| 维度 | 现有右脑 | 目标（高级推理引擎） | 严重度 |
|------|---------|-------------------|--------|
| **推理范式** | 模板替换 + LLM 单次调用 | RuleGraph + 正向链/BFS反向链/溯因/反事实 四推理 | 🔴 致命 |
| **Tree of Thoughts** | 单路径线性模板，无分支、无剪枝、无多路径搜索 | 扩展 N 路候选 → 打分 → 剪枝 → 回溯 → 选择最优路径（真正的ToT） | 🔴 高 |
| **知识表示** | 10 条硬编码静态知识库条目 + LLM 隐式知识 | Rule/Ruleraph 动态记忆池，支持变量绑定、依赖边、置信度动态演化、验证计数 | 🔴 高 |
| **规律抽取** | 无 | RuleExtractionEngine：6 类正则模式（定义/等式/运算/蕴含/属性/量词）+ 依赖图构建 | 🟠 高 |
| **因果推演头** | 无 | CausalReasoningHead：正向链 forward_chain + BFS 反向链 backward_chain + abductive + counterfactual，7 类表达式真解析（op/imp/eq/prop/def/forall/exists） | 🔴 致命 |
| **内源演化仿真** | 无 | InnerSimulationEngine：数学/物理/社会/经济/逻辑 5 域双轨场域动态演化，离散时间步进，支持 What-if 干预 | 🟠 高 |
| **纠错自洽头** | 无 | CoherenceHead：5 检查器流水线（逻辑一致/规则冲突/边界违规/推理链循环/公理合规）+ 严重性 5 级分级 + MEDIUM 以下自动 clamp + 置信度乘法衰减 | 🟠 高 |
| **推理可追溯性** | reasoning_steps 是模板字符串列表，无结构 | ReasoningStep：step_id + rule_id + inputs/outputs + method + chain + 变量绑定 + timestamp → 完整推理录像 | 🟡 中 |
| **控制器接口** | CarbonSiliconController 调用 `submit_deep_task()/get_deep_delivery()/start()/stop()`，RightBrain 均无这些方法 → 运行时必崩 | 控制器与右脑统一使用 submit_task_packet + process_semantic_task 接口 | 🔴 高 |
| **响应整合** | 纯字符串拼接（左脑+换行+右脑） | 思维对位融合（去重+冲突检测+优先级标注） | 🟡 中 |
| **质量评估** | 固定 0.7 分 | 5 维加权：准确性 0.3 + 深度 0.2 + 创新 0.2 + 实用 0.2 + 完整 0.1 | 🟡 中 |

### 2.3 必须先修复的运行时缺陷（Phase A 零号任务）

1. CarbonSiliconController.__init__ 传 2 个参数给 RightBrain() → RightBrain.__init__ 改为可选参构造。
2. Controller 调用 start()/stop()/submit_deep_task()/get_deep_delivery() → RightBrain 补适配器方法，内部转调现有 process_semantic_task/get_result。
3. 修复后跑通碳硅协同控制器主流程（冒烟测试）。

---

## 三、总体架构

### 3.1 六层架构图

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    右脑深度推理六层架构（Right Brain v2.0）                   │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  Layer 0：输入层（与现有6阶段骨架1:1对齐，直接复用）                           │
│  ┌─────────────┐   ┌──────────────┐   ┌──────────────┐                      │
│  │  S1-Token    │   │ S2-上下文维护 │   │ S3-思考安排   │                      │
│  │  处理        │   │              │   │ (复杂度分级)  │                      │
│  └──────┬──────┘   └──────┬───────┘   └──────┬───────┘                      │
│         │                 │                  │                               │
└─────────┴─────────────────┴──────────────────┴──────────────────────────────┘
          │                                    │
          ▼                                    ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│  Layer 1：规律层（新增 · 知识供给中枢）                                      │
│  ┌─────────────────────┐           ┌────────────────────────┐                │
│  │ 规律抽取管线         │──────────▶│  共享规则图 RuleGraph   │                │
│  │ (RuleExtraction)    │  写入      │ (动态记忆池底层结构)    │                │
│  │ ·智能分句+6正则模式  │           │ · Dict存Rule            │                │
│  │ ·生成Rule+依赖图    │  读取      │ · edges三元组+依赖边    │                │
│  │ ·RuleValidator预检  │◀──────────│ · confidence/verify_cnt  │                │
│  └─────────────────────┘           └────────────┬───────────┘                │
│       ▲                                          │                            │
│       │ 语料/对话/文档/记忆                       │ 加载规则                  │
└───────┴──────────────────────────────────────────┴────────────────────────────┘
                        │
          ┌─────────────┴──────────────┐
          ▼                            ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│  Layer 2：多路径并行推理层（核心 · 取代现有S4的模板ToT）                      │
│                                                                              │
│  ┌────────────────────────────┐    ┌────────────────────────────┐             │
│  │ 因果推演头（主推理军）       │    │ 内源演化模拟器（仿真军）     │             │
│  │ ·CausalReasoningHead       │    │ ·InnerSimulationEngine     │             │
│  │   ├─ forward_chain 正向链  │    │   ├─数学域/物理域（A轨）    │             │
│  │   ├─ backward_chain BFS 反向链│  │   ├─社会域/经济域（B轨）   │             │
│  │   ├─ abductive 溯因推理    │    │   └─逻辑域                  │             │
│  │   └─ counterfactual 反事实 │    │ · intervention What-if 实验 │             │
│  │ ·7类表达式真解析器         │    │ · history 每变量时间序列     │             │
│  │ ·变量绑定空间              │    │ ·收敛/终止条件检查         │             │
│  │ ·derived_rules防循环集    │    │                            │             │
│  └──────────┬─────────────────┘    └──────────┬─────────────────┘             │
│             │                                  │                               │
│             └────────────────┬─────────────────┘                               │
│                              ▼                                                 │
│                ┌──────────────────────────────┐                               │
│                │ 可选：高级推理引擎轻量版      │                               │
│                │  (四大推理 + 可视化DOT图)    │                               │
│                └──────────────┬───────────────┘                               │
└───────────────────────────────┼───────────────────────────────────────────────┘
                                ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│  Layer 3：Tree of Thoughts 搜索协调器（新增）                                │
│  将 Layer 2 的各个推理结果组织成真正的树结构搜索：                             │
│   ┌─ 候选生成：正向链扩 N 路分支                                              │
│   ├─ 评分：基于置信度/依赖深度/目标匹配度                                     │
│   ├─ 剪枝：α-β剪枝，保留top-K分支                                             │
│   ├─ 回溯：反向链补必要条件                                                    │
│   └─ 多路径综合评估 → 选最佳 + 次优对照                                        │
└───────────────────────────────┬───────────────────────────────────────────────┘
                                ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│  Layer 4：纠错质检层（新增 · 最终闸门）                                        │
│  CoherenceHead 5检查器流水线                                                  │
│   ① 逻辑一致性（P / not_P 矛盾）                                              │
│   ② 规则冲突（多规则推导同变量的值冲突）                                       │
│   ③ 边界违规（概率∈[0,1]、信任/合作/数值边界 + NaN/Inf）                      │
│   ④ 推理链完整性（DFS 检测 parent_steps 循环依赖）                             │
│   ⑤ 公理合规（8公理：非矛盾律/排中律/同一律/等式对称/等式传递/零不可除/能量守恒/光速不变）│
│                                                                              │
│  严重度分级策略：                                                             │
│   CRITICAL / HIGH → 只报告，不自动改 → 回退到 LLM / 规则模式                 │
│   MEDIUM → 启发式自动 clamp（如边界越界修正到合法范围）                        │
│   LOW / INFO → 直接放行，记录修正历史                                         │
│                                                                              │
│  输出：问题列表 + 修正后结论 + 修正历史 + 整体置信度（乘法衰减）                │
└───────────────────────────────┬───────────────────────────────────────────────┘
                                ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│  Layer 5：交付物 & 价值层（复用现有S5+S6，增强）                               │
│  S5 交付物生成（4级回退增强）：                                                │
│    ① 新推理链路：纠错后结论 + 推理trace + 自洽报告 + （可选）DOT可视化图        │
│    ② LLM 增强                                                                 │
│    ③ 知识库 + 联想灵感                                                        │
│    ④ 启发式                                                                   │
│  S6 价值评估（5维度量化）：                                                    │
│    准确性 0.3 + 深度 0.2 + 创新 0.2 + 实用 0.2 + 完整 0.1                     │
│                                                                              │
│  + 规律回写：从本次推理中抽取新规则，写回 RuleGraph（内源演化）                 │
└──────────────────────────────────────────────────────────────────────────────┘
```

### 3.2 核心数据流（端到端）

```
用户输入（碳基原始文本）
    │
    ▼
【左脑】EnhancedSemanticConstructionEngine.understand()  ←──────────────────────┐
    │                                                                        │
    ├─ 输出 UnderstandingResult（operations / unresolved / confidence / action） │
    │                                                                        │
    ├─ [邻域] NeighborhoodManager 共现学习 + 邻域传播                           │
    │                                                                        │
    └─ 复杂度质询 analyze_complexity() 握手 → 发送标准化任务包 →【右脑】───┐    │
                                                                              │    │
【右脑】receive task_packet                                                      │    │
    │                                                                        │    │
    ├─ S1 + S2 + S3（复用）                                                    │    │
    │                                                                        │    │
    ├─ [规律抽取层]                                                             │    │
    │   ├─ 从上下文/对话历史/语义更新中抽取规律（若有新文本）                     │    │
    │   ├─ RuleValidator 预检（循环/矛盾/孤立）→ 写入 RuleGraph                │    │
    │   └─ 将左脑 semantic_map 中 solidified 词汇 → 规则图启动数据               │    │
    │                                                                        │    │
    ├─ [并行推理层]                                                             │    │
    │   ├─ 因果推演头（4种推理同步并行 + 真规则解析）                            │    │
    │   ├─ 内源演化模拟器（5域仿真 + What-if 可选）                             │    │
    │   └─ (回退) 高级推理引擎轻量版                                           │    │
    │                                                                        │    │
    ├─ [ToT 搜索协调器]                                                        │    │
    │   └─ 多路径候选 → 评分 → 剪枝 → 回溯 → 评估 → 最佳+次优                  │    │
    │                                                                        │    │
    ├─ [纠错质检层]                                                             │    │
    │   └─ 5检查器 → 严重度分级 → MEDIUM以下自动改 → confidence 计算            │    │
    │                                                                        │    │
    ├─ [交付物 & 价值层]                                                        │    │
    │   ├─ 生成最终文本 + trace + 自洽报告                                     │    │
    │   ├─ 5维度价值评估                                                        │    │
    │   └─ ★从结论中抽取新规则，写回RuleGraph ★（内源知识生长）                │    │
    │                                                                        │    │
    └─ 返回标准化交付物 →【左脑】整合 →【碳基】                                  │    │
                                                                              │    │
【左脑】收到交付物                                                                │    │
    │                                                                        │    │
    ├─ 整合左脑快应 + 右脑深度交付（思维对位融合）                               │    │
    │                                                                        │    │
    └─ ★把右脑中高置信度新规则 → 作为新 anchor 回写注册到 semantic_map ★（回写通道） ┘
                                                                              │
【跨会话】                                                                        │
    │                                                                        │
    └─ PortableSummary：规则图快照 + 推理态置信度 + 交付物价值评估 → 生成YAML摘要
                                  下次启动时加载恢复
```

### 3.3 与现有 6 阶段骨架的嵌入点对照

| 现有阶段 | 职责 | 嵌入新增能力 | 说明 |
|---------|------|------------|------|
| **S1 Token 处理** | 主题检测 + 神经网络分析 | 不变 | 直接复用 |
| **S2 上下文维护** | 多轮Token维护 | 不变 | 直接复用 |
| **S3 思考安排** | 复杂度分级 + 思考模式 | 不变 | 思维模式从5档不变，但其下挂载的推理引擎从"模板→引擎" |
| **S4 深度推理** | ToT + 联想 + 灵感涌现 | **重写为 Layer 1+2+3** | 原模板ToT回退到最低档；新Layer1规律抽取→Layer2并行推理→Layer3 ToT搜索协调器作为最高档 |
| **S5 交付物生成** | 4级回退生成最终响应 | **插入 Layer 4 纠错质检** + 回写RuleGraph | 原4级回退中的 LLM/知识库/启发式不变，新增最高档"引擎结构化交付物" |
| **S6 价值评估** | 心域记忆价值评估 | **量化为5维度** | 原固定0.7改为加权，增加规律回写产出评估 |

---

## 四、核心子系统详细设计

### 4.1 共享规则图（RuleGraph）—— 右脑的"世界模型动态记忆池"

**定位**：替代传统向量知识库 + LLM隐式世界模型，用形式化的规则+依赖图承载 ELR-SELLM 的内源知识。所有推理子系统围绕同一张 RuleGraph 工作。

**文件实现**：`core_dev/deep_reasoning_rule_graph.py`（新建，抽取6份参考实现的通用结构，统一字段）

**核心数据结构**：
```python
@dataclass
class Rule:
    rule_id: str                              # R-xxx
    type: str                                  # AXIOM / THEOREM / OPERATION / RELATION / TRANSFORMATION
    name: str                                  # 可读性名称（如"加法交换律"）
    formal_expr: str                           # 形式化表达式：op(A,B,result,'+') / imp(A,B) / eq(A,B) 等
    inputs: List[str]                          # 输入变量名
    outputs: List[str]                         # 输出变量名
    confidence: float = 0.5                    # 动态置信度 [0,1]
    verification_count: int = 0                # 验证次数：越验证越可信
    source: str = "extracted"                  # seed / extracted / user / verified
    dependencies: List[str] = field(default_factory=list)  # 依赖哪些其他 rule_id
    created_at: float = field(default_factory=time.time)
    last_verified_at: float = field(default_factory=time.time)
    metadata: dict = field(default_factory=dict)

@dataclass
class RuleGraph:
    rules: Dict[str, Rule] = field(default_factory=dict)
    # edges: (source_rule_id, target_rule_id, relation: 'provides_input' / 'depends_on' / 'contradicts')
    edges: List[Tuple[str, str, str]] = field(default_factory=list)
    # 反向索引：output_var → [rule_id]
    output_index: Dict[str, List[str]] = field(default_factory=lambda: defaultdict(list))
```

**与左脑语义图的双向映射通道**：
- 左脑 semantic_map 中 `solidified`（置信度>0.8且验证次数多）的词→操作映射，定期**同步为 RuleGraph 的 OPERATION 规则**。
- 右脑 RuleGraph 中 `confidence>0.9, verification_count>10` 的新规则，定期**回写为左脑 semantic_map 的 anchor**，提升覆盖率。

### 4.2 规律抽取管线（RuleExtractionPipeline）

**定位**：右脑的"学习管道"。将自然语言语料→蒸馏为形式化的 Rule 原子，写入 RuleGraph。没有它，RuleGraph 永远是空的，下游一切推理无从谈起。

**文件实现**：`core_dev/deep_reasoning_rule_extraction.py`（基于 docs/deep_reasoning/ELR-SELLM规律抽取管线.py 适配）

**抽取的6类模式**：
| 模式 | 匹配句式示例 | 生成 Rule 类型 |
|------|------------|--------------|
| 定义 | "设X为Y"、"定义X为Y"、"称X为Y" | THEOREM（def表达式） |
| 等式 | "A = B"、"A等于B"、"A等价于B" | OPERATION（eq表达式） |
| 运算 | "A + B = C"、"A加B等于C" | OPERATION（op表达式+运算符） |
| 蕴含 | "如果A则B"、"若A则B"、"只要A就B" | THEOREM（imp表达式） |
| 属性 | "X具有Y性质"、"X满足Y条件" | RELATION（prop表达式） |
| 量词 | "对于任意X都有Y"、"存在X使得Y" | AXIOM（forall / exists表达式） |

**三阶段流水线**：
```
原始文本 → 智能分句（保护公式内标点）
         → 逐句匹配6类正则（提取候选规则）
         → 生成 Rule 对象 + formal_expr
         → 构建依赖边（output_var→rule反向索引建立provides_input边）
         → RuleValidator 预检（循环检测/矛盾检测/孤立检测）
         → 写入 RuleGraph（仅通过预检的规则）
```

**触发时机**：
- 每轮右脑 S4 前：如果任务包含"学习/知识/定义"类标签，自动抽取本轮文本中的规律
- 用户明确执行"学习模式"
- 每 N 次交互后批量抽取对话历史 + 文档 + 神经元记忆中的语料

### 4.3 因果推演头（CausalReasoningHead）

**定位**：右脑的"主逻辑推理军"。4 种经典推理 + 7 类形式化表达式真解析。

**文件实现**：`core_dev/deep_reasoning_causal_head.py`（基于 docs/deep_reasoning/ELR-SELLM因果推演头完整实现.py 适配）

**四种推理方法**：

| 方法 | 算法 | 适用场景 |
|------|------|---------|
| **forward_chain**(facts, goal) | DFS 扩展事实集 + goal 早停 | "从已知事实出发看看能推出什么"，诊断/数学/定理证明 |
| **backward_chain**(goal, facts) | BFS 队列搜规则链 + 深度限制 | "要得到目标G需要哪些必要条件"，规划/诊断倒推 |
| **abductive_reasoning**(observation) | 找所有匹配规则 → 生成带?未知量的假设 → 按置信度降序 | "现象O最可能的原因是什么"，诊断/侦探 |
| **counterfactual_reasoning**(fact, alt) | 替换事实值 → 跑 forward_chain → 比较后果差异 | "如果X不成立会发生什么"，政策评估/决策分析 |

**7 类表达式解释器（核心）**：
```
规则表达式                       解释方式
──────────────                  ────────────────
eq(X, Y)                        X 与 Y 相同，等式传递
op(A, B, Result, '+')           A 运算符 B = Result。支持 + - * / < > <= >=
imp(Antecedent, Consequent)     如果前提为True则结论设为True
prop(X, Property)               X 具有属性 Property
def(X, Definition)              X 被定义为 Definition
forall(Var, Statement)          全称量词，匹配时遍历所有实例
exists(Var, Statement)          存在量词，首个匹配即成立
```

**变量绑定空间 & 防循环**：
- 维护 variable_bindings：变量名 → 当前值
- derived_rules：每轮推理已应用的 rule_id 集合，避免重复触发、循环推导
- reasoning_history：每步 ReasoningStep，推理全链路录像

### 4.4 内源演化模拟器（InnerSimulationEngine）

**定位**：右脑的"动态仿真军"。不做静态逻辑推导，而在**隔离虚拟环境**中按领域步进演化，支持"现在→10步后"的趋势预测 + What-if 干预实验。

**文件实现**：`core_dev/deep_reasoning_simulation.py`（基于 docs/deep_reasoning/ELR-SELLM内源演化模拟器.py 适配）

**五域双轨场域**：

| 域 | 轨道 | 单步模型 | 默认变量 |
|---|---|---|--------|
| **数学域** | A轨（确定性） | 形式化规则遍历匹配+执行 | 用户指定 |
| **物理域** | A轨 | 匀加速方程：x = x₀+v·dt, v = v₀+a·dt | position, velocity, acceleration |
| **社会域** | B轨（含随机扰动+反馈） | 合作-信任正反馈：coop += 0.1·trust − 0.05, trust += 0.05·coop − 0.02（夹[0,1]） | cooperation, trust |
| **经济域** | B轨 | 供需调节价格：需>供→涨5%，供>需→跌5%，+向均衡价格1.0做10%回归 | supply, demand, price |
| **逻辑域** | A轨 | 解析 imp(A,B)，前提成立则结论设True | 用户指定命题 |

**What-if 干预机制**：
```python
def intervention(step: int, state: SimulationState) -> Optional[dict]:
    """示例：社会域第5步突然提升合作水平至0.7"""
    if step == 5:
        return {"cooperation": 0.7}
    return None
```

每个变量记录 history 时间序列，运行完毕后 export_results() 导出 JSON：含初态、终态、快照、收敛分析、min/max/mean 统计。

**触发条件**：
- 任务包含"预测/趋势/演化/后果"等关键词 → 自动触发匹配域
- 用户显式选择"做模拟"
- 对因果推演头的关键结论做"平行验证"（同一假设分别跑因果和仿真，交叉验证）

### 4.5 纠错自洽头（CoherenceHead）

**定位**：右脑的"最终质检关"。确保所有结论不矛盾、不越界、不循环、不违反公理。CRITICAL/HIGH 级问题直接打回下游的 LLM 重推，绝对不允许把矛盾结论暴露给用户。

**文件实现**：`core_dev/deep_reasoning_coherence_head.py`（基于 docs/deep_reasoning/ELR-SELLM纠错自洽头.py 适配）

**5 检查器流水线**：

```
结论池 + 推理trace
    │
    ├─① 逻辑一致性：Dict<P_var, value> 匹配 P/not_P 对；三段论链完整性
    │     → 问题类型：direct_contradiction / syllogism_break
    │
    ├─② 规则冲突：构建 var → [rule_id, value] 映射，同var多值冲突
    │     → 问题类型：rule_conflict（附冲突的两条rule_id及各自值）
    │
    ├─③ 边界违规：变量名正则匹配 probability/confidence/trust/cooperation/ratio
    │       及数值边界 NaN / Inf / 非数字符串
    │     → 问题类型：boundary_violation（仅MEDIUM，可自动clamp）
    │
    ├─④ 推理链完整性：DFS走parent_steps，三色法检测循环依赖
    │     → 问题类型：circular_reasoning（附环上rule_id列表）
    │
    └─⑤ 公理合规：逐条比对 8 条基础公理（逻辑3/数学3/物理2）
          → 问题类型：axiom_violation（通常CRITICAL）
```

**8 条公理基准（判断底线）**：
| 领域 | 公理 | 优先级 |
|------|------|--------|
| 逻辑 | 非矛盾律（P 与 not_P 不能同时真） | 1 |
| 逻辑 | 排中律（P 或 not_P 必有一个真） | 2 |
| 逻辑 | 同一律（A = A） | 1 |
| 数学 | 等式对称性（A=B ⇒ B=A） | 2 |
| 数学 | 等式传递性（A=B, B=C ⇒ A=C） | 2 |
| 数学 | 除数不为零 | 1 |
| 物理 | 能量守恒（闭域系统总能量不变） | 3 |
| 物理 | 光速不变（c=常量） | 3 |

**严重度处理策略**：
| 严重度 | 自动修正 | 说明 |
|--------|---------|------|
| CRITICAL | ❌ 不自动改 | 回退到 LLM 重推，附问题清单 |
| HIGH | ❌ 不自动改 | 打警告标签，用户确认后放行 |
| MEDIUM | ✅ 启发式自动 clamp | 修正后记录 correction_history |
| LOW / INFO | ✅ 放行 | 记录不修正 |

**整体置信度计算（乘法衰减）**：
```python
confidence = 1.0
for issue in issues:
    if issue.severity == CRITICAL: confidence *= 0.5
    elif issue.severity == HIGH:   confidence *= 0.7
    elif issue.severity == MEDIUM: confidence *= 0.9
confidence = max(0.1, min(1.0, confidence))
```

### 4.6 Tree of Thoughts 搜索协调器

**定位**：现有 TreeOfThoughtsReasoner 的真正升级版。把 Layer 2 多路推理的结果组织成"树搜索"的多路径比较范式。

**文件实现**：`core_dev/deep_reasoning_tot_coordinator.py`（新增，替换现有 TreeOfThoughtsReasoner 内部逻辑，外壳接口保留）

**5 步真正的 ToT**：
```
1. 候选生成（Expand）
   ├─ forward_chain 每一步扩展 N 路候选分支（每路选不同的 rule 应用顺序）
   └─ backward_chain 对 goal 生成 N 条必要条件链（每链选不同的规则组合）

2. 评分（Evaluate）
   每条分支按 4 维度加权打分：
   ├─ 规则置信度均值（0.4）
   ├─ 与 goal 的语义相似度（0.3）
   ├─ 推导链长度惩罚（短者优先，0.15）
   └─ 验证计数均值（0.15）

3. 剪枝（Prune）
   α-β剪枝：每轮仅保留 top-K（默认为 K=5）条分数最高的分支继续深入

4. 回溯（Backtrack）
   若某分支遇到规则冲突/死路，回溯到父节点，尝试下一条候选

5. 综合评估（Assess）
   ├─ 输出最佳路径（最优解）
   ├─ 输出2-3条次优路径（对照视角）→ 提高可解释性
   └─ 输出路径间的共识点/分歧点 → 给用户"多角度参考"
```

**与现有 TreeOfThoughtsReasoner 接口兼容**：外壳 `reason(query, topic, use_parallel)` 方法签名保留，内部实现换为上述 5 步 ToT，不可用时自动回退到旧模板。

---

## 五、横向协同接口

### 5.1 与左脑语义理解模块的协同（双向通道）

**方向 A：左脑 → 右脑（输入侧）**
- 左脑 `understand()` 输出的 UnderstandingResult.operations（词→操作映射）→ 作为右脑 forward_chain 的初始事实集 facts
- 左脑 `get_semantic_map_snapshot()` 中 `solidified`（验证次数>10，置信度>0.8）的词汇 → 转写为规则图的 OPERATION/RELATION 类种子规则
- 左脑 `weaning_monitor.get_stage()`（断奶阶段）→ 调节右脑的推理强度：`full_external` 阶段右脑多用 LLM 回退，`hybrid` 两者混合，`pure_internal` 阶段优先跑内源引擎

**方向 B：右脑 → 左脑（回写侧）**
- 因果推演头每次 reasoning 后，从 reasoning_history 中提取 verification_count>5 且 confidence>0.9 的新 Rule → 回写为左脑 semantic_map 新词 anchor（置信度 = Rule.confidence，source="learned"）
- 纠错自洽头检测出的 CRITICAL 问题 → 反馈给左脑的 FulfillmentTracker.record_failure()，作为负奖励
- 右脑价值评估 final_score → 作为 FulfillmentTracker 的成功兑现奖励加权因子

### 5.2 与 NeighborhoodManager 的协同（语义↔规则双图联动）

- NeighborhoodManager 中 `co_occurrence_count>10` 的词对 → 作为规律抽取管线的"强关联提示"，优先尝试建立这对词的 RELATION 规则
- 右脑 RuleGraph 中建立的 provides_input 依赖边 → 同步给 NeighborhoodManager 建立 operation_shared 邻域边，加速左脑侧的置信度邻域传播
- 左脑 propagate_confidence 后，对高置信度词，对应规则的 confidence 也按 0.3 系数联动提升

### 5.3 与 PortableSummary 的协同（跨会话连续性）

摘要生成侧：
```python
# PortableSummaryGenerator 新增字段：
{
  ...,
  "rule_graph_snapshot": rule_graph_export(),
  "reasoning_state": {
    "variable_bindings": {...},
    "reasoning_history_length": len(history),
    "last_verified_rules": [...],
    "simulation_results": {...}  # 最近一次仿真的统计结果
  },
  "coherence_profile": {
    "issue_counts": {...},  # 各类问题累计出现次数
    "average_confidence": 0.92,
    "auto_corrected_count": 12
  }
}
```

摘要加载侧：
```python
# PortableSummaryLoader 新增恢复：
def _restore_rule_graph(summary, report):
    if "rule_graph_snapshot" in summary:
        rule_graph.import_from_dict(summary["rule_graph_snapshot"])
        report["restored"].append(f"规则图: {len(rule_graph.rules)}条规则恢复")
```

### 5.4 与 CarbonSiliconController 的接口修复（高优先级缺陷）

`CarbonSiliconController` 现在调用的 4 个方法在 RightBrain 中不存在，必须补适配器：

```python
class RightBrain:
    # ---- 新增适配器方法（兼容CarbonSiliconController） ----
    def start(self):
        """空启动：线程模型后续实现，当前无状态阻塞"""
        self._started = True

    def stop(self):
        self._started = False

    def submit_deep_task(self, user_input: str, left_response: dict):
        """包装现有submit_task_packet"""
        task_packet = self._from_left_response_to_task_packet(user_input, left_response)
        # 同步处理直接返回包装对象（当前不做真异步队列）
        result = self.process_semantic_task(task_packet)
        self._pending_deep_result = result
        return result is not None

    def get_deep_delivery(self, timeout=30.0) -> dict:
        """包装现有结果，匹配控制器期望格式"""
        result = getattr(self, '_pending_deep_result', None) or {}
        return {
            "content": result.get("final_response", ""),
            "thinking_steps": [
                f"[{s.get('step', i)}] {s.get('method', '')}: {str(s.get('inputs', ''))} → {str(s.get('outputs', ''))}"
                for i, s in enumerate(result.get("deep_reasoning", {}).get("trace_steps", []))
            ],
            "elapsed_time": result.get("processing_time", 0.0)
        }

    def __init__(self, neural_memory=None, heart_domain=None):
        """改为可选参，兼容CarbonSiliconController的2参构造"""
        self.neural_memory = neural_memory
        self.heart_domain = heart_domain
        self._started = False
        ...
```

这样 CarbonSiliconController 现有代码无需修改即可跑通主流程。

---

## 六、实施路线图

按依赖关系分 4 个阶段推进，每阶段产出可独立测试和评审。

### Phase A：基础设施与接口修复（2-3周）—— 先让骨架跑起来

**目标**：修复控制器接口 + 搭建统一 RuleGraph + 集成数据结构，确保现有代码不崩。

| 序号 | 任务 | 产出文件 | 测试 |
|------|------|---------|------|
| A.1 | 修复RightBrain可选参构造 + start/stop/submit_deep_task/get_deep_delivery适配器 | 修改 `core_dev/right_brain.py` | `temp_test/test_carbon_silicon_smoke.py` 冒烟：CarbonSiliconController.process_query 完整链路 |
| A.2 | 统一Rule/Ruleraph/ReasoningStep/RuleType数据结构 | 新建 `core_dev/deep_reasoning_abstractions.py` | 单元测试：结构导入+序列化+6份参考py字段映射 |
| A.3 | 抽取现有TreeOfThoughtsReasoner接口，保留外壳+内部回退 | 修改 `core_dev/right_brain.py` 中的 ToT 类（外壳留，内部调新引擎接口） | 单元测试：原调用点不崩 |
| A.4 | 在现有6阶段骨架中预埋5个子引擎的接入点（try-import+回退） | 修改 `core_dev/right_brain.py` S4/S5 | 集成测试：接入点留空但6阶段完整跑通 |

**阶段交付**：CarbonSiliconController 主链路不报错跑通一次完整的左脑快应+右脑深度+整合输出。

### Phase B：核心推理双引擎（4周）—— 让右脑具备"形式化推理"能力

**目标**：因果推演头 + 内源演化模拟器 + 规律抽取管线三大件上线。

| 序号 | 任务 | 产出文件 | 测试 |
|------|------|---------|------|
| B.1 | 因果推演头（4种推理+7类表达式解析） | 新建 `core_dev/deep_reasoning_causal_head.py` | `temp_test/test_deep_causal_head.py`：偶数之和涌现 + 溯因 + 反事实三大案例全通过 |
| B.2 | 内源演化模拟器（5域+干预+仿真导出） | 新建 `core_dev/deep_reasoning_simulation.py` | `temp_test/test_deep_simulation.py`：5域各跑10步 + 1次What-if干预导出JSON |
| B.3 | 规律抽取管线（6类正则+依赖图+RuleValidator） | 新建 `core_dev/deep_reasoning_rule_extraction.py` | `temp_test/test_deep_rule_extraction.py`：数学语料抽8条+依赖图+一致性验证 |
| B.4 | 将B.1/B.2/B.3 接入 S4 中，保留LLM回退 | 修改 `core_dev/right_brain.py` S4 | 集成测试：simple档→用模板，deep档→走因果头+仿真并行 |

**阶段交付**：deep档复杂输入（如"如果a=2,b=3，那么a+b=?请验证偶数加法性质"）触发因果推演头+内源演化模拟器并给出结构化结论+推理trace。

### Phase C：质检 & ToT & 回写闭环（3周）—— 让推理"可解释+可信任+可生长"

| 序号 | 任务 | 产出文件 | 测试 |
|------|------|---------|------|
| C.1 | 纠错自洽头（5检查器+5级严重度+自动修正+置信度衰减） | 新建 `core_dev/deep_reasoning_coherence_head.py` | `temp_test/test_deep_coherence.py`：4演示（矛盾/合规/边界修正/导出JSON）全通过 |
| C.2 | ToT搜索协调器（5步Expand/Eval/Prune/Backtrack/Assess） | 新建 `core_dev/deep_reasoning_tot_coordinator.py` | 单元测试：至少3路分支+top-K剪枝 |
| C.3 | 把 C.1 嵌入 S4→S5 质检门、C.2 嵌入 S4、S5末尾加"规律回写RuleGraph" + "回写左脑 semantic_map" | 修改 `core_dev/right_brain.py`、修改 `semantic_construction_engine.py`（加回写接口） | 集成测试：完整闭环，推理结束后 RuleGraph 新增条目可见 |
| C.4 | 与 NeighborhoodManager 联动（共现→规则，依赖边→邻域边） | 修改两引擎间的同步钩子 | 单元测试：传播后规则置信度联动提升 |
| C.5 | 与 PortableSummary 协同（规则图快照进摘要） | 修改 portable_summary.py 增加 rule_graph 字段 | 集成测试：会话1→生成摘要→会话2→加载→RuleGraph 条目完整恢复 |

**阶段交付**：完整推理闭环验证——"输入复杂问题 → 规律抽取 → 因果+仿真并行 → ToT多路径 → 纠错质检 → 回写RuleGraph → 跨会话恢复"。

### Phase D：评审、移植 & 文档（1-2周）

| 序号 | 任务 | 产出 |
|------|------|------|
| D.1 | 代码审查（碳基+硅基双方） | 评审记录 |
| D.2 | 通过后移植到 `core/`（稳定版） | `core/deep_reasoning_*.py` 共7个新文件 + right_brain.py/carbon_silicon_controller.py 两处修改 |
| D.3 | 补充文档：各引擎使用说明、API参考 | 放入 `docs/deep_reasoning/` |
| D.4 | 更新 README.md 核心模块表（补充新7个文件） | README.md v2.1 |

### 6.1 文件清单（预估）

| 路径 | 类型 | 说明 |
|------|------|------|
| `core_dev/deep_reasoning_abstractions.py` | **新建** | 统一数据结构：Rule/Ruleraph/ReasoningStep/RuleType |
| `core_dev/deep_reasoning_rule_extraction.py` | **新建** | 规律抽取管线 + RuleValidator |
| `core_dev/deep_reasoning_causal_head.py` | **新建** | 因果推演头（4推理+7表达式解析） |
| `core_dev/deep_reasoning_simulation.py` | **新建** | 内源演化模拟器（5域双轨+干预） |
| `core_dev/deep_reasoning_coherence_head.py` | **新建** | 纠错自洽头（5检查器+严重度分级+修正） |
| `core_dev/deep_reasoning_tot_coordinator.py` | **新建** | ToT真正树搜索协调器 |
| `core_dev/right_brain.py` | **修改** | 补CarbonSiliconController适配方法+S4/S5嵌入新引擎+预埋5引擎接入点+规律回写左脑接口 |
| `core_dev/semantic_construction_engine.py` | **修改** | 增加"从右脑回写的高置信度规则→anchor注册"接口 |
| `core_dev/neighborhood_manager.py` | **修改（小）** | 加与RuleGraph双向同步钩子（选做，推迟到Phase C.4） |
| `core_dev/portable_summary.py` | **修改** | Generator 增加 rule_graph_snapshot / reasoning_state / coherence_profile 三字段；Loader 增加恢复 |
| `temp_test/test_carbon_silicon_smoke.py` | **新建** | Phase A冒烟测试 |
| `temp_test/test_deep_causal_head.py` | **新建** | 因果推演头测试 |
| `temp_test/test_deep_simulation.py` | **新建** | 内源演化模拟器测试 |
| `temp_test/test_deep_rule_extraction.py` | **新建** | 规律抽取测试 |
| `temp_test/test_deep_coherence.py` | **新建** | 纠错自洽头测试 |
| `temp_test/test_deep_reasoning_full_loop.py` | **新建** | Phase C完整闭环集成测试 |

合计：7 个新建源文件，4 个修改源文件，6 个新建测试文件。

---

## 七、设计决策清单（Decision Log）

| 决策号 | 决策 | 理由 | 风险 |
|-------|------|------|------|
| D-01 | 不推翻现有6阶段骨架，嵌入新引擎 | 接口稳定，降低破坏风险；6个阶段的语义分工合理 | 新引擎与旧骨架之间可能出现数据流不匹配 |
| D-02 | 所有新引擎 try-import 接入，不可用时自动降级到现有LLM/模板 | 符合项目"零外部依赖+纯CPU可运行"的运行时约束 | 最坏情况又退回到"名义上的ToT"；需要好的覆盖率测试验证引擎真正被调用 |
| D-03 | 规则图RuleGraph作为所有推理共享的知识层 | 6份参考实现均围绕同构数据结构设计，解耦好；与左脑语义图可双向映射 | 规则图的并发写入/读取安全需要处理 |
| D-04 | 纠错自洽头采用"CRITICAL不自动改"策略 | 错误的自动修正可能引发更严重的问题；宁可回退也不输出伪结论 | CRITICAL级出现频繁时用户体验下降，需保证推理质量 |
| D-05 | ToT搜索协调器作为独立层，而不是塞进CausalHead | 因果头是"单条推理"，ToT是"多路搜索评估"，职责分离清晰 | 引入更多系统边界调用，需要严格的接口定义 |
| D-06 | 规律抽取的7类模式采用"正则+启发式"而非LLM蒸馏 | 零依赖+确定性；LLM不可用时仍可工作；复杂句式的抽取覆盖率可能低，但左脑语义理解系统会渐进补全 | 对复杂自然语言的规律召回可能不高；后续可加LLM抽取作为"增强模式" |
| D-07 | 先修CarbonSiliconController接口（Phase A第1件事） | 现版本必崩，任何上层开发都没有意义 | 修复后需要冒烟测试确认全链路通 |

---

## 八、成功度量（KPI）

架构落地后的成功判定标准：

| 指标 | 基线（现状） | 目标 |
|------|------------|------|
| 推理准确率（数学题100题） | ~35%（靠模板+LLM运气） | ≥ 90% |
| 推理可追溯率（结论能追溯到完整规则链%） | 0%（无结构） | ≥ 95% |
| 结论自洽率（CoherenceHead无CRITICAL/HIGH问题%） | N/A | ≥ 98% |
| 规律抽取准确率（从标准数学语料抽规则的准确率） | N/A | ≥ 95% |
| 内源知识涌现（推理后新增solidified规则数） | 0（知识不增长） | ≥ 10条 / 100轮对话 |
| 跨会话恢复率（规则图加载后恢复比例%） | N/A | ≥ 99% |
| 端到端推理延迟（deep档，纯CPU 8GB内存） | <2s（模板） | <10s（四推理+质检） |
| CarbonSiliconController 冒烟通过率 | 0%（必崩） | 100% |

---

## 九、风险与缓解

| 风险 | 影响 | 概率 | 缓解方案 |
|------|------|------|---------|
| 规则图膨胀（推理轮数多后规则爆炸） | 高内存占用 + 推理变慢 | 中 | 设 rule 上限（如10,000条），超过后按 LRU + 低置信度优先淘汰；同时归档到 portable_summary 冷数据 |
| 7类表达式解析器的规则覆盖不够，复杂推理想不通 | 推理准确率低 | 中 | 表达式解析失败时回退到 LLM 解释器；或人工为特定领域补专用 Rule 模板 |
| 5 检查器流水线太严 → 过度拦截 → 频繁 CRITICAL 回退LLM | 用户体验差 | 中 | 问题严重度的阈值做成可配置，初期宽松些；持续收集误报案例优化检测规则 |
| 现有 RightBrain 导入了太多 try-import 模块，新引擎再叠一层不可用时层层降级最终又回到模板 | 新引擎实际上被调用的覆盖率难保证 | 中 | Phase B完成后加"引擎被调用计数"的埋点，集成测试断言至少有一条路径触发了因果头/仿真头，而不是直接掉到LLM |
| 左脑↔右脑双向回写闭环时机控制不好，造成"互相污染" | 语义图和规则图的置信度不一致 | 低 | 设置"双写闸门"：只在 verification_count>10 且 confidence>0.9 的高置信度条目触发互相同步；不满足阈值的不写 |
| 内源演化模拟器的社会域/经济域模型过于简化，预测不准 | 仿真结果可信度低 | 低 | 当前模拟器的定位是"思想实验工具"而非精准预测器；文档明确标注5域模型仅做参考推理；后续可由领域专家配置专用领域包覆盖 |

---

## 十、参考来源（文档依据）

本架构设计基于 `docs/deep_reasoning/` 目录下的全部已有原型实现：

| 文件 | 角色 | 对应本架构模块 |
|------|------|--------------|
| ELR-SELLM 高级推理引擎1.1.py | 四推理原型 + CoherenceHead轻量版 | CausalHead 回退层 |
| ELR-SELLM_reasoning_engine.py | 四推理精简版 + DOT/D3可视化 | CausalHead 可视化模块 |
| ELR-SELLM内源演化模拟器.py | 5域双轨仿真 | InnerSimulationEngine（直接参考适配） |
| ELR-SELLM因果推演头完整实现.py | 四推理+7表达式真解析 | CausalHead（直接参考适配） |
| ELR-SELLM纠错自洽头.py | 5检查器+自动修正+置信度衰减 | CoherenceHead（直接参考适配） |
| ELR-SELLM规律抽取管线.py | 6类正则+依赖图+Validator | RuleExtractionEngine（直接参考适配） |
| 语义理解和生成.md | 压缩即智能、世界模型、思维链、涌现等理论 | 整个架构的理论底座 |
| elr_sellm_architecture.json | 整体架构描述 + 4组件数据流顺序 | 集成流程和KPI指标基准 |
| core_dev/right_brain.py 现有实现 | 6阶段流水线骨架 + 左右脑接口协议 | 本架构不推倒、只嵌入 |

---

<p align="center">
  <strong>ELR-SELLM 右脑深度推理架构设计 · v1.0</strong><br>
  <em>从「模板替换+LLM」走向「形式化规则图+多路径并行推理+动态仿真+多层级质检」</em>
</p>
