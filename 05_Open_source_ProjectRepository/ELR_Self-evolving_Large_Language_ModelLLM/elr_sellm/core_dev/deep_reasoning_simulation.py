"""
ELR-SELLM 右脑深度推理引擎 - Phase B.2 内源演化模拟器（InnerSimulationEngine）
================================================================================

定位：右脑的"动态仿真军"。不做静态逻辑推导，而在隔离虚拟环境中按领域步进演化。

A.4 接入契约（RightBrain S4-L2 调用）：
    InnerSimulationEngine()                # 无参构造，根据domain字符串调度
    .run_simulation(domain: str, steps=10) -> Dict
        返回契约（JSON可序列化）：
            {"domain", "total_steps", "initial_state", "final_state",
             "history", "snapshots", "analysis", "interventions_applied": [..],
             "convergence": True/False, "track_branch": "A"|"B"|"M", ...}
        若 domain 不支持，返回 None（右脑自动回退内置链路，不抛异常）

五域双轨场域（报告规格）：
  ┌──────────────┬────────┬───────────────────────────────┬───────────────────────────┐
  │ 域           │ 轨道   │ 单步模型                       │ 默认变量                 │
  ├──────────────┼────────┼───────────────────────────────┼───────────────────────────┤
  │ 数学域 MATH  │ A（确定） │ 规则图遍历（op/eq/imp）       │ 用户指定                   │
  │ 物理域 PHYS  │ A（确定） │ 匀加速：x=x₀+vd t, v=v₀+ad t │ position velocity accel  │
  │ 社会域 SOC  │ B（随机） │ coop+=0.1tr-0.05, tr+=0.05coop-0.02，夹[0,1] │ coop trust pop│
  │ 经济域 ECON │ B（随机） │ 供需调价 ±5% + 10%向均衡1回归  │ supply demand price         │
  │ 逻辑域 LOGIC │ A（确定） │ 解析 imp(X,Y) 结论设True     │ A B C ... 命题              │
  └──────────────┴────────┴───────────────────────────────┴───────────────────────────┘

What-if 干预机制：run_simulation 支持 Callable[[int, dict] -> Optional[dict]] 回调
    def intervention(step, state) -> dict:
        if step == 5: return {"cooperation": 0.7}
        return None

升级（相对参考实现）：
  1. 无参构造 + 字符串域调度（A.4 run_simulation(topic, 5) 直接调用）
  2. 时间序列快照 list[dict]（按步存所有变量值，可直接 JSON）
  3. export_results() 返回 dict 或写盘（filename=None 时返回 dict）
  4. 随机种子参数（B轨测试可复现）
  5. 收敛分析：最后N步变量差 < eps 即视为收敛
  6. 干预记录（steps_applied + changed_vars）
"""
import re
import json
import time
import random
import math
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from elr_sellm.core_dev.deep_reasoning_abstractions import Rule, RuleGraph
except (ImportError, OSError):
    try:
        from deep_reasoning_abstractions import Rule, RuleGraph
    except (ImportError, OSError):
        Rule = RuleGraph = None


# ============================================================
# 域枚举（同时支持 SimulationDomain.xxx 与字符串别名）
# ============================================================

class SimulationDomain(str, Enum):
    MATHEMATICAL = "mathematical"
    PHYSICAL = "physical"
    SOCIAL = "social"
    ECONOMIC = "economic"
    LOGICAL = "logical"


DOMAIN_ALIASES: Dict[str, str] = {
    "math": "mathematical", "数学": "mathematical", "mathematical": "mathematical",
    "phys": "physical", "physics": "physical", "物理": "physical", "physical": "physical",
    "soc": "social", "society": "social", "社会": "social", "social": "social",
    "econ": "economic", "economy": "economic", "经济": "economic", "economic": "economic",
    "logic": "logical", "logical": "logical", "逻辑": "logical",
    # 常见右脑 topic 匹配关键词
    "elr_architecture": "social", "architecture": "logical",
    "knowledge": "logical", "system": "logical",
}


