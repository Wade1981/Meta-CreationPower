"""M2 形式化编译器：统计候选 → 可被因果头执行的 formal_expression。

职责边界（刻意收窄）：
  - 只编译有明确句式模板的「约束句」，且必须能被 CausalReasoningHead 实际执行；
  - n-gram 是术语、共现是语料结构、问答对是对话映射，三者都不编译；
  - 编译出的规则置信度一律 ≤ 0.6：统计分数只是"值得一试"的线索，
    绝不能当 confidence，否则容量闸门会把未验证规则当成高置信永久保护。

模板（与因果头表达式语义严格对齐）：
    若/如果/当 P，则 Q        → imp(P, Q)
    所有/凡是 X 都 是/会 Y     → imp(X, Y)
    X 是指/定义为 Y            → def(X, Y)
    X 必须/应当/需要 Y         → prop(X, Y)
    X 不得/禁止/严禁/不允许 Y  → prop(X, 禁止Y)

验证方式：把规则装入独立 RuleGraph，合成"输入原子为真"的事实，跑
forward_chain；只有该规则确实被触发且产出预期变量，才算 verified。
这只证明"规则可执行"，不证明"规则内容符合世界"——后者需要真实事实集。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

from elr_sellm.core_dev.seed_training.edge_learn import _write_json

try:
    from elr_sellm.core_dev.deep_reasoning_abstractions import (
        Rule, RuleGraph, RuleType, RuleSource,
    )
    from elr_sellm.core_dev.deep_reasoning_causal_head import CausalReasoningHead
    _IMPORT_ERROR = None
except Exception as e:  # pragma: no cover
    Rule = RuleGraph = RuleType = RuleSource = None
    CausalReasoningHead = None
    _IMPORT_ERROR = "{0}: {1}".format(type(e).__name__, e)

_RE_IMP = re.compile(
    r"^(?:若|如果|假如|当|只要)\s*(.+?)\s*[，,]\s*"
    r"(?:那么|则|就)?\s*(.+?)$")
_RE_IMP_NOC0MMA = re.compile(
    r"^(?:若|如果|假如|当|只要)\s*(.+?)\s*那么\s*(.+?)$")
_RE_ALL = re.compile(
    r"^(?:所有|凡是|任何|每一个)\s*(.+?)\s*都?\s*(?:是|会|为|能)\s*(.+?)$")
_RE_DEF = re.compile(r"^(.+?)\s*(?:是指|定义为|指的是|称之为|称为)\s*(.+?)$")
_RE_POS_MODAL = re.compile(r"^(.+?)\s*(?:必须|应当|需要|务必)\s*(.+?)$")
_RE_NEG_MODAL = re.compile(
    r"^(.+?)\s*(?:不得|禁止|严禁|不允许)\s*(.+?)$")

_MAX_CONF = 0.6
_BASE_CONF = 0.4


def _clean_atom(s: str) -> str:
    s = s.strip().strip("。；;！!")
    s = re.sub(r"[，,、]", "", s)
    s = re.sub(r"\s+", "", s)
    return s


def _rule_id(formal: str) -> str:
    return "R-S" + hashlib.sha1(formal.encode("utf-8")).hexdigest()[:8]


def _compile_one(text: str) -> Tuple[Optional[Dict[str, Any]], str]:
    """单句 → (规格, 拒绝原因)。规格含 formal/inputs/outputs/name/template。"""
    s = text.strip().strip("。；;！!")
    if len(s) < 6:
        return None, "too_short"

    m = _RE_IMP.match(s) or _RE_IMP_NOC0MMA.match(s)
    if m:
        guard, concl = _clean_atom(m.group(1)), _clean_atom(m.group(2))
        if guard and concl and "且" not in guard and "或" not in guard:
            return {"formal": "imp({0}, {1})".format(guard, concl),
                    "inputs": [guard], "outputs": [concl],
                    "name": "蕴含：{0}".format(concl[:14]),
                    "template": "imp"}, ""
        return None, "complex_guard"

    m = _RE_ALL.match(s)
    if m:
        subj, pred = _clean_atom(m.group(1)), _clean_atom(m.group(2))
        if subj and pred:
            return {"formal": "imp({0}, {1})".format(subj, pred),
                    "inputs": [subj], "outputs": [pred],
                    "name": "全称蕴含：{0}".format(subj[:14]),
                    "template": "universal"}, ""
        return None, "bad_atom"

    m = _RE_DEF.match(s)
    if m:
        concept, definition = _clean_atom(m.group(1)), _clean_atom(m.group(2))
        if concept and definition and len(concept) <= 20:
            return {"formal": "def({0}, {1})".format(concept, definition),
                    "inputs": [definition], "outputs": [concept],
                    "name": "定义：{0}".format(concept[:12]),
                    "template": "def"}, ""
        return None, "bad_atom"

    m = _RE_NEG_MODAL.match(s)
    if m:
        subj, pred = _clean_atom(m.group(1)), _clean_atom(m.group(2))
        if 2 <= len(subj) <= 20 and pred:
            prop = "禁止" + pred
            return {"formal": "prop({0}, {1})".format(subj, prop),
                    "inputs": [subj], "outputs": ["{0}_has_{1}".format(subj, prop)],
                    "name": "禁止：{0}".format(subj[:12]),
                    "template": "prop_neg"}, ""
        return None, "modal_no_subject"

    m = _RE_POS_MODAL.match(s)
    if m:
        subj, pred = _clean_atom(m.group(1)), _clean_atom(m.group(2))
        if 2 <= len(subj) <= 20 and pred:
            return {"formal": "prop({0}, {1})".format(subj, pred),
                    "inputs": [subj], "outputs": ["{0}_has_{1}".format(subj, pred)],
                    "name": "约束：{0}".format(subj[:12]),
                    "template": "prop_pos"}, ""
        return None, "modal_no_subject"

    return None, "no_template"


def _make_rule(spec: Dict[str, Any], cand: Dict[str, Any],
               confidence: float) -> Any:
    formal = spec["formal"]
    return Rule(
        id=_rule_id(formal),
        type=RuleType.RELATION,
        name=spec["name"],
        formal_expression=formal,
        inputs=list(spec["inputs"]),
        outputs=list(spec["outputs"]),
        description=cand.get("pattern", ""),
        confidence=confidence,
        verification_count=0,
        source=RuleSource.EXTRACTED,
        metadata={
            "origin": "pattern_miner",
            "candidate_type": cand.get("type"),
            "support": cand.get("support"),
            "pmi": cand.get("pmi"),
            "template": spec["template"],
            "compiled_at": int(time.time()),
        },
    )


def _verify(rule: Any) -> Dict[str, Any]:
    """合成事实跑正向链，确认规则真被触发并产出预期变量。"""
    if CausalReasoningHead is None:
        return {"verified": False, "reason": "head_unavailable",
                "derived": [], "trace_steps": 0}
    graph = RuleGraph()
    graph.add_rule(rule)
    head = CausalReasoningHead(rule_graph=graph)
    facts = {atom: True for atom in rule.inputs}
    try:
        head.forward_chain(dict(facts))
    except Exception as e:
        return {"verified": False,
                "reason": "exec_error:{0}".format(type(e).__name__),
                "derived": [], "trace_steps": 0}
    steps = [s for s in head.reasoning_trace.steps if s.rule_id == rule.id]
    derived: List[str] = []
    for s in steps:
        derived.extend(list(s.outputs.keys()))
    verified = bool(steps) and any(o in derived for o in rule.outputs)
    return {"verified": verified,
            "reason": "" if verified else "not_triggered",
            "derived": derived[:6], "trace_steps": len(steps)}


def compile_candidates(candidates_path: str, out_path: str, report_path: str,
                       min_support: int = 2) -> Dict[str, Any]:
    if _IMPORT_ERROR:
        return {"ok": False, "reason": "import_error", "error": _IMPORT_ERROR}
    if not os.path.exists(candidates_path):
        return {"ok": False, "reason": "candidates_missing",
                "path": candidates_path}

    stats: Dict[str, Any] = {
        "input": 0, "compiled": 0, "verified": 0, "unverified": 0,
        "deduped": 0, "skipped_low_support": 0, "skipped_type": 0,
        "rejected": {},
    }
    seen_formal: set = set()
    records: List[Dict[str, Any]] = []

    with open(candidates_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            stats["input"] += 1
            try:
                cand = json.loads(line)
            except ValueError:
                _bump(stats["rejected"], "bad_json")
                continue
            ctype = cand.get("type")
            if ctype != "constraint":
                # 术语/共现/问答对不是规则，明确拒绝而不是硬编
                stats["skipped_type"] += 1
                _bump(stats["rejected"], "{0}_not_rule".format(ctype or "unknown"))
                continue
            if int(cand.get("support", 0)) < min_support:
                stats["skipped_low_support"] += 1
                continue

            spec, reason = _compile_one(str(cand.get("pattern", "")))
            if spec is None:
                _bump(stats["rejected"], reason or "no_template")
                continue
            if spec["formal"] in seen_formal:
                stats["deduped"] += 1
                continue
            seen_formal.add(spec["formal"])

            rule = _make_rule(spec, cand, _BASE_CONF)
            check = _verify(rule)
            if check["verified"]:
                stats["verified"] += 1
            else:
                stats["unverified"] += 1
                rule.confidence = 0.2
            stats["compiled"] += 1
            records.append({
                "v": 1,
                "candidate_type": ctype,
                "source_text": cand.get("pattern", ""),
                "support": cand.get("support"),
                "template": spec["template"],
                "verified": check["verified"],
                "verify_reason": check["reason"],
                "derived": check["derived"],
                "rule": {
                    "id": rule.id, "type": rule.type.value,
                    "name": rule.name,
                    "formal_expression": rule.formal_expression,
                    "inputs": rule.inputs, "outputs": rule.outputs,
                    "description": rule.description,
                    "confidence": rule.confidence,
                    "verification_count": rule.verification_count,
                    "source": rule.source,
                    "metadata": rule.metadata,
                },
            })

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, out_path)

    report = {"ok": True, "ts": int(time.time()),
              "candidates": os.path.abspath(candidates_path),
              "out": os.path.abspath(out_path),
              "min_support": min_support, "max_confidence": _MAX_CONF,
              **stats}
    _write_json(report_path, report)
    return report


def _bump(d: Dict[str, int], key: str) -> None:
    d[key] = d.get(key, 0) + 1


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="ELR-SELLM 形式化编译器（M2 下半）")
    p.add_argument("--candidates", default="artifacts/rules_candidates.jsonl")
    p.add_argument("--out", default="artifacts/compiled_rules.jsonl")
    p.add_argument("--report", default="artifacts/compile_report.json")
    p.add_argument("--min-support", type=int, default=2)
    args = p.parse_args(argv)
    report = compile_candidates(args.candidates, args.out, args.report,
                                args.min_support)
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report.get("ok") else 3


if __name__ == "__main__":
    raise SystemExit(main())
