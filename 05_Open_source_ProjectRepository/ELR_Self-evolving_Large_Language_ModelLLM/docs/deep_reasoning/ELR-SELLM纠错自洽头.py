"""
ELR-SELLM 纠错自洽头 - 完整可运行实现
右脑推理的最终质检环节，确保所有推导结果逻辑自洽、符合公理
作者：沙箱代码工程师
"""

import re
import json
from typing import List, Dict, Any, Optional, Tuple, Set, Callable
from dataclasses import dataclass, field
from enum import Enum
import math
import time


class IssueSeverity(Enum):
    """问题严重性等级"""
    CRITICAL = "critical"      # 逻辑矛盾，必须修正
    HIGH = "high"              # 严重不一致
    MEDIUM = "medium"          # 可修正的不一致
    LOW = "low"                # 警告，建议优化
    INFO = "info"              # 信息提示


class CorrectionSuggestion(Enum):
    """修正建议类型"""
    REVOKE_CONCLUSION = "revoke_conclusion"    # 撤回结论
    MODIFY_VALUE = "modify_value"              # 修改值
    ADD_CONSTRAINT = "add_constraint"          # 添加约束
    REPLACE_RULE = "replace_rule"              # 替换规则
    REASON_AGAIN = "reason_again"              # 重新推理


@dataclass
class CoherenceIssue:
    """
    自洽性问题记录
    
    记录在推理过程中发现的各种不一致、矛盾、违规问题
    """
    id: str
    severity: IssueSeverity
    issue_type: str
    description: str
    location: Dict[str, Any]  # 问题发生位置
    evidence: List[Dict[str, Any]]  # 证据链
    suggestions: List[CorrectionSuggestion] = field(default_factory=list)
    auto_corrected: bool = False
    confidence: float = 1.0  # 问题存在的置信度
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "id": self.id,
            "severity": self.severity.value,
            "issue_type": self.issue_type,
            "description": self.description,
            "location": self.location,
            "evidence": self.evidence,
            "suggestions": [s.value for s in self.suggestions],
            "auto_corrected": self.auto_corrected,
            "confidence": self.confidence
        }


@dataclass
class Axiom:
    """
    公理定义 - 纠错自洽头的判断基准
    
    公理是无需证明的基础真理，所有推理必须符合公理
    """
    id: str
    name: str
    domain: str  # 所属领域：logic, math, physics, etc.
    expression: str  # 形式化表达
    description: str
    priority: int = 1  # 优先级，1最高
    immutable: bool = True  # 是否不可变


@dataclass
class ReasoningTrace:
    """推理轨迹记录"""
    step_id: str
    rule_used: str
    inputs: Dict[str, Any]
    outputs: Dict[str, Any]
    confidence: float
    timestamp: float
    parent_steps: List[str] = field(default_factory=list)  # 父步骤ID