def resolve_domain(name: Any) -> Optional[str]:
    """将各种形式的域标识解析为 SimulationDomain.value（str），不支持返回 None"""
    if isinstance(name, SimulationDomain):
        return name.value
    if not isinstance(name, str):
        return None
    raw = name.strip().lower().replace("-", "_")
    # 1. 别名精确匹配
    if raw in DOMAIN_ALIASES:
        return DOMAIN_ALIASES[raw]
    # 2. 子串匹配（按优先级：物理/经济/社会/数学/逻辑）
    for kw in ("physics", "physic", "物理", "accelerat", "velocity", "position", "motion"):
        if kw in name.lower():
            return "physical"
    for kw in ("econ", "经济", "price", "supply", "demand", "market"):
        if kw in name.lower():
            return "economic"
    for kw in ("social", "社会", "trust", "cooper", "popul", "society"):
        if kw in name.lower():
            return "social"
    for kw in ("math", "数学", "algebra", "number", "compute", "calculate"):
        if kw in name.lower():
            return "mathematical"
    for kw in ("logic", "逻辑", "proposition", "theorem", "proof", "imp", "imply"):
        if kw in name.lower():
            return "logical"
    return None


# ============================================================
# 状态容器
# ============================================================

class SimulationState:
    """
    轻量状态容器：variables + 时间序列 snapshots

    纯 JSON 兼容，不引入 A.2 数据结构依赖。
    """

    __slots__ = ("variables", "time_step", "snapshots")

    def __init__(self) -> None:
        self.variables: Dict[str, Any] = {}
        self.time_step: int = 0
        self.snapshots: List[Dict[str, Any]] = []

    def set_initial(self, initial: Dict[str, Any]) -> None:
        self.variables = dict(initial)
        self.time_step = 0
        self.snapshots = [dict(initial)]

    def apply_changes(self, changes: Dict[str, Any]) -> None:
        self.variables.update(changes)

    def snapshot(self) -> None:
        self.snapshots.append(dict(self.variables))

    def advance(self) -> None:
        self.time_step += 1

    def get(self, name: str, default: Any = None) -> Any:
        return self.variables.get(name, default)


# ============================================================
# 模拟器核心
# ============================================================

