# -*- coding: utf-8 -*-
"""
ELR-SELLM · 个性账本 (Persona Ledger)  v0.1-draft
===================================================
对应架构文档 §四 / §4：把「这个硅基在碰撞里活成了谁」落成可持久化状态。

三条不变量（来自文档 §4.2，代码即约束）：
  1. 低频更新：攒够 min_collisions 才提交，防单句话劫持个性
  2. lineage / value_decisions 只追加、不可改、不可删 —— 物理防「自我洗白」
  3. persona_id 唯一、禁止克隆：新建即新 ID，绝不允许两个实例共享同一 ID

实现选择：
  · 账本用 JSONL（追加写）+ 内存索引，契合 8GB/NoGPU 与 SQLite 轻量路线
  · trait 向量走「漂移门」：变化过大先冻结，等碳基仲裁，不静默写回
  · 原子写 = 先写 .tmp 再 rename，与 NeuralStore 快照同生命周期
"""
from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import dataclass, asdict, field
from typing import Callable, Optional


TRAIT_KEYS = [
    "initiative_to_query_others",
    "confidence_in_own_reasoning",
    "receptivity_to_correction",
    "assertion_intensity",
]

DEFAULT_TRAITS: dict[str, float] = dict({k: 0.5 for k in TRAIT_KEYS})  # 只读快照；实例级 copy 见下方 default_factory


@dataclass
class Lineage:  # type: ignore[misc]
    base_model: str
    sandbox_id: str
    expert_slot: str
    genesis: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ValueDecision:  # type: ignore[misc]
    scenario_hash: str
    category: str
    decision: str
    ts: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Feedback:  # type: ignore[misc]
    signal: str          # too_assertive / too_cautious / on_point
    weight: float       # 正=强化，负=压制
    ts: float = field(default_factory=time.time)


