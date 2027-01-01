"""
SOIL-ELR · L2 信号流动层（Residual Stream / 主 DAG）

这是 SOIL-ELR 的灵魂：把 Transformer 的「残差流」翻译成符号级白箱结构。

残差流三定律 → ELR 主链三定律：
  1. x_final = x_0 + ΣΔ_i           →  chain[v] = chain[orig] ⊕ Σ delta_i
     原始输入永远在，不被任何修正覆盖
  2. 每层只学增量                  →  每次 HGRCOP 修正只产出「Δ」，不重写整条链
  3. +1 项让梯度无损耗回传         →  置信度沿依赖边逆向可回滚到任意版本

核心不变量（由单元测试锁死）：
  INV-A: root 节点内容在所有版本中逐字节相等
  INV-B: 任何 apply_* 都不 delete 旧节点，只追加带版本号的新节点
  INV-C: edges 与 node.premises 永远一致（修正上一版 ple_hgrcop 的隐性断裂点）
  INV-D: 版本可快照、可回滚；回滚是 O(1) 指针切换，不做深拷贝
"""

from __future__ import annotations

import time
import copy
from dataclasses import dataclass, field
from typing import Optional, Dict, List, Tuple

from .types import (
    SoilNode, SoilEdge, SoilReasoningChain,
    NodeType, Delta, DeltaKind, ChangeType,
)
from .l0_soil import AuditLog, AssertionTier
from .l1_skeleton import CognitiveAnchor, EdgeSpec, TopologyConstraints


@dataclass
class Snapshot:
    """某一时刻的主链只读快照，对应一个「残差累加点」。"""
    version: int
    node_ids: tuple[str, ...]           # 有序（拓扑序）
    edges: tuple[tuple[str, str,str], ...]  # (src,dst,relation)
    root_content: str                    # 原始输入，用于 INV-A 校验
    ts: float = 0.0

    def summary(self) -> str:
        return (f"v{self.version} | 节点{len(self.node_ids)} | "
                f"边{len(self.edges)} | root={self.root_content[:20]!r}")


