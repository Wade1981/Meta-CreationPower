# -*- coding: utf-8 -*-
"""
ELR-SELLM 右脑深度推理架构 · Phase F+.2
兑现反馈桥（Fulfillment Feedback Bridge）—— 右脑质检/兑现信号回流左脑

职责（架构报告 §5.1 方向 B 第 2/3 条）：
  - 纠错自洽头检出的 CRITICAL 问题 → FulfillmentTracker.record_failure()
    作为负奖励（右脑深度推理失败计入断奶 success_rate 口径）；
  - 质检通过（NONE/MINOR）的内源深度兑现 → FulfillmentTracker.record_success()
    source="internal"，计入内源覆盖率 internal_coverage 与成功率。

安全设计（安全侧优先，宁可漏记不可记错）：
  - 仅在「内源深度引擎实跑」的轮次由右脑调用（调用方闸门）；
  - CRITICAL → 失败；NONE/MINOR → 成功；MAJOR → 跳过（不记成功也不记失败）；
  - 无质检结果/无 severity → no_check 不记（D-01：无证据不奖惩）；
  - tracker 缺失/方法不存在/调用异常 → 显式 note 降级，绝不抛异常出边界；
  - 纯标准库、鸭子类型，不 import 左脑类；tracker 经全局工厂懒获取。

正式版说明：本文件由 core_dev 移植至 core（Phase F+.2，2026-09-07），
包路径统一 elr_sellm.core；行为与 core_dev 版完全一致。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-07
"""

from __future__ import annotations

from typing import Any, Dict, Optional

# 未传参哨兵：区分「自动获取 tracker」与「显式 None（强制无依赖，测降级）」
_AUTO = object()

# 质检通过的严重度（与 CoherenceHead 五级严重度对齐）
_PASS_SEVERITIES = ("NONE", "MINOR")
_FAIL_SEVERITY = "CRITICAL"
# MAJOR 为中间态：不记成功也不记失败

_UTTERANCE_CLIP = 200


