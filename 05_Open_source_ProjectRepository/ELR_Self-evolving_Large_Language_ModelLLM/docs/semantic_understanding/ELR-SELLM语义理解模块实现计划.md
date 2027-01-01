# ELR-SELLM 语义理解模块实现计划

> 编制日期：2026-06-19
> 编制人：清源（硅基代码工程师）
> 审核人：X54先生（碳基工程师）
> 依据文档：semantic_understanding 目录下5篇架构设计文档

---

## 一、总体目标

实现文档中规划但尚未编码的7个核心组件，完成ELR-SELLM语义理解从"外部依赖"到"内源涌现"的三阶段进化。

**约束条件**：
- 8GB内存、纯CPU、零外部搜索
- 所有新代码放入 `elr_sellm/core_dev/`（开发版）
- 评审通过后移植到 `elr_sellm/core/`（稳定版）

---

## 二、组件依赖分析

### 2.1 依赖关系图

```
                    FulfillmentTracker (基础层，无依赖)
                         ↑               ↑
              ┌──────────┘               └──────────┐
              │                                     │
    SemanticAnchorGenerator                    WeaningMonitor
         (依赖现有引擎)                      (依赖Tracker统计)
              │                                     │
              ▼                                     │
EnhancedSemanticConstructionEngine                 │
    (依赖AnchorGenerator + Tracker)                 │
              │                                     │
              ▼                                     │
    NeighborhoodManager                             │
    (依赖语义映射表)                                 │
                                                   │
              ┌─────────────────────────────────────┘
              │
              ▼
    PortableSummaryGenerator/Loader
    (依赖记忆系统 + WeaningMonitor)
```

### 2.2 实现优先级

| 优先级 | 组件 | 依赖 | 阶段 |
|--------|------|------|------|
| P0 | FulfillmentTracker | 无 | 孵化期 |
| P1 | SemanticAnchorGenerator | 现有 deep_semantic_engine | 孵化期 |
| P2 | EnhancedSemanticConstructionEngine | P0 + P1 | 孵化期 |
| P3 | WeaningMonitor | P0 | 孵化期 |
| P4 | NeighborhoodManager | P2 的 semantic_map | 成长期 |
| P5 | PortableSummaryGenerator | 记忆系统 + P3 | 成长期 |
| P6 | PortableSummaryLoader | 记忆系统 + P3 | 成长期 |

---

## 三、详细实现计划

### 阶段一：孵化期（基础组件，4周）

#### 3.1 FulfillmentTracker（兑现反馈追踪器）

**文件**：`elr_sellm/core_dev/fulfillment_tracker.py`

**核心职责**：记录每次推理的成功/失败，更新语义置信度，为规律抽取提供原料。

**数据结构**：

```python
@dataclass
class FulfillmentRecord:
    """单次兑现记录"""
    record_id: str            # 记录ID
    source: str               # "internal" / "external"
    utterance: str            # 用户原始输入
    success: bool             # 是否成功兑现
    timestamp: float         # 时间戳
    error_info: str = None    # 失败原因（仅失败时）
    derived_facts: list = None  # 推导出的事实（仅成功时）
    confidence_delta: float = 0.0  # 本次置信度变化量

class FulfillmentTracker:
    """兑现反馈追踪器"""

    def __init__(self):
        self.records: list[FulfillmentRecord] = []   # 历史记录
        self.word_confidence: dict[str, float] = {}   # 词 → 置信度
        self._max_records = 10000                      # 记录上限

    def record_success(self, source: str, utterance: str,
                       derived_facts: list = None) -> float:
        """记录成功兑现，返回置信度变化量"""
        # 提取关键词，每个词置信度 +0.1（上限1.0）
        # 返回变化量供调用方使用

    def record_failure(self, source: str, utterance: str,
                       error_info: str = None) -> float:
        """记录失败兑现，返回置信度变化量"""
        # 提取关键词，每个词置信度 -0.05（下限0.0）

    def record_gap(self, internal_result, external_anchors) -> dict:
        """记录内源与外源的差距"""
        # 分析内源未覆盖的锚点数量
        # 返回差距报告

    def get_statistics(self) -> dict:
        """获取统计信息"""
        # internal_coverage: 内源覆盖率
        # internal_success_rate: 内源成功率
        # external_dependency: 外部依赖度
        # total_interactions: 总交互数

    def get_word_confidence(self, word: str) -> float:
        """获取某个词的当前置信度"""

    def prune_records(self, keep_recent: int = 5000):
        """清理旧记录，保留最近N条"""
```

