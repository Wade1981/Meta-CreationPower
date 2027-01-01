"""
SOIL-ELR · L3 增量加工层（Delta Processors）+ L4 反馈校验闭环

L3 范式（沿用 Transformer 残差流）：
    read(主链状态) → compute(Δ) → write_back(主链 += Δ)
每个处理器只产出「增量」，不重写整条链；输出为「接近零」时自动跳过，保留原链。

L4 闭环：
    PLE多标签信号 → 逐信号转 Δ → MainDAG.apply_delta → 双向校验 → DiffReport
    → 差异报告累积进 L5 证据池

对外接口与 ple_hgrcop_v1 的 PLE 输出（List[GuidanceSignal]）兼容。
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from .types import (
    SoilNode, SoilReasoningChain, Delta, DeltaKind,
    DiffNode, DiffReport, ChangeType, NodeType,
)
from .l0_soil import AuditLog, AssertionTier, FactGate
from .l1_skeleton import CognitiveAnchor, TopologyConstraints
from .l2_main_dag import MainDAG


# ------------------------------------------------------------------ L3 增量生成器
class DeltaCompiler:
    """
    把「结构化引导信号」编译成一个或多个 Δ。

    对应残差流里的子层：
        Attention  →  读主链，决定「改哪里」（PLE 已定位 target_node）
        FFN       →  把 issue_type 翻译成具体的图编辑 Δ
        LayerNorm →  零增量裁剪：Δ 太弱就丢弃，不动主链
    """

    # issue_type → (DeltaKind, 证据强度下限)
    TRANSLATE = {
        "fact_error":       (DeltaKind.EDIT_CONTENT, "verifiable"),
        "logic_jump":       (DeltaKind.INSERT_BEFORE, "inference"),
        "missing_premise":  (DeltaKind.INSERT_BEFORE, "inference"),
        "over_confidence":   (DeltaKind.CONFIDENCE_SHIFT, "inference"),
        "redundant_step":    (DeltaKind.REMOVE_NODE, "inference"),
        "direction_wrong":   (DeltaKind.ADD_NODE, "inference"),
    }

    ZERO_DELTA_CONF = 0.15   # 信号置信度低于此值 → 裁剪，不写主链

    def __init__(self, gate: FactGate, constraints: TopologyConstraints = None):
        self.gate = gate
        self.constraints = constraints

    def compile(self, signal: dict, chain: SoilReasoningChain,
                anchor: CognitiveAnchor) -> Tuple[Optional[Delta], str]:
        """
        输入：PLE 输出的单条信号（dict 形式，兼容 GuidanceSignal.__dict__）
        返回：(Δ 或 None, 处置说明)
        """
        issue = signal.get("issue_type")
        target = signal.get("target_node", "")
        conf = float(signal.get("confidence", 0.0))

        # LayerNorm：零增量裁剪
        if conf < self.ZERO_DELTA_CONF:
            return None, f"信号置信度 {conf:.2f} 低于阈值 {self.ZERO_DELTA_CONF}，跳过（残差归零）"

        kind, ev_req = self.TRANSLATE.get(issue, (None, "inference"))
        if kind is None:
            return None, f"未知 issue_type={issue}，无法编译 Δ"

        ev = signal.get("_evidence_bound", "inference")

        # 证据强度闸门（fact_error）：
        #   verifiable → 直接改内容；否则 → 冻结为「[待核实]」占位节点，
        #   不拒绝、不丢信号。这样既守住 L0 纪律，又不浪费碳基反馈。
        if ev_req == "verifiable" and ev != "verifiable":
            pid = f"chk_{uuid.uuid4().hex[:6]}"
            payload = {"new_id": pid,
                       "content": f"[待核实·{ev}] {signal.get('description','')}",
                       "node_type": "gap", "freeze": True}
            return Delta(kind=DeltaKind.INSERT_BEFORE, node_id=target,
                         signal_id=signal.get("_sid", ""),
                         evidence_bound=ev, payload=payload), \
                   f"fact_error 证据为 {ev}，已转为「待核实」冻结节点 {pid}，而非直接改写事实位"

        payload: dict = {"confidence": conf}
        if issue == "fact_error":
            payload["content"] = f"[待核实] {signal.get('description','')}"
            payload["node_type"] = "fact"
        elif issue in ("logic_jump", "missing_premise"):
            pid = f"gap_{uuid.uuid4().hex[:6]}"
            payload["new_id"] = pid
            payload["content"] = f"[待补推理步骤·{issue}] {signal.get('suggestion','')}"
            payload["node_type"] = "gap"
        elif issue == "over_confidence":
            payload["confidence"] = round(max(0.2, conf * 0.6), 3)
        elif issue == "redundant_step":
            pass
        elif issue == "direction_wrong":
            pid = f"alt_{uuid.uuid4().hex[:6]}"
            payload["new_id"] = pid
            payload["content"] = f"[方向重构分支] {signal.get('suggestion','')}"
            payload["node_type"] = "inference"

        return Delta(
            kind=kind, node_id=target, signal_id=signal.get("_sid", ""),
            evidence_bound=ev, payload=payload,
        ), f"编译为 {kind.value}(target={target})"


# ------------------------------------------------------------------ L4 闭环引擎
@dataclass
class ClosedLoopResult:
    version_before: int = 0
    version_after: int = 0
    deltas_accepted: int = 0
    deltas_rejected: int = 0
    deltas_skipped: int = 0
    diff: Optional[DiffReport] = None
    log: list[str] = field(default_factory=list)

    def summary(self) -> str:
        lines = [
            f"🔁 PLE→HGRCOP 闭环完成",
            f"   版本 v{self.version_before} → v{self.version_after}",
            f"   采纳 Δ {self.deltas_accepted} / 跳过 {self.deltas_skipped} / 被拒 {self.deltas_rejected}",
        ]
        if self.diff:
            lines.append("   " + self.diff.summary().replace("\n", "\n   "))
        return "\n".join(lines)


class ClosedLoopEngine:
    """
    L4 入口：吞入 PLE 的 List[GuidanceSignal]，吐出修正后主链 + 差异报告。

    设计要点：
    - 信号按 severity 降序执行，高严重度先落地
    - 每条信号独立编译成 Δ，失败/越界不中断整批（原子到单条）
    - 执行前后各做一次双向校验，产出 DiffReport
    """

    def __init__(self, dag: MainDAG, compiler: DeltaCompiler,
                 anchor: CognitiveAnchor, audit: AuditLog):
        self.dag = dag
        self.compiler = compiler
        self.anchor = anchor
        self.audit = audit

    # ---- 兼容 ple_hgrcop_v1 的 GuidanceSignal 列表 ----
    def run(self, signals: list, baseline_version: int = None) -> ClosedLoopResult:
        res = ClosedLoopResult(version_before=self.dag.chain.version)
        sigs = sorted(
            [self._as_dict(s) for s in signals],
            key=lambda s: {"high": 2, "medium": 1, "low": 0}.get(s.get("severity", "low"), 0),
            reverse=True,
        )

        for s in sigs:
            self.audit.record(actor="PLE编码器", actor_kind="silicon",
                              action="signal_in", target=s.get("target_node", ""),
                              signal_ref=s.get("_sid", ""), meta={"issue": s.get("issue_type")})

            delta, reason = self.compiler.compile(s, self.dag.chain, self.anchor)
            if delta is None:
                res.deltas_skipped += 1
                res.log.append(f"⏭ {s.get('issue_type')}@{s.get('target_node')} :: {reason}")
                continue

            new_v, errs = self.dag.apply_delta(delta, actor="HGRCOP引擎",
                                               actor_kind="silicon")
            if errs:
                res.deltas_rejected += 1
                res.log.append(f"⛔ {delta.kind.value}@{delta.node_id} :: {'; '.join(errs)}")
            else:
                res.deltas_accepted += 1
                res.log.append(f"✅ {delta.kind.value}@{delta.node_id} → v{new_v}")

        # 双向校验，产出差异报告
        res.diff = self._verify()
        res.version_after = self.dag.chain.version
        self.audit.record(actor="HGRCOP引擎", actor_kind="system",
                          action="loop_done", target=f"v{res.version_after}",
                          meta={"accepted": res.deltas_accepted,
                                "skipped": res.deltas_skipped,
                                "rejected": res.deltas_rejected})
        return res

    @staticmethod
    def _as_dict(s) -> dict:
        if hasattr(s, "__dict__"):
            return s.__dict__
        return dict(s)

    def _verify(self) -> DiffReport:
        """正向可达 + 逆向前提完备 + 边/premises 一致。"""
        nodes: list[DiffNode] = []
        dist = 0

        # 正向：孤立 & 环（只考察 live 节点；退役节点保留在历史中，不计孤立）
        # 可达性必须锚定 root：从原始输入出发不可达的 live 节点才是孤立，
        # 不能以「零入度」为根，否则脱链节点会被当成合法起点而漏检
        live_ids = {n.node_id for n in self.dag.chain.nodes.values() if n.is_live}
        reachable = set()
        stack = [self.dag.chain.root_id] if self.dag.chain.root_id in live_ids else []
        while stack:
            n = stack.pop()
            if n in reachable:
                continue
            reachable.add(n)
            for f, t, _ in self.dag._edge_triples():
                if f == n and t in live_ids and t not in reachable:
                    stack.append(t)
        for nid in live_ids:
            if nid not in reachable:
                nodes.append(DiffNode(nid, ChangeType.BRANCH_SPLIT,
                                      reason="正向校验：孤立节点，不可达"))
                dist += 1

        # 逆向：结论节点向上能否追到 root
        concl = self.dag.chain.conclusion_id or self.dag.chain.root_id
        visited: set[str] = set()
        stack = [concl]
        while stack:
            nid = stack.pop()
            if nid in visited:
                continue
            visited.add(nid)
            for f, t, _ in self.dag._edge_triples():
                if t == nid:
                    stack.append(f)
        if concl in self.dag.chain.nodes and self.dag.chain.nodes[concl].is_live:
            # 必须有至少一条路径回到 root
            if self.dag.chain.root_id not in visited and concl != self.dag.chain.root_id:
                nodes.append(DiffNode(concl, ChangeType.BRANCH_SPLIT,
                                      reason="逆向校验：结论节点无法回溯到原始输入 root"))

        # INV-C：边与 premises 对账（只比对 live 节点；退役节点的残留引用不计违规）
        live_ids = {n.node_id for n in self.dag.chain.nodes.values() if n.is_live}
        for nid, node in self.dag.chain.nodes.items():
            if not node.is_live:
                continue
            parents = [f for f, t, _ in self.dag._edge_triples() if t == nid]
            for p in node.premises:
                if p not in live_ids:
                    nodes.append(DiffNode(nid, ChangeType.CONTENT_CHANGED,
                                          reason=f"premises 引用了已退役/不存在节点 {p}（INV-C）"))
                    dist += 1
                elif p not in parents:
                    nodes.append(DiffNode(nid, ChangeType.CONTENT_CHANGED,
                                          reason=f"premises 含 {p} 但无对应入边（INV-C）"))
                    dist += 1
            for p in parents:
                if p not in node.premises:
                    nodes.append(DiffNode(nid, ChangeType.CONTENT_CHANGED,
                                          reason=f"入边 ({p}→{nid}) 未登记进 premises（INV-C）"))
                    dist += 1

        return DiffReport(edit_distance=dist + len(nodes), nodes=nodes)
