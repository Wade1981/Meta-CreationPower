"""语料采集：把项目内的 Markdown 设计文档转成纯文本训练语料。

只做三件事：收集、清洗、切分。不做任何模型相关的处理，便于人工复核。
"""

from __future__ import annotations

import html
import os
import random
import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, Tuple

DEFAULT_ROOTS = (
    r"C:\ELR\EL-CSCC Archive",
    r"C:\ELR\ELR_Self-evolving_Large_Language_ModelLLM\docs",
    r"C:\ELR\ELR_Self-evolving_Large_Language_ModelLLM\seeds_m4",
    r"C:\ELR\neuron-emergence-report",
)

# 采集排除的目录名：credentials 存身份凭证（不应被模型背诵），其余为工具/缓存目录
_EXCLUDE_DIRS = frozenset({"credentials", ".workbuddy", "__pycache__", "node_modules"})

# 这些行对语言建模几乎没有价值，直接丢弃
_NOISE_LINE = re.compile(
    r"^(?:"
    r"\s*\|"                      # 表格行（保语义价值低，且大量竖线干扰）
    r"|\s*```"
    r"|\s*~~~"
    r"|\s*[-=]{3,}\s*$"
    r"|\s*#\s*$"
    r"|\s*<[^>]+>\s*$"            # 纯标签行
    r"|\s*!\[.*?\]\(.*?\)\s*$"    # 纯图片行
    r"|\s*[你我]\s*>"              # 对话日志说话人行（"你 > 什么是…"，实测 seeds_m4/corpus.txt）
    r"|\s*\{[^{}]*\"[^{}]*\}\s*,?\s*$"   # 日志中的单行 JSON 记录（含引号键，非散文）
    r")"
)

# 流程图/框线字符行：日志转储的 ASCII 图（↓├└ 等）对语言建模是噪声。
# 不含 → ←：散文里会用（如"语料→训练→对话"），不能误伤正文。
_FLOW_CHARS = frozenset("↓↑├└│┌┐┘┤┬┴┼─")


@dataclass
class CorpusStats:
    files: int = 0
    chars: int = 0
    paragraphs: int = 0

    def summary(self) -> str:
        return f"文件 {self.files} 个 | 字符 {self.chars} | 段落 {self.paragraphs}"


def clean_text(raw: str) -> str:
    """清洗单个文档：去 front-matter、代码块、表格、控制字符，压缩空行。"""
    # 去掉 YAML front-matter
    if raw.startswith("---"):
        end = raw.find("\n---", 3)
        if end > 0:
            raw = raw[end + 4:]

    out: List[str] = []
    in_code = False
    for line in raw.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if not stripped:
            out.append("")
            continue
        if _NOISE_LINE.match(stripped):
            continue
        if any(c in _FLOW_CHARS for c in stripped):
            continue
        # 去掉行首标题井号、列表符号、引用符号，保留正文
        stripped = re.sub(r"^#{1,6}\s*", "", stripped)
        stripped = re.sub(r"^(?:[-*>•]\s*)+", "", stripped)
        # markdown 链接只保留文字
        stripped = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", stripped)
        # 全角空格与不可见控制符
        stripped = stripped.replace("\u3000", " ").replace("\x00", "")
        out.append(stripped)

    text = "\n".join(out)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return html.unescape(text).strip()   # 解 HTML 实体（md 里也有 &#x5947; 这类残留）


_HTML_BLOCK = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.S | re.I)
_HTML_BREAK = re.compile(r"<(?:br|/p|/div|/h[1-6]|/li|/tr|/section|/article)\b[^>]*>", re.I)
_HTML_TAG = re.compile(r"<[^>]+>")


def _strip_html(raw: str) -> str:
    """HTML 报告转纯文本：去脚本/样式块，块级标签换行，去其余标签，解实体。"""
    raw = _HTML_BLOCK.sub("\n", raw)
    raw = _HTML_BREAK.sub("\n", raw)
    raw = _HTML_TAG.sub("", raw)
    return html.unescape(raw)


