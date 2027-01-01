# -*- coding: utf-8 -*-
"""
ELR-SELLM 右脑深度推理架构 · Phase D.2
规则演化管理器（Rule Evolution Manager）—— 规则自演化闭环的反馈核心
（Phase D 移植：2026-09-06 自 core_dev 评审通过版本移植至 elr_sellm.core）

把 B.4「只给建议」的裁决与三路证据（因果/仿真/自洽）真正落地为规则置信度演化：

  - apply_verdicts：B.4 adjudicate_rules 的 promote/verified 建议 → 真实调用
    Rule.verify() 修改置信度（hold/unchanged 不动）；
  - record_usage：从推理录像 ReasoningTrace 提取被触发规则，记使用计数/时间
    （metadata.usage_count / last_used_at / idle_queries，供 D.3 休眠遗忘消费）；
  - record_feedback：交叉验证 consensus→强化 / conflict→衰减；自洽质检
    NONE/MINOR→强化、MAJOR/CRITICAL→衰减（仅可定位规则，D-04 不自动删规则）；
  - 演化日志 evolution_log：每次置信度变更逐条留痕（证据来源+前后值），可溯；
  - persist_if_needed / merge_loaded_graph：配合 D.1 RuleStore 做跨会话
    节流落盘与启动合并加载。

安全边界：
  - 无证据不奖惩（status=independent/single_track/none、无 trace、空图一律显式 note）；
  - 负向证据只降权（verify(success=False)，内部 -delta*2），绝不物理删除规则；
  - 裁决→图规则按 formal_expression 归一化匹配（入图规则为 EXG- 克隆 ID，
    裁决里的 rule_id 是抽取批次临时 ID，不能按 ID 直接对）；
  - 纯标准库、Python 3.9、鸭子类型容错（Mock/缺方法安全跳过）。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-04
"""

from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional, Set

# ------------------------------------------------------------
# 演化策略常量（D.2 初始值，集中常量化便于碳基调参；D.3 生命周期阈值另列）
# ------------------------------------------------------------
REINFORCE_DELTA = 0.05     # 单次正向证据步长（verify 成功 +delta）
PENALTY_DELTA = 0.05       # 单次负向证据步长（verify 失败内部 -delta*2 = -0.10）
PROMOTE_DELTA = 0.20       # B.4 弱关联裁决 promote 的一步提升
PROMOTE_CAP = 0.90         # 弱规则单次晋升置信度上限（与 B.4 _WEAK_PROMOTE_CAP 对齐）
MAX_LOG_ENTRIES = 5000     # 演化日志内存上限（FIFO 裁剪；D.4 负责导出持久化）
SAVE_INTERVAL = 10         # 每累计 N 次置信度变更事件节流落盘一次

# ------------------------------------------------------------
# D.3 生命周期生命周期阈值（固化/休眠/归档；集中常量化便于碳基调参）
# ------------------------------------------------------------
LAYER_ACTIVE = "active"
LAYER_PROMOTED = "promoted"      # 固化长期规则：高置信 + 多次验证，参与推理且优先级高
LAYER_DORMANT = "dormant"        # 休眠：长期闲置或低置信，留档不参与
LAYER_ARCHIVE = "archive"        # 归档：极低置信 + 反复证伪，移出活跃池，留档可恢复
_META_LIFECYCLE = "lifecycle"

PROMOTE_CONF = 0.85              # 晋升门槛：置信度 ≥ 此值
PROMOTE_MIN_VERIFICATIONS = 3    # 且验证次数 ≥ 此值（双门槛防偶然高分）
DORMANT_CONF = 0.35              # 置信度 < 此值 → 休眠
DORMANT_IDLE_QUERIES = 20        # active 规则连续 N 次查询未被使用 → 休眠
ARCHIVE_CONF = 0.12              # 置信度 < 此值
ARCHIVE_MIN_FAILS = 2            # 且累计证伪 ≥ 此值 → 归档（不物理删除，可恢复）

# 生命周期动作词（日志 action）
ACT_LC_PROMOTE = "promote"
ACT_LC_DORMANT = "dormant"
ACT_LC_ARCHIVE = "archive"
ACT_LC_REACTIVATE = "reactivate"
EV_LIFECYCLE = "lifecycle_evolve"

# 日志动作词
ACT_REINFORCE = "reinforce"   # 置信度强化
ACT_PENALIZE = "penalize"     # 置信度衰减
ACT_USAGE = "usage"           # 使用记录（置信度不变）

