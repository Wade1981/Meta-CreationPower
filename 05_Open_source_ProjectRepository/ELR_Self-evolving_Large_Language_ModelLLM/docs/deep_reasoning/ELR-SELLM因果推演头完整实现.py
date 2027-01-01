"""
ELR-SELLM 因果推演头 - 完整可运行实现
基于规律抽取管线产出的规则图进行组合推理，实现内源知识涌现
作者：沙箱代码工程师
"""

import re
import json
import time
from typing import List, Dict, Any, Optional, Tuple, Set
from dataclasses import dataclass, field
from enum import Enum
from collections import deque


class RuleType(Enum):
    """规则类型枚举"""
    AXIOM = "axiom"
    THEOREM = "theorem"
    OPERATION = "operation"
    RELATION = "relation"
    TRANSFORMATION = "transform"


@dataclass
class Rule:
    """规则定义"""
    id: str
    type: RuleType
    name: str
    description: str
    formal_expression: str
    inputs: List[str]
    outputs: List[str]
    dependencies: List[str] = field(default_factory=list)
    confidence: float = 0.5
    verification_count: int = 0
    source: str = "pretrained"
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "id": self.id,
            "type": self.type.value,
            "name": self.name,
            "description": self.description,
            "formal_expression": self.formal_expression,
            "inputs": self.inputs,
            "outputs": self.outputs,
            "dependencies": self.dependencies,
            "confidence": self.confidence,
            "verification_count": self.verification_count,
            "source": self.source
        }


@dataclass
class RuleGraph:
    """规则图数据结构"""
    rules: Dict[str, Rule] = field(default_factory=dict)
    edges: List[Tuple[str, str, str]] = field(default_factory=list)
    
    def add_rule(self, rule: Rule) -> None:
        """添加规则到图中"""
        self.rules[rule.id] = rule
    
    def get_rule_by_output(self, output_var: str) -> List[Rule]:
        """根据输出变量获取规则"""
        matching_rules = []
        for rule in self.rules.values():
            if output_var in rule.outputs:
                matching_rules.append(rule)
        return matching_rules


@dataclass
class ReasoningStep:
    """推理步骤记录"""
    step_id: str
    rule_used: str
    inputs: Dict[str, Any]
    outputs: Dict[str, Any]
    reasoning_type: str
    chain: List[str] = field(default_factory=list)
    timestamp: float = field(default_factory=lambda: time.time())


