# -*- coding: utf-8 -*-
"""
ELR-SELLM 右脑深度推理架构 · Phase C.2
纠错自洽头（Coherence Head）—— 右脑 L4 / S5 质检门

职责：在输出交付前对文本做自洽性质检，发现
  - 自相矛盾（同一命题既肯定又否定）
  - 数值冲突（同一指标大于X又小于X 等硬冲突）
  - 逻辑跳跃/无据强断（结论无论据支撑）
  - 占位/编造标记（TODO/待补充/暂无数据 等）
  - 过度含糊（可能/也许/似乎 密集）
并给出严重度分级。决策 D-04：CRITICAL 级**只报告不自动修改**
（宁可回退也不输出伪结论），由调用方决定是否回退/人工复核。

契约（右脑 _stage5_deliverable_generation 调用）：
  CoherenceHead()                                  # 无参构造
  check(content: str, context=None) -> Dict
      返回 {passed, issues:[{type,severity,message,span}], severity_max, score, context_provided}

严重度：NONE < MINOR < MAJOR < CRITICAL
  passed = severity_max in (NONE, MINOR)   # MAJOR/CRITICAL 即不通过

设计原则：
  - 低误报优先（质检门误报会干扰正常表达）：反义对只取多字词、条件/选择句不报矛盾；
  - 纯标准库、确定性；缺失可见（空内容返回 NONE + note，不编造问题）；
  - 只诊断不篡改。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-04
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional


# ============================================================
# 严重度
# ============================================================
SEV_NONE = "NONE"
SEV_MINOR = "MINOR"
SEV_MAJOR = "MAJOR"
SEV_CRITICAL = "CRITICAL"
_SEV_RANK = {SEV_NONE: 0, SEV_MINOR: 1, SEV_MAJOR: 2, SEV_CRITICAL: 3}

# 多字反义对（同一句中对同一对象同时出现→硬矛盾；刻意排除单字"对/错/真/假"以免介词误报）
_ANTONYMS = [
    ("有效", "无效"), ("正确", "错误"), ("成立", "不成立"), ("可能", "不可能"),
    ("一致", "不一致"), ("相等", "不相等"), ("相同", "不相同"), ("稳定", "不稳定"),
    ("合理", "不合理"), ("可行", "不可行"), ("确定", "不确定"), ("收敛", "不收敛"),
    ("满足", "不满足"), ("适用", "不适用"), ("相关", "不相关"), ("对称", "不对称"),
]

# 条件/选择连接词：出现则该句为多分支假设，反义对属不同分支，不判矛盾
_BRANCH_MARKERS = ("如果", "若", "假如", "假设", "当", "在", "否则", "不然",
                   "或者", "要么", "还是", "一方面", "另一方面", "反之", "而当")

# 无据强断词（结论性强但不含论证）
_BARE_ASSERTIONS = ("显然", "毋庸置疑", "毫无疑问", "众所周知", "不言而喻", "理所应当", "理所当然")

# 占位/编造标记
_PLACEHOLDERS = ["TODO", "FIXME", "XXX", "待补充", "待完善", "待定", "占位",
                 "placeholder", "此处省略", "暂无数据", "暂未", "待确认", "需要补充",
                 "我不知道但", "瞎猜", "编造"]

# 含糊词（密集出现→过度含糊）
_VAGUE_WORDS = ("可能", "也许", "或许", "似乎", "好像", "大概", "估计", "据说", "应该是")

# 强结论词（用于逻辑跳跃检测）
_CONCLUSION_WORDS = ("因此", "所以", "由此可见", "综上", "结论是", "故")

_SENT_SPLIT = re.compile(r"[。！？!?；;\n]+")


class CoherenceHead:
    """
    纠错自洽头（右脑 L4 质检门）

    用法（右脑 S5 自动接入）：
        head = CoherenceHead()
        result = head.check("……待交付文本……", context=None)
        if not result["passed"] and result["severity_max"] == "CRITICAL":
            ...  # D-04：回退/人工复核，不自动改写
    """

    def __init__(self, vague_threshold: int = 3) -> None:
        self.vague_threshold = vague_threshold

    # ============================================================
    # 主入口
    # ============================================================

    def check(self, content: str, context: Optional[Any] = None) -> Dict[str, Any]:
        text = content if isinstance(content, str) else (str(content) if content else "")
        issues: List[Dict[str, Any]] = []

        # 缺失可见：空内容不编造问题
        if not text.strip():
            return {
                "passed": True,
                "issues": [],
                "severity_max": SEV_NONE,
                "score": 1.0,
                "context_provided": context is not None,
                "note": "empty_content",
            }

        sentences = [s.strip() for s in _SENT_SPLIT.split(text) if s.strip()]
        issues.extend(self._check_contradiction(sentences))
        issues.extend(self._check_numeric_conflict(sentences))
        issues.extend(self._check_placeholder(text))
        issues.extend(self._check_bare_assertion(sentences, text))
        issues.extend(self._check_vagueness(text))

        severity_max = SEV_NONE
        for it in issues:
            if _SEV_RANK[it["severity"]] > _SEV_RANK[severity_max]:
                severity_max = it["severity"]

        score = self._score(issues)
        return {
            "passed": _SEV_RANK[severity_max] <= _SEV_RANK[SEV_MINOR],
            "issues": issues,
            "severity_max": severity_max,
            "score": round(score, 4),
            "context_provided": context is not None,
            "n_issues": len(issues),
        }

    # ============================================================
    # 各维度检查
    # ============================================================

    def _check_contradiction(self, sentences: List[str]) -> List[Dict[str, Any]]:
        """自相矛盾：同句（且非条件/选择句）出现多字反义对"""
        out = []
        for s in sentences:
            if any(mk in s for mk in _BRANCH_MARKERS):
                continue  # 多分支假设句，反义属不同条件，不判矛盾
            for pos, neg in _ANTONYMS:
                if pos in s and neg in s:
                    out.append({
                        "type": "contradiction",
                        "severity": SEV_CRITICAL,
                        "message": "同一句中对同一对象既肯定「{0}」又否定（出现「{1}」），自相矛盾".format(pos, neg),
                        "span": s[:40],
                    })
                    break  # 每句至多报一条反义矛盾
        return out

    def _check_numeric_conflict(self, sentences: List[str]) -> List[Dict[str, Any]]:
        """数值硬冲突：同句中下界（大于/超过 X）与上界（小于/不超过 Y）矛盾（X>=Y 即无解）"""
        out = []
        # 上界（上限/否定）模式：长词在前，优先匹配
        upper_pat = re.compile(
            r"(?:不能超过|不得超过|不超过|不大于|不高于|小于|低于|"
            r"最多|至多|上限|≤|<)\s*([0-9]+(?:\.[0-9]+)?)")
        # 下界（下限/肯定）模式
        lower_pat = re.compile(
            r"(?:不少于|不低于|不小于|超过|大于|高于|至少|下限|≥|>)\s*([0-9]+(?:\.[0-9]+)?)")
        for s in sentences:
            if any(mk in s for mk in _BRANCH_MARKERS):
                continue
            # 先找上界并掩码，避免"不能超过100"里的"超过"被下界正则误吞
            ub_matches = list(upper_pat.finditer(s))
            ub_set = {float(m.group(1)) for m in ub_matches}
            masked = list(s)
            for m in ub_matches:
                for i in range(m.start(), m.end()):
                    masked[i] = " "
            lb_set = {float(x) for x in lower_pat.findall("".join(masked))}
            # 存在 下界 >= 上界 → 区间无解，硬冲突
            conflict = [(lb, ub) for lb in lb_set for ub in ub_set if lb >= ub]
            if conflict:
                lb0, ub0 = conflict[0]
                out.append({
                    "type": "numeric_conflict",
                    "severity": SEV_CRITICAL,
                    "message": "数值边界冲突：要求大于/超过 {0}，又要求小于/不超过 {1}，区间无解".format(lb0, ub0),
                    "span": s[:40],
                })
        return out

    def _check_placeholder(self, text: str) -> List[Dict[str, Any]]:
        """占位/编造标记"""
        out = []
        low = text
        for ph in _PLACEHOLDERS:
            if ph in low or (ph.isalpha() and ph.lower() in text.lower()):
                out.append({
                    "type": "placeholder",
                    "severity": SEV_MAJOR,
                    "message": "出现未完成/占位/编造标记「{0}」，交付内容不应含占位".format(ph),
                    "span": ph,
                })
        return out

    def _check_bare_assertion(self, sentences: List[str], text: str) -> List[Dict[str, Any]]:
        """无据强断/逻辑跳跃：强断词出现但全文论据过短"""
        out = []
        hits = [w for w in _BARE_ASSERTIONS if w in text]
        if hits:
            # 有强断但缺少论据支撑（全文过短或无因果展开）→ 跳跃
            has_evidence = any(c in text for c in _CONCLUSION_WORDS) or len(text) >= 40
            sev = SEV_MINOR if has_evidence else SEV_MAJOR
            out.append({
                "type": "logic_jump",
                "severity": sev,
                "message": "出现无据强断词「{0}」，结论应给出论据/推导支撑".format("、".join(hits[:3])),
                "span": hits[0],
            })
        return out

    def _check_vagueness(self, text: str) -> List[Dict[str, Any]]:
        """过度含糊：含糊词密集"""
        count = sum(text.count(w) for w in _VAGUE_WORDS)
        if count >= self.vague_threshold:
            return [{
                "type": "over_vague",
                "severity": SEV_MINOR,
                "message": "含糊表述（可能/也许/似乎等）出现{0}次，结论确定性不足".format(count),
                "span": "",
            }]
        return []

    @staticmethod
    def _score(issues: List[Dict[str, Any]]) -> float:
        penalty = 0.0
        for it in issues:
            if it["severity"] == SEV_CRITICAL:
                penalty += 0.6
            elif it["severity"] == SEV_MAJOR:
                penalty += 0.3
            else:
                penalty += 0.1
        return max(0.0, 1.0 - penalty)


# ============================================================
# 自测入口
# ============================================================

if __name__ == "__main__":
    head = CoherenceHead()
    samples = [
        "该方案在实验中是有效的，所有指标均达到预期。",
        "这个结论是正确的，同时也是错误的。",
        "结果超过100，而另一组数据又小于50。",
        "如果温度升高则系统稳定，否则系统不稳定。",   # 条件句，不应报矛盾
        "TODO：此处待补充具体数据。",
        "这显然是最优方案。",
        "这可能是原因，也许在别处，似乎还要看看，大概如此。",
    ]
    for s in samples:
        r = head.check(s)
        print("[{0}] score={1} issues={2} | {3}".format(
            r["severity_max"], r["score"], r["n_issues"], s[:30]))
        for it in r["issues"]:
            print("    -", it["type"], it["severity"], it["message"][:40])
