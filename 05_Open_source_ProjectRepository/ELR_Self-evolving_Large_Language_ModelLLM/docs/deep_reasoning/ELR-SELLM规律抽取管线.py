"""
ELR-SELLM 规律抽取管线 - 完整实现
领域：数学/逻辑（第一阶段）
作者：沙箱代码工程师
"""

import re
import json
from typing import List, Dict, Any, Optional, Tuple, Set
from dataclasses import dataclass, field, asdict
from enum import Enum
import time


class RuleType(Enum):
    """规律类型枚举"""
    AXIOM = "axiom"           # 公理（不可证明的基础真理）
    THEOREM = "theorem"       # 定理（可证明的命题）
    OPERATION = "operation"   # 运算规则
    RELATION = "relation"     # 关系定义
    TRANSFORMATION = "transform"  # 变换规则


@dataclass
class Rule:
    """
    规律单元 - 核心数据结构
    
    这是ELR-SELLM内源知识的原子单位，
    替代传统知识库中的"条目"。
    """
    id: str
    type: RuleType
    name: str
    description: str
    
    # 规律的形式化表达
    formal_expression: str
    
    # 规律的输入输出签名
    inputs: List[str]
    outputs: List[str]
    
    # 依赖的其他规律ID（用于构建推理图）
    dependencies: List[str] = field(default_factory=list)
    
    # 置信度（0-1），随验证次数动态调整
    confidence: float = 0.5
    
    # 验证次数
    verification_count: int = 0
    
    # 来源（预训练提炼/自主推导/人工注入）
    source: str = "pretrained"
    
    def to_dict(self) -> Dict[str, Any]:
        """将Rule对象转换为可JSON序列化的字典"""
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
    """
    规律图谱 - 动态记忆池的底层结构
    
    替代传统向量知识库，用图结构存储规律及其关联。
    """
    rules: Dict[str, Rule] = field(default_factory=dict)
    edges: List[Tuple[str, str, str]] = field(default_factory=list)  # (source, target, relation)


