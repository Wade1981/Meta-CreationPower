"""
SOIL-ELR · 涌现基础土壤架构  v0.1

六层：
  L0 土壤基座         —— 事实过滤 + 审计日志（真实高于完美）
  L1 结构骨架         —— 认知锚点 + 边 schema + 场域约束
  L2 信号流动主 DAG    —— 残差式：原始输入永覆盖 + 只追加 Δ + 版本可回滚
  L3 增量加工         —— PLE 信号 → Δ 编译器（零增量裁剪）
  L4 反馈校验闭环      —— PLE信号批 → 主链修正 → 双向校验 → DiffReport
  L5 自演化           —— 硅基提议 / 代码裁决 / 碳基背书闸门 / 自动回滚
  L6 涌现判定         —— latent → budding → emerged → crystallized

这是「把 Transformer 残差流翻译成符号级白箱涌现」的最小可跑骨架。
所有量化阈值均为【设计目标/待试点校准】，不伪装为实测事实。
"""

from .types import (
    SoilNode, SoilEdge, SoilReasoningChain, Delta, DeltaKind,
    DiffNode, DiffReport, NodeType,
)
from .l0_soil import FactGate, AuditLog, AuditEntry, AssertionTier, GateTicket
from .l1_skeleton import (
    CognitiveAnchor, EdgeSpec, TopologyConstraints,
    FIELD_REL_BLACKLIST, ALLOWED_RELATIONS,
)
from .l2_main_dag import MainDAG, Snapshot
from .l3l4_engine import DeltaCompiler, ClosedLoopEngine, ClosedLoopResult
from .l5l6_emergence import (
    CandidateDelta, SelfEvolutionEngine,
    EmergenceSurface, EmergenceVerdict, EmergenceSignals,
)

__version__ = "0.1.0"
__all__ = [
    "SoilNode", "SoilEdge", "SoilReasoningChain", "Delta", "DeltaKind",
    "DiffNode", "DiffReport", "NodeType",
    "FactGate", "AuditLog", "AuditEntry", "AssertionTier", "GateTicket",
    "CognitiveAnchor", "EdgeSpec", "TopologyConstraints",
    "MainDAG", "Snapshot",
    "DeltaCompiler", "ClosedLoopEngine", "ClosedLoopResult",
    "CandidateDelta", "SelfEvolutionEngine",
    "EmergenceSurface", "EmergenceVerdict", "EmergenceSignals",
]