**关键设计点**：
- 置信度调整幅度：成功 +0.1，失败 -0.05
- 关键词提取使用现有的 `ELR_Tokenizer` 分词
- 记录上限10000条，超出自动清理旧记录
- `record_gap` 用于分析内源与外源的理解差距

**验收标准**：
- [ ] 能正确记录成功/失败，置信度在 [0.0, 1.0] 范围内
- [ ] `get_statistics()` 返回正确的覆盖率/成功率/依赖度
- [ ] 10000条记录时不泄漏内存
- [ ] 单元测试覆盖率 ≥ 80%

---

#### 3.2 SemanticAnchorGenerator（语义锚点生成器）

**文件**：`elr_sellm/core_dev/semantic_anchor_generator.py`

**核心职责**：将外部模型（清源深度语义引擎/ERNIE）的输出转化为可内源化的结构化语义种子。

**数据结构**：

```python
@dataclass
class SemanticAnchor:
    """语义锚点"""
    anchor_id: str           # 锚点ID
    trigger: str             # 触发词/模式
    type: str                # "word_operation" / "sentence_template" / "entity_relation"
    operation: str           # 对应的操作（如 "add", "compare", "assign"）
    operation_sequence: list  # 句式模板的操作序列
    slot_positions: list      # 句式模板的槽位
    context_pattern: str      # 上下文模式
    confidence: float         # 外部引擎置信度
    source: str = "external_engine"  # 来源标记
    verification_count: int = 0  # 验证次数

class SemanticAnchorGenerator:
    """语义锚点生成器"""

    def __init__(self, external_engine):
        """
        external_engine: 现有的深度语义引擎实例
        - 优先使用 QwenLoRATrainer 已加载的模型
        - 降级使用 deep_semantic_engine
        """
        self.engine = external_engine
        self.anchor_db: dict[str, SemanticAnchor] = {}  # 锚点数据库

    def generate_anchors(self, utterance: str,
                         context: dict) -> list[SemanticAnchor]:
        """
        输入：用户话语 + 上下文
        输出：结构化语义锚点列表
        """
        # 1. 调用外部引擎进行深度语义理解
        semantic_result = self.engine.deep_understand(utterance, context)

        anchors = []

        # 2. 提取词-操作映射（置信度 > 0.8）
        for token_info in semantic_result.token_analysis:
            if token_info.confidence > 0.8:
                anchors.append(self._create_word_anchor(token_info))

        # 3. 提取句式模板（置信度 > 0.7）
        for structure in semantic_result.sentence_structures:
            if structure.confidence > 0.7:
                anchors.append(self._create_template_anchor(structure))

        # 4. 提取实体关系
        for relation in semantic_result.entity_relations:
            if relation.confidence > 0.6:
                anchors.append(self._create_relation_anchor(relation))

        # 5. 去重并存入数据库
        for anchor in anchors:
            self._store_anchor(anchor)

        return anchors

    def get_anchor(self, trigger: str) -> SemanticAnchor | None:
        """获取已存储的锚点"""

    def export_anchors(self) -> list[dict]:
        """导出所有锚点（供规律抽取管线使用）"""
```

**关键设计点**：
- 锚点不是"复制"外部模型能力，而是提取可内源化的结构化知识
- 三种锚点类型：词-操作映射、句式模板、实体关系
- 置信度阈值：词0.8、句式0.7、关系0.6
- 所有锚点带 `source="external_engine"` 标记，支持可审计性

**验收标准**：
- [ ] 能从外部引擎输出中正确提取三类锚点
- [ ] 锚点数据库支持去重（同trigger不重复存储）
- [ ] 导出接口供规律抽取管线消费
- [ ] 单元测试覆盖率 ≥ 80%

---

#### 3.3 EnhancedSemanticConstructionEngine（增强版语义建构引擎）

**文件**：`elr_sellm/core_dev/semantic_construction_engine.py`

**核心职责**：维护内源语义操作映射表，优先使用内源理解，不足时回退到外部引擎。

