"""P1 推理链适配：把右脑 process_semantic_task 的结果转成 PLE-HGRCOP 可修正的 ReasoningChain。

只取右脑已产出的、可溯源的内容：
- 事实节点 ← knowledge_grounding.chain（local_lm.kg 多跳事实，必须带来源）
- 推断节点 ← deep_reasoning.extracted_rules（右脑阶段4已有规则；无置信度时用配置占位默认）
- 结论节点 ← final_response
不补充任何右脑没有返回的事实；缺失前提/无内容显式记录在 gaps 中。
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from typing import Any, Dict, List

from .. import cognitive_contract as cc


def ensure_ple_import_path() -> None:
    """把项目内 ple_hgrcop_v1 加入 sys.path（仅在进程内一次）。"""
    # __file__: elr_sellm/core/cognitive_loop/chain_adapter.py
    sellm_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ple_parent = os.path.join(sellm_root, "ple_hgrcop_v1")
    if os.path.isdir(ple_parent) and ple_parent not in sys.path:
        sys.path.insert(0, ple_parent)


ensure_ple_import_path()

from ple_hgrcop.types import ReasoningChain, ReasoningNode  # noqa: E402


@dataclass
class ChainBuildInfo:
    chain: ReasoningChain
    sources: Dict[str, str] = field(default_factory=dict)   # 节点ID → 来源文件（事实节点）
    gaps: List[str] = field(default_factory=list)
    facts_used: int = 0
    inferences_used: int = 0


def _fact_text(item: dict) -> str:
    fact = str(item.get("fact") or "").strip()
    source = str(item.get("source") or "").strip()
    if not fact:
        return ""
    if source:
        name = source.replace("\\", "/").split("/")[-1]
        return f"{fact}（出自《{name}》）"
    return fact


def _rule_text(rule: Any) -> str:
    if isinstance(rule, str):
        return rule.strip()
    if isinstance(rule, dict):
        for k in ("rule", "content", "text", "description", "name"):
            v = rule.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()
    return ""


def _rule_confidence(rule: Any, default: float) -> float:
    if isinstance(rule, dict):
        v = rule.get("confidence")
        if isinstance(v, (int, float)):
            return max(0.0, min(1.0, float(v)))
    return default


def build_reasoning_chain(brain_result: Dict[str, Any], max_facts: int = 6,
                          max_inferences: int = 3) -> ChainBuildInfo:
    """从右脑结果构建最小可修正 DAG。

    拓扑：事实节点(R*) → 推断节点(R*) → 结论节点(R*)；无推断时事实直接支撑结论。
    节点ID统一用 R1、R2…，与 PLE NodeLocator 的显式节点ID规则兼容。
    """
    th = cc.load_thresholds()["thresholds"]["logic_check"]
    fact_conf = float(th["kg_fact_confidence"]["value"])
    default_conf = float(th["default_inference_confidence"]["value"])

    if not isinstance(brain_result, dict):
        return ChainBuildInfo(chain=ReasoningChain(nodes={}, edges=[], conclusion_id=""),
                              gaps=["brain_result 不是字典"])

    raw_text = str(brain_result.get("raw_text") or "").strip()
    final_response = str(brain_result.get("final_response") or "").strip()
    if not final_response:
        deliverable = brain_result.get("deliverable") or {}
        if isinstance(deliverable, dict):
            final_response = str(deliverable.get("final_response") or "").strip()

    nodes: Dict[str, ReasoningNode] = {}
    edges: List[tuple] = []
    sources: Dict[str, str] = {}
    gaps: List[str] = []
    counter = 0

    def next_id() -> str:
        nonlocal counter
        counter += 1
        return f"R{counter}"

    # 1) KG 事实节点（可溯源）
    kg = brain_result.get("knowledge_grounding") or {}
    kg_chain = kg.get("chain") if isinstance(kg, dict) else None
    if not isinstance(kg_chain, list):
        kg_chain = []
    fact_ids: List[str] = []
    seen_facts = set()
    for item in kg_chain:
        if not isinstance(item, dict):
            continue
        fact = str(item.get("fact") or "").strip()
        if not fact:
            continue
        key = (fact, str(item.get("source") or ""))
        if key in seen_facts:
            continue
        seen_facts.add(key)
        nid = next_id()
        nodes[nid] = ReasoningNode(nid, _fact_text(item), confidence=fact_conf,
                                   node_type="fact")
        sources[nid] = str(item.get("source") or "")
        fact_ids.append(nid)
        if len(fact_ids) >= max_facts:
            break
    if not fact_ids:
        gaps.append("无KG事实节点（knowledge_grounding.chain 为空）")

    # 2) 推断节点（右脑阶段4已有规则；不伪造精度）
    deep = brain_result.get("deep_reasoning") or {}
    rules = deep.get("extracted_rules") if isinstance(deep, dict) else None
    if not isinstance(rules, list):
        rules = []
    inference_ids: List[str] = []
    seen_rules = set()
    for rule in rules:
        text = _rule_text(rule)
        if not text or text in seen_rules:
            continue
        seen_rules.add(text)
        nid = next_id()
        nodes[nid] = ReasoningNode(nid, text, premises=list(fact_ids),
                                   confidence=_rule_confidence(rule, default_conf),
                                   node_type="inference")
        for fid in fact_ids:
            edges.append((fid, nid))
        inference_ids.append(nid)
        if len(inference_ids) >= max_inferences:
            break

    # 3) 结论节点
    conclusion_id = ""
    if final_response:
        cid = next_id()
        premises = inference_ids if inference_ids else fact_ids
        nodes[cid] = ReasoningNode(cid, final_response, premises=list(premises),
                                   confidence=default_conf, node_type="conclusion")
        for pid in premises:
            edges.append((pid, cid))
        conclusion_id = cid
        if not premises:
            gaps.append("结论节点无前提（缺事实/推断节点）")
    else:
        gaps.append("无结论内容（final_response 为空）")

    if raw_text:
        # 原始输入只用于命中/溯源，不额外造事实节点，也不混入 sources（仅节点ID→来源）
        pass

    return ChainBuildInfo(
        chain=ReasoningChain(nodes=nodes, edges=edges, conclusion_id=conclusion_id),
        sources=sources, gaps=gaps, facts_used=len(fact_ids),
        inferences_used=len(inference_ids),
    )