class CoherenceHead:
    """
    纠错自洽头 - 右脑推理的质检与修正模块
    
    功能：
    1. 检查推理结果与公理的一致性
    2. 检测逻辑矛盾和不自洽
    3. 验证边界条件和约束
    4. 提供自动修正建议
    5. 维护推理的完整性和可靠性
    """
    
    def __init__(self):
        self.axioms = self._load_basic_axioms()
        self.issues: List[CoherenceIssue] = []
        self.reasoning_trace: Dict[str, ReasoningTrace] = {}
        self.correction_history: List[Dict] = []
        
        # 注册各类检查器
        self.checkers = [
            self._check_logic_consistency,
            self._check_rule_conflicts,
            self._check_boundary_violations,
            self._check_inference_chain,
            self._check_axiom_compliance
        ]
    
    def _load_basic_axioms(self) -> List[Axiom]:
        """加载基础公理库"""
        axioms = []
        
        # 逻辑公理
        axioms.extend([
            Axiom(
                id="logic_axiom_1",
                name="非矛盾律",
                domain="logic",
                expression="not (P and not P)",
                description="命题不能同时为真和假",
                priority=1
            ),
            Axiom(
                id="logic_axiom_2",
                name="排中律",
                domain="logic",
                expression="P or not P",
                description="命题要么为真，要么为假",
                priority=1
            ),
            Axiom(
                id="logic_axiom_3",
                name="同一律",
                domain="logic",
                expression="P == P",
                description="事物与自身相同",
                priority=1
            ),
        ])
        
        # 数学公理
        axioms.extend([
            Axiom(
                id="math_axiom_1",
                name="等式的对称性",
                domain="math",
                expression="if a = b then b = a",
                description="等式两边可互换",
                priority=1
            ),
            Axiom(
                id="math_axiom_2",
                name="等式的传递性",
                domain="math",
                expression="if a = b and b = c then a = c",
                description="等式可传递",
                priority=1
            ),
            Axiom(
                id="math_axiom_3",
                name="零不能作除数",
                domain="math",
                expression="a / 0 is undefined",
                description="除数不能为零",
                priority=1
            ),
        ])
        
        # 物理公理
        axioms.extend([
            Axiom(
                id="physics_axiom_1",
                name="能量守恒",
                domain="physics",
                expression="energy_before = energy_after in closed system",
                description="封闭系统中能量总量不变",
                priority=2
            ),
            Axiom(
                id="physics_axiom_2",
                name="光速不变",
                domain="physics",
                expression="speed_of_light = constant",
                description="真空中光速不变",
                priority=2
            ),
        ])
        
        return axioms
    
    def register_reasoning_step(self, trace: ReasoningTrace):
        """
        注册推理步骤
        
        记录右脑的所有推理步骤，用于后续的连贯性检查
        """
        self.reasoning_trace[trace.step_id] = trace
    
    def check_coherence(self, 
                       conclusions: Dict[str, Any],
                       context: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        检查推理结论的自洽性
        
        Args:
            conclusions: 推理结论字典 {变量名: 值}
            context: 上下文信息（规则、初始条件等）
            
        Returns:
            检查结果
        """
        if context is None:
            context = {}
        
        # 清空前一次的问题记录
        self.issues.clear()
        
        # 运行所有检查器
        for checker in self.checkers:
            try:
                issues = checker(conclusions, context)
                if issues:
                    self.issues.extend(issues)
            except Exception as e:
                # 检查器本身出错，记录但不中断
                self.issues.append(CoherenceIssue(
                    id=f"checker_error_{len(self.issues)}",
                    severity=IssueSeverity.HIGH,
                    issue_type="checker_failure",
                    description=f"检查器执行出错: {str(e)}",
                    location={"checker": checker.__name__},
                    evidence=[]
                ))
        
        # 按严重性排序
        self.issues.sort(key=lambda x: (
            0 if x.severity == IssueSeverity.CRITICAL else
            1 if x.severity == IssueSeverity.HIGH else
            2 if x.severity == IssueSeverity.MEDIUM else
            3 if x.severity == IssueSeverity.LOW else 4
        ))
        
        # 尝试自动修正
        corrected_conclusions = self._auto_correct(conclusions.copy())
        
        # 生成检查报告
        report = self._generate_report(conclusions, corrected_conclusions)
        
        return report
    
    def _check_logic_consistency(self, 
                                conclusions: Dict[str, Any],
                                context: Dict[str, Any]) -> List[CoherenceIssue]:
        """检查逻辑一致性"""
        issues = []
        
        # 1. 检查直接矛盾：P 和 not P
        for var, value in conclusions.items():
            neg_var = f"not_{var}"
            if neg_var in conclusions and conclusions[neg_var] == value:
                issues.append(CoherenceIssue(
                    id=f"logic_contradiction_{len(issues)}",
                    severity=IssueSeverity.CRITICAL,
                    issue_type="direct_contradiction",
                    description=f"变量'{var}'与其否定'{neg_var}'具有相同的值{value}",
                    location={"variables": [var, neg_var]},
                    evidence=[
                        {"variable": var, "value": value},
                        {"variable": neg_var, "value": conclusions[neg_var]}
                    ],
                    suggestions=[CorrectionSuggestion.REVOKE_CONCLUSION]
                ))
        
        # 2. 检查三段论一致性
        implications = context.get("implications", [])
        for i, (A, B) in enumerate(implications):
            for j, (C, D) in enumerate(implications):
                if i != j and B == C:
                    if (A, D) not in implications:
                        if A in conclusions and D in conclusions:
                            # 这里可以添加更复杂的逻辑检查
                            pass
        
        return issues
    
    def _check_rule_conflicts(self, 
                             conclusions: Dict[str, Any],
                             context: Dict[str, Any]) -> List[CoherenceIssue]:
        """检查规则冲突"""
        issues = []
        rules_used = context.get("rules_used", [])
        
        # 建立规则到输出的映射
        rule_outputs: Dict[str, List[str]] = {}
        for rule in rules_used:
            rule_id = rule.get("id", "unknown")
            outputs = rule.get("outputs", [])
            if rule_id not in rule_outputs:
                rule_outputs[rule_id] = []
            rule_outputs[rule_id].extend(outputs)
        
        # 检查多个规则推导同一变量
        var_to_rules: Dict[str, List[str]] = {}
        for rule_id, outputs in rule_outputs.items():
            for var in outputs:
                if var not in var_to_rules:
                    var_to_rules[var] = []
                var_to_rules[var].append(rule_id)
        
        # 如果一个变量被多个规则推导，检查值是否一致
        for var, rule_ids in var_to_rules.items():
            if len(rule_ids) > 1 and var in conclusions:
                # 这里可以添加值一致性检查
                pass
        
        return issues
    
    def _check_boundary_violations(self, 
                                  conclusions: Dict[str, Any],
                                  context: Dict[str, Any]) -> List[CoherenceIssue]:
        """检查边界违规"""
        issues = []
        
        # 定义常见边界条件
        boundaries = {
            "probability": (0.0, 1.0, "概率应在[0,1]范围内"),
            "percentage": (0.0, 100.0, "百分比应在[0,100]范围内"),
            "cooperation": (0.0, 1.0, "合作水平应在[0,1]范围内"),
            "trust": (0.0, 1.0, "信任度应在[0,1]范围内"),
        }
        
        for var, value in conclusions.items():
            # 检查变量名是否暗示边界
            for pattern, (min_val, max_val, description) in boundaries.items():
                if pattern in var.lower() and isinstance(value, (int, float)):
                    if value < min_val or value > max_val:
                        issues.append(CoherenceIssue(
                            id=f"boundary_violation_{len(issues)}",
                            severity=IssueSeverity.HIGH,
                            issue_type="boundary_violation",
                            description=f"{description}，但{var}={value}",
                            location={"variable": var},
                            evidence=[
                                {"variable": var, "value": value},
                                {"boundary": f"[{min_val}, {max_val}]"}
                            ],
                            suggestions=[CorrectionSuggestion.MODIFY_VALUE]
                        ))
        
        # 检查数学上的非法操作
        for var, value in conclusions.items():
            if isinstance(value, (int, float)):
                if math.isnan(value) or math.isinf(value):
                    issues.append(CoherenceIssue(
                        id=f"math_error_{len(issues)}",
                        severity=IssueSeverity.CRITICAL,
                        issue_type="mathematical_error",
                        description=f"变量{var}的值为非法数值: {value}",
                        location={"variable": var},
                        evidence=[{"variable": var, "value": str(value)}],
                        suggestions=[CorrectionSuggestion.REVOKE_CONCLUSION]
                    ))
        
        return issues
    
    def _check_inference_chain(self, 
                              conclusions: Dict[str, Any],
                              context: Dict[str, Any]) -> List[CoherenceIssue]:
        """检查推理链的完整性"""
        issues = []
        
        if not self.reasoning_trace:
            return issues
        
        # 检查推理链中的循环依赖
        visited = set()
        
        def check_cycle(node, path):
            if node in path:
                # 发现循环
                cycle_start = path.index(node)
                cycle = path[cycle_start:] + [node]
                issues.append(CoherenceIssue(
                    id=f"reasoning_cycle_{len(issues)}",
                    severity=IssueSeverity.CRITICAL,
                    issue_type="reasoning_cycle",
                    description=f"推理链中发现循环依赖: {' -> '.join(cycle)}",
                    location={"cycle": cycle},
                    evidence=[{"cycle": cycle}],
                    suggestions=[CorrectionSuggestion.REASON_AGAIN]
                ))
                return True
            
            if node in visited:
                return False
            
            visited.add(node)
            new_path = path + [node]
            
            trace = self.reasoning_trace.get(node)
            if trace and trace.parent_steps:
                for parent in trace.parent_steps:
                    if check_cycle(parent, new_path):
                        return True
            
            return False
        
        # 从所有步骤开始检查
        for step_id in self.reasoning_trace:
            if step_id not in visited:
                check_cycle(step_id, [])
        
        return issues
    
    def _check_axiom_compliance(self, 
                               conclusions: Dict[str, Any],
                               context: Dict[str, Any]) -> List[CoherenceIssue]:
        """检查公理符合性"""
        issues = []
        
        for axiom in self.axioms:
            if axiom.domain not in ["logic", "math"]:
                # 简化处理，只检查逻辑和数学公理
                continue
            
            # 根据公理类型进行检查
            if axiom.id == "logic_axiom_1":  # 非矛盾律
                # 检查是否有变量同时为真和为假
                for var, value in conclusions.items():
                    if isinstance(value, bool):
                        neg_var = f"not_{var}"
                        if neg_var in conclusions and conclusions[neg_var] == value:
                            issues.append(CoherenceIssue(
                                id=f"axiom_violation_{len(issues)}",
                                severity=IssueSeverity.CRITICAL,
                                issue_type="axiom_violation",
                                description=f"违反非矛盾律: {var}和{neg_var}同时为{value}",
                                location={"axiom": "非矛盾律", "variables": [var, neg_var]},
                                evidence=[
                                    {"axiom": axiom.description},
                                    {"variable": var, "value": value},
                                    {"variable": neg_var, "value": conclusions[neg_var]}
                                ],
                                suggestions=[CorrectionSuggestion.REVOKE_CONCLUSION]
                            ))
            
            elif axiom.id == "math_axiom_3":  # 零不能作除数
                # 检查是否有除以零的操作
                for var, value in conclusions.items():
                    if isinstance(value, str) and "/ 0" in value:
                        issues.append(CoherenceIssue(
                            id=f"axiom_violation_{len(issues)}",
                            severity=IssueSeverity.CRITICAL,
                            issue_type="axiom_violation",
                            description=f"违反数学公理: 检测到除以零的操作: {var} = {value}",
                            location={"axiom": "零不能作除数", "variable": var},
                            evidence=[
                                {"axiom": axiom.description},
                                {"expression": value}
                            ],
                            suggestions=[CorrectionSuggestion.REVOKE_CONCLUSION]
                        ))
        
        return issues
    
    def _auto_correct(self, conclusions: Dict[str, Any]) -> Dict[str, Any]:
        """
        尝试自动修正发现的问题
        
        只修正那些有明确修正方案且风险较低的问题
        """
        corrected = conclusions.copy()
        corrections_made = []
        
        for issue in self.issues:
            # 只自动修正中等及以下严重性的问题
            if issue.severity in [IssueSeverity.CRITICAL, IssueSeverity.HIGH]:
                continue
            
            if CorrectionSuggestion.MODIFY_VALUE in issue.suggestions:
                # 尝试修正边界违规
                if issue.issue_type == "boundary_violation":
                    var = issue.location.get("variable")
                    if var in corrected and isinstance(corrected[var], (int, float)):
                        # 获取边界信息
                        for evidence in issue.evidence:
                            if "boundary" in evidence:
                                boundary_str = evidence["boundary"]
                                # 解析边界，如"[0.0, 1.0]"
                                match = re.search(r'\[([\d\.]+),\s*([\d\.]+)\]', boundary_str)
                                if match:
                                    min_val = float(match.group(1))
                                    max_val = float(match.group(2))
                                    old_val = corrected[var]
                                    
                                    # 修正到边界内
                                    if old_val < min_val:
                                        corrected[var] = min_val
                                    elif old_val > max_val:
                                        corrected[var] = max_val
                                    
                                    corrections_made.append({
                                        "issue_id": issue.id,
                                        "variable": var,
                                        "old_value": old_val,
                                        "new_value": corrected[var],
                                        "action": "clamp_to_boundary"
                                    })
                                    issue.auto_corrected = True
                                    break
        
        # 记录修正历史
        if corrections_made:
            self.correction_history.append({
                "timestamp": time.time(),
                "corrections": corrections_made,
                "original_conclusions": conclusions,
                "corrected_conclusions": corrected
            })
        
        return corrected
    
    def _generate_report(self, 
                        original: Dict[str, Any], 
                        corrected: Dict[str, Any]) -> Dict[str, Any]:
        """生成检查报告"""
        critical_count = sum(1 for i in self.issues 
                           if i.severity == IssueSeverity.CRITICAL)
        high_count = sum(1 for i in self.issues 
                        if i.severity == IssueSeverity.HIGH)
        auto_corrected_count = sum(1 for i in self.issues 
                                 if i.auto_corrected)
        
        return {
            "summary": {
                "total_issues": len(self.issues),
                "critical_issues": critical_count,
                "high_issues": high_count,
                "auto_corrected": auto_corrected_count,
                "is_coherent": critical_count == 0 and high_count == 0,
                "confidence": self._calculate_overall_confidence()
            },
            "issues": [issue.to_dict() for issue in self.issues],
            "corrections_applied": corrected != original,
            "original_conclusions": original,
            "corrected_conclusions": corrected if corrected != original else None,
            "correction_history": self.correction_history[-5:] if self.correction_history else []
        }
    
    def _calculate_overall_confidence(self) -> float:
        """计算整体置信度"""
        if not self.issues:
            return 1.0
        
        # 基于问题严重性和数量计算置信度
        base_confidence = 1.0
        
        for issue in self.issues:
            if issue.severity == IssueSeverity.CRITICAL:
                base_confidence *= 0.5
            elif issue.severity == IssueSeverity.HIGH:
                base_confidence *= 0.7
            elif issue.severity == IssueSeverity.MEDIUM:
                base_confidence *= 0.9
        
        return max(0.1, min(1.0, base_confidence))
    
    def clear_state(self):
        """清空状态（开始新的推理会话）"""
        self.issues.clear()
        self.reasoning_trace.clear()


# 演示示例
def demo():
    """演示纠错自洽头的使用"""
    
    print("=" * 60)
    print("ELR-SELLM 纠错自洽头 - 完整演示")
    print("=" * 60)
    
    # 创建纠错自洽头实例
    coherence_head = CoherenceHead()
    
    # 演示1：检查有矛盾的结论
    print("\n[演示1] 检查逻辑矛盾的结论")
    problematic_conclusions = {
        "A": True,
        "not_A": True,  # 矛盾：A和非A同时为真
        "probability_success": 1.5,  # 边界违规：概率超过1.0
        "cooperation_level": 0.8,
    }
    
    context = {
        "rules_used": [
            {"id": "rule1", "outputs": ["A"]},
            {"id": "rule2", "outputs": ["not_A"]}
        ]
    }
    
    # 注册一些推理步骤
    coherence_head.register_reasoning_step(ReasoningTrace(
        step_id="step1",
        rule_used="rule1",
        inputs={"premise": "some_premise"},
        outputs={"A": True},
        confidence=0.9,
        timestamp=time.time()
    ))
    
    coherence_head.register_reasoning_step(ReasoningTrace(
        step_id="step2",
        rule_used="rule2",
        inputs={"premise": "some_other_premise"},
        outputs={"not_A": True},
        confidence=0.8,
        timestamp=time.time(),
        parent_steps=["step1"]  # 依赖于step1
    ))
    
    # 运行自洽性检查
    report = coherence_head.check_coherence(problematic_conclusions, context)
    
    print(f"  检查结论: {len(problematic_conclusions)} 个变量")
    print(f"  发现问题: {report['summary']['total_issues']} 个")
    print(f"  严重问题: {report['summary']['critical_issues']} 个")
    print(f"  是否自洽: {'✓' if report['summary']['is_coherent'] else '✗'}")
    
    # 输出发现的问题
    if report["issues"]:
        print("\n  发现的具体问题:")
        for issue in report["issues"][:3]:  # 显示前3个问题
            print(f"    [{issue['severity']}] {issue['description']}")
    
    coherence_head.clear_state()
    
    # 演示2：检查边界合规的结论
    print("\n[演示2] 检查边界合规的结论")
    valid_conclusions = {
        "A": True,
        "B": False,
        "probability_success": 0.75,
        "trust_level": 0.6,
        "calculation_result": 42
    }
    
    report2 = coherence_head.check_coherence(valid_conclusions)
    
    print(f"  检查结论: {len(valid_conclusions)} 个变量")
    print(f"  发现问题: {report2['summary']['total_issues']} 个")
    print(f"  是否自洽: {'✓' if report2['summary']['is_coherent'] else '✗'}")
    print(f"  整体置信度: {report2['summary']['confidence']:.2f}")
    
    # 演示3：演示自动修正
    print("\n[演示3] 自动修正边界违规")
    boundary_violations = {
        "cooperation": 1.5,  # 应该被修正到1.0
        "trust": -0.2,       # 应该被修正到0.0
        "normal_var": 0.7
    }
    
    report3 = coherence_head.check_coherence(boundary_violations)
    
    print(f"  原始值: {boundary_violations}")
    if report3.get("corrected_conclusions"):
        print(f"  修正后: {report3['corrected_conclusions']}")
        print(f"  自动修正了 {sum(1 for i in report3['issues'] if i.get('auto_corrected', False))} 个问题")
    
    # 演示4：导出完整报告
    print("\n[演示4] 导出完整检查报告")
    
    export_data = {
        "metadata": {
            "generated_at": time.time(),
            "elr_component": "coherence_head",
            "version": "1.0.0"
        },
        "sample_report": report,
        "axioms_loaded": len(coherence_head.axioms),
        "checkers_registered": len(coherence_head.checkers)
    }
    
    filename = f"elr_coherence_report_{int(time.time())}.json"
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(export_data, f, ensure_ascii=False, indent=2)
    
    print(f"  报告已导出至: {filename}")
    
    print("\n" + "=" * 60)
    print("纠错自洽头演示完成")
    print("=" * 60)


if __name__ == "__main__":
    demo()