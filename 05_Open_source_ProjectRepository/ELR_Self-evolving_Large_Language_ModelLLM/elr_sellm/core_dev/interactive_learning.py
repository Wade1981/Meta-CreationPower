# -*- coding: utf-8 -*-
"""
ELR-SELLM Edge 互动学习模块 (InteractiveLearner)
================================================

架构锚点（双版本可行性报告 + Hub/Edge 技术方案）：
  Hub = 种子预训练侧 → MoE 教师 + 蒸馏 → 200-500MB 种子权重
  Edge = 种子消费侧 → 装载 Hub 种子 → 互动微学习 → 自我涌现

本模块职责：把 Edge 侧「理解→体验→验证→执行→迭代进化」闭环中的
**神经学习环节**落地——把每轮用户交互 + ENN 推理 + 用户反馈（显式/隐式）
转成 EndogenousTrainer 六任务（T1-T7）的训练样本，经 ThrottleTrainer
节流后触发微学习，并跟踪学习进展。

核心接口：
  InteractiveLearner.on_turn(user_input, enn_response, domain)
    → 构造 T7_end_to_end / T1_self_encode 样本
  InteractiveLearner.on_feedback(is_positive, correction=None, confidence=None)
    → 构造 T6_preference + T5_confidence_calibrate 样本
  InteractiveLearner.maybe_learn(force=False)
    → 节流训练（封装 ThrottleTrainer.maybe_train）
  InteractiveLearner.flush()
    → 强制训练队列 + save_weights
  LearningTracker
    → loss trajectory / 域覆盖 / 反馈正比率

设计要点：
  - 零侵入：纯 stdlib + lazy import torch + try-except 降级三态
  - 不重复 Trainer 逻辑：包装 ThrottleTrainer + EndogenousTrainer
  - 样本格式完全复用 EndogenousTrainer._sample_to_tensors 的契约
  - 隐式反馈从对话行为自动推导（打断=负，追问=正），无显式反馈也能学习
  - 纯 CPU 可运行，不破坏 8/8 回归

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-07
"""

from __future__ import annotations

import json
import os
import time
from collections import deque
from typing import Any, Deque, Dict, List, Optional, Tuple

# ============================================================
# 常量
# ============================================================

DOMAIN_KEYWORDS: Dict[str, List[str]] = {
    "math":    ["+", "-", "*", "/", "=", "方程", "函数", "求", "计算", "公式",
                "几何", "代数", "三角形", "根", "系数"],
    "physics": ["力", "速度", "能量", "质量", "光", "物理", "波", "牛顿",
                "加速度", "运动", "电"],
    "economy": ["市场", "价格", "需求", "供给", "经济", "贸易", "成本",
                "生产", "消费", "增长"],
    "logic":   ["因为", "所以", "如果", "则", "逻辑", "推理", "证明",
                "假设", "蕴含", "当且仅当"],
    "social":  ["社会", "文化", "群体", "个人", "关系", "人际", "组织",
                "教育", "心理"],
}

# 反馈类型（on_feedback 的 is_positive 参数语义）
FEEDBACK_POSITIVE = "positive"   # 用户显式称赞 / 隐式追问
FEEDBACK_NEGATIVE = "negative"   # 用户显式否定 / 隐式打断 / 纠错

# 反馈缓冲区：每轮交互暂存，on_feedback 时配对生成 preference 样本
MAX_TURN_BUFFER = 50

# 学习进度历史保留长度
MAX_LOSS_HISTORY = 200
MAX_FEEDBACK_HISTORY = 500


# ============================================================
# 域推断（从 query 关键词匹配）
# ============================================================

def infer_domain(text: str) -> Optional[str]:
    """从 query 文本推断域（关键词匹配），返回 None 表示无法判断。"""
    if not text:
        return None
    scores: Dict[str, int] = {}
    text_lower = text.lower()
    for domain, keywords in DOMAIN_KEYWORDS.items():
        for kw in keywords:
            if kw.lower() in text_lower:
                scores[domain] = scores.get(domain, 0) + 1
    if not scores:
        return None
    # 取得分最高的域；同分时按固定优先级
    priority = ["math", "logic", "physics", "economy", "social"]
    best = max(scores.values())
    for d in priority:
        if scores.get(d, 0) == best:
            return d
    return max(scores, key=scores.get)