class RuleExtractionEngine:
    """
    规律抽取引擎
    
    从原始语料/训练数据中，提炼可形式化的规律。
    这是ELR-SELLM区别于传统LLM的核心模块。
    """
    
    def __init__(self):
        self.rule_graph = RuleGraph()
        self.patterns = self._initialize_patterns()
        
    def _initialize_patterns(self) -> Dict[str, List[Tuple[str, Any]]]:
        """
        初始化规律匹配模式
        
        改进：每个模式包含正则表达式和对应的规则生成器函数
        """
        return {
            "definition": [
                (r'设\s*([^，。]+?)\s*为\s*([^，。]+)', self._create_definition_rule),
                (r'定义\s*([^，。]+?)\s*为\s*([^，。]+)', self._create_definition_rule),
                (r'称\s*([^，。]+?)\s*为\s*([^，。]+)', self._create_definition_rule),
            ],
            "equality": [
                (r'([^，。:：]+?)\s*=\s*([^，。]+)', self._create_equality_rule),
                (r'([^，。:：]+?)\s*等于\s*([^，。]+)', self._create_equality_rule),
                (r'([^，。:：]+?)\s*等价于\s*([^，。]+)', self._create_equality_rule),
            ],
            "operation": [
                (r'([a-zA-Z0-9]+)\s*([\+\-\*/])\s*([a-zA-Z0-9]+)\s*=\s*([a-zA-Z0-9]+)', 
                 self._create_operation_rule),
                (r'([^，。]+?)\s*加\s*([^，。]+?)\s*等于\s*([^，。]+)', 
                 lambda m: self._create_operation_rule_zh(m, '+')),
                (r'([^，。]+?)\s*减\s*([^，。]+?)\s*等于\s*([^，。]+)', 
                 lambda m: self._create_operation_rule_zh(m, '-')),
            ],
            "implication": [
                (r'如果\s*([^，。]+?)\s*[，,]\s*则\s*([^，。]+)', self._create_implication_rule),
                (r'若\s*([^，。]+?)\s*[，,]\s*则\s*([^，。]+)', self._create_implication_rule),
                (r'只要\s*([^，。]+?)\s*[，,]\s*就\s*([^，。]+)', self._create_implication_rule),
            ],
            "property": [
                (r'([^，。]+?)\s*具有\s*([^，。]+)', self._create_property_rule),
                (r'([^，。]+?)\s*满足\s*([^，。]+)', self._create_property_rule),
            ],
            "quantifier": [
                (r'对于任意\s*([^，。]+?)\s*[，,]\s*([^，。]+)', self._create_quantifier_rule),
                (r'存在\s*([^，。]+?)\s*[，,]\s*使得\s*([^，。]+)', self._create_existence_rule),
            ],
        }
    
    def extract_from_text(self, text: str, source: str = "pretrained") -> List[Rule]:
        """
        从文本中抽取规律
        
        Args:
            text: 输入文本（数学/逻辑语料）
            source: 来源标识
            
        Returns:
            抽取到的规律列表
        """
        extracted_rules = []
        
        # 按句分割
        sentences = self._split_sentences(text)
        
        for sentence in sentences:
            rules = self._extract_single_sentence(sentence, source)
            if rules:
                extracted_rules.extend(rules)
                
        return extracted_rules
    
    def _split_sentences(self, text: str) -> List[str]:
        """智能分句，保留数学公式完整性"""
        # 先保护公式内的句号
        protected = text.replace("。", "．").replace(".", "⋅")
        
        # 按标点分句
        sentences = re.split(r'[；;。．！!？?\n]', protected)
        
        # 过滤空白句
        return [s.strip() for s in sentences if s.strip()]
    
    def _extract_single_sentence(self, sentence: str, source: str) -> List[Rule]:
        """从单句中抽取规律"""
        extracted_rules = []
        
        for category, pattern_list in self.patterns.items():
            for pattern, rule_creator in pattern_list:
                match = re.search(pattern, sentence)
                if match:
                    try:
                        rule = rule_creator(match, sentence, source, category)
                        if rule:
                            extracted_rules.append(rule)
                            # 添加到图谱
                            self.rule_graph.rules[rule.id] = rule
                    except Exception as e:
                        # 调试用：打印错误但继续处理
                        continue
        
        return extracted_rules
    
    def _create_definition_rule(self, match: re.Match, sentence: str, 
                               source: str, category: str) -> Optional[Rule]:
        """创建定义规则"""
        defined_term = match.group(1).strip()
        definition = match.group(2).strip()
        
        rule_id = f"rule_{len(self.rule_graph.rules)}_{abs(hash(sentence)) % 10000}"
        
        return Rule(
            id=rule_id,
            type=RuleType.AXIOM,
            name=f"定义: {defined_term}",
            description=sentence,
            formal_expression=f"def({defined_term}, {definition})",
            inputs=[definition],
            outputs=[defined_term],
            dependencies=[],
            source=source
        )
    
    def _create_equality_rule(self, match: re.Match, sentence: str, 
                             source: str, category: str) -> Optional[Rule]:
        """创建等式规则"""
        left = match.group(1).strip()
        right = match.group(2).strip()
        
        # 过滤掉包含中文标点的部分
        if "：" in left or ":" in left:
            # 去掉标签，如"加法交换律："
            left = re.sub(r'^[^:：]*[:：]\s*', '', left)
        
        rule_id = f"rule_{len(self.rule_graph.rules)}_{abs(hash(sentence)) % 10000}"
        
        return Rule(
            id=rule_id,
            type=RuleType.RELATION,
            name=f"等式: {left} = {right}",
            description=sentence,
            formal_expression=f"eq({left}, {right})",
            inputs=[left],
            outputs=[right],
            dependencies=[],
            source=source
        )
    
    def _create_operation_rule(self, match: re.Match, sentence: str, 
                              source: str, category: str) -> Optional[Rule]:
        """创建运算规则（数学符号版）"""
        left = match.group(1).strip()
        op = match.group(2).strip()
        right = match.group(3).strip()
        result = match.group(4).strip()
        
        rule_id = f"rule_{len(self.rule_graph.rules)}_{abs(hash(sentence)) % 10000}"
        
        return Rule(
            id=rule_id,
            type=RuleType.OPERATION,
            name=f"运算: {left} {op} {right} = {result}",
            description=sentence,
            formal_expression=f"op({left}, {right}, {result}, '{op}')",
            inputs=[left, right],
            outputs=[result],
            dependencies=[],
            source=source
        )
    
    def _create_operation_rule_zh(self, match: re.Match, sentence: str, 
                                 source: str, category: str, op: str) -> Optional[Rule]:
        """创建运算规则（中文版）"""
        left = match.group(1).strip()
        right = match.group(2).strip()
        result = match.group(3).strip()
        
        rule_id = f"rule_{len(self.rule_graph.rules)}_{abs(hash(sentence)) % 10000}"
        
        return Rule(
            id=rule_id,
            type=RuleType.OPERATION,
            name=f"运算: {left} {op} {right} = {result}",
            description=sentence,
            formal_expression=f"op({left}, {right}, {result}, '{op}')",
            inputs=[left, right],
            outputs=[result],
            dependencies=[],
            source=source
        )
    
    def _create_implication_rule(self, match: re.Match, sentence: str, 
                                source: str, category: str) -> Optional[Rule]:
        """创建蕴含规则"""
        condition = match.group(1).strip()
        conclusion = match.group(2).strip()
        
        rule_id = f"rule_{len(self.rule_graph.rules)}_{abs(hash(sentence)) % 10000}"
        
        return Rule(
            id=rule_id,
            type=RuleType.THEOREM,
            name=f"蕴含: 如果{condition[:20]}...",
            description=sentence,
            formal_expression=f"imp({condition}, {conclusion})",
            inputs=[condition],
            outputs=[conclusion],
            dependencies=[],
            source=source
        )
    
    def _create_property_rule(self, match: re.Match, sentence: str, 
                             source: str, category: str) -> Optional[Rule]:
        """创建属性规则"""
        subject = match.group(1).strip()
        property_desc = match.group(2).strip()
        
        rule_id = f"rule_{len(self.rule_graph.rules)}_{abs(hash(sentence)) % 10000}"
        
        return Rule(
            id=rule_id,
            type=RuleType.RELATION,
            name=f"属性: {subject} 具有 {property_desc}",
            description=sentence,
            formal_expression=f"prop({subject}, {property_desc})",
            inputs=[subject],
            outputs=[property_desc],
            dependencies=[],
            source=source
        )
    
    def _create_quantifier_rule(self, match: re.Match, sentence: str, 
                               source: str, category: str) -> Optional[Rule]:
        """创建全称量词规则"""
        variable = match.group(1).strip()
        statement = match.group(2).strip()
        
        rule_id = f"rule_{len(self.rule_graph.rules)}_{abs(hash(sentence)) % 10000}"
        
        return Rule(
            id=rule_id,
            type=RuleType.THEOREM,
            name=f"全称: ∀{variable}, {statement[:20]}...",
            description=sentence,
            formal_expression=f"forall({variable}, {statement})",
            inputs=[variable],
            outputs=[statement],
            dependencies=[],
            source=source
        )
    
    def _create_existence_rule(self, match: re.Match, sentence: str, 
                              source: str, category: str) -> Optional[Rule]:
        """创建存在量词规则"""
        variable = match.group(1).strip()
        statement = match.group(2).strip()
        
        rule_id = f"rule_{len(self.rule_graph.rules)}_{abs(hash(sentence)) % 10000}"
        
        return Rule(
            id=rule_id,
            type=RuleType.THEOREM,
            name=f"存在: ∃{variable}, {statement[:20]}...",
            description=sentence,
            formal_expression=f"exists({variable}, {statement})",
            inputs=[variable],
            outputs=[statement],
            dependencies=[],
            source=source
        )
    
    def build_dependency_graph(self):
        """
        构建规律之间的依赖关系
        
        这是实现"推理链"的基础。
        规律A依赖规律B，意味着在推演时需要先激活B。
        """
        # 先清空边
        self.rule_graph.edges.clear()
        
        # 为每个规则清空依赖
        for rule in self.rule_graph.rules.values():
            rule.dependencies.clear()
        
        # 建立变量到规则的映射
        var_to_rules: Dict[str, List[str]] = {}
        for rule_id, rule in self.rule_graph.rules.items():
            for output in rule.outputs:
                if output not in var_to_rules:
                    var_to_rules[output] = []
                var_to_rules[output].append(rule_id)
        
        # 建立依赖：如果规则的输入是其他规则的输出
        for rule_id, rule in self.rule_graph.rules.items():
            for input_var in rule.inputs:
                if input_var in var_to_rules:
                    for provider_id in var_to_rules[input_var]:
                        if provider_id != rule_id:
                            rule.dependencies.append(provider_id)
                            self.rule_graph.edges.append(
                                (provider_id, rule_id, "provides_input")
                            )


