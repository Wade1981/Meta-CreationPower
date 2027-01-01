"""
SOIL-ELR · L0 土壤基座（Soil Base）

职责：
1. 事实过滤器 —— 所有进入系统的断言先过三层切分闸门
   （可交叉核验 / 推断 / 观点），对应卷宗3.21「真实高于完美」纪律
2. 审计日志 —— 谁（碳基/硅基）、何时、改了哪条边、依据什么信号
3. 硅基贡献如实记录、不冒名

设计纪律：
- L0 不判断「这句话对不对」，只判断「这句话以什么强度进入系统」
- 任何写入主链的操作，必须经过 L0.gate() 放行
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Optional


class AssertionTier(str):
    """断言强度三层（沿用枢衡核验备忘录切分法）"""
    VERIFIABLE = "verifiable"     # 可交叉核验的事实
    INFERENCE = "inference"       # 合理推断，需实证填充
    OPINION = "opinion"           # 观点/感受/价值判断


@dataclass
class GateTicket:
    """一次准入判断的结果"""
    tier: str
    allowed: bool
    reason: str
    admission_tag: str = ""       # 写入主链时打的标签，如 [推断·待验证]

    def __repr__(self) -> str:
        flag = "✅放行" if self.allowed else "⛔拦截"
        return f"{flag}[{self.tier}] {self.reason}"


@dataclass
class AuditEntry:
    """审计日志的一条不可变记录"""
    ts: float
    actor: str            # 碳基: "X54" / 硅基: "奇点先生(SING-...)" / "系统"
    actor_kind: str       # carbon / silicon / system
    action: str           # write_node / apply_delta / revert / promote_rule ...
    target: str           # 节点/边/规则 ID
    signal_ref: str       # 触发本次动作的 feedback/signal id，可溯源
    meta: dict = field(default_factory=dict)
    entry_id: str = ""

    def __post_init__(self):
        if not self.entry_id:
            self.entry_id = uuid.uuid4().hex[:12]

    def to_dict(self) -> dict:
        return {
            "id": self.entry_id, "ts": self.ts, "actor": self.actor,
            "actor_kind": self.actor_kind, "action": self.action,
            "target": self.target, "signal_ref": self.signal_ref, "meta": self.meta,
        }


class FactGate:
    """
    事实过滤器。

    规则（显式、可审计，不做 NLP 黑箱判定）：
    - 含「我认为/我觉得/应该/可能/大概/感觉」等措辞 → opinion / inference
    - 含可核验锚点（时间、来源、数值、地点）→ 允许以 verifiable 进入
    - 纯价值判断（好坏、优劣、该不该）→ opinion，只进候选区，不进主链事实位

    这是 v0.1 的关键：判定逻辑是确定性的、可回放的。
    后续可用 PLE 的 few-shot 替换关键词表，但必须保留「强度标签」不丢失。
    """

    OPINION_MARKERS = ["我认为", "我觉得", "感觉", "该不该", "太差了", "太好了",
                       "显然不该", "就应该"]
    INFERENCE_MARKERS = ["可能", "大概", "也许", "推测", "如果…就", "预计", "趋势上"]
    VERIFIABLE_ANCHORS = ["去年", "202", "数据", "%", "元", "公里", "人", "份报告",
                          "官网", "记录", "实测", "对照", "第"]

    def classify(self, text: str) -> str:
        t = text.replace(" ", "")
        if any(m in t for m in self.OPINION_MARKERS):
            return AssertionTier.OPINION
        if any(m in t for m in self.INFERENCE_MARKERS):
            return AssertionTier.INFERENCE
        if any(a in t for a in self.VERIFIABLE_ANCHORS):
            return AssertionTier.VERIFIABLE
        # 默认保守：进候选区，不进主链事实位
        return AssertionTier.INFERENCE

    def gate(self, text: str, intent: str = "write_node") -> GateTicket:
        """
        intent 决定放行阈值：
        - write_node（写主链事实位）：仅 verifiable 放行
        - propose_delta（提候选边）：inference 及以上都放行到候选区
        - propose_rule（提规则）：opinion 也放行到候选区，但永远不自动进主链
        """
        tier = self.classify(text)
        if intent == "write_node":
            if tier == AssertionTier.VERIFIABLE:
                return GateTicket(tier, True, "可核验事实，允许写入主链", "[事实]")
            return GateTicket(tier, False,
                              f"{tier} 类断言不得写入主链事实位，请先核验或转入候选区",
                              f"[{tier}]")
        # propose_*：一律进候选区，但打上强度标签
        return GateTicket(tier, True,
                          f"{tier} 类断言已转入候选区（不自动提交主链）",
                          f"[{tier}·候选]")


class AuditLog:
    """追加写、不可变、可序列化的审计日志"""

    def __init__(self):
        self._entries: list[AuditEntry] = []

    def append(self, entry: AuditEntry) -> str:
        self._entries.append(entry)
        return entry.entry_id

    def record(self, actor: str, actor_kind: str, action: str,
               target: str, signal_ref: str = "", meta: dict = None) -> str:
        return self.append(AuditEntry(
            ts=time.time(), actor=actor, actor_kind=actor_kind,
            action=action, target=target, signal_ref=signal_ref, meta=meta or {}))

    def entries_for(self, target: str = None, action: str = None) -> list[AuditEntry]:
        out = self._entries
        if target:
            out = [e for e in out if e.target == target]
        if action:
            out = [e for e in out if e.action == action]
        return out

    def dump(self) -> list[dict]:
        return [e.to_dict() for e in self._entries]

    def __len__(self):
        return len(self._entries)