# ============================================================
# 隐式反馈推导（从对话行为）
# ============================================================

# 用户可能表达否定的关键词
_NEGATIVE_HINTS = ["不对", "不是", "错了", "错误", "不正确", "不对吧",
                   "重新", "重来", "再说一次", "应该是", "但是", "可是",
                   "然而", "等等", "等一下", "你可能误解"]
# 用户可能表达肯定的关键词
_POSITIVE_HINTS = ["对", "好", "是", "正确", "是的", "没错", "可以",
                   "不错", "很好", "继续", "然后呢", "接下来", "为什么"]


def derive_implicit_feedback(user_message: str,
                              is_follow_up: bool = False) -> Optional[str]:
    """
    从用户消息内容推导隐式反馈。

    Args:
        user_message: 用户新消息
        is_follow_up: True 表示是对前一轮 ENN 响应的追问（上下文感知）

    Returns:
        FEEDBACK_POSITIVE / FEEDBACK_NEGATIVE / None（无法判断）
    """
    if not user_message:
        return None
    text = user_message.strip()

    # 短句优先：用户只说"不对" / "对" 这种
    for hint in _NEGATIVE_HINTS:
        if hint in text:
            return FEEDBACK_NEGATIVE
    for hint in _POSITIVE_HINTS:
        if hint in text:
            return FEEDBACK_POSITIVE

    # 没有明确关键词 → 根据对话行为推断
    if is_follow_up:
        # 用户没有打断而是继续话题 → 视为弱正信号（置信度较低）
        return FEEDBACK_POSITIVE

    return None


# ============================================================
# 学习进度跟踪器
# ============================================================

