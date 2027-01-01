# -*- coding: utf-8 -*-
"""
ELR-SELLM 右脑深度推理架构 · 外部LLM依赖计量器（LLM Dependency Meter）

Phase F+.3：断奶口径补充——右脑深度推理轮对外部 LLM 的「调用频率 + 产物采纳率」
计量，把右脑侧的外部依赖事实接入左脑 WeaningMonitor 观测口径。

背景：
  既有断奶监视器 WeaningMonitor 的阶段判定只吃左脑 FulfillmentTracker 口径
  （internal_coverage / internal_success_rate）；右脑深度推理经 ToT 外壳回退
  外部 LLM（Qwen2 等功能模型）的实际调用与产物去向，断奶口径无观测。
  本组件逐轮累计右脑 S4 深度推理的 LLM 使用事实，并把轻量指标鸭子推送给
  左脑 WeaningMonitor（update_right_brain_metrics），补齐断奶观测口径。
  注意：F+.3 只补「观测口径」，不改变断奶阶段判定阈值（阶段仍由
  internal_coverage/success_rate 驱动），阈值联动属策略决策，留碳基定调。

计量口径（全部基于硬证据，D-01 无证据不记账）：
  - llm_output ：tot_result 中 llm_reasoning 非空（LLM 实际产出，调用成功的
    硬证据；「允许了但调用失败/未装载模型」无产出，不计为调用）；
  - llm_blocked：断奶闸 _allow_llm=False（pure_internal 主动阻断外部 LLM）；
  - 采纳判定  ：F+.1 消化通道 functional_digestion.note
      digested                              → 产物经 B.3 抽出入图（采纳）
      all_duplicated / no_rules_extracted /
      digest_failed                         → 有产物但未采纳（评估过，入分母）
      gate_closed                           → 有产物但消化闸关（未评估，不入分母）
      no_llm_output / None / 未知           → 不评估

指标：
  llm_dependency_rate = llm_output_turns / total_turns      外部LLM实测依赖率（越低越自主）
  internal_self_rate  = 1 - llm_dependency_rate             深度轮内源自主率
  llm_adoption_rate   = llm_adopted_turns / digestion_evaluated   LLM产物采纳率
  llm_block_rate      = llm_blocked_turns / total_turns     断奶闸阻断率

设计要点：
  - 纯计量组件（非五引擎槽位）：会话级累计、不落盘（与 WeaningGovernor 同型；
    断奶阶段本身由跨会话持久化的 FulfillmentTracker 统计重建，本组件只做
    会话内观测，C.5 摘要经 WeaningMonitor.get_metrics() 自动携带新字段）；
  - 纯标准库 + 鸭子类型：monitor 只需提供 update_right_brain_metrics(dict)；
  - _AUTO 哨兵区分「未传参（全局工厂懒获取）」与「显式 None（测降级路径）」；
  - 任何方法不抛异常出边界；推送失败只记 note，不影响计量与主链路。

正式版说明：本文件由 core_dev 移植至 core（Phase F+.3，2026-09-07），
包路径统一 elr_sellm.core；行为与 core_dev 版完全一致。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-07
"""

from __future__ import annotations

from typing import Any, Dict, Optional

# 哨兵：区分「未传参（懒获取全局 monitor）」与「显式 None（强制无依赖，测降级）」
_AUTO = object()

# F+.1 消化通道 note → 采纳判定
_NOTE_ADOPTED = "digested"
_NOTE_EVALUATED_UNADOPTED = ("all_duplicated", "no_rules_extracted", "digest_failed")
_NOTE_NOT_EVALUATED = ("gate_closed", "no_llm_output")


