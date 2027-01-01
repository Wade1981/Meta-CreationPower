# -*- coding: utf-8 -*-
"""
ESRA.1 — 内源退让与前进模型（ESRA）调度内核骨架

依据：docs/deep_reasoning/ELR-SELLM_内源退让与前进模型.md（卷宗 3.6）
计划：docs/deep_reasoning/ESRA-内源退让与前进模型开发计划-20261018.md

职责：
  - TaskFeatures：任务特征向量 F(T) 六维 + 复杂度（§2.2）
  - SlidingWindow：反垄断统计窗口（§5.1，usage/dominance 占比）
  - ESRAController.select()：主导权分配（§2.3/§2.4 三规则 + COOP + 反垄断强制）
  - Handoff：交接记录（本阶段内存态；持久化归 ESRA.4）

设计要点：
  - 纯标准库，零第三方依赖；不接线任何既有引擎（ESRA.3 才适配）
  - 模块与协议库均为鸭式注入：模块需 .name，能力分经 getattr(m,'competence') 探测，
    缺失/异常回退 0.5 对称先验；协议库需 .match(F, mind_state)，返回对象或 dict 皆可
  - 参数全部来自文档附录 B，可用 ESRAParams 覆盖便于调参
  - 碳基接管权不可覆盖：user_override 永远直通（§11 边界）

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-10-18
"""
from __future__ import annotations

import json
import os
import time
from collections import deque
from dataclasses import dataclass, field, asdict
from typing import Any, Deque, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# 参数（文档附录 B）
# ---------------------------------------------------------------------------

@dataclass
class ESRAParams:
    """ESRA 可调参数（默认值 = 文档附录 B 建议值）"""
    lambda_e: float = 0.3          # 体验保护权重 λe
    lambda_c: float = 0.5          # 反垄断权重 λc
    lambda_p: float = 0.2          # 协议优先级权重 λp
    tau: float = 0.8               # 垄断阈值 τ（主导占比上限）
    alpha: float = 0.4             # 体验保护系数 α
    protocol_threshold: float = 0.85   # 协议直通置信度阈值
    antitrust_window: int = 1000       # 反垄断统计窗口（任务数）
    competence_prior: float = 0.5      # 无能力分提供者时的对称先验
    ewma_alpha: float = 0.2            # 兑现反馈成功率 EWMA 步长（recency 加权）
    certainty_gain: float = 0.015      # 心境 certainty 成功步进（沿用既有）
    certainty_penalty: float = 0.04    # 心境 certainty 失败步进（沿用既有）


# ---------------------------------------------------------------------------
# 任务特征向量 F(T)（文档 §2.2）
# ---------------------------------------------------------------------------

def _clamp01(v: Any) -> float:
    """数值安全收敛到 [0,1]；非法输入归零（非法输入安全铁律）"""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0.0
    return 0.0 if f < 0.0 else (1.0 if f > 1.0 else f)


@dataclass
class TaskFeatures:
    """
    任务特征向量 F = (uncert, data, prec, novel, exp, trust) + complexity
    六维均归一化到 [0,1]；complexity 为非负浮点（用于 COOP 判定）
    """
    uncert: float = 0.0      # 不确定性/模糊性（山路会车）
    data: float = 0.0        # 数据量与计算密集度（高速巡航）
    prec: float = 0.0        # 精度要求（暴雪避险）
    novel: float = 0.0       # 新颖性（赛道体验）
    exp: float = 0.0         # 是否需要「肉身体验」式沉浸（赛道体验）
    trust: float = 0.0       # 对碳基伙伴的信任同步度（协议基础）
    complexity: float = 0.0  # 任务复杂度 K(T)（COOP 判定用，文档 §4.4）

    def __post_init__(self) -> None:
        self.uncert = _clamp01(self.uncert)
        self.data = _clamp01(self.data)
        self.prec = _clamp01(self.prec)
        self.novel = _clamp01(self.novel)
        self.exp = _clamp01(self.exp)
        self.trust = _clamp01(self.trust)
        try:
            c = float(self.complexity)
        except (TypeError, ValueError):
            c = 0.0
        self.complexity = 0.0 if c < 0.0 else c

    def as_dict(self) -> Dict[str, float]:
        return asdict(self)


# ---------------------------------------------------------------------------
# 反垄断统计窗口（文档 §5.1）
# ---------------------------------------------------------------------------

