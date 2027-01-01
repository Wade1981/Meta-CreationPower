"""知识图谱雏形：复用 _QA_PATTERNS 抽取管线，从语料产出可溯源三元组。

两级用途：
1. 离线：抽取、去重、落盘（kg_triples.jsonl），每条带原文事实句与来源文件，
   图里没有语料之外的知识（事实零编造，D-01）；
2. 在线（经碳基伙伴定夺接入检索层）：术语节点命中用户提问时直接作答——
   回复即原文事实句 + 来源标注，不经过模型改写。
"""

from __future__ import annotations

import json
import os
import re
from collections import Counter
from dataclasses import asdict, dataclass
from typing import Dict, List, Optional, Tuple

from .corpus import _synthetic_qa, build_paragraphs, clean_text, _strip_html
from .retrieval import _clean_inline


def _squash(s: str) -> str:
    """白空间/星号/反斜杠无关归一：D-01 溯源比对的统一口径。"""
    return re.sub(r"\s+", "", s).replace("**", "").replace("\\", "")


def _provenance_ok(t: "Triple", cache: Dict[str, str]) -> bool:
    """D-01 硬核验：事实句必须在来源文件清洗文本中真实存在，否则三元组不可信。"""
    src = t.source
    if src not in cache:
        try:
            with open(src, "r", encoding="utf-8", errors="ignore") as f:
                raw = f.read()
        except OSError:
            raw = ""
        if src.lower().endswith(".html"):
            raw = _strip_html(raw)
        cache[src] = _squash(clean_text(raw))
    return bool(cache[src]) and _squash(t.fact)[:24] in cache[src]

KG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "checkpoints")
TRIPLES_PATH = os.path.join(KG_DIR, "kg_triples.jsonl")
STATS_PATH = os.path.join(KG_DIR, "kg_stats.json")

# 问法类型 → 图谱关系名；purpose2 的关系名直接取句中捕获的属性词（作用/价值/…）
_RELATION = {
    "define": "定义",
    "classify": "分类",
    "include": "包含",
    "purpose": "用途",
    "aim": "目标",
}


@dataclass
class Triple:
    """一条可溯源事实：主语术语 + 关系 + 客体 + 原文事实句 + 来源文件。"""
    subject: str
    relation: str
    object: str          # 二元关系（区别）为对端术语；其余与 fact 相同
    fact: str            # 原文完整句，人工核验依据
    source: str          # 来源文件绝对路径

    def key(self) -> Tuple[str, str, str]:
        return (self.subject, self.relation, self.object)


def _ok_subject(t: str) -> bool:
    """图谱主语附加闸门（问答样本不设此闸，因为问句有上下文；图谱节点没有）。

    - 回指词（本/该/现有…开头）指向文档自身，脱文档后张冠李戴；
    - "要"字尾是"主要用于"类模式把连接动词截进了术语尾。
    """
    if t.startswith(("本", "该", "现有", "这些", "这种", "上述")):
        return False
    if t.endswith("要"):
        return False
    return True


_SENT_END = "。！？!?"


def _clean_fact(answer: str) -> str:
    """事实句面向未来展示：清 markdown 行内残片；无句末标点则截到最后一个完整句。"""
    ans = _clean_inline(answer).strip()
    if ans and ans[-1] not in _SENT_END:
        cut = max(ans.rfind(p) for p in _SENT_END)
        ans = ans[:cut + 1] if cut >= 0 else ""
    return ans


