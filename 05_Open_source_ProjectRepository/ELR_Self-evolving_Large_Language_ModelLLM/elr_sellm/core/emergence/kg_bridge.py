"""P2 KG 桥接：只读 local_lm.kg 事实 → 涌现学习事件。

边界：本模块只读取右脑 knowledge_grounding.chain（其来源是 local_lm.kg），
把事实注入运行时涌现内核；绝不向 local_lm.kg 写回任何节点/边。
无事实时显式返回 note，不补造（D-01）。
"""

from __future__ import annotations

import hashlib
from typing import Any, Dict, List

from .scenes import LearningScene


def kg_chain_to_learning_items(kg_chain: List[dict], max_facts: int = 6) -> List[dict]:
    items: List[dict] = []
    seen = set()
    for c in kg_chain or []:
        if not isinstance(c, dict):
            continue
        fact = str(c.get("fact") or "").strip()
        if not fact:
            continue
        src = str(c.get("source") or "")
        nid = "kg_" + hashlib.sha1((fact + "|" + src).encode("utf-8")).hexdigest()[:10]
        if nid in seen:
            continue
        seen.add(nid)
        items.append({
            "id": nid, "content": fact, "node_type": "fact",
            "related": ["R0"], "relation": "details", "tag": "kg",
        })
        if len(items) >= max_facts:
            break
    return items


def ingest_brain_result_kg(hub, brain_result: Dict[str, Any],
                           topic: str = "KG事实学习", max_facts: int = 6) -> dict:
    """把右脑结果里的 KG 事实注入涌现 Hub 的学习场景（只读事实，不改事实图谱）。"""
    kg = brain_result.get("knowledge_grounding") if isinstance(brain_result, dict) else None
    chain = kg.get("chain") if isinstance(kg, dict) else None
    items = kg_chain_to_learning_items(chain if isinstance(chain, list) else [],
                                       max_facts=max_facts)
    if not items:
        return {"ingested": [], "count": 0,
                "note": "无KG事实，未注入（D-01 不补造）", "verdict": None}
    scene = LearningScene(hub, topic=topic)
    results = [scene.ingest(item) for item in items]
    return {
        "ingested": [i["id"] for i in items],
        "count": len(items),
        "verdict": results[-1].verdict,
        "scene": scene.scene_id,
        "kernels": len(hub.kernels),
    }