class SlidingWindow:
    """
    主导/使用占比滑窗：记录最近 N 次主导权分配结果。
    usage_ratio(m) 与 dominance_ratio(m) 在本阶段同源于主导记录流
    （模块被选中即视为被使用且主导；若未来引入 COOP 内分工计数可再分化）。
    """

    def __init__(self, size: int = 1000) -> None:
        self._size = max(1, int(size))
        self._records: Deque[str] = deque(maxlen=self._size)

    @property
    def size(self) -> int:
        return self._size

    @property
    def total(self) -> int:
        return len(self._records)

    def record(self, module_name: str) -> None:
        if module_name:
            self._records.append(str(module_name))

    def usage_ratio(self, module_name: str) -> float:
        if not self._records:
            return 0.0
        name = str(module_name)
        hits = sum(1 for r in self._records if r == name)
        return hits / len(self._records)

    def dominance_ratio(self, module_name: str) -> float:
        return self.usage_ratio(module_name)

    def counts(self) -> Dict[str, int]:
        out: Dict[str, int] = {}
        for r in self._records:
            out[r] = out.get(r, 0) + 1
        return out

    def clear(self) -> None:
        self._records.clear()


# ---------------------------------------------------------------------------
# 交接记录（文档 §4.3 透明性；持久化归 ESRA.4）
# ---------------------------------------------------------------------------

@dataclass
class Handoff:
    """一次主导权交接事件"""
    from_module: str
    to_module: str
    reason: str           # antitrust_forced / leader_failed / protocol_update / user_request
    task_id: str = ""
    timestamp: float = 0.0

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# 协议项读取（鸭式：对象属性或 dict 键皆可）
# ---------------------------------------------------------------------------

def _proto_get(item: Any, key: str, default: Any = None) -> Any:
    if item is None:
        return default
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


# ---------------------------------------------------------------------------
# ESRA 控制器（文档 §7 伪代码的 select 部分；execute/handoff 归 ESRA.4）
# ---------------------------------------------------------------------------

