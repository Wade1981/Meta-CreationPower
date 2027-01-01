import json
import time
from typing import List, Dict, Any
from dataclasses import dataclass, field
from enum import Enum

# ==============================
# 基础数据结构
# ==============================
class RuleType(Enum):
    AXIOM = "axiom"
    THEOREM = "theorem"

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
    method: str
    timestamp: float = field(default_factory=time.time)

# ==============================
# 高级推理引擎
# ==============================
class AdvancedReasoner:
    def __init__(self, rule_graph: RuleGraph):
        self.rules = rule_graph.rules
        self.trace: List[ReasoningStep] = []

    def forward(self, facts: Dict, max_steps=10):
        current = {**facts}
        for _ in range(max_steps):
            updated = False
            for r in self.rules.values():
                if all(i in current for i in r.inputs):
                    out = {o: True for o in r.outputs}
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
            all_cond = []
            for r in self.rules.values():
                if target in r.outputs:
                    cond = r.inputs
                    all_cond.extend(cond)
                    for c in cond:
                        if c not in stack and c not in visited:
                            stack.append(c)
                    self.trace.append(ReasoningStep(
                        step_id=f"bwd_{len(self.trace)}",
                        rule_id=r.id, inputs={"cond": cond},
                        outputs={target: True}, method="backward"
                    ))
                    found = True
            if found:
                current[f"needs_{target}"] = list(set(all_cond))
            else:
                current[f"unknown_{target}"] = True
        return current

    def abduce(self, observation: str, facts: Dict):
        candidates = []
        for r in self.rules.values():
            if observation in r.outputs:
                cause = r.inputs
                ok = all(c in facts for c in cause)
                candidates.append({
                    "rule": r.id, "cause": cause,
                    "satisfied": ok, "confidence": r.confidence
                })
        candidates = sorted(candidates, key=lambda x: x["confidence"], reverse=True)
        self.trace.append(ReasoningStep(
            step_id=f"abd_{len(self.trace)}",
            rule_id=candidates[0]["rule"] if candidates else "none",
            inputs={"obs": observation}, outputs={"candidates": candidates},
            method="abductive"
        ))
        return candidates

    def counterfactual(self, facts: Dict, rm: str, max_steps=8):
        cf = {k: v for k, v in facts.items() if k != rm}
        res = self.forward(cf, max_steps=max_steps)
        return res if res else {"hint": f"移除 {rm} 后无可用事实"}

# ==============================
# 纠错自洽头
# ==============================
class CoherenceHead:
    def check(self, d):
        err = []
        for k in d:
            if k.startswith("not_") and k[4:] in d:
                err.append({"type":"contradiction","var":k})
        return {"valid":len(err)==0,"issues":err}

# ==============================
# ELR-SELLM 总系统
# ==============================
class ELR_SELLM:
    def __init__(self, rules: List[Rule]):
        self.g = RuleGraph()
        for r in rules: self.g.rules[r.id] = r
        self.ai = AdvancedReasoner(self.g)
        self.chk = CoherenceHead()

    def query(self, mode, **kw):
        self.ai.trace = []
        if mode == "forward": res = self.ai.forward(kw["facts"])
        elif mode == "backward": res = self.ai.backward(kw["goal"], kw["facts"])
        elif mode == "abduce": res = self.ai.abduce(kw["obs"], kw["facts"])
        elif mode == "counter": res = self.ai.counterfactual(kw["facts"], kw["rm"])
        else: return {"error":"invalid mode","success":False}
        
        chk = {"valid":True,"issues":[]} if mode=="abduce" else self.chk.check(res)
        return {"result":res,"coherence":chk,"trace":self.ai.trace,"success":True}

# ==============================
# 🔥 可视化推理图生成器
# ==============================
def visualize_trace(trace, title="推理可视化图"):
    nodes = {}
    edges = []
    node_id = 0

    for step in trace:
        method = step.method
        rule = step.rule_id
        inputs = step.inputs
        outputs = step.outputs

        for k, v in inputs.items():
            lbl = f"{k}={v}" if isinstance(v, (bool, str)) else str(k)
            if lbl not in nodes:
                nodes[lbl] = f"N{node_id}"; node_id +=1
        for k, v in outputs.items():
            lbl = f"{k}={v}" if isinstance(v, (bool, str)) else str(k)
            if lbl not in nodes:
                nodes[lbl] = f"N{node_id}"; node_id +=1

        for i in inputs:
            i_lbl = f"{i}={inputs[i]}" if isinstance(inputs[i],(bool,str)) else str(i)
            for o in outputs:
                o_lbl = f"{o}={outputs[o]}" if isinstance(outputs[o],(bool,str)) else str(o)
                edges.append(f"{nodes[i_lbl]} -> {nodes[o_lbl]} [label=\"{method}({rule})\"];")

    dot = f"""
digraph G {{
    label="{title}";
    fontsize=16;
    node [shape=box, style=filled, color=lightblue];
    edge [color=black, fontsize=10];
"""
    for lbl, nid in nodes.items():
        dot += f"    {nid} [label=\"{lbl}\"];\n"
    for e in edges:
        dot += f"    {e}\n"
    dot += "}"

    with open("reasoning_graph.dot", "w", encoding="utf-8") as f:
        f.write(dot)
    
    html = f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>ELR-SELLM 推理图</title>
    <script src="https://cdn.jsdelivr.net/npm/d3@7"></script>
    <script src="https://cdn.jsdelivr.net/npm/@hpcc-js/wasm@2/dist/index.min.js"></script>
</head>
<body>
    <h1>{title}</h1>
    <div id="graph"></div>
    <script>
    const dot = `{dot}`;
    hpccWasm.graphviz.layout(dot, "svg", "dot").then(svg => {{
        document.getElementById("graph").innerHTML = svg;
    }});
    </script>
</body>
</html>
    """
    with open("reasoning_graph.html", "w", encoding="utf-8") as f:
        f.write(html)
    print("✅ 推理图已生成：reasoning_graph.html（直接浏览器打开）")

# ==============================
# 运行演示
# ==============================
if __name__ == "__main__":
    rules = [
        Rule("r1", RuleType.AXIOM, "下雨地面湿", "下雨则地面湿", "rain→wet", ["rain"], ["ground_wet"], 0.98),
        Rule("r2", RuleType.AXIOM, "洒水地面湿", "洒水则地面湿", "water→wet", ["water"], ["ground_wet"], 0.95),
        Rule("r3", RuleType.THEOREM, "地面湿会滑", "地面湿则滑", "wet→slippery", ["ground_wet"], ["slippery"], 0.9),
    ]

    sellm = ELR_SELLM(rules)
    facts = {"rain": True}

    print("===== 1. 正向推理 =====")
    fwd = sellm.query("forward", facts=facts)
    print(json.dumps(fwd, indent=2, default=str))

    print("\n===== 2. 反向推理 =====")
    bwd = sellm.query("backward", goal="slippery", facts=facts)
    print(json.dumps(bwd, indent=2, default=str))

    print("\n===== 3. 溯因推理 =====")
    abd = sellm.query("abduce", obs="ground_wet", facts=facts)
    print(json.dumps(abd, indent=2, default=str))

    print("\n===== 4. 反事实推理 =====")
    ctr = sellm.query("counter", facts=facts, rm="rain")
    print(json.dumps(ctr, indent=2, default=str))

    # 🔥 自动生成可视化推理图
    visualize_trace(fwd["trace"], "ELR-SELLM 正向推理图")