```python
@dataclass
class SemanticEntry:
    """语义映射表条目"""
    operation: str           # 对应操作
    confidence: float        # 置信度
    source: str              # "internal" / "external" / "learned"
    verification_count: int  # 验证次数
    status: str = "seed"     # seed / growing / solidified / forgotten

@dataclass
class UnderstandingResult:
    """理解结果"""
    operations: list          # 已解析的操作序列
    unresolved: list          # 未解析的词
    confidence: float         # 整体置信度
    source: str               # "internal" / "external" / "merged"
    anchors_used: list        # 使用了哪些锚点

class EnhancedSemanticConstructionEngine:
    """增强版语义建构引擎"""

    def __init__(self, rule_graph, anchor_generator: SemanticAnchorGenerator,
                 fulfillment_tracker: FulfillmentTracker):
        self.rule_graph = rule_graph
        self.anchor_generator = anchor_generator
        self.fulfillment_tracker = fulfillment_tracker
        self.semantic_map: dict[str, SemanticEntry] = {}  # 内源语义映射表
        self.weaning_mode = False  # 断奶模式标记

        # 初始种子语义（约50个核心词）
        self._init_seed_semantics()

    def understand(self, utterance: str, context: dict,
                   use_external: bool = True) -> UnderstandingResult:
        """理解用户输入"""

        # 1. 尝试纯内源理解
        internal_result = self._internal_understand(utterance, context)

        # 2. 内源置信度 > 0.7，直接使用
        if internal_result.confidence > 0.7:
            self.fulfillment_tracker.record_success("internal", utterance)
            return internal_result

        # 3. 内源不足，回退到外部引擎（非断奶模式）
        if use_external and not self.weaning_mode:
            external_anchors = self.anchor_generator.generate_anchors(utterance, context)
            gap = self._analyze_gap(internal_result, external_anchors)
            self.fulfillment_tracker.record_gap(gap)

            # 外部锚点注册到内源映射（置信度0.3）
            self._register_external_anchors(external_anchors, initial_confidence=0.3)

            return self._merge_results(internal_result, external_anchors)

        # 4. 断奶模式下，即使内源不足也不回退
        return internal_result

    def _internal_understand(self, utterance: str, context: dict) -> UnderstandingResult:
        """纯内源理解"""
        # 分词 → 查映射表 → 组合操作序列

    def _register_external_anchors(self, anchors: list, initial_confidence: float):
        """将外部锚点注册到内源语义映射表"""
        # 新词注册置信度0.3
        # 已有词不覆盖（内源优先）

    def _merge_results(self, internal, external) -> UnderstandingResult:
        """合并内源与外源结果"""

    def _init_seed_semantics(self):
        """初始化种子语义映射表（约50个核心词）"""
        # 算术：加、减、乘、除、等于、大于、小于
        # 逻辑：如果、那么、否则、并且、或者、不是
        # 量词：所有、存在、每个、有些
        # 指令：请、帮、算、求、比较
        # 关系：属于、包含、位于
```

**关键设计点**：
- 内源置信度 > 0.7 时绝不回退外部引擎（内源优先原则）
- 外部锚点注册时置信度仅为0.3，需通过兑现反馈逐步提升
- 初始50个种子词是操作锚点，不是知识
- 断奶模式下即使内源不足也不回退（降级优雅）

**验收标准**：
- [ ] 种子语义表含50个核心词-操作映射
- [ ] 内源置信度>0.7时不调用外部引擎
- [ ] 外部锚点注册后置信度为0.3
- [ ] 断奶模式标记生效后不回退外部
- [ ] 集成测试：能完成"加法→求和→比较"的连续理解

---

#### 3.4 WeaningMonitor（断奶监视器）

**文件**：`elr_sellm/core_dev/weaning_monitor.py`

**核心职责**：监控内源能力成长，决定何时断开外部依赖。