def extract_triples(min_para: int = 30) -> Tuple[List[Triple], int]:
    """逐段复用合成问答抽取管线产出三元组；同一事实重复出现只保留首次。

    与 build_dialogue_text 的差异：不按术语限流（问答样本每术语最多 2 条是
    为训练分布平衡），图谱要保事实全集，去重键为 (主语, 关系, 客体)。
    返回 (三元组, 被主语闸门过滤的条数)。
    """
    seen = set()
    triples: List[Triple] = []
    n_filtered = 0
    for p in build_paragraphs():
        flat = " ".join(p.text.split())
        if len(flat) < min_para:      # 与检索索引同一口径：短段无可抽取信息量
            continue
        for kind, terms, answer in _synthetic_qa(flat):
            if not _ok_subject(terms[0]):
                n_filtered += 1
                continue
            fact = _clean_fact(answer)
            if not fact:
                continue
            if kind == "diff" and len(terms) == 2:
                t = Triple(terms[0], "区别", terms[1], fact, p.source)
            elif kind == "purpose2" and len(terms) == 2:
                t = Triple(terms[0], terms[1], fact, fact, p.source)
            else:
                rel = _RELATION.get(kind)
                if rel is None:
                    continue
                t = Triple(terms[0], rel, fact, fact, p.source)
            if t.key() in seen:
                continue
            seen.add(t.key())
            triples.append(t)
    return triples, n_filtered


def build_stats(triples: List[Triple]) -> dict:
    rel = Counter(t.relation for t in triples)
    subj = Counter(t.subject for t in triples)
    src = Counter(t.source.replace("\\", "/").split("/")[-1] for t in triples)
    return {
        "triples": len(triples),
        "unique_subjects": len(subj),
        "relations": dict(rel.most_common()),
        "top_subjects": dict(subj.most_common(20)),
        "top_sources": dict(src.most_common(10)),
    }


# 实测 top_subjects（kg_stats.json，2026-10-30 批次）中的篇章结构词与残片节点：
# 它们是小节标题/从句碎片而非领域概念，直答必张冠李戴，故不作直答节点（数据仍留图中）。
_GENERIC_SUBJECTS = frozenset({
    "关键设计", "设计要求", "目标", "核心特征", "关键特征", "职责",
    "核心目标", "修复目标", "印证", "预期保护范围", "建议", "立意",
    "写作要求", "也许", "重点学习", "落地动作", "启发",
    # 淘洗（实测噪声节点）："一句话"类是行文指令词，不是概念
    "一句话", "一句话总结", "一句话概括",
})


def _matchable(subject: str) -> bool:
    """直答节点下限：中文术语 ≥3 字（二字歧义大），拉丁术语 ≥2 字符（ELR 类）。"""
    if subject in _GENERIC_SUBJECTS:
        return False
    han = sum(1 for c in subject if "\u4e00" <= c <= "\u9fff")
    return len(subject) >= 3 if han else len(subject) >= 2


def _hit(subject: str, low_query: str) -> bool:
    """节点命中判定：中文术语按子串；拉丁术语要求词边界——
    否则 "ELR" 会在 "ELR-SELLM" 里误中（实测 R1-4：问架构答成理念）。"""
    if any("\u4e00" <= c <= "\u9fff" for c in subject):
        return subject.lower() in low_query
    return re.search(r"(?<![a-z0-9-])" + re.escape(subject.lower()) + r"(?![a-z0-9-])",
                     low_query) is not None


