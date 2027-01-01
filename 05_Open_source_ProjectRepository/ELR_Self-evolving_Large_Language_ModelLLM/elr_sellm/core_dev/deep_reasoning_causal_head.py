"""
ELR-SELLM 右脑深度推理引擎 - Phase B.1 因果推演头（CausalReasoningHead）
========================================================================

定位：右脑的"主逻辑推理军"。4 种经典推理 + 7 类形式化表达式真解析。

基于 docs/deep_reasoning/ELR-SELLM因果推演头完整实现.py 适配升级：
  1. 数据结构对齐统一抽象层（Rule/RuleGraph/ReasoningStep/ReasoningTrace，A.2）
  2. 表达式"真解析"：括号感知的顶层分割替代贪婪正则，
     imp 支持嵌套 and/or/not 前件求值（参考实现不支持的 and(...) 蕴含修复）
  3. op 支持 + - * / % 与比较运算 < > <= >= == !=
  4. 置信度链式传播：结论置信度 = 规则置信度 × 输入事实最小置信度
  5. 反事实推理带基线对照与差异分析
  6. 溯因推理带假设验证（给定事实可补全时前向验证假设）
  7. D-01 防伪原则：无可解析事实时拒绝编造结论

A.4 接入契约（RightBrain._call_deep_engine 调用）：
    CausalReasoningHead()                          # 无参构造，内置规则图
    .reason(text, facts=None) -> Dict              # S4-L2 统一入口
        返回 {conclusions, trace, confidence, mode, facts_used, note?}
            conclusions: [{conclusion, value, via_rule, confidence}]
            trace:       ReasoningTrace.to_dict()（JSON可序列化）
            confidence:  本次推理整体置信度（无结论时 0.0）

四大推理方法（公开 API）：
    forward_chain(facts, goal=None, max_steps=50)       正向链：事实→结论
    backward_chain(goal, facts, max_depth=10)           反向链：目标→必要条件
    abductive_reasoning(observation, ...)               溯因：现象→最可能原因
    counterfactual_reasoning(fact, alt, baseline)       反事实：假设替换→推演
"""
import re
import json
from collections import deque
from typing import Any, Dict, List, Optional, Tuple

try:
    from elr_sellm.core_dev.deep_reasoning_abstractions import (
        Rule, RuleGraph, ReasoningTrace, RuleType, ReasoningMethod
    )
except (ImportError, OSError):
    try:
        from deep_reasoning_abstractions import (
            Rule, RuleGraph, ReasoningTrace, RuleType, ReasoningMethod
        )
    except (ImportError, OSError):
        Rule = RuleGraph = ReasoningTrace = None
        RuleType = ReasoningMethod = None


# ============================================================
# 规则生命周期过滤（Phase D.3）
# ------------------------------------------------------------
# 休眠(dormant)/归档(archive)规则不参与演绎，留档但不触发；
# active/promoted（含无生命周期标记的历史规则，默认 active）正常参与。
# 内联字符串判断，不依赖 rule_store，保持因果头独立与 Mock 安全。
# ============================================================
_LIFECYCLE_KEY = "lifecycle"
_RETIRED_LAYERS = ("dormant", "archive")


def _rule_participates(rule: Any) -> bool:
    """规则是否参与推理：dormant/archive 不参与；其余（含无标记）参与"""
    if rule is None:
        return False
    meta = getattr(rule, "metadata", None)
    if not isinstance(meta, dict):
        return True
    return meta.get(_LIFECYCLE_KEY, "active") not in _RETIRED_LAYERS


# ============================================================
# 表达式解析器（真解析核心）
# ============================================================

_EXPR_RE = re.compile(r'^([a-zA-Z_]\w*)\s*\((.*)\)$', re.S)


