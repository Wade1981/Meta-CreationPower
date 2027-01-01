# -*- coding: utf-8 -*-
"""
ELR-SELLM 右脑深度推理架构 · Phase B.3
规律抽取管线（Rule Extraction Pipeline）

三路抽取（语料 → 形式化规则，统一数据结构见 deep_reasoning_abstractions.py）：
  L1 模板路（pattern）  ：中文规则句式（若…则…/所有…都…/…定义为…/运算律）
                          → imp / def / op 形式化规则，置信度 0.85，可直接入因果图演绎
  L2 统计路（statistical）：同句概念共现 ≥2 次 → rel 弱关联假设，置信度 0.45，
                          metadata.weak=True，不参与自动演绎（待 B.4 交叉验证后升降级）
  L3 LLM路（可选注入）    ：llm_callable(prompt)->JSON 文本，置信度 0.70，
                          调用/解析异常静默降级，绝不影响 L1/L2 产出

A.4 接入契约（RightBrain._call_deep_engine）：
    pipeline = RuleExtractionPipeline()          # 无参构造
    rules = pipeline.extract(text: str)          # -> List[Rule]

设计原则：
  - 缺失可见（D-01 防伪）：抽不到就返回空列表，不编造占位规则；
  - 三路产出统一去重（formal_expression 归一化 key 合并，置信度取最大，频次累加）；
  - 纯标准库实现，Python 3.9 兼容；LLM 能力通过依赖注入接入（B.4 接右脑 Qwen）。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-04
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from elr_sellm.core_dev.deep_reasoning_abstractions import (
        Rule,
        RuleGraph,
        RuleType,
        RuleSource,
        ReasoningMethod,
    )
except (ImportError, OSError):
    try:
        from deep_reasoning_abstractions import (
            Rule,
            RuleGraph,
            RuleType,
            RuleSource,
            ReasoningMethod,
        )
    except (ImportError, OSError):
        Rule = RuleGraph = None
        RuleType = RuleSource = ReasoningMethod = None


# ============================================================
# 常量
# ============================================================

# 三路置信度（抽取即初值，后续 verify() 演化）
CONF_TEMPLATE = 0.85      # 模板路：强句式信号
CONF_LLM = 0.70           # LLM 路：语义抽取但可能幻觉
CONF_STATISTICAL = 0.45   # 统计路：关联假设，弱规则

# 规则 ID 前缀
_RULE_ID_PREFIX = "EX-"

# 联结词（注意：或者/或 只属于析取切分，不能出现在合取切分中）
_AND_SPLIT = re.compile(r"并且|且|同时|，(?!\s*$)")
_OR_SPLIT = re.compile(r"或者|或")
_NEG_PREFIX = ("没有", "不是", "不会", "不能", "没有", "无", "非", "未", "不", "没")

# 前件/结论清洗：句首停用词（只保留多字引导词；
# 单字情态词会/能/将/要交由情态正则处理（要求主语≥2字），
# 不单字词首剥除，以免误伤"能见度/有理数/有机物"等以该字开头的名词）
_LEAD_STOP = (
    "那么就", "那么", "则会", "就会",
    "意味着", "说明", "表示", "导致", "引起", "是指",
)
_TAIL_STOP = ("的情况", "的时候", "的话", "的", "了", "着", "过")

# 概念过滤停用词（统计路）
_CONCEPT_STOP = {
    "如果", "那么", "因为", "所以", "我们", "可以", "一个", "这个", "那个",
    "就是", "但是", "而且", "以及", "对于", "根据", "通过", "进行", "具有",
    "存在", "可能", "应该", "需要", "表示", "称为", "它们", "他们", "她们",
    "这是", "那是", "其中", "如下", "例如", "比如", "这里", "那里", "什么",
    "怎么", "如何", "为什么", "已经", "正在", "将要", "能够", "认为", "知道",
    "看到", "发现", "产生", "形成", "出现", "发生", "作为", "成为", "属于",
}

_PUNCT = "，。；；！？、,.;!?：:“”\"'‘’（）()【】[]《》<>…—· \t\n\r"


# ============================================================
# 中文命题解析工具
# ============================================================

def _strip_punct(s: str) -> str:
    return s.strip().strip(_PUNCT).strip()


def _clean_atom(raw: str) -> str:
    """清洗原子命题：去标点、去句首/句尾停用词、否定词归一化为 not(...)"""
    s = _strip_punct(raw)
    negated = False
    for neg in _NEG_PREFIX:
        if s.startswith(neg):
            s = s[len(neg):]
            negated = True
            break
    for lead in _LEAD_STOP:
        if s.startswith(lead):
            s = s[len(lead):]
    for tail in _TAIL_STOP:
        if s.endswith(tail):
            s = s[: -len(tail)]
    s = _strip_punct(s)
    # 情态动词归一化：X会/能/将/要Y → XY（X至少2字，避免误伤"社会/机会"等词）
    s = re.sub(r"^(.{2,}?)(?:会|能|将要?|就会)(.+)$", r"\1\2", s)
    s = _strip_punct(s)
    if not s:
        return ""
    return "not({0})".format(s) if negated else s


def _parse_guard(clause: str) -> str:
    """
    把中文条件句解析为形式化前件表达式。

    支持：且/并且/同时 → and(...)；或者/或 → or(...)；不/非/没有 → not(...)
    混合联结词：先按 and 切，再按 or 切，生成 and(or(...), 原子) 嵌套。
    """
    s = _strip_punct(clause)
    and_pieces = [p for p in _AND_SPLIT.split(s) if _strip_punct(p)]
    or_groups: List[str] = []
    for piece in and_pieces:
        or_pieces = [p for p in _OR_SPLIT.split(piece) if _strip_punct(p)]
        atoms = [a for a in (_clean_atom(p) for p in or_pieces) if a]
        if not atoms:
            continue
        if len(atoms) == 1:
            or_groups.append(atoms[0])
        else:
            or_groups.append("or({0})".format(", ".join(atoms)))
    if not or_groups:
        return ""
    if len(or_groups) == 1:
        return or_groups[0]
    return "and({0})".format(", ".join(or_groups))


def _atoms_in_expr(expr: str) -> List[str]:
    """提取形式化表达式中的原子命题（剔除 and/or/not/imp 等函子词）"""
    tokens = re.findall(r"[a-zA-Z_]\w*|[\u4e00-\u9fff]+", expr)
    functors = {"and", "or", "not", "imp", "eq", "def", "op", "prop", "rel", "cooccur"}
    seen: List[str] = []
    for t in tokens:
        if t in functors:
            continue
        if t not in seen:
            seen.append(t)
    return seen


def _split_top_level_args(s: str) -> List[str]:
    """按顶层逗号切分参数（括号内逗号不切），与因果头 _split_top_level 同构"""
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
    parts.append("".join(cur).strip())
    return parts


# ============================================================
# 规律抽取管线
# ============================================================

class RuleExtractionPipeline:
    """
    规律抽取管线：自然语言语料 → List[Rule]（A.2 统一规则结构）

    用法：
        pipe = RuleExtractionPipeline()
        rules = pipe.extract("如果下雨，那么地面会湿。……")
        rules, graph = pipe.extract_to_graph(text)   # 顺带构建 RuleGraph
    """

    def __init__(
        self,
        llm_callable: Optional[Callable[[str], str]] = None,
        min_cooccur: int = 2,
    ) -> None:
        """
        Args:
            llm_callable: 可选 LLM 调用函数 (prompt: str) -> str（返回 JSON 数组文本）。
                          None 时 LLM 路自动跳过（纯本地两路）。
            min_cooccur: 统计路概念共现阈值（同句共现次数 ≥ 该值才出弱规则）。
        """
        self.llm_callable = llm_callable
        self.min_cooccur = min_cooccur

        self._rule_seq = 0
        self.last_rules: List[Any] = []
        self.stats: Dict[str, int] = {
            "template": 0,        # 模板路产出（去重前）
            "statistical": 0,     # 统计路产出（去重前）
            "llm": 0,             # LLM 路产出（去重前）
            "llm_errors": 0,      # LLM 路失败次数（调用/解析异常）
            "deduped": 0,         # 去重合并条数
            "total": 0,           # 最终规则数
        }

    # --------------------------------------------------------
    # A.4 契约入口
    # --------------------------------------------------------

    def extract(self, text: str) -> List[Any]:
        """
        从自然语言文本抽取形式化规则。

        Args:
            text: 中文/中英混合语料
        Returns:
            List[Rule]：抽不到任何规则时返回空列表（缺失可见，不编造）
        """
        self._rule_seq = 0
        self.stats = {
            "template": 0, "statistical": 0, "llm": 0,
            "llm_errors": 0, "deduped": 0, "total": 0,
        }

        if not text or not str(text).strip():
            self.last_rules = []
            return []

        sentences = self._split_sentences(str(text))

        # ---- L1 模板路 ----
        candidates: List[Tuple[str, RuleType, str, str, Dict[str, Any]]] = []
        for sent in sentences:
            candidates.extend(self._extract_template(sent))
        self.stats["template"] = len(candidates)

        # ---- L2 统计路 ----
        stat_rules = self._extract_statistical(sentences)
        self.stats["statistical"] = len(stat_rules)

        # ---- L3 LLM 路（可选注入，异常静默）----
        llm_rules = self._extract_llm(text)
        self.stats["llm"] = len(llm_rules)

        # ---- 统一去重 + 编号 ----
        merged: Dict[str, Any] = {}
        order: List[str] = []

        def _ingest(formal: str, rtype: RuleType, name: str,
                    desc: str, conf: float, meta: Dict[str, Any],
                    inputs: List[str], outputs: List[str]) -> None:
            key = self._dedupe_key(formal)
            if key in merged:
                rule = merged[key]
                rule.confidence = max(rule.confidence, conf)
                rule.metadata["freq"] = int(rule.metadata.get("freq", 1)) + 1
                self.stats["deduped"] += 1
                return
            rule = self._make_rule(rtype, name, formal, desc, conf, meta, inputs, outputs)
            merged[key] = rule
            order.append(key)

        for formal, rtype, name, desc, meta in candidates:
            ins, outs = self._io_from_formal(formal)
            _ingest(formal, rtype, name, desc, CONF_TEMPLATE, meta, ins, outs)
        for formal, rtype, name, desc, meta in stat_rules:
            ins, outs = self._io_from_formal(formal)
            _ingest(formal, rtype, name, desc, CONF_STATISTICAL, meta, ins, outs)
        for formal, rtype, name, desc, meta in llm_rules:
            ins, outs = self._io_from_formal(formal)
            _ingest(formal, rtype, name, desc, CONF_LLM, meta, ins, outs)

        rules = [merged[k] for k in order]
        self.last_rules = rules
        self.stats["total"] = len(rules)
        return rules

    def extract_to_graph(self, text: str) -> Tuple[List[Any], Any]:
        """抽取并直接构建 RuleGraph（含依赖边）"""
        rules = self.extract(text)
        graph = self.build_graph(rules)
        return rules, graph

    def build_graph(self, rules: List[Any]) -> Any:
        """把规则列表装入 RuleGraph 并构建依赖边"""
        graph = RuleGraph()
        for rule in rules:
            graph.add_rule(rule)
        try:
            graph.build_dependency_edges()
        except Exception:
            pass
        return graph

    # --------------------------------------------------------
    # L1 模板路
    # --------------------------------------------------------

    def _extract_template(
        self, sent: str
    ) -> List[Tuple[str, RuleType, str, str, Dict[str, Any]]]:
        """单句模板抽取，返回 (formal, type, name, desc, metadata) 列表"""
        out: List[Tuple[str, RuleType, str, str, Dict[str, Any]]] = []
        s = _strip_punct(sent)
        if not s:
            return out

        def meta(extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
            m = {"path": "template", "sentence": sent, "method": ReasoningMethod.EXTRACTION}
            if extra:
                m.update(extra)
            return m

        # 1) 蕴含：若/如果/假如/当/只要 P，（则/那么/就）Q
        #    结论取最后一个逗号段，支持前件内部含逗号（"若A或B，且C，则Q"）
        m = re.match(
            r"^(?:若|如果|假如|当|只要)\s*(.+?)[，,]\s*"
            r"(?:那么就|那么|则会|则|就会|就)?\s*([^，,]+?)$",
            s,
        )
        if m:
            guard = _parse_guard(m.group(1))
            concl = _clean_atom(m.group(2))
            if guard and concl:
                formal = "imp({0}, {1})".format(guard, concl)
                name = "蕴含：{0}".format(concl[:14])
                out.append((formal, RuleType.RELATION, name, sent, meta()))

        # 2) 全称：所有/凡是/任何 X 都（是/会/为）Y
        m = re.match(
            r"^(?:所有|凡是|任何|每一个)\s*(.+?)\s*都?\s*(?:是|会|为|能)\s*(.+?)$", s
        )
        if m:
            subj = _clean_atom(m.group(1))
            pred = _clean_atom(m.group(2))
            if subj and pred and not subj.startswith("not(") and not pred.startswith("not("):
                formal = "imp({0}, {1})".format(subj, pred)
                name = "全称蕴含：{0}→{1}".format(subj[:8], pred[:8])
                out.append((formal, RuleType.RELATION, name, sent, meta({"universal": True})))

        # 3) 定义：X 是指/定义为/指的是/称之为 Y
        m = re.match(r"^(.+?)\s*(?:是指|定义为|指的是|称之为|称为|叫做)\s*(.+?)$", s)
        if m:
            concept = _strip_punct(m.group(1))
            definition = _strip_punct(m.group(2))
            if concept and definition:
                formal = "def({0}, {1})".format(concept, definition)
                name = "定义：{0}".format(concept[:12])
                out.append((formal, RuleType.RELATION, name, sent, meta()))

        # 4) 运算律（泛化规则，非具体算式）
        op_map = [
            (r"加法|相加|两数.*加|求和", "+", "加法运算", ["a", "b"], ["r"]),
            (r"减法|相减|两数.*减|求差", "-", "减法运算", ["a", "b"], ["r"]),
            (r"乘法|相乘|两数.*乘|求积", "*", "乘法运算", ["x", "y"], ["r"]),
            (r"除法|相除|两数.*除", "/", "除法运算", ["a", "b"], ["r"]),
        ]
        for pattern, sym, label, ins, outs in op_map:
            if re.search(pattern, s):
                formal = "op({0}, {1}, {2}, '{3}')".format(ins[0], ins[1], outs[0], sym)
                out.append((
                    formal, RuleType.OPERATION, "运算律：{0}".format(label),
                    sent, meta({"inputs_hint": ins, "outputs_hint": outs}),
                ))
        if re.search(r"平方", s):
            out.append((
                "op(x, x, r, '*')", RuleType.OPERATION, "运算律：平方",
                sent, meta({"square": True, "inputs_hint": ["x"], "outputs_hint": ["r"]}),
            ))

        return out

    # --------------------------------------------------------
    # L2 统计路（同句概念共现 → 弱关联假设）
    # --------------------------------------------------------

    def _extract_statistical(
        self, sentences: List[str]
    ) -> List[Tuple[str, RuleType, str, str, Dict[str, Any]]]:
        from collections import Counter

        pair_counter: Counter = Counter()
        pair_sents: Dict[Tuple[str, str], str] = {}

        for sent in sentences:
            concepts = self._concepts_of(sent)
            for a, b in self._pairs(concepts):
                pair_counter[(a, b)] += 1
                pair_sents.setdefault((a, b), sent)

        out: List[Tuple[str, RuleType, str, str, Dict[str, Any]]] = []
        for (a, b), cnt in sorted(pair_counter.items(), key=lambda kv: -kv[1]):
            if cnt < self.min_cooccur:
                continue
            formal = "rel({0}, {1})".format(a, b)
            name = "共现关联：{0}↔{1}".format(a[:6], b[:6])
            sent = pair_sents[(a, b)]
            meta = {
                "path": "statistical", "sentence": sent,
                "weak": True, "cooccur_count": cnt,
                "method": ReasoningMethod.EXTRACTION,
            }
            out.append((formal, RuleType.RELATION, name, sent, meta))
        return out

    # 统计路切词：多字虚词/连词先切，再切单字虚词（顺序敏感）
    _CONCEPT_SPLIT_MULTI = (
        "导致", "引起", "造成", "使得", "引发", "产生", "发生", "成为",
        "如果", "那么", "因为", "所以", "虽然", "但是", "然后", "并且", "或者",
        "以及", "对于", "根据", "通过", "进行", "具有", "存在",
    )
    _CONCEPT_SPLIT_CHARS = (
        "时的了后和与在把被让使令向从到为也都就还又很最更会能将要应不没"
        "高低多少大小好坏强弱快慢新旧"
    )

    def _concepts_of(self, sent: str) -> List[str]:
        """句中概念抽取：虚词/连词切分后取2-6字汉字串，去停用词，去被包含短词"""
        s = sent
        for w in self._CONCEPT_SPLIT_MULTI:
            s = s.replace(w, " ")
        for ch in self._CONCEPT_SPLIT_CHARS:
            s = s.replace(ch, " ")
        raw = re.findall(r"[\u4e00-\u9fff]{2,6}", s)
        concepts: List[str] = []
        for w in raw:
            if w in _CONCEPT_STOP:
                continue
            concepts.append(w)
        # 去除同句内被更长概念包含的短词（如"规则"被"规则抽取"包含）
        result: List[str] = []
        for w in concepts:
            if any(w != other and w in other for other in concepts):
                continue
            if w not in result:
                result.append(w)
        return result

    @staticmethod
    def _pairs(concepts: List[str]) -> List[Tuple[str, str]]:
        pairs = []
        for i in range(len(concepts)):
            for j in range(i + 1, len(concepts)):
                a, b = sorted((concepts[i], concepts[j]))
                pairs.append((a, b))
        return pairs

    # --------------------------------------------------------
    # L3 LLM 路（可选注入）
    # --------------------------------------------------------

    _LLM_PROMPT = (
        "你是规律抽取引擎。从下面语料中抽取可形式化的规则，"
        "只输出 JSON 数组，每个元素形如：\n"
        '{ "name": "规则名", "type": "imp|def|op", '
        '"condition": "前件（中文，可用且/或/不）", "conclusion": "后件/定义内容/运算描述" }\n'
        "抽不到就输出 []。不要输出任何解释。\n语料：\n"
    )

    def _extract_llm(
        self, text: str
    ) -> List[Tuple[str, RuleType, str, str, Dict[str, Any]]]:
        if self.llm_callable is None:
            return []
        try:
            # 注意：prompt 内含 JSON 花括号，不能用 str.format，改用拼接
            raw = self.llm_callable(self._LLM_PROMPT + text[:2000])
            items = self._parse_llm_json(raw)
        except Exception:
            self.stats["llm_errors"] += 1
            return []

        out: List[Tuple[str, RuleType, str, str, Dict[str, Any]]] = []
        for item in items:
            try:
                parsed = self._llm_item_to_rule(item)
                if parsed:
                    out.append(parsed)
            except Exception:
                continue
        return out

    @staticmethod
    def _parse_llm_json(raw: str) -> List[Dict[str, Any]]:
        """从 LLM 输出中容错提取 JSON 数组"""
        if not raw:
            return []
        try:
            data = json.loads(raw)
            return data if isinstance(data, list) else []
        except Exception:
            pass
        m = re.search(r"\[.*\]", raw, re.S)
        if not m:
            return []
        try:
            data = json.loads(m.group(0))
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _llm_item_to_rule(
        self, item: Dict[str, Any]
    ) -> Optional[Tuple[str, RuleType, str, str, Dict[str, Any]]]:
        if not isinstance(item, dict):
            return None
        rtype_raw = str(item.get("type", "imp")).strip().lower()
        name = str(item.get("name", "LLM抽取规则"))[:20]
        cond = str(item.get("condition", "")).strip()
        concl = str(item.get("conclusion", "")).strip()
        meta = {"path": "llm", "method": ReasoningMethod.EXTRACTION, "llm_name": name}

        if rtype_raw == "def" and cond and concl:
            formal = "def({0}, {1})".format(_strip_punct(cond), _strip_punct(concl))
            return formal, RuleType.RELATION, "LLM定义：{0}".format(name), cond, meta
        if rtype_raw == "op":
            sym = self._op_sym_from_text(concl or cond)
            if sym:
                formal = "op(a, b, r, '{0}')".format(sym)
                return formal, RuleType.OPERATION, "LLM运算：{0}".format(name), concl, meta
            return None
        # 默认 imp
        guard = _parse_guard(cond)
        atom = _clean_atom(concl)
        if guard and atom:
            formal = "imp({0}, {1})".format(guard, atom)
            return formal, RuleType.RELATION, "LLM蕴含：{0}".format(name), cond, meta
        return None

    @staticmethod
    def _op_sym_from_text(text: str) -> Optional[str]:
        if re.search(r"加|求和|加法|\+", text):
            return "+"
        if re.search(r"减|求差|减法|-", text):
            return "-"
        if re.search(r"乘|求积|乘法|\*|×", text):
            return "*"
        if re.search(r"除|商|除法|/", text):
            return "/"
        return None

    # --------------------------------------------------------
    # 组装工具
    # --------------------------------------------------------

    def _make_rule(
        self, rtype: RuleType, name: str, formal: str, desc: str,
        conf: float, meta: Dict[str, Any],
        inputs: List[str], outputs: List[str],
    ) -> Any:
        self._rule_seq += 1
        rule_id = "{0}{1:04d}".format(_RULE_ID_PREFIX, self._rule_seq)
        return Rule(
            id=rule_id,
            type=rtype,
            name=name,
            formal_expression=formal,
            inputs=inputs,
            outputs=outputs,
            description=desc,
            confidence=conf,
            verification_count=0,
            source=RuleSource.EXTRACTED,
            created_at=time.time(),
            last_verified_at=time.time(),
            metadata=meta,
        )

    @staticmethod
    def _dedupe_key(formal: str) -> str:
        """去重 key：去所有空白 + 引号统一"""
        return re.sub(r"\s+", "", formal).replace("“", '"').replace("”", '"')

    @staticmethod
    def _io_from_formal(formal: str) -> Tuple[List[str], List[str]]:
        """从形式化表达式推断 inputs/outputs（括号感知，嵌套表达式安全）"""
        m = re.match(r"^([a-zA-Z_]\w*)\s*\((.*)\)$", formal.strip(), re.S)
        if not m:
            return [], []
        head = m.group(1)
        args = [a.strip() for a in _split_top_level_args(m.group(2)) if a.strip()]
        if head == "imp":
            guard_atoms = _atoms_in_expr(args[0]) if args else []
            concl_atoms = _atoms_in_expr(args[1]) if len(args) > 1 else []
            return guard_atoms, concl_atoms
        if head in ("def", "eq"):
            atoms = _atoms_in_expr(formal)
            return atoms[:1], atoms[1:2]
        if head == "op":
            # op(a, b, r, '+')：输出为倒数第二个参数（符号前）
            vars_ = [a for a in args if re.match(r"^[a-zA-Z_]\w*$", a)]
            if len(vars_) >= 2:
                return vars_[:-1], [vars_[-1]]
            return vars_, []
        if head in ("rel", "cooccur"):
            atoms = _atoms_in_expr(formal)
            return atoms, []
        return _atoms_in_expr(formal), []

    @staticmethod
    def _split_sentences(text: str) -> List[str]:
        parts = re.split(r"[。；;\n！!？?]", text)
        return [p.strip() for p in parts if p and p.strip()]


# ============================================================
# 自测入口
# ============================================================

if __name__ == "__main__":
    demo = (
        "如果下雨，那么地面会湿。若气温低于零度且路面湿，则路面结冰。"
        "所有偶数都是整数。质数是指大于1且只能被1和自身整除的自然数。"
        "两数相加满足交换律。乘法是加法的累积。"
        "下雨后路滑，事故增多。下雨时路滑，拥堵严重。"
        "高温导致干旱。高温导致火灾。"
    )
    pipe = RuleExtractionPipeline()
    rules = pipe.extract(demo)
    print("抽取到 {0} 条规则：".format(len(rules)))
    for r in rules:
        print("  [{0}] {1} | {2} | conf={3:.2f} | {4}".format(
            r.id, r.name, r.formal_expression, r.confidence,
            r.metadata.get("path"),
        ))
    print("统计：", pipe.stats)