class FulfillmentFeedbackBridge:
    """右脑深度推理兑现信号 → 左脑 FulfillmentTracker 反馈桥。

    非引擎槽位支撑组件：try-import 挂载、无参构造、鸭子类型、异常不外抛。
    """

    def __init__(self, tracker: Any = _AUTO) -> None:
        """
        Args:
            tracker: 左脑 FulfillmentTracker 实例。
                     未传参（_AUTO）→ 经全局工厂懒获取；
                     显式 None → 强制无依赖（测试降级路径）。
        """
        self._tracker_explicit = tracker is not _AUTO
        self._tracker: Any = tracker if tracker is not _AUTO else None
        self._resolve_attempted = False
        # 累计统计（供观测/测试）
        self.total_calls = 0
        self.total_success_recorded = 0
        self.total_failure_recorded = 0
        self.total_skipped = 0

    # ------------------------------------------------------------------
    # 依赖解析
    # ------------------------------------------------------------------
    def _resolve_tracker(self) -> Any:
        """懒获取左脑 tracker（经全局工厂）；失败返回 None，不抛异常。"""
        if self._tracker_explicit:
            return self._tracker
        if self._resolve_attempted:
            return self._tracker
        self._resolve_attempted = True
        try:
            from elr_sellm.core.semantic_construction_engine import (
                get_global_construction_engine,
            )
            eng = get_global_construction_engine()
            self._tracker = getattr(eng, "tracker", None)
        except (ImportError, OSError, AttributeError, RuntimeError):
            self._tracker = None
        except Exception:
            self._tracker = None
        return self._tracker

    def attach_tracker(self, tracker: Any) -> None:
        """显式注入 tracker（测试/装配用）。"""
        self._tracker = tracker
        self._tracker_explicit = True

    # ------------------------------------------------------------------
    # 核心反馈
    # ------------------------------------------------------------------
    def feedback(self, coherence_check: Optional[Dict[str, Any]],
                 utterance: str,
                 context: str = "") -> Dict[str, Any]:
        """把一轮右脑深度推理的质检/兑现结果回流左脑 tracker。

        Args:
            coherence_check: CoherenceHead.check() 返回 dict（含 severity_max）；
                              None/非 dict → no_check 不记。
            utterance: 用户原始输入（tracker 关键词提取用）。
            context: 主题/上下文（仅用于记录可读信息）。

        Returns:
            {"note": str, "severity": str, "recorded": bool,
             "kind": "success"/"failure"/""/None}
            note 词表：
              no_tracker / tracker_unsupported / no_check /
              severity_invalid / major_skipped /
              success_recorded / failure_recorded / record_failed
        """
        self.total_calls += 1
        report: Dict[str, Any] = {
            "note": "no_check", "severity": "", "recorded": False, "kind": None
        }

        tracker = self._resolve_tracker()
        if tracker is None:
            report["note"] = "no_tracker"
            return report
        if not (hasattr(tracker, "record_success")
                and hasattr(tracker, "record_failure")):
            report["note"] = "tracker_unsupported"
            return report

        # 质检结果判定（D-01：无证据不奖惩）
        if not isinstance(coherence_check, dict):
            report["note"] = "no_check"
            self.total_skipped += 1
            return report
        severity = str(coherence_check.get("severity_max", "") or "").upper()
        report["severity"] = severity
        if not severity:
            report["note"] = "no_check"
            self.total_skipped += 1
            return report

        text = str(utterance or "")[:_UTTERANCE_CLIP]

        try:
            if severity == _FAIL_SEVERITY:
                # CRITICAL → 负奖励
                issues = coherence_check.get("issues", [])
                n_issues = len(issues) if isinstance(issues, list) else 0
                error_info = ("右脑深度推理质检CRITICAL（{0}项问题，上下文:{1}）"
                              .format(n_issues, str(context or "")[:40]))
                tracker.record_failure(
                    source="internal",
                    utterance=text,
                    error_info=error_info,
                )
                report.update(note="failure_recorded", recorded=True,
                              kind="failure")
                self.total_failure_recorded += 1
                return report

            if severity in _PASS_SEVERITIES:
                # NONE/MINOR → 内源兑现成功
                score = coherence_check.get("score", 1.0)
                derived = [{
                    "source": "right_brain_deep_reasoning",
                    "context": str(context or "")[:60],
                    "coherence_score": float(score) if isinstance(
                        score, (int, float)) else 1.0,
                }]
                tracker.record_success(
                    source="internal",
                    utterance=text,
                    derived_facts=derived,
                )
                report.update(note="success_recorded", recorded=True,
                              kind="success")
                self.total_success_recorded += 1
                return report

            # MAJOR 或其他未知严重度：安全侧跳过
            report["note"] = ("major_skipped" if severity == "MAJOR"
                              else "severity_invalid")
            self.total_skipped += 1
            return report
        except Exception as e:
            report.update(note="record_failed", recorded=False, kind=None)
            report["error"] = "{0}: {1}".format(type(e).__name__, e)
            return report

    # ------------------------------------------------------------------
    # 观测
    # ------------------------------------------------------------------
    def get_status(self) -> Dict[str, Any]:
        """轻量状态（供 S5 报告/摘要累计，不附敏感内容）。"""
        return {
            "available": self._resolve_tracker() is not None,
            "total_calls": self.total_calls,
            "success_recorded": self.total_success_recorded,
            "failure_recorded": self.total_failure_recorded,
            "skipped": self.total_skipped,
        }


