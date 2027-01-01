"""数据燃料打分 v1：按证据质量给语料段落与合成问答打 0-1 分。

五个维度（全部规则可计算，无 GPU、不编造）：
1. 可回查分：文本能在来源文件清洗文本中回查（与 kg._squash 同口径）；
2. 结构完整分：句末标点完整 + 长度在有效区间；
3. 主题命中分：含图谱术语（段落）或术语/问题二元组出现在答案中（问答）；
4. 重复惩罚分：同一归一文本重复出现时降分；完全重复的后续条目直接拒收；
5. 噪声扣分：格式残片、提示词残渣等（复用闸门同款规则）。

产物（默认写入 checkpoints/）：
    fuel_scores.jsonl   每条样本的分数、分项、是否接收与原因（可审计）
    fuel_stats.json     分布、接收/拒收比例、低分原因统计
"""

from __future__ import annotations

import json
import os
import random
import re
import statistics
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .corpus import Paragraph, _split_long, _strip_html, build_dialogue_samples, build_paragraphs, clean_text

CKPT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "checkpoints")
KG_TRIPLES_PATH = os.path.join(CKPT_DIR, "kg_triples.jsonl")
FUEL_SCORES_PATH = os.path.join(CKPT_DIR, "fuel_scores.jsonl")
FUEL_STATS_PATH = os.path.join(CKPT_DIR, "fuel_stats.json")

_SENT_END = "。！？!?…”」』）)"
_DEBRIS = ("用户：", "回复：", "```", "<", ">", "\\")

# 段落五维权重（合计 1.0）
W_PARA = {"prov": 0.35, "comp": 0.25, "theme": 0.20, "dup": 0.10, "noise": 0.10}
# 合成问答五维权重（合计 1.0）
W_QA = {"prov": 0.40, "comp": 0.20, "theme": 0.20, "qual": 0.10, "noise": 0.10}

# 样本权重系数：合成问答适度上采样，机械样本降权
_QA_FACTOR = {"synthetic": 1.25, "mech": 0.5}


def _squash(s: str) -> str:
    """白空间/星号/反斜杠无关归一：与 kg._squash 同口径。"""
    return re.sub(r"\s+", "", s).replace("**", "").replace("\\", "")


def _source_squashed(path: str, cache: Dict[str, str]) -> str:
    if path not in cache:
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                raw = f.read()
        except OSError:
            raw = ""
        if path.lower().endswith(".html"):
            raw = _strip_html(raw)
        cache[path] = _squash(clean_text(raw))
    return cache[path]