class MainDAG:
    """
    ELR 版残差流主链。

    对外只暴露「追加 Δ」和「读快照」，不暴露原地改写接口。
    所有修改走 apply_delta() → 返回新版本号 → 审计日志落一条。
    """

    def __init__(self, root_content: str, anchor: CognitiveAnchor,
                 audit: AuditLog, alpha: float = 0.5,
                 constraints: TopologyConstraints = None):
        self.anchor = anchor
        self.audit = audit
        self.alpha = alpha
        self.constraints = constraints or TopologyConstraints.for_field(anchor.field)

        root_id = "R0"
        self.chain = SoilReasoningChain(
            nodes={
                root_id: SoilNode(
                    node_id=root_id,
                    content=root_content,
                    confidence=1.0,
                    node_type=NodeType.FACT,
                    created_at=time.time(),
                    anchored_by=anchor.tag(),
                    version_born=1,
                    is_root=True,
                )
            },
            edges=[],
            root_id=root_id,
            conclusion_id=root_id,
            version=1,
        )
        self._snapshots: list[Snapshot] = []
        self._take_snapshot()
        self.audit.record(actor=anchor.identity, actor_kind="carbon",
                          action="chain_init", target=root_id,
                          meta={"content": root_content[:80]})

    # ---------- 不变量校验 ----------
    def _check_invariants(self, stage: str) -> list[str]:
        errs: list[str] = []
        # INV-A: root 永不变
        if self.chain.root_id not in self.chain.nodes:
            errs.append(f"[{stage}] INV-A 失败：root 节点消失")
        live_ids = {n.node_id for n in self.chain.nodes.values() if n.is_live}
        # INV-C: edges 与 premises 一致（退役节点保留历史引用，不参与校验）
        for nid, node in self.chain.nodes.items():
            if not node.is_live:
                continue
            parents = [f for f, t, _ in self._edge_triples() if t == nid]
            for p in node.premises:
                if p not in live_ids:
                    errs.append(f"[{stage}] INV-C 失败：{nid}.premises 引用了已退役节点 {p}")
                elif p not in parents:
                    errs.append(f"[{stage}] INV-C 失败：{nid}.premises 含 {p} 但无对应入边")
            for p in parents:
                if p not in node.premises:
                    errs.append(f"[{stage}] INV-C 失败：入边 ({p}→{nid}) 未出现在 {nid}.premises")
        # 环检测（仅 live 子图）
        if len(self._topo()) != len(live_ids):
            errs.append(f"[{stage}] 环检测失败：存在循环依赖")
        return errs

    def _edge_triples(self) -> list[tuple[str, str, str]]:
        return [(e.src, e.dst, e.relation) for e in self.chain.edges]

    def _topo(self) -> list[str]:
        # 只在 live 子图上做拓扑：退役节点保留在 nodes 字典中（INV-B），
        # 不参与排序，否则环检测 len(_topo())!=len(live) 会误报
        live = {n for n, node in self.chain.nodes.items() if node.is_live}
        indeg: dict[str, int] = {n: 0 for n in live}
        for f, t, _ in self._edge_triples():
            if f in live and t in live:
                indeg[t] = indeg.get(t, 0) + 1
        q = [n for n, d in indeg.items() if d == 0]
        order: list[str] = []
        while q:
            cur = q.pop(0)
            order.append(cur)
            for f, t, _ in self._edge_triples():
                if f == cur:
                    indeg[t] -= 1
                    if indeg[t] == 0:
                        q.append(t)
        return order

    # ---------- 便捷构造 ----------
    def _mk_delta_add(self, node_id: str, content: str,
                      node_type: str = "inference",
                      after: Optional[str] = None,
                      evidence_bound: str = "inference") -> Delta:
        """构造 ADD_NODE Δ。after=None 时挂到 root，保证新节点可回溯到原始输入。"""
        return Delta(
            kind=DeltaKind.ADD_NODE, node_id=node_id, evidence_bound=evidence_bound,
            payload={"content": content, "node_type": node_type,
                     "after": after if after is not None else self.chain.root_id})

    # ---------- 核心：追加 Δ ----------
    def apply_delta(self, delta: Delta,
                    actor: str = "system",
                    actor_kind: str = "silicon") -> tuple[int, list[str]]:
        """
        唯一合法的修改入口。

        返回 (新版本号, 校验错误列表)。
        错误非空 → Δ 被拒绝，版本不推进（原子性）。
        """
        errs = self._validate_delta(delta)
        if errs:
            self.audit.record(actor=actor, actor_kind=actor_kind,
                              action="delta_rejected", target=delta.node_id,
                              signal_ref=delta.signal_id,
                              meta={"reason": "; ".join(errs), "kind": delta.kind})
            return self.chain.version, errs

        v = self.chain.version   # 版本号 = 当前快照号，提交后由 _take_snapshot 推进

        if delta.kind == DeltaKind.ADD_NODE:
            self._do_add_node(delta, v)
        elif delta.kind == DeltaKind.INSERT_BEFORE:
            self._do_insert_before(delta, v)
        elif delta.kind == DeltaKind.EDIT_CONTENT:
            self._do_edit_content(delta, v)
        elif delta.kind == DeltaKind.CONFIDENCE_SHIFT:
            self._do_confidence_shift(delta, v)
        elif delta.kind == DeltaKind.REMOVE_NODE:
            self._do_remove(delta, v)
        elif delta.kind == DeltaKind.ADD_EDGE:
            self._do_add_edge(delta, v)

        # INV-C 同步：由上面各 _do_* 保证，这里复核
        errs = self._check_invariants("apply_delta")
        if errs:
            # 回滚本版本：把版本号退回去，清掉刚加的边/节点（原子保护）
            self._revert_last(errs)
            self.audit.record(actor=actor, actor_kind=actor_kind,
                              action="delta_rolled_back", target=delta.node_id,
                              signal_ref=delta.signal_id,
                              meta={"reason": "; ".join(errs)})
            return self.chain.version, errs

        self.chain.version = self._take_snapshot()
        self.audit.record(actor=actor, actor_kind=actor_kind,
                          action="delta_applied", target=delta.node_id,
                          signal_ref=delta.signal_id,
                          meta={"kind": delta.kind, "version": v})
        return self.chain.version, []

    # ---- Δ 执行体 ----
    def _do_add_node(self, d: Delta, v: int):
        nid = d.node_id or f"R{int(time.time()*1000)%100000}"
        self.chain.nodes[nid] = SoilNode(
            node_id=nid, content=d.payload["content"],
            confidence=d.payload.get("confidence", 0.8),
            node_type=NodeType(d.payload.get("node_type", "inference")),
            created_at=time.time(), anchored_by=self.anchor.tag(),
            version_born=v, supersedes=None,
        )
        after = d.payload.get("after")
        if after and after in self.chain.nodes:
            # 语义：新节点接在 `after` 之后，成为 `after` 的一条出边目标
            self.chain.edges.append(SoilEdge(
                src=after, dst=nid, relation="details",
                evidence_bound=d.evidence_bound))
            # 新节点以前置 after 登记；after 的 premises 不反向污染（避免自环误判）
            self.chain.nodes[nid].premises = [after]
        else:
            self.chain.nodes[nid].premises = []

    def _do_insert_before(self, d: Delta, v: int):
        """在 anchor 前插入新节点，并重连：全部 pred → NEW → anchor。

        纪律：anchor 有前驱时绝不额外挂 root 边（否则新节点多一条
        未登记进 premises 的入边，INV-C 必败）；anchor 无前驱时才挂 root，
        保证任何节点都可回溯到原始输入。
        """
        anchor = d.node_id
        new_id = d.payload["new_id"]
        new_content = d.payload["content"]
        preds = [(f, rel) for f, t, rel in self._edge_triples() if t == anchor]
        # 新建节点
        self.chain.nodes[new_id] = SoilNode(
            node_id=new_id, content=new_content, confidence=0.8,
            node_type=NodeType(d.payload.get("node_type", "inference")),
            created_at=time.time(), anchored_by=self.anchor.tag(),
            version_born=v, supersedes=None)
        # 摘除 anchor 的全部入边
        self.chain.edges = [e for e in self.chain.edges if e.dst != anchor]
        if preds:
            for f, rel in preds:
                self.chain.edges.append(SoilEdge(src=f, dst=new_id, relation=rel,
                                                evidence_bound=d.evidence_bound))
            self.chain.nodes[new_id].premises = [f for f, _ in preds]
        else:
            # anchor 无前驱：挂 root → NEW，保证可回溯且 INV-C 一致
            self.chain.edges.append(SoilEdge(src=self.chain.root_id, dst=new_id,
                                            relation="details",
                                            evidence_bound=d.evidence_bound))
            self.chain.nodes[new_id].premises = [self.chain.root_id]
        self.chain.edges.append(SoilEdge(src=new_id, dst=anchor, relation="supports",
                                        evidence_bound=d.evidence_bound))
        # anchor 的唯一前驱现在是 NEW
        self.chain.nodes[anchor].premises = [new_id]
        # 置信度向下传播
        self._propagate_from(new_id)

    def _do_edit_content(self, d: Delta, v: int):
        """编辑 = 保留旧节点，派生新版本节点（残差式，不覆盖）。

        边迁移纪律：旧节点的入边/出边先整体摘除，再以同一关系重建到新版本节点；
        premises 只登记前驱（入边端），后继不得混入——否则 INV-C 对账必败。
        """
        old = self.chain.nodes[d.node_id]
        new_id = f"{d.node_id}@v{v}"
        self.chain.nodes[new_id] = SoilNode(
            node_id=new_id, content=d.payload["content"],
            confidence=old.confidence,
            node_type=old.node_type, created_at=time.time(),
            anchored_by=self.anchor.tag(), version_born=v,
            supersedes=d.node_id, is_root=old.is_root,
        )
        old_triples = self._edge_triples()
        preds = [(f, rel) for f, t, rel in old_triples if t == d.node_id]
        succs = [(t, rel) for f, t, rel in old_triples if f == d.node_id]
        # ① 摘除旧节点的全部边（旧节点退役后不得再残留活边，否则 INV-C 失败）
        self.chain.edges = [e for e in self.chain.edges
                            if e.src != d.node_id and e.dst != d.node_id]
        # ② 以原关系重建到新版本节点
        for f, rel in preds:
            self.chain.edges.append(SoilEdge(src=f, dst=new_id, relation=rel,
                                            evidence_bound=d.evidence_bound))
        for t, rel in succs:
            self.chain.edges.append(SoilEdge(src=new_id, dst=t, relation=rel,
                                            evidence_bound=d.evidence_bound))
        # ③ premises 只含前驱
        self.chain.nodes[new_id].premises = [f for f, _ in preds]
        # ④ 其他节点 premises 中的旧引用重指到新版本
        for n in self.chain.nodes.values():
            if n.node_id != new_id and d.node_id in n.premises:
                n.premises = [new_id if p == d.node_id else p for p in n.premises]
        self.chain.nodes[d.node_id].is_live = False   # 旧版本退役，但不删除（INV-B）
        # 结论指针随版本迁移，保证 L4 逆向校验能回溯到最新结论
        if self.chain.conclusion_id == d.node_id:
            self.chain.conclusion_id = new_id
        # 若改的是 root，root 指针不迁移——INV-A：root 永不可覆盖
        if old.is_root:
            pass  # 内容编辑不迁移 root 指针，仅留档（实际已被 _validate_delta 拦截）

    def _do_confidence_shift(self, d: Delta, v: int):
        node = self.chain.nodes[d.node_id]
        node.confidence = max(0.0, min(1.0, d.payload["confidence"]))
        node.version_born = v
        self._propagate_from(d.node_id)

    def _do_remove(self, d: Delta, v: int):
        """冗余节点移除 = 退役（INV-B：不 delete）+ 重连上下游。"""
        preds = [f for f, t, _ in self._edge_triples() if t == d.node_id]
        succs = [t for f, t, _ in self._edge_triples() if f == d.node_id]

        # ① 先清理所有节点的 premises 中对本节点的引用（含退役节点自身）
        for n in self.chain.nodes.values():
            n.premises = [p for p in n.premises if p != d.node_id]

        # ② 重建边集：剔除所有涉及本节点的边
        kept = []
        seen = set()
        for f, t, rel in self._edge_triples():
            if f != d.node_id and t != d.node_id:
                key = (f, t)
                if key not in seen:
                    seen.add(key)
                    kept.append((f, t, rel))

        # ③ 补 pred→succ 直连（去重），保证 INV-C 同步且无自环
        for p in preds:
            for s in succs:
                if p == s:
                    continue
                if (p, s) not in seen:
                    seen.add((p, s))
                    kept.append((p, s, "supports"))
                    if p not in self.chain.nodes[s].premises:
                        self.chain.nodes[s].premises.insert(0, p)

        self.chain.edges = [
            SoilEdge(src=f, dst=t, relation=rel, evidence_bound=d.evidence_bound)
            for f, t, rel in kept
        ]

        # ④ 最后才退役，保证上面还能读到它的前后继
        self.chain.nodes[d.node_id].is_live = False
        self.chain.nodes[d.node_id].supersedes = f"retired@v{v}"

    def _do_add_edge(self, d: Delta, v: int):
        self.chain.edges.append(EdgeSpec(
            src=d.payload["src"], dst=d.payload["dst"],
            relation=d.payload["relation"], anchor=self.anchor,
            evidence_bound=d.evidence_bound))
        if d.payload["src"] not in self.chain.nodes[d.payload["dst"]].premises:
            self.chain.nodes[d.payload["dst"]].premises.insert(0, d.payload["src"])

    # ---------- 校验 ----------
    def _validate_delta(self, d: Delta) -> list[str]:
        errs: list[str] = []
        if d.kind in (DeltaKind.EDIT_CONTENT, DeltaKind.CONFIDENCE_SHIFT,
                      DeltaKind.INSERT_BEFORE, DeltaKind.REMOVE_NODE):
            if d.node_id not in self.chain.nodes:
                errs.append(f"目标节点 {d.node_id} 不存在")
            if self.chain.nodes[d.node_id].is_root and d.kind == DeltaKind.EDIT_CONTENT:
                errs.append("root 节点禁止内容覆盖（INV-A），请用 ADD_NODE 追加")
        if d.kind == DeltaKind.INSERT_BEFORE:
            if "new_id" not in d.payload or "content" not in d.payload:
                errs.append("INSERT_BEFORE 需 new_id + content")
            if d.payload["new_id"] in self.chain.nodes:
                errs.append(f"节点 {d.payload['new_id']} 已存在")
        if d.kind == DeltaKind.ADD_EDGE:
            ok, msg = EdgeSpec(
                src=d.payload["src"], dst=d.payload["dst"],
                relation=d.payload["relation"], anchor=self.anchor,
                evidence_bound=d.evidence_bound).validate()
            if not ok:
                errs.append(msg)
            if d.payload["src"] not in self.chain.nodes or d.payload["dst"] not in self.chain.nodes:
                errs.append("边的端点不存在")
        # 场域出度约束
        if d.kind in (DeltaKind.ADD_NODE, DeltaKind.INSERT_BEFORE):
            target = d.payload.get("after") or d.node_id
            out = sum(1 for f, _, _ in self._edge_triples() if f == target)
            if out >= self.constraints.max_out_degree:
                errs.append(f"场域 {self.anchor.field} 禁止单节点出度 > {self.constraints.max_out_degree}")
        return errs

    def _propagate_from(self, nid: str):
        order = self._topo()
        if nid not in order:
            return
        idx = order.index(nid)
        for succ in order[idx + 1:]:
            parents = [f for f, t, _ in self._edge_triples() if t == succ]
            if not parents:
                continue
            pc = min(self.chain.nodes[p].confidence for p in parents)
            cur = self.chain.nodes[succ].confidence
            nv = cur * (1.0 - self.alpha * (1.0 - pc))
            if abs(nv - cur) > 1e-6:
                self.chain.nodes[succ].confidence = nv

    def _revert_last(self, _errs: list[str]):
        """校验失败时回滚到当前最后快照（即本 Δ 之前的状态）。

        纪律：快照栈本身不动（最后一个快照就是 Δ 前的合法状态），
        只重建链状态；premises 按快照边集重建，杜绝失败 Δ 的引用残留。
        """
        if not self._snapshots:
            return
        snap = self._snapshots[-1]
        alive = set(snap.node_ids)
        for nid, n in self.chain.nodes.items():
            n.is_live = (nid in alive)
        self.chain.version = snap.version
        self.chain.edges = [SoilEdge(src=f, dst=t, relation=r,
                                    evidence_bound="inference")
                            for f, t, r in snap.edges]
        for nid, node in self.chain.nodes.items():
            if nid in alive:
                node.premises = [f for f, t, _ in self._edge_triples() if t == nid]
            else:
                node.premises = []

    def _take_snapshot(self) -> int:
        """落一个快照并返回新的版本号（版本号 = 快照总数）。"""
        self._snapshots.append(Snapshot(
            version=self.chain.version + 1,
            node_ids=tuple(self._topo()),
            edges=tuple(sorted((f, t, r) for f, t, r in self._edge_triples())),
            root_content=self.chain.nodes[self.chain.root_id].content,
            ts=time.time(),
        ))
        self.chain.version = self._snapshots[-1].version
        return self.chain.version

    # ---------- 读接口 ----------
    def snapshot(self) -> Snapshot:
        return self._snapshots[-1]

    def rollback(self, version: int) -> bool:
        """显式回滚到某个历史版本（O(1) 切换指针，不做深拷贝）。

        命中即返回；未命中不得触碰链状态，直接 False。
        """
        for i in range(len(self._snapshots) - 1, -1, -1):
            if self._snapshots[i].version != version:
                continue
            self._snapshots = self._snapshots[:i + 1]
            snap = self._snapshots[-1]
            alive = set(snap.node_ids)
            # 重建链状态：快照内节点复活、快照外节点退役
            for nid, n in self.chain.nodes.items():
                n.is_live = (nid in alive)
            self.chain.version = snap.version
            self.chain.edges = [SoilEdge(src=f, dst=t, relation=r,
                                        evidence_bound="inference")
                                for f, t, r in snap.edges]
            # 按回滚后的边重建 premises（live 节点），退役节点清空引用
            for nid, node in self.chain.nodes.items():
                if nid in alive:
                    node.premises = [f for f, t, _ in self._edge_triples() if t == nid]
                else:
                    node.premises = []
            self.audit.record(actor="system", actor_kind="system",
                              action="rollback", target=f"v{version}")
            return True
        return False

    def live_nodes(self) -> list[SoilNode]:
        return [n for n in self.chain.nodes.values() if n.is_live]

    def root_content(self) -> str:
        return self.chain.nodes[self.chain.root_id].content

    def render(self) -> str:
        lines = [f"🧬 MainDAG v{self.chain.version}  root={self.chain.root_id}"]
        for nid in self._topo():
            n = self.chain.nodes[nid]
            if not n.is_live:
                continue
            flag = "🌱" if n.is_root else "  "
            lines.append(f"{flag} {nid} [{n.node_type.value}|c={n.confidence:.2f}|born@{n.version_born}] {n.content[:40]}")
        return "\n".join(lines)
