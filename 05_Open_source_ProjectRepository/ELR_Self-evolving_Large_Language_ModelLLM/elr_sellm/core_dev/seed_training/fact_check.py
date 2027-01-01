"""M2 事实集构建与一致性检查（真实事实 → 规则接地）。

两个入口：
  build：从可审计的真实来源机械抽取事实，写 artifacts/facts.jsonl
         + artifacts/fact_report.json；不做任何推测补全。
  check：加载事实集与 compiled_rules.jsonl，检查五类问题：
         1) 事实冲突：同 subject+attr 出现不同 value
         2) 规则互斥：prop(X,Y) vs prop(X,禁止Y)；def/eq 同键异值
         3) 蕴含环：imp(P,Q) 与 imp(Q,P) 互推；def(X,Y) 与 def(Y,X)
         4) 接地率：规则原子能否对上事实中的已知 subject（对不上=悬空）
         5) 事实矛盾：全接地 prop/def 规则的产出与事实取值相反

职责边界：
  - 事实只做"抽取"，不推断；抽不到就不写（缺失可见，D-01 防伪）；
  - 一致性检查只报问题，不改写规则、不调置信度；
  - "接地"是充分不必要条件：对不上事实只代表事实集覆盖不足，不等于规则错。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

from elr_sellm.core_dev.seed_training.edge_learn import _write_json

_FUNCTORS = {"and", "or", "not", "imp", "eq", "def", "op", "prop", "rel",
             "cooccur"}
_EXPR_RE = re.compile(r"^([a-zA-Z_]\w*)\s*\((.*)\)$", re.S)
_VER_RE = re.compile(r'^__(\w+)__\s*=\s*"([^"]*)"', re.M)


# ============================================================
# 表达式解析（与因果头同构的顶层切分）
# ============================================================

def _split_top_level(s: str) -> List[str]:
    parts: List[str] = []
    depth = 0
    cur: List[str] = []
    for ch in s:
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
    return parts


def parse_formal(formal: str) -> Tuple[Optional[str], List[str]]:
    m = _EXPR_RE.match(str(formal).strip())
    if not m:
        return None, []
    return m.group(1), _split_top_level(m.group(2))


def _atoms(expr: str) -> List[str]:
    """把表达式拆成原子（去掉 and/or/not 等函子），用于接地与环形检测。"""
    expr = str(expr).strip()
    head, args = parse_formal(expr)
    if head is None:
        return [expr] if expr else []
    if head in ("and", "or"):
        out: List[str] = []
        for a in args:
            out.extend(_atoms(a))
        return out
    if head == "not":
        return _atoms(args[0]) if args else []
    if head in _FUNCTORS:
        out = []
        for a in args:
            out.extend(_atoms(a))
        return out
    return [expr]


# ============================================================
# build：真实事实抽取
# ============================================================

def _value_type(v: Any) -> str:
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, float):
        return "float"
    if isinstance(v, str):
        return "str"
    return type(v).__name__


def _flatten(obj: Any, subject: str, source: str, method: str,
             out: List[Dict[str, Any]], depth: int = 0) -> None:
    """只展开标量；dict 递归（最多 2 层）；list 不展开。"""
    if not isinstance(obj, dict):
        return
    for key, val in obj.items():
        if isinstance(val, dict):
            if depth < 2:
                _flatten(val, "{0}.{1}".format(subject, key), source, method,
                         out, depth + 1)
            continue
        if isinstance(val, (list, tuple)) or val is None:
            continue
        out.append({
            "v": 1,
            "subject": subject,
            "attr": str(key),
            "value": val,
            "value_type": _value_type(val),
            "source": "{0}:{1}".format(source, key),
            "method": method,
        })


def _read_json(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _count_lines(path: str) -> int:
    n = 0
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for _ in f:
            n += 1
    return n


def _repo_facts(root: str) -> List[Dict[str, Any]]:
    """仓库实测事实：只读文件系统与已落盘报告，不做任何语义推断。

    测不到的一律记 0 / False（"没有"也是真实事实），不猜。
    """
    out: List[Dict[str, Any]] = []

    def add(subject: str, attr: str, value: Any, source: str) -> None:
        out.append({"v": 1, "subject": subject, "attr": attr,
                    "value": value, "value_type": _value_type(value),
                    "source": "repo:{0}".format(source), "method": "measure"})

    inbox = os.path.join(root, "data", "inbox")
    inbox_files = 0
    inbox_bytes = 0
    if os.path.isdir(inbox):
        for cur, dirs, files in os.walk(inbox):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for name in files:
                if name.startswith("."):
                    continue
                full = os.path.join(cur, name)
                inbox_files += 1
                try:
                    inbox_bytes += os.path.getsize(full)
                except OSError:
                    pass

    manifest = os.path.join(inbox, ".manifest.json")
    manifest_lines = 0
    manifest_files = 0
    if os.path.exists(manifest):
        try:
            data = _read_json(manifest)
            entries = data.get("files", {}) or {}
            manifest_files = len(entries)
            manifest_lines = sum(int(e.get("lines_added", 0))
                                 for e in entries.values())
        except Exception:
            pass

    corpus = os.path.join(root, "seeds_m4", "corpus.txt")
    corpus_lines = _count_lines(corpus) if os.path.exists(corpus) else 0

    seeds_dir = os.path.join(root, "seeds")
    pt_files: List[str] = []
    if os.path.isdir(seeds_dir):
        pt_files = [os.path.join(seeds_dir, n) for n in os.listdir(seeds_dir)
                    if n.endswith(".pt")]
    pt_bytes = 0
    for p in pt_files:
        try:
            pt_bytes += os.path.getsize(p)
        except OSError:
            pass

    compiled = os.path.join(root, "artifacts", "compiled_rules.jsonl")
    compiled_count = _count_lines(compiled) if os.path.exists(compiled) else 0

    store = os.path.join(root, "artifacts", "rule_store.json")
    admitted_count = 0
    if os.path.exists(store):
        try:
            admitted_count = len(_read_json(store).get("graph", {})
                                 .get("rules", []))
        except Exception:
            pass

    peer_dir = os.path.join(root, "exchange", "peer")
    peer_files = 0
    peer_records = 0
    if os.path.isdir(peer_dir):
        for name in os.listdir(peer_dir):
            if not name.endswith(".jsonl"):
                continue
            peer_files += 1
            peer_records += _count_lines(os.path.join(peer_dir, name))

    add("投喂数据", "inbox_files", inbox_files, "data/inbox")
    add("投喂数据", "corpus_lines", corpus_lines, "seeds_m4/corpus.txt")
    add("边缘侧投喂数据", "inbox_files", inbox_files, "data/inbox")
    add("边缘侧投喂数据", "inbox_bytes", inbox_bytes, "data/inbox")
    add("边缘侧投喂数据", "manifest_lines", manifest_lines,
        "data/inbox/.manifest.json")
    add("边缘侧投喂数据", "manifest_files", manifest_files,
        "data/inbox/.manifest.json")
    add("种子权重", "pt_file_count", len(pt_files), "seeds/*.pt")
    add("种子权重", "pt_total_bytes", pt_bytes, "seeds/*.pt")
    add("种子权重", "seed_base_exists",
        os.path.exists(os.path.join(seeds_dir, "seed_base_v1.pt")),
        "seeds/seed_base_v1.pt")
    add("规则", "compiled_count", compiled_count,
        "artifacts/compiled_rules.jsonl")
    add("规则", "admitted_count", admitted_count, "artifacts/rule_store.json")
    add("同伴互蒸记录", "exchange_exists", os.path.isdir(peer_dir),
        "exchange/peer")
    add("同伴互蒸记录", "file_count", peer_files, "exchange/peer")
    add("同伴互蒸记录", "record_count", peer_records, "exchange/peer")
    return out


def build_facts(config_path: str, report_path: str, version_path: str,
                out_path: str, report_out: str,
                extra_path: str = "", repo_root: str = "") -> Dict[str, Any]:
    facts: List[Dict[str, Any]] = []
    sources: List[str] = []
    errors: List[str] = []

    if config_path and os.path.exists(config_path):
        try:
            cfg = _read_json(config_path)
            _flatten(cfg, "seed", os.path.basename(config_path), "config", facts)
            sources.append(os.path.abspath(config_path))
        except Exception as e:
            errors.append("config:{0}: {1}".format(type(e).__name__, e))
    elif config_path:
        errors.append("config_missing: {0}".format(config_path))

    if report_path and os.path.exists(report_path):
        try:
            rep = _read_json(report_path)
            _flatten(rep, "seed_base_v1", os.path.basename(report_path),
                     "report", facts)
            sources.append(os.path.abspath(report_path))
        except Exception as e:
            errors.append("report:{0}: {1}".format(type(e).__name__, e))
    elif report_path:
        errors.append("report_missing: {0}".format(report_path))

    if version_path and os.path.exists(version_path):
        try:
            with open(version_path, "r", encoding="utf-8") as f:
                text = f.read()
            for attr, val in _VER_RE.findall(text):
                facts.append({
                    "v": 1, "subject": "elr_sellm", "attr": attr,
                    "value": val, "value_type": "str",
                    "source": "{0}:__{1}__".format(
                        os.path.basename(version_path), attr),
                    "method": "source",
                })
            sources.append(os.path.abspath(version_path))
        except Exception as e:
            errors.append("version:{0}: {1}".format(type(e).__name__, e))
    elif version_path:
        errors.append("version_missing: {0}".format(version_path))

    # 人工 curated 事实（可选）：同 fact 结构 JSONL
    if extra_path:
        if not os.path.exists(extra_path):
            errors.append("extra_missing: {0}".format(extra_path))
        else:
            try:
                n0 = len(facts)
                with open(extra_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        rec = json.loads(line)
                        if not rec.get("subject") or not rec.get("attr"):
                            continue
                        rec.setdefault("v", 1)
                        rec.setdefault("value_type", _value_type(rec.get("value")))
                        rec.setdefault("method", "curated")
                        facts.append(rec)
                sources.append(os.path.abspath(extra_path))
                if len(facts) == n0:
                    errors.append("extra_empty: {0}".format(extra_path))
            except Exception as e:
                errors.append("extra:{0}: {1}".format(type(e).__name__, e))

    # 仓库实测事实（可选）：文件系统实读，测不到记 0/False
    if repo_root:
        if not os.path.isdir(repo_root):
            errors.append("repo_missing: {0}".format(repo_root))
        else:
            facts.extend(_repo_facts(repo_root))
            sources.append(os.path.abspath(repo_root) + " (measure)")

    # 去重（subject+attr+value 相同视为重复）与冲突检测
    by_key: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for rec in facts:
        by_key.setdefault((rec["subject"], rec["attr"]), []).append(rec)

    conflicts: List[Dict[str, Any]] = []
    unique: List[Dict[str, Any]] = []
    for key, recs in by_key.items():
        values: List[str] = []
        for r in recs:
            sig = json.dumps(r["value"], ensure_ascii=False, sort_keys=True)
            if sig not in values:
                values.append(sig)
        if len(values) > 1:
            conflicts.append({
                "subject": key[0], "attr": key[1],
                "values": [json.loads(v) for v in values],
                "sources": [r["source"] for r in recs],
            })
        unique.append(recs[0])

    unique.sort(key=lambda r: (r["subject"], r["attr"]))
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for rec in unique:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, out_path)

    by_subject: Dict[str, int] = {}
    for rec in unique:
        by_subject[rec["subject"]] = by_subject.get(rec["subject"], 0) + 1
    report = {
        "ok": not conflicts and not errors,
        "ts": int(time.time()),
        "out": os.path.abspath(out_path),
        "facts": len(unique),
        "by_subject": by_subject,
        "conflicts": conflicts,
        "sources": sources,
        "errors": errors,
    }
    _write_json(report_out, report)
    return report


# ============================================================
# check：一致性检查
# ============================================================

def _load_facts(path: str) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def _load_rules(path: str) -> List[Dict[str, Any]]:
    """兼容两种记录：编译产物外壳 {rule:{...}} 与裸规则 {...}"""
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
            if rule.get("formal_expression"):
                out.append(rule)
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


def _ground_subject(atom: str, subjects: List[str]) -> Optional[str]:
    """按最长已知 subject 前缀接地；"X_has_Y" 取 X 段。"""
    atom = str(atom).strip()
    for s in subjects:
        if atom == s or atom.startswith(s + "_has_") or atom.startswith(s):
            return s
    return None


def check(facts_path: str, rules_path: str, out_path: str) -> Dict[str, Any]:
    facts = _load_facts(facts_path) if os.path.exists(facts_path) else []
    rules = _load_rules(rules_path)

    fact_map: Dict[Tuple[str, str], Any] = {}
    fact_conflicts: List[Dict[str, Any]] = []
    per_key: Dict[Tuple[str, str], List[Any]] = {}
    for rec in facts:
        key = (str(rec.get("subject")), str(rec.get("attr")))
        per_key.setdefault(key, []).append(rec.get("value"))
    for key, vals in per_key.items():
        sigs = {json.dumps(v, ensure_ascii=False, sort_keys=True) for v in vals}
        if len(sigs) > 1:
            fact_conflicts.append({"subject": key[0], "attr": key[1],
                                   "values": list(vals)})
        fact_map[key] = vals[0]

    subjects = sorted({str(r.get("subject")) for r in facts if r.get("subject")},
                     key=len, reverse=True)

    rule_conflicts: List[Dict[str, Any]] = []
    cycles: List[Dict[str, Any]] = []
    contradictions: List[Dict[str, Any]] = []
    dangling: List[Dict[str, Any]] = []

    prop_by_subject: Dict[str, List[Tuple[str, str, str]]] = {}
    def_by_key: Dict[str, List[Tuple[str, str, str]]] = {}
    eq_by_key: Dict[str, List[Tuple[str, str, str]]] = {}
    imp_by_guard: Dict[str, List[Tuple[str, str, str]]] = {}

    for rule in rules:
        rid = str(rule.get("id") or "")
        formal = str(rule.get("formal_expression") or "")
        head, args = parse_formal(formal)
        outputs = [str(o) for o in (rule.get("outputs") or [])]
        inputs = [str(i) for i in (rule.get("inputs") or [])]

        # 4) 接地率（只看参与推理的变量：inputs/outputs；
        #    prop 的属性参数、def 的定义文本不是可接地变量）
        for atom in sorted(set(inputs + outputs)):
            if not atom or atom in _FUNCTORS:
                continue
            if _ground_subject(atom, subjects) is None:
                dangling.append({"rule_id": rid, "atom": atom,
                                 "formal_expression": formal})

        if head == "prop" and len(args) == 2:
            subj, prop = args
            prop_by_subject.setdefault(subj, []).append((rid, prop, formal))
            out_var = outputs[0] if outputs else "{0}_has_{1}".format(subj, prop)
            known = _ground_subject(subj, subjects)
            if known is not None:
                # 5) 事实矛盾：事实说"有 禁止Y"，规则要求"有 Y"
                bad_key = (known, "has_禁止" + prop)
                if bad_key in fact_map and _truthy(fact_map[bad_key]):
                    contradictions.append({
                        "rule_id": rid, "kind": "prop_vs_fact",
                        "rule": out_var,
                        "fact": "{0}.{1}={2}".format(known, bad_key[1],
                                                     fact_map[bad_key]),
                    })
                pos_key = (known, "has_" + prop)
                if pos_key in fact_map and not _truthy(fact_map[pos_key]):
                    contradictions.append({
                        "rule_id": rid, "kind": "prop_vs_fact",
                        "rule": out_var,
                        "fact": "{0}.{1}={2}".format(known, pos_key[1],
                                                     fact_map[pos_key]),
                    })

        elif head == "def" and len(args) == 2:
            concept, definition = args
            def_by_key.setdefault(concept, []).append((rid, definition, formal))
            known = _ground_subject(concept, subjects)
            if known is not None:
                fact_def = fact_map.get((known, "definition"))
                if fact_def is not None and str(fact_def) != definition:
                    contradictions.append({
                        "rule_id": rid, "kind": "def_vs_fact",
                        "rule": "{0}={1}".format(concept, definition),
                        "fact": "{0}.definition={1}".format(known, fact_def),
                    })

        elif head == "eq" and len(args) == 2:
            eq_by_key.setdefault(args[0], []).append((rid, args[1], formal))

        elif head == "imp" and len(args) == 2:
            imp_by_guard.setdefault(args[0], []).append((rid, args[1], formal))

    # 2) 规则互斥
    for subj, items in prop_by_subject.items():
        pos = {p for _, p, _ in items}
        neg = {p[2:] for _, p, _ in items if p.startswith("禁止")}
        for p in sorted(pos & neg):
            ids = [rid for rid, prop, _ in items if prop in (p, "禁止" + p)]
            rule_conflicts.append({
                "kind": "prop_negated", "subject": subj, "property": p,
                "rule_ids": ids,
                "detail": "prop({0}, {1}) 与 prop({0}, 禁止{1}) 互斥".format(subj, p),
            })
    for concept, items in def_by_key.items():
        sigs = {d for _, d, _ in items}
        if len(sigs) > 1:
            rule_conflicts.append({
                "kind": "def_ambiguous", "subject": concept,
                "rule_ids": [rid for rid, _, _ in items],
                "detail": "同一概念存在 {0} 种不同定义".format(len(sigs)),
                "definitions": sorted(sigs),
            })
    for lhs, items in eq_by_key.items():
        sigs = {r for _, r, _ in items}
        if len(sigs) > 1:
            rule_conflicts.append({
                "kind": "eq_ambiguous", "subject": lhs,
                "rule_ids": [rid for rid, _, _ in items],
                "detail": "同一左侧存在 {0} 个不同右侧".format(len(sigs)),
                "right": sorted(sigs),
            })
    for guard, items in imp_by_guard.items():
        concls = {c for _, c, _ in items}
        pos = {c for c in concls if not c.startswith("not(")}
        neg = {c[5:-1] for c in concls if c.startswith("not(") and c.endswith(")")}
        for c in sorted(pos & neg):
            rule_conflicts.append({
                "kind": "imp_negated", "subject": guard,
                "rule_ids": [rid for rid, cc, _ in items
                             if cc in (c, "not({0})".format(c))],
                "detail": "同一前件推出 {0} 与其否定".format(c),
            })

    # 3) 环形：imp 与 def 两个方向
    edges: Dict[str, set] = {}
    for guard, items in imp_by_guard.items():
        nodes = _nodes(guard)
        for _, concl, _ in items:
            for c in _nodes(concl):
                for n in nodes:
                    edges.setdefault(n, set()).add(c)
    for concept, items in def_by_key.items():
        for _, definition, _ in items:
            # 只加 concept → definition 单指向：
            # 仅当另有 def(definition, concept) 时才构成真正的互定义环
            edges.setdefault(concept, set()).add(definition)

    seen_cycles: set = set()
    for node in list(edges.keys()):
        start = node
        stack: List[Tuple[str, List[str]]] = [(start, [start])]
        while stack:
            cur, path = stack.pop()
            for nxt in edges.get(cur, ()):
                if nxt == start and len(path) > 1:
                    key = tuple(sorted(set(path)))
                    if key not in seen_cycles:
                        seen_cycles.add(key)
                        cycles.append({"path": path + [start],
                                       "nodes": sorted(set(path))})
                elif nxt not in path and len(path) < 8:
                    stack.append((nxt, path + [nxt]))

    report = {
        "ok": not (fact_conflicts or rule_conflicts or cycles or contradictions),
        "ts": int(time.time()),
        "facts_path": os.path.abspath(facts_path) if facts_path else "",
        "rules_path": os.path.abspath(rules_path) if rules_path else "",
        "counts": {
            "facts": len(facts), "subjects": len(subjects),
            "rules": len(rules),
        },
        "alerts": {
            "fact_conflict": fact_conflicts,
            "rule_conflict": rule_conflicts,
            "cycle": cycles,
            "contradiction": contradictions,
            "dangling": dangling,
        },
        "summary": {
            "fact_conflict": len(fact_conflicts),
            "rule_conflict": len(rule_conflicts),
            "cycle": len(cycles),
            "contradiction": len(contradictions),
            "dangling_atoms": len(dangling),
        },
    }
    _write_json(out_path, report)
    return report


def _nodes(expr: str) -> List[str]:
    expr = str(expr).strip()
    head, args = parse_formal(expr)
    if head == "not" and args:
        return _nodes(args[0])
    if head in ("and", "or"):
        out: List[str] = []
        for a in args:
            out.extend(_nodes(a))
        return out
    return [expr]


# ============================================================
# CLI
# ============================================================

def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="ELR-SELLM 事实集构建与一致性检查（M2 下半）")
    sub = p.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="从真实来源抽取事实")
    b.add_argument("--config", default="seeds/seed_config.json")
    b.add_argument("--report", default="seeds/seed_base_v1_report.json")
    b.add_argument("--version", default="elr_sellm/__init__.py")
    b.add_argument("--extra", default="", help="人工 curated 事实 JSONL（可选）")
    b.add_argument("--repo-root", default="",
                   help="仓库根目录：追加文件系统实测事实（可选）")
    b.add_argument("--out", default="artifacts/facts.jsonl")
    b.add_argument("--report-out", default="artifacts/fact_report.json")

    c = sub.add_parser("check", help="事实集与规则集一致性检查")
    c.add_argument("--facts", default="artifacts/facts.jsonl")
    c.add_argument("--rules", default="artifacts/compiled_rules.jsonl")
    c.add_argument("--out", default="artifacts/consistency_report.json")

    args = p.parse_args(argv)
    if args.cmd == "build":
        rep = build_facts(args.config, args.report, args.version,
                          args.out, args.report_out, args.extra,
                          args.repo_root)
    else:
        rep = check(args.facts, args.rules, args.out)
    print(json.dumps(rep, ensure_ascii=False))
    return 0 if rep.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
