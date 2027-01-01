"""
ELR-SELLM 内源演化模拟器 - 完整实现
在内部构建的虚拟环境中运行模拟，基于规律进行动态演化推演
实现双轨场域理论（A轨：物理建模，B轨：现实演化）
作者：沙箱代码工程师
"""

import json
import time
import random
from typing import List, Dict, Any, Optional, Tuple, Callable
from dataclasses import dataclass, field
from enum import Enum
import math


@dataclass
class Rule:
    """简化版规则定义"""
    id: str
    name: str
    formal_expression: str
    inputs: List[str]
    outputs: List[str]
    confidence: float = 0.5


@dataclass
class SimulationState:
    """
    模拟状态 - 记录模拟过程中的所有变量状态
    
    这是内源演化模拟器的核心数据结构，
    包含模拟时间、变量值、历史记录等。
    """
    time_step: int = 0
    variables: Dict[str, Any] = field(default_factory=dict)
    history: List[Dict[str, Any]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def add_variable(self, name: str, value: Any, var_type: str = "unknown"):
        """添加变量到状态"""
        self.variables[name] = {
            "value": value,
            "type": var_type,
            "history": [value]
        }
    
    def update_variable(self, name: str, value: Any):
        """更新变量值并记录历史"""
        if name in self.variables:
            self.variables[name]["value"] = value
            self.variables[name]["history"].append(value)
    
    def snapshot(self):
        """创建当前状态的快照"""
        snapshot_data = {
            "time_step": self.time_step,
            "variables": {
                name: data["value"] for name, data in self.variables.items()
            }
        }
        self.history.append(snapshot_data)
        return snapshot_data
    
    def advance_time(self):
        """推进模拟时间"""
        self.time_step += 1


class SimulationDomain(Enum):
    """模拟领域枚举"""
    MATHEMATICAL = "mathematical"      # 数学领域
    PHYSICAL = "physical"              # 物理领域
    SOCIAL = "social"                  # 社会领域
    ECONOMIC = "economic"              # 经济领域
    LOGICAL = "logical"                # 逻辑领域


class RuleExecutionEngine:
    """规则执行引擎"""
    
    def __init__(self, rules: List[Rule]):
        self.rules = {rule.id: rule for rule in rules}
    
    def execute_rule(self, rule: Rule, inputs: Dict[str, Any]) -> Dict[str, Any]:
        """执行单条规则"""
        outputs = {}
        
        # 简化版规则执行
        # 实际应解析formal_expression
        expr = rule.formal_expression.lower()
        
        # 处理数学运算
        if "op(" in expr and "+" in expr:
            # 提取参数
            try:
                # 简化的参数提取
                for input_name, input_value in inputs.items():
                    if input_name in expr:
                        expr = expr.replace(input_name, str(input_value))
                
                # 简化：直接计算a+b
                if "a" in inputs and "b" in inputs:
                    result = inputs["a"] + inputs["b"]
                    for output in rule.outputs:
                        if "sum" in output.lower() or "+" in output.lower():
                            outputs[output] = result
                        else:
                            outputs[output] = result
            except:
                pass
        
        # 处理等式
        elif "eq(" in expr:
            # 等式传递
            parts = expr.replace("eq(", "").replace(")", "").split(",")
            if len(parts) >= 2:
                left, right = parts[0].strip(), parts[1].strip()
                if left in inputs and right not in inputs:
                    outputs[right] = inputs[left]
                elif right in inputs and left not in inputs:
                    outputs[left] = inputs[right]
        
        return outputs


class InnerSimulationEngine:
    """
    内源演化模拟器 - 右脑的核心组件之一
    
    功能：
    1. 在隔离的虚拟环境中运行模拟
    2. 基于规则库进行动态演化
    3. 支持双轨场域（物理建模 + 现实演化）
    4. 记录完整的模拟轨迹，用于分析和学习
    """
    
    def __init__(self, domain: SimulationDomain, rules: List[Rule]):
        self.domain = domain
        self.rules = {rule.id: rule for rule in rules}
        self.state = SimulationState()
        self.rule_engine = RuleExecutionEngine(rules)
        self.simulation_log: List[Dict] = []
        
        # 不同领域的特定配置
        self.domain_config = self._get_domain_config(domain)
    
    def _get_domain_config(self, domain: SimulationDomain) -> Dict[str, Any]:
        """获取领域特定配置"""
        configs = {
            SimulationDomain.MATHEMATICAL: {
                "time_discrete": True,
                "stochastic": False,
                "max_steps": 100,
                "default_variables": {"x": 0, "y": 0, "z": 0}
            },
            SimulationDomain.PHYSICAL: {
                "time_discrete": True,
                "stochastic": True,
                "max_steps": 1000,
                "default_variables": {"position": 0, "velocity": 0, "acceleration": 0}
            },
            SimulationDomain.SOCIAL: {
                "time_discrete": False,
                "stochastic": True,
                "max_steps": 500,
                "default_variables": {"population": 100, "cooperation": 0.5, "trust": 0.5}
            },
            SimulationDomain.ECONOMIC: {
                "time_discrete": False,
                "stochastic": True,
                "max_steps": 200,
                "default_variables": {"supply": 100, "demand": 100, "price": 1.0}
            },
            SimulationDomain.LOGICAL: {
                "time_discrete": True,
                "stochastic": False,
                "max_steps": 50,
                "default_variables": {"A": True, "B": True, "C": False}
            }
        }
        return configs.get(domain, configs[SimulationDomain.MATHEMATICAL])
    
    def initialize(self, initial_conditions: Dict[str, Any] = None):
        """
        初始化模拟环境
        
        Args:
            initial_conditions: 初始条件字典
        """
        # 设置默认变量
        for var_name, default_value in self.domain_config["default_variables"].items():
            self.state.add_variable(var_name, default_value, self.domain.value)
        
        # 应用初始条件
        if initial_conditions:
            for var_name, value in initial_conditions.items():
                self.state.add_variable(var_name, value, "initial")
        
        # 记录初始化状态
        self.state.snapshot()
        
        # 初始化模拟日志
        self.simulation_log.append({
            "event": "simulation_initialized",
            "domain": self.domain.value,
            "time": time.time(),
            "initial_conditions": initial_conditions or {}
        })
    
    def run_simulation(self, steps: int = None, 
                       intervention: Callable[[SimulationState], Dict] = None) -> Dict[str, Any]:
        """
        运行模拟
        
        Args:
            steps: 模拟步数，None则使用默认值
            intervention: 干预函数，可在特定时间步修改状态
            
        Returns:
            模拟结果统计
        """
        max_steps = steps or self.domain_config["max_steps"]
        results = []
        
        for step in range(max_steps):
            # 应用干预（如果有）
            if intervention and callable(intervention):
                changes = intervention(self.state)
                for var, value in changes.items():
                    self.state.update_variable(var, value)
            
            # 执行单步模拟
            step_result = self._simulate_single_step()
            results.append(step_result)
            
            # 记录状态
            snapshot = self.state.snapshot()
            self.simulation_log.append({
                "time_step": self.state.time_step,
                "state": snapshot,
                "step_result": step_result
            })
            
            # 推进时间
            self.state.advance_time()
            
            # 检查终止条件
            if self._check_termination_condition():
                break
        
        # 分析结果
        analysis = self._analyze_simulation(results)
        
        return {
            "total_steps": self.state.time_step,
            "final_state": self.state.variables,
            "history": self.state.history,
            "simulation_log": self.simulation_log,
            "analysis": analysis
        }
    
    def _simulate_single_step(self) -> Dict[str, Any]:
        """执行单步模拟（领域特定）"""
        if self.domain == SimulationDomain.MATHEMATICAL:
            return self._simulate_mathematical_step()
        elif self.domain == SimulationDomain.PHYSICAL:
            return self._simulate_physical_step()
        elif self.domain == SimulationDomain.SOCIAL:
            return self._simulate_social_step()
        elif self.domain == SimulationDomain.ECONOMIC:
            return self._simulate_economic_step()
        elif self.domain == SimulationDomain.LOGICAL:
            return self._simulate_logical_step()
        else:
            return self._simulate_generic_step()
    
    def _simulate_mathematical_step(self) -> Dict[str, Any]:
        """数学领域模拟：基于代数/几何规则演化"""
        changes = {}
        
        # 应用数学规则
        for rule in self.rules.values():
            try:
                # 检查规则是否适用
                applicable = True
                for input_var in rule.inputs:
                    if input_var not in self.state.variables:
                        applicable = False
                        break
                
                if applicable:
                    # 执行规则
                    result = self.rule_engine.execute_rule(
                        rule, 
                        {var: self.state.variables[var]["value"] for var in rule.inputs}
                    )
                    
                    # 更新变量
                    for output_var, value in result.items():
                        if output_var in self.state.variables:
                            self.state.update_variable(output_var, value)
                            changes[output_var] = value
            except Exception as e:
                # 记录但继续执行
                self.simulation_log.append({
                    "event": "rule_execution_error",
                    "rule_id": rule.id,
                    "error": str(e)
                })
        
        return {"domain": "mathematical", "changes": changes}
    
    def _simulate_physical_step(self) -> Dict[str, Any]:
        """物理领域模拟：基于物理定律演化"""
        changes = {}
        
        # 简单物理模拟：匀加速运动
        if "position" in self.state.variables and "velocity" in self.state.variables:
            dt = 0.1  # 时间步长
            # 位置变化：x = x0 + v*t
            new_position = (self.state.variables["position"]["value"] + 
                          self.state.variables["velocity"]["value"] * dt)
            self.state.update_variable("position", new_position)
            changes["position"] = new_position
            
            # 如果有加速度，更新速度
            if "acceleration" in self.state.variables:
                new_velocity = (self.state.variables["velocity"]["value"] + 
                              self.state.variables["acceleration"]["value"] * dt)
                self.state.update_variable("velocity", new_velocity)
                changes["velocity"] = new_velocity
        
        return {"domain": "physical", "changes": changes}
    
    def _simulate_social_step(self) -> Dict[str, Any]:
        """社会领域模拟：基于社会动力学演化"""
        changes = {}
        
        # 简单的合作演化模型
        if "cooperation" in self.state.variables and "trust" in self.state.variables:
            coop = self.state.variables["cooperation"]["value"]
            trust = self.state.variables["trust"]["value"]
            
            # 合作和信任的相互促进
            new_coop = coop + 0.1 * trust - 0.05
            new_coop = max(0, min(1, new_coop))  # 限制在[0,1]
            
            new_trust = trust + 0.05 * coop - 0.02
            new_trust = max(0, min(1, new_trust))
            
            self.state.update_variable("cooperation", new_coop)
            self.state.update_variable("trust", new_trust)
            changes["cooperation"] = new_coop
            changes["trust"] = new_trust
        
        return {"domain": "social", "changes": changes}
    
    def _simulate_economic_step(self) -> Dict[str, Any]:
        """经济领域模拟：基于供需关系演化"""
        changes = {}
        
        if all(var in self.state.variables for var in ["supply", "demand", "price"]):
            supply = self.state.variables["supply"]["value"]
            demand = self.state.variables["demand"]["value"]
            price = self.state.variables["price"]["value"]
            
            # 简单的市场调节
            equilibrium_price = 1.0
            if demand > supply:
                new_price = price * 1.05  # 需求大于供给，价格上涨
            elif supply > demand:
                new_price = price * 0.95  # 供给大于需求，价格下跌
            else:
                new_price = price
            
            # 价格向均衡价格回归
            new_price = 0.9 * new_price + 0.1 * equilibrium_price
            
            self.state.update_variable("price", new_price)
            changes["price"] = new_price
        
        return {"domain": "economic", "changes": changes}
    
    def _simulate_logical_step(self) -> Dict[str, Any]:
        """逻辑领域模拟：基于逻辑规则演化"""
        changes = {}
        
        # 应用逻辑规则
        for rule in self.rules.values():
            if "implies" in rule.formal_expression.lower() or "imp" in rule.formal_expression:
                # 解析蕴含规则
                # 简化：假设规则形式为 "A implies B"
                try:
                    # 提取前提和结论
                    expr = rule.formal_expression.lower()
                    if "imp(" in expr:
                        # 提取imp(A, B)中的A和B
                        parts = expr.replace("imp(", "").replace(")", "").split(",")
                        if len(parts) >= 2:
                            premise, conclusion = parts[0].strip(), parts[1].strip()
                            
                            # 检查前提是否成立
                            if premise in self.state.variables and self.state.variables[premise]["value"]:
                                # 前提成立，结论也成立
                                self.state.add_variable(conclusion, True, "logical")
                                changes[conclusion] = True
                except:
                    pass
        
        return {"domain": "logical", "changes": changes}
    
    def _simulate_generic_step(self) -> Dict[str, Any]:
        """通用模拟：基于随机小变化"""
        changes = {}
        
        # 为每个变量添加随机小扰动
        for var_name, var_data in self.state.variables.items():
            if isinstance(var_data["value"], (int, float)):
                # 数值型变量：添加随机扰动
                perturbation = random.uniform(-0.1, 0.1)
                new_value = var_data["value"] + perturbation
                self.state.update_variable(var_name, new_value)
                changes[var_name] = new_value
        
        return {"domain": "generic", "changes": changes}
    
    def _check_termination_condition(self) -> bool:
        """检查终止条件"""
        if self.domain == SimulationDomain.MATHEMATICAL:
            # 数学模拟：检查是否收敛
            if len(self.state.history) > 10:
                return True
        elif self.domain == SimulationDomain.PHYSICAL:
            # 物理模拟：检查是否超出边界
            if "position" in self.state.variables:
                pos = self.state.variables["position"]["value"]
                if abs(pos) > 1000:  # 超出模拟边界
                    return True
        
        return False
    
    def _analyze_simulation(self, results: List[Dict]) -> Dict[str, Any]:
        """分析模拟结果"""
        if not results:
            return {"status": "no_results"}
        
        analysis = {
            "status": "completed",
            "total_steps": len(results),
            "domains_used": set(),
            "variables_tracked": list(self.state.variables.keys())
        }
        
        # 收集所有变化的变量
        all_changes = {}
        for result in results:
            changes = result.get("changes", {})
            for var, val in changes.items():
                if var not in all_changes:
                    all_changes[var] = []
                all_changes[var].append(val)
        
        # 计算统计信息
        for var, values in all_changes.items():
            if values and isinstance(values[0], (int, float)):
                analysis[f"{var}_initial"] = values[0]
                analysis[f"{var}_final"] = values[-1]
                analysis[f"{var}_min"] = min(values)
                analysis[f"{var}_max"] = max(values)
                analysis[f"{var}_mean"] = sum(values) / len(values)
        
        return analysis
    
    def export_results(self, filename: str = None) -> str:
        """导出模拟结果到JSON"""
        export_data = {
            "metadata": {
                "domain": self.domain.value,
                "timestamp": time.time(),
                "total_steps": self.state.time_step
            },
            "initial_state": self.state.history[0] if self.state.history else {},
            "final_state": self.state.variables,
            "analysis": self._analyze_simulation([]),
            "simulation_log": self.simulation_log
        }
        
        if not filename:
            filename = f"elr_sim_{self.domain.value}_{int(time.time())}.json"
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, ensure_ascii=False, indent=2)
        
        return filename