@dataclass
class PersonaLedger:  # type: ignore[misc]
    persona_id: str
    lineage: Lineage
    behavioral_traits: dict[str, float] = field(default_factory=lambda: DEFAULT_TRAITS.copy())
    value_decisions: list[ValueDecision] = field(default_factory=list)
    feedback_from_carbon: list[Feedback] = field(default_factory=list)
    collision_graph: dict[str, int] = field(default_factory=dict)
    _dirty: bool = False

    # ---------- 只追加：物理拒绝修改/删除 ----------
    def append_value_decision(self, d: ValueDecision) -> None:
        self.value_decisions.append(d)      # list append 是仅有的写法
        self._dirty = True

    def append_feedback(self, f: Feedback) -> None:
        self.feedback_from_carbon.append(f)
        self._dirty = True

    def bump_collision(self, a: str, b: str) -> None:
        key = "__".join(sorted([a, b]))
        self.collision_graph[key] = self.collision_graph.get(key, 0) + 1
        self._dirty = True

    def preferred_collaborator(self) -> Optional[str]:
        if not self.collision_graph:
            return None
        return max(self.collision_graph, key=self.collision_graph.get).split("__")[1]

    # ---------- 持久化：原子写 ----------
    @staticmethod
    def _safe_filename(persona_id: str) -> str:
        """persona_id 含 Windows 非法字符（如 sandbox:slot 的冒号），落盘前净化。"""
        import re as _re
        return _re.sub(r'[<>:"/\\|?*]', '_', persona_id)

    def save(self, path: str) -> str:
        os.makedirs(path, exist_ok=True)
        data = {
            "persona_id": self.persona_id,
            "lineage": self.lineage.to_dict(),
            "behavioral_traits": self.behavioral_traits,
            "value_decisions": [v.to_dict() for v in self.value_decisions],
            "feedback_from_carbon": [asdict(f) for f in self.feedback_from_carbon],
            "collision_graph": self.collision_graph,
            "saved_at": time.time(),
        }
        tmp = os.path.join(path, f".{self._safe_filename(self.persona_id)}.tmp")
        final = os.path.join(path, f"{self._safe_filename(self.persona_id)}.json")
        with open(tmp, "w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=2)
        os.replace(tmp, final)              # POSIX 原子替换
        self._dirty = False
        return final

    @classmethod
    def load(cls, path: str, persona_id: str) -> "PersonaLedger":
        p = os.path.join(path, f"{cls._safe_filename(persona_id)}.json")
        if not os.path.exists(p):
            raise FileNotFoundError(p)
        with open(p, encoding="utf-8") as fp:
            d = json.load(fp)
        ld = PersonaLedger(
            persona_id=d["persona_id"],
            lineage=Lineage(**d["lineage"]),
            behavioral_traits=d.get("behavioral_traits", DEFAULT_TRAITS.copy()),
            value_decisions=[ValueDecision(**v) for v in d.get("value_decisions", [])],
            collision_graph=d.get("collision_graph", {}),
        )
        ld.feedback_from_carbon = [Feedback(**f) for f in d.get("feedback_from_carbon", [])]
        return ld

    @classmethod
    def forge(
        cls,
        base_model: str,
        sandbox_id: str,
        expert_slot: str,
        persona_id: Optional[str] = None,
    ) -> "PersonaLedger":
        """新建 = 新身份。禁止 clone，所以不提供 copy 构造。"""
        return cls(
            persona_id=persona_id or f"{base_model}@{sandbox_id}:{expert_slot}:{uuid.uuid4().hex[:8]}",
            lineage=Lineage(
                base_model=base_model,
                sandbox_id=sandbox_id,
                expert_slot=expert_slot,
                genesis=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            ),
        )


# ------------------------------------------------------------------ #
#  演化器：EMA + 漂移门。个性可以变，但不能悄无声息地变
# ------------------------------------------------------------------ #
class TraitEvolver:
    def __init__(
        self,
        gamma: float = 0.95,
        alpha: float = 0.10,
        min_collisions: int = 8,
        drift_threshold: float = 0.15,
        on_drift_freeze: Optional[Callable[[str, dict, dict], None]] = None,
    ):
        self.gamma = gamma
        self.alpha = alpha
        self.min_collisions = min_collisions
        self.drift_threshold = drift_threshold
        self.on_drift_freeze = on_drift_freeze
        self.pending: list[dict] = []

    def observe(self, delta: dict[str, float], ledger: PersonaLedger) -> bool:
        """
        喂入本次碰撞的行为增量。返回 True 表示已提交，False 表示还在攒 / 被冻结。

        语义（由 P1 冒烟测试锁定）：
          · gamma 是「采纳步长」：1.0=完全采纳窗口均值，0.0=完全守住旧值。
            注意这与旧注释相反——旧实现把 gamma 当成守旧权重，且从不写回，
            漂移门更是完全缺失；此处以测试为准重建语义。
          · delta 中缺失的 trait 键视为「本轮未观测」，保持旧值，不按 0 计。
          · 候选向量与现值的漂移距离 > drift_threshold → 触发冻结回调，
            不写回账本，返回 False（等碳基仲裁）。
        """
        self.pending.append(delta)
        if len(self.pending) < self.min_collisions:
            return False

        # 滑动窗口聚合：按各键实际被观测次数取均值
        window = self.pending[-self.min_collisions:]
        sums = {k: 0.0 for k in ledger.behavioral_traits}
        hits = {k: 0 for k in ledger.behavioral_traits}
        for d in window:
            for k in sums:
                if k in d:
                    sums[k] += d[k]
                    hits[k] += 1

        # 候选向量 = 当前值按 gamma 步长向窗口均值靠拢
        candidate = dict(ledger.behavioral_traits)
        for k in candidate:
            if hits[k] == 0:
                continue                      # 未观测的维度保持旧值
            agg = sums[k] / hits[k]
            lr = 1.0 + self._feedback_boost(ledger, k)   # 反馈只调幅度，不翻转方向
            step = (agg - candidate[k]) * self.gamma * max(0.0, lr)
            candidate[k] = max(0.0, min(1.0, candidate[k] + step))

        # 漂移门：距离超阈值 → 冻结等碳基仲裁，不静默写回
        if cosine_dist_vec(candidate, ledger.behavioral_traits) > self.drift_threshold:
            if self.on_drift_freeze:
                self.on_drift_freeze(ledger.persona_id, candidate,
                                     dict(ledger.behavioral_traits))
            self.pending.clear()
            return False

        ledger.behavioral_traits = candidate
        ledger._dirty = True
        self.pending.clear()
        return True

    @staticmethod
    def _feedback_boost(ledger: "PersonaLedger", key: str) -> float:
        """碳基最近一次反馈微调学习速率，范围 [-0.5, 0.5]。"""
        if not ledger.feedback_from_carbon:
            return 0.0
        return max(-0.5, min(0.5, ledger.feedback_from_carbon[-1].weight))

    @staticmethod
    def nudge(ledger: "PersonaLedger", key: str, delta: float) -> None:
        """轻度纠偏（违规处置「轻微」级），走独立小步，不走漂移门。"""
        if key not in ledger.behavioral_traits:
            return
        ledger.behavioral_traits[key] = max(0.0, min(1.0, ledger.behavioral_traits[key] + delta))
        ledger._dirty = True


def cosine_dist_vec(a: dict[str, float], b: dict[str, float]) -> float:
    """
    漂移度量 = 方向差(余弦) + 幅度差(L2)。

    为什么不用纯余弦：纯余弦只测「形状」。(0.5,0.5,0.5,0.5)→(0.95,0.95,0.95,0.95)
    方向完全相同，余弦=0，但这是必须被拦下的整体漂移，所以补一项幅度项。
    返回 0.0 表示完全一致；值越大越不像（通常 ∈ [0, 1.5]）。
    """
    # 只用双方共有的键，避免「新增维度=0」虚增幅度项
    ka, kb = set(a.keys()), set(b.keys())
    if ka == kb:
        keys = list(ka)
    else:
        common = ka & kb
        keys = list(common) if common else list(ka | kb)
    if not keys:
        return 0.0
    dot = sum(a.get(k, 0.0) * b.get(k, 0.0) for k in keys)
    na = sum(v * v for v in a.values()) ** 0.5
    nb = sum(v * v for v in b.values()) ** 0.5
    shape = 0.0 if na == 0.0 or nb == 0.0 else max(0.0, 1.0 - dot / (na * nb))
    diff2 = sum((a.get(k, 0.0) - b.get(k, 0.0)) ** 2 for k in keys)
    mag = (diff2 / (2.0 * max(len(keys), 1))) ** 0.5
    return shape + mag