class LearningTracker:
    """
    轻量学习进度跟踪器（纯 stdlib，无 torch 依赖）。

    职责：
      - 记录每次训练的 loss trajectory（avg_loss, gate_aux, bal_aux）
      - 记录域覆盖（哪些域出现过训练样本）
      - 记录反馈正负比（最近 N 轮）
      - 提供当前 stats() 供 GrowthGate / 上层读取

    持久化：get_state() / load_state() 返回 dict，调用方负责落盘。
    """

    def __init__(self) -> None:
        self._loss_history: Deque[Dict[str, float]] = deque(maxlen=MAX_LOSS_HISTORY)
        self._domain_coverage: Dict[str, int] = {}  # domain → sample_count
        self._feedback_history: Deque[str] = deque(maxlen=MAX_FEEDBACK_HISTORY)
        self._turn_count: int = 0
        self._learn_count: int = 0
        self._last_learn_time: float = 0.0

    # ---- 增量记录 ----

    def record_turn(self, domain: Optional[str]) -> None:
        """记录一轮交互（不涉及训练）。"""
        self._turn_count += 1
        if domain:
            self._domain_coverage[domain] = self._domain_coverage.get(domain, 0) + 1

    def record_feedback(self, feedback_type: Optional[str]) -> None:
        """记录一条反馈（positive / negative / None）。"""
        if feedback_type:
            self._feedback_history.append(feedback_type)

    def record_train(self, train_result: Dict[str, Any]) -> None:
        """记录一次训练结果（从 ThrottleTrainer.maybe_train 返回）。"""
        self._learn_count += 1
        self._last_learn_time = time.time()
        # 提取 history 里的最后一个 epoch stats
        hs = train_result.get("history", []) if isinstance(train_result, dict) else []
        if hs and isinstance(hs[-1], dict):
            epoch_stats = {
                "avg_loss": float(hs[-1].get("avg_loss", 0.0)),
                "avg_gate_aux": float(hs[-1].get("avg_gate_aux", 0.0)),
                "avg_balance_aux": float(hs[-1].get("avg_balance_aux", 0.0)),
            }
            self._loss_history.append(epoch_stats)

    # ---- 读取 ----

    @property
    def turn_count(self) -> int:
        return self._turn_count

    @property
    def learn_count(self) -> int:
        return self._learn_count

    def get_loss_trajectory(self, last_n: int = 10) -> List[float]:
        """最近 N 次训练的 avg_loss 序列。"""
        losses = [h["avg_loss"] for h in self._loss_history if "avg_loss" in h]
        return losses[-last_n:]

    def get_domain_coverage(self) -> Dict[str, float]:
        """返回 5 域覆盖比例（GrowthGate 风格：math/physics/social/economy/logic → True/False）。"""
        all_domains = ["math", "physics", "social", "economy", "logic"]
        total = sum(self._domain_coverage.values()) or 1
        return {d: self._domain_coverage.get(d, 0) / total for d in all_domains}

    def get_feedback_ratio(self, last_n: int = 50) -> Dict[str, float]:
        """最近 N 轮反馈的正负比例。"""
        recent = list(self._feedback_history)[-last_n:]
        if not recent:
            return {"positive": 0.0, "negative": 0.0, "sample_count": 0}
        pos = sum(1 for f in recent if f == FEEDBACK_POSITIVE)
        neg = sum(1 for f in recent if f == FEEDBACK_NEGATIVE)
        return {"positive": pos / len(recent),
                "negative": neg / len(recent),
                "sample_count": len(recent)}

    def should_grow_input(self) -> Dict[str, Any]:
        """
        供 GrowthGate.should_grow() 读取的三因子输入。
        将来 GrowthGate 可以直接从 InteractiveLearner 读取，
        而不是自己模拟 loss_history。
        """
        losses = self.get_loss_trajectory(5)
        coverage = self.get_domain_coverage()
        covered_domains = sum(1 for v in coverage.values() if v > 0)
        # 收敛判据：最近 5 次训练 avg_loss 降幅
        if len(losses) >= 5 and losses[0] > 0:
            drop = (losses[0] - losses[-1]) / losses[0]
        else:
            drop = 1.0  # 数据不足 → 认为未收敛
        return {
            "loss_history": list(self.get_loss_trajectory(10)),
            "convergence_drop": drop,
            "domain_coverage": {d: coverage.get(d, 0) > 0
                                 for d in ["math", "physics", "social",
                                           "economy", "logic"]},
            "domains_covered": covered_domains,
            "learn_count": self._learn_count,
        }

    def stats(self) -> Dict[str, Any]:
        return {
            "turn_count": self._turn_count,
            "learn_count": self._learn_count,
            "last_learn_ago_s": int(time.time() - self._last_learn_time)
                                if self._last_learn_time else -1,
            "losses_last_10": self.get_loss_trajectory(10),
            "domain_counts": dict(self._domain_coverage),
            "feedback_ratio": self.get_feedback_ratio(),
        }

    # ---- 序列化 ----

    def get_state(self) -> Dict[str, Any]:
        return {
            "loss_history": list(self._loss_history),
            "domain_coverage": dict(self._domain_coverage),
            "feedback_history": list(self._feedback_history),
            "turn_count": self._turn_count,
            "learn_count": self._learn_count,
            "last_learn_time": self._last_learn_time,
        }

    def load_state(self, state: Optional[Dict[str, Any]]) -> None:
        if not isinstance(state, dict):
            return
        self._loss_history.clear()
        for h in state.get("loss_history", []) or []:
            self._loss_history.append(h)
        self._domain_coverage = dict(state.get("domain_coverage", {}) or {})
        self._feedback_history.clear()
        for f in state.get("feedback_history", []) or []:
            self._feedback_history.append(f)
        self._turn_count = int(state.get("turn_count", 0))
        self._learn_count = int(state.get("learn_count", 0))
        self._last_learn_time = float(state.get("last_learn_time", 0.0))


# ============================================================
# InteractiveLearner（主类）
# ============================================================