# ============================================================
# 自测段（纯 mock，不依赖左脑/数据目录）
# ============================================================
if __name__ == "__main__":
    import os
    import sys

    _proj = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))
    if _proj not in sys.path:
        sys.path.insert(0, _proj)

    _p = 0

    def _check(cond, msg):
        global _p
        assert cond, "断言失败: {0}".format(msg)
        _p += 1

    class FakeTracker:
        def __init__(self):
            self.records = []

        def record_success(self, source, utterance, derived_facts=None,
                           action="", state_hash="", is_new_word=False):
            self.records.append(("success", source, utterance))
            return {"reward": 1.0}

        def record_failure(self, source, utterance, error_info=None,
                           action="", state_hash=""):
            self.records.append(("failure", source, utterance, error_info))
            return {"reward": -1.0}

    # 1. 显式 None → no_tracker
    b = FulfillmentFeedbackBridge(tracker=None)
    r = b.feedback({"severity_max": "NONE"}, "测试")
    _check(r["note"] == "no_tracker", "显式 None 应 no_tracker，实际 {0}".format(r["note"]))
    _check(r["recorded"] is False, "no_tracker 不应 recorded")

    # 2. 无方法 tracker → unsupported
    b2 = FulfillmentFeedbackBridge(tracker=object())
    r2 = b2.feedback({"severity_max": "NONE"}, "测试")
    _check(r2["note"] == "tracker_unsupported", "缺方法应 unsupported")

    # 3. CRITICAL → failure
    t = FakeTracker()
    b3 = FulfillmentFeedbackBridge(tracker=t)
    r3 = b3.feedback({"severity_max": "CRITICAL",
                      "issues": [{"sev": "CRITICAL"}, {"sev": "MAJOR"}]},
                     "偶数都能被2整除", "数学")
    _check(r3["note"] == "failure_recorded", "CRITICAL 应 failure_recorded")
    _check(r3["kind"] == "failure" and r3["recorded"] is True, "kind 应为 failure")
    _check(len(t.records) == 1 and t.records[0][0] == "failure", "应记 1 条 failure")
    _check(t.records[0][1] == "internal", "source 应为 internal")
    _check("CRITICAL" in (t.records[0][3] or ""), "error_info 应含 CRITICAL")
    _check("2项问题" in (t.records[0][3] or ""), "error_info 应含问题数")

    # 4. NONE/MINOR → success
    r4 = b3.feedback({"severity_max": "NONE", "score": 0.95}, "加法交换律", "数学")
    _check(r4["note"] == "success_recorded" and r4["kind"] == "success",
          "NONE 应 success_recorded")
    r4b = b3.feedback({"severity_max": "MINOR", "score": 0.8}, "测试", "t")
    _check(r4b["note"] == "success_recorded", "MINOR 应 success_recorded")
    _check(t.records[-1][1] == "internal", "success source 应为 internal")

    # 5. MAJOR → 跳过
    r5 = b3.feedback({"severity_max": "MAJOR"}, "测试", "t")
    _check(r5["note"] == "major_skipped" and r5["recorded"] is False,
          "MAJOR 应 major_skipped")

    # 6. 无质检 / 空 severity → no_check
    _check(b3.feedback(None, "x")["note"] == "no_check", "None 应 no_check")
    _check(b3.feedback("字符串", "x")["note"] == "no_check", "非 dict 应 no_check")
    _check(b3.feedback({}, "x")["note"] == "no_check", "空 dict 应 no_check")
    _check(b3.feedback({"severity_max": ""}, "x")["note"] == "no_check",
          "空 severity 应 no_check")

    # 7. 未知严重度 → severity_invalid
    r7 = b3.feedback({"severity_max": "SUPER"}, "x")
    _check(r7["note"] == "severity_invalid", "未知严重度应 severity_invalid")

    # 8. tracker 抛异常 → record_failed 不外抛
    class BoomTracker(FakeTracker):
        def record_failure(self, **kw):
            raise RuntimeError("boom")
    b8 = FulfillmentFeedbackBridge(tracker=BoomTracker())
    r8 = b8.feedback({"severity_max": "CRITICAL", "issues": []}, "x")
    _check(r8["note"] == "record_failed", "异常应 record_failed")
    _check("RuntimeError" in r8.get("error", ""), "error 应含异常类型")

    # 9. 累计统计
    st = b3.get_status()
    _check(st["success_recorded"] == 2, "success 累计应为 2，实际 {0}".format(st["success_recorded"]))
    _check(st["failure_recorded"] == 1, "failure 累计应为 1")
    _check(st["available"] is True, "有 tracker available 应为 True")
    _check(b.get_status()["available"] is False, "无 tracker available 应为 False")

    # 10. 长 utterance 截断不崩
    r10 = b3.feedback({"severity_max": "NONE"}, "字" * 500, "长文本")
    _check(r10["note"] == "success_recorded", "长文本应正常记录")

    print("=" * 56)
    print("F+.2 兑现反馈桥自测通过：{0} 断言".format(_p))
    print("=" * 56)