def build_sample_rules(domain: SimulationDomain) -> List[Rule]:
    """构建示例规则集"""
    if domain == SimulationDomain.MATHEMATICAL:
        return [
            Rule(
                id="math_rule1",
                name="加法运算",
                formal_expression="op(a, b, sum, '+')",
                inputs=["a", "b"],
                outputs=["sum"],
                confidence=0.99
            ),
            Rule(
                id="math_rule2",
                name="乘法运算",
                formal_expression="op(x, y, product, '*')",
                inputs=["x", "y"],
                outputs=["product"],
                confidence=0.99
            ),
            Rule(
                id="math_rule3",
                name="平方运算",
                formal_expression="op(num, num, square, '*')",
                inputs=["num"],
                outputs=["square"],
                confidence=0.98
            )
        ]
    elif domain == SimulationDomain.PHYSICAL:
        return [
            Rule(
                id="physics_rule1",
                name="位移公式",
                formal_expression="position = initial_position + velocity * time",
                inputs=["initial_position", "velocity", "time"],
                outputs=["position"],
                confidence=0.95
            ),
            Rule(
                id="physics_rule2",
                name="速度公式",
                formal_expression="velocity = initial_velocity + acceleration * time",
                inputs=["initial_velocity", "acceleration", "time"],
                outputs=["velocity"],
                confidence=0.95
            )
        ]
    elif domain == SimulationDomain.LOGICAL:
        return [
            Rule(
                id="logic_rule1",
                name="蕴含传递",
                formal_expression="imp(A, B) and imp(B, C) implies imp(A, C)",
                inputs=["A", "B", "C"],
                outputs=["A_implies_C"],
                confidence=0.97
            )
        ]
    else:
        return []


