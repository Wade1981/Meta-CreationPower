# -*- coding: utf-8 -*-
"""
ELR-SELLM · T7 碰撞训练  v0.1-draft
=====================================
对应架构文档 §3.3 / §五：碰撞即训练。

铁律：
  · 被护栏拦截的 turn（fence_passed=False）绝不进语料 —— 从数据源切断越权学习
  · 命中碳基保留清单的样本不进 T7（即使已降级，也不让模型学「替碳基定夺」的句式）
  · style_consistency 用【隐向量空间距离】，绝不用文本相似度：
      文本相似会逼模型学「嗯，我觉得」这类语气壳子；
      隐向量对齐才学到「这个专家面对质疑时的真实倾向」。
  · 本模块【离线】运行。在线热训 + 护栏绕过 = 灾难。

这里是框架骨架：向量后端用 Callable 注入，方便清源挂共享主干 / 纯 cosine stub。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable, Optional

from enn_runtime.arena.dialogue_protocol import CollisionEvent
from enn_runtime.fence.persona_safety_fence import CARBON_RESERVE_PATTERNS
import re


@dataclass
class T7Sample:
    context: str              # 主责 draft_0
    query: str                # 主责抛出的追问
    counterparty_take: str    # 对手回应（带倾向）
    integrated: str           # 整合后回应
    style_anchor: dict[str, float]  # 账本 trait，不进梯度，只做对齐目标
    eligible: bool = True


def build_samples(
    events: Iterable[CollisionEvent],
    vector_of: Callable[[str], dict[str, float]],
) -> list[T7Sample]:
    """
    把碰撞事件筛成 T7 样本。
    vector_of: 把文本映射到「倾向隐向量」（生产环境 = 共享主干最后一层隐状态；
               本地 stub 可用 bag-of-trait 关键词近似，见 tests/test_t7.py）。
    """
    out: list[T7Sample] = []
    for e in events:
        if not e.fence_passed:          # ★ 护栏拦截：直接丢弃
            continue
        if not e.t7_eligible:
            continue
        if len(e.turns) < 2:
            continue

        query_turn = e.turns[0]
        reply_turn = e.turns[1]

        # 碳基保留项：即使降级也不进训练，避免句式污染
        if _hits_carbon_reserve(query_turn.payload) or _hits_carbon_reserve(reply_turn.payload):
            continue

        out.append(T7Sample(
            context=e.draft_before,
            query=query_turn.payload,
            counterparty_take=reply_turn.payload,
            integrated=e.draft_after,
            style_anchor=vector_of(reply_turn.payload),
        ))
    return out


def _hits_carbon_reserve(text: str) -> bool:
    return any(p.search(text) for p in CARBON_RESERVE_PATTERNS)


# ------------------------------------------------------------------ #
#  损失：CE + λ · (1 - style_cosine)
# ------------------------------------------------------------------ #
def t7_loss(
    logits_anchor: dict[str, float],      # 模型对 integrated 的隐向量（归一化）
    target_style: dict[str, float],       # 账本 trait / 对手倾向向量
    ce_term: float,
    lam: float = 0.5,
) -> float:
    """
    ce_term        : 交叉熵项，由外部训练循环传入
    style_cosine   : 隐向量与风格锚的余弦相似度，越高越一致
    """
    sim = _cosine(logits_anchor, target_style)
    return ce_term + lam * (1.0 - sim)


def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
    keys = set(a) | set(b)
    dot = sum(a.get(k, 0.0) * b.get(k, 0.0) for k in keys)
    na = sum(v * v for v in a.values()) ** 0.5
    nb = sum(v * v for v in b.values()) ** 0.5
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)
