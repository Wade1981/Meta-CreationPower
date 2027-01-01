# -*- coding: utf-8 -*-
"""
ELR-SELLM 右脑深度推理架构 · Phase C.3-b
右脑→左脑规则回写通道（Rule Writeback Bridge）—— 内源知识涌现的「回写半边」闭环

职责：
  把因果推演头规则图（RuleGraph）中经多次验证的高置信规则，转换为左脑语义映射
  （semantic_map）的「词→操作」锚点（anchor），让右脑内源涌现的规则反哺左脑语义
  理解覆盖率。与架构报告 §5.1 方向 A（左脑 solidified 词→规则种子）合起来构成
  左右脑双向认知通道。

设计要点：
  - 双写闸门（架构报告 §5.1 方向B / §9 风险表）：只回写 confidence≥0.9 且
    verification_count≥5 的规则；归档（archive）规则不回写——宁缺毋滥；
  - 松耦合：接收端用鸭子类型（具备 register_rule_anchor 方法即可）。未注入接收端时
    只产出候选清单随交付物报告返回（note=no_receiver），绝不因左脑未接线而阻断
    右脑主链路；
  - 节流：每轮最多 max_per_round 条（端侧 CPU 预算，与 D.2 persist_if_needed 同模式）；
  - 同名去重：同一锚点词只回写置信度最高的一条；候选按验证次数/置信度降序优先；
  - 纯标准库，Python 3.9 兼容；任何异常不抛出组件边界。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-06
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

# 哨兵：区分「未传参（自动/后续 attach）」与「显式 None（强制无接收端，测降级路径）」
_AUTO = object()

# 回写闸门默认值（架构报告 §5.1 方向B：verification_count>5 且 confidence>0.9；
# 实现取含等号 >=，恰好达阈值即可回写）
DEFAULT_CONFIDENCE_THRESHOLD = 0.9
DEFAULT_MIN_VERIFICATIONS = 5
DEFAULT_MAX_PER_ROUND = 5
WRITEBACK_SOURCE = "right_brain_rule"

# 锚点词最大长度（规则名过长不作为语义词注册，避免污染左脑词表）
MAX_ANCHOR_WORD_LEN = 12


class RuleWritebackBridge:
    """
    规则回写桥接器（支撑组件，非五引擎槽位）。

    用法：
        bridge = RuleWritebackBridge()                 # 无接收端：只产候选
        bridge = RuleWritebackBridge(receiver=left_engine)  # 直接注入
        bridge.attach_receiver(left_engine)            # 或后续注入
        report = bridge.writeback(causal_head.rule_graph)
    """

    def __init__(self,
                 confidence_threshold: float = DEFAULT_CONFIDENCE_THRESHOLD,
                 min_verifications: int = DEFAULT_MIN_VERIFICATIONS,
                 max_per_round: int = DEFAULT_MAX_PER_ROUND,
                 receiver: Any = _AUTO) -> None:
        self.confidence_threshold = float(confidence_threshold)
        self.min_verifications = int(min_verifications)
        self.max_per_round = int(max_per_round)
        self._receiver: Any = None if receiver is _AUTO else receiver
        self.last_note: str = "not_run"
        # 累计统计（跨轮）
        self.total_rounds: int = 0
        self.total_written: int = 0

    # ------------------------------------------------------------
    # 接收端管理
    # ------------------------------------------------------------

    def attach_receiver(self, receiver: Any) -> None:
        """显式注入/更换/清除（传 None）回写接收端"""
        self._receiver = receiver

    @staticmethod
    def _is_receiver(obj: Any) -> bool:
        """鸭子类型：接收端必须提供 register_rule_anchor 方法"""
        return obj is not None and hasattr(obj, "register_rule_anchor")

    # ------------------------------------------------------------
    # 规则图访问（鸭子类型，兼容 RuleGraph 对象 / dict 载荷）
    # ------------------------------------------------------------

    @staticmethod
    def _iter_rules(rule_graph: Any) -> List[Any]:
        if rule_graph is None:
            return []
        rules_map = getattr(rule_graph, "rules", None)
        if isinstance(rules_map, dict):
            return list(rules_map.values())
        if isinstance(rules_map, (list, tuple)):
            return list(rules_map)
        return []

    @staticmethod
    def _field(rule: Any, name: str, default: Any = None) -> Any:
        """dataclass 属性 或 dict 键 双兼容"""
        if isinstance(rule, dict):
            return rule.get(name, default)
        return getattr(rule, name, default)

    # ------------------------------------------------------------
    # 候选筛选
    # ------------------------------------------------------------

    def _rule_to_anchor(self, rule: Any) -> Optional[Dict[str, Any]]:
        """单条规则 → 锚点候选；不满足闸门返回 None"""
        name = self._field(rule, "name", "") or ""
        formal = self._field(rule, "formal_expression",
                             self._field(rule, "formal_expr", "")) or ""
        confidence = float(self._field(rule, "confidence", 0.0) or 0.0)
        verifications = int(self._field(rule, "verification_count", 0) or 0)
        metadata = self._field(rule, "metadata", {}) or {}
        lifecycle = metadata.get("lifecycle", "active") if isinstance(metadata, dict) else "active"

        # 闸门 1：归档规则不回写（终态保护，archive 是极低置信/反复证伪）
        if lifecycle == "archive":
            return None
        # 闸门 2：置信度 + 验证次数（含等号）
        if confidence < self.confidence_threshold:
            return None
        if verifications < self.min_verifications:
            return None

        word = str(name).strip()
        operation = re.sub(r"\s+", "", str(formal))
        # 闸门 3：锚点词/操作必须非空，词长受限（过长规则名不做语义词）
        if not word or not operation:
            return None
        if len(word) > MAX_ANCHOR_WORD_LEN:
            return None

        return {
            "word": word,
            "operation": operation,
            "confidence": round(confidence, 6),
            "verification_count": verifications,
            "rule_id": self._field(rule, "rule_id", self._field(rule, "id", "")),
            "lifecycle": lifecycle,
        }

    def collect_candidates(self, rule_graph: Any) -> List[Dict[str, Any]]:
        """
        遍历规则图，筛选+去重+节流，产出本轮锚点候选列表。

        去重：同 word 只保留 confidence 最高者；
        节流：按 (verification_count, confidence) 降序，取前 max_per_round 条。
        """
        best_by_word: Dict[str, Dict[str, Any]] = {}
        for rule in self._iter_rules(rule_graph):
            cand = self._rule_to_anchor(rule)
            if cand is None:
                continue
            existing = best_by_word.get(cand["word"])
            if existing is None or cand["confidence"] > existing["confidence"]:
                best_by_word[cand["word"]] = cand

        if not best_by_word:
            return []
        ordered = sorted(
            best_by_word.values(),
            key=lambda c: (c["verification_count"], c["confidence"]),
            reverse=True,
        )
        return ordered[: self.max_per_round]

    # ------------------------------------------------------------
    # 回写执行
    # ------------------------------------------------------------

    def writeback(self, rule_graph: Any, receiver: Any = _AUTO) -> Dict[str, Any]:
        """
        筛选高置信规则并回写左脑语义映射。

        Returns（不抛异常出边界）：
            {
              "ok": bool, "note": str,
              "candidates": [...],          # 本轮候选（无接收端时也返回，随报告走）
              "written": int,               # 新注册锚点数
              "reinforced": int,            # 同源已存在、强化计数
              "skipped": int,               # 其他原因跳过
              "failed": int,                # 接收端单条异常
            }
        """
        self.total_rounds += 1
        report: Dict[str, Any] = {
            "ok": False, "note": "", "candidates": [],
            "written": 0, "reinforced": 0, "skipped": 0, "failed": 0,
        }
        try:
            candidates = self.collect_candidates(rule_graph)
            report["candidates"] = candidates

            recv = self._receiver if receiver is _AUTO else receiver
            if not self._is_receiver(recv):
                # 无接收端：候选随交付物返回，左脑/控制器可后续注册
                report["ok"] = True
                report["note"] = "no_receiver"
                self.last_note = report["note"]
                return report

            for cand in candidates:
                try:
                    result = recv.register_rule_anchor(
                        cand["word"], cand["operation"],
                        confidence=cand["confidence"],
                        source=WRITEBACK_SOURCE,
                        rule_id=cand.get("rule_id"))
                    status = (result or {}).get("status", "unknown")
                    if status == "registered":
                        report["written"] += 1
                        self.total_written += 1
                    elif status == "reinforced":
                        report["reinforced"] += 1
                    else:
                        report["skipped"] += 1
                except Exception:
                    # 单条失败不连坐其余候选
                    report["failed"] += 1

            report["ok"] = True
            report["note"] = "writeback_done"
            self.last_note = report["note"]
        except Exception as e:
            report["note"] = "writeback_failed: {0}: {1}".format(
                type(e).__name__, e)
            self.last_note = report["note"]
        return report

    def get_summary(self) -> Dict[str, Any]:
        return {
            "total_rounds": self.total_rounds,
            "total_written": self.total_written,
            "receiver_attached": self._is_receiver(self._receiver),
            "last_note": self.last_note,
            "confidence_threshold": self.confidence_threshold,
            "min_verifications": self.min_verifications,
            "max_per_round": self.max_per_round,
        }


# ============================================================
# 自测段（python -m elr_sellm.core_dev.rule_writeback_bridge）
# ============================================================
if __name__ == "__main__":
    import os
    import sys

    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))))

    class _FakeRule:
        def __init__(self, name, formal, conf, ver, lifecycle="active"):
            self.rule_id = "R-" + name
            self.name = name
            self.formal_expression = formal
            self.confidence = conf
            self.verification_count = ver
            self.metadata = {"lifecycle": lifecycle}

    class _FakeGraph:
        def __init__(self, rules):
            self.rules = {r.rule_id: r for r in rules}

    class _FakeReceiver:
        def __init__(self):
            self.words = {}

        def register_rule_anchor(self, word, operation, confidence=0.9,
                                 source="right_brain_rule", rule_id=None):
            if word in self.words:
                return {"status": "reinforced"}
            self.words[word] = operation
            return {"status": "registered"}

    bridge = RuleWritebackBridge()
    graph = _FakeGraph([
        _FakeRule("偶数和律", "op(A,B,R,'+')", 0.95, 8),
        _FakeRule("低置信", "op(X,Y,Z,'-')", 0.5, 20),
        _FakeRule("少验证", "eq(P,Q)", 0.99, 1),
        _FakeRule("归档律", "imp(A,B)", 0.99, 20, lifecycle="archive"),
    ])
    rep = bridge.writeback(graph)
    print("无接收端:", rep["note"], "候选数:", len(rep["candidates"]))
    assert rep["note"] == "no_receiver" and len(rep["candidates"]) == 1

    recv = _FakeReceiver()
    rep2 = bridge.writeback(graph, receiver=recv)
    print("有接收端:", rep2["note"], "written:", rep2["written"])
    assert rep2["written"] == 1 and "偶数和律" in recv.words

    rep3 = bridge.writeback(graph, receiver=recv)
    assert rep3["reinforced"] == 1
    print("自测通过：回写桥接器闸门/去重/节流/接收端计数正常")
