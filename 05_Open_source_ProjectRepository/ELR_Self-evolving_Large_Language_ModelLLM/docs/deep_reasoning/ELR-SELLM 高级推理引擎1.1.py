"""
ELR-SELLM 高级推理引擎
接入：反向推理 | 溯因推理 | 反事实推理
整合：纠错自洽头
作者：X54 · 清源智能架构
优化点：
1. 反向推理：保留所有触发规则的条件，而非覆盖
2. 溯因推理：结合已知事实过滤/标记有效原因
3. 反事实推理：空结果时补充提示
4. 统一输出success字段
"""
import json
import time
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from enum import Enum

# ==============================================
# 基础结构
# ==============================================
class RuleType(Enum):
    AXIOM = "axiom"
    THEOREM = "theorem"
    OPERATION = "operation"
    RELATION = "relation"

@dataclass
class Rule:
    id: str
    type: RuleType
    name: str
    description: str
    formal_expr: str
    inputs: List[str]
    outputs: List[str]
    confidence: float = 0.5

@dataclass
class RuleGraph:
    rules: Dict[str, Rule] = field(default_factory=dict)

@dataclass
class ReasoningStep:
    step_id: str
    rule_id: str
    inputs: Dict
    outputs: Dict
    method: str  # forward / backward / abductive / counterfactual
    timestamp: float = field(default_factory=time.time)

# ==============================================
# 高级推理引擎：正向 + 反向 + 溯因 + 反事实
# ==============================================
class AdvancedReasoner:
    def __init__(self, rule_graph: RuleGraph):
        self.rules = rule_graph.rules
        self.trace: List[ReasoningStep] = []

    # ---------------------------------------------------------------------
    # 1. 正向推理（已有 → 结论）
    # ---------------------------------------------------------------------
    def forward(self, facts: Dict, max_steps=10):
        current = {**facts}
        for _ in range(max_steps):
            updated = False
            for r in self.rules.values():
                if all(i in current for i in r.inputs):
                    out = {o: True for o in r.outputs}
                    # 避免重复添加已存在的输出
                    if not all(o in current for o in r.outputs):
                        current.update(out)
                        self.trace.append(ReasoningStep(
                            step_id=f"fwd_{len(self.trace)}",
                            rule_id=r.id, inputs={i:current[i] for i in r.inputs},
                            outputs=out, method="forward"
                        ))
                        updated = True
            if not updated: break
        return current

    # ---------------------------------------------------------------------
    # 2. 反向推理（结论 → 找必要条件）目标驱动
    # ---------------------------------------------------------------------
    def backward(self, goal: str, facts: Dict, max_depth=5):
        current = {**facts}
        stack = [goal]
        visited = set()

        for _ in range(max_depth):
            if not stack: break
            target = stack.pop()
            if target in current or target in visited: continue
            visited.add(target)

            found = False
            all_conditions = []
            for r in self.rules.values():
                if target in r.outputs:
                    conditions = r.inputs
                    all_conditions.extend(conditions)
                    for c in conditions:
                        if c not in stack and c not in visited:
                            stack.append(c)
                    self.trace.append(ReasoningStep(
                        step_id=f"bwd_{len(self.trace)}",
                        rule_id=r.id, inputs={"conditions": conditions}, 
                        outputs={target: True}, method="backward"
                    ))
                    found = True
            if found:
                # 去重并保留所有条件
                current[f"needs_{target}"] = list(set(all_conditions))
            else:
                current[f"unknown_{target}"] = True
        return current

    # ---------------------------------------------------------------------
    # 3. 溯因推理（现象 → 找最可能原因）结合已知事实
    # ---------------------------------------------------------------------
    def abduce(self, observation: str, facts: Dict):
        candidates = []
        for r in self.rules.values():
            if observation in r.outputs:
                cause = r.inputs
                # 标记原因是否满足已知事实
                is_satisfied = all(c in facts for c in cause)
                candidates.append({
                    "rule": r.id,
                    "cause": cause,
                    "is_satisfied": is_satisfied,  # 新增：是否符合已知事实
                    "confidence": r.confidence
                })
        # 按置信度排序 → 最佳解释
        candidates = sorted(candidates, key=lambda x: x["confidence"], reverse=True)
        self.trace.append(ReasoningStep(
            step_id=f"abd_{len(self.trace)}",
            rule_id=candidates[0]["rule"] if candidates else "none",
            inputs={"observation": observation}, 
            outputs={"candidates": candidates}, 
            method="abductive"
        ))
        return candidates

    # ---------------------------------------------------------------------
    # 4. 反事实推理（假如X没有发生 → 会怎样？）
    # ---------------------------------------------------------------------
    def counterfactual(self, facts: Dict, remove_fact: str, max_steps=8):
        counter_facts = {k: v for k, v in facts.items() if k != remove_fact}
        result = self.forward(counter_facts, max_steps=max_steps)
        # 空结果时补充提示
        if not result:
            result = {"hint": f"移除{remove_fact}后无可用事实，无法推导"}
        return result

    def get_trace(self):
        return self.trace