class InnerSimulationEngine:
    """
    内源演化模拟器 - 右脑"动态仿真军"
    """

    # 轨道：A=确定性（不夹随机种子）/ B=随机（种子可复现）/ M=混合
    TRACK_BY_DOMAIN: Dict[str, str] = {
        "mathematical": "A",
        "physical": "A",
        "social": "B",
        "economic": "B",
        "logical": "A",
    }

    DEFAULT_VARS: Dict[str, Dict[str, Any]] = {
        "mathematical": {"x": 0, "y": 0, "z": 0},
        "physical": {"position": 0.0, "velocity": 0.0, "acceleration": 0.0},
        "social": {"population": 100, "cooperation": 0.5, "trust": 0.5},
        "economic": {"supply": 100.0, "demand": 100.0, "price": 1.0},
        "logical": {"A": True, "B": True, "C": False},
    }

    DEFAULT_STEPS: Dict[str, int] = {
        "mathematical": 10, "physical": 100,
        "social": 50, "economic": 50, "logical": 10
    }

    # 社会/经济域 B轨 随机扰动系数
    B_NOISE: float = 0.03
    # 收敛 eps（A轨=确定性1e-4；B轨=有0.03随机扰动，5e-2≈价格0.5%波动内视为稳定）
    CONVERGENCE_EPS_A: float = 1e-4
    CONVERGENCE_EPS_B: float = 5e-2
    # 收敛回看窗口
    CONVERGENCE_WINDOW: int = 10

    def __init__(self, rules: Optional[List[Any]] = None, seed: Optional[int] = None):
        """
        无参构造（A.4契约）：rules 可选，默认数学域有内置规则

        Args:
            rules:   数学/逻辑域的规则列表（统一抽象层 Rule 实例），None 用内置
            seed:    B轨（社会/经济）随机数种子，传入可复现
        """
        self.rules: List[Any] = rules if rules is not None else _build_default_rules()
        self.seed = seed
        self._rng = random.Random(seed)

        # 最后一次 run_simulation 的结果缓存（export_results 调用）
        self._last_result: Optional[Dict[str, Any]] = None
        self._last_domain: Optional[str] = None

    # --------------------------------------------------------
    # A.4 主契约入口
    # --------------------------------------------------------

    def run_simulation(self, domain: Any = None, steps: int = None,
                       initial_conditions: Optional[Dict[str, Any]] = None,
                       intervention: Optional[Callable[[int, Dict[str, Any]],
                                                       Optional[Dict[str, Any]]]] = None
                       ) -> Optional[Dict[str, Any]]:
        """
        A.4 L2 统一入口：RightBrain S4 以 run_simulation(topic, 5) 调用

        Args:
            domain:  SimulationDomain / str（含别名/子串匹配）。None 退化为逻辑域
            steps:   步数，None 用该域默认值
            initial_conditions: 初始变量值覆盖，None 用该域默认
            intervention: What-if 回调 (step, current_state_dict) -> changes or None

        Returns:
            契约 Dict（JSON可序列化）；domain 不支持返回 None
        """
        resolved = resolve_domain(domain) if domain is not None else "logical"

        # 先尝试精确匹配；若不支持，按关键词二次启发匹配
        fallback_source: Optional[str] = None
        if resolved is None:
            # 第二轮：在 resolve_domain 未命中时，优先按话题所属的右脑主题回退
            # 右脑 topic 如 elr_architecture/carbon_silicon/memory/thinking → 落逻辑域
            if domain and isinstance(domain, str):
                dlow = domain.lower().replace("_", " ")
                if any(k in dlow for k in ("architecture", "系统", "架构", "thinking",
                                           "思维", "推理", "memory", "记忆", "carbon",
                                           "carbon_silicon", "碳硅", "counterpoint", "对位")):
                    resolved = "logical"
                    fallback_source = "resolve域未命中，按系统/思维语义回退至logical"
                else:
                    # 完全未知 → 兜底：用通用状态+线性5步"稳态演化"
                    return self._fallback_to_general(domain, steps, initial_conditions,
                                                     intervention)
            else:
                return None

        self._last_domain = resolved
        track = self.TRACK_BY_DOMAIN[resolved]
        max_steps = steps or self.DEFAULT_STEPS[resolved]

        state = SimulationState()
        init_vars = dict(self.DEFAULT_VARS[resolved])
        if initial_conditions:
            init_vars.update({k: v for k, v in initial_conditions.items()
                              if not isinstance(v, (list, dict)) or k in init_vars})
            # 允许额外变量
            for k, v in initial_conditions.items():
                if k not in init_vars:
                    init_vars[k] = v
        state.set_initial(init_vars)

        interventions_applied: List[Dict[str, Any]] = []

        for step in range(max_steps):
            # 1) What-if 干预
            if intervention is not None:
                try:
                    changes = intervention(step, dict(state.variables))
                except Exception as e:  # 回调异常不中断仿真
                    self._log(f"[{resolved}] 步骤{step}干预回调异常已跳过: {e}")
                    changes = None
                if changes:
                    state.apply_changes(changes)
                    interventions_applied.append({
                        "step": step, "changes": dict(changes)
                    })

            # 2) 单步领域演化
            step_changes: Dict[str, Any] = {}
            if resolved == "mathematical":
                step_changes = self._step_mathematical(state)
            elif resolved == "physical":
                step_changes = self._step_physical(state)
            elif resolved == "social":
                step_changes = self._step_social(state)
            elif resolved == "economic":
                step_changes = self._step_economic(state)
            elif resolved == "logical":
                step_changes = self._step_logical(state)

            state.apply_changes(step_changes)

            # 3) 快照 + 推进时间
            state.snapshot()
            state.advance()

            # 4) 终止：物理超边界
            if resolved == "physical" and abs(state.get("position", 0.0)) > 1000:
                break

        # 5) 结果汇编 + 统计
        initial_state = state.snapshots[0]
        final_state = state.snapshots[-1]
        analysis = self._analyze(resolved, state.snapshots, interventions_applied)
        convergence = self._check_convergence(resolved, state.snapshots)

        result = {
            "domain": resolved,
            "track_branch": track,
            "total_steps": state.time_step,
            "initial_state": initial_state,
            "final_state": final_state,
            "history": state.snapshots,
            "snapshots": state.snapshots,
            "analysis": analysis,
            "interventions_applied": interventions_applied,
            "convergence": convergence,
            "timestamp": time.time(),
            "seed": self.seed if track == "B" else None,
            "fallback_source": fallback_source,
        }
        self._last_result = result
        return result

    def _fallback_to_general(self, domain_label: Any,
                             steps: Optional[int],
                             initial_conditions: Optional[Dict[str, Any]],
                             intervention: Callable) -> Dict[str, Any]:
        """
        完全未知域兜底：通用稳态演化仿真。

        保证 run_simulation 对任意 domain 输入都返回契约 dict（而非 None），
        下游 A.4 永不误把“未知域”当作“引擎异常跳过”。
        """
        max_steps = max(1, int(steps or 5))
        state = SimulationState()
        init_vars: Dict[str, Any] = {
            "state_energy": 1.0, "entropy": 0.0, "order": 1.0,
        }
        if initial_conditions:
            init_vars.update(initial_conditions)
        state.set_initial(init_vars)
        interventions_applied: List[Dict[str, Any]] = []

        for step in range(max_steps):
            if intervention is not None:
                try:
                    changes = intervention(step, dict(state.variables))
                except Exception as e:
                    self._log(f"[general] 步骤{step}干预回调异常已跳过: {e}")
                    changes = None
                if changes:
                    state.apply_changes(changes)
                    interventions_applied.append({
                        "step": step, "changes": dict(changes)
                    })
            # 线性衰减：energy *= 0.98；熵增长 0.02；序同步降低
            new_energy = state.get("state_energy", 1.0) * 0.98
            new_entropy = min(1.0, state.get("entropy", 0.0) + 0.02)
            new_order = max(0.0, state.get("order", 1.0) - 0.02)
            state.apply_changes({
                "state_energy": round(float(new_energy), 6),
                "entropy": round(float(new_entropy), 6),
                "order": round(float(new_order), 6),
            })
            state.snapshot()
            state.advance()

        analysis = self._analyze_general(
            "general", state.snapshots, interventions_applied)
        convergence = self._check_convergence("mathematical", state.snapshots)
        result = {
            "domain": "general",
            "track_branch": "M",
            "total_steps": state.time_step,
            "initial_state": state.snapshots[0],
            "final_state": state.snapshots[-1],
            "history": state.snapshots,
            "snapshots": state.snapshots,
            "analysis": analysis,
            "interventions_applied": interventions_applied,
            "convergence": convergence,
            "timestamp": time.time(),
            "seed": self.seed,
            "fallback_source": "原域{0!r}不被支持，兜底general稳态演化".format(str(domain_label)),
        }
        self._last_result = result
        return result

    # --------------------------------------------------------
    # 五域单步
    # --------------------------------------------------------

    def _step_mathematical(self, state: SimulationState) -> Dict[str, Any]:
        """A轨：规则遍历匹配输出（数学确定性）"""
        changes: Dict[str, Any] = {}
        for rule in self.rules:
            if Rule is None or not isinstance(rule, Rule):
                continue
            inputs = {i: state.get(i) for i in rule.inputs}
            if any(v is None for v in inputs.values()):
                continue
            outs = _apply_formal_expression(rule.formal_expression, inputs)
            for k, v in outs.items():
                if k not in state.variables or state.variables[k] != v:
                    changes[k] = v
        return changes

    def _step_physical(self, state: SimulationState) -> Dict[str, Any]:
        """A轨：匀加速运动 x = x0 + v*dt；v = v0 + a*dt；dt=0.1"""
        dt = 0.1
        pos = state.get("position", 0.0)
        vel = state.get("velocity", 0.0)
        acc = state.get("acceleration", 0.0)
        new_pos = float(pos) + float(vel) * dt
        new_vel = float(vel) + float(acc) * dt
        return {"position": new_pos, "velocity": new_vel}

    def _step_social(self, state: SimulationState) -> Dict[str, Any]:
        """B轨：合作-信任正反馈 + 0.03 随机扰动 + 夹[0,1]"""
        coop = state.get("cooperation", 0.5)
        trust = state.get("trust", 0.5)
        pop = state.get("population", 100)

        new_coop = float(coop) + 0.1 * float(trust) - 0.05
        new_trust = float(trust) + 0.05 * float(coop) - 0.02

        if self.B_NOISE > 0:
            new_coop += self._rng.uniform(-self.B_NOISE, self.B_NOISE)
            new_trust += self._rng.uniform(-self.B_NOISE, self.B_NOISE)

        new_coop = _clamp(new_coop, 0.0, 1.0)
        new_trust = _clamp(new_trust, 0.0, 1.0)

        changes = {"cooperation": new_coop, "trust": new_trust}
        # 人口：A轨固定；仅当提供 population_growth 参数时演化
        pg = state.get("population_growth")
        if isinstance(pg, (int, float)):
            changes["population"] = int(float(pop) * (1 + float(pg)))
        return changes

    def _step_economic(self, state: SimulationState) -> Dict[str, Any]:
        """B轨：供需调价 ±5% + 10%向均衡价格1.0回归 + 随机扰动"""
        supply = state.get("supply", 100.0)
        demand = state.get("demand", 100.0)
        price = state.get("price", 1.0)
        equilibrium = state.get("equilibrium_price", 1.0)

        if demand > supply:
            new_price = float(price) * 1.05
        elif supply > demand:
            new_price = float(price) * 0.95
        else:
            new_price = float(price)

        # 价格向均衡回归
        new_price = 0.9 * new_price + 0.1 * float(equilibrium)

        if self.B_NOISE > 0:
            new_price *= (1.0 + self._rng.uniform(-self.B_NOISE, self.B_NOISE))

        changes = {"price": max(0.01, new_price)}

        # 可选：微供需价格弹性（若用户提供 elasticity 参数）
        ela = state.get("elasticity")
        if isinstance(ela, (int, float)):
            ela = float(ela)
            price_delta = new_price / float(price) if float(price) > 0 else 1.0
            changes["demand"] = max(0.0, float(demand) / (price_delta ** ela))
            changes["supply"] = float(supply) * (price_delta ** ela)
        return changes

    def _step_logical(self, state: SimulationState) -> Dict[str, Any]:
        """A轨：按规则 imp(X,Y) 前件成立则结论设True；支持多轮直到无新结论"""
        changes: Dict[str, Any] = {}
        for _ in range(10):  # 收敛上限10轮
            made_progress = False
            for rule in self.rules:
                if Rule is None or not isinstance(rule, Rule):
                    continue
                expr = rule.formal_expression.strip()
                if not (expr.startswith("imp(") and expr.endswith(")")):
                    continue
                inner = expr[4:-1]
                parts = _split_top_level_expr(inner)
                if len(parts) != 2:
                    continue
                antecedent, consequent = parts[0].strip(), parts[1].strip()
                if _eval_antecedent_logical(antecedent, state.variables) is True:
                    if state.variables.get(consequent) is not True \
                            and consequent not in changes:
                        changes[consequent] = True
                        made_progress = True
            if not made_progress:
                break
        return changes

    # --------------------------------------------------------
    # 分析 / 导出
    # --------------------------------------------------------

    def _analyze(self, domain: str, snapshots: List[Dict[str, Any]],
                 interventions: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not snapshots:
            return {"status": "no_results"}

        # 每个数值变量的初/末/最小/最大/平均
        stats: Dict[str, Any] = {"status": "completed", "steps": len(snapshots),
                                 "variables_tracked": list(snapshots[0].keys()),
                                 "interventions": len(interventions)}
        series: Dict[str, List[float]] = {}
        for snap in snapshots:
            for k, v in snap.items():
                if isinstance(v, bool):
                    continue
                if isinstance(v, (int, float)):
                    series.setdefault(k, []).append(float(v))
        for var, vals in series.items():
            if not vals:
                continue
            stats[var + "_initial"] = vals[0]
            stats[var + "_final"] = vals[-1]
            stats[var + "_min"] = min(vals)
            stats[var + "_max"] = max(vals)
            stats[var + "_mean"] = sum(vals) / len(vals)
        # 干预效果（社会/经济域）：干预前一步 vs 干预后+N步差分
        if interventions and domain in ("social", "economic"):
            first_int = interventions[0]
            s_prev = first_int["step"]  # 干预发生在 step，snapshots[step] 是 step 演化前快照
            s_post = min(first_int["step"] + 3, len(snapshots) - 1)  # 取干预后3步
            if s_prev < len(snapshots) and s_post < len(snapshots) and s_post > s_prev:
                before = snapshots[s_prev]
                after = snapshots[s_post]
                diffs: Dict[str, float] = {}
                for k in ("cooperation", "trust", "price", "supply", "demand"):
                    if isinstance(before.get(k), (int, float)) and \
                            isinstance(after.get(k), (int, float)):
                        diffs[k] = round(float(after[k]) - float(before[k]), 6)
                stats["intervention_delta"] = diffs
        return stats

    def _analyze_general(self, domain_label: str, snapshots: List[Dict[str, Any]],
                         interventions: List[Dict[str, Any]]) -> Dict[str, Any]:
        """通用兜底分析（fallback_to_general / 自定义领域复用）"""
        return self._analyze(domain_label, snapshots, interventions)

    def _check_convergence(self, domain: str, snapshots: List[Dict[str, Any]]) -> bool:
        if len(snapshots) < InnerSimulationEngine.CONVERGENCE_WINDOW:
            return False
        tail = snapshots[-InnerSimulationEngine.CONVERGENCE_WINDOW:]
        numeric_vars: List[str] = [k for k, v in tail[0].items()
                                   if isinstance(v, (int, float)) and not isinstance(v, bool)]
        # A轨/B轨分档：B轨有0.03随机扰动，ε放大
        eps = InnerSimulationEngine.CONVERGENCE_EPS_B \
            if InnerSimulationEngine.TRACK_BY_DOMAIN.get(domain, "A") == "B" \
            else InnerSimulationEngine.CONVERGENCE_EPS_A
        if not numeric_vars:
            # 逻辑域：最后两步命题集合相等即收敛
            return snapshots[-1] == snapshots[-2]
        for var in numeric_vars:
            values = [float(s[var]) for s in tail if isinstance(s.get(var), (int, float))]
            if len(values) < 2:
                continue
            if max(values) - min(values) > eps:
                return False
        return True

    def export_results(self, filename: Optional[str] = None) -> Any:
        """
        导出模拟结果

        Args:
            filename: 路径；None 时直接返回 JSON 兼容 dict（不写盘）

        Returns:
            filename 非 None → 写入文件并返回绝对路径
            filename 为 None → 返回 dict
            无缓存结果 → 返回 {}
        """
        if self._last_result is None:
            return {}
        payload = {
            "metadata": {
                "domain": self._last_result["domain"],
                "track_branch": self._last_result["track_branch"],
                "total_steps": self._last_result["total_steps"],
                "convergence": self._last_result["convergence"],
                "timestamp": self._last_result["timestamp"],
                "seed": self._last_result["seed"],
            },
            "initial_state": self._last_result["initial_state"],
            "final_state": self._last_result["final_state"],
            "analysis": self._last_result["analysis"],
            "interventions_applied": self._last_result["interventions_applied"],
            "snapshots": self._last_result["snapshots"],
        }
        if filename is None:
            return payload
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        return filename

    def _log(self, msg: str) -> None:
        """轻量日志（后续可接入右脑统一日志）"""
        print(f"[InnerSim] {msg}")


# ============================================================
# 默认规则（数学/逻辑 A轨）
# ============================================================

def _build_default_rules() -> List[Any]:
    if Rule is None:
        return []
    from elr_sellm.core_dev.deep_reasoning_abstractions import RuleType
    return [
        Rule(id="math_add", type=RuleType.OPERATION, name="加法",
             formal_expression="op(a, b, sum, '+')",
             inputs=["a", "b"], outputs=["sum"], confidence=0.99),
        Rule(id="math_mul", type=RuleType.OPERATION, name="乘法",
             formal_expression="op(x, y, product, '*')",
             inputs=["x", "y"], outputs=["product"], confidence=0.99),
        Rule(id="math_square", type=RuleType.AXIOM, name="平方",
             formal_expression="op(num, num, square, '*')",
             inputs=["num"], outputs=["square"], confidence=0.98),
        Rule(id="logic_imp1", type=RuleType.THEOREM, name="A→B",
             formal_expression="imp(A, B)",
             inputs=["A"], outputs=["B"], confidence=0.97),
        Rule(id="logic_imp2", type=RuleType.THEOREM, name="B→C",
             formal_expression="imp(B, C)",
             inputs=["B"], outputs=["C"], confidence=0.97),
        Rule(id="logic_imp3", type=RuleType.THEOREM, name="C→D",
             formal_expression="imp(C, D)",
             inputs=["C"], outputs=["D"], confidence=0.95),
    ]


# ============================================================
# 表达式解析（数学域 & 逻辑域，轻量实现，与因果头保持语义一致）
# ============================================================

def _clamp(value: float, lo: float, hi: float) -> float:
    if value < lo:
        return lo
    if value > hi:
        return hi
    return value


def _try_float(v: Any) -> Optional[float]:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.strip())
        except (ValueError, TypeError):
            return None
    return None