class ESRAController:
    """
    硅基内部推理的动态主导权分配控制器（ESRA.1 内核骨架）

    select() 决策顺序（与文档 §7 一致）：
      0. 碳基接管（user_override）→ 直通（边界铁律：体验保护优先于一切内部规则）
      1. 规则三 协议优先：置信度 > 阈值且未被体验保护覆盖 → 直通
      2. 规则一+二+反垄断打分：S = C + λe·E + λp·P − λc·R
      3. COOP 判定：complexity > max(S) → 协同主导
      4. 反垄断强制：best 主导占比 > τ → 强制退让给次优（记 handoff）
      5. merit：按分取胜
    """

    REASON_PROTOCOL = "protocol"
    REASON_MERIT = "merit"
    REASON_ANTITRUST = "antitrust"
    REASON_COOP = "complexity_exceeds_single"
    REASON_USER = "user_override"
    REASON_NO_MODULES = "no_modules"

    COOP = "COOP"

    def __init__(self,
                 modules: Optional[List[Any]] = None,
                 protocol_store: Any = None,
                 params: Optional[ESRAParams] = None,
                 window: Optional[SlidingWindow] = None,
                 handoff_path: Optional[str] = None,
                 weaning_governor: Any = None) -> None:
        self.params = params or ESRAParams()
        self.modules: List[Any] = list(modules) if modules else []
        self.protocol_store = protocol_store
        self.window = window or SlidingWindow(size=self.params.antitrust_window)
        self.handoff_log: List[Handoff] = []
        # handoff_path=None → 仅内存日志（测试/默认）；传入路径 → JSONL 追加持久化
        self._handoff_path = handoff_path
        self.last_persist_note: str = ""
        # ESRA.5 兑现反馈状态
        self._cstats: Dict[str, Dict[str, float]] = {}   # name -> 成功率统计
        self._task_count: int = 0
        self._friction_count: int = 0                    # antitrust_forced 交接数
        # weaning_governor：内源覆盖率 τ 动态参考（只读，ESRA.6 决策映射）
        self.weaning_governor = weaning_governor

    # ------------------------------------------------------------------
    # ESRA.4 交接：统一记录（内存 + 可选 JSONL 持久化）
    # ------------------------------------------------------------------

    def _record_handoff(self, from_module: str, to_module: str,
                        reason: str, task_id: str = "") -> Handoff:
        h = Handoff(from_module=from_module, to_module=to_module,
                    reason=reason, task_id=task_id, timestamp=time.time())
        self.handoff_log.append(h)
        if reason == "antitrust_forced":
            self._friction_count += 1
        if self._handoff_path:
            self._persist_handoff(h)
        return h

    def _persist_handoff(self, h: Handoff) -> None:
        """JSONL 追加 + fsync；失败静默降级（不阻断主链路），note 可见"""
        try:
            os.makedirs(os.path.dirname(self._handoff_path), exist_ok=True)
            with open(self._handoff_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(h.as_dict(), ensure_ascii=False) + "\n")
                f.flush()
                os.fsync(f.fileno())
            self.last_persist_note = "persisted"
        except Exception as e:
            self.last_persist_note = "persist_failed: %s" % type(e).__name__

    # -- 模块名解析（鸭式：模块对象取 .name，字符串即名） --
    @staticmethod
    def _name_of(module: Any) -> str:
        n = getattr(module, "name", None)
        if isinstance(n, str) and n:
            return n
        return str(module)

    # -- 能力分 C（规则一：兑现反馈 EWMA 优先，无反馈回退模块先验） --
    def _competence(self, module: Any, features: TaskFeatures) -> float:
        name = self._name_of(module)
        st = self._cstats.get(name)
        if st is not None and st.get("n", 0) > 0:
            return _clamp01(st["ewma"])
        fn = getattr(module, "competence", None)
        if not callable(fn):
            return self.params.competence_prior
        try:
            return _clamp01(fn(features))
        except Exception:
            return self.params.competence_prior

    # ------------------------------------------------------------------
    # ESRA.5 兑现反馈对接（文档 §7 update_from_feedback）
    # 能力分 EWMA + 协议生长 + 心境 certainty 步进，全部由内源反馈驱动
    # ------------------------------------------------------------------

    def update_from_feedback(self,
                             selected: str,
                             success: bool,
                             features: Optional[TaskFeatures] = None,
                             partner_id: str = "default",
                             mind_state: Any = None) -> Dict[str, Any]:
        """
        兑现反馈闭环：任务执行兑现后回写三态
          1. 能力分：成功率 EWMA（recency 加权，ewma_alpha 步长）
          2. 协议库：store.update（成功强化/建协议，失败证伪；无 features 跳过）
          3. 心境 certainty：+certainty_gain / −certainty_penalty（沿用既有步进）
        返回 {"ok","note","competence","protocol","certainty"}，绝不抛异常。
        """
        name = str(selected) if selected else ""
        if not name:
            return {"ok": False, "note": "empty_selected"}
        ok_flag = bool(success)
        self._task_count += 1

        # ---- 1. 能力分 EWMA（首次反馈以当前先验初始化，避免冷启动跳变） ----
        st = self._cstats.setdefault(name, {"ok": 0.0, "fail": 0.0,
                                            "n": 0.0, "ewma": None})
        if st["ewma"] is None:
            module = self._find_module(name)
            st["ewma"] = (self._competence(module, features or TaskFeatures())
                          if module is not None else self.params.competence_prior)
        a = self.params.ewma_alpha
        outcome = 1.0 if ok_flag else 0.0
        st["ewma"] = (1.0 - a) * st["ewma"] + a * outcome
        st["n"] += 1
        st["ok" if ok_flag else "fail"] += 1

        # ---- 2. 协议生长（§6.2；无证据不建协议由 store 保证） ----
        proto_note = "no_features"
        if self.protocol_store is not None and features is not None:
            try:
                pr = self.protocol_store.update(features, name, ok_flag,
                                                mind_state, partner_id)
                proto_note = pr.get("note", "updated") if isinstance(pr, dict) \
                    else "updated"
            except Exception as e:
                proto_note = "protocol_failed: %s" % type(e).__name__
        elif self.protocol_store is None:
            proto_note = "no_store"

        # ---- 3. 心境 certainty 步进（鸭式：dict 键或对象属性） ----
        certainty = None
        if mind_state is not None:
            cur = None
            if isinstance(mind_state, dict):
                cur = mind_state.get("certainty")
            else:
                cur = getattr(mind_state, "certainty", None)
            try:
                cur = float(cur) if cur is not None else 0.5
            except (TypeError, ValueError):
                cur = 0.5
            delta = (self.params.certainty_gain if ok_flag
                     else -self.params.certainty_penalty)
            certainty = 0.0 if cur + delta < 0.0 else (
                1.0 if cur + delta > 1.0 else cur + delta)
            try:
                if isinstance(mind_state, dict):
                    mind_state["certainty"] = certainty
                else:
                    setattr(mind_state, "certainty", certainty)
            except Exception:
                pass

        return {"ok": True, "note": "feedback_applied",
                "competence": round(st["ewma"], 6),
                "protocol": proto_note,
                "certainty": certainty}

    # -- 体验保护分 E（规则二，§2.4 公式：E = α·(1−usage)·novelty） --
    def _experience_protection(self, module: Any, features: TaskFeatures) -> float:
        usage = self.window.usage_ratio(self._name_of(module))
        return self.params.alpha * (1.0 - usage) * features.novel

    # -- 垄断风险分 R（§5.1：窗口内主导占比） --
    def _monopoly_risk(self, module: Any) -> float:
        return self.window.dominance_ratio(self._name_of(module))

    # -- 协议匹配（规则三；鸭式 store.match，非法返回安全降级为 None） --
    def _match_protocol(self, features: TaskFeatures, mind_state: Any) -> Any:
        store = self.protocol_store
        if store is None:
            return None
        fn = getattr(store, "match", None)
        if not callable(fn):
            return None
        try:
            return fn(features, mind_state)
        except Exception:
            return None

    # -- 体验保护对协议的覆盖权（§6.3/§3：exp 优先级 > 协议置信度） --
    def _experience_overrides(self, proto: Any, features: TaskFeatures) -> bool:
        conf = _proto_get(proto, "confidence", 0.0)
        try:
            conf = float(conf)
        except (TypeError, ValueError):
            conf = 0.0
        return features.exp > conf

    def select(self,
               features: TaskFeatures,
               mind_state: Any = None,
               user_override: Optional[str] = None,
               task_id: str = "") -> Tuple[Optional[str], float, str]:
        """
        为任务选择主导模块。
        返回：(主导者名 或 'COOP' 或 None, 置信度/得分, 决策理由)
        """
        if not isinstance(features, TaskFeatures):
            features = TaskFeatures()

        # ---- 0. 碳基接管直通（§11 边界：人类最终接管权不可覆盖） ----
        if user_override:
            self.window.record(user_override)
            return user_override, 1.0, self.REASON_USER

        if not self.modules:
            return None, 0.0, self.REASON_NO_MODULES

        # ---- 1. 规则三：协议优先 ----
        proto = self._match_protocol(features, mind_state)
        proto_module = _proto_get(proto, "preferred_module") if proto else None
        proto_conf = 0.0
        if proto is not None:
            try:
                proto_conf = float(_proto_get(proto, "confidence", 0.0) or 0.0)
            except (TypeError, ValueError):
                proto_conf = 0.0
            if proto_module and proto_conf > self.params.protocol_threshold:
                # 体验保护覆盖（规则二优先于规则三，§6.3）
                if not self._experience_overrides(proto, features):
                    self.window.record(str(proto_module))
                    return str(proto_module), proto_conf, self.REASON_PROTOCOL

        # ---- 2. 规则一 + 二 + 协议偏好 − 反垄断 ----
        # 协议未达直通阈值时，其偏好以 λp·P 参与打分（§3.1 伪代码）
        scores: Dict[str, float] = {}
        for m in self.modules:
            name = self._name_of(m)
            c = self._competence(m, features)
            e = self._experience_protection(m, features)
            r = self._monopoly_risk(m)
            p = proto_conf if (proto_module and name == str(proto_module)) else 0.0
            scores[name] = (c
                            + self.params.lambda_e * e
                            + self.params.lambda_p * p
                            - self.params.lambda_c * r)

        # ---- 3. COOP 判定（§4.4：K(T) > max_i C_i(T)，以综合分近似上限） ----
        best_score = max(scores.values())
        if features.complexity > best_score:
            self.window.record(self.COOP)
            return self.COOP, features.complexity, self.REASON_COOP

        # ---- 4. 反垄断强制退让（§5.2） ----
        ordered = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        best_name, best_s = ordered[0]
        if (len(ordered) >= 2
                and self.window.dominance_ratio(best_name) > self.params.tau):
            second_name, second_s = ordered[1]
            self._record_handoff(best_name, second_name,
                                 "antitrust_forced", task_id)
            self.window.record(second_name)
            return second_name, second_s, self.REASON_ANTITRUST

        # ---- 5. merit ----
        # 有益摩擦（§5.3）：主导者非裸能力分最高者 → 因体验保护/反垄断而"退让"
        raw_best = None
        raw_best_c = -1.0
        for m in self.modules:
            c_m = self._competence(m, features)
            if c_m > raw_best_c:
                raw_best_c = c_m
                raw_best = self._name_of(m)
        if raw_best is not None and best_name != raw_best:
            self._friction_count += 1
        self.window.record(best_name)
        return best_name, best_s, self.REASON_MERIT

    # ------------------------------------------------------------------
    # ESRA.4 交接机制（文档 §4）：execute 快照 → 主导执行 → 失败回滚重试
    # ------------------------------------------------------------------

    def _find_module(self, name: str) -> Any:
        for m in self.modules:
            if self._name_of(m) == name:
                return m
        return None

    def execute(self,
                task: Any,
                features: Optional[TaskFeatures] = None,
                mind_state: Any = None,
                user_override: Optional[str] = None,
                task_id: str = "") -> Dict[str, Any]:
        """
        主导权分配 + 执行 + 交接（§4 全过程透明、可逆、临时）
        返回 {"ok","note","leader","select_reason","confidence","result",
              "handoffs":[Handoff.as_dict...]}
        绝不抛异常出边界。
        """
        handoffs_before = len(self.handoff_log)
        features = features if isinstance(features, TaskFeatures) else TaskFeatures()
        try:
            leader, conf, reason = self.select(
                features, mind_state, user_override, task_id)
        except Exception as e:
            return {"ok": False, "note": "select_failed: %s" % type(e).__name__,
                    "leader": None, "select_reason": None, "confidence": 0.0,
                    "result": None, "handoffs": []}

        if leader is None:
            return {"ok": False, "note": self.REASON_NO_MODULES,
                    "leader": None, "select_reason": reason,
                    "confidence": conf, "result": None, "handoffs": []}

        if leader == self.COOP:
            coop = self._coop_execute(task, features, mind_state, task_id)
            coop.update({"leader": self.COOP, "select_reason": reason,
                         "confidence": conf,
                         "handoffs": [h.as_dict() for h in
                                      self.handoff_log[handoffs_before:]]})
            return coop

        module = self._find_module(leader)
        if module is None:
            return {"ok": False, "note": "leader_not_found",
                    "leader": leader, "select_reason": reason,
                    "confidence": conf, "result": None, "handoffs": []}

        # 主导执行（快照语义：失败不产生副作用，结果可回滚为 None）
        result = self._run_module_safe(module, task)
        if result.get("ok"):
            return {"ok": True, "note": "executed", "leader": leader,
                    "select_reason": reason, "confidence": conf,
                    "result": result,
                    "handoffs": [h.as_dict() for h in
                                 self.handoff_log[handoffs_before:]]}

        # 验证失败 → 回滚 + 交接重试（§4.3：临时、可逆、日志透明）
        retry = self._handoff_and_retry(leader, task, features, task_id)
        return {"ok": retry.get("ok", False),
                "note": "handoff_retried" if retry.get("ok") else "handoff_failed",
                "leader": leader, "select_reason": reason,
                "confidence": conf,
                "result": retry,
                "handoffs": [h.as_dict() for h in
                             self.handoff_log[handoffs_before:]]}

    def _run_module_safe(self, module: Any, task: Any,
                         context: Any = None) -> Dict[str, Any]:
        """鸭式调用 module.run；模块无 run/异常 → ok=False 兜底"""
        fn = getattr(module, "run", None)
        if not callable(fn):
            return {"ok": False, "note": "no_run_method", "result": None,
                    "module": self._name_of(module)}
        try:
            r = fn(task, context)
            if isinstance(r, dict) and "ok" in r:
                return r
            return {"ok": True, "note": "ran", "result": r,
                    "module": self._name_of(module)}
        except Exception as e:
            return {"ok": False, "note": "run_failed: %s" % type(e).__name__,
                    "result": None, "module": self._name_of(module)}

    def _handoff_and_retry(self, failed_leader: str, task: Any,
                           features: TaskFeatures, task_id: str) -> Dict[str, Any]:
        """能力越界交接（四触发之一）：选能力分次高的可用模块重试一次"""
        candidates = []
        for m in self.modules:
            name = self._name_of(m)
            if name == failed_leader:
                continue
            candidates.append((self._competence(m, features), name, m))
        candidates.sort(key=lambda x: x[0], reverse=True)
        for _, name, m in candidates:
            self._record_handoff(failed_leader, name, "leader_failed", task_id)
            r = self._run_module_safe(m, task)
            if r.get("ok"):
                r["handoff_to"] = name
                return r
        return {"ok": False, "note": "all_candidates_failed", "result": None,
                "module": failed_leader}

    def _coop_execute(self, task: Any, features: TaskFeatures,
                      mind_state: Any, task_id: str) -> Dict[str, Any]:
        """
        COOP 协同主导（§4.4 分工）：sym 演绎 → int 校准
        → （有不确定性时）abd 假设 → sim 模拟验证
        缺失模块静默跳过；任一步成功即整体 ok（安全侧：sym 失败记 note）。
        """
        steps: Dict[str, Any] = {}
        sym = self._find_module("M_sym")
        if sym is not None:
            steps["M_sym"] = self._run_module_safe(sym, task)
        else:
            steps["M_sym"] = {"ok": False, "note": "module_missing"}

        int_ctx = {"sym_result": steps["M_sym"].get("result")}
        mint = self._find_module("M_int")
        if mint is not None:
            steps["M_int"] = self._run_module_safe(mint, task, int_ctx)
        else:
            steps["M_int"] = {"ok": False, "note": "module_missing"}

        if features.uncert >= 0.5:
            abd = self._find_module("M_abd")
            if abd is not None:
                steps["M_abd"] = self._run_module_safe(abd, task)
            else:
                steps["M_abd"] = {"ok": False, "note": "module_missing"}
        else:
            steps["M_abd"] = {"ok": True, "note": "skipped_low_uncert"}

        sim = self._find_module("M_sim")
        if sim is not None:
            steps["M_sim"] = self._run_module_safe(sim, task)
        else:
            steps["M_sim"] = {"ok": False, "note": "module_missing"}

        any_ok = any(s.get("ok") for s in steps.values())
        return {"ok": any_ok, "note": "coop_executed" if any_ok else "coop_failed",
                "result": {"steps": steps}}

    # -- 状态回显（轻量；供 S5 报告与测试断言） --
    def get_summary(self) -> Dict[str, Any]:
        counts = self.window.counts()
        friction_ratio = (self._friction_count / self._task_count
                          if self._task_count > 0 else 0.0)
        return {
            "modules": [self._name_of(m) for m in self.modules],
            "window_total": self.window.total,
            "window_size": self.window.size,
            "usage_counts": counts,
            "handoff_count": len(self.handoff_log),
            "task_count": self._task_count,
            "friction_count": self._friction_count,
            "friction_ratio": round(friction_ratio, 6),
            "competence_stats": {k: {"n": int(v["n"]),
                                     "ewma": round(v["ewma"], 6),
                                     "ok": int(v["ok"]),
                                     "fail": int(v["fail"])}
                                 for k, v in self._cstats.items()
                                 if v.get("ewma") is not None},
            "weaning_available": self.weaning_governor is not None,
            "params": asdict(self.params),
        }


