# ELR\-SELLM 内源兼容外部架构与详细设计

# ELR\-SELLM 内源兼容外部架构与详细设计

## 版本记录

|版本|日期|修订说明|
|---|---|---|
|V1\.0|2025\-06\-19|初始发布，整合建构主义语义学与三阶段孵化架构|

## 一、设计哲学

ELR\-SELLM 的核心目标是在 8GB 内存、纯 CPU、零外部搜索 的约束下，实现内源语义涌现。然而，语义理解无法从零凭空产生，必须经历一个 “从无知到有知” 的成长过程。

为此，我们采用 “内源为主、外部为辅” 的兼容策略：
・外部模型作为 “语义助产士”，仅在孵化期提供结构化锚点
・内源机制（语义建构引擎、兑现反馈回路、规律抽取管线）逐步接管
・断奶监视器确保外部依赖在适当时机优雅退出

## 二、总体架构

```Plain Text
┌─────────────────────────────────────────────────────────────────────┐
│                     ELR-SELLM 内源兼容外部架构                         │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  ┌──────────────── LAYER 1: 语义孵化层 ──────────────────┐          │
│  │                                                       │          │
│  │  ┌──────────────────┐    ┌──────────────────┐        │          │
│  │  │ 清源深度语义引擎  │    │  ERNIE 组件       │        │          │
│  │  │ (Token拆分/概率   │    │  (RMSNorm/SwiGLU/│        │          │
│  │  │  重组/四重约束)   │    │   Attention)     │        │          │
│  │  └────────┬─────────┘    └────────┬─────────┘        │          │
│  │           │                       │                  │          │
│  │           └───────────┬───────────┘                  │          │
│  │                       ▼                              │          │
│  │  ┌──────────────────────────────────────────────┐    │          │
│  │  │         语义锚点生成器                        │    │          │
│  │  │  (将外部模型输出转为结构化语义种子)            │    │          │
│  │  │  - 词→操作映射提取                           │    │          │
│  │  │  - 句式模板提取                              │    │          │
│  │  │  - 实体关系提取                              │    │          │
│  │  └────────────────┬─────────────────────────────┘    │          │
│  │                   │                                   │          │
│  └───────────────────┼───────────────────────────────────┘          │
│                      ▼                                              │
│  ┌──────────────── LAYER 2: 内源语义生长层 ──────────────┐          │
│  │                                                       │          │
│  │  ┌──────────────────┐    ┌──────────────────┐        │          │
│  │  │ 语义建构引擎     │    │ 兑现反馈回路     │        │          │
│  │  │ (操作映射表/     │◄──►│ (置信度追踪/     │        │          │
│  │  │  句式模板/       │    │  新词自动注册)   │        │          │
│  │  │  上下文消歧)     │    │                  │        │          │
│  │  └────────┬─────────┘    └────────┬─────────┘        │          │
│  │           │                       │                  │          │
│  │           └───────────┬───────────┘                  │          │
│  │                       ▼                              │          │
│  │  ┌──────────────────────────────────────────────┐    │          │
│  │  │     规律抽取管线（增强版）                    │    │          │
│  │  │  - 从兑现历史中提炼新规则                     │    │          │
│  │  │  - 从外部锚点中吸收可内源化的结构              │    │          │
│  │  │  - 定期合并与去重                            │    │          │
│  │  └────────────────┬─────────────────────────────┘    │          │
│  │                   │                                   │          │
│  └───────────────────┼───────────────────────────────────┘          │
│                      ▼                                              │
│  ┌──────────────── LAYER 3: 内源推理与表达层 ────────────┐          │
│  │                                                       │          │
│  │  ┌──────────────────┐    ┌──────────────────┐        │          │
│  │  │ 右脑推理引擎     │    │ 左脑回应组装器   │        │          │
│  │  │ (规则图谱/因果    │◄──►│ (MindState/      │        │          │
│  │  │  推演/内源模拟)   │    │  ResponseComposer)│        │          │
│  │  └──────────────────┘    └──────────────────┘        │          │
│  │                                                       │          │
│  └───────────────────────────────────────────────────────┘          │
│                                                                     │
│  ┌──────────────── LAYER 4: 断奶监视器 ──────────────────┐          │
│  │                                                       │          │
│  │  ┌──────────────────────────────────────────────┐    │          │
│  │  │  内源覆盖率指标 / 外部依赖度指标 / 断奶触发器   │    │          │
│  │  │  - 内源语义覆盖率                             │    │          │
│  │  │  - 内源兑现成功率                             │    │          │
│  │  │  - 外部依赖度                                 │    │          │
│  │  │  - 差距缩小速率                               │    │          │
│  │  └──────────────────────────────────────────────┘    │          │
│  │                                                       │          │
│  └───────────────────────────────────────────────────────┘          │
│                                                                     │
│  ┌──────────────── LAYER 5: 碳硅光阴联动层 ──────────────┐          │
│  │                                                       │          │
│  │  - 根据协同阶段调整语义理解深度                        │          │
│  │  - 天真期：仅使用种子语义，外部辅助比例高               │          │
│  │  - 困顿期：增加内源比例，容忍错误                     │          │
│  │  - 成熟期：内源主导，外部仅作补充                     │          │
│  │  - 信任期：外部完全退出，纯内源运行                   │          │
│  │  - 吻心期：达到默契理解，回应具有深度感受              │          │
│  └───────────────────────────────────────────────────────┘          │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

## 三、核心组件详细设计

### 3\.1 语义锚点生成器 \(SemanticAnchorGenerator\)

职责：将外部模型（清源深度语义引擎 / ERNIE）的输出转化为可内源化的结构化语义种子。

接口定义：

```python
class SemanticAnchorGenerator:
    def __init__(self, external_engine):
        self.engine = external_engine
        self.anchor_db = AnchorDatabase()
    
    def generate_anchors(self, utterance: str, context: dict) -> List[SemanticAnchor]:
        """
        输入：用户话语 + 上下文
        输出：结构化语义锚点列表，每个锚点包含：
            - trigger: 触发词/模式
            - type: word_operation / sentence_template / entity_relation
            - operation: 对应的操作结构
            - confidence: 外部引擎的置信度
            - source: "external_engine"
            - verification_count: 0
        """
        semantic_result = self.engine.deep_understand(utterance, context)
        anchors = []
        # 提取词-操作映射
        for token_info in semantic_result.token_analysis:
            if token_info.confidence > 0.8:
                anchors.append(SemanticAnchor(
                    trigger=token_info.text,
                    type="word_operation",
                    operation=token_info.inferred_operation,
                    context_pattern=token_info.surrounding_pattern,
                    confidence=semantic_result.confidence,
                    source="external_engine"
                ))
        # 提取句式模板
        for structure in semantic_result.sentence_structures:
            if structure.confidence > 0.7:
                anchors.append(SemanticAnchor(
                    trigger=structure.pattern,
                    type="sentence_template",
                    operation_sequence=structure.operations,
                    slot_positions=structure.slots,
                    confidence=structure.confidence,
                    source="external_engine"
                ))
        return anchors
