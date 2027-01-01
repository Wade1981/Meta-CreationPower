"""M2 规则内容核验：拿真实事实核对规则结论，而不是只证明"能执行"。

与 formal_compiler 的 _verify 严格区分：
  - _verify：合成"输入为真"的事实，只证明规则可被因果头触发（可执行性）；
  - 本模块：拿 facts.jsonl 里的真实事实核对结论（内容真伪）。

判定三类，证伪优先：
  supported    事实集中存在与该规则结论一致的事实
  refuted      事实集中存在与该规则结论相反的事实
  undetermined 事实集没有任何直接证据 —— 不猜，明确标记为不可判定

保守策略：
  - 只有 supported 才累加 verification_count 并小幅提升 confidence，且上限
    保持编译期上限（0.6），避免未验真的规则被容量闸门永久保护；
  - refuted 直接降级 dormant 并留证；不删除，保留可追溯性；
  - imp 规则需要"前件为真"的断言事实才能核验，事实模型里没有断言，
    因此默认 undetermined（不伪造演绎）。
"""

from __future__ import annotations

import argparse
import json
import os
import time
from typing import Any, Dict, List, Optional, Tuple

from elr_sellm.core_dev.seed_training.edge_learn import _write_json


def _load_facts(path: str) -> Dict[Tuple[str, str], Any]:
    out: Dict[Tuple[str, str], Any] = {}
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
            key = (str(rec.get("subject")), str(rec.get("attr")))
            out[key] = rec.get("value")
    return out


def _truthy(v: Any) -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "y", "是", "真")
    try:
        return float(v) != 0.0
    except (TypeError, ValueError):
        return bool(v)


def _parse(formal: str) -> Tuple[Optional[str], List[str]]:
    formal = str(formal).strip()
    if not formal.endswith(")") or "(" not in formal:
        return None, []
    head, rest = formal.split("(", 1)
    body = rest[:-1]
    parts: List[str] = []
    depth = 0
    cur: List[str] = []
    for ch in body:
        if ch == "(":
            depth += 1
            cur.append(ch)
        elif ch == ")":
            depth -= 1
            cur.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    tail = "".join(cur).strip()
    if tail:
        parts.append(tail)
    return head.strip(), parts


def _judge(rule: Dict[str, Any],
           facts: Dict[Tuple[str, str], Any]) -> Dict[str, Any]:
    """单条规则 → {verdict, evidence, reason}。"""
    head, args = _parse(rule.get("formal_expression", ""))

    if head == "prop" and len(args) == 2:
        subj, prop = args
        own = facts.get((subj, "has_" + prop))
        if own is not None and _truthy(own):
            return {"verdict": "supported",
                    "evidence": "{0}.has_{1}={2}".format(subj, prop, own),
                    "reason": ""}
        if prop.startswith("禁止"):
            opp = facts.get((subj, "has_" + prop[2:]))
            if opp is not None and _truthy(opp):
                return {"verdict": "refuted",
                        "evidence": "{0}.has_{1}={2}".format(subj, prop[2:], opp),
                        "reason": "事实显示该属性成立，与禁止性结论相反"}
        else:
            opp = facts.get((subj, "has_禁止" + prop))
            if opp is not None and _truthy(opp):
                return {"verdict": "refuted",
                        "evidence": "{0}.has_禁止{1}={2}".format(subj, prop, opp),
                        "reason": "事实显示禁止形式成立，与肯定性结论相反"}
        return {"verdict": "undetermined", "evidence": "",
                "reason": "事实集无该 subject 的属性事实"}

    if head == "def" and len(args) == 2:
        concept, definition = args
        val = facts.get((concept, "definition"))
        if val is None:
            return {"verdict": "undetermined", "evidence": "",
                    "reason": "事实集无该概念的定义事实"}
        if str(val) == definition:
            return {"verdict": "supported",
                    "evidence": "{0}.definition={1}".format(concept, val),
                    "reason": ""}
        return {"verdict": "refuted",
                "evidence": "{0}.definition={1}".format(concept, val),
                "reason": "事实定义与规则定义不一致"}

    if head == "imp":
        return {"verdict": "undetermined", "evidence": "",
                "reason": "蕴含规则需要前件为真的断言事实；事实模型不含断言，不做伪造演绎"}

    return {"verdict": "undetermined", "evidence": "",
            "reason": "不支持的表达式形态：{0}".format(head)}


def verify(store_path: str, facts_path: Any, out_path: str,
           max_confidence: float = 0.6,
           apply_store: bool = True) -> Dict[str, Any]:
    if not os.path.exists(store_path):
        return {"ok": False, "reason": "store_missing", "path": store_path}
    with open(store_path, "r", encoding="utf-8") as f:
        store = json.load(f)
    paths = facts_path if isinstance(facts_path, (list, tuple)) else [facts_path]
    facts: Dict[Tuple[str, str], Any] = {}
    for p in paths:
        facts.update(_load_facts(p))
    rules = (store.get("graph", {}) or {}).get("rules", []) or []

    results: List[Dict[str, Any]] = []
    counts = {"supported": 0, "refuted": 0, "undetermined": 0}

    for rd in rules:
        rid = str(rd.get("id"))
        verdict = _judge(rd, facts)
        counts[verdict["verdict"]] += 1
        meta = rd.setdefault("metadata", {})
        meta["verification"] = {
            "verdict": verdict["verdict"],
            "evidence": verdict["evidence"],
            "reason": verdict["reason"],
            "checked_at": int(time.time()),
        }

        if verdict["verdict"] == "supported":
            rd["verification_count"] = int(rd.get("verification_count", 0)) + 1
            rd["confidence"] = round(
                min(max_confidence, float(rd.get("confidence", 0.0)) + 0.05), 4)
            rd["last_verified_at"] = int(time.time())
        elif verdict["verdict"] == "refuted":
            meta["lifecycle"] = "dormant"
            meta["refuted"] = True
            rd["confidence"] = round(
                max(0.2, float(rd.get("confidence", 0.0)) - 0.1), 4)

        results.append({
            "rule_id": rid,
            "formal_expression": rd.get("formal_expression"),
            "lifecycle": meta.get("lifecycle", "active"),
            "verdict": verdict["verdict"],
            "evidence": verdict["evidence"],
            "reason": verdict["reason"],
        })

    if apply_store:
        store["verification"] = {"checked_at": int(time.time()),
                                 "facts_path": [os.path.abspath(p) for p in paths]}
        _write_json(store_path, store)

    report = {
        "ok": True,
        "ts": int(time.time()),
        "store": os.path.abspath(store_path),
        "facts_path": [os.path.abspath(p) for p in paths],
        "rules": len(rules),
        "supported": counts["supported"],
        "refuted": counts["refuted"],
        "undetermined": counts["undetermined"],
        "max_confidence": max_confidence,
        "results": results,
    }
    _write_json(out_path, report)
    return report


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="ELR-SELLM 规则内容核验（真实事实）")
    p.add_argument("--store", default="artifacts/rule_store.json")
    p.add_argument("--facts", nargs="+", default=["artifacts/facts.jsonl"],
                   help="事实文件，可多个（配置/仓库实测/行为探针）")
    p.add_argument("--out", default="artifacts/rule_verification.json")
    p.add_argument("--max-confidence", type=float, default=0.6)
    p.add_argument("--dry-run", action="store_true",
                   help="只出报告，不回写 rule_store.json")
    args = p.parse_args(argv)
    report = verify(args.store, args.facts, args.out,
                    max_confidence=args.max_confidence,
                    apply_store=not args.dry_run)
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report.get("ok") else 3


if __name__ == "__main__":
    raise SystemExit(main())
