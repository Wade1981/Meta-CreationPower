# -*- coding: utf-8 -*-
"""
ELR-SELLM 右脑深度推理架构 · Phase E.3
端侧微学习闭环（Neural Growth）—— 理解→体验→验证→执行→迭代进化的神经侧落地

职责：把每轮对话中「被验证为好/坏的回应」变成训练信号，在无 GPU 的本机用
极小偏好适配器（PreferenceBackend，字符 bigram 哈希特征 + 线性偏好头，
~65K 参数 ≈ 256KB，numpy 实现）做 margin ranking 微步学习；学到的权重经
E.2 NeuralStore 跨会话落盘，下次启动自动灌注——硅基伙伴对「什么是好回应」
的直觉在交互中连续生长。

设计要点：
  - 学习信号零新增标注：全部复用 Phase D 现成产物——
    D.2 裁决晋升/印证（verdict_promote/verified）、交叉验证共识/矛盾
    （sim_consensus/conflict）、D.2 质检强化/衰减（coherence_pass/fail）；
    用户显式反馈接口预留；无信号不贴标签（D-01，绝不编造训练标签）；
  - 安全侧优先：一轮中正负信号并存时按「负信号优先」定标签（呼应 D-04
    宁可回退也不把坏样本当好样本学）；
  - CPU 预算闸：复杂度 <0.7 不训练（与 L2 重引擎同闸）；每次训练最多
    LEARN_PAIRS_PER_SESSION 个正负对、每对一步 SGD；训练中推理用旧权重；
  - 节流：每累计 LEARN_INTERVAL 条有标签经验才训练一次，与 D.2 节流同模式；
  - 降级矩阵：numpy 不可用→后端为 None，经验池照常记录但不训练（no_backend）；
    复杂度不足→low_complexity；正负对不足→insufficient；未到节流点→throttled；
  - 纯标准库 + numpy 延迟导入，Python 3.9 兼容。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-05
"""

from __future__ import annotations

import json
import os
import random
import tempfile
import time
from typing import Any, Dict, List, Optional, Tuple

# E.2 持久化底座（全限定导入，避免裸模块名双实例）
try:
    from elr_sellm.core_dev.neural_weight_store import NeuralStore
except (ImportError, OSError):
    try:
        from neural_weight_store import NeuralStore
    except (ImportError, OSError):
        NeuralStore = None

# ============================================================
# 常量
# ============================================================
LEARN_COMPLEXITY_GATE = 0.7      # 复杂度闸：低于此值不训练（与 L2 同闸）
LEARN_INTERVAL = 5               # 每累计 5 条有标签经验触发一次训练
LEARN_PAIRS_PER_SESSION = 8      # 每次训练最多采样的正负对数
LEARN_LR = 0.05                  # 微步学习率
LEARN_MARGIN = 0.5               # margin ranking 间隔
MAX_EXPERIENCES = 2000           # 经验池 FIFO 上限
PROMOTED_WEIGHT_BOOST = 2.0      # 本轮有规则固化(promoted)时经验权重加倍

_QUERY_CLIP = 200                # 经验文本截断（控制经验池体积）
_RESPONSE_CLIP = 500

_BUFFER_VERSION = "e3"


def _default_buffer_path() -> str:
    """默认经验池路径：<包根>/elr_sellm/data/neural_experience.json"""
    pkg_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(pkg_dir, "data", "neural_experience.json")


# ============================================================
# 学习信号映射（D.2/D.3 产物 → 训练标签）
# ============================================================