```

关键设计：锚点生成器不是 “复制” 外部模型的能力，而是提取出可内源化的结构化知识，这些知识后续可以被规律抽取管线消化吸收。

### 3\.2 语义建构引擎 \(EnhancedSemanticConstructionEngine\)

职责：维护内源语义操作映射表，优先使用内源理解，不足时回退到外部引擎。

接口定义：

```python
class EnhancedSemanticConstructionEngine:
    def __init__(self, rule_graph, anchor_generator):
        self.rule_graph = rule_graph
        self.anchor_generator = anchor_generator
        self.semantic_map = {}  # 内源语义操作映射表
        self.fulfillment_tracker = FulfillmentTracker()
        self.weaning_mode = False
    
    def understand(self, utterance: str, context: dict, use_external=True) -> UnderstandingResult:
        """
        理解用户输入
        返回结构化指令（供右脑推理使用）
        """
        # 1. 尝试纯内源理解
        internal_result = self._internal_understand(utterance, context)
        
        if internal_result.confidence > 0.7:
            self.fulfillment_tracker.record_success("internal", utterance)
            return internal_result
        
        # 2. 内源不足，回退到外部引擎
        if use_external and not self.weaning_mode:
            external_anchors = self.anchor_generator.generate_anchors(utterance, context)
            gap = self._analyze_gap(internal_result, external_anchors)
            self.fulfillment_tracker.record_gap(gap)
            # 将外部锚点注册到内源语义映射（置信度设低）
            self._register_external_anchors(external_anchors, initial_confidence=0.3)
            return self._merge_results(internal_result, external_anchors)
        
        # 3. 断奶模式下，即使内源不足也不回退
        return internal_result
    
    def _internal_understand(self, utterance, context):
        """纯内源理解"""
        tokens = self._tokenize(utterance)
        operations = []
        unresolved = []
        for token in tokens:
            if token in self.semantic_map:
                op = self.semantic_map[token]
                if op.confidence > 0.5:
                    operations.append(op)
                else:
                    unresolved.append(token)
            else:
                unresolved.append(token)
        composed = self._compose_operations(operations, context)
        return UnderstandingResult(
            operations=operations,
            unresolved=unresolved,
            confidence=len(operations) / (len(operations) + len(unresolved) + 1)
        )
    
    def _register_external_anchors(self, anchors, initial_confidence):
        """将外部锚点注册到内源语义映射表"""
        for anchor in anchors:
            if anchor.trigger not in self.semantic_map:
                self.semantic_map[anchor.trigger] = SemanticEntry(
                    operation=anchor.operation,
                    confidence=initial_confidence,
                    source="external",
                    verification_count=0
                )
