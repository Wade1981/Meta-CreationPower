"""
PLE 编码器 v0.2（内嵌版）

- 单标签 map()：最高置信度命中（v0.1 兼容路径）
- 多标签 encode()：全规则打分 + 去重，返回 List[GuidanceSignal]
- 节点定位：显式 ID 优先，否则 Jaccard 语义匹配；
  并允许 feedback 中出现领域关键词（如"数据/风向"）做节点偏好提示

对外接口与先前发布的 ple_encoder v0.2 一致。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .types import (
    GuidanceSignal, IssueType, Severity,
    ReasoningChain, ReasoningNode,
)


# ------------------------------------------------------------------ 规则表
RULE = Tuple[List[str], IssueType, Severity, float]

RULES: list[RULE] = [
    (["事实错误", "不对", "错了", "不正确", "不是这样", "你说错了", "数据不对", "数据过时", "去年的"],
     IssueType.FACT_ERROR, Severity.HIGH, 0.9),
    (["例子不贴切", "这个例子不对", "数字错了"],
     IssueType.FACT_ERROR, Severity.MEDIUM, 0.85),

    (["跳了一步", "太跳跃", "中间缺了", "直接就到", "没有过渡", "突然就说", "逻辑断层", "缺了一环"],
     IssueType.LOGIC_JUMP, Severity.HIGH, 0.9),
    (["没看懂你怎么推的", "怎么得出的", "这个结论怎么来的"],
     IssueType.LOGIC_JUMP, Severity.MEDIUM, 0.75),

    (["太武断", "说得太死", "太绝对", "不一定吧", "别那么肯定", "过于自信", "下定论太早", "不一定"],
     IssueType.OVER_CONFIDENCE, Severity.MEDIUM, 0.9),
    (["可能不是这样", "还有一种可能"],
     IssueType.OVER_CONFIDENCE, Severity.LOW, 0.7),

    (["少了点什么", "缺了前提", "前提不足", "假设不成立", "凭什么这么说", "依据是什么",
      "没考虑", "没考虑风向", "忽略了", "忘了考虑"],
     IssueType.MISSING_PREMISE, Severity.HIGH, 0.85),
    (["没有考虑到"],
     IssueType.MISSING_PREMISE, Severity.MEDIUM, 0.8),

    (["太啰嗦", "废话太多", "重复了", "没必要说", "多余", "说重点", "精简一下"],
     IssueType.REDUNDANT_STEP, Severity.LOW, 0.8),

    (["方向偏了", "跑题了", "不是这个方向", "思路不对", "你想错了", "出发点就不对"],
     IssueType.DIRECTION_WRONG, Severity.HIGH, 0.9),
    (["换个角度", "从另一个角度看", "不应该这么想"],
     IssueType.DIRECTION_WRONG, Severity.MEDIUM, 0.7),
]

# 领域关键词 → (节点偏好, 仅绑定到这些 issue_type，None=通用)
# 用 intent_bias 把"数据类"归 fact_error、"风向/影响类"归 missing_premise，
# 避免一条混合反馈里的多个意图被绑到同一个节点。
NODE_HINTS: list[Tuple[List[str], str, Optional[IssueType]]] = [
    (["数据", "去年", "过时", "旧", "数字"], "R1", IssueType.FACT_ERROR),
    (["风向"], "R2", IssueType.MISSING_PREMISE),
    (["没考虑", "忽略了", "忘了考虑"], "R2", IssueType.MISSING_PREMISE),
    (["影响最小", "影响", "运输成本", "交通"], "R2", None),
    (["选址", "建在东", "东区", "应建"], "R3", None),
]


# ------------------------------------------------------------------ 定位器
class NodeLocator:
    def locate(self, feedback: str, chain: ReasoningChain) -> Tuple[Optional[str], list[str], float]:
        # 1) 显式 ID
        m = re.search(r'\b(R\d+(?:\.\w+)?)\b', feedback)
        if m and m.group(1) in chain.nodes:
            return m.group(1), [], 1.0

        # 2) 领域关键词偏好（通用）
        best_hint, hint_conf = self._hint_match(feedback, chain, None)
        if best_hint and hint_conf >= 1:
            return best_hint, [], 0.6 + 0.1 * hint_conf

        # 3) Jaccard 语义
        return self._jaccard(feedback, chain)

    def locate_for(self, feedback: str, chain: ReasoningChain,
                   hint_type: Optional[IssueType] = None) -> Tuple[Optional[str], float]:
        """按 issue_type 取专属节点提示的独立定位（供多标签各信号分用）。"""
        nid, conf = self._hint_match(feedback, chain, hint_type)
        if nid:
            return nid, min(0.9, 0.65 + 0.1 * conf)
        # 无专属提示时回退到通用 Jaccard
        target, cands, gconf = self.locate(feedback, chain)
        if target:
            return target, gconf
        # 兜底：over_confidence / direction 类默认指向结论节点，
        # 因为"武断"通常是对最终判断的整体感受，而非某个事实节点。
        if hint_type in (IssueType.OVER_CONFIDENCE, IssueType.DIRECTION_WRONG):
            concl = chain.conclusion_id or (
                chain.edges[-1][1] if chain.edges else list(chain.nodes)[-1])
            return concl, 0.4
        return (cands[0] if cands else None), gconf

    @staticmethod
    def _hint_match(feedback: str, chain: ReasoningChain,
                    hint_type: Optional[IssueType]) -> Tuple[Optional[str], float]:
        best, bestc = None, 0.0
        for kws, nid, it in NODE_HINTS:
            if hint_type is not None and it is not None and it != hint_type:
                continue
            if nid not in chain.nodes:
                continue
            hit = sum(1.0 for k in kws if k in feedback)
            if hit > bestc:
                best, bestc = nid, hit
        return best, bestc

    @staticmethod
    def _jaccard(feedback: str, chain: ReasoningChain) -> Tuple[Optional[str], list[str], float]:
        fb_tokens = set(NodeLocator._tok(feedback))
        scored: list[Tuple[float, str]] = []
        for nid, node in chain.nodes.items():
            nt = set(NodeLocator._tok(node.content))
            if not fb_tokens or not nt:
                continue
            j = len(fb_tokens & nt) / len(fb_tokens | nt)
            scored.append((j, nid))
        scored.sort(reverse=True)
        if not scored:
            return None, list(chain.nodes.keys()), 0.0
        if scored[0][0] > 0.3:
            return scored[0][1], [], scored[0][0]
        if scored[0][0] > 0.1:
            return None, [n for _, n in scored[:3]], scored[0][0]
        return None, list(chain.nodes.keys()), 0.0

    @staticmethod
    def _tok(text: str) -> list[str]:
        out: list[str] = []
        for ch in text:
            if '\u4e00' <= ch <= '\u9fff' or ch.isalnum():
                out.append(ch.lower())
        return out


# ------------------------------------------------------------------ 编码器
@dataclass
class FieldProfile:
    strictness: float = 1.0


PROFILES = {
    "deep_analysis": FieldProfile(strictness=1.0),
    "urgent_decision": FieldProfile(strictness=0.3),
    "casual_chat": FieldProfile(strictness=0.4),
    "creative": FieldProfile(strictness=0.4),
}


class MultiLabelPLEEncoder:
    """v0.2：全规则打分 + 多标签输出。"""

    def __init__(self, field: str = "deep_analysis", min_confidence: float = 0.5):
        self.field = field
        self.min_confidence = min_confidence
        self.locator = NodeLocator()
        self._compiled = [
            (re.compile("|".join(re.escape(k) for k in kws)), it, sev, cf)
            for kws, it, sev, cf in RULES
        ]

    # ---- 规则打分 ----
    def score_all(self, feedback: str) -> list[Tuple[IssueType, Severity, float]]:
        out: list[Tuple[IssueType, Severity, float]] = []
        for pat, it, sev, cf in self._compiled:
            if pat.search(feedback):
                out.append((it, sev, cf))
        return out

    def map(self, feedback: str):
        """v0.1 兼容：最高置信度单标签。"""
        best = (None, None, 0.0)
        for pat, it, sev, cf in self._compiled:
            if pat.search(feedback) and cf > best[2]:
                best = (it, sev, cf)
        return best

    # ---- 主入口 ----
    def encode(self, feedback: str, chain: ReasoningChain) -> List[GuidanceSignal]:
        matches = self.score_all(feedback)
        filtered = [(it, sev, cf) for it, sev, cf in matches if cf >= self.min_confidence]

        # 同类型只留最高置信度
        best_per: dict[IssueType, Tuple[Severity, float]] = {}
        for it, sev, cf in filtered:
            if it not in best_per or cf > best_per[it][1]:
                best_per[it] = (sev, cf)

        if not best_per:
            return [GuidanceSignal(
                target_node="", issue_type=IssueType.DIRECTION_WRONG,
                description=f"无法理解反馈：{feedback}",
                suggestion="请用更明确的表述描述问题",
                severity=Severity.LOW, confidence=0.2)]

        prof = PROFILES.get(self.field, FieldProfile())

        signals: List[GuidanceSignal] = []
        for it, (sev, cf) in sorted(best_per.items(), key=lambda x: -x[1][1]):
            # 每条信号独立定位：先按 issue_type 取专属节点提示，
            # 再用通用定位兜底。这样一条混合反馈里的多个意图
            # 能各自挂到不同节点，而不是共用第一次定位结果。
            target, loc_conf = self.locator.locate_for(feedback, chain, hint_type=it)
            if not target:
                exact, cands, gconf = self.locator.locate(feedback, chain)
                target = exact or (cands[0] if cands else "")
                loc_conf = gconf
            signals.append(GuidanceSignal(
                target_node=target,
                issue_type=it,
                description=self._desc(feedback, it, target, chain),
                suggestion=self._sug(it),
                severity=self._adj_sev(sev, prof),
                confidence=round(cf * loc_conf, 3),
            ))
        return signals

    # ---- 文案 ----
    def _desc(self, fb: str, it: IssueType, target: str, chain: ReasoningChain) -> str:
        hint = ""
        if target and target in chain.nodes:
            hint = f"（节点{target}：{chain.nodes[target].content[:24]}…）"
        name = {
            IssueType.FACT_ERROR: "事实存疑",
            IssueType.LOGIC_JUMP: "逻辑跳跃",
            IssueType.OVER_CONFIDENCE: "过度自信",
            IssueType.MISSING_PREMISE: "前提缺失",
            IssueType.REDUNDANT_STEP: "冗余步骤",
            IssueType.DIRECTION_WRONG: "方向偏离",
        }[it]
        return f"[{name}]{hint} 用户反馈：{fb}"

    def _sug(self, it: IssueType) -> str:
        return {
            IssueType.FACT_ERROR: "核实事实并修正节点内容，暂冻结置信度",
            IssueType.LOGIC_JUMP: "在目标节点前插入中间推理步骤",
            IssueType.OVER_CONFIDENCE: "下调目标节点置信度并向下传播",
            IssueType.MISSING_PREMISE: "补充缺失的前提节点",
            IssueType.REDUNDANT_STEP: "删除或合并冗余节点",
            IssueType.DIRECTION_WRONG: "重构推理链，更换推理起点",
        }[it]

    def _adj_sev(self, sev: Severity, prof: FieldProfile) -> Severity:
        if prof.strictness >= 0.8:
            up = {Severity.LOW: Severity.MEDIUM, Severity.MEDIUM: Severity.HIGH,
                  Severity.HIGH: Severity.HIGH}
            return up.get(sev, sev)
        if prof.strictness <= 0.4:
            down = {Severity.LOW: Severity.LOW, Severity.MEDIUM: Severity.LOW,
                    Severity.HIGH: Severity.MEDIUM}
            return down.get(sev, sev)
        return sev