class LLMDependencyMeter:
    """
    外部 LLM 依赖计量器（右脑 S4 逐轮回喂）。

    用法：
        meter = LLMDependencyMeter()                      # 懒获取全局 WeaningMonitor
        meter.record_turn(llm_permitted=True,             # 断奶闸是否允许 LLM 回退
                          llm_output=True,                # 本轮 LLM 是否实际产出
                          digestion_note="digested")      # F+.1 消化 note
        status = meter.get_status()                       # 计数 + 比率
    """

    def __init__(self, monitor: Any = _AUTO) -> None:
        """
        Args:
            monitor: 左脑 WeaningMonitor 实例。
                     未传参（_AUTO）→ 首次使用时经全局工厂懒获取（右脑挂载
                     可能早于左脑引擎初始化，故不在构造期解析）；
                     显式 None → 强制无依赖（测试降级路径）。
        """
        self._monitor_explicit = monitor is not _AUTO
        self._monitor: Any = monitor if monitor is not _AUTO else None
        self._resolve_attempted = False
        # 逐轮累计计数
        self.total_turns = 0           # S4 深度推理轮总数
        self.llm_output_turns = 0      # LLM 实际产出轮数（调用成功的硬证据）
        self.llm_adopted_turns = 0     # LLM 产物被内源消化采纳轮数（digested）
        self.llm_blocked_turns = 0     # 断奶闸主动阻断 LLM 轮数（pure_internal）
        self.digestion_evaluated = 0   # 消化通道实际评估过的轮数（采纳率分母）
        self.last_note: str = "not_run"

    # ------------------------------------------------------------
    # monitor 注入
    # ------------------------------------------------------------

    def _resolve_monitor(self) -> Any:
        """懒获取左脑 WeaningMonitor（经全局工厂）；失败返回 None，不抛异常。"""
        if self._monitor_explicit:
            return self._monitor
        if self._resolve_attempted:
            return self._monitor
        self._resolve_attempted = True
        try:
            from elr_sellm.core.semantic_construction_engine import (
                get_global_construction_engine)
            eng = get_global_construction_engine()
            self._monitor = getattr(eng, "weaning_monitor", None)
        except (ImportError, OSError, AttributeError, RuntimeError):
            self._monitor = None
        except Exception:
            self._monitor = None
        return self._monitor

    def attach_monitor(self, monitor: Any) -> None:
        """显式注入/更换/清除（传 None）断奶监视器。"""
        self._monitor = monitor
        self._monitor_explicit = True

    # ------------------------------------------------------------
    # 逐轮回喂
    # ------------------------------------------------------------

    def record_turn(self, llm_permitted: bool = True,
                    llm_output: bool = False,
                    digestion_note: Optional[str] = None) -> Dict[str, Any]:
        """
        记录一轮 S4 深度推理的 LLM 使用事实，并推送轻量指标给 WeaningMonitor。

        Args:
            llm_permitted: 断奶闸本轮是否允许外部 LLM 回退（S4 _allow_llm）。
            llm_output:    本轮 LLM 是否实际产出（tot_result.llm_reasoning 非空）。
            digestion_note: F+.1 消化通道 note（functional_digestion["note"]）。

        Returns:
            {"note", "llm_output", "llm_blocked", "adopted", "adoption_evaluated",
             "monitor_push", + 计数与比率}；任何异常不外抛。
        """
        report: Dict[str, Any] = {
            "note": "recorded", "llm_output": False, "llm_blocked": False,
            "adopted": False, "adoption_evaluated": False,
            "monitor_push": "no_monitor",
        }
        try:
            self._resolve_monitor()  # 首次使用时懒获取全局 monitor（幂等）
            self.total_turns += 1

            permitted = bool(llm_permitted)
            output = bool(llm_output)
            if output:
                self.llm_output_turns += 1
                report["llm_output"] = True
            if not permitted:
                # 断奶闸主动阻断（pure_internal 禁 LLM）——断奶成效信号
                self.llm_blocked_turns += 1
                report["llm_blocked"] = True

            # 采纳判定（仅在消化通道实际评估时入分母）
            note = None
            if isinstance(digestion_note, str) and digestion_note.strip():
                note = digestion_note.strip()
            adopted = False
            evaluated = False
            if note == _NOTE_ADOPTED:
                self.llm_adopted_turns += 1
                self.digestion_evaluated += 1
                adopted = True
                evaluated = True
            elif note in _NOTE_EVALUATED_UNADOPTED:
                self.digestion_evaluated += 1
                evaluated = True
            elif note in _NOTE_NOT_EVALUATED or note is None:
                pass  # 未评估（闸关/无产物）：不入采纳率分母
            else:
                # 未知 note：不猜判（D-01），仅留痕
                self.last_note = "unknown_digestion_note"
            report["adopted"] = adopted
            report["adoption_evaluated"] = evaluated

            report.update(self.get_status())
            report["monitor_push"] = self._push_to_monitor()
            self.last_note = "recorded"
            return report
        except Exception as e:
            # 计量异常绝不阻断右脑主链路
            self.last_note = "record_failed"
            report["note"] = "record_failed"
            report["error"] = f"{type(e).__name__}: {e}"
            return report

    def _push_to_monitor(self) -> str:
        """鸭子推送指标给 WeaningMonitor；返回推送 note。"""
        m = self._resolve_monitor()
        if m is None:
            return "no_monitor"
        push = getattr(m, "update_right_brain_metrics", None)
        if not callable(push):
            return "monitor_unsupported"
        try:
            push(self._rb_snapshot())
            return "ok"
        except Exception:
            return "push_failed"

    # ------------------------------------------------------------
    # 指标产出
    # ------------------------------------------------------------

    def _ratios(self) -> Dict[str, float]:
        total = max(self.total_turns, 1)
        evaluated = max(self.digestion_evaluated, 1)
        dep_rate = self.llm_output_turns / total
        return {
            "llm_dependency_rate": round(dep_rate, 4),
            "internal_self_rate": round(1.0 - dep_rate, 4),
            "llm_adoption_rate": round(self.llm_adopted_turns / evaluated, 4),
            "llm_block_rate": round(self.llm_blocked_turns / total, 4),
        }

    def _rb_snapshot(self) -> Dict[str, Any]:
        """供 WeaningMonitor.update_right_brain_metrics 消费的轻量快照。"""
        ratios = self._ratios()
        return {
            "llm_dependency_rate": ratios["llm_dependency_rate"],
            "llm_adoption_rate": ratios["llm_adoption_rate"],
            "llm_block_rate": ratios["llm_block_rate"],
            "llm_total_turns": self.total_turns,
            "llm_output_turns": self.llm_output_turns,
            "llm_adopted_turns": self.llm_adopted_turns,
            "llm_blocked_turns": self.llm_blocked_turns,
        }

    def get_status(self) -> Dict[str, Any]:
        """累计计数 + 比率 + monitor 可用状态（供 S4 报告/调试使用）。"""
        status = {
            "available": self._monitor is not None,
            "monitor_attached": self._monitor is not None,
            "total_turns": self.total_turns,
            "llm_output_turns": self.llm_output_turns,
            "llm_adopted_turns": self.llm_adopted_turns,
            "llm_blocked_turns": self.llm_blocked_turns,
            "digestion_evaluated": self.digestion_evaluated,
            "last_note": self.last_note,
        }
        status.update(self._ratios())
        return status

    def reset(self) -> None:
        """清零累计（测试用）。"""
        self.total_turns = 0
        self.llm_output_turns = 0
        self.llm_adopted_turns = 0
        self.llm_blocked_turns = 0
        self.digestion_evaluated = 0
        self.last_note = "reset"