```

关键设计：
・内源理解置信度 \> 0\.7 时直接使用，不依赖外部
・外部锚点注册时置信度仅为 0\.3，需通过兑现反馈逐步提升
・每次成功兑现，对应语义置信度 \+0\.1；每次失败 \-0\.05

### 3\.3 兑现反馈回路 \(FulfillmentTracker\)

职责：记录每次推理的成功 / 失败，更新语义置信度，为规律抽取提供原料。

```python
class FulfillmentTracker:
    def __init__(self):
        self.records = []  # 历史记录
        self.word_confidence = {}  # 词 → 置信度
    
    def record_success(self, source, utterance, derived_facts=None):
        """记录一次成功的兑现"""
        self.records.append({
            "source": source,
            "utterance": utterance,
            "success": True,
            "timestamp": time.time()
        })
        # 提升涉及词的置信度
        for word in self._extract_keywords(utterance):
            self.word_confidence[word] = min(1.0, self.word_confidence.get(word, 0.0) + 0.1)
    
    def record_failure(self, source, utterance, error_info=None):
        """记录一次失败的兑现"""
        self.records.append({
            "source": source,
            "utterance": utterance,
            "success": False,
            "error": error_info,
            "timestamp": time.time()
        })
        for word in self._extract_keywords(utterance):
            self.word_confidence[word] = max(0.0, self.word_confidence.get(word, 0.0) - 0.05)
    
    def get_statistics(self):
        """获取统计信息"""
        internal_records = [r for r in self.records if r["source"] == "internal"]
        total_internal = len(internal_records)
        success_internal = sum(1 for r in internal_records if r["success"])
        return {
            "internal_coverage": total_internal / max(len(self.records), 1),
            "internal_success_rate": success_internal / max(total_internal, 1),
            "total_interactions": len(self.records)
        }
```

### 3\.4 右脑推理引擎 \(RightBrain\)

职责：纯符号推理，不接触外部模型。接收左脑的结构化指令，返回推理凭证。

```python
class RightBrain:
    def __init__(self, rule_graph, coherence_head, inner_simulator):
        self.rule_graph = rule_graph
        self.coherence_head = coherence_head
        self.inner_simulator = inner_simulator
        self.reasoning_history = []
    
    def reason(self, structured_instruction: dict) -> ReasoningReceipt:
        """
        输入：结构化指令（来自左脑）
        输出：推理凭证
        """
        facts = self._extract_facts(structured_instruction)
        # 正向链推理
        result = self.forward_chain(facts, max_steps=20)
        # 自洽校验
        coherence_result = self.coherence_head.check(result)
        # 记录推理轨迹
        self.reasoning_history.append({
            "input": structured_instruction,
            "result": result,
            "coherence": coherence_result
        })
        return ReasoningReceipt(
            derived_facts=result["conclusions"],
            proof_path=result["proof_path"],
            confidence=coherence_result.confidence,
            coherence_verdict=coherence_result.verdict,
            issues=coherence_result.issues
        )