def derive_label(evolution_report: Optional[Dict] = None,
                 coherence_evolution: Optional[Dict] = None,
                 coherence_check: Optional[Dict] = None,
                 user_feedback: Optional[str] = None) -> Tuple[Optional[int], float, List[str]]:
    """
    从一轮对话的验证产物推导训练标签。

    Returns:
        (label, weight, signals)
        label: +1 正样本 / -1 负样本 / None 无信号（不入训练，D-01）
        weight: 经验权重（本轮有规则固化 promoted 时加倍）
        signals: 触发信号名列表（可解释/观测用）
    口径与 D.2 完全对齐：独立/单轨/none 无证据不贴标签；
    质检仅取 MAJOR/CRITICAL 为负、实际触发强化为正（平庸 NONE 不泛滥成正样本）。
    """
    positive_signals: List[str] = []
    negative_signals: List[str] = []
    weight = 1.0

    # 用户显式反馈最高优先
    if user_feedback in ("positive", "neg", "negative"):
        label = 1 if user_feedback == "positive" else -1
        return label, weight, ["user_{0}".format(user_feedback)]

    evo = evolution_report or {}
    # D.2 裁决：promoted / verified
    verdicts = evo.get("verdicts") or {}
    if verdicts.get("promoted", 0) > 0:
        positive_signals.append("verdict_promote")
    if verdicts.get("verified", 0) > 0:
        positive_signals.append("verdict_verified")
    # D.2 交叉验证反馈：共识强化 / 矛盾衰减
    fb_cv = (evo.get("feedback") or {}).get("cross_validation") or {}
    cv_status = fb_cv.get("status")
    if cv_status == "consensus" or fb_cv.get("reinforced", 0) > 0:
        positive_signals.append("sim_consensus")
    if cv_status == "conflict" or fb_cv.get("penalized", 0) > 0:
        negative_signals.append("sim_conflict")
    # D.3 生命周期：本轮有规则固化 → 经验权重加倍
    lifecycle = evo.get("lifecycle") or {}
    if lifecycle.get("promoted", 0) > 0:
        weight = PROMOTED_WEIGHT_BOOST

    # D.2 质检反馈：实际强化为正 / 衰减或 MAJOR+ 为负
    co_evo = coherence_evolution or {}
    co_fb = co_evo.get("coherence") or {}
    if co_fb.get("reinforced", 0) > 0:
        positive_signals.append("coherence_pass")
    if co_fb.get("penalized", 0) > 0:
        negative_signals.append("coherence_fail")
    severity = (coherence_check or {}).get("severity_max")
    if severity in ("MAJOR", "CRITICAL"):
        negative_signals.append("coherence_fail")

    # 负信号优先（安全侧；呼应 D-04）
    if negative_signals:
        return -1, weight, positive_signals + negative_signals
    if positive_signals:
        return 1, weight, positive_signals
    return None, weight, []


# ============================================================
# 经验池
# ============================================================

