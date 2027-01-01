"""
SOIL-ELR · L1 结构骨架层（Static Topology）

职责：
1. 节点 / 边 schema 定义（含锚点引用与证据边界）
2. 认知锚点（身份 / 场域 / 情境）对连接规则的约束
3. 连接权限与类型约束 —— 避免「随机连接无法涌现有用功能」
   （呼应小I：随机连接即使有信号也不会涌现有用功能，需要训练/规则驱动的连接优化）

关键不变量：
- 边不是自由图，是受锚点约束的半结构化空间
- 每条边必须声明 relation 类型与 evidence_bound（证据强度）
- 场域切换时，连接规则随之切换（深度论证禁跳跃边，闲聊允许隐喻边）
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class CognitiveAnchor:
    """认知锚点：身份 / 场域 / 情境。不可变，随版本快照。"""
    identity: str = "anonymous"      # 谁在推（X54 / 奇点先生 / …）
    field: str = "deep_analysis"     # 场域
    situation: str = ""              # 情境标签
    persona: str = ""                # 个性/角色

    def tag(self) -> str:
        return f"{self.identity}@{self.field}" + (f"#{self.situation}" if self.situation else "")


# 边的关系类型：受控词汇，防止图退化成任意网
REL_SUPPORTS = "supports"        # 前提→结论（正向支撑）
REL_REFUTES = "refutes"          # 反驳
REL_DETAILS = "details"          # 细化/展开
REL_ANALOGY = "analogy"          # 类比（仅闲聊/创意场域允许）
REL_CAUSES = "causes"            # 因果
REL_META = "meta"                # 对推理本身的评论（如"这步太武断"）

ALLOWED_RELATIONS = {REL_SUPPORTS, REL_REFUTES, REL_DETAILS,
                     REL_ANALOGY, REL_CAUSES, REL_META}

# 各场域禁用的边类型
FIELD_REL_BLACKLIST: dict[str, set[str]] = {
    "deep_analysis": {REL_ANALOGY},      # 深度论证不允许类比当证据
    "urgent_decision": set(),            # 紧急决策：只校验关键节点，边类型不限但阈值放宽
    "casual_chat": set(),                # 闲聊：全开
    "creative": set(),                   # 创意：全开
}


@dataclass
class EdgeSpec:
    """边的 schema：每条边都必须带关系、锚点、证据边界。"""
    src: str
    dst: str
    relation: str
    anchor: CognitiveAnchor
    evidence_bound: str = "inference"   # verifiable / inference / opinion
    weight: float = 1.0

    def validate(self) -> tuple[bool, str]:
        if self.relation not in ALLOWED_RELATIONS:
            return False, f"未知关系类型 {self.relation}"
        if self.src == self.dst:
            return False, "自环边被禁止"
        if self.weight < 0 or self.weight > 1:
            return False, "边权重必须在 [0,1]"
        # 场域约束
        black = FIELD_REL_BLACKLIST.get(self.anchor.field, set())
        if self.relation in black:
            return False, f"场域 {self.anchor.field} 禁止 {self.relation} 边"
        # 证据强度约束：opinion 不能撑起 supports 类硬边
        if self.relation in (REL_SUPPORTS, REL_CAUSES) and self.evidence_bound == "opinion":
            return False, "观点级证据不得作为 supports/causes 硬边"
        return True, "ok"


@dataclass
class TopologyConstraints:
    """场域级连接约束配置（可扩展）。"""
    field: str
    allow_analogy: bool = True
    allow_opinion_as_evidence: bool = False
    max_out_degree: int = 8          # 单节点最大出边，防扇形爆炸
    require_evidence_for_supports: bool = True

    @classmethod
    def for_field(cls, field: str) -> "TopologyConstraints":
        if field == "deep_analysis":
            return cls(field, allow_analogy=False, allow_opinion_as_evidence=False,
                       max_out_degree=5, require_evidence_for_supports=True)
        if field == "urgent_decision":
            return cls(field, allow_analogy=False, allow_opinion_as_evidence=False,
                       max_out_degree=3, require_evidence_for_supports=True)
        # casual_chat / creative
        return cls(field, allow_analogy=True, allow_opinion_as_evidence=True,
                   max_out_degree=8, require_evidence_for_supports=False)