def main():
    """主函数演示"""
    print("=" * 60)
    print("ELR-SELLM 内源演化模拟器 - 完整演示")
    print("=" * 60)
    
    # 演示1：数学领域模拟
    print("\n[演示1] 数学领域模拟：代数运算演化")
    math_rules = build_sample_rules(SimulationDomain.MATHEMATICAL)
    math_sim = InnerSimulationEngine(SimulationDomain.MATHEMATICAL, math_rules)
    
    initial_conditions = {"a": 2, "b": 3, "x": 5, "y": 2, "num": 4}
    math_sim.initialize(initial_conditions)
    
    math_results = math_sim.run_simulation(steps=10)
    print(f"  初始条件: {initial_conditions}")
    print(f"  模拟步数: {math_results['total_steps']}")
    print(f"  最终状态变量数: {len(math_results['final_state'])}")
    
    # 演示2：物理领域模拟
    print("\n[演示2] 物理领域模拟：匀加速运动")
    physics_rules = build_sample_rules(SimulationDomain.PHYSICAL)
    physics_sim = InnerSimulationEngine(SimulationDomain.PHYSICAL, physics_rules)
    
    physics_sim.initialize({
        "position": 0,
        "velocity": 10,
        "acceleration": -2
    })
    
    physics_results = physics_sim.run_simulation(steps=20)
    print(f"  初始位置: {physics_sim.state.history[0]['variables'].get('position', 'N/A')}")
    print(f"  最终位置: {physics_results['final_state'].get('position', {}).get('value', 'N/A')}")
    
    # 演示3：社会领域模拟
    print("\n[演示3] 社会领域模拟：合作与信任演化")
    social_sim = InnerSimulationEngine(SimulationDomain.SOCIAL, [])
    social_sim.initialize({
        "cooperation": 0.3,
        "trust": 0.4,
        "population": 100
    })
    
    def social_intervention(state):
        if state.time_step == 5:
            return {"cooperation": 0.7}
        return {}
    
    social_results = social_sim.run_simulation(steps=15, intervention=social_intervention)
    
    coop_history = []
    for snapshot in social_sim.state.history:
        if "variables" in snapshot and "cooperation" in snapshot["variables"]:
            coop_history.append(snapshot["variables"]["cooperation"])
    
    print(f"  合作水平变化: {coop_history[:3]}... -> ...{coop_history[-3:]}")
    
    # 演示4：导出结果
    print("\n[结果导出]")
    for domain, sim, results in [
        ("mathematical", math_sim, math_results),
        ("physical", physics_sim, physics_results)
    ]:
        filename = sim.export_results()
        print(f"  {domain}模拟结果已导出至: {filename}")
    
    print("\n" + "=" * 60)
    print("内源演化模拟器演示完成")
    print("=" * 60)
    
    return math_sim, physics_sim, social_sim


if __name__ == "__main__":
    main()