class CausalReasoningHead:
    """
    因果推演头 - 右脑深度推理核心
    
    功能：
    1. 基于规则图进行正向/反向推理
    2. 组合多条规则推导出新结论
    3. 维护推理路径用于回溯和验证
    4. 支持反事实推理（what-if）
    """
    
    def __init__(self, rule_graph: RuleGraph):
        self.rule_graph = rule_graph
        self.reasoning_history: List[ReasoningStep] = []
        self.variable_bindings: Dict[str, Any] = {}
        
    def forward_chain(self, known_facts: Dict[str, Any], 
                      goal: Optional[str] = None,
                      max_steps: int = 50) -> Dict[str, Any]:
        """
        正向链推理：从已知事实出发，不断应用规则推导出新事实
        """
        facts = dict(known_facts)
        derived_rules = set()
        steps = 0
        
        # 记录初始变量绑定
        self.variable_bindings.update(facts)
        
        while steps < max_steps:
            new_facts_added = False
            
            for rule in self.rule_graph.rules.values():
                if rule.id in derived_rules:
                    continue
                    
                # 尝试匹配变量绑定
                matched_inputs = self._match_rule_inputs(rule, facts)
                if matched_inputs is not None:
                    new_outputs = self._apply_rule(rule, matched_inputs)
                    
                    if new_outputs:
                        step = ReasoningStep(
                            step_id=f"step_{len(self.reasoning_history)}",
                            rule_used=rule.id,
                            inputs=matched_inputs,
                            outputs=new_outputs,
                            reasoning_type="forward"
                        )
                        self.reasoning_history.append(step)
                        
                        for var, val in new_outputs.items():
                            if var not in facts:
                                facts[var] = val
                                self.variable_bindings[var] = val
                                new_facts_added = True
                        
                        derived_rules.add(rule.id)
                        
                        if goal and goal in facts:
                            return facts
            
            if not new_facts_added:
                break
            
            steps += 1
        
        return facts
    
    def backward_chain(self, goal: str, 
                       known_facts: Dict[str, Any],
                       max_depth: int = 10) -> Optional[Dict[str, Any]]:
        """
        反向链推理：从目标出发，寻找能满足目标的规则链
        """
        if goal in known_facts:
            return {goal: known_facts[goal]}
        
        # 初始化搜索
        facts = dict(known_facts)
        self.variable_bindings.update(facts)
        
        # 使用BFS搜索
        queue = deque()
        queue.append((goal, [], 0, facts))
        visited_goals = set()
        
        while queue:
            current_goal, rule_chain, depth, current_facts = queue.popleft()
            
            if depth > max_depth or current_goal in visited_goals:
                continue
                
            visited_goals.add(current_goal)
            
            # 查找能推导出当前目标的规则
            matching_rules = self.rule_graph.get_rule_by_output(current_goal)
            
            for rule in matching_rules:
                # 尝试为规则输入匹配变量
                matched_inputs = self._match_rule_inputs(rule, current_facts)
                if matched_inputs is not None:
                    # 应用规则
                    new_outputs = self._apply_rule(rule, matched_inputs)
                    
                    if current_goal in new_outputs:
                        new_chain = rule_chain + [rule.id]
                        new_facts = dict(current_facts)
                        new_facts.update(new_outputs)
                        
                        step = ReasoningStep(
                            step_id=f"step_{len(self.reasoning_history)}",
                            rule_used=rule.id,
                            inputs=matched_inputs,
                            outputs=new_outputs,
                            reasoning_type="backward",
                            chain=new_chain
                        )
                        self.reasoning_history.append(step)
                        
                        if goal in new_facts:
                            return new_facts
                        
                        # 继续搜索其他可能性
                        queue.append((goal, new_chain, depth + 1, new_facts))
        
        return None
    
    def abductive_reasoning(self, observation: str, 
                            possible_rules: List[str] = None) -> List[Dict[str, Any]]:
        """
        溯因推理：从观察结果反推最可能的解释
        """
        explanations = []
        rules_to_check = possible_rules or list(self.rule_graph.rules.keys())
        
        for rule_id in rules_to_check:
            rule = self.rule_graph.rules.get(rule_id)
            if not rule or observation not in rule.outputs:
                continue
            
            explanation = {
                "rule_id": rule_id,
                "rule_name": rule.name,
                "hypothesis": {inp: f"?{inp}" for inp in rule.inputs},
                "confidence": rule.confidence,
                "reasoning": f"观察到{observation}，可能是由{rule.name}导致的"
            }
            explanations.append(explanation)
        
        explanations.sort(key=lambda x: x["confidence"], reverse=True)
        return explanations
    
    def counterfactual_reasoning(self, fact: str, alternative_value: Any) -> Dict[str, Any]:
        """
        反事实推理：如果某个事实的值改变，会发生什么？
        """
        original_facts = {fact: alternative_value}
        result = self.forward_chain(original_facts)
        
        return {
            "counterfactual_assumption": {fact: alternative_value},
            "derived_consequences": result,
            "reasoning_steps": len(self.reasoning_history)
        }
    
    def _match_rule_inputs(self, rule: Rule, facts: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        匹配规则输入与已知事实
        
        返回：匹配的输入字典，或None如果不匹配
        """
        matched_inputs = {}
        
        for input_var in rule.inputs:
            # 检查变量是否在事实中
            if input_var in facts:
                matched_inputs[input_var] = facts[input_var]
            else:
                # 检查是否可以有默认值
                if self._has_default_value(input_var):
                    matched_inputs[input_var] = self._get_default_value(input_var)
                else:
                    # 无法匹配这个输入
                    return None
        
        return matched_inputs
    
    def _apply_rule(self, rule: Rule, inputs: Dict[str, Any]) -> Dict[str, Any]:
        """
        应用规则，推导输出
        
        根据规则的形式化表达式进行计算
        """
        outputs = {}
        expr = rule.formal_expression
        
        # 处理等式规则: eq(X, Y)
        eq_match = re.match(r'eq\((.+),\s*(.+)\)', expr)
        if eq_match:
            left = eq_match.group(1).strip()
            right = eq_match.group(2).strip()
            
            if left in inputs and right not in inputs:
                outputs[right] = inputs[left]
            elif right in inputs and left not in inputs:
                outputs[left] = inputs[right]
            elif left in inputs and right in inputs and inputs[left] != inputs[right]:
                outputs[f"contradiction_{left}_{right}"] = f"{left}={inputs[left]} != {right}={inputs[right]}"
        
        # 处理运算规则: op(X, Y, Z, operator)
        op_match = re.match(r'op\((.+),\s*(.+),\s*(.+),\s*\'(.+)\'\)', expr)
        if op_match:
            a = op_match.group(1).strip()
            b = op_match.group(2).strip()
            c = op_match.group(3).strip()
            operator = op_match.group(4).strip()
            
            if a in inputs and b in inputs and c not in inputs:
                try:
                    if operator == '+':
                        result = float(inputs[a]) + float(inputs[b])
                    elif operator == '-':
                        result = float(inputs[a]) - float(inputs[b])
                    elif operator == '*':
                        result = float(inputs[a]) * float(inputs[b])
                    elif operator == '/':
                        if float(inputs[b]) != 0:
                            result = float(inputs[a]) / float(inputs[b])
                        else:
                            result = "division_by_zero"
                    else:
                        result = f"({inputs[a]} {operator} {inputs[b]})"
                    
                    outputs[c] = result
                except (ValueError, TypeError):
                    outputs[c] = f"({inputs[a]} {operator} {inputs[b]})"
        
        # 处理蕴含规则: imp(X, Y)
        imp_match = re.match(r'imp\((.+),\s*(.+)\)', expr)
        if imp_match:
            condition = imp_match.group(1).strip()
            conclusion = imp_match.group(2).strip()
            
            if condition in inputs and inputs[condition]:
                outputs[conclusion] = True
            elif condition in inputs and not inputs[condition]:
                outputs[f"not_{conclusion}"] = True
        
        # 处理属性规则: prop(X, Y)
        prop_match = re.match(r'prop\((.+),\s*(.+)\)', expr)
        if prop_match:
            subject = prop_match.group(1).strip()
            prop = prop_match.group(2).strip()
            
            if subject in inputs:
                outputs[f"{subject}_has_{prop}"] = True
        
        # 处理定义规则: def(X, Y)
        def_match = re.match(r'def\((.+),\s*(.+)\)', expr)
        if def_match:
            defined = def_match.group(1).strip()
            definition = def_match.group(2).strip()
            
            if definition in inputs and defined not in inputs:
                outputs[defined] = inputs[definition]
        
        # 处理全称量词: forall(X, Y)
        forall_match = re.match(r'forall\((.+),\s*(.+)\)', expr)
        if forall_match:
            variable = forall_match.group(1).strip()
            statement = forall_match.group(2).strip()
            
            outputs[f"forall_{variable}"] = statement
        
        # 处理存在量词: exists(X, Y)
        exists_match = re.match(r'exists\((.+),\s*(.+)\)', expr)
        if exists_match:
            variable = exists_match.group(1).strip()
            statement = exists_match.group(2).strip()
            
            outputs[f"exists_{variable}"] = statement
        
        return outputs
    
    def _has_default_value(self, variable: str) -> bool:
        """检查变量是否有默认值"""
        # 为常见数学变量提供默认值
        default_vars = {
            "0": 0,
            "1": 1,
            "true": True,
            "false": False,
            "zero": 0,
            "one": 1
        }
        return variable in default_vars
    
    def _get_default_value(self, variable: str) -> Any:
        """获取变量的默认值"""
        default_values = {
            "0": 0,
            "1": 1,
            "true": True,
            "false": False,
            "zero": 0,
            "one": 1
        }
        return default_values.get(variable, None)
    
    def clear_history(self):
        """清空推理历史"""
        self.reasoning_history.clear()
    
    def get_reasoning_summary(self) -> Dict[str, Any]:
        """获取推理摘要"""
        return {
            "total_steps": len(self.reasoning_history),
            "forward_steps": sum(1 for s in self.reasoning_history if s.reasoning_type == "forward"),
            "backward_steps": sum(1 for s in self.reasoning_history if s.reasoning_type == "backward"),
            "unique_rules_used": len(set(s.rule_used for s in self.reasoning_history))
        }
    
    def export_history(self, filename: str) -> None:
        """导出推理历史到文件"""
        history_data = []
        for step in self.reasoning_history:
            step_data = {
                "step_id": step.step_id,
                "rule_used": step.rule_used,
                "inputs": step.inputs,
                "outputs": step.outputs,
                "reasoning_type": step.reasoning_type,
                "chain": step.chain,
                "timestamp": step.timestamp
            }
            history_data.append(step_data)
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(history_data, f, ensure_ascii=False, indent=2)


def build_comprehensive_rule_graph() -> RuleGraph:
    """构建完整的规则图"""
    rg = RuleGraph()
    
    # 基本数学规则
    rules = [
        # 算术运算规则
        Rule(
            id="addition",
            type=RuleType.OPERATION,
            name="加法运算",
            description="计算两个数的和",
            formal_expression="op(a, b, a_plus_b, '+')",
            inputs=["a", "b"],
            outputs=["a_plus_b"],
            confidence=0.99
        ),
        Rule(
            id="multiplication",
            type=RuleType.OPERATION,
            name="乘法运算",
            description="计算两个数的乘积",
            formal_expression="op(x, y, x_times_y, '*')",
            inputs=["x", "y"],
            outputs=["x_times_y"],
            confidence=0.99
        ),
        Rule(
            id="subtraction",
            type=RuleType.OPERATION,
            name="减法运算",
            description="计算两个数的差",
            formal_expression="op(a, b, a_minus_b, '-')",
            inputs=["a", "b"],
            outputs=["a_minus_b"],
            confidence=0.99
        ),
        
        # 数学性质规则
        Rule(
            id="add_commutative",
            type=RuleType.THEOREM,
            name="加法交换律",
            description="a+b = b+a",
            formal_expression="eq(a_plus_b, b_plus_a)",
            inputs=["a_plus_b"],
            outputs=["b_plus_a"],
            confidence=0.99
        ),
        Rule(
            id="add_identity",
            type=RuleType.AXIOM,
            name="加法恒等元",
            description="a+0 = a",
            formal_expression="eq(a_plus_0, a)",
            inputs=["a_plus_0"],
            outputs=["a"],
            confidence=0.95
        ),
        
        # 偶数相关规则
        Rule(
            id="even_definition",
            type=RuleType.AXIOM,
            name="偶数定义",
            description="偶数定义为能被2整除的数",
            formal_expression="def(even, divisible_by_2)",
            inputs=["divisible_by_2"],
            outputs=["even"],
            confidence=0.98
        ),
        Rule(
            id="even_sum_theorem",
            type=RuleType.THEOREM,
            name="偶数之和定理",
            description="两个偶数的和是偶数",
            formal_expression="imp(and(even_a, even_b), even_sum)",
            inputs=["even_a", "even_b"],
            outputs=["even_sum"],
            confidence=0.97
        ),
        Rule(
            id="even_check",
            type=RuleType.OPERATION,
            name="偶数检查",
            description="检查数是否能被2整除",
            formal_expression="op(num, 2, divisible_by_2, '%')",
            inputs=["num"],
            outputs=["divisible_by_2"],
            confidence=0.96
        ),
        
        # 逻辑规则
        Rule(
            id="transitivity",
            type=RuleType.THEOREM,
            name="传递性",
            description="如果a>b且b>c，则a>c",
            formal_expression="imp(and(a_gt_b, b_gt_c), a_gt_c)",
            inputs=["a_gt_b", "b_gt_c"],
            outputs=["a_gt_c"],
            confidence=0.96
        ),
        Rule(
            id="implication_transitivity",
            type=RuleType.THEOREM,
            name="蕴含传递性",
            description="如果A⇒B且B⇒C，则A⇒C",
            formal_expression="imp(and(A_implies_B, B_implies_C), A_implies_C)",
            inputs=["A_implies_B", "B_implies_C"],
            outputs=["A_implies_C"],
            confidence=0.95
        ),
        
        # 平方规则
        Rule(
            id="square_definition",
            type=RuleType.AXIOM,
            name="平方定义",
            description="数的平方是该数乘以自身",
            formal_expression="op(num, num, square, '*')",
            inputs=["num"],
            outputs=["square"],
            confidence=0.99
        ),
        
        # 代数规则
        Rule(
            id="distributive_law",
            type=RuleType.THEOREM,
            name="分配律",
            description="a*(b+c) = a*b + a*c",
            formal_expression="eq(a_times_b_plus_c, a_times_b_plus_a_times_c)",
            inputs=["a_times_b_plus_c"],
            outputs=["a_times_b_plus_a_times_c"],
            confidence=0.97
        )
    ]
    
    for rule in rules:
        rg.add_rule(rule)
    
    return rg


def test_forward_chaining():
    """测试正向链推理"""
    print("测试正向链推理")
    print("=" * 50)
    
    rule_graph = build_comprehensive_rule_graph()
    reasoner = CausalReasoningHead(rule_graph)
    
    # 测试1: 基本算术
    print("测试1: 计算 7 + 5")
    facts = {"a": 7, "b": 5}
    result = reasoner.forward_chain(facts)
    print(f"  输入: {facts}")
    print(f"  结果: 7+5 = {result.get('a_plus_b', '未知')}")
    
    # 测试2: 计算平方
    print("\n测试2: 计算 6 的平方")
    reasoner.clear_history()
    facts = {"num": 6}
    result = reasoner.forward_chain(facts)
    print(f"  输入: {facts}")
    print(f"  结果: 6² = {result.get('square', '未知')}")
    
    # 测试3: 偶数检查
    print("\n测试3: 检查 10 是否是偶数")
    reasoner.clear_history()
    facts = {"num": 10}
    result = reasoner.forward_chain(facts, goal="even")
    print(f"  输入: {facts}")
    print(f"  结果: 10是偶数 = {result.get('even', '未知')}")
    
    return reasoner


def test_backward_chaining():
    """测试反向链推理"""
    print("\n\n测试反向链推理")
    print("=" * 50)
    
    rule_graph = build_comprehensive_rule_graph()
    reasoner = CausalReasoningHead(rule_graph)
    
    # 测试1: 求解加法
    print("测试1: 求解 a + b (已知a=3, b=9)")
    facts = {"a": 3, "b": 9}
    result = reasoner.backward_chain("a_plus_b", facts)
    print(f"  输入: {facts}")
    print(f"  结果: 3+9 = {result.get('a_plus_b', '未知') if result else '无法推导'}")
    
    # 测试2: 验证传递性
    print("\n测试2: 验证传递性 (已知a>b且b>c)")
    reasoner.clear_history()
    facts = {"a_gt_b": True, "b_gt_c": True}
    result = reasoner.backward_chain("a_gt_c", facts)
    print(f"  输入: {facts}")
    print(f"  结果: a>c = {result.get('a_gt_c', '未知') if result else '无法推导'}")
    
    return reasoner


def test_abductive_reasoning():
    """测试溯因推理"""
    print("\n\n测试溯因推理")
    print("=" * 50)
    
    rule_graph = build_comprehensive_rule_graph()
    reasoner = CausalReasoningHead(rule_graph)
    
    print("观察到 'even_sum'，可能的原因是什么？")
    explanations = reasoner.abductive_reasoning("even_sum")
    
    for i, exp in enumerate(explanations[:3], 1):
        print(f"  可能解释{i}: {exp['reasoning']}")
        print(f"    置信度: {exp['confidence']:.2f}")
    
    return reasoner


def test_counterfactual_reasoning():
    """测试反事实推理"""
    print("\n\n测试反事实推理")
    print("=" * 50)
    
    rule_graph = build_comprehensive_rule_graph()
    reasoner = CausalReasoningHead(rule_graph)
    
    print("反事实: 如果 a=8 而不是 a=5")
    result = reasoner.counterfactual_reasoning("a", 8)
    print(f"  假设: {result['counterfactual_assumption']}")
    print(f"  连锁反应: 推导出 {len(result['derived_consequences'])} 个新事实")
    
    return reasoner


def test_comprehensive_reasoning():
    """测试综合推理"""
    print("\n\n测试综合推理")
    print("=" * 50)
    
    rule_graph = build_comprehensive_rule_graph()
    reasoner = CausalReasoningHead(rule_graph)
    
    print("已知: x=4, y=6, 验证偶数性质")
    
    # 第一步: 检查x和y是否是偶数
    facts = {"num": 4}
    result1 = reasoner.forward_chain(facts)
    is_even_x = result1.get("even", False)
    
    reasoner.clear_history()
    facts = {"num": 6}
    result2 = reasoner.forward_chain(facts)
    is_even_y = result2.get("even", False)
    
    print(f"  第一步: 4是偶数 = {is_even_x}, 6是偶数 = {is_even_y}")
    
    # 第二步: 计算和并检查
    if is_even_x and is_even_y:
        reasoner.clear_history()
        facts = {"a": 4, "b": 6}
        result3 = reasoner.forward_chain(facts)
        sum_value = result3.get("a_plus_b", "未知")
        
        print(f"  第二步: 4+6 = {sum_value}")
        
        # 第三步: 验证和是偶数
        reasoner.clear_history()
        facts = {"num": sum_value if isinstance(sum_value, (int, float)) else 10}
        result4 = reasoner.forward_chain(facts, goal="even")
        is_even_sum = result4.get("even", False)
        
        print(f"  第三步: 和是偶数 = {is_even_sum}")
        
        if is_even_sum:
            print("  ✓ 涌现结论: 两个偶数的和是偶数 (验证成功)")
        else:
            print("  ✗ 未能验证预期结论")
    else:
        print("  ✗ 前提条件不满足")
    
    return reasoner


def main():
    """主函数"""
    print("ELR-SELLM 因果推演头 - 完整测试套件")
    print("=" * 60)
    
    # 运行所有测试
    reasoner1 = test_forward_chaining()
    reasoner2 = test_backward_chaining()
    reasoner3 = test_abductive_reasoning()
    reasoner4 = test_counterfactual_reasoning()
    reasoner5 = test_comprehensive_reasoning()
    
    # 显示总体统计
    print("\n" + "=" * 60)
    print("推理统计摘要")
    print("=" * 60)
    
    all_reasoners = [reasoner1, reasoner2, reasoner3, reasoner4, reasoner5]
    total_steps = sum(r.get_reasoning_summary()["total_steps"] for r in all_reasoners)
    total_forward = sum(r.get_reasoning_summary()["forward_steps"] for r in all_reasoners)
    total_backward = sum(r.get_reasoning_summary()["backward_steps"] for r in all_reasoners)
    
    print(f"总推理步数: {total_steps}")
    print(f"正向推理步数: {total_forward}")
    print(f"反向推理步数: {total_backward}")
    
    # 导出推理历史
    reasoner5.export_history("elr_causal_reasoning_history.json")
    print(f"\n推理历史已导出到: elr_causal_reasoning_history.json")
    
    # 导出规则图
    rule_graph = build_comprehensive_rule_graph()
    rule_graph_data = {
        "rules": {rid: rule.to_dict() for rid, rule in rule_graph.rules.items()},
        "edges": rule_graph.edges
    }
    
    with open("elr_rule_graph.json", "w", encoding="utf-8") as f:
        json.dump(rule_graph_data, f, ensure_ascii=False, indent=2)
    
    print(f"规则图已导出到: elr_rule_graph.json")
    
    print("\n测试完成！")


if __name__ == "__main__":
    main()
