"""
PLE ↔ HGRCOP 闭环引擎：
消费 List[GuidanceSignal] → 驱动 ReasoningGraph 局部修正 → 输出差异报告 + 执行日志
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from .types import GuidanceSignal, IssueType, Severity, ReasoningChain
from .graph import ReasoningGraph, DiffReport, DiffNode, ChangeType
from copy import deepcopy


@dataclass
class ExecStep:
    signal_idx: int
    issue_type: str
    target_node: str
    action: str
    detail: str = ""


@dataclass
class HGRCOPInput:
    chain: ReasoningChain
    signals: List[GuidanceSignal]
    field_profile: str = "deep_analysis"
    alpha: float = 0.5


@dataclass
class HGRCOPOutput:
    modified_chain: ReasoningChain
    diff_report: DiffReport
    execution_log: List[ExecStep]
    version: int


class HGRCOPEngine:
    """HGRCOP 协议的最小可运行实现。"""

    ACTION_VERB = {
        IssueType.FACT_ERROR: "核实并更正事实",
        IssueType.LOGIC_JUMP: "插入中间推理步骤",
        IssueType.OVER_CONFIDENCE: "下调置信度并传播",
        IssueType.MISSING_PREMISE: "补前提节点",
        IssueType.REDUNDANT_STEP: "移除冗余节点并重连",
        IssueType.DIRECTION_WRONG: "标记方向错误、开新分支",
    }

    def __init__(self, alpha: float = 0.5):
        self.alpha = alpha

    def run(self, inp: HGRCOPInput) -> HGRCOPOutput:
        graph = ReasoningGraph(inp.chain, alpha=inp.alpha)
        baseline = deepcopy(inp.chain)
        log: List[ExecStep] = []

        sev_order = {Severity.HIGH: 2, Severity.MEDIUM: 1, Severity.LOW: 0}
        ordered = sorted(enumerate(inp.signals),
                         key=lambda x: (-sev_order[x[1].severity], -x[1].confidence))

        for idx, sig in ordered:
            step = self._dispatch(graph, idx, sig)
            if step is not None:
                log.append(step)

        fwd_issues = graph.forward_check()
        rev_issues = graph.reverse_check()
        diff = graph.diff(baseline)
        for msg in fwd_issues:
            diff.nodes.append(DiffNode("__graph__", ChangeType.BRANCH_SPLIT,
                                      reason=f"正向校验：{msg}"))
            diff.edit_distance += 1
        for d in rev_issues:
            diff.nodes.append(d)
            diff.edit_distance += 1

        return HGRCOPOutput(
            modified_chain=graph.chain,
            diff_report=diff,
            execution_log=log,
            version=graph.version,
        )

    # ---------- 私有 ----------
    def _dispatch(self, graph: ReasoningGraph, idx: int,
                  sig: GuidanceSignal) -> Optional[ExecStep]:
        tid = sig.target_node
        exists = tid in graph.chain.nodes
        verb = self.ACTION_VERB.get(sig.issue_type, "处理")

        if sig.issue_type == IssueType.FACT_ERROR:
            if exists:
                old = graph.chain.nodes[tid].content
                d = graph.apply_fact_fix(tid, f"[待核实] {old}")
                return ExecStep(idx, sig.issue_type.value, tid, verb,
                                f"内容已冻结并标记待核实；原：{d.old_content}；反馈：{sig.description[:40]}")
            return ExecStep(idx, sig.issue_type.value, tid, "跳过", "目标节点未定位，需人工确认")

        if sig.issue_type == IssueType.OVER_CONFIDENCE:
            if exists:
                changed = graph.set_confidence(tid, graph.chain.nodes[tid].confidence * 0.6)
                tail = "；".join(f"{n}:{o:.2f}→{nw:.2f}" for n, o, nw in changed[:3])
                return ExecStep(idx, sig.issue_type.value, tid, verb,
                                f"传播影响：{tail or '仅本节点'}")
            return ExecStep(idx, sig.issue_type.value, tid, "跳过", "目标节点未定位，置信度未调整")

        if sig.issue_type in (IssueType.LOGIC_JUMP, IssueType.MISSING_PREMISE):
            if exists:
                new_id = f"{tid}.gap{graph.version}"
                graph.insert_before(tid, new_id, f"[待填充] {sig.suggestion}")
                return ExecStep(idx, sig.issue_type.value, tid, verb,
                                f"已插入中间节点 {new_id}")
            return ExecStep(idx, sig.issue_type.value, tid, "跳过", "目标节点未定位，无法插节点")

        if sig.issue_type == IssueType.REDUNDANT_STEP:
            if exists:
                graph.mark_redundant(tid)
                return ExecStep(idx, sig.issue_type.value, tid, verb,
                                "节点已移除并重连上下游")
            return ExecStep(idx, sig.issue_type.value, tid, "跳过", "目标节点未定位")

        if sig.issue_type == IssueType.DIRECTION_WRONG:
            return ExecStep(idx, sig.issue_type.value, tid, verb,
                            "已记录方向修正标记，建议人工重构推理起点")

        return None
