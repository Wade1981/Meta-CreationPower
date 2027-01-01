"""P2 SOIL 持久化：主 DAG 快照导出/导入 + 只追加审计 JSONL + 涌现观察统计落盘。

纪律：
- 导入快照必须重过 INV-A/B/C 与根节点一致性校验，任何违规直接抛错，不带病加载；
- 审计日志 JSONL 只追加、不重写历史行；
- 不修改传入对象；失败不破坏已有文件（原子写）。
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from .. import cognitive_contract as cc

# 注入 SOIL 源码路径（仅进程内一次）
_SELLM_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_SOIL_ROOT = os.path.join(_SELLM_ROOT, "soil_elr_v01", "soil_elr_v0.1")
if os.path.isdir(_SOIL_ROOT) and _SOIL_ROOT not in sys.path:
    sys.path.insert(0, _SOIL_ROOT)

from soil_elr import (  # noqa: E402
    AuditLog, CognitiveAnchor, EmergenceSurface, MainDAG, Snapshot,
)
from soil_elr.l0_soil import AuditEntry  # noqa: E402
from soil_elr.types import NodeType, SoilEdge, SoilNode, SoilReasoningChain  # noqa: E402


class SoilPersistenceError(ValueError):
    """快照/状态校验失败。"""


@dataclass
class SoilState:
    dag: MainDAG
    surface: EmergenceSurface
    audit: AuditLog


def _node_to_dict(n: SoilNode) -> dict:
    return {
        "node_id": n.node_id, "content": n.content, "confidence": n.confidence,
        "node_type": n.node_type.value, "created_at": n.created_at,
        "anchored_by": n.anchored_by, "version_born": n.version_born,
        "supersedes": n.supersedes, "premises": list(n.premises),
        "is_root": n.is_root, "is_live": n.is_live,
    }


def _node_from_dict(d: dict) -> SoilNode:
    return SoilNode(
        node_id=d["node_id"], content=d["content"],
        confidence=float(d.get("confidence", 1.0)),
        node_type=NodeType(d.get("node_type", "inference")),
        created_at=float(d.get("created_at", 0.0)),
        anchored_by=d.get("anchored_by", ""),
        version_born=int(d.get("version_born", 1)),
        supersedes=d.get("supersedes"),
        premises=list(d.get("premises", [])),
        is_root=bool(d.get("is_root", False)),
        is_live=bool(d.get("is_live", True)),
    )


def export_state(dag: MainDAG, surface: Optional[EmergenceSurface],
                 audit: Optional[AuditLog]) -> dict:
    audit = audit or dag.audit
    anchor = dag.anchor
    return {
        "schema_version": cc.SCHEMA_VERSION,
        "kind": "soil_state",
        "saved_at": time.time(),
        "anchor": {
            "identity": anchor.identity, "field": anchor.field,
            "situation": anchor.situation, "persona": anchor.persona,
        },
        "chain": {
            "root_id": dag.chain.root_id,
            "conclusion_id": dag.chain.conclusion_id,
            "version": dag.chain.version,
            "nodes": [_node_to_dict(n) for n in dag.chain.nodes.values()],
            "edges": [
                {"src": e.src, "dst": e.dst, "relation": e.relation,
                 "evidence_bound": e.evidence_bound, "weight": e.weight}
                for e in dag.chain.edges
            ],
        },
        "snapshots": [
            {"version": s.version, "node_ids": list(s.node_ids),
             "edges": [list(t) for t in s.edges], "root_content": s.root_content,
             "ts": s.ts}
            for s in dag._snapshots
        ],
        "audit": [e.to_dict() for e in audit._entries],
        "surface": {
            "delta_pattern_count": dict(surface._delta_pattern_count) if surface else {},
            "scenes": sorted(surface._scenes) if surface else [],
            "th": dict(getattr(surface, "th", {})) if surface else {},
        },
    }


def _audit_from_dict(d: dict) -> AuditEntry:
    return AuditEntry(
        ts=float(d.get("ts", 0.0)),
        actor=d.get("actor", ""), actor_kind=d.get("actor_kind", "system"),
        action=d.get("action", ""), target=d.get("target", ""),
        signal_ref=d.get("signal_ref", ""), meta=dict(d.get("meta", {})),
        entry_id=d.get("id", ""),
    )


def _validate_loaded(dag: MainDAG) -> None:
    errs: List[str] = []
    chain = dag.chain
    if chain.root_id not in chain.nodes:
        errs.append("INV-A 失败：root 节点缺失")
    else:
        root = chain.nodes[chain.root_id]
        if not root.is_root:
            errs.append("INV-A 失败：root 节点 is_root=False")
        for snap in dag._snapshots:
            if snap.root_content != root.content:
                errs.append(f"INV-A 失败：快照 v{snap.version} root 内容与当前不一致")
    # INV-B：旧快照节点不得被删除（只允许退役保留）
    all_ids = set(chain.nodes)
    for snap in dag._snapshots:
        missing = [nid for nid in snap.node_ids if nid not in all_ids]
        if missing:
            errs.append(f"INV-B 失败：快照 v{snap.version} 节点被删除 {missing[:3]}")
    # 快照版本必须与链版本匹配
    if dag._snapshots and dag._snapshots[-1].version != chain.version:
        errs.append("快照末版本与 chain.version 不一致")
    # INV-C 及其他 MainDAG 自身不变量
    errs.extend(dag._check_invariants("load"))
    if errs:
        raise SoilPersistenceError("加载校验失败: " + "; ".join(errs))


def import_state(data: dict) -> SoilState:
    """从 dict 恢复状态；任何校验失败抛 SoilPersistenceError。"""
    if not isinstance(data, dict) or data.get("kind") != "soil_state":
        raise SoilPersistenceError("不是 soil_state 数据")
    if data.get("schema_version") != cc.SCHEMA_VERSION:
        raise SoilPersistenceError(f"schema_version 不匹配: {data.get('schema_version')!r}")

    anchor_d = data.get("anchor") or {}
    try:
        anchor = CognitiveAnchor(
            identity=anchor_d.get("identity", "anonymous"),
            field=anchor_d.get("field", "deep_analysis"),
            situation=anchor_d.get("situation", ""),
            persona=anchor_d.get("persona", ""),
        )
    except Exception as e:
        raise SoilPersistenceError(f"anchor 非法: {e}") from e

    chain_d = data.get("chain") or {}
    try:
        nodes = {d["node_id"]: _node_from_dict(d) for d in chain_d.get("nodes", [])}
        edges = [SoilEdge(src=e["src"], dst=e["dst"], relation=e["relation"],
                          evidence_bound=e.get("evidence_bound", "inference"),
                          weight=float(e.get("weight", 1.0)))
                 for e in chain_d.get("edges", [])]
        root_id = chain_d["root_id"]
        if root_id not in nodes:
            raise SoilPersistenceError("root_id 不在节点集合中")
        chain = SoilReasoningChain(
            nodes=nodes, edges=edges, root_id=root_id,
            conclusion_id=chain_d.get("conclusion_id", root_id),
            version=int(chain_d.get("version", 1)),
        )
        snapshots = [Snapshot(
            version=int(s["version"]), node_ids=tuple(s["node_ids"]),
            edges=tuple(tuple(x) for x in s["edges"]),
            root_content=s["root_content"], ts=float(s.get("ts", 0.0)),
        ) for s in data.get("snapshots", [])]
    except SoilPersistenceError:
        raise
    except Exception as e:
        raise SoilPersistenceError(f"chain/snapshots 非法: {e}") from e

    audit = AuditLog()
    for d in data.get("audit", []):
        audit.append(_audit_from_dict(d))

    # 构造骨架后替换为恢复状态；构造期审计使用临时 AuditLog，不混入恢复审计
    dag = MainDAG(root_content=nodes[root_id].content, anchor=anchor,
                  audit=AuditLog())
    dag.audit = audit
    dag.chain = chain
    dag._snapshots = snapshots or [Snapshot(
        version=chain.version, node_ids=tuple(nodes.keys()),
        edges=tuple((e.src, e.dst, e.relation) for e in edges),
        root_content=nodes[root_id].content, ts=time.time(),
    )]
    _validate_loaded(dag)

    surf_d = data.get("surface") or {}
    surface = EmergenceSurface(dag, audit, thresholds=surf_d.get("th") or {})
    surface._delta_pattern_count = dict(surf_d.get("delta_pattern_count") or {})
    surface._scenes = set(surf_d.get("scenes") or [])
    return SoilState(dag=dag, surface=surface, audit=audit)


def _atomic_write_json(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp_soil_", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class SoilSessionStore:
    """一个目录存放 state.json（原子写）与 audit.jsonl（只追加）。"""

    def __init__(self, directory: str):
        self.directory = directory
        self.state_path = os.path.join(directory, "state.json")
        self.audit_path = os.path.join(directory, "audit.jsonl")

    def save(self, dag: MainDAG, surface: Optional[EmergenceSurface] = None,
             audit: Optional[AuditLog] = None) -> str:
        os.makedirs(self.directory, exist_ok=True)
        audit = audit or dag.audit
        state = export_state(dag, surface, audit)
        _atomic_write_json(self.state_path, state)
        self._append_audit(audit)
        return self.state_path

    def _append_audit(self, audit: AuditLog) -> None:
        existing_ids = set()
        if os.path.isfile(self.audit_path):
            with open(self.audit_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        existing_ids.add(json.loads(line).get("id"))
                    except ValueError:
                        continue
        new_entries = [e for e in audit._entries if e.entry_id not in existing_ids]
        if not new_entries:
            return
        with open(self.audit_path, "a", encoding="utf-8") as f:
            for e in new_entries:
                f.write(json.dumps(e.to_dict(), ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())

    def load(self) -> Optional[SoilState]:
        if not os.path.isfile(self.state_path):
            return None
        with open(self.state_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return import_state(data)

    def export_snapshot_file(self, dag: MainDAG, surface: Optional[EmergenceSurface],
                             audit: Optional[AuditLog], path: str) -> str:
        _atomic_write_json(path, export_state(dag, surface, audit))
        return path

    @staticmethod
    def import_snapshot_file(path: str) -> SoilState:
        with open(path, "r", encoding="utf-8") as f:
            return import_state(json.load(f))