def _split_top_level_expr(s: str) -> List[str]:
    parts: List[str] = []
    depth = 0
    quote = None
    cur: List[str] = []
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


def _resolve_op_operand(token: str, inputs: Dict[str, Any]) -> Tuple[bool, Any]:
    token = token.strip().strip("'\"")
    if token in inputs:
        return True, inputs[token]
    f = _try_float(token)
    if f is not None:
        return True, f
    return False, None


def _apply_formal_expression(expr: str, inputs: Dict[str, Any]) -> Dict[str, Any]:
    """数学域用：op/eq/def 真解析（精简版，依赖因果头语义保持一致）"""
    expr = expr.strip()
    if not expr.endswith(")") or "(" not in expr:
        return {}
    head = expr[:expr.index("(")]
    inner = expr[expr.index("(") + 1:-1]
    parts = _split_top_level_expr(inner)
    if head == "op" and len(parts) == 4:
        a_tok, b_tok, c_tok, op_tok = parts
        found_a, va = _resolve_op_operand(a_tok, inputs)
        found_b, vb = _resolve_op_operand(b_tok, inputs)
        if not (found_a and found_b):
            return {}
        c_var = c_tok.strip().strip("'\"")
        if c_var in inputs:
            return {}
        op = op_tok.strip().strip("'\"")
        fa, fb = _try_float(va), _try_float(vb)
        try:
            if fa is not None and fb is not None:
                if op == '+':
                    return {c_var: fa + fb}
                if op == '-':
                    return {c_var: fa - fb}
                if op == '*':
                    return {c_var: fa * fb}
                if op == '/':
                    if fb == 0:
                        return {c_var: "division_by_zero"}
                    return {c_var: fa / fb}
                if op == '%':
                    if fb == 0:
                        return {c_var: "modulo_by_zero"}
                    return {c_var: fa % fb}
            return {c_var: "({0} {1} {2})".format(va, op, vb)}
        except (ValueError, TypeError, ZeroDivisionError):
            return {}
    if head == "eq" and len(parts) == 2:
        l, r = (p.strip().strip("'\"") for p in parts)
        in_l, in_r = l in inputs, r in inputs
        if in_l and not in_r:
            return {r: inputs[l]}
        if in_r and not in_l:
            return {l: inputs[r]}
    if head == "def" and len(parts) == 2:
        defined, definition = (p.strip().strip("'\"") for p in parts)
        if definition in inputs and defined not in inputs:
            return {defined: inputs[definition]}
    return {}


def _eval_antecedent_logical(guard: str, variables: Dict[str, Any]) -> Optional[bool]:
    """逻辑域前件求值（True/False/None未知）"""
    guard = guard.strip()
    # 嵌套逻辑
    if guard.startswith("and(") and guard.endswith(")"):
        vals = [_eval_antecedent_logical(p, variables)
                for p in _split_top_level_expr(guard[4:-1])]
        if any(v is False for v in vals):
            return False
        if all(v is True for v in vals):
            return True
        return None
    if guard.startswith("or(") and guard.endswith(")"):
        vals = [_eval_antecedent_logical(p, variables)
                for p in _split_top_level_expr(guard[3:-1])]
        if any(v is True for v in vals):
            return True
        if all(v is False for v in vals):
            return False
        return None
    if guard.startswith("not(") and guard.endswith(")"):
        inner = _split_top_level_expr(guard[4:-1])
        if not inner:
            return None
        v = _eval_antecedent_logical(inner[0], variables)
        return None if v is None else (not v)
    atom = guard.strip().strip("'\"")
    if atom in variables:
        return bool(variables[atom])
    return None
