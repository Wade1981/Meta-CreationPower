"""P1 认知闭环测试：右脑结果 → ReasoningChain → PLE/HGRCOP → DiffReport。"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from elr_sellm.core.cognitive_loop import build_reasoning_chain, run_feedback_loop
from elr_sellm.core.cognitive_loop.chain_adapter import ensure_ple_import_path

ensure_ple_import_path()
from ple_hgrcop.graph import ChangeType  # noqa: E402
from ple_hgrcop.types import IssueType  # noqa: E402


def _brain_result():
    """按 right_brain.process_semantic_task 返回结构构造的夹具（合成内容，标注为夹具）。"""
    return {
        "status": "success",
        "raw_text": "碳硅协同是什么？",
        "knowledge_grounding": {
            "chain": [
                {"hop": 1, "subject": "碳硅协同", "via": "",
                 "fact": "碳硅协同是将对立转化为对位的协同方式。",
                 "source": "C:/ELR/archive/碳硅协同设计.md"},
                {"hop": 1, "subject": "碳硅协同", "via": "",
                 "fact": "碳硅协同强调和而不同、协同共生。",
                 "source": "C:/ELR/archive/碳硅协同设计.md"},
            ],
            "hops": 1,
        },
        "deep_reasoning": {
            "extracted_rules": [{"rule": "对立可经对位转化为协同", "confidence": 0.72}],
            "kg_facts_used": 2,
        },
        "final_response": "碳硅协同强调和而不同，通过分工对位把对立转化为协同。",
    }


def test_build_chain_from_right_brain_result():
    info = build_reasoning_chain(_brain_result())
    chain = info.chain
    # 2 事实 + 1 推断 + 1 结论
    assert info.facts_used == 2
    assert info.inferences_used == 1
    assert len(chain.nodes) == 4
    assert chain.conclusion_id in chain.nodes
    kinds = [n.node_type for n in chain.nodes.values()]
    assert kinds.count("fact") == 2
    assert kinds.count("inference") == 1
    assert kinds.count("conclusion") == 1
    # 事实带来源标注，来源映射完整
    fact_ids = [nid for nid, n in chain.nodes.items() if n.node_type == "fact"]
    for fid in fact_ids:
        assert "出自《碳硅协同设计.md》" in chain.nodes[fid].content
        assert info.sources[fid].endswith("碳硅协同设计.md")
    # 拓扑：事实 → 推断 → 结论
    inf_id = [nid for nid, n in chain.nodes.items() if n.node_type == "inference"][0]
    for fid in fact_ids:
        assert (fid, inf_id) in chain.edges
    assert (inf_id, chain.conclusion_id) in chain.edges
    assert chain.nodes[chain.conclusion_id].premises == [inf_id]
    assert info.gaps == []


def test_feedback_loop_multilabel_and_diff():
    info = build_reasoning_chain(_brain_result())
    chain = info.chain
    original_first = chain.nodes["R1"].content

    res = run_feedback_loop(chain, "R1 数据不对，太武断了，不一定吧")

    issue_types = {s.issue_type for s in res.signals}
    assert IssueType.FACT_ERROR in issue_types
    assert IssueType.OVER_CONFIDENCE in issue_types

    modified = res.output.modified_chain
    # fact_error：保留原文并冻结为[待核实]，不丢原文、不编造新事实
    assert modified.nodes["R1"].content.startswith("[待核实]")
    assert original_first in modified.nodes["R1"].content
    assert any(n.change_type == ChangeType.CONTENT_CHANGED for n in res.output.diff_report.nodes)
    assert any(n.change_type == ChangeType.CONFIDENCE_SHIFT for n in res.output.diff_report.nodes)
    assert res.output.execution_log
    assert any("待核实" in n for n in res.notes)
    # 原始链不被就地修改
    assert chain.nodes["R1"].content == original_first


def test_build_chain_handles_missing_facts_and_empty_result():
    info = build_reasoning_chain({"raw_text": "随便聊聊", "final_response": "好的。"})
    assert info.facts_used == 0
    assert info.chain.conclusion_id != ""
    assert any("无KG事实节点" in g for g in info.gaps)
    assert any("结论节点无前提" in g for g in info.gaps)

    bad = build_reasoning_chain("not-a-dict")
    assert bad.chain.conclusion_id == ""
    assert bad.gaps

    # 无事实链也能跑反馈（不崩、不改原文）
    res = run_feedback_loop(info.chain, "方向偏了，换个角度")
    assert res.signals
    assert res.output.modified_chain is not info.chain
