"""
ELR-SELLM 规则图容量闸门（开发版 core_dev）
=================================================

Phase C++.5：为 RuleGraph 提供容量治理层
- 上限：max_rules（超出触发淘汰）
- LRU：跟踪 add/get_rule 访问时间，淘汰最久未访问
- 低置信优先：confidence 低的优先淘汰
- 保护机制：AXIOM 类型 / 高置信（≥protected_confidence） /
            高验证次数（≥protected_verifications）永不淘汰

设计原则（支撑组件模式）：
- 纯标准库 + 无参构造（默认配置）+ attach_to(graph) 鸭子类型注入
- 不修改 RuleGraph 本体，避免影响下游引擎
- 提供两种接入方式：
  ① 显式：调用方 add 后调用 gate.enforce(graph)
  ② 代理：gate.add_rule(rule) / gate.get_rule(rule_id) 包装

接入契约：
    RuleGraphCapacityGate(max_rules=200)        # 构造（可覆盖默认）
    .attach_to(graph)                          # 注入目标图（返回 self）
    .enforce() -> Dict                         # 执行淘汰，返回统计
    .add_rule(rule) -> bool                    # 代理 add + 自动 enforce
    .get_rule(rule_id) -> Optional[Rule]      # 代理 get + 记录访问
    .eviction_stats -> Dict                    # 累计淘汰统计
"""
import time
from typing import Any, Dict, List, Optional


class RuleGraphCapacityGate:
    """规则图容量闸门（Phase C++.5）"""

    def __init__(self,
                 max_rules: int = 200,
                 protected_confidence: float = 0.9,
                 protected_verifications: int = 100,
                 lru_enabled: bool = True):
        self.max_rules = max_rules
        self.protected_confidence = protected_confidence
        self.protected_verifications = protected_verifications
        self.lru_enabled = lru_enabled

        # rule_id → last_access_time（0 表示从未访问，淘汰优先级最高）
        self.access_times: Dict[str, float] = {}

        # 累计淘汰统计
        self.eviction_stats: Dict[str, int] = {
            "evicted": 0,
            "protected_skipped": 0,
            "no_evictable": 0,
            "enforce_calls": 0,
        }

        # 目标图（attach_to 后注入）
        self._graph = None

    # ============================================================
    # 注入
    # ============================================================

    def attach_to(self, graph: Any) -> "RuleGraphCapacityGate":
        """注入目标 RuleGraph（鸭子类型，需有 .rules / .add_rule / .remove_rule）。"""
        self._graph = graph
        # 初始化已有规则的访问时间（视为已访问）
        rules = getattr(graph, "rules", {})
        if rules:
            now = time.time()
            for rid in rules.keys():
                self.access_times.setdefault(rid, now)
        return self

    # ============================================================
    # 访问追踪
    # ============================================================

    def _now(self) -> float:
        return time.time()

    def record_access(self, rule_id: str) -> None:
        """记录规则被访问（用于 LRU）。"""
        if self.lru_enabled:
            self.access_times[rule_id] = self._now()

    # ============================================================
    # 保护判定
    # ============================================================

    def is_protected(self, rule: Any) -> bool:
        """判断规则是否受保护（不被淘汰）。"""
        # AXIOM 类型（兼容 type 字段为枚举或字符串）
        rtype = getattr(rule, "type", None)
        type_val = getattr(rtype, "value", rtype)
        if type_val == "axiom":
            return True
        # 高置信
        if getattr(rule, "confidence", 0) >= self.protected_confidence:
            return True
        # 高验证次数
        if getattr(rule, "verification_count", 0) >= self.protected_verifications:
            return True
        return False

    def get_evictable_rules(self) -> List[Any]:
        """获取可淘汰的规则列表（非保护）。"""
        if self._graph is None:
            return []
        rules = getattr(self._graph, "rules", {})
        return [r for r in rules.values() if not self.is_protected(r)]

    def pick_eviction_candidates(self, count: int) -> List[Any]:
        """
        按低置信 + LRU 排序，选 count 个淘汰候选。
        主排序键：confidence 升序（低在前）
        次排序键：access_time 升序（旧在前，未访问=0 最优先）
        """
        evictable = self.get_evictable_rules()
        if not evictable:
            return []

        def sort_key(r: Any):
            at = self.access_times.get(r.id, 0)
            return (r.confidence, at)

        sorted_rules = sorted(evictable, key=sort_key)
        return sorted_rules[:count]

    # ============================================================
    # 执行淘汰
    # ============================================================

    def enforce(self) -> Dict[str, Any]:
        """
        执行容量闸门：超限时淘汰至 max_rules 以内。
        返回 {evicted: [rule_ids], count: N, protected_skipped: M}
        """
        if self._graph is None:
            return {"evicted": [], "count": 0, "protected_skipped": 0}

        self.eviction_stats["enforce_calls"] += 1
        graph = self._graph
        rules = getattr(graph, "rules", {})
        evicted_ids: List[str] = []
        protected_skipped = 0

        while len(rules) > self.max_rules:
            candidates = self.pick_eviction_candidates(1)
            if not candidates:
                # 没有可淘汰的（全是保护规则）
                self.eviction_stats["no_evictable"] += 1
                protected_skipped = len(rules) - self.max_rules
                break
            victim = candidates[0]
            removed = graph.remove_rule(victim.id)
            if removed:
                self.access_times.pop(victim.id, None)
                evicted_ids.append(victim.id)
                self.eviction_stats["evicted"] += 1
            else:
                # 移除失败（并发或其他原因），避免死循环
                break

        return {
            "evicted": evicted_ids,
            "count": len(evicted_ids),
            "protected_skipped": protected_skipped,
        }

    # ============================================================
    # 代理方法（可选接入，下游可选用）
    # ============================================================

    def add_rule(self, rule: Any) -> bool:
        """代理 add_rule：先 add，再 enforce（如超限）。"""
        if self._graph is None:
            return False
        added = self._graph.add_rule(rule)
        if added:
            self.record_access(rule.id)
            if len(getattr(self._graph, "rules", {})) > self.max_rules:
                self.enforce()
        return added

    def get_rule(self, rule_id: str) -> Optional[Any]:
        """代理 get_rule：记录访问用于 LRU。"""
        if self._graph is None:
            return None
        rule = self._graph.get_rule(rule_id)
        if rule is not None:
            self.record_access(rule_id)
        return rule

    # ============================================================
    # 状态查询
    # ============================================================

    def get_stats(self) -> Dict[str, Any]:
        """获取闸门状态摘要。"""
        rules = getattr(self._graph, "rules", {}) if self._graph else {}
        evictable = self.get_evictable_rules() if self._graph else []
        return {
            "max_rules": self.max_rules,
            "current_rules": len(rules),
            "evictable_rules": len(evictable),
            "protected_rules": len(rules) - len(evictable),
            "lru_enabled": self.lru_enabled,
            "tracked_accesses": len(self.access_times),
            "eviction_stats": dict(self.eviction_stats),
            "utilization": (len(rules) / self.max_rules) if self.max_rules else 0.0,
        }
