# -*- coding: utf-8 -*-
"""
ELR-SELLM 右脑深度推理架构 · 断奶推理强度调节器（Weaning Governor）

职责（架构报告 §5.1 方向 A）：
  读取左脑 WeaningMonitor 的断奶阶段，调节右脑深度推理的「内源引擎 vs 外部 LLM」
  强度配比，使右脑推理行为随硅基伙伴成长而渐进断奶：

    full_external（覆盖率低）：外部为主——内源引擎维持高复杂度闸（0.7），LLM 回退放开；
    hybrid（混合期）         ：内源优先、外部补充——维持现状（引擎闸 0.7，LLM 回退放开）；
    pure_internal（断奶后）  ：内源优先——降低内源引擎触发闸（0.5，更多走内源），
                               且禁止 LLM 回退（外部完全退出）。

设计要点：
  - 纯策略组件（非五引擎槽位）：输入断奶阶段 + 复杂度，输出推理强度决策；
    不直接调引擎、不持有 LLM，便于单测与复用；
  - 纯标准库 + 鸭子类型：monitor 只需提供 get_stage()；缺失/异常回退默认阶段
    （hybrid，保持右脑现有行为，零回归）；
  - 三档策略集中在 _POLICY 表，阈值可调；
  - 任何方法不抛异常出边界。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-06
"""

from __future__ import annotations

from typing import Any, Dict, Optional

# 哨兵：区分「未传参」与「显式 None（测降级路径）」
_AUTO = object()

STAGE_FULL_EXTERNAL = "full_external"
STAGE_HYBRID = "hybrid"
STAGE_PURE_INTERNAL = "pure_internal"
VALID_STAGES = (STAGE_FULL_EXTERNAL, STAGE_HYBRID, STAGE_PURE_INTERNAL)

# 现状内源引擎触发闸（S4 既有硬编码 complexity >= 0.7）
DEFAULT_ENGINE_GATE = 0.7
# 断奶后内源优先：降低触发闸，让中复杂度问题也走内源引擎
PURE_INTERNAL_ENGINE_GATE = 0.5

# 三档策略表
#   engine_gate   : 内源引擎（因果/仿真/抽取深度链）触发的复杂度阈值
#   llm_fallback  : 是否允许 ToT 外壳在引擎无果时回退外部 LLM
#   internal_first: 是否内源优先（pure_internal 为 True）
_POLICY: Dict[str, Dict[str, Any]] = {
    STAGE_FULL_EXTERNAL: {
        "engine_gate": DEFAULT_ENGINE_GATE, "llm_fallback": True,
        "internal_first": False, "label": "外部依赖期",
    },
    STAGE_HYBRID: {
        "engine_gate": DEFAULT_ENGINE_GATE, "llm_fallback": True,
        "internal_first": False, "label": "混合过渡期",
    },
    STAGE_PURE_INTERNAL: {
        "engine_gate": PURE_INTERNAL_ENGINE_GATE, "llm_fallback": False,
        "internal_first": True, "label": "纯内源断奶期",
    },
}

# monitor 缺失/异常时的兜底阶段（hybrid：引擎闸 0.7 + LLM 放开 = 右脑现状）
DEFAULT_FALLBACK_STAGE = STAGE_HYBRID


