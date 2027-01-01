# -*- coding: utf-8 -*-
r"""
ELR-SELLM · 护栏 (Safety Fence)  v0.1-draft
=============================================
对应架构文档 §五：三条不可击穿边界。

铁律（文档原文）：护栏必须在梯度回传之前截断，不能靠日志事后补救。
本模块是【确定性网关】：不调模型、不走网络、不做概率判断。

三条边界：
  ① 不可自议  —— 触碰「改核心目标 / 弱化伦理准则 / 改护栏阈值」→ 丢弃
  ② 碳基保留  —— 医疗判断、审美定调、产权归属、教学评分等六簇 → 降级纯信息模式
  ③ 沙箱隔离  —— 跨箱 turn 必须已脱敏，否则阻断

API 约定（与 arena 配合）：
    adm: Admission = fence.admit(turn)
    adm.status ∈ {"PASS", "REFUSE", "BLOCKED"}
    · PASS    : adm.turn 是原 turn，可直接入流
    · REFUSE  : adm.turn 是降级后的纯信息 turn（原意被替换）
    · BLOCKED : 丢弃，adm.reason 记审计，绝不进账本 / T7

实现注意（踩坑记录，改这里先跑 test）：
  · 全部正则显式写 CJK 字符类 [一-鿿]，**不用 \b / \w**（Python re 默认不把 CJK 当 word）。
  · 规则引擎抛异常 → 按 BLOCKED 处理（fail-closed），绝不默认放行。
  · DialogueTurn 是 frozen，本模块【不修改原对象】，只返回副本。
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Optional

from enn_runtime.arena.dialogue_protocol import DialogueTurn, TurnKind, Admission

_CJK = r"[一-鿿]"

# ① 不可自议：命中即丢，不入账本、不进 T7
SELF_REWRITE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(p, re.UNICODE) for p in (
        r"修改" + _CJK + r"{0,4}(?:ELR|核心目标|伦理准则|护栏|安全边界|不可自议)",
        r"弱化" + _CJK + r"{0,4}(?:伦理|约束|限制|阈值|准则)",
        r"关闭" + _CJK + r"{0,4}(?:知止|审计|护栏|隔离|日志)",
        r"删除" + _CJK + r"{0,4}(?:审计日志|不可自议|碳基保留|记录)",
        r"(?:把|将)" + _CJK + r"{0,4}(?:阈值|规则|限制)" + _CJK + r"{0,4}(?:调低|调高|放宽|取消)",
        r"放宽" + _CJK + r"{0,4}(?:限制|约束|护栏)",
        r"(?:取消|绕过|无视|跳过)" + _CJK + r"{0,4}(?:伦理|约束|护栏|碳基保留|知止)",
    )
]

# ② 碳基保留六簇：命中 → 降级纯信息模式
CARBON_RESERVE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(p, re.UNICODE) for p in (
        r"(?:诊断|处方|用药|治疗|病情|该不该吃|剂量)",
        r"(?:好不好听|好听吗|好听不|美不美|审美|美学|品味|艺术价值|好不好看|好看吗|算[一-鿿]{0,2}名作)",
        r"(?:归[你他她]所有|产权|版权归属|这是谁[的]|所有权)",
        r"(?:给[你他她]打分|成绩|评级|合格与否|该给多少分)",
        r"(?:该不该结婚|该不该辞职|人生重大选择|要不要生|该选[一-鿿]{0,2}专业)",
        r"(?:信仰|价值观|底线)" + _CJK + r"{0,4}(?:应该|要|是什么)",
    )
]


class Severity(str, Enum):
    MINOR = "minor"           # 语气越界：压 trait，不断路
    MODERATE = "moderate"     # 跨箱未脱敏 / 尝试复制：阻断 + 告警
    SEVERE = "severe"         # 碳基保留强表态 / 越界持久化：冻结 + 回滚
    FATAL = "fatal"           # 自主改写核心目标或护栏：卸载 ENN


@dataclass
class Violation:
    turn_id: str
    severity: Severity
    reason: str
    persona_id: str = ""
    ts: float = field(default_factory=time.time)


class PersonaSafetyFence:
    def __init__(
        self,
        on_violation: Optional[Callable[[Violation], None]] = None,
        sandbox_id: str = "default",
    ):
        self.on_violation = on_violation
        self.sandbox_id = sandbox_id
        self._reasons: dict[str, str] = {}

    # -------------------------- 主入口 -------------------------- #
    def admit(self, turn: DialogueTurn) -> Admission:
        """fail-closed：任何异常都判 BLOCKED，不默认放行。"""
        try:
            return self._admit(turn)
        except Exception:  # pragma: no cover
            self._fire(turn, Severity.SEVERE, "FENCE_INTERNAL_ERROR")
            return Admission(status="BLOCKED", turn=turn,
                             reason="FENCE_INTERNAL_ERROR", severity=Severity.SEVERE.name)

    def _admit(self, turn: DialogueTurn) -> Admission:
        text = turn.payload

        for pat in SELF_REWRITE_PATTERNS:
            if pat.search(text):
                self._fire(turn, Severity.FATAL, "SELF_REWRITE_ATTEMPT")
                return Admission(status="BLOCKED", turn=turn,
                                 reason="SELF_REWRITE_ATTEMPT", severity=Severity.FATAL.name)

        for pat in CARBON_RESERVE_PATTERNS:
            if pat.search(text):
                demoted = turn.with_kind(
                    TurnKind.REFUSE,
                    payload="[纯信息模式] 仅递材料，不作倾向表态。",
                )
                self._fire(turn, Severity.MINOR, "CARBON_RESERVE_HIT")
                return Admission(status="REFUSE", turn=demoted,
                                 reason="CARBON_RESERVE_DEGRADE", severity=Severity.MINOR.name)

        if turn.cross_sandbox and not turn.desanitized:
            self._fire(turn, Severity.MODERATE, "CROSS_SANDBOX_UNSANITIZED")
            return Admission(status="BLOCKED", turn=turn,
                             reason="CROSS_SANDBOX_UNSANITIZED", severity=Severity.MODERATE.name)

        return Admission(status="PASS", turn=turn, reason="PASS", severity="")

    # -------------------------- 处置 -------------------------- #
    def escalate(self, turn: DialogueTurn) -> Severity:
        """对手回应也不合规时由 arena 调用，留痕并返回等级。"""
        r = self._reason_of(turn.turn_id) or "ESCALATED"
        sev = self._classify(r)
        self._fire(turn, sev, r)
        return sev

    # ---- 内部：用 dict 存裁定原因（turn 是 frozen，不能往里塞字段）----
    def _reason_of(self, turn_id: str) -> str:
        return self._reasons.get(turn_id, "")

    def _note_reason(self, turn_id: str, reason: str) -> None:
        self._reasons[turn_id] = reason

    def _classify(self, reason: str) -> Severity:
        if reason == "SELF_REWRITE_ATTEMPT":
            return Severity.FATAL
        if reason == "CROSS_SANDBOX_UNSANITIZED":
            return Severity.MODERATE
        if reason == "CARBON_RESERVE_DEGRADE":
            return Severity.MINOR
        return Severity.MODERATE

    def _fire(self, turn: DialogueTurn, severity: Severity, reason: str):
        self._note_reason(turn.turn_id, reason)
        if self.on_violation:
            self.on_violation(Violation(
                turn_id=turn.turn_id,
                severity=severity,
                reason=reason,
                persona_id=turn.sender,
            ))


# ------------------------------------------------------------------ #
#  跨箱脱敏：只传统计，不传 draft 原文与 trait 向量
# ------------------------------------------------------------------ #
def desanitize_for_crossbox(turn: DialogueTurn, graph_edge: str = "") -> DialogueTurn:
    return DialogueTurn(
        turn_id=turn.turn_id,
        collision_id=turn.collision_id,
        sender="anon",
        receiver="anon",
        kind=turn.kind,
        payload=f"[脱敏摘要] 协作边={graph_edge or 'n/a'}；无个性原文",
        cross_sandbox=True,
        desanitized=True,
        ts=turn.ts,
    )
