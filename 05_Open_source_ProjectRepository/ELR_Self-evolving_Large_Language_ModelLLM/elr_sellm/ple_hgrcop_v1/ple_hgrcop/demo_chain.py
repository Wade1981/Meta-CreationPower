"""
试点场景：某社区「垃圾站选址」议事会的推理链。

基线链：东区交通便利(R1) → 影响最小(R2) → 应建东区(R3)
漏洞：R1 数据可能陈旧 + 未考虑风向（对应居民反馈）
"""

from .types import ReasoningNode, ReasoningChain


def build_demo_chain() -> ReasoningChain:
    nodes = {
        "R1": ReasoningNode("R1", "东区现有空闲地块，交通便利，适合作为垃圾站选址",
                             node_type="fact", confidence=0.9),
        "R2": ReasoningNode("R2", "交通便利意味着运输成本低、对居民影响最小",
                             premises=["R1"], node_type="inference", confidence=0.85),
        "R3": ReasoningNode("R3", "因此垃圾站应建在东区",
                             premises=["R2"], node_type="conclusion", confidence=0.95),
    }
    edges = [("R1", "R2"), ("R2", "R3")]
    return ReasoningChain(nodes=nodes, edges=edges, conclusion_id="R3")