class ExperienceBuffer:
    """
    带标签对话经验池（FIFO + JSON 原子持久化）。
    只保存有标签经验；无标签经验由调用方决定不入库（D-01）。
    """

    def __init__(self, path: Optional[str] = None, max_size: int = MAX_EXPERIENCES) -> None:
        self.path = path or _default_buffer_path()
        self.max_size = max_size
        self.records: List[Dict[str, Any]] = []
        self._seq = 0
        self.since_learn = 0          # 自上次训练以来新增有标签经验数
        self.last_load_note: str = "not_loaded"

    def add(self, query: str, response: str, label: int, weight: float,
            signals: List[str], query_id: Optional[str] = None,
            rule_ids: Optional[List[str]] = None) -> Dict[str, Any]:
        self._seq += 1
        record = {
            "exp_id": self._seq,
            "ts": time.time(),
            "query_id": query_id,
            "query": (query or "")[:_QUERY_CLIP],
            "response": (response or "")[:_RESPONSE_CLIP],
            "label": label,
            "weight": float(weight),
            "signals": list(signals),
            # E.4：本轮命中的规则 ID（符号→神经权重通道用，规则固化/归档时回溯调整关联经验权重）
            "rule_ids": [str(r) for r in (rule_ids or [])],
        }
        self.records.append(record)
        # FIFO 淘汰
        if len(self.records) > self.max_size:
            self.records = self.records[-self.max_size:]
        self.since_learn += 1
        return record

    def stats(self) -> Dict[str, Any]:
        pos = sum(1 for r in self.records if r["label"] > 0)
        neg = sum(1 for r in self.records if r["label"] < 0)
        return {"total": len(self.records), "positive": pos, "negative": neg,
                "since_learn": self.since_learn}

    def adjust_weights_for_rules(self, rule_ids: List[str], factor: float,
                                 cap: float, floor: float = 0.05) -> int:
        """
        E.4 符号→神经权重通道：规则生命周期变更时，回溯调整与该规则关联的
        历史经验权重（固化规则关联经验加权、归档规则关联经验降权）。

        Returns:
            实际调整的经验条数
        """
        if not rule_ids:
            return 0
        target = {str(r) for r in rule_ids}
        adjusted = 0
        for rec in self.records:
            if target.intersection(rec.get("rule_ids", [])):
                new_w = rec["weight"] * factor
                new_w = min(cap, max(floor, new_w))
                if abs(new_w - rec["weight"]) > 1e-9:
                    rec["weight"] = round(new_w, 4)
                    adjusted += 1
        return adjusted

    def _text_of(self, record: Dict[str, Any]) -> str:
        return record["query"] + " " + record["response"]

    def sample_pairs(self, k: int) -> List[Tuple[str, str, float, float]]:
        """
        采样 k 个 (正样本文本, 负样本文本, 正权重, 负权重) 对比对。
        正负任一不足则按可配对数返回；权重越高被采中概率越大。
        """
        pos = [r for r in self.records if r["label"] > 0]
        neg = [r for r in self.records if r["label"] < 0]
        if not pos or not neg:
            return []
        pairs = []
        for _ in range(k):
            p = self._weighted_pick(pos)
            n = self._weighted_pick(neg)
            pairs.append((self._text_of(p), self._text_of(n),
                          p.get("weight", 1.0), n.get("weight", 1.0)))
        return pairs

    @staticmethod
    def _weighted_pick(records: List[Dict[str, Any]]) -> Dict[str, Any]:
        weights = [max(0.01, r.get("weight", 1.0)) for r in records]
        total = sum(weights)
        r = random.random() * total
        upto = 0.0
        for rec, w in zip(records, weights):
            upto += w
            if r <= upto:
                return rec
        return records[-1]

    # ---------- 持久化（原子写 + 容错三态，复刻 D.1/E.2 模式） ----------

    def save(self, path: Optional[str] = None) -> Dict[str, Any]:
        target = path or self.path
        d = os.path.dirname(os.path.abspath(target))
        if d and not os.path.exists(d):
            os.makedirs(d, exist_ok=True)
        payload = {"version": _BUFFER_VERSION, "saved_at": time.time(),
                   "seq": self._seq, "since_learn": self.since_learn,
                   "experiences": self.records}
        tmp_path = None
        try:
            fd, tmp_path = tempfile.mkstemp(prefix=".neural_exp_", suffix=".tmp", dir=d)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, target)
            tmp_path = None
            return {"ok": True, "path": target, "count": len(self.records), "note": "saved"}
        except Exception as e:
            return {"ok": False, "path": target, "count": 0,
                    "note": "save_failed: {0}: {1}".format(type(e).__name__, e)}
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    def load(self, path: Optional[str] = None) -> str:
        """加载经验池；缺失/损坏/格式非法回退空池，返回 note"""
        target = path or self.path
        if not os.path.exists(target):
            self.last_load_note = "file_missing"
            return self.last_load_note
        try:
            with open(target, "r", encoding="utf-8") as f:
                payload = json.load(f)
        except (json.JSONDecodeError, OSError, UnicodeDecodeError) as e:
            self.last_load_note = "corrupt: {0}".format(type(e).__name__)
            return self.last_load_note
        if not isinstance(payload, dict) or not isinstance(payload.get("experiences"), list):
            self.last_load_note = "invalid_format"
            return self.last_load_note
        records = []
        for r in payload["experiences"]:
            if not isinstance(r, dict) or r.get("label") not in (1, -1):
                continue
            r.setdefault("rule_ids", [])   # 兼容 E.3 旧格式（无 rule_ids 字段）
            records.append(r)
        self.records = records[-self.max_size:]
        self._seq = int(payload.get("seq", len(records)))
        self.since_learn = int(payload.get("since_learn", 0))
        self.last_load_note = "loaded"
        return self.last_load_note


