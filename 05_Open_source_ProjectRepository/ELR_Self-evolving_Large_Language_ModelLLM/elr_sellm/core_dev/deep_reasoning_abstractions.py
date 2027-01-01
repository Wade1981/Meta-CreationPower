"""
ELR-SELLM 右脑深度推理 - 统一数据抽象层（Phase A.2）
=====================================================

右脑所有推理子系统（规律抽取/因果推演/内源演化/纠错自洽/ToT协调）
共享的核心数据结构，对齐 docs/deep_reasoning/ 下6份参考实现的通用字段。

统一契约（全右脑唯一数据模型，下游各引擎仅消费本模块定义的结构）：
- RuleType：规则类型枚举（5种）
- Rule：规则原子（内源知识最小单位）
- RuleGraph：规则图（动态记忆池底层结构，含反向索引）
- ReasoningStep：推理步骤（可回溯的推理录像单帧）
- ReasoningTrace：推理轨迹（步骤集合容器）

设计原则：
1. 字段名全局唯一：formalfull 名称统一为 formal_expression；
   规则引用统一为 rule_id；推理方式统一为 method
2. 序列化出口统一：to_dict()/from_dict()/export()/import_()，JSON 可序列化
3. 图操作集中在 RuleGraph，下游引擎不在外部自行维护索引
4. 扩展信息一律进 metadata 字段，不污染核心事实层
5. 纯标准库实现（enum/dataclasses/time），零外部依赖，纯CPU可运行

参考来源（字段超集对齐）：
- docs/deep_reasoning/ELR-SELLM因果推演头完整实现.py
- docs/deep_reasoning/ELR-SELLM规律抽取管线.py
- docs/deep_reasoning/ELR-SELLM纠错自洽头.py
- docs/deep_reasoning/ELR-SELLM 高级推理引擎1.1.py
"""

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


# ============================================================
# 枚举与常量
# ============================================================

class RuleType(Enum):
    """规则类型枚举（5种全集，对齐因果推演头/规律抽取管线）"""
    AXIOM = "axiom"                  # 公理：不可证明的基础真理（如非矛盾律）
    THEOREM = "theorem"              # 定理：可证明的命题（如偶数之和为偶数）
    OPERATION = "operation"          # 运算：四则运算/等式传递等可计算规则
    RELATION = "relation"            # 关系：属性/定义/蕴含等关系约束
    TRANSFORMATION = "transform"     # 变换：状态变换/映射规则


class RuleSource:
    """规则来源常量（不使用Enum，便于自由扩展与序列化）"""
    SEED = "seed"                    # 种子规则（系统预置）
    EXTRACTED = "extracted"          # 规律抽取管线从语料中抽取
    LEARNED = "learned"              # 推理过程中内源涌现/学习
    USER = "user"                    # 碳基伙伴人工注入
    VERIFIED = "verified"            # 经多次验证固化的高置信规则
    SIMULATED = "simulated"          # 演化模拟器产生的规则
    EXTERNAL = "external"            # 外部引擎锚点（左脑回写）


class EdgeRelation:
    """规则图边关系类型常量"""
    PROVIDES_INPUT = "provides_input"   # source规则的输出 → target规则的输入
    DEPENDS_ON = "depends_on"           # target依赖source（provides_input的逆向视角）
    CONTRADICTS = "contradicts"         # 两规则结论矛盾


class ReasoningMethod:
    """推理方式常量（对齐ReasoningStep.method字段）"""
    FORWARD = "forward"             # 正向链推理（事实→结论）
    BACKWARD = "backward"           # 反向链推理（目标→必要条件）
    ABDUCTIVE = "abductive"         # 溯因推理（现象→最可能原因）
    COUNTERFACTUAL = "counterfactual"  # 反事实推理（假设替换→推演）
    SIMULATION = "simulation"       # 内源演化仿真（动态时间步进）
    EXTRACTION = "extraction"       # 规律抽取（语料→规则）
    COHERENCE_CHECK = "coherence_check"  # 纠错自洽检查


# ============================================================
# Rule：规则原子
# ============================================================

