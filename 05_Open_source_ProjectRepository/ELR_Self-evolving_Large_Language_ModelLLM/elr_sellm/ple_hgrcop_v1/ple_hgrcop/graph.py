"""
推理链 DAG 的自包含实现：
- 节点增删改、置信度存储
- 拓扑排序 + 置信度向下传播（短板效应）
- 正向可达性/环校验 + 逆向前提完备性校验
- 图编辑距离 + 差异节点五分类
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .types import ReasoningNode, ReasoningChain


class ChangeType:
    ADDED = "added"
    REMOVED = "removed"
    CONTENT_CHANGED = "content_changed"
    CONFIDENCE_SHIFT = "confidence_shift"
    BRANCH_SPLIT = "branch_split"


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
            lines.append(f"  · [{d.change_type}] {d.node_id} —— {d.reason}")
        return "\n".join(lines)


class ReasoningGraph:
    """带置信度传播与双向校验的推理链 DAG。"""

    def __init__(self, chain: ReasoningChain, alpha: float = 0.5):
        self.chain = chain
        self.alpha = alpha
        self._version = 1

    # ---------- 查询 ----------
    def topological_order(self) -> list[str]:
        indeg: dict[str, int] = {nid: 0 for nid in self.chain.nodes}
        for _from, _to in self.chain.edges:
            indeg[_to] = indeg.get(_to, 0) + 1
        queue = [nid for nid, d in indeg.items() if d == 0]
        order: list[str] = []
        while queue:
            cur = queue.pop(0)
            order.append(cur)
            for f, t in self.chain.edges:
                if f == cur:
                    indeg[t] -= 1
                    if indeg[t] == 0:
                        queue.append(t)
        return order

    def descendants(self, node_id: str) -> set[str]:
        down: set[str] = set()
        stack = [node_id]
        while stack:
            n = stack.pop()
            for f, t in self.chain.edges:
                if f == n and t not in down:
                    down.add(t)
                    stack.append(t)
        return down

    # ---------- 置信度传播 ----------
    def set_confidence(self, node_id: str, new_conf: float) -> list[tuple[str, float, float]]:
        """设置节点置信度并按拓扑序向下传播。返回 (节点, 旧值, 新值)。"""
        if node_id not in self.chain.nodes:
            return []
        old = self.chain.nodes[node_id].confidence
        self.chain.nodes[node_id].confidence = max(0.0, min(1.0, new_conf))
        changed = [(node_id, old, self.chain.nodes[node_id].confidence)]
        order = self.topological_order()
        idx = order.index(node_id)
        for nid in order[idx + 1:]:
            parents = [f for f, t in self.chain.edges if t == nid]
            if not parents:
                continue
            parent_conf = min(self.chain.nodes[p].confidence for p in parents)
            cur = self.chain.nodes[nid].confidence
            nv = cur * (1.0 - self.alpha * (1.0 - parent_conf))
            if abs(nv - cur) > 1e-6:
                changed.append((nid, cur, nv))
                self.chain.nodes[nid].confidence = nv
        self._version += 1
        return changed

    # ---------- 局部修正 ----------
    def apply_fact_fix(self, node_id: str, new_content: str) -> DiffNode:
        n = self.chain.nodes[node_id]
        old = n.content
        n.content = new_content
        return DiffNode(node_id, ChangeType.CONTENT_CHANGED, old_content=old,
                        new_content=new_content, reason="fact_error：事实内容已更正并标记待核实")

    def insert_before(self, anchor_id: str, new_id: str, content: str) -> DiffNode:
        if new_id in self.chain.nodes:
            raise ValueError(f"节点 {new_id} 已存在")
        self.chain.nodes[new_id] = ReasoningNode(new_id, content, confidence=0.8)
        new_edges, rewired = [], False
        for f, t in self.chain.edges:
            if t == anchor_id and not rewired:
                new_edges.extend([(f, new_id), (new_id, anchor_id)])
                rewired = True
            else:
                new_edges.append((f, t))
        self.chain.edges = new_edges
        # 同步更新 anchor 的 premises 引用，避免"前置边改了、元数据没改"的隐性断裂
        if rewired and anchor_id in self.chain.nodes:
            # 定位被拆开的那条旧前驱边 (old_pred → anchor)
            for f, t in new_edges:
                if t == new_id:          # (旧前驱, 新节点) 这条边
                    old_pred = f
            if old_pred is not None:
                prem = self.chain.nodes[anchor_id].premises
                self.chain.nodes[anchor_id].premises = [
                    new_id if p == old_pred else p for p in prem
                ]
                if old_pred in self.chain.nodes:
                    self.chain.nodes[old_pred].premises = [
                        x for x in self.chain.nodes[old_pred].premises if x != anchor_id]
                self.chain.nodes[new_id].premises = [old_pred]
                # 若 premises 里没显式记过该前驱，则把新节点前置
                if new_id not in self.chain.nodes[anchor_id].premises:
                    self.chain.nodes[anchor_id].premises.insert(0, new_id)
        self._version += 1
        return DiffNode(new_id, ChangeType.ADDED, new_content=content,
                        reason="logic_jump / missing_premise：插入中间推理步骤")

    def mark_redundant(self, node_id: str) -> DiffNode:
        preds = [f for f, t in self.chain.edges if t == node_id]
        succs = [t for f, t in self.chain.edges if f == node_id]
        self.chain.edges = [e for e in self.chain.edges if e[0] != node_id and e[1] != node_id]
        for p in preds:
            for s in succs:
                self.chain.edges.append((p, s))
        old = self.chain.nodes.pop(node_id)
        self._version += 1
        return DiffNode(node_id, ChangeType.REMOVED, old_content=old.content,
                        reason="redundant_step：节点已移除并重连上下游")

    # ---------- 双向校验 ----------
    def forward_check(self) -> list[str]:
        issues: list[str] = []
        reachable: set[str] = set()
        roots = [n for n in self.chain.nodes if not any(t == n for _, t in self.chain.edges)]
        stack = list(roots)
        while stack:
            n = stack.pop()
            reachable.add(n)
            for f, t in self.chain.edges:
                if f == n and t not in reachable:
                    stack.append(t)
        for n in self.chain.nodes:
            if n not in reachable:
                issues.append(f"孤立节点 {n}")
        if len(self.topological_order()) != len(self.chain.nodes):
            issues.append("存在循环依赖")
        return issues

    def reverse_check(self, conclusion_id: str | None = None) -> list[DiffNode]:
        target = conclusion_id or self.chain.conclusion_id
        if not target or target not in self.chain.nodes:
            return []
        issues: list[DiffNode] = []
        visited: set[str] = set()
        stack = [target]
        while stack:
            nid = stack.pop()
            if nid in visited:
                continue
            visited.add(nid)
            node = self.chain.nodes[nid]
            has_in = any(t == nid for _, t in self.chain.edges)
            if node.node_type in ("inference", "conclusion") and not has_in:
                issues.append(DiffNode(
                    nid, ChangeType.BRANCH_SPLIT,
                    reason="逆向校验：该节点无前置前提，结论不可追溯"))
            for f, t in self.chain.edges:
                if t == nid:
                    stack.append(f)
        return issues

    def diff(self, baseline: ReasoningChain) -> DiffReport:
        base_nodes = set(baseline.nodes)
        cur_nodes = set(self.chain.nodes)
        added = cur_nodes - base_nodes
        removed = base_nodes - cur_nodes
        distance = len(added) + len(removed)
        nodes: list[DiffNode] = []
        for nid in added:
            nodes.append(DiffNode(nid, ChangeType.ADDED, new_content=self.chain.nodes[nid].content,
                                  reason="局部修正新增节点"))
        for nid in removed:
            nodes.append(DiffNode(nid, ChangeType.REMOVED, old_content=baseline.nodes[nid].content,
                                  reason="局部修正移除节点"))
        for nid in base_nodes & cur_nodes:
            bn, cn = baseline.nodes[nid], self.chain.nodes[nid]
            if bn.content != cn.content:
                nodes.append(DiffNode(nid, ChangeType.CONTENT_CHANGED,
                                      old_content=bn.content, new_content=cn.content,
                                      reason="节点内容被修正"))
            elif abs(bn.confidence - cn.confidence) > 1e-6:
                nodes.append(DiffNode(nid, ChangeType.CONFIDENCE_SHIFT,
                                      old_confidence=bn.confidence,
                                      new_confidence=cn.confidence,
                                      reason="置信度经拓扑传播后变化"))
        distance += len(set(self.chain.edges) ^ set(baseline.edges))
        return DiffReport(edit_distance=distance, nodes=nodes)

    @property
    def version(self) -> int:
        return self._version