# ============================================================
# 自测段
# ============================================================
if __name__ == "__main__":
    import os
    import sys

    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))))

    _n = 0

    def check(cond, msg):
        global _n
        _n += 1
        assert cond, f"[FAIL] {msg}"

    class _FakeMonitor:
        def __init__(self, fail=False):
            self.pushed = []
            self._fail = fail

        def update_right_brain_metrics(self, stats):
            if self._fail:
                raise RuntimeError("boom")
            self.pushed.append(dict(stats))

    # 1. 显式 None：无 monitor 降级，计量照常
    m = LLMDependencyMeter(None)
    r = m.record_turn(llm_permitted=True, llm_output=False,
                      digestion_note="no_llm_output")
    check(r["note"] == "recorded", "无产出轮记录成功")
    check(r["monitor_push"] == "no_monitor", "无 monitor 推送 note")
    check(m.total_turns == 1 and m.llm_output_turns == 0, "计数：仅总轮+1")
    check(m.get_status()["llm_dependency_rate"] == 0.0, "无产出依赖率0")
    check(m.get_status()["internal_self_rate"] == 1.0, "内源自主率1.0")

    # 2. 产出+采纳
    r = m.record_turn(True, True, "digested")
    check(r["llm_output"] and r["adopted"] and r["adoption_evaluated"],
          "digested：产出/采纳/已评估标志")
    check(m.llm_output_turns == 1 and m.llm_adopted_turns == 1
          and m.digestion_evaluated == 1, "采纳计数")
    check(m.get_status()["llm_adoption_rate"] == 1.0, "采纳率1.0")

    # 3. 产出但未采纳（all_duplicated / no_rules_extracted / digest_failed）
    m.record_turn(True, True, "all_duplicated")
    m.record_turn(True, True, "no_rules_extracted")
    m.record_turn(True, True, "digest_failed")
    check(m.llm_output_turns == 4 and m.digestion_evaluated == 4
          and m.llm_adopted_turns == 1, "未采纳计入评估分母")
    check(m.get_status()["llm_adoption_rate"] == 0.25, "采纳率=1/4")

    # 4. gate_closed：有产出但未评估，不入采纳率分母
    before = m.digestion_evaluated
    m.record_turn(True, True, "gate_closed")
    check(m.digestion_evaluated == before, "gate_closed 不入采纳分母")
    check(m.llm_output_turns == 5, "gate_closed 仍计 LLM 产出")

    # 5. 断奶闸阻断
    r = m.record_turn(llm_permitted=False, llm_output=False,
                      digestion_note="no_llm_output")
    check(r["llm_blocked"] and not r["llm_output"], "阻断轮标志")
    check(m.llm_blocked_turns == 1, "阻断计数")
    check(m.get_status()["llm_block_rate"] == round(1 / m.total_turns, 4),
          "阻断率")

    # 6. None / 未知 note 不评估
    m.record_turn(True, False, None)
    m.record_turn(True, False, "some_unknown_note")
    check(m.digestion_evaluated == 4, "None/未知 note 不入评估分母")

    # 7. 推送 monitor（Fake）
    fm = _FakeMonitor()
    m.attach_monitor(fm)
    r = m.record_turn(True, True, "digested")
    check(r["monitor_push"] == "ok", "推送成功")
    check(len(fm.pushed) == 1, "monitor 收到1次快照")
    snap = fm.pushed[-1]
    check(snap["llm_adopted_turns"] == 2 and snap["llm_total_turns"] == m.total_turns,
          "快照计数一致")
    for k in ("llm_dependency_rate", "llm_adoption_rate", "llm_block_rate"):
        check(isinstance(snap[k], float), f"快照 {k} 为 float")

    # 8. monitor 方法异常 → push_failed 不外抛
    fm_fail = _FakeMonitor(fail=True)
    m.attach_monitor(fm_fail)
    r = m.record_turn(True, False)
    check(r["monitor_push"] == "push_failed", "推送异常 note")
    check(r["note"] == "recorded", "推送失败不影响计量")

    # 9. monitor 无方法 → unsupported
    m.attach_monitor(object())
    check(m.record_turn(True, False)["monitor_push"] == "monitor_unsupported",
          "monitor 无推送方法 → unsupported")

    # 10. 非法入参容错
    m.attach_monitor(None)
    r = m.record_turn("yes", 1, 12345)  # 非常规类型
    check(r["note"] == "recorded", "非法入参不炸")

    print(f"自测通过：外部LLM依赖计量器 共 {_n} 断言正常")