def _split_long(paras: List[str], max_len: int = 400) -> List[str]:
    """按单换行把超长段落切成 ≤max_len 的小块。

    有的语料按行书写、几乎没有空行（如 seeds_m4/corpus.txt，五千行只有一个
    空行），不切开会把整个文件当成一个段落，检索粒度直接报废。
    """
    out: List[str] = []
    for p in paras:
        if len(p) <= max_len:
            out.append(p)
            continue
        buf = ""
        for line in p.split("\n"):
            if buf and len(buf) + len(line) + 1 > max_len:
                out.append(buf)
                buf = line
            else:
                buf = f"{buf}\n{line}" if buf else line
        if buf:
            out.append(buf)
    return out


def collect_files(roots: Iterable[str]) -> List[str]:
    files: List[str] = []
    for root in roots:
        if not os.path.isdir(root):
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in _EXCLUDE_DIRS]
            for name in filenames:
                if name.lower().endswith((".md", ".txt", ".html")):
                    files.append(os.path.join(dirpath, name))
    files.sort()
    return files


def _han_ratio(text: str) -> float:
    han = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
    return han / max(1, len(text))


@dataclass
class Paragraph:
    """带溯源信息的语料段落：检索层据此回答"这句话出自哪里"。"""
    text: str
    source: str


def build_paragraphs(roots: Iterable[str] = DEFAULT_ROOTS) -> List[Paragraph]:
    """逐文件清洗并保留中文主导段落，返回带来源文件名的段落列表。

    只保留中文占主导的段落：设计文档里夹杂大量英文缩写与表格残片，
    它们会让字级模型学到"符号接符号"，是首版输出乱码的主因之一。
    """
    out: List[Paragraph] = []
    for path in collect_files(roots):
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                raw = f.read()
        except OSError:
            continue
        if path.lower().endswith(".html"):
            raw = _strip_html(raw)
        text = clean_text(raw)
        if len(text) < 200:          # 太短的文档（占位/空文件）丢弃
            continue
        kept = [p for p in _split_long(text.split("\n\n"))
                if p.strip() and (_han_ratio(p) >= 0.55 or len(p) <= 60)]
        if len("\n\n".join(kept)) < 200:
            continue
        out.extend(Paragraph(text=p, source=path) for p in kept)
    return out


def build_corpus(roots: Iterable[str] = DEFAULT_ROOTS) -> Tuple[str, CorpusStats]:
    """返回 (清洗后的整段语料, 统计信息)。与 build_paragraphs 同一套清洗口径。"""
    stats = CorpusStats()
    by_file: Dict[str, List[str]] = {}
    for p in build_paragraphs(roots):
        by_file.setdefault(p.source, []).append(p.text)
    chunks: List[str] = []
    for src in sorted(by_file):
        text = "\n\n".join(by_file[src])
        stats.files += 1
        stats.chars += len(text)
        stats.paragraphs += len(by_file[src])
        chunks.append(text)

    corpus = "\n\n".join(chunks)
    return corpus, stats


def split_train_val(corpus: str, val_ratio: float = 0.05, seed: int = 20261030) -> Tuple[str, str]:
    """按段落随机切分训练/验证集，避免同一段被切断后两边都出现。"""
    paras = [p for p in corpus.split("\n\n") if p.strip()]
    random.Random(seed).shuffle(paras)
    n_val = max(1, int(len(paras) * val_ratio))
    return "\n\n".join(paras[n_val:]), "\n\n".join(paras[:n_val])


# ---------------- 真问题合成 ----------------
# 文档语料没有对话体。这里从原文句式反推用户真实问法（定义/分类/组成/区别/用途），
# 问题由模板合成、答案一律取原文完整句子——问法是合成的，事实零编造（D-01）。

_TERM = r"[「『《“\"]?([0-9A-Za-z一-龥][0-9A-Za-z一-龥\-]{0,21}?)[」』》”\"]?"


def _rx(pat: str) -> "re.Pattern":
    return re.compile(pat.replace("__T__", _TERM))


