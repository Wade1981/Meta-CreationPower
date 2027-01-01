"""
试点模拟：社区「垃圾站选址」议事会的一次 PLE → HGRCOP 闭环。

居民反馈："你们说东区影响最小，但这个数据是去年的，而且没考虑风向"
预期：PLE 产出 fact_error(R1) + missing_premise(R2) 两条信号
      HGRCOP：R1 标待核实、R2 前插风向前提节点、置信度传播、差异报告
"""

import json
from ple_hgrcop import MultiLabelPLEEncoder, HGRCOPEngine, HGRCOPInput, build_demo_chain


def pretty(chain) -> str:
    lines = ["推理链："]
    for nid in sorted(chain.nodes):
        n = chain.nodes[nid]
        pre = f"  ← 依赖:{n.premises}" if n.premises else ""
        lines.append(f"  [{nid}] ({n.confidence:.2f}) {n.content}{pre}")
    return "\n".join(lines)


def main():
    print("=" * 68)
    print("🏘️  试点场景：社区垃圾站选址议事会")
    print("=" * 68)

    chain = build_demo_chain()
    print("\n【基线】")
    print(pretty(chain))

    feedback = "你们说东区影响最小，但这个数据是去年的，而且没考虑风向"
    print(f"\n【居民反馈】{feedback}\n")

    # ① PLE 编码
    ple = MultiLabelPLEEncoder(field="deep_analysis", min_confidence=0.5)
    signals = ple.encode(feedback, chain)
    print(f"① PLE 编码 → {len(signals)} 条信号")
    for i, s in enumerate(signals, 1):
        print(f"   {i}. [{s.severity.value}] {s.issue_type.value}"
              f" → {s.target_node or '（全局）'}  (conf={s.confidence:.2f})")
        print(f"      建议：{s.suggestion}")

    # ② HGRCOP 执行
    print("\n② HGRCOP 引擎执行：")
    engine = HGRCOPEngine(alpha=0.6)
    out = engine.run(HGRCOPInput(chain=chain, signals=signals, alpha=0.6))

    for step in out.execution_log:
        print(f"   ▸ [{step.issue_type}] {step.action}  @ {step.target_node}")
        print(f"       {step.detail}")

    print(f"\n【修正后 · 版本 v{out.version}】")
    print(pretty(out.modified_chain))

    print("\n③ 双向校验 & 差异报告：")
    print(out.diff_report.summary())

    audit = {
        "scenario": "社区垃圾站选址议事会",
        "feedback": feedback,
        "version": out.version,
        "signals": [
            {"target": s.target_node, "type": s.issue_type.value,
             "severity": s.severity.value, "conf": round(s.confidence, 3)}
            for s in signals
        ],
        "steps": [{"type": s.issue_type, "action": s.action, "target": s.target_node}
                  for s in out.execution_log],
        "diff": {
            "edit_distance": out.diff_report.edit_distance,
            "node_diffs": [{"id": d.node_id, "type": d.change_type, "reason": d.reason}
                           for d in out.diff_report.nodes],
        },
    }
    with open("pilot_audit.json", "w", encoding="utf-8") as f:
        json.dump(audit, f, ensure_ascii=False, indent=2)
    print("\n✅ 审计日志已写入 pilot_audit.json")


if __name__ == "__main__":
    main()