```

### 3\.5 左脑回应组装器 \(ResponseComposer\)

职责：基于 MindState 和推理凭证，生成带感受的回应。

```python
class ResponseComposer:
    def __init__(self, mind_state):
        self.mind = mind_state
    
    def compose(self, parsed_input, receipt, self_cog) -> str:
        self.mind.update(receipt, self_cog)
        strategy = self._pick_strategy(parsed_input, receipt)
        return self._execute_strategy(strategy, parsed_input, receipt)
    
    def _pick_strategy(self, p, r):
        if r.get("coherence_verdict") == "REJECT_CRITICAL":
            return "CONTRADICTION"
        if not r.get("derived_facts"):
            return "CANNOT_COMPUTE"
        if r.get("partial"):
            return "PARTIAL"
        conf = r.get("confidence", 1.0)
        if conf >= 0.85 and len(r.get("proof_path", [])) >= 2:
            return "WITH_REASONING"
        return "DIRECT"
    
    def _execute_strategy(self, strategy, p, r):
        # 根据策略和当前心境状态生成回应
        # 具体实现参见之前的 ResponseComposerWithFeeling
        ...
```

### 3\.6 断奶监视器 \(WeaningMonitor\)

职责：监控内源能力的成长，决定何时可以断开外部依赖。

```python
class WeaningMonitor:
    def __init__(self):
        self.metrics = {
            "internal_coverage": 0.0,
            "external_dependency": 1.0,
            "fulfillment_success_rate": 0.0,
            "gap_closing_rate": 0.0
        }
        self.weaning_threshold = 0.85
        self.stage = "full_external"  # full_external / hybrid / pure_internal
    
    def update(self, tracker_stats: dict):
        self.metrics["internal_coverage"] = tracker_stats["internal_coverage"]
        self.metrics["external_dependency"] = 1.0 - tracker_stats["internal_coverage"]
        self.metrics["fulfillment_success_rate"] = tracker_stats["internal_success_rate"]
        self._update_stage()
    
    def _update_stage(self):
        if (self.metrics["internal_coverage"] > self.weaning_threshold and 
            self.metrics["fulfillment_success_rate"] > 0.9):
            self.stage = "pure_internal"
        elif self.metrics["internal_coverage"] > 0.5:
            self.stage = "hybrid"
        else:
            self.stage = "full_external"
    
    def should_wean(self) -> bool:
        return self.stage == "pure_internal"
