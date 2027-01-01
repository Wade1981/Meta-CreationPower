"""M2 规则准入：编译产物 → RuleGraph（容量闸门 + 生命周期）。

准入条件（全部显式，宁可少收不可放宽）：
  A1 可执行：compiled_rules 记录 verified == True（因果头确实能触发）
  A2 置信度合规：min_confidence <= confidence <= max_confidence
     —— 统计分数不得直接当置信度，>0.6 一律拒收（否则被容量闸门永久保护）
  A3 无一致性告警：该规则不得出现在 contradiction / rule_conflict / cycle 中
  A4 接地：输入的每个原子都能对上事实集里的已知 subject
     —— 接地 → lifecycle=active，参与因果演绎；
     —— 悬空 → lifecycle=dormant，留档但不参与演绎（事实覆盖不足，不是规则错误）

职责边界：准入只决定"是否进图、以什么生命周期进图"，不改写规则内容，
不修改置信度，也不替代后续的真实性验证。
"""

from __future__ import annotations

import argparse
import json
import os
import time
from typing import Any, Dict, List, Optional

from elr_sellm.core_dev.seed_training.edge_learn import _write_json
from elr_sellm.core_dev.seed_training import fact_check

try:
    from elr_sellm.core_dev.deep_reasoning_abstractions import Rule, RuleGraph
    from elr_sellm.core_dev.rule_graph_capacity_gate import RuleGraphCapacityGate
    _IMPORT_ERROR = None
except Exception as e:  # pragma: no cover
    Rule = RuleGraph = RuleGraphCapacityGate = None
    _IMPORT_ERROR = "{0}: {1}".format(type(e).__name__, e)


def _load_records(path: str) -> List[Dict[str, Any]]:
    """读编译产物：保留 verified 等外壳字段，同时取出 rule 主体。"""
    out: List[Dict[str, Any]] = []
    if not os.path.exists(path):
        return out
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            rule = rec.get("rule") if isinstance(rec.get("rule"), dict) else rec
            if not rule.get("id") or not rule.get("formal_expression"):
                continue
            out.append({"verified": bool(rec.get("verified", False)), "rule": rule})
    return out


def _alert_index(report: Dict[str, Any]) -> Dict[str, List[str]]:
    """按 rule_id 汇总一致性告警类别。"""
    idx: Dict[str, List[str]] = {}

    def add(rid: Any, kind: str) -> None:
        if not rid:
            return
        idx.setdefault(str(rid), []).append(kind)

    alerts = report.get("alerts", {}) or {}
    for item in alerts.get("contradiction", []):
        add(item.get("rule_id"), "contradiction")
    for item in alerts.get("rule_conflict", []):
        for rid in item.get("rule_ids", []):
            add(rid, "rule_conflict")
    # 环是按节点集合报的，没有单条 rule_id：环内的规则全部视为不可准入
    for cyc in alerts.get("cycle", []):
        for node in cyc.get("nodes", []):
            for rec_rid in _rules_touching(report, node):
                add(rec_rid, "cycle")
    return idx


def _rules_touching(report: Dict[str, Any], node: str) -> List[str]:
    """由一致性报告反查：哪些规则引用了该节点（用于把环映射回规则）。"""
    hits: List[str] = []
    for rid, kinds in _ALERT_NODE_MAP.get(node, []):
        if rid not in hits:
            hits.append(rid)
    return hits


# _ALERT_NODE_MAP 由 admit() 在调用前填充：node → [(rule_id, None)]
_ALERT_NODE_MAP: Dict[str, List[Any]] = {}