# ============================================================
# 偏好适配器后端（numpy 极小网络，CPU 微步学习）
# ============================================================

def _stable_hash(s: str) -> int:
    """确定性字符串哈希（跨进程/跨会话稳定；不能用内置 hash()，其受 PYTHONHASHSEED 随机化）"""
    h = 0
    for ch in s:
        h = (h * 131 + ord(ch)) & 0xFFFFFFFF
    return h


class PreferenceBackend:
    """
    字符 unigram+bigram 确定性哈希二值特征 + 线性 margin 头的在线感知机适配器。

    模型：text → 特征桶集合（去重二值向量 x，4096 维稀疏）→ 偏好分 s = Σ_{i∈x} W_i
    训练：margin ranking hinge loss = max(0, margin - s_pos + s_neg)，
          违例时感知机更新：正样本特征桶 W += lr，负样本特征桶 W -= lr。
    特性：稀疏、纯索引加法（CPU 极快）、线性可分数据有限步收敛、可解释
          （W_i 即「该字/bigram 关联好回应」的权重）；零初始化即无偏。
    参数：4096（fp32 ≈ 16KB，远低于 5MB 生长增量预算）。
    """

    HASH_VOCAB = 4096

    def __init__(self, lr: float = 0.2, margin: float = 1.0,
                 seed: int = 42) -> None:
        import numpy as np
        self.np = np
        self.W = np.zeros(self.HASH_VOCAB, dtype="float64")
        self.lr = lr
        self.margin = margin
        self.train_steps = 0

    @classmethod
    def _feature_buckets(cls, text: str):
        """字符 unigram + bigram → 确定性哈希桶索引（去重二值特征，中文无需分词器）"""
        t = (text or "").strip()
        if not t:
            return None
        buckets = set()
        for ch in t:
            buckets.add(_stable_hash(ch) % cls.HASH_VOCAB)
        for i in range(len(t) - 1):
            buckets.add(_stable_hash(t[i:i + 2]) % cls.HASH_VOCAB)
        return buckets

    def score(self, text: str) -> float:
        buckets = self._feature_buckets(text)
        if not buckets:
            return 0.0
        idx = self.np.array(list(buckets), dtype="int64")
        return float(self.W[idx].sum())

    def pair_loss(self, pos_text: str, neg_text: str) -> float:
        sp = self.score(pos_text)
        sn = self.score(neg_text)
        return max(0.0, self.margin - sp + sn)

    def train_pair(self, pos_text: str, neg_text: str,
                   w_pos: float = 1.0, w_neg: float = 1.0) -> float:
        """
        一步感知机更新。返回更新前的 pair loss。
        样本权重折进更新步长（高权重经验推动更大）。
        """
        pos_buckets = self._feature_buckets(pos_text)
        neg_buckets = self._feature_buckets(neg_text)
        sp = self.score(pos_text)
        sn = self.score(neg_text)
        loss = max(0.0, self.margin - sp + sn)
        if loss > 0 and pos_buckets and neg_buckets:
            pi = self.np.array(list(pos_buckets), dtype="int64")
            ni = self.np.array(list(neg_buckets), dtype="int64")
            self.W[pi] += self.lr * w_pos
            self.W[ni] -= self.lr * w_neg
        self.train_steps += 1
        return loss

    def export_weights(self) -> Dict[str, list]:
        return {"pref_W": self.W.tolist()}

    def import_weights(self, weights: Dict[str, Any]) -> bool:
        try:
            if "pref_W" not in weights:
                return False
            W = self.np.array(weights["pref_W"], dtype="float64")
            if W.shape != self.W.shape:
                return False
            self.W = W
            return True
        except Exception:
            return False

    def param_count(self) -> int:
        return int(self.W.size)


def create_preference_backend() -> Optional[PreferenceBackend]:
    """工厂：numpy 不可用时返回 None（调用方走 no_backend 降级）"""
    try:
        import numpy  # noqa: F401
        return PreferenceBackend()
    except ImportError:
        return None


# ============================================================
# 端侧微学习编排器
# ============================================================

