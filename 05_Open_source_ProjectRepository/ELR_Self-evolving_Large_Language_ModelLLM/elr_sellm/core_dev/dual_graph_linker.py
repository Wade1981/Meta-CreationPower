# -*- coding: utf-8 -*-
"""
ELR-SELLM 右脑深度推理架构 · Phase C.4
语义↔规则双图联动桥接器（Dual-Graph Linker）—— NeighborhoodManager × RuleGraph

职责（架构报告 §5.2 三条联动）：
  1) 语义→规则（共现提示）：NeighborhoodManager 中 co_occurrence_count 强信号词对
     （> min_count，报告取 10）→ 作为规律抽取的「强关联提示」，供右脑优先尝试
     建立该词对的 RELATION 规则。**只产提示、不自动入图**（安全侧优先，弱关联须经
     B.3 抽取 + D.2 验证，呼应 D-04 宁可漏学不可学坏）。
  2) 规则→语义（依赖边同步）：RuleGraph 的 provides_input 依赖边 → 同步到
     NeighborhoodManager 建立 operation_shared 邻域边，加速左脑置信度邻域传播。
  3) 置信联动：左脑 propagate_confidence 后，对高置信度词，name/formal 命中该词的
     规则 confidence 按 LINK_FACTOR(0.3) 系数联动提升（仅提升、钳 [0,1]、归档规则不动）。

设计要点：
  - 支撑组件（非五引擎槽位），try-import 挂载右脑；
  - 纯标准库 + 鸭子类型：neighborhood 与 rule_graph 均按真实属性访问，缺失即降级；
  - 全部方法不抛异常出边界，返回结构化 note；
  - 幂等：依赖边重复同步不重复计数；邻域 _add_edge 覆盖写。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-06
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

# 哨兵：区分「未传参」与「显式 None（测降级路径）」
_AUTO = object()

# 强共现提示阈值（报告 §5.2：co_occurrence_count > 10）
DEFAULT_STRONG_COOCCUR = 10
# 置信联动系数（报告 §5.2：0.3）
LINK_FACTOR = 0.3
# 依赖边同步的邻域边强度
DEP_EDGE_STRENGTH = 0.7
# 联动提升的规则置信度上限
CONF_CEIL = 1.0
CONF_FLOOR = 0.0


class DualGraphLinker:
    """
    双图联动桥接器。

    用法：
        linker = DualGraphLinker(neighborhood=nm)     # 注入邻域管理器
        linker.sync_rule_edges(rule_graph)            # 规则依赖边 → 邻域边
        hints = linker.get_cooccurrence_hints()       # 强共现词对提示
        recs  = linker.link_confidence("偶数", 0.2, rule_graph)  # 词→规则置信联动
    """

    def __init__(self, neighborhood: Any = _AUTO,
                 strong_cooccur: int = DEFAULT_STRONG_COOCCUR,
                 link_factor: float = LINK_FACTOR) -> None:
        self._neighborhood = None if neighborhood is _AUTO else neighborhood
        self.strong_cooccur = int(strong_cooccur)
        self.link_factor = float(link_factor)
        self.last_note: str = "not_run"
        # 累计统计
        self.total_edges_synced: int = 0
        self.total_conf_links: int = 0

    # ------------------------------------------------------------
    # 邻域管理器注入
    # ------------------------------------------------------------

    def attach_neighborhood(self, neighborhood: Any) -> None:
        """显式注入/更换/清除（传 None）邻域管理器"""
        self._neighborhood = neighborhood

    @staticmethod
    def _has_neighborhood(obj: Any) -> bool:
        return obj is not None and hasattr(obj, "neighborhoods") and \
            hasattr(obj, "co_occurrence_counts")

    # ------------------------------------------------------------
    # 规则图访问（鸭子类型）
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
    def _field(obj: Any, name: str, default: Any = None) -> Any:
        if isinstance(obj, dict):
            return obj.get(name, default)
        return getattr(obj, name, default)

    def _rule_label(self, rule: Any) -> str:
        """规则在邻域图中的代表节点：优先中文 name，回退 id"""
        name = str(self._field(rule, "name", "") or "").strip()
        if name:
            return name
        return str(self._field(rule, "id",
                               self._field(rule, "rule_id", "")) or "").strip()

    @staticmethod
    def _lifecycle(rule: Any) -> str:
        meta = DualGraphLinker._field(rule, "metadata", {}) or {}
        if isinstance(meta, dict):
            return meta.get("lifecycle", "active")
        return "active"

    # ------------------------------------------------------------
    # 联动 1：语义→规则（强共现提示，只读不写规则图）
    # ------------------------------------------------------------

    def get_cooccurrence_hints(self, min_count: Optional[int] = None
                               ) -> List[Dict[str, Any]]:
        """
        提取强共现词对（co_occurrence_count > min_count），作为规律抽取提示。

        Returns:
            [{"word_a": str, "word_b": str, "count": int}, ...] 按 count 降序
        """
        threshold = self.strong_cooccur if min_count is None else int(min_count)
        nm = self._neighborhood
        if not self._has_neighborhood(nm):
            return []
        counts = getattr(nm, "co_occurrence_counts", {}) or {}
        hints: List[Dict[str, Any]] = []
        for key, cnt in counts.items():
            try:
                a, b = key[0], key[1]
            except (IndexError, TypeError):
                continue
            # 报告原文：co_occurrence_count > 10（严格大于）
            if int(cnt) > threshold:
                hints.append({"word_a": a, "word_b": b, "count": int(cnt)})
        hints.sort(key=lambda h: h["count"], reverse=True)
        return hints

    # ------------------------------------------------------------
    # 联动 2：规则→语义（provides_input 依赖边 → operation_shared 邻域边）
    # ------------------------------------------------------------

    def sync_rule_edges(self, rule_graph: Any) -> Dict[str, Any]:
        """
        把 RuleGraph 的 provides_input 依赖边同步为邻域 operation_shared 边。

        Returns:
            {"ok": bool, "note": str, "synced": int, "skipped": int,
             "edges": [(label_a, label_b), ...]}
        """
        report: Dict[str, Any] = {"ok": False, "note": "", "synced": 0,
                                  "skipped": 0, "edges": []}
        try:
            nm = self._neighborhood
            if not self._has_neighborhood(nm):
                report["note"] = "no_neighborhood"
                report["ok"] = True
                self.last_note = report["note"]
                return report

            rules = self._iter_rules(rule_graph)
            if not rules:
                report["note"] = "empty_rule_graph"
                report["ok"] = True
                self.last_note = report["note"]
                return report

            label_by_id: Dict[str, str] = {}
            for r in rules:
                rid = str(self._field(r, "id",
                                      self._field(r, "rule_id", "")) or "")
                label = self._rule_label(r)
                if rid and label:
                    label_by_id[rid] = label

            edges = self._field(rule_graph, "edges", []) or []
            for edge in edges:
                try:
                    src_id, tgt_id = edge[0], edge[1]
                    rel = edge[2] if len(edge) > 2 else "provides_input"
                except (IndexError, TypeError):
                    report["skipped"] += 1
                    continue
                # 仅同步 provides_input 依赖边
                if "provides" not in str(rel):
                    continue
                label_a = label_by_id.get(str(src_id))
                label_b = label_by_id.get(str(tgt_id))
                if not label_a or not label_b or label_a == label_b:
                    report["skipped"] += 1
                    continue
                # 幂等：邻域已存在则不重复计数
                already = label_b in nm.neighborhoods.get(label_a, {})
                try:
                    add_edge = getattr(nm, "_add_edge", None) or \
                        getattr(nm, "add_neighborhood", None)
                    if add_edge is None:
                        report["skipped"] += 1
                        continue
                    if hasattr(nm, "_add_edge"):
                        nm._add_edge(label_a, label_b, "operation_shared",
                                     DEP_EDGE_STRENGTH)
                    else:
                        nm.add_neighborhood(label_a, [label_b],
                                            "operation_shared", DEP_EDGE_STRENGTH)
                except Exception:
                    report["skipped"] += 1
                    continue
                report["edges"].append((label_a, label_b))
                if not already:
                    report["synced"] += 1
                    self.total_edges_synced += 1

            report["ok"] = True
            report["note"] = "sync_done"
            self.last_note = report["note"]
        except Exception as e:
            report["note"] = "sync_failed: {0}: {1}".format(type(e).__name__, e)
            self.last_note = report["note"]
        return report

    # ------------------------------------------------------------
    # 联动 3：置信联动（高置信词 → 相关规则 confidence 提升）
    # ------------------------------------------------------------

    def link_confidence(self, word: str, delta: float,
                        rule_graph: Any) -> Dict[str, Any]:
        """
        左脑词置信度变化后，联动提升 name/formal 命中该词的规则置信度。

        - 仅当 delta>0（提升）时联动，负向不连坐规则；
        - 归档（archive）规则不联动；
        - 规则新置信 = clamp(old + delta*link_factor, 0, 1)，仅升不降。

        Returns:
            {"ok": bool, "note": str, "linked": int,
             "records": [{"rule_id","name","old","new","delta"}, ...]}
        """
        report: Dict[str, Any] = {"ok": False, "note": "", "linked": 0,
                                  "records": []}
        try:
            word = str(word or "").strip()
            if not word:
                report["note"] = "empty_word"
                report["ok"] = True
                return report
            if delta <= 0:
                # 负向变化不连坐规则（安全侧优先，避免一次误判压低内源规则）
                report["note"] = "non_positive_delta_skipped"
                report["ok"] = True
                return report

            rules = self._iter_rules(rule_graph)
            if not rules:
                report["note"] = "empty_rule_graph"
                report["ok"] = True
                return report

            boost = delta * self.link_factor
            for r in rules:
                if self._lifecycle(r) == "archive":
                    continue
                name = str(self._field(r, "name", "") or "")
                formal = str(self._field(r, "formal_expression",
                                         self._field(r, "formal_expr", "")) or "")
                # 词命中规则名（子串）；formal 为符号式不含中文，仅在词为 ASCII 符号时辅助匹配
                hit = (word in name) or (word.isascii() and word and word in formal)
                if not hit:
                    continue
                old_conf = float(self._field(r, "confidence", 0.0) or 0.0)
                new_conf = max(old_conf, min(CONF_CEIL, old_conf + boost))
                if new_conf > old_conf + 1e-9:
                    try:
                        r.confidence = round(new_conf, 6)
                    except Exception:
                        continue
                    report["records"].append({
                        "rule_id": str(self._field(r, "id",
                                                   self._field(r, "rule_id", ""))),
                        "name": name,
                        "old": round(old_conf, 6),
                        "new": round(new_conf, 6),
                        "delta": round(new_conf - old_conf, 6),
                    })
                    report["linked"] += 1
                    self.total_conf_links += 1

            report["ok"] = True
            report["note"] = "link_done"
            self.last_note = report["note"]
        except Exception as e:
            report["note"] = "link_failed: {0}: {1}".format(type(e).__name__, e)
            self.last_note = report["note"]
        return report

    # ------------------------------------------------------------
    # 一站式同步（右脑 S4/S5 钩子调用）
    # ------------------------------------------------------------

    def sync(self, rule_graph: Any) -> Dict[str, Any]:
        """规则图 → 邻域边同步 + 收集强共现提示（不改规则图）"""
        edge_report = self.sync_rule_edges(rule_graph)
        hints = self.get_cooccurrence_hints()
        return {
            "edge_sync": edge_report,
            "cooccurrence_hints": hints,
            "hint_count": len(hints),
        }

    def get_summary(self) -> Dict[str, Any]:
        return {
            "neighborhood_attached": self._has_neighborhood(self._neighborhood),
            "strong_cooccur": self.strong_cooccur,
            "link_factor": self.link_factor,
            "total_edges_synced": self.total_edges_synced,
            "total_conf_links": self.total_conf_links,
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

    class _Edge:
        def __init__(self, wa, wb, rt="co_occurrence", strength=0.5):
            self.word_a, self.word_b = wa, wb
            self.relation_type, self.strength = rt, strength

    class _FakeNM:
        def __init__(self):
            from collections import defaultdict
            self.neighborhoods = defaultdict(dict)
            self.co_occurrence_counts = {}

        def _add_edge(self, a, b, rt, strength):
            self.neighborhoods[a][b] = _Edge(a, b, rt, strength)
            self.neighborhoods[b][a] = _Edge(b, a, rt, strength)

    class _Rule:
        def __init__(self, rid, name, conf, lifecycle="active"):
            self.id = rid; self.name = name; self.confidence = conf
            self.formal_expression = "op(a,b,r,'+')"
            self.metadata = {"lifecycle": lifecycle}

    class _Graph:
        def __init__(self, rules, edges):
            self.rules = {r.id: r for r in rules}
            self.edges = edges

    nm = _FakeNM()
    nm.co_occurrence_counts[("偶数", "整除")] = 12   # 强提示
    nm.co_occurrence_counts[("加", "减")] = 3        # 弱，不提示
    linker = DualGraphLinker(nm)

    g = _Graph([_Rule("R1", "偶数之和定理", 0.80),
                _Rule("R2", "偶数定义", 0.70),
                _Rule("R3", "归档律", 0.50, lifecycle="archive")],
               [("R1", "R2", "provides_input")])

    hints = linker.get_cooccurrence_hints()
    assert len(hints) == 1 and hints[0]["word_a"] == "偶数", "强共现提示应1条"
    rep = linker.sync_rule_edges(g)
    assert rep["synced"] == 1, "依赖边应同步1条，实际 {0}".format(rep["synced"])
    assert "偶数之和定理" in nm.neighborhoods and \
        "偶数定义" in nm.neighborhoods["偶数之和定理"], "邻域边应建立"

    rep2 = linker.sync_rule_edges(g)
    assert rep2["synced"] == 0, "重复同步应幂等（synced=0）"

    lk = linker.link_confidence("偶数", 0.5, g)
    names = {r["name"] for r in lk["records"]}
    assert "偶数之和定理" in names and "偶数定义" in names, "含'偶数'规则应联动"
    assert "归档律" not in names, "归档规则不联动"
    assert g.rules["R1"].confidence > 0.80, "R1 置信度应提升"

    lk_neg = linker.link_confidence("偶数", -0.5, g)
    assert lk_neg["note"] == "non_positive_delta_skipped", "负向不连坐"
    print("自测通过：双图联动 共现提示/依赖边同步/置信联动 正常")
