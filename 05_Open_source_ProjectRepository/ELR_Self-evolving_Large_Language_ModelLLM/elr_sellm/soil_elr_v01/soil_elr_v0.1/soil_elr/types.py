"""
SOIL-ELR 公共类型定义
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Dict, List
from enum import Enum


class NodeType(str, Enum):
    FACT = "fact"
    INFERENCE = "inference"
    CONCLUSION = "conclusion"
    GAP = "gap"          # 插入的待填充中间步骤
    RULE = "rule"        # L5 自演化沉淀的规则节点


class DeltaKind(str, Enum):
    ADD_NODE = "add_node"
    INSERT_BEFORE = "insert_before"
    EDIT_CONTENT = "edit_content"
    CONFIDENCE_SHIFT = "confidence_shift"
    REMOVE_NODE = "remove_node"
    ADD_EDGE = "add_edge"


class ChangeType:
    ADDED = "added"
    REMOVED = "removed"
    CONTENT_CHANGED = "content_changed"
    CONFIDENCE_SHIFT = "confidence_shift"
    BRANCH_SPLIT = "branch_split"


@dataclass
class SoilNode:
    node_id: str
    content: str
    confidence: float = 1.0
    node_type: NodeType = NodeType.INFERENCE
    created_at: float = 0.0
    anchored_by: str = ""            # 认知锚点标签快照
    version_born: int = 1            # 首次出现的版本
    supersedes: Optional[str] = None # 若是编辑派生，指向被取代的旧节点
    premises: list[str] = field(default_factory=list)  # 前置节点ID，须与入边一致（INV-C）
    is_root: bool = False            # 原始输入节点，永不可覆盖
    is_live: bool = True             # 退役但保留（INV-B）

    @property
    def is_retired(self) -> bool:
        return not self.is_live


@dataclass
class SoilEdge:
    src: str
    dst: str
    relation: str
    evidence_bound: str = "inference"
    weight: float = 1.0


@dataclass
class SoilReasoningChain:
    nodes: Dict[str, SoilNode]
    edges: list[SoilEdge]
    root_id: str
    conclusion_id: str
    version: int = 1


@dataclass
class Delta:
    """一个「残差增量」。所有修改都必须是 Δ，禁止原地覆盖。"""
    kind: DeltaKind
    node_id: str = ""
    signal_id: str = ""                 # 触发它的 PLE 信号 id
    evidence_bound: str = "inference"    # verifiable / inference / opinion
    payload: dict = field(default_factory=dict)


@dataclass
class DiffNode:
    node_id: str
    change_type: str
    old_content: Optional[str] = None
    new_content: Optional[str] = None
    old_confidence: Optional[float] = None
    new_confidence: Optional[float] = None
    reason: str = ""


@dataclass
class DiffReport:
    edit_distance: int = 0
    nodes: list[DiffNode] = field(default_factory=list)

    def summary(self) -> str:
        if not self.nodes:
            return "✅ 双向校验通过：正向链与逆向链一致，无差异节点。"
        lines = [f"📊 差异报告（图编辑距离={self.edit_distance}，差异节点={len(self.nodes)}）"]
        for d in self.nodes:
            lines.append(f"   · [{d.change_type}] {d.node_id} —— {d.reason}")
        return "\n".join(lines)