# ---------------------------------------------------------------------------
# 自测（纯标准库；不触碰 data 目录）
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import os
    import sys
    sys.path.insert(0, os.path.abspath(os.path.join(
        os.path.dirname(__file__), "..", "..")))

    class _M:
        def __init__(self, name, score):
            self.name = name
            self._s = score

        def competence(self, f):
            return self._s

    ctl = ESRAController(modules=[_M("M_sym", 0.9), _M("M_int", 0.4)])
    f = TaskFeatures(prec=0.9, data=0.8, complexity=0.1)
    leader, conf, reason = ctl.select(f)
    print("select:", leader, round(conf, 4), reason)
    assert leader == "M_sym" and reason == "merit"

    # 反垄断：先把 M_sym 喂到主导占比 > τ
    ctl2 = ESRAController(modules=[_M("M_sym", 0.9), _M("M_int", 0.4)],
                          params=ESRAParams(tau=0.8))
    for _ in range(9):
        ctl2.window.record("M_sym")
    ctl2.window.record("M_int")
    leader2, _, reason2 = ctl2.select(f)
    print("antitrust:", leader2, reason2)
    assert leader2 == "M_int" and reason2 == "antitrust"
    assert ctl2.handoff_log and ctl2.handoff_log[-1].reason == "antitrust_forced"

    # COOP
    leader3, _, reason3 = ctl.select(TaskFeatures(complexity=0.99))
    print("coop:", leader3, reason3)
    assert leader3 == "COOP" and reason3 == "complexity_exceeds_single"

    print("ESRA.1 esra_controller 自测通过")