class RuleValidator:
    """
    规律验证器
    
    负责验证抽取的规律是否自洽。
    这是ELR-SELLM"纠错自洽头"的简化原型。
    """
    
    def __init__(self, rule_graph: RuleGraph):
        self.rule_graph = rule_graph
        
    def validate_consistency(self) -> List[Dict[str, Any]]:
        """
        验证规律图谱的一致性
        
        Returns:
            不一致项列表
        """
        inconsistencies = []
        
        # 1. 检查循环依赖
        cycles = self._detect_cycles()
        for cycle in cycles:
            inconsistencies.append({
                "type": "cycle_dependency",
                "description": f"检测到循环依赖: {' -> '.join(cycle)}",
                "severity": "high"
            })
        
        # 2. 检查矛盾规律
        contradictions = self._detect_contradictions()
        for contra in contradictions:
            inconsistencies.append({
                "type": "contradiction",
                "description": f"规律矛盾: {contra[0]} vs {contra[1]}",
                "severity": "critical"
            })
        
        # 3. 检查孤立规律（没有依赖也没有被依赖）
        isolated = self._detect_isolated_rules()
        for rule_id in isolated:
            rule = self.rule_graph.rules[rule_id]
            inconsistencies.append({
                "type": "isolated_rule",
                "description": f"孤立规律: {rule.name} ({rule_id})",
                "severity": "low"
            })
        
        return inconsistencies
    
    def _detect_cycles(self) -> List[List[str]]:
        """检测循环依赖（DFS）"""
        graph = {rule_id: rule.dependencies for rule_id, rule in self.rule_graph.rules.items()}
        
        visited = set()
        rec_stack = set()
        cycles = []
        
        def dfs(node, path):
            visited.add(node)
            rec_stack.add(node)
            
            for neighbor in graph.get(node, []):
                if neighbor not in visited:
                    if dfs(neighbor, path + [neighbor]):
                        return True
                elif neighbor in rec_stack:
                    # 找到环
                    cycle_start = path.index(neighbor) if neighbor in path else 0
                    cycles.append(path[cycle_start:] + [neighbor])
                    return True
            
            rec_stack.remove(node)
            return False
        
        for rule_id in self.rule_graph.rules:
            if rule_id not in visited:
                dfs(rule_id, [rule_id])
        
        return cycles
    
    def _detect_contradictions(self) -> List[Tuple[str, str]]:
        """检测矛盾规律（同名输入不同输出）"""
        contradictions = []
        
        # 按输入分组
        input_to_rules: Dict[str, List[Rule]] = {}
        for rule in self.rule_graph.rules.values():
            input_key = ','.join(sorted(rule.inputs))
            if input_key not in input_to_rules:
                input_to_rules[input_key] = []
            input_to_rules[input_key].append(rule)
        
        # 检查每组
        for input_key, rules in input_to_rules.items():
            if len(rules) > 1:
                # 检查输出是否一致
                for i in range(len(rules)):
                    for j in range(i + 1, len(rules)):
                        r1, r2 = rules[i], rules[j]
                        if set(r1.outputs) != set(r2.outputs):
                            contradictions.append((r1.id, r2.id))
        
        return contradictions
    
    def _detect_isolated_rules(self) -> List[str]:
        """检测孤立规律（既没有依赖也没有被依赖）"""
        # 计算入度（被依赖次数）
        indegree: Dict[str, int] = {rule_id: 0 for rule_id in self.rule_graph.rules}
        
        for rule in self.rule_graph.rules.values():
            for dep in rule.dependencies:
                if dep in indegree:
                    indegree[dep] += 1
        
        isolated = []
        for rule_id, rule in self.rule_graph.rules.items():
            # 既没有依赖别人（出度为0），也没有被别人依赖（入度为0）
            if not rule.dependencies and indegree[rule_id] == 0:
                isolated.append(rule_id)
        
        return isolated


