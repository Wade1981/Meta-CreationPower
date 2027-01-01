"""P1 反馈闭环：碳基反馈 → PLE 多标签信号 → HGRCOP 局部修正 → DiffReport。

红线：
- 不修改传入的原始 chain（先深拷贝再执行）；
- fact_error 只把节点标成“[待核实]”（HGRCOP 既有行为），不伪造新事实；
- direction_wrong 只记录标记，不自动重构整链（HGRCOP 既有行为）；
- 不触碰 local_lm 权重 / 事实图谱。
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, List

from .chain_adapter import ensure_ple_import_path
from .. import cognitive_contract as cc

ensure_ple_import_path()

from ple_hgrcop.ple import MultiLabelPLEEncoder  # noqa: E402
from ple_hgrcop.engine import HGRCOPEngine, HGRCOPInput, HGRCOPOutput  # noqa: E402
from ple_hgrcop.types import GuidanceSignal, IssueType, ReasoningChain  # noqa: E402


@dataclass
class FeedbackLoopResult:
    signals: List[GuidanceSignal]
    output: HGRCOPOutput
    notes: List[str] = field(default_factory=list)


def run_feedback_loop(chain: ReasoningChain, feedback: str,
                      field: str = "deep_analysis",
                      alpha: float | None = None) -> FeedbackLoopResult:
    """对一条推理链执行一次碳基反馈局部修正。"""
    if alpha is None:
        alpha = float(cc.get_threshold("ple", "alpha"))
    min_conf = float(cc.get_threshold("ple", "min_confidence"))
    encoder = MultiLabelPLEEncoder(field=field, min_confidence=min_conf)
    signals = encoder.encode(feedback or "", chain)

    notes: List[str] = []
    for sig in signals:
        if sig.issue_type == IssueType.FACT_ERROR:
            notes.append(f"fact_error → 仅标记待核实，未写入新事实（目标={sig.target_node or '未定位'}）")
        elif sig.issue_type == IssueType.DIRECTION_WRONG:
            notes.append(f"direction_wrong → 仅记录方向修正标记，不自动重构（目标={sig.target_node or '未定位'}）")

    engine = HGRCOPEngine(alpha=alpha)
    inp = HGRCOPInput(chain=deepcopy(chain), signals=signals,
                      field_profile=field, alpha=alpha)
    out = engine.run(inp)
    return FeedbackLoopResult(signals=signals, output=out, notes=notes)
