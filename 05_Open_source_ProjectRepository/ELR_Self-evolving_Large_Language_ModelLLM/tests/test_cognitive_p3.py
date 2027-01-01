"""P3 测试：COG-ELR L0-L4 逻辑验证、碳硅互检、接纳度（只读、不自动合并）。"""

import copy
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from elr_sellm.core.cognitive_loop import build_reasoning_chain  # noqa: E402
from elr_sellm.core.cognitive_loop.chain_adapter import ensure_ple_import_path  # noqa: E402
from elr_sellm.core.logic_verification import (  # noqa: E402
    analyze_stance, compute_acceptance, extract_carbon_steps, verify_chain,
)

ensure_ple_import_path()
from ple_hgrcop.types import ReasoningChain, ReasoningNode  # noqa: E402


def _clean_chain_and_sources():
    """构造通过所有层检查的推理链（合成夹具）。"""
    result = {
        "raw_text": "碳硅协同是什么？",
        "knowledge_grounding": {"chain": [
            {"fact": "碳硅协同是将对立转化为对位的协同方式。",
             "source": "C:/ELR/archive/碳硅协同设计.md"},
            {"fact": "碳硅协同强调和而不同、协同共生。",
             "source": "C:/ELR/archive/碳硅协同设计.md"},
        ], "hops": 1},
        "deep_reasoning": {"extracted_rules": [
            {"rule": "对立可经对位转化为协同", "confidence": 0.72},
        ]},
        "final_response": "碳硅协同强调和而不同，需更新数据并对比新旧结论差异以验证协同效果。",
    }
    info = build_reasoning_chain(result)
    return info.chain, dict(info.sources)


def test_l0_blocks_axiom_violations_and_skips_lower_layers():
    chain, sources = _clean_chain_and_sources()
    # 防御式话术 → 真实>完美 违规，不进入 L1-L4
    rep = verify_chain(chain, sources=sources,
                       carbon_text="虽然缺证据，但整体上是对的")
    assert rep.l0["passed"] is False
    assert any(v["axiom"] == "真实>完美" for v in rep.l0["violations"])
    assert rep.skipped_layers == ["L1", "L2", "L3", "L4"]
    assert rep.l1 == {} and rep.l2 == {}

    # 事实无来源 → 逻辑链可审计违规
    bad_sources = dict(sources)
    bad_sources["R1"] = ""
    rep2 = verify_chain(chain, sources=bad_sources)
    assert rep2.l0["passed"] is False
    assert any(v["code"] == "fact_no_source:R1" for v in rep2.l0["violations"])

    # 只有孤立结论 → 对称破缺违规
    lone = ReasoningChain(
        nodes={"R1": ReasoningNode("R1", "结论：这个方案很好。", confidence=0.9,
                                   node_type="conclusion")},
        edges=[], conclusion_id="R1")
    rep3 = verify_chain(lone)
    assert rep3.l0["passed"] is False
    assert any(v["code"] == "conclusion_only" for v in rep3.l0["violations"])


def test_l1_stance_and_carbon_step_extraction():
    assert analyze_stance("这个逻辑的漏洞可能在前提里") == "探伤"
    assert analyze_stance("虽然数据不足，但整体上是对的") == "辩护"
    assert analyze_stance("这个问题不重要，我们换个话题") == "回避"
    assert analyze_stance("请介绍一下系统架构") == "未识别"

    steps = extract_carbon_steps("因为数据是去年的，所以结论不可靠，而且没考虑风向因素。")
    assert len(steps) == 3
    assert [s.layer for s in steps] == ["fact", "inference", "fact"]
    assert all(s.annotation for s in steps)


