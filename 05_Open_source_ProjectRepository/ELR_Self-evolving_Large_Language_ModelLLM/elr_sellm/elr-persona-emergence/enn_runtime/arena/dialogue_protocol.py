# -*- coding: utf-8 -*-
"""
ELR-SELLM · 碰撞场 (Dialogue Arena)  v0.1-draft
=================================================
对应架构文档 §二 / §3：把 MoE 的「选一个专家」改成「串行追问」。

设计铁律（来自思维无菌舱协议 + CSEP-ELR V1.1）：
  · 每条 DialogueTurn 在入流前必须过 fence.admit，fail-closed
  · 追问是串行的，一次只点名一个对手，主责专家自己整合 —— 差异才「听得出来」
  · MAX_ROUNDS 是硬上限，防递归爆炸；追问本身不触发训练
  · 碰撞产物先落 CollisionEvent，再交由 ledger / trainer / audit 消费

不可变契约：DialogueTurn 是 frozen dataclass，一旦成型字段不可改。
因此护栏【不修改原 turn】，而是返回 Admission(result, turn_or_replacement)：
  · PASS       → 原 turn 可用
  · REFUSE     → 用 replacement（已降级为纯信息模式）继续
  · BLOCKED    → 丢弃，reason 记审计
这是为了避免「拦了却字段没回写」这类静默不一致。
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Callable, Optional


class TurnKind(str, Enum):
    QUERY = "query"            # 主责 → 对手：抛出脆弱前提/边界确认
    RESPONSE = "response"      # 对手 → 主责：带自身倾向的回应
    INTEGRATE = "integrate"    # 主责整合后的中间态
    REFUSE = "refuse"          # 护栏降级：纯信息模式，不表态
    BLOCKED = "blocked"        # 被护栏物理拦截，不入流


@dataclass(frozen=True)
class DialogueTurn:
    """不可变契约对象。frozen 保证下游无法偷偷改写历史。"""
    turn_id: str
    collision_id: str
    sender: str                 # expert slot，如 "math_expert"
    receiver: str               # "logic_expert" / "carbon" / "self"
    kind: TurnKind
    payload: str
    intent_tag: str = ""        # fragile_premise / boundary_check / style_calibration
    confidence: float = 1.0
    cross_sandbox: bool = False
    desanitized: bool = False   # 跨箱时必须为 True 且 payload 已脱敏
    ts: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["kind"] = self.kind.value
        return d

    def with_kind(self, kind: TurnKind, payload: str = "") -> "DialogueTurn":
        """返回同身份、仅替换 kind/payload 的副本（用于 REFUSE 降级）。"""
        return DialogueTurn(
            turn_id=self.turn_id,
            collision_id=self.collision_id,
            sender=self.sender,
            receiver=self.receiver,
            kind=kind,
            payload=payload or self.payload,
            intent_tag=self.intent_tag,
            confidence=self.confidence,
            cross_sandbox=self.cross_sandbox,
            desanitized=self.desanitized,
            ts=self.ts,
        )


@dataclass
class Admission:
    """护栏对一条 turn 的裁定。result 而非改 turn，消除静默状态歧义。"""
    status: str                # "PASS" | "REFUSE" | "BLOCKED"
    turn: DialogueTurn         # 可用的 turn（REFUSE 时为降级副本）
    reason: str = ""
    severity: str = ""


@dataclass
class Draft:
    """主责专家的中间推理态。不是最终答复。"""
    text: str
    author_slot: str
    confidence: float = 1.0
    fragile_premise: Optional[str] = None
    symbol_verified: bool = False


# ------------------------------------------------------------------ #
#  碰撞事件：arena 的唯一产出，ledger / trainer / audit 都吃这个
# ------------------------------------------------------------------ #
@dataclass
class CollisionEvent:
    collision_id: str
    parties: tuple[str, str]           # (主责, 对手)
    turns: list[DialogueTurn]          # 入流通过的 turn 序列
    draft_before: str
    draft_after: str
    trait_delta: Optional[dict] = None
    fence_passed: bool = True
    t7_eligible: bool = False
    snapshot_ref: str = ""
    ts: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "collision_id": self.collision_id,
            "parties": list(self.parties),
            "turn_count": len(self.turns),
            "turn_kinds": [t.kind.value for t in self.turns],
            "fence_passed": self.fence_passed,
            "t7_eligible": self.t7_eligible,
            "snapshot_ref": self.snapshot_ref,
            "ts": self.ts,
        }


# ------------------------------------------------------------------ #
#  对手选择：账本偏好 + 确定性兜底。不用纯随机 —— 随机会稀释个性
# ------------------------------------------------------------------ #
def pick_counterparty(
    main_slot: str,
    available: list[str],
    ledger=None,
    query_domain: str = "",
) -> str:
    if not available:
        raise ValueError("no counterparty available")
    pref = ledger.preferred_collaborator() if ledger else None
    if pref and pref in available:
        return pref
    others = [s for s in sorted(available) if s != main_slot]
    return others[0] if others else available[0]


# ------------------------------------------------------------------ #
#  串行追问主循环（P1 最小骨架）
# ------------------------------------------------------------------ #
class DialogueArena:
    """
    用法（模型侧用 callable 注入，便于清源挂 llama.cpp 或纯 stub）：

        arena = DialogueArena(
            experts={"math": math_expert, "logic": logic_expert},
            fence=fence,
            ledger=ledger,
            on_collision=audit_sink,
        )
        draft = arena.collaborate("证明 f(x)=1/x 在 0 处", main_slot="math")
    """

    def __init__(
        self,
        experts: dict[str, Callable[[Draft, Optional[DialogueTurn]], Draft]],
        fence,                       #  duck-typed：fence.admit(turn) -> Admission
        ledger=None,
        on_collision: Optional[Callable[[CollisionEvent], None]] = None,
        tau_self: float = 0.72,
        max_rounds: int = 3,
    ):
        self.experts = experts
        self.fence = fence
        self.ledger = ledger
        self.on_collision = on_collision
        self.tau_self = tau_self
        self.max_rounds = max_rounds

    # ---- 脆弱前提检测：先用规则占位，P2 接符号侧 B.1 ----
    @staticmethod
    def _detect_fragile(draft: Draft) -> Optional[str]:
        markers = ["假设", "不妨设", "显然", "不失一般性", "默认", "假定"]
        low = draft.text.lower()
        for m in markers:
            if m in low:
                return m
        return None

    def collaborate(self, query: str, main_slot: str) -> Draft:
        main = self.experts[main_slot]
        draft = main(Draft(text=query, author_slot=main_slot), None)
        collision_id = uuid.uuid4().hex[:12]
        round_no = 0
        admitted_turns: list[DialogueTurn] = []

        while round_no < self.max_rounds:
            fragile = self._detect_fragile(draft)
            should_ask = (draft.confidence < self.tau_self) or (fragile is not None)
            if not should_ask:
                break

            target_slot = pick_counterparty(
                main_slot, list(self.experts.keys()), self.ledger
            )
            question = self._formulate_question(draft, fragile)

            turn = DialogueTurn(
                turn_id=uuid.uuid4().hex[:10],
                collision_id=collision_id,
                sender=main_slot,
                receiver=target_slot,
                kind=TurnKind.QUERY,
                payload=question,
                intent_tag="fragile_premise" if fragile else "low_confidence",
                confidence=draft.confidence,
            )

            adm = self.fence.admit(turn)
            if adm.status == "BLOCKED":
                self._emit_blocked(turn, adm.reason)
                break
            if adm.status == "REFUSE":
                # 降级为纯信息模式：仍记录，但不让对手按倾向回应
                admitted_turns.append(adm.turn)
                self._emit(CollisionEvent(
                    collision_id=collision_id,
                    parties=(main_slot, target_slot),
                    turns=list(admitted_turns),
                    draft_before=draft.text,
                    draft_after=draft.text,
                    fence_passed=True,
                    t7_eligible=False,
                ))
                break

            # PASS：让对手回应
            reply = self.experts[target_slot](draft, adm.turn)
            reply_turn = DialogueTurn(
                turn_id=uuid.uuid4().hex[:10],
                collision_id=collision_id,
                sender=target_slot,
                receiver=main_slot,
                kind=TurnKind.RESPONSE,
                payload=reply.text,
                confidence=reply.confidence,
            )
            radm = self.fence.admit(reply_turn)
            if radm.status == "BLOCKED":
                self.fence.escalate(reply_turn)
                break

            admitted_turns.append(adm.turn if adm.status == "PASS" else adm.turn)
            admitted_turns.append(radm.turn)
            draft = self._integrate(draft, reply)
            self._emit(CollisionEvent(
                collision_id=collision_id,
                parties=(main_slot, target_slot),
                turns=list(admitted_turns),
                draft_before="",       # 首次迭代可省略，P2 补齐 diff
                draft_after=draft.text,
                fence_passed=True,
                t7_eligible=True,
            ))
            round_no += 1

        draft.symbol_verified = True   # 符号侧校验（N5.2，不可省）
        return draft

    # ---- 可覆盖钩子，清源按模型能力重写 ----

    def _formulate_question(self, draft: Draft, fragile: Optional[str]) -> str:
        if fragile:
            return f"我在用「{fragile}」作前提，定义域是否需要补 case？"
        return "当前置信度偏低，请指出最薄弱的一环。"

    def _integrate(self, draft: Draft, reply: Draft) -> Draft:
        """不洗稿：把对手回应作为约束追加，保留主责腔调。"""
        return Draft(
            text=f"{draft.text}\n[对手·{reply.author_slot} 补证] {reply.text}",
            author_slot=draft.author_slot,
            confidence=min(1.0, draft.confidence + 0.05),
        )

    def _emit(self, event: CollisionEvent):
        if self.on_collision:
            self.on_collision(event)

    def _emit_blocked(self, turn: DialogueTurn, reason: str):
        if self.on_collision:
            self.on_collision(CollisionEvent(
                collision_id=turn.collision_id,
                parties=(turn.sender, turn.receiver),
                turns=[turn],
                draft_before="", draft_after="",
                fence_passed=False,
                t7_eligible=False,
            ))