class InteractiveLearner:
    """
    Edge 神经元网络互动学习编排器。

    职责（不是新 Trainer！是 ThrottleTrainer 包装器）：
      1. 每轮用户交互 → 构造 T1/T7 训练样本入队
      2. 用户反馈（显式/隐式）→ 构造 T6/T5 训练样本入队
      3. 节流触发微学习 → 跟踪进度
      4. 训练后自动持久化权重（GM.save）

    用法：
        from elr_sellm.core_dev.interactive_learning import InteractiveLearner
        il = InteractiveLearner(enn_manager=mgr, throttle_batch=10)

        # 每轮对话后调
        il.on_turn("1+1 等于几？", "2", domain="math")

        # 用户反馈（显式或隐式推导）
        il.on_feedback(is_positive=True)

        # 节流触发训练（或 force=True 强制）
        r = il.maybe_learn()
        if r.get("trained"):
            print(r["train_result"]["history"][-1])

        # 会话结束 flush
        il.flush()
    """

    def __init__(self,
                 enn_manager: Any = None,
                 throttle_batch: int = 10,
                 max_queue: int = 2000,
                 epochs: int = 1,
                 batch_size: int = 4,
                 weight_path: Optional[str] = None,
                 enable_grow: bool = True) -> None:
        """
        Args:
            enn_manager: ENNManager 实例（训练目标 + generate 推理）
            throttle_batch: ThrottleTrainer 节流阈值（默认 10 条 = 每 10 轮触发一次）
            max_queue: ThrottleTrainer 队列上限
            epochs: 每次微学习的 epoch 数（Edge 微学习不宜多，1-3 即可）
            batch_size: EndogenousTrainer batch_size
            weight_path: 训练后自动 save 的路径（None = GM 默认路径）
            enable_grow: 是否在微学习后尝试 GrowthGate + GM.grow（Edge 自我涌现路径）
        """
        self._enn_manager = enn_manager
        self._throttle_batch = int(throttle_batch)
        self._epochs = int(epochs)
        self._batch_size = int(batch_size)
        self._max_queue = int(max_queue)
        self._weight_path = weight_path
        self._enable_grow = bool(enable_grow)

        # ---- 延迟初始化的组件（try-except 降级三态）----
        self._throttle: Optional[Any] = None
        self._throttle_note: str = "not_initialized"
        self._gm: Optional[Any] = None  # MoEGrowthManager（save/grow）

        # 学习进度跟踪器（纯 stdlib，无降级）
        self.tracker = LearningTracker()

        #  turn 缓冲区：最近 MAX_TURN_BUFFER 轮交互，供 on_feedback 配对
        self._turn_buffer: Deque[Dict[str, Any]] = deque(maxlen=MAX_TURN_BUFFER)

        # 隐式反馈上下文：用户上一条消息的内容
        self._last_user_message: str = ""
        self._last_feedback_hint: Optional[str] = None

    # ------------------------------------------------------------
    # 延迟初始化
    # ------------------------------------------------------------

    def _ensure_throttle(self) -> Optional[Any]:
        """懒加载 ThrottleTrainer（延迟 import torch）。"""
        if self._throttle is not None:
            return self._throttle
        if self._enn_manager is None:
            self._throttle_note = "no_enn_manager"
            return None
        try:
            from elr_sellm.core_dev.throttle_trainer import ThrottleTrainer
            self._throttle = ThrottleTrainer(
                enn_manager=self._enn_manager,
                throttle_batch=self._throttle_batch,
                max_queue=self._max_queue,
                epochs=self._epochs,
                batch_size=self._batch_size,
            )
            self._throttle_note = "ready"
            return self._throttle
        except (ImportError, OSError) as e:
            self._throttle_note = "import_failed:{0}".format(type(e).__name__)
            return None

    def _ensure_gm(self) -> Optional[Any]:
        """懒加载 MoEGrowthManager（训练后 save_weights 用）。"""
        if self._gm is not None:
            return self._gm
        if self._enn_manager is None:
            return None
        try:
            from elr_sellm.core_dev.moe_growth_manager import MoEGrowthManager
            self._gm = MoEGrowthManager(self._enn_manager,
                                         weight_path=self._weight_path)
            return self._gm
        except (ImportError, OSError):
            return None

    # ------------------------------------------------------------
    # 公开 API：on_turn / on_feedback / maybe_learn / flush
    # ------------------------------------------------------------

    @property
    def is_ready(self) -> bool:
        return self._ensure_throttle() is not None

    @property
    def throttle_note(self) -> str:
        self._ensure_throttle()
        return self._throttle_note

    def on_turn(self,
                user_input: str,
                enn_response: Optional[str] = None,
                domain: Optional[str] = None,
                context: Optional[Dict[str, Any]] = None,
                auto_infer_domain: bool = True) -> Dict[str, Any]:
        """
        捕获一轮用户→ENN 交互，生成训练样本入队。

        Args:
            user_input: 用户原始输入 query
            enn_response: ENN 生成的响应文本（可 None，表示 ENN 尚未响应）
            domain: 显式域指定（None = 自动从关键词推断）
            context: 可选上下文（如 prior_turns=[...]、task_hint="..."）
            auto_infer_domain: True 时 domain=None 自动关键词推断

        Returns:
            {"enqueued": int, "samples": [...], "queue_size": int}
        """
        self.tracker.record_turn(domain)

        # 域推断
        resolved_domain = domain
        if resolved_domain is None and auto_infer_domain:
            resolved_domain = infer_domain(user_input)

        # 构造样本列表
        samples: List[Dict[str, Any]] = []

        # T1_self_encode: 把用户输入原样入队（帮助种子学习自己的词汇）
        samples.append({
            "task": "T1_self_encode",
            "input": user_input,
            "target": user_input,
            "domain": resolved_domain,
        })

        # T7_end_to_end: user → response（如果 ENN 有响应）
        if enn_response:
            samples.append({
                "task": "T7_end_to_end",
                "input": user_input,
                "target": enn_response,
                "domain": resolved_domain,
            })

        # 入队
        tt = self._ensure_throttle()
        enqueued = 0
        if tt is not None:
            for s in samples:
                r = tt.queue_sample(s)
                if r.get("enqueued"):
                    enqueued += 1

        # 暂存到 turn_buffer（供 on_feedback 配对）
        self._turn_buffer.append({
            "user_input": user_input,
            "enn_response": enn_response or "",
            "domain": resolved_domain,
            "timestamp": time.time(),
            "samples": samples,
        })

        self._last_user_message = user_input

        # 隐式反馈推导（上下文感知）
        is_follow_up = self._last_feedback_hint is not None
        implicit = derive_implicit_feedback(user_input, is_follow_up=is_follow_up)
        if implicit:
            self._last_feedback_hint = implicit
            # 隐式反馈自动转 on_feedback（低置信度，不覆盖显式）
            self.on_feedback(is_positive=(implicit == FEEDBACK_POSITIVE),
                             confidence=0.3,  # 隐式反馈置信度低
                             _implicit=True)

        return {
            "enqueued": enqueued,
            "samples": samples,
            "queue_size": tt.queue_size if tt is not None else 0,
            "inferred_domain": resolved_domain,
        }

    def on_feedback(self,
                    is_positive: bool,
                    correction: Optional[str] = None,
                    confidence: Optional[float] = None,
                    _implicit: bool = False) -> Dict[str, Any]:
        """
        用户反馈 → 构造 T6_preference + T5_confidence_calibrate 样本入队。

        Args:
            is_positive: True = 用户认可 ENN 响应；False = 用户否定 / 纠错
            correction: 用户提供的纠正文本（当 is_positive=False 时有值）
            confidence: 反馈置信度（0.0~1.0，None=1.0；隐式反馈建议 ≤0.5）
            _implicit: 内部参数：True 表示是隐式推导的反馈（不覆盖显式）

        Returns:
            {"enqueued": int, "samples": [...], "feedback_type": str}
        """
        fb_type = FEEDBACK_POSITIVE if is_positive else FEEDBACK_NEGATIVE
        self.tracker.record_feedback(fb_type)

        # 取最近一轮交互配对
        latest = self._turn_buffer[-1] if self._turn_buffer else None
        if latest is None:
            return {"enqueued": 0, "samples": [], "note": "no_prior_turn",
                    "feedback_type": fb_type}

        user_input = latest["user_input"]
        enn_resp = latest["enn_response"] or ""
        domain = latest["domain"]

        conf = float(confidence) if confidence is not None else (0.4 if _implicit else 1.0)

        samples: List[Dict[str, Any]] = []

        # T6_preference: (input, preferred_response) → positive / negative
        # 用户认可的 ENN 响应 = positive；用户否定的 = negative
        if is_positive:
            samples.append({
                "task": "T6_preference",
                "input": user_input,
                "label": "positive",
                "target": conf,
                "domain": domain,
            })
        else:
            samples.append({
                "task": "T6_preference",
                "input": user_input,
                "label": "negative",
                "target": 1.0 - conf,
                "domain": domain,
            })
            # 如果有纠正文本 → T7_end_to_end（user → correction）
            if correction:
                samples.append({
                    "task": "T7_end_to_end",
                    "input": user_input,
                    "target": correction,
                    "domain": domain,
                })

        # T5_confidence_calibrate: input → target_confidence
        samples.append({
            "task": "T5_confidence_calibrate",
            "input": user_input,
            "target": conf if is_positive else (1.0 - conf),
            "domain": domain,
        })

        # 入队
        tt = self._ensure_throttle()
        enqueued = 0
        if tt is not None:
            for s in samples:
                r = tt.queue_sample(s)
                if r.get("enqueued"):
                    enqueued += 1

        self._last_feedback_hint = fb_type
        return {"enqueued": enqueued, "samples": samples,
                "queue_size": tt.queue_size if tt is not None else 0,
                "feedback_type": fb_type, "confidence": conf,
                "is_implicit": _implicit}

    def maybe_learn(self,
                    force: bool = False,
                    epochs: Optional[int] = None,
                    auto_save: bool = True,
                    auto_grow: bool = False) -> Dict[str, Any]:
        """
        节流触发微学习。

        Args:
            force: True = 忽略节流阈值，强制训练
            epochs: 覆盖默认 epoch 数
            auto_save: 训练后是否自动 GM.save() 持久化
            auto_grow: 训练后是否尝试 GrowthGate + GM.grow()（需要 enable_grow=True）

        Returns:
            ThrottleTrainer.maybe_train() 返回结构 + 持久化/grow 附加字段
        """
        tt = self._ensure_throttle()
        if tt is None:
            return {"trained": False, "note": self._throttle_note}

        r = tt.maybe_train(force=force, epochs=epochs)

        # 训练成功 → 跟踪 + 持久化 + 可选 grow
        if r.get("trained"):
            self.tracker.record_train(r.get("train_result") or {})

            # 持久化权重（Edge 种子在互动中生长，每微学习轮次都需要落盘）
            save_r: Dict[str, Any] = {}
            if auto_save:
                gm = self._ensure_gm()
                if gm is not None:
                    save_r = gm.save()  # GM.save() 用 self._weight_path
                    r["save_result"] = save_r

            # GrowthGate + GM.grow（Edge 自我涌现路径）
            if auto_grow and self._enable_grow:
                grow_r = self._try_grow()
                if grow_r:
                    r["grow_result"] = grow_r

        return r

    def flush(self,
              epochs: Optional[int] = None,
              auto_save: bool = True) -> Dict[str, Any]:
        """会话结束 → 强制训练队列 + save_weights。"""
        tt = self._ensure_throttle()
        if tt is None:
            return {"trained": False, "note": self._throttle_note}

        r = tt.flush(epochs=epochs)
        if r.get("trained"):
            self.tracker.record_train(r.get("train_result") or {})
            if auto_save:
                gm = self._ensure_gm()
                if gm is not None:
                    save_r = gm.save()
                    r["save_result"] = save_r
        return r

    # ------------------------------------------------------------
    # GrowthGate + GM.grow（Edge 自我涌现：从小规模扩容到大规模）
    # ------------------------------------------------------------

    def _try_grow(self) -> Optional[Dict[str, Any]]:
        """
        微学习后 GrowthGate 判定是否需要扩容 → GM.grow()。
        扩容意味着 Edge ENN 从 G2 → G3（或更大），属于 Edge 自我涌现路径。

        注意：G3→G4 需要 ≥32GB RAM（fp32 ≈ 5.9GB），GrowthGate 内部已硬拦截。
        """
        if not self._enable_grow or self._enn_manager is None:
            return None
        try:
            from elr_sellm.core_dev.moe_growth_manager import GrowthGate
            gm = self._ensure_gm()
            if gm is None:
                return None

            # 规则数（从 rule_store 读取）
            rule_count = 0
            try:
                pkg_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                rs_path = os.path.join(pkg_dir, "data", "rule_store.json")
                if os.path.exists(rs_path):
                    with open(rs_path, "r", encoding="utf-8") as f:
                        rs = json.load(f)
                    rule_count = len((rs.get("graph") or {}).get("rules", []) or [])
            except (OSError, ValueError):
                pass

            grow_input = self.tracker.should_grow_input()
            gg = GrowthGate(
                rule_count=rule_count,
                loss_history=grow_input["loss_history"],
                domain_coverage=grow_input["domain_coverage"],
                current_scale=gm.param_count() and "G2" or "G2",  # 默认 G2
            )
            decision = gg.should_grow()
            if decision.get("should_grow"):
                target = decision.get("next_scale")
                grow_r = gm.grow(target_scale=target)
                return {"decision": decision, "grow_result": grow_r}
            return {"decision": decision, "grow_result": None}
        except Exception as e:
            return {"note": "grow_failed:{0}:{1}".format(type(e).__name__, e)}

    # ------------------------------------------------------------
    # 便捷方法
    # ------------------------------------------------------------

    def stats(self) -> Dict[str, Any]:
        """返回当前完整状态（调试 / 监控用）。"""
        tt = self._ensure_throttle()
        return {
            "is_ready": self.is_ready,
            "throttle_note": self._throttle_note,
            "throttle_stats": tt.stats() if tt is not None else None,
            "tracker": self.tracker.stats(),
            "turn_buffer_size": len(self._turn_buffer),
        }

    def queue_stats(self) -> Dict[str, Any]:
        tt = self._ensure_throttle()
        if tt is None:
            return {}
        return tt.stats()

    # ------------------------------------------------------------
    # 持久化（学习进度 + turn buffer）
    # ------------------------------------------------------------

    def get_state(self) -> Dict[str, Any]:
        return {
            "tracker": self.tracker.get_state(),
            "turn_buffer": list(self._turn_buffer),
            "last_user_message": self._last_user_message,
            "last_feedback_hint": self._last_feedback_hint,
        }

    def load_state(self, state: Optional[Dict[str, Any]]) -> None:
        if not isinstance(state, dict):
            return
        self.tracker.load_state(state.get("tracker"))
        self._turn_buffer.clear()
        for t in state.get("turn_buffer", []) or []:
            self._turn_buffer.append(t)
        self._last_user_message = state.get("last_user_message", "")
        self._last_feedback_hint = state.get("last_feedback_hint")


# ============================================================
# 便捷单例（可选，调用方也可以自己 new InteractiveLearner）
# ============================================================

_global_il: Optional[InteractiveLearner] = None


def get_interactive_learner(enn_manager: Any = None,
                            **kwargs: Any) -> Optional[InteractiveLearner]:
    """
    获取全局 InteractiveLearner 单例（懒创建）。
    调用方第一次必须传入 enn_manager；后续调用可省略。
    """
    global _global_il
    if _global_il is None:
        if enn_manager is None:
            return None
        _global_il = InteractiveLearner(enn_manager=enn_manager, **kwargs)
    elif enn_manager is not None and _global_il._enn_manager is not enn_manager:
        # enn_manager 变了 → 重建
        _global_il = InteractiveLearner(enn_manager=enn_manager, **kwargs)
    return _global_il
