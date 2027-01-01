#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SOIL-ELR v0.1 演示：社区议事会「垃圾站选址」闭环

复现 ple_hgrcop_v1 的试点场景，但跑在 SOIL-ELR 六层架构上：
  L0 事实过滤 → L1 锚点约束 → L2 主链残差流（版本化不覆盖）
  → L3 信号编译成 Δ → L4 闭环修正+双向校验 → L5 提议裁决 → L6 涌现观测

居民一句混合反馈：「数据是去年的，而且没考虑风向」
预期：fact_error 挂 R1、missing_premise 挂 R2（各找各的节点），而非共用定位。
"""

import sys, json, datetime
sys.path.insert(0, ".")

from soil_elr import (
    Delta,
    FactGate,
    MainDAG, DeltaCompiler, ClosedLoopEngine, SelfEvolutionEngine,
    EmergenceSurface, CognitiveAnchor, AuditLog, AssertionTier,
)

ANCHOR = CognitiveAnchor(identity="X54", field="deep_analysis",
                         situation="社区议事会·垃圾站选址", persona="居民代表")


def build_initial_chain(dag: MainDAG):
    """初始推理链（同 ple_hgrcop_v1 试点，用 Δ 追加构建，root R0 永不动）。"""
    dag.apply_delta(dag._mk_delta_add("R1", "东区垃圾站运力数据表明，选址东区影响最小",
                                      node_type="fact", after=None),
                    actor="议题发起人", actor_kind="carbon")
    dag.apply_delta(dag._mk_delta_add("R2", "东区人口密集、运输距离短，故影响最小",
                                      node_type="inference", after="R1"),
                    actor="议题发起人", actor_kind="carbon")
    dag.apply_delta(dag._mk_delta_add("R3", "因此垃圾站应建在东区",
                                      node_type="conclusion", after="R2"),
                    actor="议题发起人", actor_kind="carbon")
    dag.chain.conclusion_id = "R3"


def _mk_delta_add(dag, nid, content, node_type, after):
    from soil_elr import Delta, DeltaKind, NodeType
    return Delta(kind=DeltaKind.ADD_NODE, node_id=nid, evidence_bound="inference",
                 payload={"content": content, "node_type": node_type, "after": after})


def main():
    audit = AuditLog()
    dag = MainDAG(root_content="议题：社区垃圾站选址，如何把居民内耗降到最低",
                  anchor=ANCHOR, audit=audit)
    build_initial_chain(dag)

    print("=" * 66)
    print("【初始主链】—— root(R0) 是原始议题，永不可覆盖")
    print("=" * 66)
    print(dag.render())
    print()

    # ---- L0：事实过滤示范 ----
    gate = dag._gate if hasattr(dag, "_gate") else None
    fb = "数据是去年的，而且没考虑风向"
    print("─" * 66)
    print(f"【L0 事实过滤】居民反馈：{fb}")
    g = FactGate().gate(fb, intent="propose_delta")
    print(f"   判定：{g}")
    print()

    # ---- L3/L4：PLE 风格信号 → Δ → 闭环 ----
    # 模拟 MultiLabelPLEEncoder.encode() 的输出（字段与 GuidanceSignal 一致）
    signals = [
        {"target_node": "R1", "issue_type": "fact_error",
         "description": "数据过时：数据是去年的", "suggestion": "核实事实并修正",
         "severity": "high", "confidence": 0.81,
         "_sid": "SIG-001", "_evidence_bound": "inference"},
        {"target_node": "R2", "issue_type": "missing_premise",
         "description": "没考虑风向对居民区的影响", "suggestion": "补充前提节点",
         "severity": "high", "confidence": 0.72,
         "_sid": "SIG-002", "_evidence_bound": "inference"},
    ]

    compiler = DeltaCompiler(gate=FactGate(),
                             constraints=dag.constraints)
    engine = ClosedLoopEngine(dag=dag, compiler=compiler,
                              anchor=ANCHOR, audit=audit)
    print("─" * 66)
    print("【L3 增量编译 + L4 闭环执行】信号按 severity 降序 → Δ → 主链")
    print("─" * 66)
    res = engine.run(signals)
    for line in res.log:
        print("   ", line)
    print()
    print(dag.render())
    print()
    print(res.diff.summary())
    print()

    # ---- INV-A 校验 ----
    print("─" * 66)
    print("【不变量校验】")
    inv = dag._check_invariants("demo_end")
    if inv:
        for e in inv:
            print("   ❌", e)
    else:
        print("   ✅ INV-A/B/C 全部通过")
    print(f"   root 内容一致性：{dag.root_content()!r}")
    print()

    # ---- L5：硅基提议一条规则，代码裁决 ----
    print("─" * 66)
    print("【L5 自演化】奇点先生提议一条「跨场景复用规则」")
    from soil_elr import CandidateDelta, DeltaKind as DK
    cand = CandidateDelta(
        delta=Delta(kind=DK.INSERT_BEFORE, node_id="R2",
                    evidence_bound="inference",
                    payload={"new_id": "R_rule1",
                             "content": "[规则·沉淀] 凡涉居民区选址，必须先列"
                                        "风向/人口密度/运输半径三前提",
                             "node_type": "rule"}),
        proposer="奇点先生(SING-2E8A4C1D9F5B3A07)",
        rationale="同型 missing_premise 已在本场景及企业选址场景重复出现",
        evidence=["SIG-002"],
        observed_gain=0.05,
    )
    ok, reason = SelfEvolutionEngine(dag, audit, dag.constraints).propose(cand)
    print(f"   提议入池：{ok} :: {reason}")
    print()

    # ---- L6：涌现观测 ----
    print("─" * 66)
    print("【L6 涌现判定】")
    surf = EmergenceSurface(dag, audit)
    sig = surf.observe(scene_id="community_trash_2026q4",
                       delta=Delta(kind=DK.INSERT_BEFORE, node_id="R2",
                                   payload={"node_type": "gap"}),
                       accepted=True, prev_nodes=3)
    v = surf.judge(sig)
    print(v.summary())
    print()
    print("─" * 66)
    print(f"📜 审计日志条数：{len(audit)}")
    for e in audit.dump()[:6]:
        print(f"   {e['action']:20s} {e['actor']:28s} target={e['target']}")
    print()
    print("说明：所有阈值（压缩比/跨域次数/自解释覆盖）均为【设计目标/待试点校准】，")
    print("      本演示只证明架构可跑通，不构成涌现已发生的实证。")

    # 落盘
    out = {
        "demo": "community_trash_2026q4",
        "final_version": dag.chain.version,
        "root_preserved": dag.root_content(),
        "live_nodes": [n.node_id for n in dag.live_nodes()],
        "emergence": v.summary().split("\n"),
        "audit_count": len(audit),
        "note": "所有量化阈值为设计目标，待试点校准；不构成已实现事实声明",
    }
    fn = "demo_audit.json"
    with open(fn, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"\n💾 已写入 {fn}")


if __name__ == "__main__":
    main()
