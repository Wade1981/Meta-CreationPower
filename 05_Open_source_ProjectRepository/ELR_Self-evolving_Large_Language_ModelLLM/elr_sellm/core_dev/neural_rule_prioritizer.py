# -*- coding: utf-8 -*-
"""
ELR-SELLM Phase N5a：神经优先规则排序器（NeuralRulePrioritizer）
----------------------------------------------------------------
功能：用 ENN 的 gate_probs + pooled embedding 对候选规则列表打分排序。
策略：
  1. 用 ENN 对 query 做前向 → 得到 experts_used（域路由）和 pooled（语义向量）
  2. 对每条候选规则，构造 "query || rule_formal" 输入，取 pooled 与 query_pooled 的
     余弦相似度 + 规则域匹配 gate_prob → 综合分数
  3. 返回按分数降序排列的规则 + 分数

不侵入 RightBrain 主管道（零行为差异铁律），通过适配器挂载。
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from elr_sellm.core_dev.endogenous_neural_network import (
    ENNManager, HAS_TORCH, SymbolicTokenizer, SCALE_CONFIGS,
)

try:
    import torch
    import torch.nn.functional as F
    HAS_TORCH_FN = True
except Exception:
    torch = None
    F = None
    HAS_TORCH_FN = False


DOMAIN_EXPERT_MAP = {
    "math": 0, "physics": 1, "social": 2, "economy": 3, "logic": 4,
}


class NeuralRulePrioritizer:
    """
    神经优先规则排序器。
    用法：
        prioritizer = NeuralRulePrioritizer(enn_manager=rb.enn)
        ranked = prioritizer.prioritize(rules, query)
        for r in ranked:
            print(r['rule']['formal_expression'], r['score'])
    """

    def __init__(self, enn_manager: ENNManager,
                 domain_hint: Optional[str] = None,
                 weight_path: Optional[str] = None):
        self._mgr = enn_manager
        self._domain_hint = domain_hint
        self._weight_path = weight_path
        self._ok = HAS_TORCH_FN and enn_manager is not None

    @property
    def ready(self) -> bool:
        return self._ok and self._mgr.is_ready() and self._mgr.nn is not None

    def prioritize(self, rules: List[Any], query: str,
                    top_k: Optional[int] = None
                    ) -> List[Dict[str, Any]]:
        """
        对候选规则列表按 ENN 神经打分排序。

        Args:
            rules: 规则列表（dict 或鸭子类型，需能取 formal_expression / formal_expr）
            query: 当前任务查询文本
            top_k: 可选，只取前 k 条

        Returns:
            [{"rule": rule, "score": float, "domain_match": float,
              "semantic_sim": float, "domain_hint": str}]
        """
        if not rules or not self.ready:
            return [{"rule": r, "score": 0.0, "domain_match": 0.0,
                     "semantic_sim": 0.0, "domain_hint": None}
                    for r in (rules or [])]

        nn_module = self._mgr.nn
        cfg = SCALE_CONFIGS.get(self._mgr.get_scale()) or SCALE_CONFIGS["G0"]
        tok = SymbolicTokenizer(cfg["vocab_size"])

        # 1. query 前向 → gate_probs + query_pooled
        try:
            ids_q = torch.tensor([tok.encode(query)], dtype=torch.long)
            with torch.no_grad():
                res_q = nn_module(ids_q)
            gate_probs = res_q["gate_probs"]  # List[float] 长度 5
            query_pooled = res_q["pooled"]   # (d,)
        except Exception:
            return [{"rule": r, "score": 0.0, "domain_match": 0.0,
                     "semantic_sim": 0.0, "domain_hint": None}
                    for r in rules]

        # 域 hint（取 gate_probs top1）
        top_eidx = 0
        top_prob = 0.0
        for i, p in enumerate(gate_probs):
            if p > top_prob:
                top_prob = p
                top_eidx = i
        expert_to_domain = {0: "math", 1: "physics", 2: "social",
                            3: "economy", 4: "logic"}
        domain_hint = expert_to_domain.get(top_eidx)
        if self._domain_hint:
            domain_hint = self._domain_hint

        # 2. 每条规则打分
        scored: List[Dict[str, Any]] = []
        for rule in rules:
            formal = self._extract_formal(rule)
            domain = self._extract_domain(rule)

            # 域匹配分
            domain_match = 0.0
            if domain and domain in DOMAIN_EXPERT_MAP:
                eidx = DOMAIN_EXPERT_MAP[domain]
                domain_match = float(gate_probs[eidx])

            # 语义相似度：用 rule_formal 前向 → pooled 与 query_pooled cosine
            semantic_sim = 0.0
            if formal and formal.strip():
                try:
                    ids_r = torch.tensor(
                        [tok.encode(formal[:200])], dtype=torch.long)
                    with torch.no_grad():
                        res_r = nn_module(ids_r)
                    rp = res_r["pooled"]
                    semantic_sim = float(F.cosine_similarity(
                        query_pooled.unsqueeze(0), rp.unsqueeze(0)).item())
                    if math.isnan(semantic_sim):
                        semantic_sim = 0.0
                except Exception:
                    semantic_sim = 0.0

            # 综合分：域匹配 × 0.8 + 语义相似度 × 0.2
            # （当前 embedding 仅 T1 自编码训练，cosine 无区分度，
            #   权重大幅倾向 gate_probs 域路由信号；多任务重训后可调回）
            score = domain_match * 0.8 + max(-1.0, min(1.0, semantic_sim)) * 0.2
            scored.append({
                "rule": rule,
                "score": score,
                "domain_match": domain_match,
                "semantic_sim": semantic_sim,
                "domain_hint": domain_hint,
            })

        # 3. 排序
        scored.sort(key=lambda x: x["score"], reverse=True)
        if top_k and top_k > 0:
            scored = scored[:top_k]
        return scored

    # ----------------------------------------------------------
    # 鸭子类型辅助
    # ----------------------------------------------------------
    @staticmethod
    def _extract_formal(rule: Any) -> str:
        if isinstance(rule, str):
            return rule
        if isinstance(rule, dict):
            return (rule.get("formal_expression") or
                    rule.get("formal_expr") or
                    rule.get("formal") or
                    rule.get("name") or
                    "")
        return (getattr(rule, "formal_expression", None) or
                getattr(rule, "formal_expr", None) or
                getattr(rule, "name", None) or
                str(rule))

    @staticmethod
    def _extract_domain(rule: Any) -> Optional[str]:
        if isinstance(rule, str):
            return None
        if isinstance(rule, dict):
            return rule.get("domain")
        return getattr(rule, "domain", None)