def test_l2_l3_findings_and_original_chain_unchanged():
    chain, sources = _clean_chain_and_sources()
    snapshot = {nid: (n.content, n.confidence) for nid, n in chain.nodes.items()}
    carbon = ("碳硅协同是将对立转化为对位的协同方式；"
              "碳硅协同强调和而不同；"
              "所以需更新数据并对比新旧结论差异")
    rep = verify_chain(chain, sources=sources, carbon_text=carbon)
    assert rep.l0["passed"] is True
    assert rep.l2["triangle_ok"] is True
    assert rep.l3["violations"] == []
    assert rep.l4["checks"]["compilable"] and rep.l4["checks"]["verifiable"]
    assert rep.l4["checks"]["traceable"] and rep.l4["serviceable"] is True
    assert rep.alignment["rate"] == 1.0
    assert rep.arbitration_required is False
    # 只读审计：原链未被修改
    assert {nid: (n.content, n.confidence) for nid, n in chain.nodes.items()} == snapshot

    # 结论缺前提 → L2 悬空/无前置
    c2 = copy.deepcopy(chain)
    cid = c2.conclusion_id
    c2.nodes[cid].premises = []
    c2.edges = [e for e in c2.edges if e[1] != cid]
    rep2 = verify_chain(c2, sources=sources)
    assert cid in rep2.l2["nodes_without_premises"]
    assert rep2.l2["triangle_ok"] is False

    # 置信度倒挂 + 循环 → L3 violations
    c3 = copy.deepcopy(chain)
    c3.nodes[c3.conclusion_id].confidence = 0.95  # 前提最低 0.72
    c3.nodes["R3"].premises = list(c3.nodes["R3"].premises) + [c3.conclusion_id]
    c3.edges.append((c3.conclusion_id, "R3"))
    rep3 = verify_chain(c3, sources=sources)
    codes = {v["code"] for v in rep3.l3["violations"]}
    assert "confidence_inversion" in codes
    assert "cycle" in codes

    # 内部矛盾（A 与 ¬A 同时出现）
    c4 = copy.deepcopy(chain)
    c4.nodes["R4"] = ReasoningNode("R4", "数据可用", confidence=1.0, node_type="fact")
    c4.nodes["R5"] = ReasoningNode("R5", "数据不可用", confidence=1.0, node_type="fact")
    s4 = dict(sources); s4["R4"] = "C:/a.md"; s4["R5"] = "C:/b.md"
    rep4 = verify_chain(c4, sources=s4)
    assert any(v["code"] == "contradiction" for v in rep4.l3["violations"])

    # 创意场域豁免 L3
    rep5 = verify_chain(c3, sources=sources, field="创意发散")
    assert rep5.l3["skipped"] is True
    assert rep5.l3["violations"] == []


def test_alignment_conflict_requires_carbon_arbitration():
    chain, sources = _clean_chain_and_sources()
    # 碳基只提到一条事实并得出与硅基不同的结论 → 硅基结论额外，标记仲裁，不自动合并
    carbon = "碳硅协同是将对立转化为对位的协同方式；所以应当彻底放弃这个方案"
    rep = verify_chain(chain, sources=sources, carbon_text=carbon)
    assert rep.alignment["rate"] == 0.5
    assert rep.arbitration_required is True
    assert any(d["type"] == "silicon_extra" and d["layer"] == "conclusion"
               for d in rep.alignment["diffs"])
    assert any("待碳基仲裁" in d["action"] for d in rep.alignment["diffs"])
    # 不自动合并：结论仍是硅基原结论
    assert "彻底放弃" not in chain.nodes[chain.conclusion_id].content

    # 未提供碳基文本时不编造对齐率
    rep_none = verify_chain(chain, sources=sources)
    assert rep_none.alignment["rate"] is None
    assert rep_none.arbitration_required is False


def test_acceptance_formula_labels_with_design_thresholds():
    hi = compute_acceptance(1.0, 1.0, 1.0, 1.0)
    lo = compute_acceptance(0.0, 0.0, 0.0, 0.0)
    mid = compute_acceptance(0.5, 0.5, 0.5, 0.5)
    assert hi["score"] == 1.0 and "可固化" in hi["label"]
    assert lo["score"] == 0.0 and "人工复核" in lo["label"]
    assert "观察" in mid["label"]
    assert "待校准" in hi["thresholds"]["status"]