class NeuralGrowthManager:
    """
    端侧微学习闭环编排（不占 A.4 引擎槽位）：
    记录经验 → 信号贴标签 → 节流 + CPU 闸 → 微步训练 → E.2 落盘。
    """

    _AUTO = object()   # 哨兵：区分「未传参（自动创建后端）」与「显式 None（强制无后端，降级测试用）」

    def __init__(self, store: Optional[Any] = None,
                 buffer: Optional[ExperienceBuffer] = None,
                 backend: Any = _AUTO) -> None:
        self.store = store if store is not None else (NeuralStore() if NeuralStore else None)
        self.buffer = buffer or ExperienceBuffer()
        self.backend = create_preference_backend() if backend is self._AUTO else backend
        # ---- P1-5: ENN 基座训练桥接（可选）----
        self._enn_manager: Optional[Any] = None
        self._throttle_trainer: Optional[Any] = None
        self._enn_sync_batch: int = 100    # 每累计 100 条偏好经验同步一次 ENN
        self._enn_sync_count: int = 0
        self._enn_bridge_note: str = "no_enn_attached"
        # 启动：经验池 + 适配器权重跨会话灌注
        self.buffer.load()
        self._loaded_adapter_note = "no_backend" if self.backend is None else "no_store"
        if self.backend is not None and self.store is not None:
            try:
                res = self.store.load()
                if res.get("loaded") and self.backend.import_weights(res.get("adapter", {})):
                    self._loaded_adapter_note = res.get("note", "loaded")
                    # 同步恢复累计训练步数（跨会话连续自我认知）
                    steps = (res.get("meta") or {}).get("train_steps")
                    if isinstance(steps, int) and steps > 0:
                        self.backend.train_steps = steps
                elif res.get("loaded"):
                    self._loaded_adapter_note = "adapter_shape_mismatch"
                else:
                    self._loaded_adapter_note = res.get("note", "file_missing")
            except Exception as e:
                self._loaded_adapter_note = "load_failed: {0}".format(type(e).__name__)
        self.total_samples = 0

    # ---------- 1. 记录经验 ----------

    @staticmethod
    def _extract_rule_ids(evolution_report: Optional[Dict]) -> List[str]:
        """从 D.2/D.3 演化报告提取本轮命中规则 ID（usage.rule_ids）"""
        if not evolution_report:
            return []
        ids = (evolution_report.get("usage") or {}).get("rule_ids") or []
        return [str(r) for r in ids if r]

    def record_experience(self, query: str, response: str,
                         evolution_report: Optional[Dict] = None,
                         coherence_evolution: Optional[Dict] = None,
                         coherence_check: Optional[Dict] = None,
                         user_feedback: Optional[str] = None,
                         query_id: Optional[str] = None) -> Dict[str, Any]:
        label, weight, signals = derive_label(
            evolution_report=evolution_report,
            coherence_evolution=coherence_evolution,
            coherence_check=coherence_check,
            user_feedback=user_feedback)
        if label is None:
            return {"recorded": False, "label": None, "weight": weight,
                    "signals": [], "note": "unlabeled_skipped"}
        rule_ids = self._extract_rule_ids(evolution_report)
        record = self.buffer.add(query, response, label, weight, signals,
                                 query_id=query_id, rule_ids=rule_ids)
        self.total_samples += 1
        return {"recorded": True, "label": label, "weight": weight,
                "signals": signals, "exp_id": record["exp_id"],
                "rule_ids": rule_ids, "note": "recorded"}

    # ---------- 1b. E.4 符号→神经：规则生命周期回溯调整经验权重 ----------

    PROMOTED_WEIGHT_FACTOR = 2.0    # 固化规则关联经验加权
    ARCHIVED_WEIGHT_FACTOR = 0.5    # 归档规则关联经验降权
    WEIGHT_CAP = 4.0

    def apply_lifecycle_weights(self, evolution_report: Optional[Dict]) -> Dict[str, Any]:
        """
        读 D.3 生命周期 transitions：规则固化(promoted)→关联历史经验权重×2；
        规则归档(archive)→关联历史经验权重×0.5（与坏规则同源的经验少学）。
        权重钳制 [0.05, 4.0]。
        """
        lifecycle = (evolution_report or {}).get("lifecycle") or {}
        transitions = lifecycle.get("transitions") or []
        promoted_ids = [t.get("rule_id") for t in transitions
                        if t.get("to") == "promoted" and t.get("rule_id")]
        archived_ids = [t.get("rule_id") for t in transitions
                        if t.get("to") == "archive" and t.get("rule_id")]
        boosted = self.buffer.adjust_weights_for_rules(
            promoted_ids, self.PROMOTED_WEIGHT_FACTOR, cap=self.WEIGHT_CAP)
        downed = self.buffer.adjust_weights_for_rules(
            archived_ids, self.ARCHIVED_WEIGHT_FACTOR, cap=self.WEIGHT_CAP)
        return {"promoted_boosted": boosted, "archived_downweighted": downed,
                "promoted_rules": len(promoted_ids), "archived_rules": len(archived_ids),
                "note": "applied" if (boosted or downed) else "no_matching_experience"}

    # ---------- 1c. E.4 神经→符号：偏好分排序候选文本 ----------

    def rank_candidates(self, texts: List[str], top_k: Optional[int] = None) -> Dict[str, Any]:
        """
        用神经偏好分给候选文本（联想/灵感/候选响应）排序，高分前置。
        无后端时返回原顺序（note=no_backend），调用方行为不变。
        Returns:
            {"ranked": [{"text","score"}], "note": "ranked"|"no_backend"|"empty"}
        """
        if not texts:
            return {"ranked": [], "note": "empty"}
        if self.backend is None:
            return {"ranked": [{"text": t, "score": None} for t in texts],
                    "note": "no_backend"}
        scored = [{"text": t, "score": self.backend.score(t)} for t in texts]
        scored.sort(key=lambda x: x["score"], reverse=True)
        if top_k is not None and top_k > 0:
            scored = scored[:top_k]
        return {"ranked": scored, "note": "ranked"}

    # ---------- 2. 节流 + 闸控制训练 ----------

    def maybe_learn(self, complexity: float = 1.0,
                    max_pairs: int = LEARN_PAIRS_PER_SESSION) -> Dict[str, Any]:
        """
        满足闸条件时执行一轮微步训练并落盘；否则返回对应 note（不训练）。
        P1-5：偏好训练成功后，尝试提取样本同步 ENN 基座（可选节流）。
        """
        if self.backend is None:
            return {"learned": False, "note": "no_backend"}
        if complexity is not None and complexity < LEARN_COMPLEXITY_GATE:
            return {"learned": False, "note": "low_complexity",
                    "complexity": complexity}
        st = self.buffer.stats()
        if st["positive"] < 1 or st["negative"] < 1:
            return {"learned": False, "note": "insufficient_experience", "stats": st}
        if self.buffer.since_learn < LEARN_INTERVAL:
            return {"learned": False, "note": "throttled", "stats": st,
                    "since_learn": self.buffer.since_learn}

        pairs = self.buffer.sample_pairs(max_pairs)
        if not pairs:
            return {"learned": False, "note": "insufficient_pairs", "stats": st}

        # 训练前损失（当前参数下的平均 hinge loss）
        loss_before = sum(self.backend.pair_loss(p, n) for p, n, _, _ in pairs) / len(pairs)
        losses = []
        for pos_text, neg_text, wp, wn in pairs:
            losses.append(self.backend.train_pair(pos_text, neg_text, wp, wn))
        loss_after = sum(self.backend.pair_loss(p, n) for p, n, _, _ in pairs) / len(pairs)

        self.buffer.since_learn = 0

        # 落盘：适配器权重（E.2）+ 经验池
        save_note = "not_saved"
        param_count = self.backend.param_count()
        if self.store is not None:
            try:
                saved = self.store.save(
                    self.backend.export_weights(),
                    meta={"train_steps": self.backend.train_steps,
                          "sample_count": st["total"],
                          "avg_loss": loss_after,
                          "adapter_kind": "preference_bigram"},
                    base_sha=None)
                save_note = saved.get("note", "save_failed")
            except Exception as e:
                save_note = "save_failed: {0}".format(type(e).__name__)
        self.buffer.save()

        # P1-5: 偏好训练成功后，尝试同步 ENN 基座（可选节流）
        enn_sync_result = self._try_sync_enn()

        return {
            "learned": True, "note": "learned",
            "pairs": len(pairs), "steps": len(pairs),
            "loss_before": round(loss_before, 4),
            "loss_after": round(loss_after, 4),
            "train_steps_total": self.backend.train_steps,
            "param_count": param_count,
            "save_note": save_note,
            "stats": st,
            **(enn_sync_result if enn_sync_result else {}),
        }

    # ------------------------------------------------------------
    # P1-5: ENN 基座训练桥接
    # ------------------------------------------------------------

    def attach_enn_manager(self, enn_manager: Any) -> Dict[str, Any]:
        """
        可选挂载 ENNManager——之后每次偏好训练成功后会尝试同步 ENN 基座。

        Returns:
            {"ok": bool, "note": str, "throttle_ready": bool}
        """
        if enn_manager is None:
            self._enn_manager = None
            self._throttle_trainer = None
            self._enn_bridge_note = "no_enn_attached"
            return {"ok": False, "note": self._enn_bridge_note}

        self._enn_manager = enn_manager

        try:
            from elr_sellm.core_dev.throttle_trainer import ThrottleTrainer
            self._throttle_trainer = ThrottleTrainer(
                enn_manager=enn_manager,
                throttle_batch=self._enn_sync_batch,
            )
            self._enn_bridge_note = "attached_with_throttle"
            return {"ok": True, "note": self._enn_bridge_note,
                    "throttle_ready": True}
        except (ImportError, OSError) as e:
            self._throttle_trainer = None
            self._enn_bridge_note = "attached_no_throttle: {0}".format(type(e).__name__)
            return {"ok": False, "note": self._enn_bridge_note,
                    "throttle_ready": False}

    def _try_sync_enn(self) -> Optional[Dict[str, Any]]:
        """
        从经验池提取正样本 → 构成 ENN T7_end_to_end 训练样本 → 委托 ThrottleTrainer。
        未挂 ENN 时返回 None（保持偏好训练独立闭环，零侵入）。
        """
        if self._enn_manager is None or self._throttle_trainer is None:
            return None

        try:
            # 从经验池取正样本（label=1）构造 T7 样本
            positives = [r for r in self.buffer.records if r["label"] > 0]
            if not positives:
                return {"enn_sync": {"ok": False, "note": "no_positive",
                                     "accumulated": self._enn_sync_count}}

            # 简单域推断（经验池没 domain 字段，用关键词匹配兜底）
            domain_hints = {
                "math": ["+", "-", "*", "/", "=", "方程", "函数", "求", "计算", "公式"],
                "physics": ["力", "速度", "能量", "质量", "光", "物理", "波"],
                "economy": ["市场", "价格", "需求", "供给", "经济", "贸易"],
                "logic": ["因为", "所以", "如果", "则", "逻辑", "推理", "证明"],
                "social": ["社会", "文化", "群体", "个人", "关系"],
            }

            def infer_domain(text: str) -> str:
                hits = [(d, sum(1 for kw in kws if kw in text))
                        for d, kws in domain_hints.items()]
                hits.sort(key=lambda x: -x[1])
                return hits[0][0] if hits and hits[0][1] > 0 else "logic"

            # 入队 ENN 样本（取最新 MAX_QUEUE 条正样本，避免爆炸）
            enqueued = 0
            for rec in positives[-100:]:
                sample = {
                    "task": "T7_end_to_end",
                    "input": rec["query"],
                    "target": rec["response"],
                    "domain": infer_domain(rec["query"] + " " + rec["response"]),
                    "confidence": min(1.0, 0.5 + 0.1 * rec.get("weight", 1.0)),
                }
                self._throttle_trainer.queue_sample(sample)
                enqueued += 1
                self._enn_sync_count += 1

            # 触发节流训练（到阈值才真训，否则只累计）
            train_res = self._throttle_trainer.maybe_train()
            return {"enn_sync": {
                "ok": train_res.get("trained", False),
                "note": train_res.get("note"),
                "enqueued": enqueued,
                "accumulated": self._enn_sync_count,
                "throttle_stats": self._throttle_trainer.stats(),
            }}
        except Exception as e:
            return {"enn_sync": {"ok": False, "note": "sync_failed: {0}: {1}".format(
                type(e).__name__, e)}}

    # ---------- 3. 一站式：记录 + 训练（右脑 S5 调用） ----------

    def observe_and_maybe_learn(self, query: str, response: str,
                                complexity: float = 1.0,
                                evolution_report: Optional[Dict] = None,
                                coherence_evolution: Optional[Dict] = None,
                                coherence_check: Optional[Dict] = None,
                                user_feedback: Optional[str] = None,
                                query_id: Optional[str] = None) -> Dict[str, Any]:
        rec = self.record_experience(
            query, response,
            evolution_report=evolution_report,
            coherence_evolution=coherence_evolution,
            coherence_check=coherence_check,
            user_feedback=user_feedback,
            query_id=query_id)
        # E.4 符号→神经：规则固化/归档后回溯调整关联经验权重（在训练前生效）
        lifecycle_weights = None
        if evolution_report:
            try:
                lifecycle_weights = self.apply_lifecycle_weights(evolution_report)
            except Exception:
                lifecycle_weights = None
        learn = None
        if rec["recorded"]:
            learn = self.maybe_learn(complexity=complexity)
        return {"record": rec, "learn": learn,
                "lifecycle_weights": lifecycle_weights,
                "summary": self.get_summary()}

    # ---------- 4. 推理侧：偏好分（E.4 响应排序/引导使用） ----------

    def score(self, text: str) -> Optional[float]:
        if self.backend is None:
            return None
        return self.backend.score(text)

    def get_summary(self) -> Dict[str, Any]:
        st = self.buffer.stats()
        return {
            "backend": "preference_bigram" if self.backend is not None else "unavailable",
            "param_count": self.backend.param_count() if self.backend is not None else 0,
            "train_steps": self.backend.train_steps if self.backend is not None else 0,
            "experience_total": st["total"],
            "experience_positive": st["positive"],
            "experience_negative": st["negative"],
            "since_learn": st["since_learn"],
            "adapter_load_note": getattr(self, "_loaded_adapter_note", "unknown"),
        }