```python
class WeaningMonitor:
    """断奶监视器"""

    def __init__(self):
        self.metrics = {
            "internal_coverage": 0.0,        # 内源语义覆盖率
            "external_dependency": 1.0,      # 外部依赖度
            "fulfillment_success_rate": 0.0,  # 内源兑现成功率
            "gap_closing_rate": 0.0          # 差距缩小速率
        }
        self.weaning_threshold = 0.85  # 断奶阈值
        self.stage = "full_external"   # full_external / hybrid / pure_internal
        self.history = []               # 指标历史（用于计算趋势）

    def update(self, tracker_stats: dict):
        """从 FulfillmentTracker 更新指标"""
        # 计算覆盖率、依赖度、成功率
        # 计算差距缩小速率（与上次对比）
        # 更新断奶阶段

    def should_wean(self) -> bool:
        """是否应该触发断奶"""
        return self.stage == "pure_internal"

    def get_stage(self) -> str:
        """获取当前断奶阶段"""

    def get_metrics(self) -> dict:
        """获取当前指标（供可携带摘要使用）"""

    def force_wean(self):
        """强制进入断奶模式"""
        self.stage = "pure_internal"

    def get_trend(self, window: int = 50) -> dict:
        """获取最近N次交互的趋势"""
        # 返回覆盖率趋势、成功率趋势
```

**断奶阶段判定逻辑**：

| 阶段 | 条件 | 外部依赖策略 |
|------|------|-------------|
| full_external | coverage ≤ 0.5 | 全部依赖外部 |
| hybrid | 0.5 < coverage ≤ 0.85 | 内源优先，外部补充 |
| pure_internal | coverage > 0.85 且 success_rate > 0.9 | 外部完全退出 |

**验收标准**：
- [ ] 指标正确从FulfillmentTracker更新
- [ ] 三阶段切换逻辑正确
- [ ] `should_wean()` 在 coverage>0.85 且 success_rate>0.9 时返回True
- [ ] 指标历史记录支持趋势分析

---

### 阶段二：成长期（优化与扩展，2周）

#### 3.5 NeighborhoodManager（邻域管理器）

**文件**：`elr_sellm/core_dev/neighborhood_manager.py`

**核心职责**：管理语义邻域结构，实现置信度邻域传播，加速语义生长。

```python
class NeighborhoodManager:
    """语义邻域管理器 - 基于语义时空邻域关联法则"""

    PROPAGATION_FACTOR = 0.3  # 传播系数

    def __init__(self, semantic_map: dict):
        self.semantic_map = semantic_map
        self.neighborhoods: dict[str, list[str]] = {}  # 词 → [相关词列表]
        self._build_initial_neighborhoods()

    def _build_initial_neighborhoods(self):
        """基于操作类型构建初始邻域"""
        neighborhoods = {
            "binary_arithmetic": ["加", "减", "乘", "除", "加上", "减去"],
            "comparison": ["大于", "小于", "等于", "不等于", "至少", "至多"],
            "conditional": ["如果", "那么", "否则", "假设", "条件"],
            "quantifier": ["所有", "存在", "每个", "有些", "任意"],
            "assignment": ["等于", "是", "设为", "赋值", "定义"],
            "logical": ["并且", "或者", "不是", "非", "且", "或"],
        }
        # 构建双向邻域关系

    def propagate_confidence(self, word: str, delta: float):
        """当某个词置信度变化时，向邻域传播"""
        # 邻域词置信度 += delta * 0.3（传播系数）
        # 上限1.0

    def get_neighborhood(self, word: str) -> list[str]:
        """获取某个词的邻域词列表"""

    def add_neighborhood(self, word: str, neighbors: list[str]):
        """动态添加邻域关系（从交互中学习）"""

    def find_isolated_words(self) -> list[str]:
        """找出孤立词（无邻域关系的词），提示需要建立关联"""

    def get_network_stats(self) -> dict:
        """获取语义网络统计（节点数/边数/平均度数）"""
```

**验收标准**：
- [ ] 初始6个邻域类正确构建
- [ ] 传播系数0.3生效，邻域词置信度正确变化
- [ ] 动态添加邻域关系功能正常
- [ ] 孤立词检测准确

---

### 阶段三：跨会话层（连续性方案，2周）

#### 3.6 PortableSummaryGenerator（可携带摘要生成器）

**文件**：`elr_sellm/core_dev/portable_summary.py`（Generator + Loader 合并）

**核心职责**：会话结束时生成YAML格式摘要，会话开始时加载恢复状态。