def _split_top_level(s: str) -> List[str]:
    """按顶层逗号分割（括号/引号内的逗号不分割）"""
    parts: List[str] = []
    depth = 0
    cur: List[str] = []
    quote = None
    for ch in s:
        if quote:
            cur.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
            cur.append(ch)
        elif ch == '(':
            depth += 1
            cur.append(ch)
        elif ch == ')':
            depth -= 1
            cur.append(ch)
        elif ch == ',' and depth == 0:
            parts.append(''.join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    tail = ''.join(cur).strip()
    if tail:
        parts.append(tail)
    return parts


def _parse_expression(expr: str) -> Tuple[Optional[str], List[str]]:
    """
    解析形式化表达式 → (谓词头, 参数列表)

    示例：
        op(a, b, a_plus_b, '+')        -> ('op', ['a', 'b', 'a_plus_b', "'+'"])
        imp(and(x, y), z)              -> ('imp', ['and(x, y)', 'z'])
        eq(a_plus_b, b_plus_a)         -> ('eq', ['a_plus_b', 'b_plus_a'])
    无法解析返回 (None, [])
    """
    expr = expr.strip()
    m = _EXPR_RE.match(expr)
    if not m:
        return None, []
    return m.group(1), _split_top_level(m.group(2))


def _strip_quotes(token: str) -> str:
    token = token.strip()
    if len(token) >= 2 and token[0] == token[-1] and token[0] in ("'", '"'):
        return token[1:-1]
    return token


def _try_float(value: Any) -> Optional[float]:
    """尝试转为 float（支持数字型字符串），失败返回 None"""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except (ValueError, TypeError):
            return None
    return None


# ============================================================
# 因果推演头
# ============================================================

class CausalReasoningHead:
    """
    因果推演头 - 基于规则图的四推理引擎

    核心状态：
        rule_graph:        规则图（统一抽象层 RuleGraph，含输出反向索引）
        reasoning_trace:   推理全链路录像（ReasoningTrace，JSON可序列化）
        variable_bindings: 变量绑定空间（变量名 → 当前值）
        _fact_conf:        事实置信度表（推理链传播）
        derived_rules:     本轮已触发规则集（防循环重复推导）
    """

    def __init__(self, rule_graph: Optional[RuleGraph] = None):
        self.rule_graph = rule_graph if rule_graph is not None else build_builtin_rule_graph()
        self.reasoning_trace = ReasoningTrace()
        self.variable_bindings: Dict[str, Any] = {}
        self._fact_conf: Dict[str, float] = {}
        self._derived_rules: set = set()
        self._last_facts: Dict[str, Any] = {}
        self._run_counter = 0

    # --------------------------------------------------------
    # 契约入口（A.4 S4-L2 接入点）
    # --------------------------------------------------------

    def reason(self, text: str, facts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        统一推理入口（RightBrain S4-L2 调用）

        流程：模式选择 → 文本事实抽取（facts 可覆盖）→ 执行对应推理 → 汇编结论
        模式启发式：
            为什么/原因/为何/什么导致        -> abductive（溯因）
            如何/怎样/需要/要得到            -> backward（目标反推）
            如果/假设/要是 + var=value       -> counterfactual
            其余                             -> forward（正向链）
        """
        mode = self._select_mode(text)
        extracted = self._extract_facts_from_text(text)
        merged: Dict[str, Any] = dict(extracted)
        if facts:
            merged.update(facts)

        if not merged:
            return {
                "conclusions": [],
                "trace": self.reasoning_trace.to_dict(),
                "confidence": 0.0,
                "mode": mode,
                "facts_used": {},
                "note": "未从输入解析出可推理的事实，拒绝编造结论（D-01防伪原则）"
            }

        note = None
        conclusions: List[Dict[str, Any]] = []

        if mode == "abductive":
            obs_vars = self._find_mentioned_vars(text)
            if obs_vars:
                explanations = self.abductive_reasoning(obs_vars[0], facts=merged)
                conclusions = [
                    {
                        "conclusion": "{0} 的可能原因: {1}".format(obs_vars[0], e["rule_name"]),
                        "value": e["hypothesis"],
                        "via_rule": e["rule_id"],
                        "confidence": e["confidence"],
                        "verified": e.get("verified")
                    }
                    for e in explanations
                ]
                if not conclusions:
                    # 溯因找到可观察变量但无任何可能解释：与反向链/反事实分支一致，
                    # 回退正向链，避免推理死路（abductive_reasoning 已 _begin_run，
                    # forward_chain 会再次重置运行状态，trace 不污染）
                    mode, note = "forward", "溯因未找到可能解释，回退正向链"
            else:
                mode, note = "forward", "溯因模式未找到可观察变量，回退正向链"

        if mode == "backward":
            goal = self._detect_backward_goal(text, merged)
            if goal:
                result = self.backward_chain(goal, merged)
                if result:
                    conclusions = [{
                        "conclusion": goal,
                        "value": result.get(goal),
                        "via_rule": " -> ".join(
                            s.rule_id for s in self.reasoning_trace.steps
                        ) or goal,
                        "confidence": max(
                            (s.confidence for s in self.reasoning_trace.steps),
                            default=0.0
                        )
                    }]
                else:
                    mode, note = "forward", "反向链未找到可达路径，回退正向链"
            else:
                mode, note = "forward", "反向模式未识别目标变量，回退正向链"

        if mode == "counterfactual":
            cf = self._parse_counterfactual_from_text(text)
            if cf:
                var, alt = cf
                baseline = {k: v for k, v in merged.items() if k != var}
                cf_result = self.counterfactual_reasoning(var, alt, baseline_facts=baseline)
                conclusions = [
                    {
                        "conclusion": var_name,
                        "value": diff["counterfactual"],
                        "via_rule": "counterfactual_diff",
                        "confidence": max(
                            (s.confidence for s in self.reasoning_trace.steps),
                            default=0.0
                        ),
                        "baseline": diff["baseline"]
                    }
                    for var_name, diff in cf_result["differences"].items()
                ]
                if not conclusions:
                    note = "反事实替换未产生结果差异"
            else:
                mode, note = "forward", "反事实模式未解析出 var=value，回退正向链"

        if mode == "forward":
            self.forward_chain(merged)
            for s in self.reasoning_trace.steps:
                for var, val in s.outputs.items():
                    conclusions.append({
                        "conclusion": var,
                        "value": val,
                        "via_rule": s.rule_id,
                        "confidence": s.confidence
                    })

        overall_conf = max(
            (s.confidence for s in self.reasoning_trace.steps), default=0.0
        )
        return {
            "conclusions": conclusions,
            "trace": self.reasoning_trace.to_dict(),
            "confidence": round(overall_conf, 4),
            "mode": mode,
            "facts_used": merged,
            "note": note
        }

    # --------------------------------------------------------
    # 推理一：正向链
    # --------------------------------------------------------

    def forward_chain(self, known_facts: Dict[str, Any],
                      goal: Optional[str] = None,
                      max_steps: int = 50) -> Dict[str, Any]:
        """
        正向链推理：从已知事实出发不断应用规则扩展事实集（goal 早停）

        Returns:
            扩展后的事实字典（与参考实现兼容，直接 result.get('a_plus_b') 取值）
        """
        self._begin_run(known_facts)
        return self._forward_core(known_facts, goal, max_steps)

    def _forward_core(self, known_facts: Dict[str, Any],
                      goal: Optional[str], max_steps: int) -> Dict[str, Any]:
        """正向链核心（不重置运行状态，供 forward_chain/counterfactual 复用）"""
        facts = dict(known_facts)
        self._last_facts = dict(facts)

        for _ in range(max_steps):
            new_facts_added = False

            for rule in self.rule_graph.rules.values():
                if rule.id in self._derived_rules:
                    continue
                if not _rule_participates(rule):
                    continue  # D.3：休眠/归档规则不参与演绎

                matched = self._match_rule_inputs(rule, facts)
                if matched is None:
                    continue

                outputs = self._apply_rule(rule, matched)
                # 只采纳新增事实（已存在的变量不覆盖，保证推导单调性）
                fresh = {v: val for v, val in outputs.items() if v not in facts}
                if not fresh:
                    self._derived_rules.add(rule.id)
                    continue

                # 置信度链：规则置信度 × 输入事实最小置信度
                input_conf = min(
                    (self._fact_conf.get(v, 1.0) for v in matched), default=1.0
                )
                step_conf = round(rule.confidence * input_conf, 4)
                self.reasoning_trace.create_step(
                    rule.id, ReasoningMethod.FORWARD,
                    inputs=dict(matched), outputs=dict(fresh),
                    confidence=step_conf, chain=[rule.id]
                )

                for var, val in fresh.items():
                    facts[var] = val
                    self._fact_conf[var] = step_conf
                    self.variable_bindings[var] = val
                self._derived_rules.add(rule.id)
                new_facts_added = True

                if goal is not None and goal in facts:
                    return facts

            if not new_facts_added:
                break

        return facts

    # --------------------------------------------------------
    # 推理二：反向链
    # --------------------------------------------------------

    def backward_chain(self, goal: str,
                       known_facts: Dict[str, Any],
                       max_depth: int = 10) -> Optional[Dict[str, Any]]:
        """
        反向链推理：从目标出发 BFS 搜索能推导出目标的规则链

        Returns:
            含目标变量的事实字典；不可达返回 None
        """
        self._begin_run(known_facts)

        if goal in known_facts:
            return {goal: known_facts[goal]}

        queue = deque()
        queue.append((goal, [], 0, dict(known_facts), dict(self._fact_conf)))
        visited_goals = set()

        while queue:
            current_goal, rule_chain, depth, current_facts, current_conf = queue.popleft()

            if depth > max_depth or current_goal in visited_goals:
                continue
            visited_goals.add(current_goal)

            for rule in self.rule_graph.get_rules_by_output(current_goal):
                if not _rule_participates(rule):
                    continue  # D.3：休眠/归档规则不参与演绎
                matched = self._match_rule_inputs(rule, current_facts)
                if matched is None:
                    continue

                outputs = self._apply_rule(rule, matched)
                if current_goal not in outputs:
                    continue

                input_conf = min(
                    (current_conf.get(v, 1.0) for v in matched), default=1.0
                )
                step_conf = round(rule.confidence * input_conf, 4)
                new_chain = rule_chain + [rule.id]
                self.reasoning_trace.create_step(
                    rule.id, ReasoningMethod.BACKWARD,
                    inputs=dict(matched), outputs=dict(outputs),
                    confidence=step_conf, chain=list(new_chain)
                )

                new_facts = dict(current_facts)
                new_facts.update(outputs)
                new_conf = dict(current_conf)
                for var in outputs:
                    new_conf[var] = step_conf
                    self._fact_conf[var] = step_conf

                if goal in new_facts:
                    self._last_facts = dict(new_facts)
                    return new_facts

                queue.append((goal, new_chain, depth + 1, new_facts, new_conf))

        return None

    # --------------------------------------------------------
    # 推理三：溯因
    # --------------------------------------------------------

    def abductive_reasoning(self, observation: str,
                            possible_rules: Optional[List[str]] = None,
                            facts: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """
        溯因推理：从观察结果反推最可能的解释（按置信度降序）

        若给定 facts 能补全某解释的假设输入，则前向验证该假设并标记 verified。
        """
        self._begin_run(facts or {})
        explanations: List[Dict[str, Any]] = []
        rule_ids = possible_rules or list(self.rule_graph.rules.keys())

        for rule_id in rule_ids:
            rule = self.rule_graph.get_rule(rule_id)
            if not rule or observation not in rule.outputs:
                continue
            if not _rule_participates(rule):
                continue  # D.3：休眠/归档规则不参与溯因

            hypothesis = {inp: "?" + inp for inp in rule.inputs}
            explanation = {
                "rule_id": rule.id,
                "rule_name": rule.name,
                "hypothesis": hypothesis,
                "confidence": rule.confidence,
                "reasoning": "观察到{0}，可能由「{1}」导致".format(observation, rule.name)
            }

            # 假设验证：事实可补全假设时，直接应用规则验证；否则标记缺失输入
            filled = {inp: facts[inp] for inp in rule.inputs if facts and inp in facts}
            if rule.inputs and len(filled) == len(rule.inputs):
                outputs = self._apply_rule(rule, filled)
                explanation["verified"] = bool(outputs.get(observation))
                explanation["hypothesis_filled"] = filled
            else:
                explanation["verified"] = None
                explanation["missing_inputs"] = [
                    inp for inp in rule.inputs if not (facts and inp in facts)
                ]

            explanations.append(explanation)

        explanations.sort(key=lambda x: x["confidence"], reverse=True)
        return explanations

    # --------------------------------------------------------
    # 推理四：反事实
    # --------------------------------------------------------

    def counterfactual_reasoning(self, fact: str, alternative_value: Any,
                                 baseline_facts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        反事实推理：替换事实值 → 分别跑正向链 → 比较基线与假设世界的后果差异

        Args:
            fact: 要替换的变量名
            alternative_value: 替代值
            baseline_facts: 基线事实（缺省用上次 forward_chain 的输入）
        """
        baseline = dict(baseline_facts) if baseline_facts is not None else dict(self._last_facts)

        self._begin_run(baseline)
        baseline_result = self._forward_core(baseline, None, 50)

        cf_facts = dict(baseline)
        cf_facts[fact] = alternative_value
        # 重置推导状态但保留同一份录像（基线与假设世界步骤连续记录）
        self._reset_derivation(cf_facts)
        cf_result = self._forward_core(cf_facts, None, 50)

        differences: Dict[str, Dict[str, Any]] = {}
        for var, val in cf_result.items():
            if var not in baseline_result:
                differences[var] = {"baseline": None, "counterfactual": val}
            elif baseline_result[var] != val:
                differences[var] = {
                    "baseline": baseline_result[var],
                    "counterfactual": val
                }
        # 基线有而假设世界失去的结论（如 even_sum 因前件不再成立而消失）
        for var, val in baseline_result.items():
            if var not in cf_result:
                differences[var] = {"baseline": val, "counterfactual": None}

        return {
            "counterfactual_assumption": {fact: alternative_value},
            "baseline_facts": baseline,
            "baseline_derived": baseline_result,
            "derived_consequences": cf_result,
            "differences": differences,
            "changed": bool(differences),
            "reasoning_steps": len(self.reasoning_trace.steps)
        }

    # --------------------------------------------------------
    # 规则匹配与应用
    # --------------------------------------------------------

    def _match_rule_inputs(self, rule: Rule,
                           facts: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """规则输入变量与事实匹配；任一必需输入缺失返回 None"""
        matched: Dict[str, Any] = {}
        for input_var in rule.inputs:
            if input_var in facts:
                matched[input_var] = facts[input_var]
            else:
                return None
        return matched

    def _apply_rule(self, rule: Rule, inputs: Dict[str, Any]) -> Dict[str, Any]:
        """按形式化表达式应用规则，产出输出事实（7类表达式解释器）"""
        head, args = _parse_expression(rule.formal_expression)
        if head is None:
            return {}

        if head == "op":
            return self._apply_op(args, inputs)
        if head == "imp":
            return self._apply_imp(args, inputs)
        if head == "eq":
            return self._apply_eq(args, inputs)
        if head == "prop":
            return self._apply_prop(args, inputs)
        if head == "def":
            return self._apply_def(args, inputs)
        if head == "forall":
            return self._apply_quantifier("forall", args, inputs)
        if head == "exists":
            return self._apply_quantifier("exists", args, inputs)
        return {}

    def _apply_op(self, args: List[str], inputs: Dict[str, Any]) -> Dict[str, Any]:
        """op(A, B, Result, OPERATOR)：算术 + - * / % 与比较 < > <= >= == !="""
        if len(args) != 4:
            return {}
        a_tok, b_tok, result_var, op_tok = args
        operator = _strip_quotes(op_tok)
        result_var = _strip_quotes(result_var)

        found_a, va = self._resolve_operand(a_tok, inputs)
        found_b, vb = self._resolve_operand(b_tok, inputs)
        if not (found_a and found_b):
            return {}
        if result_var in inputs:
            return {}

        fa, fb = _try_float(va), _try_float(vb)
        try:
            if fa is not None and fb is not None:
                if operator == '+':
                    return {result_var: fa + fb}
                if operator == '-':
                    return {result_var: fa - fb}
                if operator == '*':
                    return {result_var: fa * fb}
                if operator == '/':
                    return {result_var: "division_by_zero"} if fb == 0 else {result_var: fa / fb}
                if operator == '%':
                    return {result_var: "modulo_by_zero"} if fb == 0 else {result_var: fa % fb}
                if operator == '<':
                    return {result_var: fa < fb}
                if operator == '>':
                    return {result_var: fa > fb}
                if operator == '<=':
                    return {result_var: fa <= fb}
                if operator == '>=':
                    return {result_var: fa >= fb}
                if operator == '==':
                    return {result_var: fa == fb}
                if operator == '!=':
                    return {result_var: fa != fb}
            else:
                # 非数值比较（字符串相等性）
                if operator == '==':
                    return {result_var: va == vb}
                if operator == '!=':
                    return {result_var: va != vb}
                # 未知运算符：记录符号表达式，不编造数值
                return {result_var: "({0} {1} {2})".format(va, operator, vb)}
        except (ValueError, TypeError, ZeroDivisionError):
            return {result_var: "({0} {1} {2})".format(va, operator, vb)}
        return {}

    def _apply_imp(self, args: List[str], inputs: Dict[str, Any]) -> Dict[str, Any]:
        """imp(Antecedent, Consequent)：前件可为嵌套 and/or/not 组合"""
        if len(args) != 2:
            return {}
        antecedent, consequent = args
        consequent = _strip_quotes(consequent)
        if consequent in inputs:
            return {}

        guard = self._eval_guard(antecedent, inputs)
        if guard is True:
            return {consequent: True}
        if guard is False:
            return {"not_" + consequent: True}
        return {}  # 前件未知，不推出任何结论（三值逻辑）

    def _eval_guard(self, guard: str, inputs: Dict[str, Any]) -> Optional[bool]:
        """
        求值蕴含前件（支持嵌套 and/or/not）

        Returns:
            True/False 可判定；None 表示前件含未知变量（三值逻辑）
        """
        guard = guard.strip()
        head, args = _parse_expression(guard)

        if head == "and":
            values = [self._eval_guard(a, inputs) for a in args]
            if any(v is False for v in values):
                return False
            if all(v is True for v in values):
                return True
            return None
        if head == "or":
            values = [self._eval_guard(a, inputs) for a in args]
            if any(v is True for v in values):
                return True
            if all(v is False for v in values):
                return False
            return None
        if head == "not":
            if not args:
                return None
            inner = self._eval_guard(args[0], inputs)
            return None if inner is None else (not inner)

        # 原子命题：查事实表
        atom = _strip_quotes(guard)
        if atom in inputs:
            return bool(inputs[atom])
        return None

    def _apply_eq(self, args: List[str], inputs: Dict[str, Any]) -> Dict[str, Any]:
        """eq(X, Y)：等式传递（已知一侧推另一侧），双侧已知且不等则报矛盾"""
        if len(args) != 2:
            return {}
        left = _strip_quotes(args[0])
        right = _strip_quotes(args[1])
        in_l, in_r = left in inputs, right in inputs

        if in_l and not in_r:
            return {right: inputs[left]}
        if in_r and not in_l:
            return {left: inputs[right]}
        if in_l and in_r:
            fl, fr = _try_float(inputs[left]), _try_float(inputs[right])
            if fl is not None and fr is not None:
                if abs(fl - fr) > 1e-9:
                    key = "contradiction_{0}_{1}".format(left, right)
                    return {key: "{0}={1} != {2}={3}".format(
                        left, inputs[left], right, inputs[right])}
            elif inputs[left] != inputs[right]:
                key = "contradiction_{0}_{1}".format(left, right)
                return {key: "{0}={1} != {2}={3}".format(
                    left, inputs[left], right, inputs[right])}
        return {}

    def _apply_prop(self, args: List[str], inputs: Dict[str, Any]) -> Dict[str, Any]:
        """prop(X, Property)：X 具有属性 Property"""
        if len(args) != 2:
            return {}
        subject = _strip_quotes(args[0])
        prop = _strip_quotes(args[1])
        if subject in inputs:
            return {"{0}_has_{1}".format(subject, prop): True}
        return {}

    def _apply_def(self, args: List[str], inputs: Dict[str, Any]) -> Dict[str, Any]:
        """def(X, Definition)：X 被定义为 Definition，定义满足则 X 成立"""
        if len(args) != 2:
            return {}
        defined = _strip_quotes(args[0])
        definition = _strip_quotes(args[1])
        if definition in inputs and defined not in inputs:
            return {defined: inputs[definition]}
        return {}

    def _apply_quantifier(self, kind: str, args: List[str],
                          inputs: Dict[str, Any]) -> Dict[str, Any]:
        """forall/exists(Var, Statement)：量词处理（B.1记录语义，B.3实例化增强）"""
        if len(args) != 2:
            return {}
        var = _strip_quotes(args[0])
        statement = _strip_quotes(args[1])
        return {"{0}_{1}".format(kind, var): statement}

    def _resolve_operand(self, token: str,
                         inputs: Dict[str, Any]) -> Tuple[bool, Any]:
        """解析运算对象：变量 → 字面量数字 → 失败"""
        token = _strip_quotes(token)
        if token in inputs:
            return True, inputs[token]
        f = _try_float(token)
        if f is not None:
            return True, f
        return False, None

    # --------------------------------------------------------
    # 文本理解（reason 入口辅助）
    # --------------------------------------------------------

    def _select_mode(self, text: str) -> str:
        """按问题类型启发式选择推理方式"""
        if re.search(r'如果|假设|要是|倘若', text) and re.search(r'=', text):
            return "counterfactual"
        if re.search(r'为什么|原因|为何|什么导致|怎么解释', text):
            return "abductive"
        if re.search(r'如何|怎样|需要|要得到|怎么求', text):
            return "backward"
        return "forward"

    def _extract_facts_from_text(self, text: str) -> Dict[str, Any]:
        """
        从自然语言文本抽取可推理事实（轻量模式匹配）

        支持：偶数陈述 / 加法 / 乘法 / 平方。抽取不到返回空 dict。
        """
        facts: Dict[str, Any] = {}

        # 偶数陈述："10和6都是偶数" / "10是偶数"（句式含偶数则取全句数字）
        if re.search(r'偶数', text):
            even_nums = re.findall(r'\d+(?:\.\d+)?', text)
        else:
            even_nums = re.findall(r'(\d+(?:\.\d+)?)\s*(?:是|为)\s*偶数', text)
        even_slots = ["even_a", "even_b", "even_c", "even_d"]
        for i, num in enumerate(even_nums[:len(even_slots)]):
            facts[even_slots[i]] = True

        # 加法："7+5" / "7加5" / "计算7加5"
        add_m = re.search(r'(\d+(?:\.\d+)?)\s*(?:\+|加)\s*(\d+(?:\.\d+)?)', text)
        if add_m:
            facts["a"] = float(add_m.group(1))
            facts["b"] = float(add_m.group(2))

        # 乘法："6乘3" / "6*3"
        mul_m = re.search(r'(\d+(?:\.\d+)?)\s*(?:\*|乘|×)\s*(\d+(?:\.\d+)?)', text)
        if mul_m:
            facts["x"] = float(mul_m.group(1))
            facts["y"] = float(mul_m.group(2))

        # 平方："计算6的平方"
        sq_m = re.search(r'计算\s*(\d+(?:\.\d+)?)\s*的平方', text)
        if sq_m:
            facts["num"] = float(sq_m.group(1))

        return facts

    def _find_mentioned_vars(self, text: str) -> List[str]:
        """找出文本中提及的规则图变量（ASCII标识符边界，兼容中文相邻字符）"""
        mentioned = []
        # D.3：仅从参与推理（active/promoted）的规则收集变量，休眠/归档规则不触发目标
        all_vars = set()
        for _r in self.rule_graph.rules.values():
            if not _rule_participates(_r):
                continue
            all_vars.update(_r.outputs)
            all_vars.update(_r.inputs)
        for var in sorted(all_vars):
            # \b 在中文语境失效（汉字属Unicode词字符），改用ASCII边界环视
            pattern = r'(?<![a-zA-Z0-9_]){0}(?![a-zA-Z0-9_])'.format(re.escape(var))
            if re.search(pattern, text):
                mentioned.append(var)
        return mentioned

    def _detect_backward_goal(self, text: str, facts: Dict[str, Any]) -> Optional[str]:
        """反向模式目标识别：文本提及且当前未知的图输出变量"""
        for var in self._find_mentioned_vars(text):
            if var not in facts and self.rule_graph.get_rules_by_output(var):
                return var
        return None

    def _parse_counterfactual_from_text(self, text: str) -> Optional[Tuple[str, Any]]:
        """解析 "如果 var=value 会怎样" 句式"""
        m = re.search(
            r'如果\s*([a-zA-Z_]\w*)\s*=\s*(\d+(?:\.\d+)?)', text
        )
        if m:
            return m.group(1), float(m.group(2))
        return None

    # --------------------------------------------------------
    # 运行状态与导出
    # --------------------------------------------------------

    def _begin_run(self, facts: Dict[str, Any]) -> None:
        """开启新一轮推理：重置录像/置信度表/已触发规则集"""
        self._run_counter += 1
        self.reasoning_trace = ReasoningTrace()
        self._reset_derivation(facts)
        self.variable_bindings.update(facts)

    def _reset_derivation(self, facts: Dict[str, Any]) -> None:
        """重置推导状态（置信度表+已触发规则集），保留推理录像"""
        self._fact_conf = {k: 1.0 for k in facts}
        self._derived_rules = set()

    def clear_history(self) -> None:
        """清空推理历史与变量绑定"""
        self.reasoning_trace.clear()
        self.variable_bindings = {}
        self._last_facts = {}

    def get_reasoning_summary(self) -> Dict[str, Any]:
        """推理摘要（步数/方式分布/规则覆盖）"""
        summary = self.reasoning_trace.get_summary()
        summary["run_counter"] = self._run_counter
        return summary

    def export_history(self, filename: str) -> None:
        """导出推理历史到 JSON 文件"""
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(self.reasoning_trace.to_dict(), f, ensure_ascii=False, indent=2)


# ============================================================
# 内置规则图（数学/逻辑基础公理与定理）
# ============================================================

def build_builtin_rule_graph() -> RuleGraph:
    """
    构建内置规则图（对齐参考实现 build_comprehensive_rule_graph）

    覆盖：算术运算 / 加法定律 / 偶数理论 / 逻辑传递 / 平方 / 分配律
    """
    rg = RuleGraph()

    rules = [
        # ---- 算术运算 ----
        Rule(
            id="addition", type=RuleType.OPERATION, name="加法运算",
            description="计算两个数的和",
            formal_expression="op(a, b, a_plus_b, '+')",
            inputs=["a", "b"], outputs=["a_plus_b"], confidence=0.99
        ),
        Rule(
            id="multiplication", type=RuleType.OPERATION, name="乘法运算",
            description="计算两个数的乘积",
            formal_expression="op(x, y, x_times_y, '*')",
            inputs=["x", "y"], outputs=["x_times_y"], confidence=0.99
        ),
        Rule(
            id="subtraction", type=RuleType.OPERATION, name="减法运算",
            description="计算两个数的差",
            formal_expression="op(a, b, a_minus_b, '-')",
            inputs=["a", "b"], outputs=["a_minus_b"], confidence=0.99
        ),
        # ---- 加法定律 ----
        Rule(
            id="add_commutative", type=RuleType.THEOREM, name="加法交换律",
            description="a+b = b+a",
            formal_expression="eq(a_plus_b, b_plus_a)",
            inputs=["a_plus_b"], outputs=["b_plus_a"], confidence=0.99
        ),
        Rule(
            id="add_identity", type=RuleType.AXIOM, name="加法恒等元",
            description="a+0 = a",
            formal_expression="eq(a_plus_0, a)",
            inputs=["a_plus_0"], outputs=["a"], confidence=0.95
        ),
        # ---- 偶数理论 ----
        Rule(
            id="even_definition", type=RuleType.AXIOM, name="偶数定义",
            description="偶数定义为能被2整除的数",
            formal_expression="def(even, divisible_by_2)",
            inputs=["divisible_by_2"], outputs=["even"], confidence=0.98
        ),
        Rule(
            id="even_sum_theorem", type=RuleType.THEOREM, name="偶数之和定理",
            description="两个偶数的和是偶数",
            formal_expression="imp(and(even_a, even_b), even_sum)",
            inputs=["even_a", "even_b"], outputs=["even_sum"], confidence=0.97
        ),
        Rule(
            id="even_check", type=RuleType.OPERATION, name="偶数检查",
            description="检查数被2除的余数",
            formal_expression="op(num, 2, divisible_by_2, '%')",
            inputs=["num"], outputs=["divisible_by_2"], confidence=0.96
        ),
        # ---- 逻辑定理 ----
        Rule(
            id="transitivity", type=RuleType.THEOREM, name="传递性",
            description="如果a>b且b>c，则a>c",
            formal_expression="imp(and(a_gt_b, b_gt_c), a_gt_c)",
            inputs=["a_gt_b", "b_gt_c"], outputs=["a_gt_c"], confidence=0.96
        ),
        Rule(
            id="implication_transitivity", type=RuleType.THEOREM, name="蕴含传递性",
            description="如果A⇒B且B⇒C，则A⇒C",
            formal_expression="imp(and(A_implies_B, B_implies_C), A_implies_C)",
            inputs=["A_implies_B", "B_implies_C"], outputs=["A_implies_C"],
            confidence=0.95
        ),
        # ---- 代数 ----
        Rule(
            id="square_definition", type=RuleType.AXIOM, name="平方定义",
            description="数的平方是该数乘以自身",
            formal_expression="op(num, num, square, '*')",
            inputs=["num"], outputs=["square"], confidence=0.99
        ),
        Rule(
            id="distributive_law", type=RuleType.THEOREM, name="分配律",
            description="a*(b+c) = a*b + a*c",
            formal_expression="eq(a_times_b_plus_c, a_times_b_plus_a_times_c)",
            inputs=["a_times_b_plus_c"], outputs=["a_times_b_plus_a_times_c"],
            confidence=0.97
        ),
    ]

    for rule in rules:
        rg.add_rule(rule)
    rg.build_dependency_edges()
    return rg
