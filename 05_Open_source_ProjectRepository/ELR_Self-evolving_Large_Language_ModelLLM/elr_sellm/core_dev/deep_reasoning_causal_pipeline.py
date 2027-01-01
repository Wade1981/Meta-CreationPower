# -*- coding: utf-8 -*-
"""
ELR-SELLM 右脑深度推理架构 · Phase B.4
因果推演管线（Causal Pipeline）——三引擎整合编排层

把 Phase B.1（因果推演头）/ B.2（内源演化模拟器）/ B.3（规律抽取管线）
三个独立引擎的产出整合成一条可交叉验证的因果推演管线：

  L1 抽取（B.3）──规则入图──▶ 因果头规则图（B.1）
                                  │
                                  ▼ reason()
                          因果结论（定性演绎）
  L2 仿真（B.2）──run_simulation──▶ 演化快照（定量趋势）
                                  │
              ┌───────────────────┴───────────────────┐
              ▼            交叉验证（本模块）           ▼
        共识/矛盾/域独立判定 + 双轨置信度融合 + 弱规则升降级建议

设计原则：
  - 编排层不 import 三引擎具体类，全部鸭子类型/依赖注入，可独立单测（注入 Mock）；
  - 缺失可见（D-01）：任一引擎缺失走单轨/无轨语义，融合置信度不拿默认常数填满；
  - 纯函数式判定：交叉验证与规则裁决只给结论与建议，不偷偷改引擎内部状态；
  - 引擎实际调用与计数埋点仍由右脑 _call_deep_engine 负责，本模块只在
    reason() 之前做「规则入图」增强、在 reason() 之后做「结果交叉验证」。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-04
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

try:
    from elr_sellm.core_dev.deep_reasoning_abstractions import Rule, RuleSource
except (ImportError, OSError):
    try:
        from deep_reasoning_abstractions import Rule, RuleSource
    except (ImportError, OSError):
        Rule = RuleSource = None


# ============================================================
# 常量
# ============================================================

_INJECTED_ID_PREFIX = "EXG-"   # 入图规则全局唯一 ID 前缀（EXtracted & injected into Graph）

# 融合置信度权重（双轨齐备时）
_W_CAUSAL = 0.6
_W_SIM = 0.4
_SIM_SCORE_CONVERGED = 0.85    # 仿真收敛 → 该轨得分
_SIM_SCORE_UNSTABLE = 0.55     # 仿真未收敛 → 该轨得分
_CONSENSUS_BONUS = 0.10        # 双轨共识奖励
_CONFLICT_PENALTY = 0.70       # 双轨矛盾降权系数
_WEAK_PROMOTE_DELTA = 0.20     # 弱规则被印证后的升级步长
_WEAK_PROMOTE_CAP = 0.90       # 升级置信度上限


class CausalPipeline:
    """
    因果推演管线整合器（B.4）

    用法（右脑 S4）：
        pipeline = CausalPipeline()
        # L1 抽取后、L2 reason 前：把抽取规则注入因果头规则图
        inj = pipeline.inject_rules_into_head(causal_engine, extracted_rules)
        # L2 reason + simulation 之后：交叉验证
        report = pipeline.integrate(raw_text, topic, extracted_rules,
                                    causal_result, simulation_result)
    """

    def __init__(self) -> None:
        self._injected_seq = 0          # 入图规则全局自增序号（跨查询唯一）
        self.last_report: Optional[Dict[str, Any]] = None

    # ============================================================
    # 1) L1 规则入图（reason 之前调用）
    # ============================================================

    def inject_rules_into_head(self, causal_engine: Any, rules: List[Any]) -> Dict[str, Any]:
        """
        把 B.3 抽取的规则注入因果头的规则图（鸭子类型，不污染、可幂等）。

        - 仅当 causal_engine 暴露 .rule_graph 且具备 add_rule/rules 时生效
          （真实 CausalReasoningHead 生效；Mock/未装载引擎安全跳过）；
        - 以 formal_expression 去重：图中已存在同形规则则跳过（跨查询幂等）；
        - 入图规则重写全局唯一 ID（EXG-xxxxx），避免与内置规则/批次 ID 冲突。

        Returns:
            {"injected": n, "skipped_dup": n, "graph_size": n, "applied": bool}
        """
        stats = {"injected": 0, "skipped_dup": 0, "graph_size": 0, "applied": False}
        if causal_engine is None or not rules:
            return stats
        graph = getattr(causal_engine, "rule_graph", None)
        if graph is None or not hasattr(graph, "add_rule") or not hasattr(graph, "rules"):
            return stats  # Mock 引擎或非标准引擎：不入图

        # 图中已有形式化表达式集合（幂等去重）
        existing = set()
        for r in graph.rules.values():
            expr = getattr(r, "formal_expression", None) or getattr(r, "formal_expr", None)
            if expr:
                existing.add(self._norm(expr))

        stats["applied"] = True
        for rule in rules:
            expr = getattr(rule, "formal_expression", None)
            if not expr:
                continue
            if self._norm(expr) in existing:
                stats["skipped_dup"] += 1
                continue
            cloned = self._clone_with_unique_id(rule)
            if cloned is None:
                continue
            try:
                ok = graph.add_rule(cloned)
            except Exception:
                ok = False
            if ok:
                stats["injected"] += 1
                existing.add(self._norm(expr))
            else:
                stats["skipped_dup"] += 1

        # 重建依赖边（若图提供）
        if hasattr(graph, "build_dependency_edges"):
            try:
                graph.build_dependency_edges()
            except Exception:
                pass
        stats["graph_size"] = len(graph.rules)
        return stats

    def _clone_with_unique_id(self, rule: Any) -> Optional[Any]:
        """克隆规则并赋予全局唯一 ID（dataclass 替换）"""
        if Rule is None:
            return None
        try:
            import dataclasses
            self._injected_seq += 1
            new_id = "{0}{1:05d}".format(_INJECTED_ID_PREFIX, self._injected_seq)
            cloned = dataclasses.replace(
                rule,
                id=new_id,
                source=getattr(rule, "source", None) or RuleSource.EXTRACTED,
            )
            meta = dict(getattr(cloned, "metadata", {}) or {})
            meta["injected_by_pipeline"] = True
            cloned.metadata = meta
            return cloned
        except Exception:
            return None

    @staticmethod
    def _norm(expr: str) -> str:
        return re.sub(r"\s+", "", expr)

    # ============================================================
    # 2) 交叉验证（reason + simulation 之后调用）
    # ============================================================

    def cross_validate(
        self,
        causal_result: Optional[Dict[str, Any]],
        simulation_result: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """
        因果演绎（定性）× 内源演化仿真（定量）交叉验证。

        Returns:
            {
              "status": "consensus"|"conflict"|"independent"|"single_track"|"none",
              "matched": [ {var, causal_direction, sim_trend, agree} ],
              "conflicts": [ ... ],
              "causal_confidence": float, "sim_score": float,
              "fused_confidence": float,
              "tracks": ["causal"?, "simulation"?],
            }
        """
        has_causal = bool(causal_result and causal_result.get("conclusions"))
        has_sim = bool(simulation_result and simulation_result.get("snapshots"))

        causal_conf = float(causal_result.get("confidence", 0.0) or 0.0) if causal_result else 0.0
        sim_score = self._sim_track_score(simulation_result) if has_sim else 0.0

        tracks: List[str] = []
        if has_causal:
            tracks.append("causal")
        if has_sim:
            tracks.append("simulation")

        matched: List[Dict[str, Any]] = []
        conflicts: List[Dict[str, Any]] = []

        if has_causal and has_sim:
            causal_dirs = self._causal_directions(causal_result)
            sim_trends = self._sim_trends(simulation_result)
            for var, direction in causal_dirs.items():
                sim_var = self._match_var(var, sim_trends.keys())
                if sim_var is None:
                    continue
                trend = sim_trends[sim_var]
                agree = self._direction_agree(direction, trend)
                item = {
                    "var": var, "sim_var": sim_var,
                    "causal_direction": direction, "sim_trend": trend,
                    "agree": agree,
                }
                matched.append(item)
                if not agree:
                    conflicts.append(item)

        # ---- 状态判定 + 融合置信度（缺失可见，不拿常数填满） ----
        if not has_causal and not has_sim:
            status, fused = "none", 0.0
        elif has_causal and has_sim:
            if conflicts:
                status = "conflict"
            elif matched:
                status = "consensus"
            else:
                status = "independent"   # 双轨齐备但作用域不相交（域独立，各自成立）
            fused = _W_CAUSAL * causal_conf + _W_SIM * sim_score
            if status == "consensus":
                fused = min(1.0, fused + _CONSENSUS_BONUS)
            elif status == "conflict":
                fused = fused * _CONFLICT_PENALTY
        else:
            status = "single_track"
            fused = causal_conf if has_causal else sim_score

        return {
            "status": status,
            "matched": matched,
            "conflicts": conflicts,
            "causal_confidence": round(causal_conf, 4),
            "sim_score": round(sim_score, 4),
            "fused_confidence": round(fused, 4),
            "tracks": tracks,
        }

    @staticmethod
    def _sim_track_score(simulation_result: Dict[str, Any]) -> float:
        """仿真轨得分：收敛稳态→高分；未收敛→中分（缺失可见，不给满分也不给0）"""
        converged = bool(simulation_result.get("convergence", False))
        return _SIM_SCORE_CONVERGED if converged else _SIM_SCORE_UNSTABLE

    @staticmethod
    def _causal_directions(causal_result: Dict[str, Any]) -> Dict[str, str]:
        """
        提取因果结论方向：var -> "up"/"down"
        True/正向数值 → up；False/not_前缀/负向 → down

        容错：conclusions 元素既支持真实 B.1 的 dict（{conclusion,value}），
        也支持简化桩/旧契约的裸字符串（整体视为正向结论变量）。
        """
        dirs: Dict[str, str] = {}
        for c in causal_result.get("conclusions", []):
            if isinstance(c, dict):
                var = str(c.get("conclusion", "")).strip()
                val = c.get("value")
            else:
                var, val = str(c).strip(), True
            if not var:
                continue
            if var.startswith("not_"):
                dirs[var[4:]] = "down"
                continue
            if val is False:
                dirs[var] = "down"
            elif isinstance(val, (int, float)) and not isinstance(val, bool):
                dirs[var] = "up" if val > 0 else "down"
            else:
                # True / 非空字符串 / 其它成立值 → 正向
                dirs[var] = "up" if val is not False else "down"
        return dirs

    @staticmethod
    def _sim_trends(simulation_result: Dict[str, Any]) -> Dict[str, str]:
        """仿真变量趋势：末态相对初态 up/down/stable"""
        snaps = simulation_result.get("snapshots", [])
        trends: Dict[str, str] = {}
        if len(snaps) < 2:
            # 只有末态（含 initial/final）：用 initial_state vs final_state
            init = simulation_result.get("initial_state") or {}
            final = simulation_result.get("final_state") or (snaps[-1] if snaps else {})
        else:
            init, final = snaps[0], snaps[-1]
        for var, fv in final.items():
            iv = init.get(var)
            if isinstance(fv, (int, float)) and isinstance(iv, (int, float)):
                if fv > iv + 1e-9:
                    trends[var] = "up"
                elif fv < iv - 1e-9:
                    trends[var] = "down"
                else:
                    trends[var] = "stable"
            else:
                trends[var] = "stable"
        return trends

    @staticmethod
    def _match_var(var: str, sim_vars) -> Optional[str]:
        """因果变量 ↔ 仿真变量匹配：精确相等优先，其次双向子串（中文/ASCII 均安全）"""
        if var in sim_vars:
            return var
        for sv in sim_vars:
            if len(var) >= 2 and (var in sv or sv in var):
                return sv
        return None

    @staticmethod
    def _direction_agree(causal_dir: str, sim_trend: str) -> bool:
        """方向一致性：up↔up/down↔down 一致；stable 视为不冲突也不印证（算不一致→保守）"""
        if sim_trend == "stable":
            return False
        return causal_dir == sim_trend

    # ============================================================
    # 3) 弱规则升降级裁决
    # ============================================================

    def adjudicate_rules(
        self,
        rules: List[Any],
        causal_result: Optional[Dict[str, Any]],
        simulation_result: Optional[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """
        对抽取规则做印证裁决（只给建议，不改规则）：

        - 弱关联（metadata.weak=True，B.3 统计路 rel）：
            被因果结论或仿真变量印证 → promote（建议置信度 +0.20）；否则 hold；
        - 强规则（模板/LLM 的 imp/def/op）：
            输出变量被因果演绎触发 → verified（建议确认，可交 Rule.verify 升置信）；
            否则 unchanged。

        Returns:
            [ {rule_id, formal, weak, action, supported_by, suggested_confidence} ]
        """
        evidence = self._evidence_vars(causal_result, simulation_result)
        verdicts: List[Dict[str, Any]] = []
        for rule in rules:
            formal = getattr(rule, "formal_expression", "") or ""
            weak = bool(getattr(rule, "metadata", {}).get("weak", False))
            concepts = list(getattr(rule, "inputs", []) or []) + list(getattr(rule, "outputs", []) or [])
            hits = sorted({c for c in concepts if self._concept_evidenced(c, evidence)})

            base_conf = float(getattr(rule, "confidence", 0.5) or 0.5)
            if weak:
                if hits:
                    action = "promote"
                    suggested = min(_WEAK_PROMOTE_CAP, base_conf + _WEAK_PROMOTE_DELTA)
                else:
                    action = "hold"
                    suggested = base_conf
            else:
                out_hits = [o for o in (getattr(rule, "outputs", []) or []) if self._concept_evidenced(o, evidence)]
                if out_hits:
                    action = "verified"
                    suggested = min(1.0, base_conf + 0.05)
                else:
                    action = "unchanged"
                    suggested = base_conf

            verdicts.append({
                "rule_id": getattr(rule, "id", "?"),
                "formal": formal,
                "weak": weak,
                "action": action,
                "supported_by": hits,
                "suggested_confidence": round(suggested, 4),
            })
        return verdicts

    @staticmethod
    def _evidence_vars(causal_result, simulation_result) -> set:
        """印证变量集合：因果结论变量 ∪ 仿真末态变量"""
        ev: set = set()
        if causal_result:
            for c in causal_result.get("conclusions", []):
                # 容错：conclusions 元素为 dict（真实B.1）或裸字符串（简化桩）
                var = str(c.get("conclusion", "")).strip() if isinstance(c, dict) else str(c).strip()
                if var:
                    ev.add(var[4:] if var.startswith("not_") else var)
            ev.update(causal_result.get("facts_used", {}).keys())
        if simulation_result:
            final = simulation_result.get("final_state") or {}
            ev.update(final.keys())
            for snap in simulation_result.get("snapshots", [])[-1:]:
                ev.update(snap.keys())
        return ev

    @staticmethod
    def _concept_evidenced(concept: str, evidence: set) -> bool:
        if concept in evidence:
            return True
        for e in evidence:
            if len(concept) >= 2 and (concept in e or e in concept):
                return True
        return False

    # ============================================================
    # 4) 整合报告总入口
    # ============================================================

    def integrate(
        self,
        text: str,
        topic: str,
        extracted_rules: Optional[List[Any]],
        causal_result: Optional[Dict[str, Any]],
        simulation_result: Optional[Dict[str, Any]],
        injection_stats: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        汇总三引擎产出为一份管线报告（纯读，不产生副作用）。
        """
        rules = extracted_rules or []
        cross = self.cross_validate(causal_result, simulation_result)
        verdicts = self.adjudicate_rules(rules, causal_result, simulation_result)

        promoted = [v for v in verdicts if v["action"] == "promote"]
        verified = [v for v in verdicts if v["action"] == "verified"]

        report = {
            "topic": topic,
            "rules_extracted": len(rules),
            "rules_injected": (injection_stats or {}).get("injected", 0),
            "injection": injection_stats or {},
            "causal": {
                "available": bool(causal_result),
                "mode": (causal_result or {}).get("mode"),
                "confidence": (causal_result or {}).get("confidence", 0.0),
                "n_conclusions": len((causal_result or {}).get("conclusions", [])),
                "note": (causal_result or {}).get("note"),
            },
            "simulation": {
                "available": bool(simulation_result),
                "domain": (simulation_result or {}).get("domain"),
                "converged": bool((simulation_result or {}).get("convergence", False)),
                "track_branch": (simulation_result or {}).get("track_branch"),
                "steps": (simulation_result or {}).get("total_steps"),
            },
            "cross_validation": cross,
            "rule_verdicts": verdicts,
            "weak_promoted": len(promoted),
            "strong_verified": len(verified),
            "fused_confidence": cross["fused_confidence"],
            "summary": self._build_summary(cross, len(rules), len(promoted), len(verified)),
        }
        self.last_report = report
        return report

    @staticmethod
    def _build_summary(cross: Dict[str, Any], n_rules: int, n_promoted: int, n_verified: int) -> str:
        status_cn = {
            "consensus": "因果演绎与演化仿真相互印证（共识）",
            "conflict": "因果演绎与演化仿真结论冲突（已降权，待复核）",
            "independent": "因果与仿真双轨齐备但作用域独立（域独立，各自成立）",
            "single_track": "仅单轨产出（另一轨缺失/未触发）",
            "none": "因果与仿真双轨均无产出",
        }.get(cross["status"], cross["status"])
        parts = [status_cn, "融合置信度={0:.2f}".format(cross["fused_confidence"])]
        if n_rules:
            parts.append("抽取规则{0}条".format(n_rules))
        if n_promoted:
            parts.append("弱关联升级{0}条".format(n_promoted))
        if n_verified:
            parts.append("强规则印证{0}条".format(n_verified))
        return "；".join(parts)


# ============================================================
# 自测入口
# ============================================================

if __name__ == "__main__":
    # 用最小桩演示管线数据流（真实引擎由右脑注入）
    class _StubGraph:
        def __init__(self):
            self.rules = {}
        def add_rule(self, r):
            if r.id in self.rules:
                return False
            self.rules[r.id] = r
            return True
        def build_dependency_edges(self):
            return 0

    class _StubHead:
        def __init__(self):
            self.rule_graph = _StubGraph()

    pipe = CausalPipeline()
    print("[stub] 入图:", pipe.inject_rules_into_head(_StubHead(), []) if False else "需真实Rule")
    print("[stub] 交叉验证(双轨共识):",
          pipe.cross_validate(
              {"conclusions": [{"conclusion": "price", "value": 1.2}], "confidence": 0.9},
              {"snapshots": [{"price": 1.0}, {"price": 1.3}], "final_state": {"price": 1.3},
               "initial_state": {"price": 1.0}, "convergence": True},
          )["status"])
    print("[stub] 交叉验证(无轨):", pipe.cross_validate(None, None)["status"])