def admit(rules_path: str, facts_path: str, consistency_path: str,
          store_path: str, max_rules: int = 200,
          min_confidence: float = 0.3, max_confidence: float = 0.6,
          require_grounded: bool = False) -> Dict[str, Any]:
    if _IMPORT_ERROR:
        return {"ok": False, "reason": "import_error", "error": _IMPORT_ERROR}
    if not os.path.exists(rules_path):
        return {"ok": False, "reason": "rules_missing", "path": rules_path}

    # 1) 先跑一致性检查，拿到告警；同时刷新 artifacts/consistency_report.json
    consistency = fact_check.check(facts_path, rules_path, consistency_path)
    facts = fact_check._load_facts(facts_path) if os.path.exists(facts_path) else []
    subjects = sorted({str(r.get("subject")) for r in facts if r.get("subject")},
                      key=len, reverse=True)

    records = _load_records(rules_path)

    # 节点 → 规则 反查表（供环告警映射）
    _ALERT_NODE_MAP.clear()
    for rec in records:
        rid = str(rec["rule"]["id"])
        for atom in list(rec["rule"].get("inputs", [])) + \
                list(rec["rule"].get("outputs", [])):
            _ALERT_NODE_MAP.setdefault(str(atom), []).append((rid, None))
    alert_idx = _alert_index(consistency)

    graph = RuleGraph()
    gate = RuleGraphCapacityGate(max_rules=max_rules).attach_to(graph)

    admitted: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []

    for rec in records:
        rule_data = dict(rec["rule"])
        rid = str(rule_data.get("id"))
        conf = float(rule_data.get("confidence", 0.0))
        reason = ""

        if not rec["verified"]:
            reason = "not_executable"
        elif conf < min_confidence:
            reason = "confidence_too_low"
        elif conf > max_confidence:
            reason = "confidence_too_high"
        elif alert_idx.get(rid):
            reason = "consistency_alert:" + ",".join(sorted(set(alert_idx[rid])))

        atoms = [str(a) for a in rule_data.get("inputs", [])] + \
                [str(a) for a in rule_data.get("outputs", [])]
        dangling = [a for a in atoms
                    if fact_check._ground_subject(a, subjects) is None]
        grounded = not dangling

        if not reason and require_grounded and not grounded:
            reason = "not_grounded"

        if reason:
            rejected.append({"rule_id": rid, "reason": reason,
                             "dangling": dangling[:6],
                             "formal_expression": rule_data.get("formal_expression")})
            continue

        rule_data.setdefault("metadata", {})
        rule_data["metadata"]["lifecycle"] = "active" if grounded else "dormant"
        rule_data["metadata"]["admission"] = {
            "admitted_at": int(time.time()),
            "grounded": grounded,
            "dangling_atoms": dangling[:6],
            "criteria": "A1_executable,A2_confidence,A3_no_alert,A4_grounding",
        }
        rule = Rule.from_dict(rule_data)
        added = gate.add_rule(rule)
        admitted.append({
            "rule_id": rid, "added": added,
            "lifecycle": rule_data["metadata"]["lifecycle"],
            "confidence": conf, "grounded": grounded,
            "formal_expression": rule_data.get("formal_expression"),
        })

    store = {
        "v": 1,
        "ts": int(time.time()),
        "rules_path": os.path.abspath(rules_path),
        "facts_path": os.path.abspath(facts_path),
        "max_rules": max_rules,
        "admission": {
            "criteria": {
                "A1_executable": True,
                "A2_confidence": [min_confidence, max_confidence],
                "A3_no_alert": ["contradiction", "rule_conflict", "cycle"],
                "A4_grounding": "active if grounded, dormant otherwise",
                "require_grounded": require_grounded,
            },
            "admitted": admitted,
            "rejected": rejected,
        },
        "graph": graph.to_dict(),
        "gate": gate.get_stats(),
    }
    _write_json(store_path, store)

    active = [a["rule_id"] for a in admitted if a["lifecycle"] == "active"]
    dormant = [a["rule_id"] for a in admitted if a["lifecycle"] == "dormant"]
    report = {
        "ok": True,
        "ts": int(time.time()),
        "rules_path": os.path.abspath(rules_path),
        "store": os.path.abspath(store_path),
        "input": len(records),
        "admitted": len(admitted),
        "active": len(active),
        "dormant": len(dormant),
        "rejected": len(rejected),
        "rejected_reasons": _reasons(rejected),
        "gate": gate.get_stats(),
        "admitted_ids": active + dormant,
    }
    _write_json(os.path.join(os.path.dirname(os.path.abspath(store_path)),
                             "rule_admission_report.json"), report)
    return report


def _reasons(rejected: List[Dict[str, Any]]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for r in rejected:
        key = str(r.get("reason", "unknown")).split(":")[0]
        out[key] = out.get(key, 0) + 1
    return out


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="ELR-SELLM 规则准入（容量闸门 + 生命周期）")
    p.add_argument("--rules", default="artifacts/compiled_rules.jsonl")
    p.add_argument("--facts", default="artifacts/facts.jsonl")
    p.add_argument("--consistency", default="artifacts/consistency_report.json")
    p.add_argument("--store", default="artifacts/rule_store.json")
    p.add_argument("--max-rules", type=int, default=200)
    p.add_argument("--min-confidence", type=float, default=0.3)
    p.add_argument("--max-confidence", type=float, default=0.6)
    p.add_argument("--require-grounded", action="store_true",
                   help="严格模式：悬空规则直接拒收（默认收为 dormant）")
    args = p.parse_args(argv)
    report = admit(args.rules, args.facts, args.consistency, args.store,
                   max_rules=args.max_rules,
                   min_confidence=args.min_confidence,
                   max_confidence=args.max_confidence,
                   require_grounded=args.require_grounded)
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report.get("ok") else 3


if __name__ == "__main__":
    raise SystemExit(main())
