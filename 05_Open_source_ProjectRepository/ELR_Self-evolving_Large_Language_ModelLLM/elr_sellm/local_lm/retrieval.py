"""轻量段落检索：字级二元组打分，为左右脑提供可溯源的事实锚点。

职责边界：只回答"语料里哪几段与用户输入最相关"，不做生成、不做训练。
生成由 local_lm 负责，回复策略由 engine 决定。

分工逻辑（5.6M 字级模型 + 30 万字说明文语料的现实约束）：
    检索层保证"说对"——事实直接来自语料，可溯源；
    语言层负责"说好"——把命中内容组织成通顺回应；
    语言层组织失败时退回命中原文，宁可引用语料，不说错话。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional, Set

from .corpus import build_paragraphs

# 疑问/指代类高频词没有区分度，匹配时排除；与 engine 输出闸门同一套口径，
# 保证"检索认为贴题"和"闸门认为贴题"用的是同一把尺子。
_NOISE_BIGRAMS = frozenset({
    "什么", "怎么", "如何", "意思", "为什", "么意", "思是", "请问",
    "介绍", "帮我", "一下", "这个", "那个",
})
_STOP_LEAD = "的了是在和就都而及与那这"


def content_bigrams(text: str) -> Set[str]:
    """提取实词字级二元组。查询侧与索引侧共用本函数，保证匹配口径一致。"""
    han = "".join(c for c in text if "\u4e00" <= c <= "\u9fff")
    if len(han) < 4:
        return set()
    out = set()
    for i in range(len(han) - 1):
        bg = han[i:i + 2]
        if bg in _NOISE_BIGRAMS or bg[0] in _STOP_LEAD:
            continue
        out.add(bg)
    return out


_LATIN_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9-]*")
_LATIN_STOP = frozenset({
    "the", "is", "are", "of", "to", "and", "in", "on", "for", "with",
    "as", "at", "by", "an", "be", "it", "or", "we", "you",
})


def latin_tokens(text: str) -> Set[str]:
    """提取拉丁术语（ELR/SELLM/GPT 等）；连字符词拆分补召回。查询与索引共用。

    修复 R1-4：纯汉字二元组对"请介绍ELR-SELLM的架构"这类含英文术语的提问
    会退化成单个有效二元组，拉丁术语提供独立匹配通道。
    """
    out: Set[str] = set()
    for m in _LATIN_TOKEN.findall(text):
        w = m.lower()
        for t in (w, *w.split("-")):
            if len(t) >= 2 and t not in _LATIN_STOP:
                out.add(t)
    return out


@dataclass
class Hit:
    text: str
    source: str
    score: int                    # 命中二元组数 + 命中拉丁术语数（主排序键）
    freq: int                     # 命中项在段落中的总出现次数（次排序键）
    matched: Set[str] = field(default_factory=set)
    matched_latin: Set[str] = field(default_factory=set)


_SENT_SPLIT = re.compile(r"(?<=[。！？!?；;])")
# 行内 markdown 残片（粗体星号、复选框、反引号）：语料清洗按行过滤后仍会残留，
# 兜底句直接面向用户，入索引前必须清掉。
_INLINE_NOISE = re.compile(r"\*\*|__|\[ \]|\[x\]|\[X\]|`")
# 转义反斜杠残片（实测："\\+"、"\\\\"）：只清非路径场景——后跟字母数字的
# 视为 Windows 路径分隔符（C:\ELR\...）保留，其余去掉。
_BACKSLASH_NOISE = re.compile(r"\\+(?![A-Za-z0-9])")


def _clean_inline(text: str) -> str:
    return _BACKSLASH_NOISE.sub("", _INLINE_NOISE.sub("", text))


class ParagraphIndex:
    """语料段落索引：懒加载单例，进程内构建一次（约 8k 段，秒级）。"""

    _instance: Optional["ParagraphIndex"] = None

    def __init__(self) -> None:
        self.paras: List[str] = []
        self.sources: List[str] = []
        self.bigrams: List[Set[str]] = []
        self.latin: List[Set[str]] = []
        self._latin_vocab: Optional[Set[str]] = None
        self.built = False

    def latin_vocab(self) -> Set[str]:
        """全语料拉丁术语并集：作为"合法技术词表"供闸门检测乱码拼合词。"""
        if self._latin_vocab is None:
            vocab: Set[str] = set()
            for s in self.latin:
                vocab |= s
            self._latin_vocab = vocab
        return self._latin_vocab

    @classmethod
    def get(cls) -> "ParagraphIndex":
        if cls._instance is None:
            idx = cls()
            idx.build()
            cls._instance = idx
        return cls._instance

    def build(self) -> None:
        for p in build_paragraphs():
            flat = _clean_inline(" ".join(p.text.split()))
            if len(flat) < 30:      # 短段落没有可检索的信息量
                continue
            self.paras.append(flat)
            self.sources.append(p.source)
            self.bigrams.append(content_bigrams(flat))
            self.latin.append(latin_tokens(flat))
        self.built = True

    def search(self, query: str, top_k: int = 3, min_score: int = 2) -> List[Hit]:
        # min_score=2：实测中 score=1 的命中全是单二元组巧合（如"今天"命中闲聊问句），
        # 两个不同项（二元组或拉丁术语）同时命中才算真正相关，宁可 MISS 也不强行锚定。
        keys = content_bigrams(query)
        lat = latin_tokens(query)
        if (not keys and not lat) or not self.built:
            return []
        hits: List[Hit] = []
        for text, src, bgs, lats in zip(self.paras, self.sources, self.bigrams, self.latin):
            inter = keys & bgs
            inter_la = lat & lats
            score = len(inter) + len(inter_la)
            if score >= min_score:
                low = text.lower()
                freq = sum(text.count(b) for b in inter)
                freq += sum(low.count(t) for t in inter_la)
                hits.append(Hit(text=text, source=src, score=score, freq=freq,
                                matched=inter, matched_latin=inter_la))
        hits.sort(key=lambda h: (-h.score, -h.freq, len(h.text)))
        return hits[:top_k]


def _sent_score(s: str, hit: Hit) -> int:
    n = sum(1 for b in hit.matched if b in s)
    low = s.lower()
    n += sum(1 for t in hit.matched_latin if t in low)
    return n


def best_sentence(hit: Hit, max_chars: int = 120) -> str:
    """命中段落中与查询最相关的一句完整话，用于检索原文兜底。

    修复 R1-6：无句号的长段会让整段成为"一句"；超过 max_chars 时
    以首个命中词为锚点截窗，两端用"…"标注——截断可见，不假装完整。
    """
    sentences = [s.strip() for s in _SENT_SPLIT.split(hit.text) if s.strip()]
    best = max(sentences, key=lambda s: _sent_score(s, hit)) if sentences else hit.text
    if len(best) <= max_chars:
        return best
    low = best.lower()
    marks = [m for m in (*hit.matched, *hit.matched_latin)]
    poss = [low.find(m.lower()) for m in marks if low.find(m.lower()) >= 0]
    start = max(0, (min(poss) if poss else 0) - 20)
    end = min(len(best), start + max_chars)
    out = best[start:end]
    if start > 0:
        out = "…" + out
    if end < len(best):
        out += "…"
    return out


def make_context(hit: Hit, max_chars: int = 120) -> str:
    """以最佳句为起点向后扩展并截断，用作生成模型的 prompt 上下文。

    段落可能数百字而模型 max_len 有限；窗口保证 prompt 里确实含有
    用户问到的内容，同时不把提示顶爆（截断只影响 prompt，不影响兜底）。
    """
    core = best_sentence(hit)
    if len(core) >= max_chars:
        return core[:max_chars]
    sentences = [s.strip() for s in _SENT_SPLIT.split(hit.text) if s.strip()]
    if core in sentences:
        ctx = core
        for s in sentences[sentences.index(core) + 1:]:
            if len(ctx) + len(s) > max_chars:
                break
            ctx += s
        return ctx
    return core