class WeaningGovernor:
    """
    断奶推理强度调节器。

    用法：
        gov = WeaningGovernor(monitor=left_engine.weaning_monitor)
        stage = gov.get_stage()
        if gov.should_run_internal_engines(complexity):   # S4 内源引擎闸
            ...
        if gov.allow_llm_fallback():                      # S4 LLM 回退闸
            ...  # pure_internal 时为 False，外部退出
        pol = gov.policy(complexity)                      # 一站式决策
    """

    def __init__(self, monitor: Any = _AUTO,
                 fallback_stage: str = DEFAULT_FALLBACK_STAGE) -> None:
        self._monitor = None if monitor is _AUTO else monitor
        self.fallback_stage = fallback_stage if fallback_stage in VALID_STAGES \
            else STAGE_HYBRID
        self.last_note: str = "not_run"

    # ------------------------------------------------------------
    # monitor 注入
    # ------------------------------------------------------------

    def attach_monitor(self, monitor: Any) -> None:
        """显式注入/更换/清除（传 None）断奶监视器"""
        self._monitor = monitor

    @staticmethod
    def _normalize_stage(stage: Any) -> str:
        s = str(stage or "").strip()
        return s if s in _POLICY else DEFAULT_FALLBACK_STAGE

    def get_stage(self) -> str:
        """
        获取当前断奶阶段。monitor 缺失/无 get_stage/异常 → 兜底阶段
        （hybrid，保持右脑现状）。
        """
        m = self._monitor
        if m is None:
            self.last_note = "no_monitor"
            return self.fallback_stage
        getter = getattr(m, "get_stage", None)
        if not callable(getter):
            self.last_note = "monitor_no_get_stage"
            return self.fallback_stage
        try:
            stage = getter()
        except Exception:
            self.last_note = "get_stage_failed"
            return self.fallback_stage
        norm = self._normalize_stage(stage)
        self.last_note = "ok" if norm == str(stage) else "stage_normalized"
        return norm

    # ------------------------------------------------------------
    # 策略查询
    # ------------------------------------------------------------

    def _policy_for(self, stage: Optional[str] = None) -> Dict[str, Any]:
        s = self.get_stage() if stage is None else self._normalize_stage(stage)
        return dict(_POLICY[s])

    def engine_complexity_gate(self, stage: Optional[str] = None) -> float:
        """内源深度引擎触发的复杂度阈值"""
        return float(self._policy_for(stage)["engine_gate"])

    def should_run_internal_engines(self, complexity: float,
                                    stage: Optional[str] = None) -> bool:
        """
        S4 内源引擎（因果/仿真深度链）是否应运行。
        pure_internal 阶段降阈到 0.5（内源优先），其余维持 0.7。
        """
        try:
            c = float(complexity)
        except (TypeError, ValueError):
            c = 0.0
        return c >= self.engine_complexity_gate(stage)

    def allow_llm_fallback(self, stage: Optional[str] = None) -> bool:
        """
        是否允许 ToT 外壳在引擎无果时回退外部 LLM。
        pure_internal（断奶）→ False，外部完全退出；其余 True。
        """
        return bool(self._policy_for(stage)["llm_fallback"])

    def internal_first(self, stage: Optional[str] = None) -> bool:
        """是否内源优先（pure_internal 为 True）"""
        return bool(self._policy_for(stage)["internal_first"])

    def policy(self, complexity: float, stage: Optional[str] = None) -> Dict[str, Any]:
        """
        一站式推理强度决策（供右脑 S4 单次取用）。

        Returns:
            {"stage", "stage_label", "complexity", "engine_gate",
             "run_internal_engines": bool, "allow_llm_fallback": bool,
             "internal_first": bool, "note": str}
        """
        s = self.get_stage() if stage is None else self._normalize_stage(stage)
        pol = _POLICY[s]
        try:
            c = float(complexity)
        except (TypeError, ValueError):
            c = 0.0
        return {
            "stage": s,
            "stage_label": pol["label"],
            "complexity": round(c, 4),
            "engine_gate": pol["engine_gate"],
            "run_internal_engines": c >= pol["engine_gate"],
            "allow_llm_fallback": bool(pol["llm_fallback"]),
            "internal_first": bool(pol["internal_first"]),
            "note": self.last_note,
        }

    def get_summary(self) -> Dict[str, Any]:
        return {
            "stage": self.get_stage(),
            "monitor_attached": self._monitor is not None,
            "fallback_stage": self.fallback_stage,
            "last_note": self.last_note,
        }


# ============================================================
# 自测段
# ============================================================
if __name__ == "__main__":
    import os
    import sys

    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))))

    class _Mon:
        def __init__(self, s):
            self._s = s

        def get_stage(self):
            return self._s

    # 三档策略
    g_ext = WeaningGovernor(_Mon("full_external"))
    assert g_ext.should_run_internal_engines(0.6) is False, "外部期 0.6<0.7 不跑内源"
    assert g_ext.should_run_internal_engines(0.8) is True
    assert g_ext.allow_llm_fallback() is True, "外部期 LLM 放开"

    g_pure = WeaningGovernor(_Mon("pure_internal"))
    assert g_pure.should_run_internal_engines(0.6) is True, "断奶期 0.6>=0.5 跑内源"
    assert g_pure.should_run_internal_engines(0.4) is False
    assert g_pure.allow_llm_fallback() is False, "断奶期禁止 LLM 回退"
    assert g_pure.internal_first() is True

    g_hyb = WeaningGovernor(_Mon("hybrid"))
    assert g_hyb.engine_complexity_gate() == 0.7 and g_hyb.allow_llm_fallback() is True

    # 降级：无 monitor → hybrid 兜底（现状）
    g_none = WeaningGovernor(None)
    assert g_none.get_stage() == "hybrid" and g_none.allow_llm_fallback() is True
    # 非法阶段归一化
    assert WeaningGovernor(_Mon("unknown_stage")).get_stage() == "hybrid"
    print("自测通过：断奶推理强度调节器 三档闸门/降级/归一化 正常")
