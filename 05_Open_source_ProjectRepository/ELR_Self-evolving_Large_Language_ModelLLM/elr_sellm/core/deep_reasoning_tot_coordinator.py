# -*- coding: utf-8 -*-
"""
ELR-SELLM 右脑深度推理架构 · Phase C.1 / C++.1 升级
思维树搜索协调器（Tree-of-Thoughts Search Coordinator）—— 右脑 L3

Phase C.1 基线：5 视角模板展开 + 确定性打分剪枝 + 最优路径选择。
Phase C++.1 升级（架构报告 §4.6 五步真 ToT）：
  ① 候选生成（Expand）：接因果头 forward_chain 扩展规则链分支；
     死路时 backward_chain 对 goal 生成必要条件链分支。
  ② 评分（Evaluate）：四维加权——规则置信度(0.4) + goal 语义相似度(0.3)
     + 推导链长度惩罚(0.15) + 验证计数(0.15)。
  ③ 剪枝（Prune）：top-K（默认 K=3）。
  ④ 回溯（Backtrack）：forward 0 结论→标记死路→尝试 backward 链。
  ⑤ 综合评估（Assess）：最优路径 + 2-3 条次优路径（runner_ups）
     + 路径间共识点 / 分歧点（consensus / divergence）。

向后兼容：无因果头时行为与 C.1 完全一致（模板分支+旧评分），
新字段 runner_ups/consensus_points/divergence_points/backtrack_count/causal_active
仅在因果头可用时有实质内容。

契约（右脑 TreeOfThoughtsReasoner 外壳 set_reasoning_engine / search 委托）：
  ToTSearchCoordinator()                       # 无参构造
  search(query: str, topic: str = "general") -> Dict
  attach_causal_head(head)                     # C++.1：因果头注入（鸭子类型）

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-04 / 升级 2026-09-08
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional


# ============================================================
# 思维视角定义（模板分支空间——无因果头时的主路径）
# ============================================================

_THINKING_ANGLES: List[Dict[str, Any]] = [
    {
        "name": "界定问题",
        "triggers": ["什么是", "是什么", "定义", "含义", "指什么", "什么叫", "区别", "本质",
                     "what", "define", "definition", "mean"],
        "hint": "先澄清概念边界、明确问题到底在问什么、区分易混对象",
        "template": "【界定问题】先厘清「{kw}」的内涵与边界：明确问题真正指向的对象、"
                    "前提假设与约束条件，把模糊问题改写为可分析的明确命题。",
    },
    {
        "name": "机制原因",
        "triggers": ["为什么", "为何", "原因", "怎么会", "导致", "为何会", "机理", "原理",
                     "why", "cause", "reason", "because"],
        "hint": "追溯现象背后的因果链条与作用机制",
        "template": "【机制原因】沿因果链回溯「{kw}」：从直接诱因逐层下探到结构性/机制性原因，"
                    "区分相关与因果，标注每一步的证据强度。",
    },
    {
        "name": "方案路径",
        "triggers": ["怎么", "如何", "怎样", "方案", "解决", "办法", "措施", "实现", "怎么做",
                     "how", "solve", "solution", "way"],
        "hint": "枚举可行解法、给出可执行路径与资源条件",
        "template": "【方案路径】针对「{kw}」枚举候选解法：按可行性/成本/见效速度排序，"
                    "给出分阶段可执行步骤，并标注每条路径的前置条件。",
    },
    {
        "name": "权衡风险",
        "triggers": ["是否", "对吗", "好不好", "利弊", "风险", "权衡", "值不值得", "影响",
                     "副作用", "pros", "cons", "risk", "tradeoff"],
        "hint": "正反两面论证、评估风险与二阶后果",
        "template": "【权衡风险】对「{kw}」做正反双向论证：列出收益与代价、短期与长期影响、"
                    "一阶与二阶后果，给出风险触发条件与对冲手段。",
    },
    {
        "name": "验证结论",
        "triggers": ["验证", "证明", "对吗", "判断", "结论", "是不是真的", "检验", "依据",
                     "verify", "prove", "conclusion", "check"],
        "hint": "给出可检验判据、收敛到有据可依的结论",
        "template": "【验证结论】为「{kw}」设定可检验判据：用什么证据/实验/数据能证实或证伪，"
                    "收敛到当前证据支撑下最稳健的结论，并标注不确定性。",
    },
]

_FALLBACK_ANGLES = ["界定问题", "机制原因", "方案路径"]

_STOPWORDS = {
    "的", "了", "吗", "呢", "吧", "啊", "呢", "是", "在", "和", "与", "或", "及", "我", "你",
    "他", "她", "它", "们", "这", "那", "个", "有", "请", "问", "一下", "我们", "你们", "他们",
    "怎么", "如何", "为什么", "什么", "是不是", "能不能", "可以", "应该", "需要", "一个",
    "the", "a", "an", "is", "are", "to", "of", "and", "or", "in", "on", "for", "how", "why",
    "what", "do", "does", "can", "could", "should", "would", "please",
}

_MIN_QUERY_LEN = 2
_TOP_K = 3
_DEPTH2_BONUS = 0.06
_BASE_SCORE = 0.50
_TRIGGER_BONUS = 0.28
_KW_COVER_UNIT = 0.04
_SCORE_CAP = 0.96
_PRUNE_FLOOR = 0.55

# C++.1 四维评分权重（架构报告 §4.6 第 2 步）
_W_RULE_CONF = 0.4     # 规则置信度均值
_W_GOAL_SIM = 0.3       # 与 goal 的语义相似度
_W_CHAIN_LEN = 0.15     # 推导链长度惩罚（短者优先）
_W_VER_COUNT = 0.15     # 验证计数均值


class ToTSearchCoordinator:
    """
    思维树搜索协调器（右脑 L3）

    用法（右脑自动接入，无需手动）：
        coord = ToTSearchCoordinator()
        coord.attach_causal_head(causal_head)   # C++.1：注入因果头
        result = coord.search("如何提升系统稳定性？", topic="elr_architecture")
        # result["reasoning_steps"] / result["best_path"] / result["runner_ups"]
    """

    def __init__(self, llm_callable: Optional[Callable[[str, str], str]] = None,
                 top_k: int = _TOP_K, max_depth: int = 2,
                 causal_head: Any = None) -> None:
        self.llm_callable = llm_callable
        self.top_k = max(1, top_k)
        self.max_depth = max(1, max_depth)
        self._causal_head: Any = causal_head

    # ============================================================
    # C++.1：因果头注入（鸭子类型）
    # ============================================================

    def attach_causal_head(self, head: Any) -> None:
        """注入因果推理头（须有 rule_graph + forward_chain + backward_chain）"""
        self._causal_head = head

    @staticmethod
    def _is_causal_head(obj: Any) -> bool:
        """鸭子类型：因果头须有 rule_graph（含 rules dict）、forward_chain、backward_chain"""
        if obj is None:
            return False
        rg = getattr(obj, "rule_graph", None)
        return (rg is not None
                and hasattr(rg, "rules")
                and callable(getattr(obj, "forward_chain", None))
                and callable(getattr(obj, "backward_chain", None)))

    # ============================================================
    # 主入口
    # ============================================================

    def search(self, query: str, topic: str = "general") -> Dict[str, Any]:
        q = (query or "").strip()
        if len(q) < _MIN_QUERY_LEN:
            return {
                "reasoning_steps": [{
                    "thought": "【信息不足】问题过短或为空，无法展开多路径思维树，需补充有效信息。",
                    "depth": 1, "score": 0.1, "branch": "none", "branch_name": "无效输入",
                    "pruned": False, "source": "template",
                }],
                "best_path": {"thought": "信息不足，需补充问题。", "depth": 1, "score": 0.1,
                              "branch": "none", "branch_name": "无效输入"},
                "final_score": 0.1,
                "engine": "tot_coordinator",
                "branches_evaluated": 0,
                "branches_pruned": 0,
                "kept_branches": [],
                "keywords": [],
                "topic": topic,
                "note": "query_invalid",
                "runner_ups": [],
                "consensus_points": [],
                "divergence_points": [],
                "backtrack_count": 0,
                "causal_active": False,
                "causal_branches": 0,
            }

        keywords = self._extract_keywords(q)
        kw_text = "、".join(keywords[:3]) if keywords else q[:12]

        # ---- 1) Expand：模板分支 + 因果链分支 ----
        template_branches = []
        for angle in _THINKING_ANGLES:
            triggered = [t for t in angle["triggers"] if t in q.lower()]
            thought = self._gen_thought(q, angle, kw_text, depth=1)
            score = self._score_template(angle, triggered, keywords, thought, 1)
            template_branches.append({
                "branch": angle["name"],
                "branch_name": angle["name"],
                "hint": angle["hint"],
                "thought": thought,
                "score": score,
                "triggered": bool(triggered),
                "source": "template",
            })

        # C++.1：因果链分支（forward + backward）
        causal_branches: List[Dict[str, Any]] = []
        backtrack_count = 0
        causal_active = self._is_causal_head(self._causal_head)
        if causal_active:
            causal_branches, backtrack_count = self._expand_causal_branches(
                q, keywords)
            # 四维评分：为因果链分支赋分（与模板分支统一排序）
            for cb in causal_branches:
                cb["score"] = self._evaluate_four_dim(cb, keywords)

        all_branches = template_branches + causal_branches

        # ---- 2) Prune：按分数排序取 top_k ----
        ranked = sorted(all_branches, key=lambda b: b["score"], reverse=True)
        kept = ranked[: self.top_k]
        kept_keys = {b["branch"] for b in kept}

        # 构建 depth=1 steps（全部分支，含被剪枝的）
        steps: List[Dict[str, Any]] = []
        for b in all_branches:
            kept_flag = b["branch"] in kept_keys
            steps.append({
                "thought": b["thought"],
                "depth": 1,
                "score": round(b["score"], 4),
                "branch": b["branch"],
                "branch_name": b.get("branch_name", b["branch"]),
                "pruned": not kept_flag,
                "source": b.get("source", "template"),
            })

        # ---- 3) Depth 2：保留的模板分支深入（因果分支不展开 depth 2）----
        best = max(kept, key=lambda b: b["score"]) if kept else None
        best_chain: List[str] = [best["thought"]] if best else []

        for b in kept:
            if b.get("source") != "template":
                continue
            angle = next(
                (a for a in _THINKING_ANGLES if a["name"] == b["branch"]), None)
            if angle is None:
                continue
            cur_score = b["score"]
            prev_thought = b["thought"]
            for d in range(2, self.max_depth + 1):
                deeper = self._gen_thought(q, angle, kw_text, depth=d, prev=prev_thought)
                cur_score = min(_SCORE_CAP, cur_score + _DEPTH2_BONUS)
                steps.append({
                    "thought": deeper,
                    "depth": d,
                    "score": round(cur_score, 4),
                    "branch": b["branch"],
                    "branch_name": b.get("branch_name", b["branch"]),
                    "pruned": False,
                    "source": "template",
                })
                prev_thought = deeper
                if best and b["branch"] == best["branch"]:
                    best_chain.append(deeper)

        # ---- 4) Assess：最优路径 + 次优路径 + 共识/分歧 ----
        if best is None:
            final_score = 0.1
            best_path = {"thought": "无可用分支", "depth": 1, "score": 0.1,
                         "branch": "none", "branch_name": "无分支"}
        elif best.get("source") in ("forward_chain", "backward_chain"):
            # 因果链分支为最优（depth=1，无 depth 2 链）
            final_score = round(best["score"], 4)
            best_path = {
                "thought": best["thought"],
                "depth": 1,
                "score": final_score,
                "branch": best["branch"],
                "branch_name": best.get("branch_name", best["branch"]),
            }
        else:
            # 模板分支为最优（含 depth 2 链）
            final_score = round(
                min(_SCORE_CAP, best["score"] + _DEPTH2_BONUS * (self.max_depth - 1)), 4)
            best_path = {
                "thought": " → ".join(best_chain),
                "depth": self.max_depth,
                "score": final_score,
                "branch": best["branch"],
                "branch_name": best.get("branch_name", best["branch"]),
            }

        # 次优路径（2-3 条，对照视角）
        runner_ups: List[Dict[str, Any]] = []
        best_branch_id = best["branch"] if best else ""
        for b in ranked:
            if b["branch"] == best_branch_id:
                continue
            if len(runner_ups) >= 3:
                break
            runner_ups.append({
                "branch": b["branch"],
                "branch_name": b.get("branch_name", b["branch"]),
                "score": round(b["score"], 4),
                "thought": b["thought"],
                "source": b.get("source", "template"),
            })

        # 共识点 / 分歧点（仅因果链分支间）
        consensus, divergence = self._compute_consensus_divergence(causal_branches)

        return {
            "reasoning_steps": steps,
            "best_path": best_path,
            "final_score": final_score,
            "engine": "tot_coordinator",
            "branches_evaluated": len(all_branches),
            "branches_pruned": len(all_branches) - len(kept),
            "kept_branches": sorted(kept_keys),
            "keywords": keywords,
            "topic": topic,
            "note": None,
            # C++.1 新增字段
            "runner_ups": runner_ups,
            "consensus_points": consensus,
            "divergence_points": divergence,
            "backtrack_count": backtrack_count,
            "causal_active": causal_active,
            "causal_branches": len(causal_branches),
        }

    # ============================================================
    # C++.1：因果链分支扩展（forward + backward）
    # ============================================================

    def _expand_causal_branches(
        self, query: str, keywords: List[str]
    ) -> "tuple":
        """
        用因果头 forward_chain 扩展规则链分支；
        死路（0 新结论）时 backward_chain 对 goal 生成必要条件链分支。
        返回 (branches, dead_end_count)。
        """
        head = self._causal_head
        if not self._is_causal_head(head):
            return [], 0

        # 从关键词构造初始事实
        facts: Dict[str, Any] = {}
        for kw in keywords:
            facts[kw] = True

        branches: List[Dict[str, Any]] = []
        dead_ends = 0
        rule_graph = getattr(head, "rule_graph", None)
        all_rules = getattr(rule_graph, "rules", None) or {}

        # ---- forward_chain ----
        try:
            derived = head.forward_chain(dict(facts))
        except Exception:
            derived = {}

        new_keys = [k for k in derived if k not in facts]
        fired_ids = set(getattr(head, "_derived_rules", set()))

        if fired_ids and all_rules:
            # 每条点火的规则产出一个分支
            for rid in fired_ids:
                rule = all_rules.get(rid)
                if rule is None:
                    continue
                rule_inputs = set(getattr(rule, "inputs", []) or [])
                rule_outputs = set(getattr(rule, "outputs", []) or [])
                # _apply_prop 产出 "{subject}_has_{property}" 键；
                # 精确归属：键含规则的 input 且 output（子串），否则全量兜底
                branch_conclusions = []
                for k in new_keys:
                    if k in rule_outputs:
                        branch_conclusions.append(k)
                    elif any(ri and ri in k for ri in rule_inputs) and \
                            any(ro and ro in k for ro in rule_outputs):
                        branch_conclusions.append(k)
                if not branch_conclusions:
                    # 无法精确归属时，全量兜底（不丢结论）
                    branch_conclusions = list(new_keys)
                if not branch_conclusions:
                    continue
                branches.append(self._make_causal_branch(
                    "fwd", rid, rule, branch_conclusions, "forward_chain"))
        elif new_keys:
            # 有结论但无规则归属（异常但不崩溃）
            branches.append(self._make_causal_branch(
                "fwd", "unknown", None, new_keys, "forward_chain"))
        else:
            # 死路：forward 0 结论 → 回溯尝试 backward
            dead_ends += 1
            for kw in keywords[:3]:
                try:
                    bc = head.backward_chain(kw, dict(facts))
                except Exception:
                    bc = None
                if bc is None:
                    dead_ends += 1
                    continue
                bc_keys = [k for k in bc if k not in facts]
                if not bc_keys:
                    dead_ends += 1
                    continue
                branches.append({
                    "branch": "causal_bwd_" + str(kw),
                    "branch_name": "必要条件: " + str(kw),
                    "thought": "[反向链] " + str(kw) + ": 需要 "
                               + ", ".join(str(k) for k in bc_keys[:5]),
                    "conclusions": bc_keys,
                    "rule_ids": [],
                    "rule_confidence": 0.5,
                    "verification_count": 0,
                    "chain_length": len(bc_keys) + 1,
                    "source": "backward_chain",
                    "triggered": True,
                })

        return branches, dead_ends

    @staticmethod
    def _make_causal_branch(direction: str, rid: Any, rule: Any,
                            conclusions: List[str], source: str) -> Dict[str, Any]:
        """构造因果链分支字典（减少重复代码）"""
        if rule is not None:
            name = str(getattr(rule, "name", rid))
            conf = float(getattr(rule, "confidence", 0.5))
            ver = int(getattr(rule, "verification_count", 0))
        else:
            name = str(rid)
            conf = 0.5
            ver = 0
        return {
            "branch": "causal_" + direction + "_" + str(rid),
            "branch_name": name,
            "thought": "[规则链] " + str(rid) + ": "
                       + ", ".join(str(c) for c in conclusions[:5]),
            "conclusions": conclusions,
            "rule_ids": [str(rid)] if rule is not None else [],
            "rule_confidence": conf,
            "verification_count": ver,
            "chain_length": max(1, len(conclusions)),
            "source": source,
            "triggered": True,
        }

    # ============================================================
    # C++.1：四维评分（架构报告 §4.6 第 2 步）
    # ============================================================

    def _evaluate_four_dim(self, branch: Dict[str, Any],
                           keywords: List[str]) -> float:
        """
        四维加权评分：
          规则置信度(0.4) + goal 语义相似度(0.3)
          + 推导链长度惩罚(0.15, 短者优先) + 验证计数(0.15)
        """
        # 1. 规则置信度
        rule_conf = float(branch.get("rule_confidence", 0.5))
        # 2. goal 语义相似度（关键词覆盖率）
        conclusions = branch.get("conclusions", [])
        conclusion_text = " ".join(str(c) for c in conclusions)
        overlap = sum(1 for kw in keywords if kw and str(kw) in conclusion_text)
        goal_sim = min(1.0, overlap / max(1, len(keywords))) if keywords else 0.0
        # 3. 推导链长度惩罚（短者优先）
        chain_len = int(branch.get("chain_length", 1))
        chain_penalty = 1.0 / (1.0 + chain_len)
        # 4. 验证计数（归一化到 0-1，10 次=满分）
        ver_count = int(branch.get("verification_count", 0))
        ver_score = min(1.0, ver_count / 10.0)

        score = (_W_RULE_CONF * rule_conf
                 + _W_GOAL_SIM * goal_sim
                 + _W_CHAIN_LEN * chain_penalty
                 + _W_VER_COUNT * ver_score)
        return min(_SCORE_CAP, round(score, 4))

    # ============================================================
    # C++.1：共识点 / 分歧点
    # ============================================================

    @staticmethod
    def _compute_consensus_divergence(
        causal_branches: List[Dict[str, Any]]
    ) -> "tuple":
        """
        共识点：在 >=2 条分支中出现的结论。
        分歧点：仅在 1 条分支中出现的结论。
        """
        if len(causal_branches) < 2:
            return [], []

        conclusion_counts: Dict[str, int] = {}
        for branch in causal_branches:
            for c in branch.get("conclusions", []):
                key = str(c)
                conclusion_counts[key] = conclusion_counts.get(key, 0) + 1

        consensus = [c for c, n in conclusion_counts.items() if n >= 2]
        divergence = [c for c, n in conclusion_counts.items() if n == 1]
        return consensus, divergence

    # ============================================================
    # 内部方法（模板分支——C.1 基线，不变）
    # ============================================================

    def _gen_thought(self, query: str, angle: Dict[str, Any], kw_text: str,
                     depth: int, prev: Optional[str] = None) -> str:
        """生成一条思路：优先 llm_callable，否则确定性模板"""
        if self.llm_callable is not None:
            try:
                hint = angle["hint"] + ("（在上一步基础上继续深入）" if depth > 1 else "")
                text = self.llm_callable(query, hint)
                if text and str(text).strip():
                    return "[{0}|d{1}] {2}".format(angle["name"], depth, str(text).strip())
            except Exception:
                pass
        base = angle["template"].format(kw=kw_text)
        if depth == 1:
            return base
        return ("[{0}|深入d{1}] 沿此方向继续：{2}（以上为启发式推演路径，"
                "非事实结论，需结合证据收敛）").format(angle["name"], depth, angle["hint"])

    def _score_template(self, angle: Dict[str, Any], triggered: List[str],
                        keywords: List[str], thought: str, depth: int) -> float:
        """模板分支评分（视角相关度 + 关键词覆盖）"""
        score = _BASE_SCORE
        if triggered:
            score += _TRIGGER_BONUS
        cover = sum(1 for k in keywords if k and k in thought)
        score += _KW_COVER_UNIT * min(cover, 3)
        return min(_SCORE_CAP, round(score, 4))

    @staticmethod
    def _extract_keywords(query: str) -> List[str]:
        """提取有意义关键词"""
        kws: List[str] = []
        import re
        for m in re.findall(r"[A-Za-z][A-Za-z0-9_]{1,}", query):
            w = m.lower()
            if w not in _STOPWORDS and w not in kws:
                kws.append(m)
        zh = re.sub(r"[，。？！,.?!；;：:、\s]+", "|", query)
        for seg in zh.split("|"):
            seg = seg.strip()
            if not seg:
                continue
            for sw in sorted(_STOPWORDS, key=len, reverse=True):
                if re.fullmatch(r"[\u4e00-\u9fa5]+", sw):
                    seg = seg.replace(sw, " ")
            for piece in seg.split():
                piece = piece.strip()
                if 2 <= len(piece) <= 8 and piece not in kws:
                    kws.append(piece)
        return kws[:6]


# ============================================================
# 自测入口
# ============================================================

if __name__ == "__main__":
    coord = ToTSearchCoordinator()
    for q in ["如何提升系统稳定性？", "为什么会产生记忆漂移？", "什么是碳硅协同？", ""]:
        r = coord.search(q, "general")
        print("\nQ:", q if q else "(空)")
        print("  分支评估/剪枝:", r["branches_evaluated"], "/", r["branches_pruned"],
              "| 关键词:", r.get("keywords"))
        print("  最优路径:", r["best_path"]["branch_name"], "score=", r["final_score"])
        print("  思路数:", len(r["reasoning_steps"]),
              "| 次优:", len(r.get("runner_ups", [])),
              "| 因果活跃:", r.get("causal_active"))