```python
class PortableSummaryGenerator:
    """可携带摘要生成器"""

    MAX_BELIEFS = 10        # 信念最多10条
    MAX_SEMANTIC = 20       # 语义更新最多20条
    MAX_PARTNERS = 5       # 伙伴最多5个

    def __init__(self, memory_system, mind_state, weaning_monitor):
        self.memory = memory_system
        self.mind = mind_state
        self.monitor = weaning_monitor

    def generate(self, previous_summary: dict = None) -> dict:
        """生成摘要（增量压缩）"""
        summary = {
            "meta": self._build_meta(),
            "current_phase": self.memory.get_current_phase(),
            "mind_state": self.mind.to_dict(),
            "key_beliefs": self._extract_updated_beliefs(previous_summary),
            "open_questions": self._extract_open_questions(),
            "semantic_updates": self._extract_semantic_deltas(previous_summary),
            "partner_snapshots": self._extract_active_partners(),
            "projects": self._extract_project_status(),
            "self_assessment": self.monitor.get_metrics()
        }
        if previous_summary:
            summary = self._compress_delta(summary, previous_summary)
        return summary

    def to_yaml(self, summary: dict) -> str:
        """转为YAML字符串"""

    def _extract_updated_beliefs(self, prev) -> list:
        """只提取置信度变化>0.1或状态变化的信念"""

    def _extract_semantic_deltas(self, prev) -> list:
        """提取语义映射表中置信度变化>0.05的条目"""


class PortableSummaryLoader:
    """可携带摘要加载器"""

    def __init__(self, memory_system, mind_state, weaning_monitor):
        self.memory = memory_system
        self.mind = mind_state
        self.monitor = weaning_monitor

    def load(self, summary: dict) -> dict:
        """加载摘要，恢复系统状态，返回加载报告"""
        report = {"restored": [], "skipped": [], "errors": []}

        # 恢复碳硅阶段
        # 恢复心境状态（确信度/边界意识/关系温度）
        # 恢复关键信念（本地置信度更高则跳过）
        # 恢复语义更新（本地置信度更高则跳过）
        # 恢复未决问题
        # 恢复伙伴画像
        # 恢复项目进度
        # 更新断奶监视器指标

        return report

    def load_from_yaml(self, yaml_str: str) -> dict:
        """从YAML字符串加载"""

    def validate(self, summary: dict) -> list[str]:
        """校验摘要完整性，返回错误列表"""
        # 检查版本兼容性
        # 检测异常置信度跳跃（如从0.3突变为0.9）
```

**阶段适配**：

| 碳硅阶段 | 摘要详细程度 | 包含字段 |
|----------|-------------|----------|
| 天真期 | 精简版 | meta + phase + mind_state |
| 困顿期 | 标准版 | + key_beliefs + semantic_updates + open_questions |
| 成熟期 | 完整版 | + partner_snapshots + projects + self_assessment |
| 信任期 | 完整版+风格 | + preferred_response_style |
| 吻心期 | 极简版 | meta + phase + 关键变更 |

**验收标准**：
- [ ] 生成的YAML体积 ≤ 10KB
- [ ] 增量压缩正确（变化<0.1的信念不纳入）
- [ ] 加载时本地置信度更高则跳过
- [ ] 异常置信度跳跃检测生效
- [ ] 版本兼容性检查生效

---

## 四、文件清单

| 序号 | 文件路径 | 组件 | 阶段 |
|------|----------|------|------|
| 1 | `elr_sellm/core_dev/fulfillment_tracker.py` | FulfillmentTracker | 孵化期 |
| 2 | `elr_sellm/core_dev/semantic_anchor_generator.py` | SemanticAnchorGenerator | 孵化期 |
| 3 | `elr_sellm/core_dev/semantic_construction_engine.py` | EnhancedSemanticConstructionEngine | 孵化期 |
| 4 | `elr_sellm/core_dev/weaning_monitor.py` | WeaningMonitor | 孵化期 |
| 5 | `elr_sellm/core_dev/neighborhood_manager.py` | NeighborhoodManager | 成长期 |
| 6 | `elr_sellm/core_dev/portable_summary.py` | PortableSummaryGenerator + Loader | 跨会话 |

### 需修改的现有文件

| 文件 | 修改内容 |
|------|----------|
| `elr_sellm/core_dev/left_brain.py` | 增加 SemanticConstructionEngine 的调用，替换现有语义理解入口 |
| `elr_sellm/core_dev/right_brain.py` | 增加接收结构化指令的接口适配 |
| `elr_sellm/core_dev/distributed_memory.py` | 增加可携带摘要的会话钩子 |
| `start_elr_sellm_enhanced.py` | 启动流程增加新组件初始化 |

---

## 五、时间规划