# ==============================================
# 纠错自洽头（你已有的最终安全门）
# ==============================================
class CoherenceHead:
    def check(self, results: Dict):
        issues = []
        # 矛盾检查
        for k in results:
            if k.startswith("not_") and k[4:] in results:
                issues.append({"type": "contradiction", "var": k})
        return {"valid": len(issues) == 0, "issues": issues}

# ==============================================
# ELR-SELLM 总系统（整合全部）
# ==============================================
class ELR_SELLM:
    def __init__(self, rules: List[Rule]):
        self.rule_graph = RuleGraph()
        for r in rules:
            self.rule_graph.rules[r.id] = r
        self.reasoner = AdvancedReasoner(self.rule_graph)
        self.coherence = CoherenceHead()

    def query(self, mode: str, **kwargs):
        self.reasoner.trace = []  # 每次查询清空trace，避免累积
        if mode == "forward":
            res = self.reasoner.forward(kwargs["facts"])
        elif mode == "backward":
            res = self.reasoner.backward(kwargs["goal"], kwargs["facts"])
        elif mode == "abduce":
            res = self.reasoner.abduce(kwargs["observation"], kwargs["facts"])
        elif mode == "counterfactual":
            res = self.reasoner.counterfactual(kwargs["facts"], kwargs["remove"])
        else:
            return {"error": "mode not supported", "success": False}

        # 核心修复：仅非溯因模式执行一致性检查，溯因模式直接返回合法结果
        if mode == "abduce":
            check = {"valid": True, "issues": []}
        else:
            check = self.coherence.check(res)
        
        return {
            "result": res, 
            "coherence": check, 
            "trace": self.reasoner.get_trace(),
            "success": True  # 新增统一的success字段
        }

# ==============================================
# 演示：四大推理全部跑通
# ==============================================
if __name__ == "__main__":
    rules = [
        Rule(id="r1", type=RuleType.AXIOM, name="下雨地面湿",
             description="如果下雨，地面会湿",
             formal_expr="rain → ground_wet",
             inputs=["rain"], outputs=["ground_wet"], confidence=0.98),

        Rule(id="r2", type=RuleType.AXIOM, name="洒水地面湿",
             description="洒水，地面会湿",
             formal_expr="water → ground_wet",
             inputs=["water"], outputs=["ground_wet"], confidence=0.95),

        Rule(id="r3", type=RuleType.THEOREM, name="地面湿会滑",
             description="地面湿会导致地面滑",
             formal_expr="ground_wet → slippery",
             inputs=["ground_wet"], outputs=["slippery"], confidence=0.9),
    ]

    sellm = ELR_SELLM(rules)
    facts = {"rain": True}

    print("===== 1. 正向推理（已知下雨 → 推导结论） =====")
    print(json.dumps(sellm.query("forward", facts=facts), indent=2, default=str))

    print("\n===== 2. 反向推理（目标：地面滑 → 找必要条件） =====")
    print(json.dumps(sellm.query("backward", goal="slippery", facts=facts), indent=2, default=str))

    print("\n===== 3. 溯因推理（观察：地面湿 → 找最可能原因） =====")
    print(json.dumps(sellm.query("abduce", observation="ground_wet", facts=facts), indent=2, default=str))

    print("\n===== 4. 反事实推理（假如没下雨 → 推导结果） =====")
    print(json.dumps(sellm.query("counterfactual", facts=facts, remove="rain"), indent=2, default=str))