# ============================================================
# 自测入口
# ============================================================

if __name__ == "__main__":
    import sys as _sys
    import tempfile as _tf
    _proj_root = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))
    if _proj_root not in _sys.path:
        _sys.path.insert(0, _proj_root)

    _tmp = _tf.mkdtemp(prefix="e3_selftest_")
    _store = NeuralStore(path=os.path.join(_tmp, "adapter.json")) if NeuralStore else None
    _buf = ExperienceBuffer(path=os.path.join(_tmp, "experience.json"))
    mgr = NeuralGrowthManager(store=_store, buffer=_buf)
    print("summary:", mgr.get_summary())
    # 构造可分正负样本验证学习闭环
    pos_tpl = "共识验证通过 规则印证成功 结论自洽连贯 很好"
    neg_tpl = "矛盾冲突 严重不一致 逻辑断裂 错误"
    for i in range(6):
        mgr.record_experience("问题{0}".format(i), pos_tpl + str(i),
                              evolution_report={"verdicts": {"promoted": 1},
                                                "lifecycle": {"promoted": 1}},
                              query_id="t{0}".format(i))
        mgr.record_experience("问题{0}".format(i), neg_tpl + str(i),
                              coherence_check={"severity_max": "CRITICAL"},
                              query_id="t{0}".format(i))
    r = mgr.maybe_learn(complexity=0.9)
    print("learn:", r)
    print("score(pos):", round(mgr.score(pos_tpl), 3),
          "| score(neg):", round(mgr.score(neg_tpl), 3))