# 每条规则：(问题类型, 句首模式)。命中的完整句子作为答案。
# purpose2 必须在 define 之前：否则"X的核心思想是…"会被 define 以
# "X的核心思想"整体作主语截走，节点名冗长且检索不可达（实测：碳硅协同对位法）。
_QA_PATTERNS = (
    ("purpose2", _rx(r"^__T__的(作用|价值|目标|意义|使命|职责|原则|特点|特征|优势|核心思想)(?:是|在于|：).{8,}$")),
    ("define", _rx(r"^__T__(?:（[^）]{1,30}）)?(?:是指|指的是|是|指|即).{10,}$")),
    ("define", _rx(r"^__T__：.{10,}$")),
    ("classify", _rx(r"^__T__(?:主要)?分为.{8,}$")),
    ("include", _rx(r"^__T__(?:主要)?(?:包括|涵盖).{8,}$")),
    ("diff", _rx(r"^__T__与__T__的?(?:区别|差异|不同)(?:在于|是|：)?.{8,}$")),
    ("purpose", _rx(r"^__T__用于.{8,}$")),
    ("aim", _rx(r"^__T__旨在.{6,}$")),
)

_QUESTION_TEMPLATES = {
    "define": ("什么是{}？", "请解释{}的含义。", "{}指的是什么？"),
    "classify": ("{}分为哪几类？", "如何划分{}？"),
    "include": ("{}包括哪些方面？", "{}包含哪些内容？"),
    "diff": ("{}和{}有什么区别？", "{}与{}有何不同？"),
    "purpose2": ("{}的{}是什么？",),
    "purpose": ("{}用来做什么？", "{}的用途是什么？"),
    "aim": ("{}的目标是什么？", "为什么需要{}？"),
}

# 高频非实体词：出现在句首是语法成分，不是可提问的概念
_TERM_STOP = frozenset({
    "什么", "为什么", "怎么", "如何", "我们", "你们", "大家", "它们", "他们",
    "这", "那", "这些", "那些", "其中", "因此", "所以", "但是", "而且",
    "如果", "因为", "由于", "同时", "另外", "目前", "现在", "今天", "可以",
    "没有", "不是", "就是", "都是", "还是", "或者", "比如", "例如",
    "某一", "有的", "有些", "一切", "所有", "各个", "一种", "每种",
    "这类", "那类", "其他", "其它",
    # 篇章连接词与小节标题词：不是可提问的概念
    "尤其", "首先", "其次", "再次", "最后", "总之", "综上", "显然", "当然",
    "其实", "确实", "无论", "即使", "虽然", "尽管", "既然", "可见", "换言之",
    "总结", "引言", "前言", "概述", "简介", "背景", "结论", "附注", "备注",
    "说明", "注意", "示例", "案例", "此处", "这里", "那里", "那儿",
})
_TERM_BAD_TAIL = "的了是在和就都而及与或不该应可能得地然言已曾竟也又再仍且并乎之以像前只条"
_TERM_BAD_HEAD = "当从把被向让因所如于它他她这那的就都而及与或"
# 术语内部出现这些片段，说明截到的是从句碎片而不是概念名
_TERM_BAD_SUB = (
    "可以", "这个", "那个", "一个", "什么", "怎么", "如果", "因为", "所以",
    "但是", "就是", "还是", "已经", "正在", "目前", "现在", "应该", "应当",
    "必须", "需要", "进行", "通过", "推广", "包括", "分为", "之间", "其中",
    "以上", "以下", "是否", "觉得", "认为",
)


def _clean_term(t: str) -> str:
    """剥离物主前缀："我们的设计" -> "设计"。"""
    return re.sub(r"^(?:我们|你们|咱们)的?", "", t)


def _ok_term(t: str) -> bool:
    if not (2 <= len(t) <= 20) or t in _TERM_STOP:
        return False
    if t[0] in _TERM_BAD_HEAD or t[-1] in _TERM_BAD_TAIL:
        return False
    if any(s in t for s in _TERM_BAD_SUB):
        return False
    han = sum(1 for c in t if "一" <= c <= "鿿")
    if han >= 2:
        return len(t) <= 12                  # 纯中文概念名不会太长，超长多是从句碎片
    return han == 0 and len(t) >= 2 and t[0].isalpha()   # ELR / GPT-4 类术语


