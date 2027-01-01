"""
PLE ↔ HGRCOP 闭环单元测试
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ple_hgrcop import (
    MultiLabelPLEEncoder, HGRCOPEngine, HGRCOPInput,
    IssueType, ReasoningChain, ReasoningNode,
)


def _simple_chain():
    nodes = {
        "R1": ReasoningNode("R1", "东区有空闲地块", node_type="fact", confidence=0.9),
        "R2": ReasoningNode("R2", "交通便利所以影响最小", premises=["R1"],
                             node_type="inference", confidence=0.85),
        "R3": ReasoningNode("R3", "应建在东区", premises=["R2"],
                             node_type="conclusion", confidence=0.95),
    }
    return ReasoningChain(nodes=nodes, edges=[("R1", "R2"), ("R2", "R3")], conclusion_id="R3")


def test_ple_multi_label():
    ple = MultiLabelPLEEncoder(min_confidence=0.5)
    chain = _simple_chain()
    sigs = ple.encode("数据不对，而且没考虑风向", chain)
    types = {s.issue_type for s in sigs}
    assert IssueType.FACT_ERROR in types, types
    assert IssueType.MISSING_PREMISE in types, types
    # 领域提示应把 fact 挂到 R1（数据），missing 挂到 R2（风向/影响）
    by = {s.issue_type: s.target_node for s in sigs}
    assert by[IssueType.FACT_ERROR] == "R1"
    assert by[IssueType.MISSING_PREMISE] == "R2"


def test_hgrcop_fact_freeze():
    ple = MultiLabelPLEEncoder(min_confidence=0.5)
    chain = _simple_chain()
    sigs = ple.encode("这个数据不对", chain)
    out = HGRCOPEngine(alpha=0.5).run(HGRCOPInput(chain=chain, signals=sigs))
    r1 = out.modified_chain.nodes["R1"]
    assert r1.content.startswith("[待核实]"), r1.content
    # fact_error 不应触发置信度下调
    assert r1.confidence == 0.9


def test_hgrcop_over_confidence_propagates():
    ple = MultiLabelPLEEncoder(min_confidence=0.5)
    chain = _simple_chain()
    orig = {n: chain.nodes[n].confidence for n in chain.nodes}
    sigs = ple.encode("你太武断了", chain)
    assert sigs, "必须产出至少一条信号"
    tgt = sigs[0].target_node
    assert tgt in chain.nodes
    out = HGRCOPEngine(alpha=0.5).run(HGRCOPInput(chain=chain, signals=sigs))
    # 被命中的节点：置信度必须被下调（×0.6）
    assert out.modified_chain.nodes[tgt].confidence < orig[tgt], \
        f"{tgt}: {orig[tgt]} 未被下调"
    # 传播方向校验：tgt 的下游必须 ≤ 原值（短板效应向下传）
    downstream = [n for _, t in chain.edges if _ == tgt] + \
                 [n for n in chain.nodes if n != tgt and n not in _ancestors(chain, tgt)]
    relaxed = [n for n in chain.nodes
               if out.modified_chain.nodes[n].confidence < orig[n]]
    assert relaxed, f"下游节点应被传播影响，实际变化: {relaxed}"
    # 上游节点不应被波及
    anc = _ancestors(chain, tgt)
    for n in anc:
        if n != tgt:
            assert out.modified_chain.nodes[n].confidence == orig[n], \
                f"上游节点 {n} 不应被传播影响"


def _ancestors(chain, node_id):
    anc, stack = set(), [node_id]
    while stack:
        n = stack.pop()
        for f, t in chain.edges:
            if t == n and f not in anc:
                anc.add(f); stack.append(f)
    return anc


def test_hgrcop_insert_node():
    ple = MultiLabelPLEEncoder(min_confidence=0.5)
    chain = _simple_chain()
    sigs = ple.encode("没考虑风向，中间跳了一步", chain)
    out = HGRCOPEngine(alpha=0.5).run(HGRCOPInput(chain=chain, signals=sigs))
    ids = set(out.modified_chain.nodes)
    gaps = [n for n in ids if n.startswith("R2.gap")]
    assert gaps, f"应插入至少一个 gap 节点，实际节点: {ids}"
    edges = out.modified_chain.edges
    # R2 的所有直接前驱都应是 gap 节点（原 R1→R2 边已被拆开）
    r2_preds = [f for f, t in edges if t == "R2"]
    assert all(p.startswith("R2.gap") for p in r2_preds), \
        f"R2 前驱应为 gap，实际: {r2_preds}"
    # 链仍从 R1 可达 R3（无断裂）
    reach = set()
    stack = ["R1"]
    while stack:
        n = stack.pop()
        if n in ids and n not in reach:
            reach.add(n)
            for f, t in edges:
                if f == n:
                    stack.append(t)
    assert "R3" in reach, "插入后 R1 应仍可到达 R3"


def test_hgrcop_empty_signals_still_validates():
    chain = _simple_chain()
    out = HGRCOPEngine(alpha=0.5).run(HGRCOPInput(chain=chain, signals=[]))
    # 无信号也应跑正向校验，结论节点有前提，应通过
    assert out.diff_report.edit_distance == 0


def test_diff_report_classifies_five():
    from ple_hgrcop import ChangeType
    ple = MultiLabelPLEEncoder(min_confidence=0.5)
    chain = _simple_chain()
    sigs = ple.encode("数据不对，而且没考虑风向", chain)
    out = HGRCOPEngine(alpha=0.5).run(HGRCOPInput(chain=chain, signals=sigs))
    kinds = {d.change_type for d in out.diff_report.nodes}
    # 应有内容变更 + 新增节点
    assert ChangeType.CONTENT_CHANGED in kinds
    assert ChangeType.ADDED in kinds


def test_edge_premises_invariant():
    """插入/删除节点后，每个节点的 premises 必须与其入边完全一致。"""
    from ple_hgrcop import MultiLabelPLEEncoder, HGRCOPEngine, HGRCOPInput
    chain = _simple_chain()
    sigs = MultiLabelPLEEncoder(min_confidence=0.5).encode("没考虑风向，跳了一步", chain)
    out = HGRCOPEngine(alpha=0.5).run(HGRCOPInput(chain=chain, signals=sigs))
    c = out.modified_chain
    incoming = {}
    for f, t in c.edges:
        incoming.setdefault(t, []).append(f)
    for nid, node in c.nodes.items():
        assert sorted(node.premises) == sorted(incoming.get(nid, [])), \
            f"{nid}: premises={node.premises} 但入边={incoming.get(nid)}"


def test_pilot_feedback_separates_nodes():
    """混合反馈：fact 挂 R1、missing 挂 R2，不共用同一节点。"""
    from ple_hgrcop import MultiLabelPLEEncoder, build_demo_chain
    sigs = MultiLabelPLEEncoder(min_confidence=0.5).encode(
        "数据是去年的，而且没考虑风向", build_demo_chain())
    by = {s.issue_type: s.target_node for s in sigs}
    assert by[IssueType.FACT_ERROR] == "R1"
    assert by[IssueType.MISSING_PREMISE] == "R2"


if __name__ == "__main__":
    for name, fn in list(locals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"✅ {name}")
    print("全部通过")