# 证据来源
EV_VERDICT_PROMOTE = "verdict_promote"     # B.4 弱规则裁决晋升
EV_VERDICT_VERIFIED = "verdict_verified"   # B.4 强规则裁决印证
EV_SIM_CONSENSUS = "sim_consensus"         # 因果×仿真共识
EV_SIM_CONFLICT = "sim_conflict"           # 因果×仿真矛盾
EV_COHERENCE_PASS = "coherence_pass"       # 自洽质检通过（NONE/MINOR）
EV_COHERENCE_FAIL = "coherence_fail"       # 自洽质检严重问题（MAJOR/CRITICAL）

_COHERENCE_POSITIVE = ("NONE", "MINOR")
_COHERENCE_NEGATIVE = ("MAJOR", "CRITICAL")


def _norm(expr: str) -> str:
    """形式化表达式归一化（去空白），与 B.4 inject 去重口径一致"""
    return re.sub(r"\s+", "", str(expr or ""))


def _concept_match(concept: str, evidence: Set[str]) -> bool:
    """概念是否被证据变量覆盖：精确相等优先，其次双向子串（≥2字，中文安全）"""
    if not concept:
        return False
    if concept in evidence:
        return True
    for e in evidence:
        if len(concept) >= 2 and (concept in e or e in concept):
            return True
    return False