def _sentence_split(text: str) -> List[str]:
    return [s for s in re.split(r"(?<=[。！？!?])", text) if s.strip()]


def _synthetic_qa(para: str) -> List[Tuple[str, Tuple[str, ...], str]]:
    """从段落抽取 (类型, 术语, 答案) 三元组；答案为原文句子（过短则续一句）。"""
    sentences = _sentence_split(para)
    found: List[Tuple[str, Tuple[str, ...], str]] = []
    for i, sent in enumerate(sentences):
        core = sent.strip().rstrip("。！？!?")
        for kind, pat in _QA_PATTERNS:
            m = pat.match(core)
            if not m:
                continue
            terms = tuple(_clean_term(g) for g in m.groups() if g)
            if not terms or not all(_ok_term(t) for t in terms):
                continue                      # 术语不合格，试下一条模式
            answer = sent.strip()
            j = i
            while answer and answer[-1] not in "。！？!?" and j + 1 < len(sentences) and len(answer) < 180:
                j += 1                        # 原句无句末标点，向后续句补完整
                answer += sentences[j].strip()
            if not answer or answer[-1] not in "。！？!?":
                continue                      # 拼不出完整句，宁可不要
            if answer[-1] in "？?":
                continue                      # 答案是疑问句，不能教给"回复："
            if len(answer) < 50 and j + 1 < len(sentences):
                answer += sentences[j + 1].strip()
            if len(answer) > 220:
                cut = answer.rfind("。", 0, 220)
                if cut < 80:
                    continue                  # 截不出完整句，宁可不要
                answer = answer[:cut + 1]
            found.append((kind, terms, answer))
            break                             # 一句只出一种问法，避免同句轰炸
    return found


def build_dialogue_samples(paragraphs: Iterable[str], min_para: int = 30,
                           max_para: int = 220) -> List[dict]:
    """从段落生成"提问→回答"样本（结构化返回，供训练与数据燃料打分复用）。

    两类来源：
    1. 真问题合成：按句式模板反推"什么是X / X包括什么 / X和Y的区别"等真实问法，
       答案取原文完整句子（事实不编造，只换问法）；
    2. 机械样本：未命中任何模板的段落仍用"首句当提问"，仅作对话格式引导。
    真问题在前、机械样本垫后；字段：question / answer / kind / terms / para。
    """
    synthetic: List[dict] = []
    mech: List[dict] = []
    seen_q: set = set()
    term_used: Dict[str, int] = {}
    counters: Dict[str, int] = {}

    for para in paragraphs:
        flat = " ".join(para.split())
        if len(flat) < min_para:
            continue
        got = False
        for kind, terms, answer in _synthetic_qa(flat):
            if term_used.get(terms[0], 0) >= 2:       # 同一概念最多两种问法
                continue
            tpls = _QUESTION_TEMPLATES[kind]
            tpl = tpls[counters.get(kind, 0) % len(tpls)]
            counters[kind] = counters.get(kind, 0) + 1
            question = tpl.format(*terms)
            if question in seen_q:
                continue
            seen_q.add(question)
            term_used[terms[0]] = term_used.get(terms[0], 0) + 1
            synthetic.append({"question": question, "answer": answer, "kind": "synthetic",
                              "terms": list(terms), "para": flat})
            got = True
        if got:
            continue
        # 机械样本（原方案）：段落首句当提问，仅用于格式引导
        para_c = flat[:max_para]
        question = para_c.split("。")[0][:40]
        if len(question) < 6:
            continue
        mech.append({"question": question, "answer": para_c, "kind": "mech",
                     "terms": [], "para": flat})

    return synthetic + mech


def build_dialogue_text(corpus: str, min_para: int = 30, max_para: int = 220) -> str:
    """把说明文语料改写成"提问→回答"训练文本（复用结构化样本，逐字口径不变）。"""
    samples = build_dialogue_samples(corpus.split("\n\n"), min_para=min_para, max_para=max_para)
    return "\n".join(f"用户：{s['question']}\n回复：{s['answer']}\n" for s in samples)