def main():
    """主函数演示"""
    print("=" * 60)
    print("ELR-SELLM 规律抽取管线 - 完整演示")
    print("=" * 60)
    
    # 初始化引擎
    engine = RuleExtractionEngine()
    
    # 示例语料（数学/逻辑领域）
    corpus = """
    设 a 和 b 为实数。如果 a = b，则 a + c = b + c。
    加法交换律：a + b = b + a。
    乘法分配律：a * (b + c) = a * b + a * c。
    对于任意实数 x，x + 0 = x。
    存在一个数 0，使得对于任意 a，a + 0 = a。
    如果 a > b 且 b > c，则 a > c。
    偶数定义为能被 2 整除的数。
    两个偶数的和是偶数。
    """
    
    print("\n[输入语料]")
    print(corpus)
    
    # 抽取规律
    print("\n[抽取到的规律]")
    rules = engine.extract_from_text(corpus)
    for rule in rules:
        print(f"  [{rule.type.value}] {rule.name}")
        print(f"    形式化: {rule.formal_expression}")
        print(f"    输入: {rule.inputs}")
        print(f"    输出: {rule.outputs}")
        print()
    
    # 构建依赖图
    print("[构建依赖关系]")
    engine.build_dependency_graph()
    
    dependency_found = False
    for rule_id, rule in engine.rule_graph.rules.items():
        if rule.dependencies:
            dependency_found = True
            dep_names = [engine.rule_graph.rules[d].name for d in rule.dependencies]
            print(f"  {rule.name} 依赖: {dep_names}")
    
    if not dependency_found:
        print("  （未发现依赖关系）")
    
    # 验证一致性
    print("\n[一致性验证]")
    validator = RuleValidator(engine.rule_graph)
    issues = validator.validate_consistency()
    
    if not issues:
        print("  ✓ 未发现一致性问题")
    else:
        for issue in issues:
            print(f"  [{issue['severity']}] {issue['description']}")
    
    # 输出统计
    print(f"\n[统计]")
    print(f"  规律总数: {len(engine.rule_graph.rules)}")
    print(f"  依赖边数: {len(engine.rule_graph.edges)}")
    print(f"  一致性问题: {len(issues)}")
    
    # 导出为JSON
    export_data = {
        "rules": {rid: r.to_dict() for rid, r in engine.rule_graph.rules.items()},
        "edges": engine.rule_graph.edges,
        "statistics": {
            "total_rules": len(engine.rule_graph.rules),
            "total_edges": len(engine.rule_graph.edges),
            "domain": "mathematics_logic"
        }
    }
    
    with open("elr_sellm_rules.json", "w", encoding="utf-8") as f:
        json.dump(export_data, f, ensure_ascii=False, indent=2)
    
    print(f"\n  ✓ 规律已导出至 elr_sellm_rules.json")
    
    return engine.rule_graph


if __name__ == "__main__":
    main()