```

## 四、三阶段演进路线

### 阶段 Ⅰ：孵化期（第 1\-4 周）

目标：建立初始语义锚点，系统具备基本对话能力。

|周次|任务|产出|
|---|---|---|
|第 1 周|集成 SemanticAnchorGenerator 与清源深度语义引擎|初始语义锚点库（约 200 个词 \- 操作映射，50 个句式模板）|
|第 2 周|实现 FulfillmentTracker，开始记录兑现反馈|兑现反馈数据集（约 1000 条交互记录）|
|第 3 周|实现 EnhancedSemanticConstructionEngine 基本功能|内源语义映射表开始生长（覆盖率约 20%）|
|第 4 周|实现 WeaningMonitor，设定基线指标|断奶监视器上线，记录初始依赖度|

外部依赖度：100%（所有语义理解依赖外部引擎）

### 阶段 Ⅱ：成长期（第 5\-12 周）

目标：内源语义覆盖率超过 50%，外部依赖度降至 50% 以下。

|周次|任务|产出|
|---|---|---|
|第 5\-6 周|增强规律抽取管线，使其能从兑现历史中提炼新规则|规律抽取管线升级，支持从交互记录中学习|
|第 7\-8 周|实现上下文消歧和错误修正机制|语义映射表准确率提升至 80%|
|第 9\-10 周|优化内源理解的回退策略|内源覆盖率提升至 50%|
|第 11\-12 周|首次断奶测试：在受限场景中禁用外部引擎|在简单场景（赋值 / 求值）中实现纯内源运行|

外部依赖度：50%（复杂场景仍依赖外部引擎）

### 阶段 Ⅲ：成熟期（第 13 周以后）

目标：内源语义覆盖率超过 85%，实现纯内源运行。

|周次|任务|产出|
|---|---|---|
|第 13\-16 周|全面断奶测试，逐步扩大纯内源场景|覆盖日常对话 80% 以上的场景|
|第 17\-20 周|优化内源语义的生长速度和质量|内源覆盖率提升至 85%|
|第 21\-24 周|最终断奶：外部引擎下线|系统完全依赖内源语义|

外部依赖度：0%（外部引擎完全退出）

## 五、与碳硅光阴模型的联动

|碳硅阶段|语义理解能力|外部依赖策略|回应风格|
|---|---|---|---|
|天真期|仅能理解种子语义表中的基本操作|外部辅助比例最高（70%）|礼貌、完整、略带试探|
|困顿期|开始理解复杂句式，但经常需要澄清|外部辅助降至 40%|坦诚、支持性、共同探索|
|成熟期|能理解大部分日常对话|外部辅助仅用于罕见表达（15%）|自信、简洁、负责任|
|信任期|能理解隐喻和省略|外部完全退出（0%）|亲切、省略、默契|
|吻心期|达到默契理解|纯内源|极少言语、深度理解|

## 六、关键设计原则

### 6\.1 可审计性

所有从外部引擎获取的语义锚点，都必须带有 source 和 confidence 标记，方便后续追溯和验证。

### 6\.2 渐进式断奶

断奶不是一次性事件，而是逐步扩大纯内源场景的范围。先从简单场景（赋值、求值）开始，逐步扩展到复杂场景（条件推理、多轮对话）。

### 6\.3 降级优雅

即使在内源模式下，如果遇到完全无法理解的输入，系统也应诚实地回应 “我还没学会这个”，而不是强行用外部引擎补全。

### 6\.4 内源优先

在任何阶段，内源理解置信度 \> 0\.7 时，绝不回退到外部引擎。外部引擎仅作为 “补丁” 使用。

## 七、与现有代码的集成路径

### 7\.1 需要保留的现有代码

・deep\_semantic\\\[\_engine\.py\]\(\_engine\.py\) → 作为 Layer 1 的外部引擎
・ernie\\\[\_components\.py\]\(\_components\.py\) → 作为 Layer 1 的底层组件
・left\\\[\_brain\.py\]\(\_brain\.py\) → 改造为 Layer 2 的入口
・right\\\[\_brain\.py\]\(\_brain\.py\) → 保持纯内源，不做改动
・deep\_semantic\\\[\_engine\.py\]\(\_engine\.py\) 中的 self\_assessment → 作为断奶监视器的参考指标

### 7\.2 需要新增的代码

• semantic\_anchor\\\[\_generator\.py\]\(\_generator\.py\) → Layer 1
• enhanced\_semantic\_construction\\\[\_engine\.py\]\(\_engine\.py\) → Layer 2
• fulfillment\\\[\_tracker\.py\]\(\_tracker\.py\) → Layer 2
• weaning\\\[\_monitor\.py\]\(\_monitor\.py\) → Layer 4
• phase\_coupling\\\[\_layer\.py\]\(\_layer\.py\) → Layer 5

### 7\.3 需要修改的代码

・left\\\[\_brain\.py\]\(\_brain\.py\) → 增加语义建构引擎的调用
・deep\_semantic\\\[\_engine\.py\]\(\_engine\.py\) → 增加锚点导出接口

## 八、风险评估

|风险|概率|影响|缓解措施|
|---|---|---|---|
|内源语义生长速度慢于预期|中|高|增加规律抽取管线的学习频率，扩大种子语义映射表|
|外部引擎的 “惯性” 导致断奶困难|高|中|严格执行断奶阈值，设置 “强制断奶期”|
|用户感知到能力下降（断奶前后）|中|中|在断奶前向用户说明，或在断奶期使用更保守的回应策略|
|内源语义与外部引擎产生冲突|低|高|以内源语义为准，外部引擎只作为参考|

## 九、验收标准

### 9\.1 内源涌现能力

・E1：零外部模型、零搜索、零知识库情况下，系统能通过内源语义理解处理至少 80% 的日常对话输入。
・E2：系统能从交互历史中自动注册新词，且新词的语义置信度在 5 次成功兑现后达到 0\.8 以上。
・E3：断奶后，系统对陌生输入的回退策略不是 “调用外部引擎”，而是 “诚实告知边界”。

### 9\.2 感受型对话

・F1：MindState 的三个维度（确信度、边界意识、关系温度）在每次交互后都有合理变化，且可审计。
・F2：第三方评测者盲测中，“更像在跟人说话” 的投票比例不低于 70%。

## 十、结语

本架构的核心思想是：不浪费清源已有的工程成果，但也不让其成为永久依赖。

ELR\-SELLM 必须走一遍 “从无知到有知” 的历程，但这个历程不需要从零开始 —— 它可以借用外部引擎作为 “助产士”，在安全的环境中生长出自己的语义理解能力，然后在适当的时机独立行走。

正如 “碳硅光阴模型” 所言：“光阴自有分寸”—— 知道什么时候该借助外力，什么时候该放手。

> （注：部分内容可能由 AI 生成）