class KnowledgeGraph:
    """三元组内存索引：按主语查事实；search() 供检索层做术语直答。"""

    _instance: Optional["KnowledgeGraph"] = None

    def __init__(self, triples: List[Triple]) -> None:
        self.triples = triples
        self._by_subject: Dict[str, List[Triple]] = {}
        for t in triples:
            self._by_subject.setdefault(t.subject, []).append(t)

    @classmethod
    def get(cls) -> "KnowledgeGraph":
        """懒加载单例：无三元组文件时为空图（查询恒 MISS，不影响主流程）。"""
        if cls._instance is None:
            cls._instance = cls.load() if os.path.isfile(TRIPLES_PATH) else cls([])
        return cls._instance

    def search(self, query: str, max_subjects: int = 2, max_facts: int = 2) -> List[Triple]:
        """术语节点直查：命中 query 中出现的可直答节点，最长匹配优先，定义关系优先。

        宁可 MISS 也不错答：只做图上节点的字面匹配，不做模糊扩展；
        多节点命中时首节点最多 2 条事实，后续节点各 1 条，总量封顶 max_facts。
        """
        low = query.lower()
        cands = [s for s in self._by_subject if _matchable(s) and _hit(s, low)]
        if not cands:
            return []
        cands.sort(key=lambda s: (-len(s), s))
        out: List[Triple] = []
        for i, s in enumerate(cands[:max_subjects]):
            facts = sorted(self._by_subject[s], key=lambda t: t.relation != "定义")
            out.extend(facts[:2] if i == 0 else facts[:1])
        return out[:max_facts]

    def _mentioned_subjects(self, text: str, exclude: set, limit: int = 3) -> List[str]:
        """事实句中提到的其他可直答节点——多跳扩展的边（字面共现，不臆造关系）。"""
        low = text.lower()
        found = [s for s in self._by_subject
                 if s not in exclude and _matchable(s) and _hit(s, low)]
        found.sort(key=lambda s: (-len(s), s))
        return found[:limit]

    def chain(self, query: str, max_hops: int = 2, max_nodes: int = 6,
              per_node_facts: int = 1) -> List[Dict]:
        """多跳知识链：query 命中节点（hop1）→ 其事实句中提到的节点（hop2）→ …

        每条返回 {subject, relation, fact, source, hop, via}；via 记录从哪个
        节点的哪条事实扩展而来（hop1 为 None）。环环去重、不重复访问。
        图空或 query 无命中时返回空链——宁可少答，不补图上没有的边。
        """
        seeds = self.search(query, max_subjects=2, max_facts=2)
        if not seeds:
            return []
        out: List[Dict] = []
        visited = set()
        frontier: List[str] = []
        for t in seeds:
            if t.subject in visited:
                continue
            visited.add(t.subject)
            frontier.append(t.subject)
            out.append({"subject": t.subject, "relation": t.relation,
                        "fact": t.fact, "source": t.source, "hop": 1, "via": None})
        hop = 1
        while frontier and hop < max_hops and len(visited) < max_nodes:
            hop += 1
            nxt: List[str] = []
            for subj in frontier:
                for t in self._by_subject.get(subj, []):
                    for m in self._mentioned_subjects(t.fact, visited):
                        if len(visited) >= max_nodes:
                            break
                        visited.add(m)
                        nxt.append(m)
                        facts = sorted(self._by_subject[m],
                                       key=lambda x: x.relation != "定义")
                        for ft in facts[:per_node_facts]:
                            out.append({"subject": m, "relation": ft.relation,
                                        "fact": ft.fact, "source": ft.source,
                                        "hop": hop, "via": subj})
            frontier = nxt
        return out

    @classmethod
    def load(cls, path: str = TRIPLES_PATH) -> "KnowledgeGraph":
        triples: List[Triple] = []
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    triples.append(Triple(**json.loads(line)))
        return cls(triples)

    def by_subject(self, term: str) -> List[Triple]:
        return list(self._by_subject.get(term, []))

    def subjects(self) -> List[str]:
        return sorted(self._by_subject)


def build_and_save() -> dict:
    triples, n_filtered = extract_triples()
    # D-01 构建期溯源核验：事实句无法在来源文件中回查到的三元组一律丢弃——
    # 图谱对外承诺"句句可溯源"，核验不过滤就是空头支票。
    cache: Dict[str, str] = {}
    verified = [t for t in triples if _provenance_ok(t, cache)]
    dropped_unverified = len(triples) - len(verified)
    triples = verified
    os.makedirs(KG_DIR, exist_ok=True)
    with open(TRIPLES_PATH, "w", encoding="utf-8") as f:
        for t in triples:
            f.write(json.dumps(asdict(t), ensure_ascii=False) + "\n")
    stats = build_stats(triples)
    stats["filtered_subjects"] = n_filtered
    stats["dropped_unverified"] = dropped_unverified
    stats["triples_path"] = TRIPLES_PATH
    with open(STATS_PATH, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    return stats


if __name__ == "__main__":
    s = build_and_save()
    print(f"三元组 {s['triples']} 条 | 独立术语 {s['unique_subjects']} 个")
    print("关系分布:", json.dumps(s["relations"], ensure_ascii=False))
    print("落盘:", s["triples_path"])
