"""Edge 规律挖掘层（M2）：从语料中提取可读的统计规律。

产出两份文件：
  artifacts/patterns.json          —— n-gram / 搭配 / 问答对 / 约束句，供人看
  artifacts/rules_candidates.jsonl —— 候选规则，供规则门控（因果头 + 容量门控）消费

方法边界（刻意保守）：
  纯统计，只做频次与 PMI 共现度量，不训练、不调用 LLM、不做语义理解。
  中文按字切分，英文/数字按词切分——因此产出的 n-gram 是"高频字串"，
  不是"词"。它适合发现语料里反复出现的结构，不适合直接当知识使用。
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import time
from collections import Counter
from typing import Any, Dict, Iterable, List, Optional, Tuple

from elr_sellm.core_dev.seed_training.edge_learn import _write_json

_RE_TOKEN = re.compile(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]")
_RE_CJK = re.compile(r"[\u4e00-\u9fff]")
_RE_QA = re.compile(r"^\s*(?:问|Q|q)\s*[:：]\s*(.+?)\s*(?:答|A|a)\s*[:：]\s*(.+)$")
_RE_QA_Q = re.compile(r"^\s*(?:问|Q|q)\s*[:：]\s*(.+)$")
_RE_QA_A = re.compile(r"^\s*(?:答|A|a)\s*[:：]\s*(.+)$")
_RE_MODAL = re.compile(r"(必须|禁止|应当|不得|需要|务必|严禁|只允许|不允许)")
_RE_MARKER = re.compile(r"^\s*(?:问|答|Q|q|A|a)\s*[:：]\s*")


def _mixed(tokens: List[str]) -> bool:
    """中英混排的窗口（多由问答标记导致）不作为规律候选。"""
    has_cjk = any(_RE_CJK.match(t) for t in tokens)
    has_latin = any(not _RE_CJK.match(t) for t in tokens)
    return has_cjk and has_latin


def _looks_code(s: str) -> bool:
    """代码片段与命令行不作为自然语言规律。"""
    if any(ch in s for ch in "{}`|<>"):
        return True
    if s.startswith(("- [", "* [", "#!")):
        return True
    return any(k in s for k in ("if ", "def ", "f\"", "msg += ", "=="))


def _cjk_ratio(s: str) -> float:
    if not s:
        return 0.0
    return sum(1 for ch in s if _RE_CJK.match(ch)) / len(s)


def _score(pmi: float, count: int) -> float:
    """显著性：兼顾共现强度与出现频次，避免只挑低频长串。"""
    return pmi * math.log2(2 + count)


def _tokenize(line: str) -> List[str]:
    return _RE_TOKEN.findall(line)


def _join(tokens: Iterable[str]) -> str:
    parts = list(tokens)
    if parts and all(_RE_CJK.match(p) for p in parts):
        return "".join(parts)
    return " ".join(parts)


def _ngram_counter(lines: List[str], n: int) -> Counter:
    counter: Counter = Counter()
    for line in lines:
        toks = _tokenize(line)
        if len(toks) < n:
            continue
        for i in range(len(toks) - n + 1):
            win = toks[i:i + n]
            if _mixed(win):
                continue
            counter[_join(win)] += 1
    return counter


def _pmi(count_g: int, parts: List[int], total: int) -> float:
    """整组独立假设下的点互信息（bit）。"""
    if count_g <= 0 or total <= 0 or any(p <= 0 for p in parts):
        return 0.0
    p_g = count_g / total
    p_ind = 1.0
    for p in parts:
        p_ind *= p / total
    return math.log2(p_g / p_ind)


def _discover_terms(counts: Dict[int, Counter], uni: Counter, total: int,
                    min_count: int, min_n: int, max_n: int,
                    min_pmi: float, top_terms: int) -> List[Dict[str, Any]]:
    """先发现"术语"，再做术语级共现——避免字级搭配的噪声。"""
    terms: List[Dict[str, Any]] = []
    for n in range(max(2, min_n), max_n + 1):
        for text, c in counts[n].items():
            if c < min_count:
                continue
            toks = _tokenize(text)
            if len(toks) != n or not all(_RE_CJK.match(t) for t in toks):
                continue
            pmi = _pmi(c, [uni[t] for t in toks], total)
            if pmi < min_pmi:
                continue
            terms.append({"text": text, "count": c,
                          "pmi": round(pmi, 4),
                          "score": round(_score(pmi, c), 4)})
    terms.sort(key=lambda x: (-x["score"], -x["count"], x["text"]))
    return terms[:top_terms]


def _pairs_by_terms(lines: List[str], terms: List[Dict[str, Any]],
                    window_chars: int = 12,
                    min_pair_count: int = 3) -> List[Dict[str, Any]]:
    """术语级共现：最长匹配切分后统计同句内（字符距离受限）的术语对。"""
    if not terms:
        return []
    term_score = {t["text"]: t["score"] for t in terms}
    by_first: Dict[str, List[str]] = {}
    for t in sorted(term_score, key=lambda x: (-len(x), -term_score[x])):
        by_first.setdefault(t[0], []).append(t)

    term_count: Counter = Counter()
    pair_count: Counter = Counter()
    total_hits = 0
    for line in lines:
        # 收集所有匹配，再按「长优先、得分优先」消解重叠
        cands = [(i, t) for i in range(len(line))
                 for t in by_first.get(line[i], ())
                 if line.startswith(t, i)]
        cands.sort(key=lambda x: (-len(x[1]), -term_score[x[1]], x[0]))
        used = bytearray(len(line))
        hits: List[Tuple[int, str]] = []
        for pos, t in cands:
            if any(used[pos:pos + len(t)]):
                continue
            for k in range(pos, pos + len(t)):
                used[k] = 1
            hits.append((pos, t))
            term_count[t] += 1
            total_hits += 1
        hits.sort()
        for p in range(len(hits)):
            for q in range(p + 1, len(hits)):
                if hits[q][0] - hits[p][0] > window_chars:
                    break
                a, b = hits[p][1], hits[q][1]
                if a != b:
                    pair_count[(a, b)] += 1

    out: List[Dict[str, Any]] = []
    for (a, b), c in pair_count.items():
        if c < min_pair_count or total_hits <= 0:
            continue
        pmi = _pmi(c, [term_count[a], term_count[b]], total_hits)
        out.append({"a": a, "b": b, "count": c,
                    "pmi": round(pmi, 4),
                    "score": round(_score(pmi, c), 4)})
    out.sort(key=lambda x: (-x["score"], -x["count"], x["a"]))
    return out


def _extract_qa(lines: List[str], min_support: int = 2) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen: Counter = Counter()
    prev_q = None
    for line in lines:
        m = _RE_QA.match(line)
        if m:
            q, a = m.group(1).strip(), m.group(2).strip()
            if q and a:
                seen[(q, a)] += 1
            prev_q = None
            continue
        mq = _RE_QA_Q.match(line)
        if mq and mq.group(1).strip():
            prev_q = mq.group(1).strip()
            continue
        ma = _RE_QA_A.match(line)
        if ma and prev_q and ma.group(1).strip():
            seen[(prev_q, ma.group(1).strip())] += 1
            prev_q = None
            continue
        if line.strip():
            prev_q = None
    for (q, a), c in seen.items():
        if c < min_support:
            continue
        out.append({"q": q, "a": a, "count": c})
    out.sort(key=lambda x: (-x["count"], x["q"]))
    return out


def _extract_constraints(lines: List[str], min_support: int = 2) -> List[Dict[str, Any]]:
    seen: Counter = Counter()
    for line in lines:
        for sent in re.split(r"(?<=[。！？；])", line):
            sent = _RE_MARKER.sub("", sent.strip())
            if not (6 <= len(sent) <= 120) or not _RE_MODAL.search(sent):
                continue
            if _looks_code(sent) or _cjk_ratio(sent) < 0.5:
                continue
            seen[sent] += 1
    out = [{"text": t, "count": c} for t, c in seen.items() if c >= min_support]
    out.sort(key=lambda x: (-x["count"], x["text"]))
    return out


def mine(corpus: str, artifacts: str, min_count: int = 3,
         min_n: int = 2, max_n: int = 4, top: int = 200,
         top_collocations: int = 50, max_lines: int = 0,
         min_support: int = 2, min_pmi: float = 8.0,
         top_terms: int = 300, window_chars: int = 12) -> Dict[str, Any]:
    if not os.path.exists(corpus):
        return {"ok": False, "reason": "corpus_missing", "corpus": corpus}
    lines: List[str] = []
    with open(corpus, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                lines.append(line)
            if max_lines and len(lines) >= max_lines:
                break
    if not lines:
        return {"ok": False, "reason": "empty_corpus"}

    t0 = time.time()
    counts = {n: _ngram_counter(lines, n) for n in range(1, max_n + 1)}
    uni = counts[1]
    total = sum(uni.values())

    ngrams: List[Dict[str, Any]] = []
    for n in range(min_n, max_n + 1):
        for text, c in counts[n].items():
            if c < min_count:
                continue
            toks = _tokenize(text)
            if len(toks) != n:
                # 拉丁词拼接后无法还原切分，退化为整串频次，PMI 置 0
                pmi = 0.0
            else:
                pmi = _pmi(c, [uni[t] for t in toks], total)
            head = _join(toks[:-1])
            head_c = counts[n - 1].get(head, 0) if n > 1 else total
            conf = (c / head_c) if head_c else 0.0
            ngrams.append({"text": text, "n": n, "count": c,
                           "pmi": round(pmi, 4),
                           "confidence": round(min(1.0, conf), 4),
                           "score": round(_score(pmi, c), 4)})
    ngrams.sort(key=lambda x: (-x["score"], -x["count"], x["text"]))
    ngrams = ngrams[:top]

    terms = _discover_terms(counts, uni, total, min_count, min_n, max_n,
                            min_pmi, top_terms)
    collocations = _pairs_by_terms(lines, terms, window_chars)[:top_collocations]

    patterns = {
        "meta": {
            "corpus": os.path.abspath(corpus),
            "lines": len(lines),
            "tokens": total,
            "ts": int(time.time()),
            "params": {"min_count": min_count, "min_n": min_n,
                       "max_n": max_n, "min_support": min_support,
                       "min_pmi": min_pmi, "top_terms": top_terms,
                       "window_chars": window_chars},
            "terms": len(terms),
            "elapsed_sec": 0.0,
        },
        "ngrams": ngrams,
        "collocations": collocations,
        "qa_pairs": _extract_qa(lines, min_support)[:50],
        "constraints": _extract_constraints(lines, min_support)[:50],
    }
    patterns["meta"]["elapsed_sec"] = round(time.time() - t0, 2)

    os.makedirs(artifacts, exist_ok=True)
    _write_json(os.path.join(artifacts, "patterns.json"), patterns)

    cand_path = os.path.join(artifacts, "rules_candidates.jsonl")
    tmp = cand_path + ".tmp"
    written = 0
    with open(tmp, "w", encoding="utf-8") as f:
        for item in ngrams:
            f.write(json.dumps({
                "v": 1, "type": "ngram", "pattern": item["text"],
                "support": item["count"], "pmi": item["pmi"],
                "confidence": item["confidence"], "score": item["score"],
            }, ensure_ascii=False) + "\n")
            written += 1
        for item in collocations:
            f.write(json.dumps({
                "v": 1, "type": "collocation",
                "pattern": "{0} + {1}".format(item["a"], item["b"]),
                "support": item["count"], "pmi": item["pmi"],
                "score": item["score"],
            }, ensure_ascii=False) + "\n")
            written += 1
        for item in patterns["qa_pairs"]:
            f.write(json.dumps({
                "v": 1, "type": "qa", "pattern": item["q"],
                "answer": item["a"], "support": item["count"],
            }, ensure_ascii=False) + "\n")
            written += 1
        for item in patterns["constraints"]:
            f.write(json.dumps({
                "v": 1, "type": "constraint", "pattern": item["text"],
                "support": item["count"],
            }, ensure_ascii=False) + "\n")
            written += 1
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, cand_path)

    return {"ok": True, "lines": len(lines), "tokens": total,
            "terms": len(terms), "ngrams": len(ngrams),
            "collocations": len(collocations),
            "qa_pairs": len(patterns["qa_pairs"]),
            "constraints": len(patterns["constraints"]),
            "candidates": written,
            "elapsed_sec": patterns["meta"]["elapsed_sec"],
            "patterns": os.path.abspath(os.path.join(artifacts, "patterns.json")),
            "candidates_path": os.path.abspath(cand_path)}


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="ELR-SELLM Edge 统计规律挖掘（M2）")
    p.add_argument("--corpus", default="seeds_m4/corpus.txt")
    p.add_argument("--artifacts", default="artifacts")
    p.add_argument("--min-count", type=int, default=3)
    p.add_argument("--min-n", type=int, default=2)
    p.add_argument("--max-n", type=int, default=4)
    p.add_argument("--top", type=int, default=200)
    p.add_argument("--top-collocations", type=int, default=50)
    p.add_argument("--window-chars", type=int, default=12,
                   help="术语共现的最大字符距离")
    p.add_argument("--max-lines", type=int, default=0)
    p.add_argument("--min-support", type=int, default=2,
                   help="问答对/约束句的最低重复次数，低于此值视为偶发")
    p.add_argument("--min-pmi", type=float, default=8.0,
                   help="术语发现的最低 PMI（bit）")
    p.add_argument("--top-terms", type=int, default=300,
                   help="参与共现统计的术语数上限")
    args = p.parse_args(argv)
    report = mine(args.corpus, args.artifacts,
                  min_count=args.min_count, min_n=args.min_n,
                  max_n=args.max_n, top=args.top,
                  top_collocations=args.top_collocations,
                  max_lines=args.max_lines, min_support=args.min_support,
                  min_pmi=args.min_pmi, top_terms=args.top_terms,
                  window_chars=args.window_chars)
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report.get("ok") else 3


if __name__ == "__main__":
    raise SystemExit(main())