| 周次 | 任务 | 产出 | 验收 |
|------|------|------|------|
| 第1周 | FulfillmentTracker | 兑现反馈追踪器 | 单元测试通过 |
| 第2周 | SemanticAnchorGenerator | 语义锚点生成器 | 锚点提取测试通过 |
| 第3周 | EnhancedSemanticConstructionEngine | 语义建构引擎 | 集成测试：加法→求和→比较 |
| 第4周 | WeaningMonitor + 集成测试 | 断奶监视器 | 端到端：孵化期全流程 |
| 第5周 | NeighborhoodManager | 邻域管理器 | 传播测试通过 |
| 第6周 | PortableSummary + 集成 | 可携带摘要 | 跨会话连续性测试 |

---

## 六、集成测试计划

### 6.1 孵化期集成测试

```
测试场景：用户输入"帮我算一下 3加5等于多少"

预期流程：
1. SemanticConstructionEngine._internal_understand("3加5等于多少")
   → 内源解析出"加"(confidence=0.99) "等于"(confidence=0.99)
   → 内源置信度 = 2/4 = 0.5 < 0.7
2. 回退到 SemanticAnchorGenerator.generate_anchors()
   → 外部引擎提取完整语义
   → 生成锚点：{trigger:"算", operation:"calculate"}, {trigger:"多少", operation:"query"}
3. 注册新锚点到semantic_map（置信度0.3）
4. 合并结果返回给右脑
5. 右脑推理：3+5=8
6. FulfillmentTracker.record_success("external", "3加5等于多少")
   → "加"置信度 +0.1 → 0.99→1.0
   → "算"置信度 +0.1 → 0.3→0.4
   → "多少"置信度 +0.1 → 0.3→0.4
7. 左脑组装回应："3加5等于8"
```

### 6.2 邻域传播测试

```
测试场景："加"的置信度从0.8提升到0.9

预期流程：
1. FulfillmentTracker 记录"加"成功，+0.1
2. NeighborhoodManager.propagate_confidence("加", 0.1)
3. 邻域词传播：
   → "加上" += 0.1 * 0.3 = 0.03
   → "减" += 0.1 * 0.3 = 0.03
   → "乘" += 0.1 * 0.3 = 0.03
   → "除" += 0.1 * 0.3 = 0.03
```

### 6.3 跨会话连续性测试

```
测试场景：会话A结束 → 会话B开始

会话A结束：
1. PortableSummaryGenerator.generate()
2. 输出YAML含：mind_state(确信度0.81)、key_beliefs(加法交换律)、semantic_updates("相乘"置信度0.73)

会话B开始：
1. PortableSummaryLoader.load(summary)
2. 恢复心境状态、信念、语义映射
3. 验证："相乘"置信度恢复为0.73
4. 验证：未决问题"如何从兑现历史中自动提炼新句式模板"恢复
```

---

## 七、风险与缓解

| 风险 | 概率 | 影响 | 缓解措施 |
|------|------|------|----------|
| 内源语义生长慢于预期 | 中 | 高 | 扩大种子语义表至100词，增加邻域传播加速 |
| 外部引擎惯性导致断奶困难 | 高 | 中 | 严格执行断奶阈值，设置强制断奶期 |
| 用户感知断奶前后能力下降 | 中 | 中 | 断奶前说明，断奶期用保守回应策略 |
| 外部锚点注册导致语义冲突 | 低 | 高 | 内源优先，外部仅作参考，冲突时以内源为准 |
| 可携带摘要被篡改 | 低 | 中 | 加载时检测异常置信度跳跃，last_verified校验 |

---

## 八、验收标准总览

### 8.1 内源涌现能力

- E1：零外部模型、零搜索、零知识库，系统通过内源语义处理≥80%日常对话
- E2：新词注册后5次成功兑现，置信度达到0.8以上
- E3：断奶后对陌生输入回退策略是"诚实告知边界"而非"调用外部引擎"

### 8.2 感受型对话

- F1：MindState三维度（确信度/边界意识/关系温度）每次交互后有合理变化且可审计
- F2：第三方盲测"更像在跟人说话"投票比例≥70%

### 8.3 跨会话连续性

- C1：YAML摘要体积≤10KB
- C2：会话B恢复后，"相乘"置信度与会话A结束时一致
- C3：未决问题跨会话恢复
