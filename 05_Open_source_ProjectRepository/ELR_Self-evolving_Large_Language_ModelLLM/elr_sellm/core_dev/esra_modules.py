# -*- coding: utf-8 -*-
"""
ESRA.3 — 内源退让与前进模型（ESRA）模块适配层

依据：docs/deep_reasoning/ELR-SELLM_内源退让与前进模型.md（§3 模块库）
计划：docs/deep_reasoning/ESRA-内源退让与前进模型开发计划-20261018.md

职责：五个 ESRA 模块以鸭式接口包装既有 core_dev 组件：
  M_sym 符号推理 → deep_reasoning_causal_pipeline.CausalPipeline
  M_int 直觉经验 → interactive_learning.InteractiveLearner
  M_pat 模式匹配 → portable_summary.PortableSummaryGenerator
  M_abd 溯因假设 → deep_reasoning_rule_extraction.RuleExtractionPipeline
  M_sim 内源模拟 → deep_reasoning_simulation.InnerSimulationEngine

统一接口（供 ESRAController 鸭式调用）：
  name: str
  available: bool（惰性 import 探测；组件缺失 → False，静默降级）
  competence(F) -> float：可用返回静态先验（默认 0.5，可注入）；
                         不可用返回 0.0（ESRA.5 起由兑现反馈驱动更新）
  run(task, context=None) -> dict：{"ok", "note", "result"}，绝不抛异常

设计要点：
  - 惰性导入：模块顶层不 import 任何被包装组件；首次访问 backend 时才解析
  - _AUTO 哨兵区分「未传参（自动解析）」与「显式 None（强制无后端，测降级路径）」
  - backend 可为类（run 时惰性实例化）或已构造实例（测试注入），鸭子分发
  - 全部引擎缺失时五模块 competence 全 0，控制器仍可运行（兜底打分）

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-10-18
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

_AUTO = object()  # 哨兵：未显式传 backend


def _clamp01(v: Any) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0.0
    return 0.0 if f < 0.0 else (1.0 if f > 1.0 else f)


class BaseESRAModule:
    """ESRA 模块适配器基类（鸭式接口 + 惰性后端解析）"""

    name: str = "M_base"
    # ((包模块路径, 类名), ...) 依次尝试的导入候选
    _import_candidates: Tuple[Tuple[str, str], ...] = ()
    # run() 鸭子分发候选方法名（按序探测）
    _run_methods: Tuple[str, ...] = ()

    def __init__(self, backend: Any = _AUTO, prior: float = 0.5) -> None:
        self._backend = backend
        self.prior = _clamp01(prior)
        self._instance: Any = None
        self.last_note: str = ""

    # ------------------------------------------------------------------
    # 惰性后端解析
    # ------------------------------------------------------------------

    def _resolve_backend(self) -> Any:
        for mod_path, cls_name in self._import_candidates:
            try:
                mod = __import__(mod_path, fromlist=[cls_name])
                return getattr(mod, cls_name, None)
            except (ImportError, OSError):
                continue
            except Exception:
                continue
        return None

    @property
    def backend(self) -> Any:
        if self._backend is _AUTO:
            self._backend = self._resolve_backend()
        return self._backend

    @property
    def available(self) -> bool:
        return self.backend is not None

    # ------------------------------------------------------------------
    # 能力分（ESRA.3：静态先验；ESRA.5 反馈驱动）
    # ------------------------------------------------------------------

    def competence(self, features: Any = None) -> float:
        if not self.available:
            return 0.0
        return self.prior

    # ------------------------------------------------------------------
    # 执行（鸭子分发；绝不抛异常出边界）
    # ------------------------------------------------------------------

    def _get_instance(self) -> Tuple[Optional[Any], Optional[str]]:
        if self._instance is not None:
            return self._instance, None
        be = self.backend
        if be is None:
            return None, "module_unavailable"
        if isinstance(be, type):
            try:
                self._instance = be()
            except Exception as e:
                return None, "init_failed: %s" % type(e).__name__
        else:
            self._instance = be
        return self._instance, None

    def _call(self, instance: Any, task: Any, context: Any) -> Any:
        """默认分发：按 _run_methods 序探测，先尝试 (task) 再尝试 ()"""
        for meth in self._run_methods:
            fn = getattr(instance, meth, None)
            if not callable(fn):
                continue
            try:
                return fn(task)
            except TypeError:
                return fn()
        raise AttributeError("no_run_method")

    def run(self, task: Any, context: Any = None) -> Dict[str, Any]:
        instance, err = self._get_instance()
        if instance is None:
            self.last_note = err or "module_unavailable"
            return {"ok": False, "note": self.last_note, "result": None,
                    "module": self.name}
        try:
            result = self._call(instance, task, context)
            self.last_note = "ran"
            return {"ok": True, "note": "ran", "result": result,
                    "module": self.name}
        except Exception as e:
            self.last_note = "run_failed: %s" % type(e).__name__
            return {"ok": False, "note": self.last_note, "result": None,
                    "module": self.name}

    def get_status(self) -> Dict[str, Any]:
        return {"name": self.name, "available": self.available,
                "prior": self.prior, "last_note": self.last_note}


# ---------------------------------------------------------------------------
# 五个 ESRA 模块
# ---------------------------------------------------------------------------

class SymModule(BaseESRAModule):
    """M_sym 符号推理 → 因果管线（演绎/规则图谱）"""
    name = "M_sym"
    _import_candidates = (
        ("elr_sellm.core_dev.deep_reasoning_causal_pipeline", "CausalPipeline"),
    )
    _run_methods = ("run", "reason", "execute", "process", "analyze")


class IntModule(BaseESRAModule):
    """M_int 直觉/经验 → 交互学习器（ENN 经验权重）"""
    name = "M_int"
    _import_candidates = (
        ("elr_sellm.core_dev.interactive_learning", "InteractiveLearner"),
    )
    _run_methods = ("respond", "infer", "predict", "associate", "suggest")


class PatModule(BaseESRAModule):
    """M_pat 模式匹配 → 可携带摘要（案例库/跨会话模式）"""
    name = "M_pat"
    _import_candidates = (
        ("elr_sellm.core_dev.portable_summary", "PortableSummaryGenerator"),
    )
    _run_methods = ("match", "retrieve", "search", "find_similar", "generate")

    def _call(self, instance: Any, task: Any, context: Any) -> Any:
        # generate 为无参方法；其余候选按文本任务调用
        for meth in self._run_methods:
            fn = getattr(instance, meth, None)
            if not callable(fn):
                continue
            if meth == "generate":
                return fn()
            try:
                return fn(task)
            except TypeError:
                return fn()
        raise AttributeError("no_run_method")


class AbdModule(BaseESRAModule):
    """M_abd 溯因假设 → 规律抽取管线（B.3）"""
    name = "M_abd"
    _import_candidates = (
        ("elr_sellm.core_dev.deep_reasoning_rule_extraction",
         "RuleExtractionPipeline"),
    )
    _run_methods = ("extract", "extract_to_graph", "run")


class SimModule(BaseESRAModule):
    """M_sim 内源模拟 → 内源仿真引擎（B.2）"""
    name = "M_sim"
    _import_candidates = (
        ("elr_sellm.core_dev.deep_reasoning_simulation",
         "InnerSimulationEngine"),
    )
    _run_methods = ("run_simulation", "simulate", "run")

    def _call(self, instance: Any, task: Any, context: Any) -> Any:
        # run_simulation(domain=None, steps=None, ...) 全默认参数，无参调用
        for meth in self._run_methods:
            fn = getattr(instance, meth, None)
            if not callable(fn):
                continue
            return fn()
        raise AttributeError("no_run_method")


# ---------------------------------------------------------------------------
# 工厂：默认五模块（单个构造失败不影响其余）
# ---------------------------------------------------------------------------

def create_default_modules(prior: float = 0.5) -> List[BaseESRAModule]:
    """创建默认五模块列表；任一异常静默跳过（降级铁律）"""
    out: List[BaseESRAModule] = []
    for cls in (SymModule, IntModule, PatModule, AbdModule, SimModule):
        try:
            out.append(cls(prior=prior))
        except Exception:
            continue
    return out


# ---------------------------------------------------------------------------
# 自测（不触碰 data 目录；仅探测可用性 + 降级路径）
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import os
    import sys
    sys.path.insert(0, os.path.abspath(os.path.join(
        os.path.dirname(__file__), "..", "..")))

    mods = create_default_modules()
    assert len(mods) == 5, f"五模块: {len(mods)}"
    for m in mods:
        print(f"  {m.name}: available={m.available} competence={m.competence()}")
        assert m.available, f"{m.name} 应可用（组件在仓）"
        assert abs(m.competence() - 0.5) < 1e-9

    # 强制降级：显式 None 后端
    dead = SymModule(backend=None)
    assert not dead.available and dead.competence() == 0.0
    r = dead.run("任务")
    assert not r["ok"] and r["note"] == "module_unavailable"

    # 与控制器联动
    from elr_sellm.core_dev.esra_controller import (
        ESRAController, TaskFeatures)
    for m in mods:
        m.prior = 0.0
    mods[0].prior = 0.9  # M_sym 最高
    ctl = ESRAController(modules=mods)
    leader, conf, reason = ctl.select(TaskFeatures(prec=0.9, complexity=0.05))
    print("select:", leader, round(conf, 3), reason)
    assert leader == "M_sym" and reason == "merit"

    print("ESRA.3 esra_modules 自测通过")