def _load_domain_terms() -> set:
    """主题词表 = 图谱节点术语集合（kg_triples.jsonl 的 subject 字段）。"""
    terms = set()
    if not os.path.isfile(KG_TRIPLES_PATH):
        return terms
    try:
        with open(KG_TRIPLES_PATH, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                subj = json.loads(line).get("subject", "")
                if len(subj) >= 2:
                    terms.add(subj)
    except (OSError, ValueError):
        return set()
    return terms


def _bigrams(text: str) -> set:
    han = [c for c in text if "\u4e00" <= c <= "\u9fff"]
    return {han[i] + han[i + 1] for i in range(len(han) - 1)}


def _completeness(text: str, lo: int, hi: int) -> Tuple[float, float, float]:
    t = text.strip()
    end_ok = 1.0 if t and t[-1] in _SENT_END else 0.0
    n = len(t)
    len_ok = 1.0 if lo <= n <= hi else (0.4 if n >= lo // 2 else 0.0)
    return 0.6 * end_ok + 0.4 * len_ok, end_ok, len_ok


def _noise_ok(text: str) -> float:
    return 0.0 if any(d in text for d in _DEBRIS) else 1.0


def score_paragraph(text: str, source: str, src_cache: Dict[str, str],
                    domain_terms: set, dup_count: int) -> Tuple[float, dict, List[str]]:
    prov = 1.0 if _squash(text) in _source_squashed(source, src_cache) else 0.0
    comp, end_ok, len_ok = _completeness(text, 20, 400)
    theme = 1.0 if domain_terms and any(t in text for t in domain_terms) else 0.0
    dup = 1.0 if dup_count <= 1 else max(0.0, 1.0 - 0.25 * (dup_count - 1))
    noise = _noise_ok(text)
    components = {"prov": prov, "comp": comp, "theme": theme, "dup": dup, "noise": noise}
    score = sum(W_PARA[k] * components[k] for k in W_PARA)
    flags = []
    if prov < 0.5:
        flags.append("可回查失败")
    if comp < 0.5:
        flags.append("结构不完整")
    if noise < 0.5:
        flags.append("噪声残片")
    if dup < 1.0:
        flags.append("重复段落")
    return score, components, flags


def score_qa(sample: dict, domain_terms: set) -> Tuple[float, dict, List[str]]:
    q, a, kind = sample["question"], sample["answer"], sample["kind"]
    para = sample.get("para", "")
    prov = 1.0 if _squash(a) in _squash(para) else 0.0
    comp, end_ok, len_ok = _completeness(a, 20, 240)
    terms = sample.get("terms") or []
    if kind == "synthetic":
        theme = 1.0 if any(t in a for t in terms) else 0.0
        qual = 1.0
    else:
        theme = 1.0 if (_bigrams(q) & _bigrams(a)) else 0.0
        qual = 0.3
    noise = 1.0 if (_noise_ok(q) > 0.5 and _noise_ok(a) > 0.5) else 0.0
    components = {"prov": prov, "comp": comp, "theme": theme, "qual": qual, "noise": noise}
    score = sum(W_QA[k] * components[k] for k in W_QA)
    flags = []
    if prov < 0.5:
        flags.append("可回查失败")
    if comp < 0.5:
        flags.append("结构不完整")
    if theme < 0.5:
        flags.append("主题未命中")
    if noise < 0.5:
        flags.append("噪声残片")
    return score, components, flags


@dataclass
class FuelItem:
    kind: str                       # paragraph / qa_synthetic / qa_mech
    text: str                       # 段落正文；问答为问题文本
    answer: str = ""
    source: str = ""
    score: float = 0.0
    components: Dict[str, float] = field(default_factory=dict)
    accepted: bool = False
    reasons: List[str] = field(default_factory=list)
    weight: float = 1.0

    def to_json(self) -> dict:
        d = {
            "kind": self.kind, "text": self.text, "source": self.source,
            "score": round(self.score, 4),
            "components": {k: round(v, 4) for k, v in self.components.items()},
            "accepted": self.accepted, "reasons": self.reasons,
            "weight": round(self.weight, 4),
        }
        if self.answer:
            d["answer"] = self.answer
        return d


def _percentiles(values: List[float]) -> dict:
    if not values:
        return {"mean": 0.0, "median": 0.0, "p10": 0.0, "p90": 0.0}
    s = sorted(values)
    return {
        "mean": round(statistics.mean(s), 4),
        "median": round(statistics.median(s), 4),
        "p10": round(s[int(len(s) * 0.10)], 4),
        "p90": round(s[min(len(s) - 1, int(len(s) * 0.90))], 4),
    }


def _join_parts(parts: List[Tuple[str, float]], sep: str = "\n\n") -> Tuple[str, List[float]]:
    texts: List[str] = []
    weights: List[float] = []
    for i, (t, w) in enumerate(parts):
        if i:
            texts.append(sep)
            weights.extend([1.0] * len(sep))
        texts.append(t)
        weights.extend([w] * len(t))
    return "".join(texts), weights


def build_fuel_dataset(min_score: float = 0.70, val_ratio: float = 0.05,
                       seed: int = 20261030, write_artifacts: bool = True,
                       roots=None) -> dict:
    """构建带权训练/验证文本：低分拒收，高分样本按分数加权。

    验证集取自"被接收的语料段落"的随机 5%（与旧 split_train_val 同种子/同方法）；
    合成问答只从训练段落生成，避免验证段落泄漏进训练问答。
    roots 可选：None 用默认语料根；模式 A / 测试可传限定目录做隔离数据集。
    """
    paragraphs = build_paragraphs(roots) if roots else build_paragraphs()
    src_cache: Dict[str, str] = {}
    domain_terms = _load_domain_terms()

    # 重复度：按归一文本计数
    norm_counts = Counter(_squash(p.text) for p in paragraphs)
    seen_once = set()

    para_items: List[FuelItem] = []
    for p in paragraphs:
        key = _squash(p.text)
        score, comps, flags = score_paragraph(p.text, p.source, src_cache, domain_terms,
                                              norm_counts[key])
        accepted = score >= min_score
        reasons = list(flags)
        if not accepted and score < min_score:
            reasons.append("总分低于阈值")
        if key in seen_once:
            accepted = False
            if "重复段落" not in reasons:
                reasons.append("重复段落")
        else:
            seen_once.add(key)
        weight = max(0.1, min(1.5, score))
        para_items.append(FuelItem(kind="paragraph", text=p.text, source=p.source,
                                   score=score, components=comps, accepted=accepted,
                                   reasons=reasons, weight=weight))

    accepted_paras = [it for it in para_items if it.accepted]
    order = accepted_paras[:]
    random.Random(seed).shuffle(order)
    n_val = max(1, int(len(order) * val_ratio))
    val_items = order[:n_val]
    train_items = order[n_val:]

    # 合成问答：只从训练段落生成，避免验证段落泄漏
    samples = build_dialogue_samples([it.text for it in train_items])
    qa_items: List[FuelItem] = []
    for s in samples:
        score, comps, flags = score_qa(s, domain_terms)
        accepted = score >= min_score
        reasons = list(flags)
        if not accepted:
            reasons.append("总分低于阈值")
        factor = _QA_FACTOR.get(s["kind"], 1.0)
        weight = max(0.1, min(1.5, score * factor))
        qa_items.append(FuelItem(kind="qa_" + s["kind"], text=s["question"],
                                 answer=s["answer"], source="train_paragraph",
                                 score=score, components=comps, accepted=accepted,
                                 reasons=reasons, weight=weight))
    accepted_qa = [it for it in qa_items if it.accepted]

    train_text, train_weights = _join_parts([(it.text, it.weight) for it in train_items], "\n\n")
    val_text = "\n\n".join(it.text for it in val_items)

    # 对话块：与旧版一致重复两次（保持格式引导强度），权重取样本权重
    qa_parts = [(f"用户：{it.text}\n回复：{it.answer}\n", it.weight) for it in accepted_qa]
    dialogue_text, dialogue_weights = _join_parts(qa_parts, "\n")
    sep_text = "\n\n"
    train_text = train_text + sep_text + dialogue_text + sep_text + dialogue_text
    train_weights = (train_weights + [1.0] * len(sep_text) + dialogue_weights +
                     [1.0] * len(sep_text) + dialogue_weights)
    assert len(train_text) == len(train_weights)

    para_rej = Counter()
    for it in para_items:
        if not it.accepted:
            for r in it.reasons:
                if r == "总分低于阈值":
                    continue
                para_rej[r] += 1
    qa_rej = Counter()
    for it in qa_items:
        if not it.accepted:
            for r in it.reasons:
                if r == "总分低于阈值":
                    continue
                qa_rej[r] += 1

    stats = {
        "threshold": min_score,
        "paragraphs_total": len(para_items),
        "paragraphs_accepted": len(accepted_paras),
        "paragraphs_rejected": len(para_items) - len(accepted_paras),
        "paragraph_score_dist": _percentiles([it.score for it in para_items]),
        "paragraph_reject_reasons": dict(para_rej),
        "qa_total": len(qa_items),
        "qa_synthetic": sum(1 for it in qa_items if it.kind == "qa_synthetic"),
        "qa_mech": sum(1 for it in qa_items if it.kind == "qa_mech"),
        "qa_accepted": len(accepted_qa),
        "qa_rejected": len(qa_items) - len(accepted_qa),
        "qa_score_dist": _percentiles([it.score for it in qa_items]),
        "qa_reject_reasons": dict(qa_rej),
        "train_paragraphs": len(train_items),
        "val_paragraphs": len(val_items),
        "domain_terms": len(domain_terms),
        "train_chars": len(train_text),
        "val_chars": len(val_text),
        "weight_dist": _percentiles(train_weights),
        "files": len(set(it.source for it in para_items if it.source)),
        "summary": (f"文件 {len(set(it.source for it in para_items if it.source))} 个 | "
                    f"段落 {len(para_items)}（接收 {len(accepted_paras)} / 拒收 {len(para_items) - len(accepted_paras)}）| "
                    f"合成问答 {len(accepted_qa)}/{len(qa_items)}"),
    }

    if write_artifacts:
        os.makedirs(CKPT_DIR, exist_ok=True)
        with open(FUEL_SCORES_PATH, "w", encoding="utf-8") as f:
            for it in para_items + qa_items:
                f.write(json.dumps(it.to_json(), ensure_ascii=False) + "\n")
        with open(FUEL_STATS_PATH, "w", encoding="utf-8") as f:
            json.dump(stats, f, ensure_ascii=False, indent=2)

    return {
        "train_text": train_text, "val_text": val_text,
        "train_weights": train_weights, "stats": stats,
        "samples": {"paragraphs": para_items, "qa": qa_items},
    }