class RuleEvolutionManager:
    """
    规则演化管理器（编排组件，不占右脑 5 引擎槽位）。

    典型用法（右脑 S4，pipeline_report 来自 B.4 CausalPipeline.integrate）：
        mgr = RuleEvolutionManager()
        mgr.merge_loaded_graph(causal_engine.rule_graph, store.load())  # 启动
        report = mgr.apply_pipeline_feedback(
            causal_engine.rule_graph, pipeline_report,
            trace=causal_result.get("trace"), query_id=qid)
        mgr.persist_if_needed(store, causal_engine.rule_graph)          # 节流落盘
    右脑 S5：
        mgr.apply_coherence_feedback(graph, coherence_check, trace=trace)
    """

    def __init__(self,
                 reinforce_delta: float = REINFORCE_DELTA,
                 penalty_delta: float = PENALTY_DELTA,
                 promote_delta: float = PROMOTE_DELTA,
                 promote_cap: float = PROMOTE_CAP,
                 save_interval: int = SAVE_INTERVAL) -> None:
        self.reinforce_delta = reinforce_delta
        self.penalty_delta = penalty_delta
        self.promote_delta = promote_delta
        self.promote_cap = promote_cap
        self.save_interval = save_interval
        self.evolution_log: List[Dict[str, Any]] = []
        self._log_seq = 0
        self._events_total = 0       # 累计置信度变更事件数（驱动节流落盘）
        self._events_since_save = 0

    # ============================================================
    # 1) B.4 裁决落地
    # ============================================================

    def apply_verdicts(self,
                       graph: Any,
                       verdicts: Optional[List[Dict[str, Any]]],
                       query_id: Optional[str] = None) -> Dict[str, Any]:
        """
        把 B.4 adjudicate_rules 的裁决建议真正应用到图中规则。

        裁决 rule_id 是抽取批次临时 ID，图中是 EXG- 克隆规则，故按
        formal_expression 归一化匹配（匹配不上记 not_in_graph 跳过，缺失可见）。

        Returns:
            {"applied": bool, "promoted": n, "verified": n, "held": n,
             "unchanged": n, "not_in_graph": n, "rules_changed": [ids]}
        """
        stats = {"applied": False, "promoted": 0, "verified": 0, "held": 0,
                 "unchanged": 0, "not_in_graph": 0, "rules_changed": []}
        rules_by_formal, rules_by_id = self._index_graph(graph)
        if not rules_by_formal or not verdicts:
            return stats

        for v in verdicts:
            action = v.get("action")
            if action in ("hold",):
                stats["held"] += 1
                continue
            if action == "unchanged" or action is None:
                stats["unchanged"] += 1
                continue

            rule = self._locate_rule(v, rules_by_formal, rules_by_id)
            if rule is None:
                stats["not_in_graph"] += 1
                continue

            before = float(getattr(rule, "confidence", 0.5) or 0.5)
            if action == "promote":
                self._verify(rule, success=True, delta=self.promote_delta)
                # 与 B.4 口径对齐：弱规则单步晋升不超过 suggested（上限 0.90）
                cap = float(v.get("suggested_confidence", self.promote_cap) or self.promote_cap)
                if float(rule.confidence) > cap:
                    rule.confidence = cap
                self._log(rule, ACT_REINFORCE, before, float(rule.confidence),
                          EV_VERDICT_PROMOTE, query_id,
                          note="supported_by={0}".format(v.get("supported_by", [])))
                self._maybe_reactivate(rule, query_id, EV_VERDICT_PROMOTE)
                stats["promoted"] += 1
            elif action == "verified":
                self._verify(rule, success=True, delta=self.reinforce_delta)
                self._log(rule, ACT_REINFORCE, before, float(rule.confidence),
                          EV_VERDICT_VERIFIED, query_id)
                self._maybe_reactivate(rule, query_id, EV_VERDICT_VERIFIED)
                stats["verified"] += 1
            else:
                stats["unchanged"] += 1
                continue
            stats["rules_changed"].append(getattr(rule, "id", "?"))

        stats["applied"] = bool(stats["rules_changed"])
        return stats

    # ============================================================
    # 2) 使用记录（推理录像 → 规则触发计数）
    # ============================================================

    def record_usage(self,
                     graph: Any,
                     trace: Any,
                     query_id: Optional[str] = None) -> Dict[str, Any]:
        """
        从 ReasoningTrace（对象或 to_dict 字典均可）提取本次被触发的规则，
        更新 metadata：usage_count+1、last_used_at、idle_queries=0。

        Returns: {"applied": bool, "used_rules": n, "rule_ids": [...]}
        """
        stats = {"applied": False, "used_rules": 0, "rule_ids": []}
        rules = getattr(graph, "rules", None) if graph is not None else None
        if not rules:
            return stats
        triggered = self._trace_rule_ids(trace)
        if not triggered:
            return stats

        for rid in triggered:
            rule = rules.get(rid)
            if rule is None:
                continue
            meta = getattr(rule, "metadata", None)
            if not isinstance(meta, dict):
                continue
            meta["usage_count"] = int(meta.get("usage_count", 0)) + 1
            meta["last_used_at"] = time.time()
            meta["idle_queries"] = 0
            stats["used_rules"] += 1
            if rid not in stats["rule_ids"]:
                stats["rule_ids"].append(rid)
            self._log(rule, ACT_USAGE, float(getattr(rule, "confidence", 0.5)),
                      float(getattr(rule, "confidence", 0.5)),
                      "causal_triggered", query_id)
        stats["applied"] = stats["used_rules"] > 0
        return stats

    # ============================================================
    # 3) 三路证据反馈
    # ============================================================

    def record_feedback(self,
                        graph: Any,
                        cross_validation: Optional[Dict[str, Any]] = None,
                        coherence_check: Optional[Dict[str, Any]] = None,
                        trace: Any = None,
                        query_id: Optional[str] = None) -> Dict[str, Any]:
        """
        交叉验证 + 自洽质检证据回流。

        - cross_validation.status=consensus → 强化；conflict → 衰减；
          independent/single_track/none → 不动（无证据，显式 note）；
        - coherence severity NONE/MINOR → 强化；MAJOR/CRITICAL → 衰减；
          负向但无 trace 无法定位规则 → 不罚（note=unlocatable，D-04 不连坐）。

        奖惩目标：trace 触发规则 ∪ 输出变量被证据变量覆盖的图规则。
        """
        report: Dict[str, Any] = {
            "cross_validation": {"status": None, "reinforced": 0, "penalized": 0, "note": "no_signal"},
            "coherence": {"severity": None, "reinforced": 0, "penalized": 0, "note": "no_signal"},
            "rules_changed": [],
        }
        rules = getattr(graph, "rules", None) if graph is not None else None
        if not rules:
            report["cross_validation"]["note"] = "no_graph"
            report["coherence"]["note"] = "no_graph"
            return report

        trace_ids = self._trace_rule_ids(trace)

        # ---- 交叉验证通道 ----
        cv = cross_validation or {}
        status = cv.get("status")
        cv_ch = report["cross_validation"]
        cv_ch["status"] = status
        if status in ("consensus", "conflict"):
            ev_vars: Set[str] = set()
            for item in (cv.get("matched", []) + cv.get("conflicts", [])):
                if isinstance(item, dict):
                    for k in ("var", "sim_var"):
                        if item.get(k):
                            ev_vars.add(str(item[k]))
            targets = self._target_rules(graph, trace_ids, ev_vars)
            if not targets:
                cv_ch["note"] = "no_targets"
            elif status == "consensus":
                ids = self._reinforce(targets, EV_SIM_CONSENSUS, query_id)
                cv_ch["reinforced"] = len(ids)
                cv_ch["note"] = "applied"
                report["rules_changed"].extend(ids)
            else:
                ids = self._penalize(targets, EV_SIM_CONFLICT, query_id)
                cv_ch["penalized"] = len(ids)
                cv_ch["note"] = "applied"
                report["rules_changed"].extend(ids)
        else:
            cv_ch["note"] = "no_evidence" if status in (None, "none") else "status_{0}".format(status)

        # ---- 自洽质检通道（仅作用于可定位规则） ----
        coh = coherence_check or {}
        severity = coh.get("severity_max") or coh.get("severity")
        ch = report["coherence"]
        ch["severity"] = severity
        if severity in _COHERENCE_POSITIVE:
            targets = self._target_rules(graph, trace_ids, None)
            if not targets:
                ch["note"] = "no_targets"
            else:
                ids = self._reinforce(targets, EV_COHERENCE_PASS, query_id)
                ch["reinforced"] = len(ids)
                ch["note"] = "applied"
                report["rules_changed"].extend(ids)
        elif severity in _COHERENCE_NEGATIVE:
            targets = self._target_rules(graph, trace_ids, None)
            if not targets:
                # D-04：质检严重问题但无法定位到具体规则 → 只记录不连坐
                ch["note"] = "unlocatable"
            else:
                ids = self._penalize(targets, EV_COHERENCE_FAIL, query_id)
                ch["penalized"] = len(ids)
                ch["note"] = "applied"
                report["rules_changed"].extend(ids)
        else:
            ch["note"] = "no_signal"

        return report

    def apply_pipeline_feedback(self,
                                graph: Any,
                                pipeline_report: Optional[Dict[str, Any]],
                                trace: Any = None,
                                query_id: Optional[str] = None) -> Dict[str, Any]:
        """S4 一站式：使用记录 + 裁决落地 + 交叉验证反馈"""
        combined: Dict[str, Any] = {"applied": False}
        if not pipeline_report:
            combined["note"] = "no_pipeline_report"
            return combined

        usage = self.record_usage(graph, trace, query_id=query_id)
        verdicts = self.apply_verdicts(
            graph, pipeline_report.get("rule_verdicts"), query_id=query_id)
        feedback = self.record_feedback(
            graph,
            cross_validation=pipeline_report.get("cross_validation"),
            trace=trace, query_id=query_id)

        combined["usage"] = usage
        combined["verdicts"] = verdicts
        combined["feedback"] = feedback
        changed = list(verdicts.get("rules_changed", [])) + list(feedback.get("rules_changed", []))
        combined["rules_changed"] = sorted(set(changed))
        combined["applied"] = bool(combined["rules_changed"]) or usage.get("applied", False)
        return combined

    def apply_coherence_feedback(self,
                                 graph: Any,
                                 coherence_check: Optional[Dict[str, Any]],
                                 trace: Any = None,
                                 query_id: Optional[str] = None) -> Dict[str, Any]:
        """S5 一站式：自洽质检证据回流（内部走 record_feedback 的 coherence 通道）"""
        return self.record_feedback(
            graph, cross_validation=None,
            coherence_check=coherence_check, trace=trace, query_id=query_id)

    # ============================================================
    # 4) 跨会话持久化编排（配合 D.1 RuleStore）
    # ============================================================

    def persist_if_needed(self, store: Any, graph: Any,
                          force: bool = False) -> Optional[Dict[str, Any]]:
        """
        节流落盘：累计 SAVE_INTERVAL 次置信度变更或 force 时保存。
        Returns: save 结果字典；未到节流点返回 None。
        """
        if store is None or graph is None:
            return None
        if not force and self._events_since_save < self.save_interval:
            return None
        result = store.save(graph)
        if result.get("ok"):
            self._events_since_save = 0
        return result

    def merge_loaded_graph(self, target_graph: Any, loaded_graph: Any) -> Dict[str, Any]:
        """
        启动合并：把 RuleStore 加载的历史规则并入因果头当前规则图。

        - 按 ID 与 formal 双重去重（保留目标图已有规则，不覆盖演化中的内存态）；
        - 历史规则保留原 ID / 置信度 / 验证次数 / 生命周期分层（跨会话身份稳定）；
        - 合并后重建依赖边与索引。

        Returns: {"merged": n, "skipped_dup": n, "applied": bool}
        """
        stats = {"merged": 0, "skipped_dup": 0, "applied": False}
        target_rules = getattr(target_graph, "rules", None) if target_graph is not None else None
        loaded_rules = getattr(loaded_graph, "rules", None) if loaded_graph is not None else None
        # 注意：空图（{}）是启动合并的正常情形，只能用 is None 判缺失，不能用真值判断
        if target_rules is None or loaded_rules is None:
            return stats

        existing_formals = {_norm(getattr(r, "formal_expression", ""))
                            for r in target_rules.values()}
        existing_formals.discard("")
        for rule in loaded_rules.values():
            rid = getattr(rule, "id", None)
            if rid and rid in target_rules:
                stats["skipped_dup"] += 1
                continue
            formal = _norm(getattr(rule, "formal_expression", ""))
            if formal and formal in existing_formals:
                stats["skipped_dup"] += 1
                continue
            try:
                ok = target_graph.add_rule(rule)
            except Exception:
                ok = False
            if ok:
                stats["merged"] += 1
                if formal:
                    existing_formals.add(formal)
            else:
                stats["skipped_dup"] += 1

        if hasattr(target_graph, "build_dependency_edges"):
            try:
                target_graph.build_dependency_edges()
            except Exception:
                pass
        stats["applied"] = stats["merged"] > 0
        return stats

    # ============================================================
    # 5) 演化日志与观测（D.4 扩展导出/统计）
    # ============================================================

    def get_log(self, rule_id: Optional[str] = None,
                limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """查询演化日志（可按规则 ID 过滤、取最近 limit 条）"""
        logs = self.evolution_log
        if rule_id is not None:
            logs = [e for e in logs if e["rule_id"] == rule_id]
        if limit is not None:
            logs = logs[-limit:]
        return list(logs)

    def get_summary(self) -> Dict[str, Any]:
        """演化动作汇总（可观测、可评审）"""
        by_action: Dict[str, int] = {}
        by_evidence: Dict[str, int] = {}
        for e in self.evolution_log:
            by_action[e["action"]] = by_action.get(e["action"], 0) + 1
            by_evidence[e["evidence"]] = by_evidence.get(e["evidence"], 0) + 1
        return {
            "log_size": len(self.evolution_log),
            "confidence_events": self._events_total,
            "events_since_save": self._events_since_save,
            "by_action": by_action,
            "by_evidence": by_evidence,
        }

    # ============================================================
    # 内部工具
    # ============================================================

    def _reinforce(self, rules: List[Any], evidence: str,
                   query_id: Optional[str]) -> List[str]:
        ids = []
        for rule in rules:
            before = float(getattr(rule, "confidence", 0.5) or 0.5)
            self._verify(rule, success=True, delta=self.reinforce_delta)
            after = float(getattr(rule, "confidence", before))
            if abs(after - before) > 1e-9:
                self._log(rule, ACT_REINFORCE, before, after, evidence, query_id)
                ids.append(getattr(rule, "id", "?"))
            # D.3：休眠规则被正向证据再次印证 → 复活回活跃层
            self._maybe_reactivate(rule, query_id, evidence)
        return ids

    def _penalize(self, rules: List[Any], evidence: str,
                  query_id: Optional[str]) -> List[str]:
        ids = []
        for rule in rules:
            before = float(getattr(rule, "confidence", 0.5) or 0.5)
            self._bump_fail_count(rule)   # D.3：累计证伪次数（归档门槛信号）
            self._verify(rule, success=False, delta=self.penalty_delta)
            after = float(getattr(rule, "confidence", before))
            # 置信度已贴 0 时 verify 仍会计验证次数，但无实际衰减 → 不留无效日志
            if abs(after - before) > 1e-9:
                self._log(rule, ACT_PENALIZE, before, after, evidence, query_id)
            ids.append(getattr(rule, "id", "?"))
        return ids

    # ============================================================
    # D.3 生命周期状态机
    # ============================================================

    @staticmethod
    def _get_layer(rule: Any) -> str:
        meta = getattr(rule, "metadata", None)
        if not isinstance(meta, dict):
            return LAYER_ACTIVE
        layer = meta.get(_META_LIFECYCLE, LAYER_ACTIVE)
        return layer if layer in (LAYER_ACTIVE, LAYER_PROMOTED, LAYER_DORMANT, LAYER_ARCHIVE) \
            else LAYER_ACTIVE

    @staticmethod
    def _set_layer(rule: Any, layer: str) -> bool:
        meta = getattr(rule, "metadata", None)
        if not isinstance(meta, dict):
            return False
        meta[_META_LIFECYCLE] = layer
        return True

    @staticmethod
    def _bump_fail_count(rule: Any) -> None:
        """累计证伪次数（metadata.fail_count），供归档门槛使用"""
        meta = getattr(rule, "metadata", None)
        if isinstance(meta, dict):
            meta["fail_count"] = int(meta.get("fail_count", 0)) + 1

    def _maybe_reactivate(self, rule: Any, query_id: Optional[str],
                          evidence: str) -> bool:
        """休眠规则获正向证据 → 复活回 active（重置闲置计数），记日志"""
        if self._get_layer(rule) != LAYER_DORMANT:
            return False
        before_layer = LAYER_DORMANT
        self._set_layer(rule, LAYER_ACTIVE)
        meta = getattr(rule, "metadata", {})
        if isinstance(meta, dict):
            meta["idle_queries"] = 0
        conf = float(getattr(rule, "confidence", 0.5) or 0.5)
        self._log(rule, ACT_LC_REACTIVATE, conf, conf, evidence, query_id,
                  note="{0}->{1}".format(before_layer, LAYER_ACTIVE))
        self._note_mutation()
        return True

    def evolve(self, graph: Any, used_ids: Optional[List[str]] = None,
               query_id: Optional[str] = None) -> Dict[str, Any]:
        """
        生命周期推进（在一轮反馈/使用记录之后调用）：

        转移规则（保守、单向为主、可恢复）：
          - 归档安全网（最高优先）：任何非归档规则 confidence < ARCHIVE_CONF
            且 fail_count ≥ ARCHIVE_MIN_FAILS → archive（不物理删除，留档可恢复）；
          - active：confidence ≥ PROMOTE_CONF 且 verification_count ≥ 3 → promoted；
                    否则 confidence < DORMANT_CONF 或 连续 DORMANT_IDLE_QUERIES 轮
                    未被使用 → dormant；
          - promoted：固化层，不因闲置休眠；仅在触发归档安全网时归档；
          - dormant：未被反馈复活者，仅归档安全网可进一步转移；否则保持；
          - archive：终态，D.3 不自动复活（D.4/人工可恢复）。

        Args:
            used_ids: 本轮被触发的规则 ID 集合（来自 record_usage）；
                      非归档/非休眠的 active 规则若不在其中，闲置计数 +1。
                      None 表示纯维护调用，不做闲置递增。

        Returns:
            {"promoted": n, "dormant": n, "archived": n, "unchanged": n,
             "by_layer": {active, promoted, dormant, archive}, "transitions": [...]}
        """
        report = {"promoted": 0, "dormant": 0, "archived": 0, "unchanged": 0,
                  "by_layer": {LAYER_ACTIVE: 0, LAYER_PROMOTED: 0,
                               LAYER_DORMANT: 0, LAYER_ARCHIVE: 0},
                  "transitions": []}
        rules = getattr(graph, "rules", None) if graph is not None else None
        if not rules:
            return report

        used = set(used_ids or [])

        for rule in list(rules.values()):
            layer = self._get_layer(rule)
            conf = float(getattr(rule, "confidence", 0.5) or 0.5)
            vc = int(getattr(rule, "verification_count", 0) or 0)
            meta = getattr(rule, "metadata", {})
            fail_count = int(meta.get("fail_count", 0)) if isinstance(meta, dict) else 0

            # 1) 闲置计数：仅对 active 层、本轮未命中的规则递增（promoted 固化不计数）
            if used_ids is not None and layer == LAYER_ACTIVE \
                    and getattr(rule, "id", None) not in used:
                if isinstance(meta, dict):
                    meta["idle_queries"] = int(meta.get("idle_queries", 0)) + 1
            idle = int(meta.get("idle_queries", 0)) if isinstance(meta, dict) else 0

            # 2) 归档安全网（极低置信 + 反复证伪）
            if layer != LAYER_ARCHIVE and conf < ARCHIVE_CONF \
                    and fail_count >= ARCHIVE_MIN_FAILS:
                self._transition(rule, layer, LAYER_ARCHIVE, conf, query_id, report)
                continue

            # 3) 分层转移
            if layer == LAYER_ACTIVE:
                if conf >= PROMOTE_CONF and vc >= PROMOTE_MIN_VERIFICATIONS:
                    self._transition(rule, layer, LAYER_PROMOTED, conf, query_id, report)
                elif conf < DORMANT_CONF or idle >= DORMANT_IDLE_QUERIES:
                    self._transition(rule, layer, LAYER_DORMANT, conf, query_id, report)
                else:
                    report["unchanged"] += 1
            elif layer in (LAYER_PROMOTED, LAYER_DORMANT, LAYER_ARCHIVE):
                report["unchanged"] += 1
            else:
                report["unchanged"] += 1

        # 统计最终分层分布
        for rule in rules.values():
            report["by_layer"][self._get_layer(rule)] += 1
        return report

    def _transition(self, rule: Any, old_layer: str, new_layer: str,
                    conf: float, query_id: Optional[str], report: Dict[str, Any]) -> None:
        self._set_layer(rule, new_layer)
        action_map = {LAYER_PROMOTED: ACT_LC_PROMOTE, LAYER_DORMANT: ACT_LC_DORMANT,
                      LAYER_ARCHIVE: ACT_LC_ARCHIVE}
        self._log(rule, action_map.get(new_layer, new_layer), conf, conf,
                  EV_LIFECYCLE, query_id, note="{0}->{1}".format(old_layer, new_layer))
        key = {LAYER_PROMOTED: "promoted", LAYER_DORMANT: "dormant",
               LAYER_ARCHIVE: "archived"}.get(new_layer)
        if key:
            report[key] += 1
        report["transitions"].append({
            "rule_id": getattr(rule, "id", "?"),
            "from": old_layer, "to": new_layer, "confidence": round(conf, 4)})
        self._note_mutation()

    def _note_mutation(self) -> None:
        """生命周期变更也计入落盘节流（保证休眠/归档/固化结果被持久化）"""
        self._events_total += 1
        self._events_since_save += 1

    @staticmethod
    def _verify(rule: Any, success: bool, delta: float) -> None:
        """优先走 Rule.verify（累计 verification_count）；鸭子类型兜底直改置信度"""
        if hasattr(rule, "verify") and callable(rule.verify):
            try:
                rule.verify(success=success, delta=delta)
                return
            except Exception:
                pass
        cur = float(getattr(rule, "confidence", 0.5) or 0.5)
        rule.confidence = min(1.0, cur + delta) if success else max(0.0, cur - delta * 2)

    def _log(self, rule: Any, action: str, before: float, after: float,
             evidence: str, query_id: Optional[str], note: str = "") -> None:
        self._log_seq += 1
        if action in (ACT_REINFORCE, ACT_PENALIZE):
            self._events_total += 1
            self._events_since_save += 1
        entry = {
            "seq": self._log_seq,
            "ts": time.time(),
            "rule_id": getattr(rule, "id", "?"),
            "formal": str(getattr(rule, "formal_expression", "") or ""),
            "action": action,
            "conf_before": round(before, 6),
            "conf_after": round(after, 6),
            "delta": round(after - before, 6),
            "evidence": evidence,
            "query_id": query_id,
        }
        if note:
            entry["note"] = note
        self.evolution_log.append(entry)
        if len(self.evolution_log) > MAX_LOG_ENTRIES:
            del self.evolution_log[:len(self.evolution_log) - MAX_LOG_ENTRIES]

    @staticmethod
    def _index_graph(graph: Any):
        """构建 formal→rule / id→rule 双索引（图缺失返回空）"""
        by_formal: Dict[str, Any] = {}
        by_id: Dict[str, Any] = {}
        rules = getattr(graph, "rules", None) if graph is not None else None
        if not rules:
            return by_formal, by_id
        for rule in rules.values():
            rid = getattr(rule, "id", None)
            if rid:
                by_id[rid] = rule
            formal = _norm(getattr(rule, "formal_expression", ""))
            if formal:
                by_formal[formal] = rule
        return by_formal, by_id

    @staticmethod
    def _locate_rule(verdict: Dict[str, Any],
                     rules_by_formal: Dict[str, Any],
                     rules_by_id: Dict[str, Any]) -> Optional[Any]:
        """裁决条目 → 图规则：formal 归一化优先，ID 兜底"""
        formal = _norm(verdict.get("formal", ""))
        if formal and formal in rules_by_formal:
            return rules_by_formal[formal]
        rid = verdict.get("rule_id")
        if rid and rid in rules_by_id:
            return rules_by_id[rid]
        return None

    @staticmethod
    def _trace_rule_ids(trace: Any) -> List[str]:
        """
        从 ReasoningTrace（对象或 to_dict 字典）提取被触发规则 ID：
        每步 rule_id（兼容 rule_used）+ chain 链上规则，去重保序，滤空。
        """
        if trace is None:
            return []
        steps = None
        if isinstance(trace, dict):
            steps = trace.get("steps")
        else:
            steps = getattr(trace, "steps", None)
        if not steps:
            return []
        ids: List[str] = []
        seen: Set[str] = set()

        def _add(rid):
            if rid and rid not in seen:
                seen.add(rid)
                ids.append(str(rid))

        for step in steps:
            if isinstance(step, dict):
                _add(step.get("rule_id") or step.get("rule_used"))
                for rid in step.get("chain", []) or []:
                    _add(rid)
            else:
                _add(getattr(step, "rule_id", None) or getattr(step, "rule_used", None))
                for rid in getattr(step, "chain", []) or []:
                    _add(rid)
        return ids

    def _target_rules(self, graph: Any, trace_ids: List[str],
                      evidence_vars: Optional[Set[str]]) -> List[Any]:
        """
        奖惩目标规则：trace 触发规则 ∪ 输出变量被证据覆盖的规则（去重保序）。
        evidence_vars 为 None 时仅用 trace（自洽通道：无变量级证据，不扩大连坐）。
        """
        rules = getattr(graph, "rules", {}) or {}
        targets: List[Any] = []
        seen: Set[str] = set()

        def _add(rule):
            rid = getattr(rule, "id", None)
            if rid and rid not in seen:
                seen.add(rid)
                targets.append(rule)

        for rid in trace_ids:
            if rid in rules:
                _add(rules[rid])

        if evidence_vars:
            for rule in rules.values():
                outputs = getattr(rule, "outputs", []) or []
                if any(_concept_match(str(o), evidence_vars) for o in outputs):
                    _add(rule)
        return targets


# ============================================================
# 自测入口
# ============================================================

if __name__ == "__main__":
    import os as _os
    import sys as _sys
    import tempfile as _tf
    _proj_root = _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
    if _proj_root not in _sys.path:
        _sys.path.insert(0, _proj_root)
    from elr_sellm.core.deep_reasoning_abstractions import Rule, RuleGraph, RuleType, RuleSource
    from elr_sellm.core.deep_reasoning_rule_store import RuleStore

    g = RuleGraph()
    weak = Rule(id="EXG-00001", type=RuleType.RELATION, name="弱关联",
                formal_expression="rel(气温, 销量)", inputs=["气温"], outputs=["销量"],
                source=RuleSource.EXTRACTED, confidence=0.45, metadata={"weak": True})
    strong = Rule(id="EXG-00002", type=RuleType.THEOREM, name="下雨湿",
                  formal_expression="imp(下雨, 地面湿)", inputs=["下雨"], outputs=["地面湿"],
                  source=RuleSource.EXTRACTED, confidence=0.70)
    g.add_rule(weak)
    g.add_rule(strong)

    mgr = RuleEvolutionManager()
    # 一轮 consensus + 弱规则晋升
    report = mgr.apply_pipeline_feedback(
        g,
        {"rule_verdicts": [
            {"rule_id": "BATCH-1", "formal": "rel(气温, 销量)", "weak": True,
             "action": "promote", "supported_by": ["销量"], "suggested_confidence": 0.65},
            {"rule_id": "BATCH-2", "formal": "imp(下雨, 地面湿)", "weak": False,
             "action": "verified", "suggested_confidence": 0.75}],
         "cross_validation": {"status": "consensus",
                              "matched": [{"var": "销量", "sim_var": "销量", "agree": True}],
                              "conflicts": []}},
        trace={"steps": [{"rule_id": "EXG-00001", "chain": ["EXG-00002"]}]},
        query_id="selftest")
    print("feedback applied:", report["applied"], "| changed:", report["rules_changed"])
    print("weak conf:", weak.confidence, "| strong conf:", strong.confidence,
          "| weak verifications:", weak.verification_count)
    # 自洽严重问题 → 衰减
    fb = mgr.apply_coherence_feedback(
        g, {"severity_max": "CRITICAL"},
        trace={"steps": [{"rule_id": "EXG-00002", "chain": []}]})
    print("coherence CRITICAL penalized:", fb["coherence"]["penalized"],
          "| strong conf after:", strong.confidence)
    # 节流落盘 + 重载合并
    store = RuleStore(path=_os.path.join(_tf.gettempdir(), "_evo_selftest.json"))
    saved = mgr.persist_if_needed(store, g, force=True)
    g2 = RuleGraph()
    merge = mgr.merge_loaded_graph(g2, store.load())
    print("saved:", saved["ok"], "| merge:", merge,
          "| reloaded weak conf:", g2.rules["EXG-00001"].confidence)
    print("summary:", mgr.get_summary())