@dataclass
class Rule:
    """
    规则原子 - 右脑内源知识的最小单位

    替代传统向量知识库中的"条目"：
    每条规则是一个可形式化、可执行、可验证、置信度可演化的知识单元。

    字段说明：
        id: 规则唯一标识（如 R-001）
        type: 规则类型（RuleType）
        name: 可读名称（如"加法交换律"）
        description: 自然语言描述
        formal_expression: 形式化表达式
            （如 op(A,B,R,'+') / imp(A,B) / eq(X,Y) / prop(X,Y)）
        inputs: 输入变量名列表
        outputs: 输出变量名列表
        dependencies: 依赖的其他规则ID列表（推理图前驱）
        confidence: 动态置信度 [0,1]，随验证次数演化
        verification_count: 验证次数（越验证越可信）
        source: 来源（RuleSource 常量）
        created_at: 创建时间戳
        last_verified_at: 最近验证时间戳
        metadata: 扩展信息（领域、例句、优先级等，不进核心事实层）
    """
    id: str
    type: RuleType
    name: str
    formal_expression: str
    inputs: List[str] = field(default_factory=list)
    outputs: List[str] = field(default_factory=list)
    description: str = ""
    dependencies: List[str] = field(default_factory=list)
    confidence: float = 0.5
    verification_count: int = 0
    source: str = RuleSource.EXTRACTED
    created_at: float = field(default_factory=time.time)
    last_verified_at: float = field(default_factory=time.time)
    metadata: Dict[str, Any] = field(default_factory=dict)

    # ---------- 兼容别名（参考实现字段名差异的单点映射） ----------

    @property
    def formal_expr(self) -> str:
        """兼容别名：高级推理引擎1.1使用 formal_expr 字段名"""
        return self.formal_expression

    @formal_expr.setter
    def formal_expr(self, value: str):
        self.formal_expression = value

    # ---------- 行为方法 ----------

    def verify(self, success: bool = True, delta: float = 0.05) -> float:
        """
        验证反馈：更新验证次数与置信度

        Args:
            success: 本次验证是否成功
            delta: 置信度调整步长（成功+delta，失败-delta*2）

        Returns:
            更新后的置信度
        """
        self.verification_count += 1
        self.last_verified_at = time.time()
        if success:
            self.confidence = min(1.0, self.confidence + delta)
        else:
            self.confidence = max(0.0, self.confidence - delta * 2)
        return self.confidence

    def to_dict(self) -> Dict[str, Any]:
        """序列化为JSON可存储字典（唯一序列化出口）"""
        return {
            "id": self.id,
            "type": self.type.value,
            "name": self.name,
            "description": self.description,
            "formal_expression": self.formal_expression,
            "inputs": list(self.inputs),
            "outputs": list(self.outputs),
            "dependencies": list(self.dependencies),
            "confidence": round(self.confidence, 6),
            "verification_count": self.verification_count,
            "source": self.source,
            "created_at": self.created_at,
            "last_verified_at": self.last_verified_at,
            "metadata": dict(self.metadata)
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Rule":
        """从字典反序列化（兼容 formal_expr 旧字段名）"""
        # 类型解析：支持枚举值字符串或RuleType
        raw_type = data.get("type", RuleType.RELATION.value)
        if isinstance(raw_type, RuleType):
            rule_type = raw_type
        else:
            try:
                rule_type = RuleType(raw_type)
            except ValueError:
                rule_type = RuleType.RELATION

        # formal_expression 兼容旧字段名 formal_expr
        formal = data.get("formal_expression", data.get("formal_expr", ""))

        return cls(
            id=data["id"],
            type=rule_type,
            name=data.get("name", data["id"]),
            formal_expression=formal,
            inputs=list(data.get("inputs", [])),
            outputs=list(data.get("outputs", [])),
            description=data.get("description", ""),
            dependencies=list(data.get("dependencies", [])),
            confidence=float(data.get("confidence", 0.5)),
            verification_count=int(data.get("verification_count", 0)),
            source=data.get("source", RuleSource.EXTRACTED),
            created_at=float(data.get("created_at", time.time())),
            last_verified_at=float(data.get("last_verified_at", time.time())),
            metadata=dict(data.get("metadata", {}))
        )


# ============================================================
# RuleGraph：规则图（动态记忆池）
# ============================================================

@dataclass
class RuleGraph:
    """
    规则图 - 右脑内源知识的动态记忆池底层结构

    替代传统向量知识库：
    - rules: rule_id → Rule
    - edges: (source_rule_id, target_rule_id, relation) 三元组
    - output_index: 输出变量 → rule_id 列表（反向索引，加速规则匹配）

    所有图操作（增删/索引/依赖边构建/导入导出）集中在本类，
    下游推理引擎不自行维护索引。
    """
    rules: Dict[str, Rule] = field(default_factory=dict)
    edges: List[Tuple[str, str, str]] = field(default_factory=list)
    # 反向索引：输出变量名 → 能产出该变量的规则ID列表
    output_index: Dict[str, List[str]] = field(default_factory=dict)

    def __post_init__(self):
        # 反序列化场景下 rules 可能已填充，重建索引
        if self.rules and not self.output_index:
            self.rebuild_index()

    # ---------- 规则增删 ----------

    def add_rule(self, rule: Rule) -> bool:
        """
        添加规则到图中，并更新反向索引

        Returns:
            True 新增成功；False 规则ID已存在（不覆盖）
        """
        if rule.id in self.rules:
            return False
        self.rules[rule.id] = rule
        for out_var in rule.outputs:
            idx = self.output_index.setdefault(out_var, [])
            if rule.id not in idx:
                idx.append(rule.id)
        return True

    def remove_rule(self, rule_id: str) -> bool:
        """移除规则及其索引/关联边"""
        if rule_id not in self.rules:
            return False
        rule = self.rules.pop(rule_id)
        for out_var in rule.outputs:
            if out_var in self.output_index:
                self.output_index[out_var] = [
                    rid for rid in self.output_index[out_var] if rid != rule_id
                ]
                if not self.output_index[out_var]:
                    del self.output_index[out_var]
        # 移除关联边
        self.edges = [
            (s, t, r) for (s, t, r) in self.edges
            if s != rule_id and t != rule_id
        ]
        return True

    def get_rule(self, rule_id: str) -> Optional[Rule]:
        return self.rules.get(rule_id)

    # ---------- 规则查询（索引加速） ----------

    def get_rules_by_output(self, output_var: str) -> List[Rule]:
        """根据输出变量获取能产出它的所有规则（反向索引查询）"""
        rule_ids = self.output_index.get(output_var, [])
        return [self.rules[rid] for rid in rule_ids if rid in self.rules]

    def get_rules_by_input(self, input_var: str) -> List[Rule]:
        """根据输入变量获取需要它的所有规则"""
        return [r for r in self.rules.values() if input_var in r.inputs]

    def get_axioms(self) -> List[Rule]:
        """获取全部公理（纠错自洽头判断基准）"""
        return [r for r in self.rules.values() if r.type == RuleType.AXIOM]

    # ---------- 依赖图构建 ----------

    def add_edge(self, source_id: str, target_id: str,
                 relation: str = EdgeRelation.PROVIDES_INPUT) -> bool:
        """
        添加规则间边

        provides_input 语义：source规则的输出 为 target规则的输入提供数据
        """
        if source_id not in self.rules or target_id not in self.rules:
            return False
        edge = (source_id, target_id, relation)
        if edge in self.edges:
            return False  # 边已存在，幂等返回
        self.edges.append(edge)
        # 同步维护 dependencies 字段
        if relation == EdgeRelation.PROVIDES_INPUT:
            target_rule = self.rules[target_id]
            if source_id not in target_rule.dependencies:
                target_rule.dependencies.append(source_id)
        return True

    def build_dependency_edges(self) -> int:
        """
        基于输入输出签名自动构建 provides_input 依赖边

        规则B的输入变量 ∈ 规则A的输出变量 → A --provides_input--> B

        Returns:
            新建边的数量
        """
        added = 0
        for rule_a in self.rules.values():
            outputs_a = set(rule_a.outputs)
            if not outputs_a:
                continue
            for rule_b in self.rules.values():
                if rule_a.id == rule_b.id:
                    continue
                if outputs_a & set(rule_b.inputs):
                    if self.add_edge(rule_a.id, rule_b.id, EdgeRelation.PROVIDES_INPUT):
                        added += 1
        return added

    def rebuild_index(self):
        """重建反向索引（批量导入后调用）"""
        self.output_index = {}
        for rule in self.rules.values():
            for out_var in rule.outputs:
                idx = self.output_index.setdefault(out_var, [])
                if rule.id not in idx:
                    idx.append(rule.id)

    # ---------- 统计 ----------

    def get_stats(self) -> Dict[str, Any]:
        """图谱统计信息"""
        type_counts: Dict[str, int] = {}
        conf_sum = 0.0
        verified_sum = 0
        for r in self.rules.values():
            type_counts[r.type.value] = type_counts.get(r.type.value, 0) + 1
            conf_sum += r.confidence
            verified_sum += r.verification_count
        total = len(self.rules)
        return {
            "rule_count": total,
            "edge_count": len(self.edges),
            "indexed_variables": len(self.output_index),
            "rules_by_type": type_counts,
            "avg_confidence": round(conf_sum / total, 4) if total else 0.0,
            "total_verifications": verified_sum
        }

    # ---------- 序列化 ----------

    def to_dict(self) -> Dict[str, Any]:
        """导出为JSON可存储字典（规则+边，索引可重建不导出）"""
        return {
            "rules": [r.to_dict() for r in self.rules.values()],
            "edges": [list(e) for e in self.edges],
            "exported_at": time.time()
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RuleGraph":
        """从字典导入（自动重建反向索引与依赖边）"""
        graph = cls()
        for rule_data in data.get("rules", []):
            graph.add_rule(Rule.from_dict(rule_data))
        # 边导入
        for edge in data.get("edges", []):
            if len(edge) == 3:
                s, t, rel = edge
                if s in graph.rules and t in graph.rules:
                    graph.edges.append((s, t, rel))
        # 兜底：若无边数据，自动按输入输出签名构建
        if not graph.edges:
            graph.build_dependency_edges()
        graph.rebuild_index()
        return graph


# ============================================================
# ReasoningStep / ReasoningTrace：推理录像
# ============================================================

@dataclass
class ReasoningStep:
    """
    推理步骤记录 - 推理录像的单帧

    每一步推理都可回溯：用了哪条规则、输入变量绑定是什么、
    输出了什么结论、属于哪种推理方式、父步骤是哪些（DAG）。

    字段说明：
        step_id: 步骤唯一标识
        rule_id: 使用的规则ID（兼容旧字段名 rule_used）
        inputs: 输入变量绑定 {变量名: 值}
        outputs: 输出结论 {变量名: 值}
        method: 推理方式（ReasoningMethod 常量）
        chain: 规则链（本步骤依赖的规则ID序列，因果推演头使用）
        parent_steps: 父步骤ID列表（纠错头DAG循环检测使用）
        confidence: 本步骤结论置信度
        timestamp: 时间戳
    """
    step_id: str
    rule_id: str
    inputs: Dict[str, Any] = field(default_factory=dict)
    outputs: Dict[str, Any] = field(default_factory=dict)
    method: str = ReasoningMethod.FORWARD
    chain: List[str] = field(default_factory=list)
    parent_steps: List[str] = field(default_factory=list)
    confidence: float = 0.5
    timestamp: float = field(default_factory=time.time)

    # ---------- 兼容别名 ----------

    @property
    def rule_used(self) -> str:
        """兼容别名：因果推演头/纠错自洽头使用 rule_used 字段名"""
        return self.rule_id

    @rule_used.setter
    def rule_used(self, value: str):
        self.rule_id = value

    @property
    def reasoning_type(self) -> str:
        """兼容别名：因果推演头使用 reasoning_type 字段名"""
        return self.method

    @reasoning_type.setter
    def reasoning_type(self, value: str):
        self.method = value

    # ---------- 序列化 ----------

    def to_dict(self) -> Dict[str, Any]:
        return {
            "step_id": self.step_id,
            "rule_id": self.rule_id,
            "inputs": dict(self.inputs),
            "outputs": dict(self.outputs),
            "method": self.method,
            "chain": list(self.chain),
            "parent_steps": list(self.parent_steps),
            "confidence": round(self.confidence, 6),
            "timestamp": self.timestamp
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ReasoningStep":
        """从字典反序列化（兼容 rule_used / reasoning_type 旧字段名）"""
        return cls(
            step_id=data["step_id"],
            rule_id=data.get("rule_id", data.get("rule_used", "")),
            inputs=dict(data.get("inputs", {})),
            outputs=dict(data.get("outputs", {})),
            method=data.get("method", data.get("reasoning_type", ReasoningMethod.FORWARD)),
            chain=list(data.get("chain", [])),
            parent_steps=list(data.get("parent_steps", [])),
            confidence=float(data.get("confidence", 0.5)),
            timestamp=float(data.get("timestamp", time.time()))
        )


class ReasoningTrace:
    """
    推理轨迹 - 一次完整推理过程的步骤集合容器

    供因果推演头记录推理链、纠错自洽头做循环依赖检测、
    ToT协调器做多路径比较使用。
    """

    def __init__(self):
        self.steps: List[ReasoningStep] = []
        self._step_ids: set = set()

    def add_step(self, step: ReasoningStep) -> bool:
        """添加推理步骤（step_id去重）"""
        if step.step_id in self._step_ids:
            return False
        self.steps.append(step)
        self._step_ids.add(step.step_id)
        return True

    def create_step(self, rule_id: str, method: str = ReasoningMethod.FORWARD,
                    inputs: Dict[str, Any] = None, outputs: Dict[str, Any] = None,
                    confidence: float = 0.5, chain: List[str] = None,
                    parent_steps: List[str] = None) -> ReasoningStep:
        """快捷工厂：创建并登记一个步骤（step_id自动生成）"""
        step = ReasoningStep(
            step_id=f"S-{len(self.steps) + 1:04d}",
            rule_id=rule_id,
            method=method,
            inputs=inputs or {},
            outputs=outputs or {},
            confidence=confidence,
            chain=chain or [],
            parent_steps=parent_steps or []
        )
        self.add_step(step)
        return step

    def steps_by_method(self, method: str) -> List[ReasoningStep]:
        """按推理方式筛选步骤"""
        return [s for s in self.steps if s.method == method]

    def get_step(self, step_id: str) -> Optional[ReasoningStep]:
        for s in self.steps:
            if s.step_id == step_id:
                return s
        return None

    def detect_cycles(self) -> List[List[str]]:
        """
        DFS检测 parent_steps 依赖图中的循环（纠错自洽头使用）

        Returns:
            检测到的环列表（每个环为step_id列表），空列表表示无环
        """
        # 构建邻接表：step → 父步骤
        graph: Dict[str, List[str]] = {s.step_id: list(s.parent_steps) for s in self.steps}
        cycles: List[List[str]] = []
        WHITE, GRAY, BLACK = 0, 1, 2
        color: Dict[str, int] = {sid: WHITE for sid in graph}
        stack: List[str] = []

        def dfs(node: str):
            color[node] = GRAY
            stack.append(node)
            for parent in graph.get(node, []):
                if parent not in color:
                    continue  # 父步骤不在本轨迹中，跳过
                if color[parent] == GRAY:
                    # 找到环：从栈中parent位置到当前
                    if parent in stack:
                        idx = stack.index(parent)
                        cycles.append(stack[idx:] + [parent])
                elif color[parent] == WHITE:
                    dfs(parent)
            stack.pop()
            color[node] = BLACK

        for sid in list(graph.keys()):
            if color[sid] == WHITE:
                dfs(sid)
        return cycles

    def clear(self):
        """清空轨迹（每次query前调用，避免累积污染）"""
        self.steps.clear()
        self._step_ids.clear()

    def get_summary(self) -> Dict[str, Any]:
        """轨迹统计摘要"""
        method_counts: Dict[str, int] = {}
        rule_ids = set()
        for s in self.steps:
            method_counts[s.method] = method_counts.get(s.method, 0) + 1
            if s.rule_id:
                rule_ids.add(s.rule_id)
        return {
            "total_steps": len(self.steps),
            "steps_by_method": method_counts,
            "unique_rules_used": len(rule_ids),
            "has_cycles": len(self.detect_cycles()) > 0
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "steps": [s.to_dict() for s in self.steps],
            "summary": self.get_summary()
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ReasoningTrace":
        trace = cls()
        for step_data in data.get("steps", []):
            trace.add_step(ReasoningStep.from_dict(step_data))
        return trace
