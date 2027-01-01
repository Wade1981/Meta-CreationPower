# -*- coding: utf-8 -*-
"""
ELR-SELLM 右脑深度推理架构 · Phase N2
内源语料构造器（Endogenous Corpora Builder）

职责：把 ELR 符号侧全部内源产物（零外部依赖、零人工标注、零联网）
自动转化为 N3 蒸馏训练所需的六任务样本：
  T1 规则自编码（mask 规则体 → 预测完整规则）
  T2 因果链补全（给前因/观察 → 预测后果/溯因链）
  T3 仿真轨迹预测（给初始态 → 预测演化序列）
  T4 ToT 搜索模仿（给问题 → 预测教师最优路径 token 序列）
  T5 置信度校准（给规则+证据 → 预测最终置信度）
  T6 偏好对齐（好回应得分 > 坏回应，margin ranking）

八源（全部可选，None 跳过）：
  S1 D.1 规则库       ← rule_store.json 持久化产物
  S2 B.1 因果头 trace ← CausalReasoningHead.reasoning_trace.to_dict()
  S3 B.2 仿真轨迹     ← Simulator.run_simulation 产物
  S4 C++.1 ToT 路径   ← ToTCoordinator.reason 产物（best_path/runner_ups）
  S5 D.2 演化记录     ← RuleEvolutionManager 规则晋升/印证/衰减
  S6 C.5 跨会话摘要   ← PortableSummary（rule_graph_snapshot/coherence_profile）
  S7 KPI 题库         ← 内置数学/逻辑题库（无外部依赖）
  S8 E.3 经验池       ← ExperienceBuffer（正负标签样本）

设计要点（支撑组件纪律）：
  - 纯标准库优先：模块顶层无 torch/numpy 依赖；
  - 双模式：在线 from_sources() 接受组件实例（鸭子类型），离线 from_files() 接受数据文件路径；
  - 统一产出：每行一个 JSON，含 task/input/target/source/domain/confidence/format；
  - 原子写落盘（复刻 D.1 RuleStore 五条铁律：原子写/三态容错/版本字段/确定性哈希/默认路径）；
  - 零外部依赖：所有语料来自 ELR 运行时产物，不联网、不读外部语料库、不要求外部模型。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-07
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from typing import Any, Dict, List, Optional, Tuple

# ============================================================
# 常量
# ============================================================

CORPORA_VERSION = "n2-v1"

DEFAULT_FILE_NAME = "endogenous_corpora.jsonl"

# KPI 题库（内置，无外部依赖；T7 端到端问答蒸馏用）
_KPI_MATH = [
    {"q": "如果 x + 5 = 12，求 x", "a": "7", "domain": "math"},
    {"q": "如果 3y = 24，求 y", "a": "8", "domain": "math"},
    {"q": "一个三角形底边长10，高为6，求面积", "a": "30", "domain": "math"},
    {"q": "200元打8折后是多少", "a": "160元", "domain": "math"},
    {"q": "如果一个数是偶数，它加2后是什么类型的数", "a": "偶数", "domain": "math"},
    {"q": "一个圆的半径是5，求周长（取π=3.14）", "a": "31.4", "domain": "math"},
    {"q": "如果 a > b 且 b > c，能否推出 a > c", "a": "能", "domain": "math"},
    {"q": "解方程 2x - 3 = 7", "a": "5", "domain": "math"},
]

_KPI_LOGIC = [
    {"q": "所有金属都导电，铜是金属，能否推出铜导电", "a": "能", "domain": "logic"},
    {"q": "如果今天下雨，地面会湿。今天地面湿了，能否推出下雨",
     "a": "不能（肯定后件谬误）", "domain": "logic"},
    {"q": "如果 p 则 q；如果 q 则 r；能否推出如果 p 则 r", "a": "能（传递）", "domain": "logic"},
    {"q": "命题'所有X都是Y，有些Y不是X'是否矛盾", "a": "不矛盾", "domain": "logic"},
    {"q": "如果一个整数能被4整除，它是否一定能被2整除", "a": "是", "domain": "logic"},
]

_KPI_PHYSICS = [
    {"q": "一个物体质量2kg，受到10N的力，加速度是多少", "a": "5m/s²", "domain": "physics"},
    {"q": "自由落体2秒后的速度（g=10m/s²）", "a": "20m/s", "domain": "physics"},
    {"q": "速度100km/h换算成m/s", "a": "约27.8m/s", "domain": "physics"},
    {"q": "一个物体做匀速直线运动，它受的合力是多少", "a": "零", "domain": "physics"},
]

_KPI_ECONOMY = [
    {"q": "商品原价100元，涨价20%后又打8折，最终价格", "a": "96元", "domain": "economy"},
    {"q": "供给增加时，均衡价格通常如何变化", "a": "下降", "domain": "economy"},
    {"q": "纳什均衡中，每个参与者单方面改变策略能否获得更好结果", "a": "不能", "domain": "economy"},
    {"q": "GDP增长3%同时通胀2%，实际增长是多少", "a": "约1%", "domain": "economy"},
]

_KPI_SOCIAL = [
    {"q": "一个群体中多数人的行为形成了什么", "a": "群体规范", "domain": "social"},
    {"q": "博弈论中双方都选背叛策略的结果叫什么", "a": "囚徒困境", "domain": "social"},
    {"q": "语言中的词汇和语法规则属于什么知识", "a": "社会共享知识", "domain": "social"},
]

KPI_QUESTIONS = (_KPI_MATH + _KPI_LOGIC + _KPI_PHYSICS
                 + _KPI_ECONOMY + _KPI_SOCIAL)

# ============================================================
# 工具函数
# ============================================================

def _default_data_dir() -> str:
    """默认数据目录（core_dev 文件上溯两级到 elr_sellm/data/）。"""
    here = os.path.dirname(os.path.abspath(__file__))
    pkg_root = os.path.dirname(os.path.dirname(here))
    d = os.path.join(pkg_root, "data")
    os.makedirs(d, exist_ok=True)
    return d


def _stable_hash(s: str) -> int:
    """确定性哈希（跨会话稳定，禁用内置 hash 的 PYTHONHASHSEED 随机化）。"""
    h = 0
    for ch in s:
        h = (h * 131 + ord(ch)) & 0xFFFFFFFF
    return h


def _norm_formal(expr: str) -> str:
    """归一化形式化表达式（去空白）。"""
    return re.sub(r"\s+", "", expr or "").lower()


def _atomic_write_jsonl(path: str, lines: List[str]) -> Dict[str, Any]:
    """
    原子写 JSONL（复刻 D.1 RuleStore 模式）。

    Returns: {"ok", "path", "note"} — 永不抛异常出边界
    """
    try:
        target_dir = os.path.dirname(path) or "."
        os.makedirs(target_dir, exist_ok=True)
        fd, tmp = tempfile.mkstemp(
            prefix=".corpora_", suffix=".tmp", dir=target_dir)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                for line in lines:
                    f.write(line)
                    f.write("\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
        return {"ok": True, "path": path, "note": "saved"}
    except Exception as e:
        return {"ok": False, "path": path,
                "note": "save_failed:{0}:{1}".format(type(e).__name__, e)}


def _hash_file(path: str) -> str:
    """sha256 分块哈希（1MB chunk）。"""
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            while True:
                chunk = f.read(1024 * 1024)
                if not chunk:
                    break
                h.update(chunk)
    except OSError:
        pass
    return h.hexdigest()


# ============================================================
# 内源语料构造器
# ============================================================
class EndogenousCorporaBuilder:
    """
    八源聚合 · 六任务样本生成 · 原子写落盘。

    用法：
        builder = EndogenousCorporaBuilder()
        samples = builder.build_from_sources(
            rule_store=store, causal_head=head, ...
        )
        result = builder.save(samples, "data/endogenous_corpora.jsonl")
        或
        samples = builder.build_from_files(
            rule_store_path="data/rule_store.json",
        )
    """

    def __init__(self, path: Optional[str] = None):
        self.path = path  # 默认 None，save() 时注入
        self.stats: Dict[str, int] = {}

    # ------------------------------------------------------------
    # 在线模式：从组件实例提取
    # ------------------------------------------------------------
    def build_from_sources(
        self,
        rule_store: Any = None,
        causal_head: Any = None,
        simulator: Any = None,
        tot_coordinator: Any = None,
        evolution: Any = None,
        summary: Any = None,
        experience_buffer: Any = None,
        kpi: Any = None,
    ) -> List[Dict[str, Any]]:
        """从八源组件实例聚合生成六任务样本（全部可选）。"""
        samples: List[Dict[str, Any]] = []
        self.stats = {}

        # S1 规则库 → T1 规则自编码
        s1 = self._s1_from_rule_store(rule_store)
        samples.extend(s1)
        self.stats["s1_rules"] = len(s1)

        # S9 规则合成源 → T2/T5/T6（零外部依赖：从规则库结构合成，不依赖 B 引擎）
        s9_t2, s9_t5, s9_t6 = self._s9_synthesize_from_rule_store(rule_store)
        samples.extend(s9_t2)
        self.stats["s9_synth_t2"] = len(s9_t2)
        samples.extend(s9_t5)
        self.stats["s9_synth_t5"] = len(s9_t5)
        samples.extend(s9_t6)
        self.stats["s9_synth_t6"] = len(s9_t6)

        # S2 因果头 trace → T2 因果链补全
        s2 = self._s2_from_causal_head(causal_head)
        samples.extend(s2)
        self.stats["s2_causal"] = len(s2)

        # S3 仿真轨迹 → T3 轨迹预测
        s3 = self._s3_from_simulator(simulator)
        samples.extend(s3)
        self.stats["s3_sim"] = len(s3)

        # S4 ToT 路径 → T4 搜索模仿
        s4 = self._s4_from_tot(tot_coordinator)
        samples.extend(s4)
        self.stats["s4_tot"] = len(s4)

        # S5 演化记录 → T5 置信度校准
        s5 = self._s5_from_evolution(evolution)
        samples.extend(s5)
        self.stats["s5_evolution"] = len(s5)

        # S6 C.5 摘要 → 跨会话经验泛化样本
        s6 = self._s6_from_summary(summary)
        samples.extend(s6)
        self.stats["s6_summary"] = len(s6)

        # S7 KPI 题库 → 端到端问答
        s7 = self._s7_from_kpi(kpi)
        samples.extend(s7)
        self.stats["s7_kpi"] = len(s7)

        # S8 E.3 经验池 → T6 偏好对齐
        s8 = self._s8_from_experience(experience_buffer)
        samples.extend(s8)
        self.stats["s8_pref"] = len(s8)

        self.stats["total"] = len(samples)
        return samples

    # ------------------------------------------------------------
    # 离线模式：从数据文件构造
    # ------------------------------------------------------------
    def build_from_files(
        self,
        rule_store_path: Optional[str] = None,
        summary_path: Optional[str] = None,
        experience_path: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """从持久化数据文件离线构造语料。"""
        samples: List[Dict[str, Any]] = []
        self.stats = {}

        # S1 从 rule_store.json
        if rule_store_path and os.path.exists(rule_store_path):
            try:
                with open(rule_store_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                s1 = self._s1_from_rule_dict(data)
                samples.extend(s1)
                self.stats["s1_rules"] = len(s1)
            except (OSError, json.JSONDecodeError):
                pass

        # S6 从 summary.json
        if summary_path and os.path.exists(summary_path):
            try:
                with open(summary_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                s6 = self._s6_from_summary_dict(data)
                samples.extend(s6)
                self.stats["s6_summary"] = len(s6)
            except (OSError, json.JSONDecodeError):
                pass

        # S8 从 neural_experience.json
        if experience_path and os.path.exists(experience_path):
            try:
                with open(experience_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                s8 = self._s8_from_experience_dict(data)
                samples.extend(s8)
                self.stats["s8_pref"] = len(s8)
            except (OSError, json.JSONDecodeError):
                pass

        # S7 KPI 题库始终可用（内置）
        s7 = self._s7_from_kpi(None)
        samples.extend(s7)
        self.stats["s7_kpi"] = len(s7)

        self.stats["total"] = len(samples)
        return samples

    # ------------------------------------------------------------
    # S1 规则库 → T1 规则自编码
    # ------------------------------------------------------------
    def _s1_from_rule_store(self, store: Any) -> List[Dict[str, Any]]:
        """从 RuleStore（或 RuleGraph）提取规则，生成 T1 样本。"""
        if store is None:
            return []
        # 鸭子类型：store.load() → RuleGraph；或 store.rules dict；或 store 本身是 list
        rules_data: List[Dict[str, Any]] = []
        try:
            if hasattr(store, "load") and callable(store.load):
                graph = store.load()
                rules_data = self._extract_rule_dicts(graph)
            elif hasattr(store, "rules"):
                rules_data = self._extract_rule_dicts(store.rules)
            elif isinstance(store, list):
                rules_data = self._extract_rule_dicts(store)
        except Exception:
            return []

        return self._s1_from_rule_list(rules_data)

    @staticmethod
    def _extract_rule_dicts(source: Any) -> List[Dict[str, Any]]:
        """从 RuleGraph.rules / dict / list / RuleGraph 对象提取 dict 列表。"""
        out: List[Dict[str, Any]] = []
        if source is None:
            return out
        # RuleGraph 对象：取 .rules 属性
        if hasattr(source, "rules") and not isinstance(source, dict):
            source = source.rules
        if source is None:
            return out
        items = source.values() if isinstance(source, dict) else source
        for r in items:
            if isinstance(r, dict):
                out.append(r)
            elif hasattr(r, "to_dict") and callable(getattr(r, "to_dict")):
                try:
                    out.append(r.to_dict())
                except Exception:
                    out.append({
                        "formal_expression": getattr(r, "formal_expression", ""),
                        "formal_expr": getattr(r, "formal_expr", ""),
                        "confidence": getattr(r, "confidence", 0.5),
                        "domain": getattr(r, "domain", "logic"),
                        "type": getattr(r, "type", "RELATION"),
                    })
            else:
                # 纯属性对象（mock 用）
                out.append({
                    "formal_expression": getattr(r, "formal_expression", ""),
                    "formal_expr": getattr(r, "formal_expr", ""),
                    "confidence": getattr(r, "confidence", 0.5),
                    "domain": getattr(r, "domain", "logic"),
                    "type": getattr(r, "type", "RELATION"),
                })
        return out

    def _s1_from_rule_dict(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """从 rule_store.json dict 结构提取规则。"""
        rules_data: List[Dict[str, Any]] = []
        try:
            loaded = data.get("loaded_graph", data.get("rules", []))
            if isinstance(loaded, dict):
                rules_data = list(loaded.values())
            elif isinstance(loaded, list):
                rules_data = loaded
        except Exception:
            pass
        return self._s1_from_rule_list(rules_data)

    def _s1_from_rule_list(self, rules: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """规则列表 → T1 自编码样本。"""
        out: List[Dict[str, Any]] = []
        for r in rules:
            formal = r.get("formal_expression") or r.get("formal_expr", "")
            if not formal:
                continue
            conf = float(r.get("confidence", 0.5))
            # mask 规则体：把参数替换为 [MASK]
            masked = self._mask_rule(formal)
            out.append({
                "task": "T1_self_encode",
                "input": masked,
                "target": formal,
                "source": "S1_rule_store",
                "domain": r.get("domain", "logic"),
                "confidence": conf,
                "format": "formal",
            })
        return out

    @staticmethod
    def _mask_rule(formal: str) -> str:
        """mask 规则参数（保留头和结构），用于自编码任务。"""
        # op(a, b, c, '+') → op([MASK], [MASK], [MASK], [MASK])
        m = re.match(r"^(\w+)\((.*)\)$", formal.strip())
        if not m:
            return "[MASK]"
        head = m.group(1)
        args_str = m.group(2)
        # 不 mask 运算符/比较符等常量（单引号内容）
        args = [a.strip() for a in args_str.split(",")]
        masked_args = []
        for a in args:
            a_s = a.strip()
            if (a_s.startswith("'") and a_s.endswith("'")) or \
               (a_s.startswith('"') and a_s.endswith('"')):
                masked_args.append(a_s)  # 运算符常量保留
            else:
                masked_args.append("[MASK]")
        return "{0}({1})".format(head, ", ".join(masked_args))

    # ------------------------------------------------------------
    # S2 因果头 → T2 因果链补全
    # ------------------------------------------------------------
    def _s2_from_causal_head(self, head: Any) -> List[Dict[str, Any]]:
        """从 CausalReasoningHead.reasoning_trace 提取 T2 样本。"""
        if head is None:
            return []
        trace = getattr(head, "reasoning_trace", None)
        if trace is None:
            return []
        try:
            td = trace.to_dict() if hasattr(trace, "to_dict") else {}
        except Exception:
            return []
        steps = td.get("steps", []) or []
        if len(steps) < 2:
            return []

        out: List[Dict[str, Any]] = []
        for i in range(len(steps) - 1):
            prev = steps[i]
            nxt = steps[i + 1]
            prev_expr = prev.get("expression", prev.get("rule_formal", ""))
            nxt_expr = nxt.get("expression", nxt.get("rule_formal", ""))
            if not prev_expr or not nxt_expr:
                continue
            conf = float(nxt.get("confidence", 0.5))
            method = prev.get("method", prev.get("rule_type", "forward"))
            out.append({
                "task": "T2_causal_complete",
                "input": prev_expr,
                "target": nxt_expr,
                "source": "S2_causal_head",
                "domain": "logic",
                "confidence": conf,
                "format": "causal_step",
                "method": method,
            })
        # 额外：把整条 trace 作为 CoT 链样本
        chain = " → ".join(
            s.get("expression", "") for s in steps if s.get("expression"))
        if len(chain) > 10:
            out.append({
                "task": "T2_causal_chain",
                "input": "请补全以下因果推理链：" + " → ".join(
                    s.get("expression", "?") if i % 2 == 0 else "[MASK]"
                    for i, s in enumerate(steps)
                ),
                "target": chain,
                "source": "S2_causal_head",
                "domain": "logic",
                "confidence": 0.7,
                "format": "causal_chain",
            })
        return out

    # ------------------------------------------------------------
    # S3 仿真轨迹 → T3 轨迹预测
    # ------------------------------------------------------------
    def _s3_from_simulator(self, sim: Any) -> List[Dict[str, Any]]:
        """从 Simulator 提取仿真轨迹样本（鸭子类型 run_simulation）。"""
        if sim is None:
            return []
        out: List[Dict[str, Any]] = []
        # 尝试五域仿真（B.2 模拟器）
        domains = ["math", "physics", "social", "economy", "logic"]
        for d in domains:
            try:
                fn = getattr(sim, "run_simulation", None)
                if fn is None:
                    break
                result = fn(domain=d, steps=10)
                if not isinstance(result, dict):
                    continue
                trajectory = result.get("trajectory", []) or result.get(
                    "states", [])
                if len(trajectory) < 3:
                    continue
                # 初始态 → 后续态序列（截断 5 步）
                init = trajectory[0]
                target_seq = " → ".join(
                    str(trajectory[i]) for i in range(1, min(6, len(trajectory))))
                out.append({
                    "task": "T3_trajectory_predict",
                    "input": str(init),
                    "target": target_seq,
                    "source": "S3_simulator",
                    "domain": d,
                    "confidence": 0.7,
                    "format": "trajectory",
                })
            except Exception:
                continue
        return out

    # ------------------------------------------------------------
    # S4 ToT 路径 → T4 搜索模仿
    # ------------------------------------------------------------
    def _s4_from_tot(self, tot: Any) -> List[Dict[str, Any]]:
        """从 ToTCoordinator 提取搜索路径样本（鸭子类型）。"""
        if tot is None:
            return []
        # ToT 本身无持久化路径历史，这里生成**自举样本**：
        # 用随机问题 + 空搜索树作为输入，让 N3 蒸馏从零学习搜索模式
        # 真实搜索路径样本需来自 N3 运行时积累
        out: List[Dict[str, Any]] = []
        # 五域自举：给每个域一个代表性问题 + 预期搜索行为模板
        bootstraps = [
            ("math", "推导等式性质",
             "op(a,b,c,'+') → eq(c,a+b) → imp(eq(x,a+b), eq(x,b+a))"),
            ("physics", "分析物体运动",
             "prop(obj, moving) → imp(prop(obj,moving), prop(obj,has_velocity)) → prop(obj, has_velocity)"),
            ("logic", "判断命题蕴含",
             "imp(p,q) → imp(q,r) → imp(p,r)"),
            ("social", "分析群体行为",
             "prop(group, has_norm) → imp(prop(group,has_norm), prop(member, follows_norm)) → prop(member, follows_norm)"),
            ("economy", "分析供需关系",
             "prop(market, has_supply) → imp(prop(market,has_supply), prop(price, determined)) → prop(price, determined)"),
        ]
        for dom, q, path in bootstraps:
            out.append({
                "task": "T4_tot_search",
                "input": q,
                "target": path,
                "source": "S4_tot_coordinator",
                "domain": dom,
                "confidence": 0.6,
                "format": "search_path",
                "note": "bootstrap",
            })
        return out

    # ------------------------------------------------------------
    # S5 演化记录 → T5 置信度校准
    # ------------------------------------------------------------
    def _s5_from_evolution(self, evolution: Any) -> List[Dict[str, Any]]:
        """从 RuleEvolutionManager 提取规则演化样本（鸭子类型）。"""
        if evolution is None:
            return []
        out: List[Dict[str, Any]] = []
        try:
            # 尝试从 evolution 读规则置信度变化（鸭子类型）
            rules_view = getattr(evolution, "rules_view", None) or \
                         getattr(evolution, "get_rules_confidence", None)
            if callable(rules_view):
                rules_view = rules_view()
            if rules_view is None:
                rules_view = {}
            if isinstance(rules_view, dict):
                for rid, info in rules_view.items():
                    if not isinstance(info, dict):
                        continue
                    formal = info.get("formal_expression", "")
                    if not formal:
                        continue
                    conf = float(info.get("confidence", 0.5))
                    verifies = int(info.get("verification_count", 0))
                    out.append({
                        "task": "T5_confidence_calibrate",
                        "input": formal,
                        "target": round(conf, 4),
                        "source": "S5_evolution",
                        "domain": info.get("domain", "logic"),
                        "confidence": conf,
                        "format": "scalar",
                        "evidence": {"verification_count": verifies},
                    })
        except Exception:
            pass
        return out

    # ------------------------------------------------------------
    # S6 C.5 摘要 → 跨会话经验泛化
    # ------------------------------------------------------------
    def _s6_from_summary(self, summary: Any) -> List[Dict[str, Any]]:
        """从 PortableSummary 提取跨会话经验样本。"""
        if summary is None:
            return []
        try:
            data = summary if isinstance(summary, dict) else (
                summary.to_dict() if hasattr(summary, "to_dict") else {})
        except Exception:
            return []
        return self._s6_from_summary_dict(data)

    def _s6_from_summary_dict(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        summary = data.get("summary", data)
        if not isinstance(summary, dict):
            return []
        out: List[Dict[str, Any]] = []

        # coherence_profile → 泛化样本
        cp = summary.get("coherence_profile", {})
        if cp:
            rules_checked = int(cp.get("rules_checked", 0))
            if rules_checked > 0:
                avg_conf = float(cp.get("avg_rule_confidence", 0.5))
                out.append({
                    "task": "T5_confidence_calibrate",
                    "input": "跨会话规则检查平均置信度",
                    "target": round(avg_conf, 4),
                    "source": "S6_summary",
                    "domain": "logic",
                    "confidence": avg_conf,
                    "format": "scalar",
                    "evidence": {"rules_checked": rules_checked},
                })

        # rule_graph_snapshot → T1 补充样本
        snap = summary.get("rule_graph_snapshot", {})
        rules_list = snap.get("rules", []) if isinstance(snap, dict) else []
        if rules_list:
            out.extend(self._s1_from_rule_list(rules_list))

        return out

    # ------------------------------------------------------------
    # S7 KPI 题库 → 端到端问答
    # ------------------------------------------------------------
    def _s7_from_kpi(self, kpi: Any) -> List[Dict[str, Any]]:
        """内置 KPI 题库（无外部依赖，始终可用）。"""
        out: List[Dict[str, Any]] = []
        questions = KPI_QUESTIONS
        if isinstance(kpi, list) and len(kpi) > 0:
            questions = kpi  # 允许注入扩展题库
        for item in questions:
            if not isinstance(item, dict):
                continue
            q = item.get("question") or item.get("q", "")
            a = item.get("answer") or item.get("a", "")
            dom = item.get("domain", "logic")
            if not q or not a:
                continue
            out.append({
                "task": "T7_end_to_end",
                "input": q,
                "target": a,
                "source": "S7_kpi",
                "domain": dom,
                "confidence": 1.0,  # KPI 答案确定
                "format": "qa",
            })
        return out

    # ------------------------------------------------------------
    # S8 经验池 → T6 偏好对齐
    # ------------------------------------------------------------
    def _s8_from_experience(self, buf: Any) -> List[Dict[str, Any]]:
        """从 ExperienceBuffer 提取正负偏好样本。"""
        if buf is None:
            return []
        out: List[Dict[str, Any]] = []
        try:
            # 鸭子类型：直接迭代 experiences 或调 get_samples()
            experiences = getattr(buf, "experiences", None)
            if experiences is None and hasattr(buf, "get_samples"):
                experiences = buf.get_samples()
            if isinstance(experiences, list):
                for exp in experiences:
                    if not isinstance(exp, dict):
                        continue
                    text = exp.get("text", exp.get("response", ""))
                    label = exp.get("label", 0)
                    weight = float(exp.get("weight", 1.0))
                    if not text:
                        continue
                    good = label > 0
                    out.append({
                        "task": "T6_preference",
                        "input": text,
                        "target": 1.0 if good else 0.0,
                        "source": "S8_experience",
                        "domain": exp.get("domain", "logic"),
                        "confidence": weight,
                        "format": "binary",
                        "label": "positive" if good else "negative",
                    })
        except Exception:
            pass
        return out

    def _s8_from_experience_dict(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """从 neural_experience.json 提取偏好样本。"""
        experiences = data.get("experiences", data.get("items", []))
        buf_mock = type("BufMock", (), {"experiences": experiences})()
        return self._s8_from_experience(buf_mock)

    # ------------------------------------------------------------
    # 域推断（从规则 id / formal_expression 推断五域标签）
    # ------------------------------------------------------------
    @staticmethod
    def _infer_domain(rule: Dict[str, Any]) -> str:
        """
        从规则结构推断五域标签（math / physics / social / economy / logic）。
        规则可能缺失 domain 字段（rule_store.json 全部 domain='none'），
        需要从 id + formal_expression + type + metadata 综合判断。
        """
        rid = (rule.get("id", "") or "").lower()
        formal = (rule.get("formal_expression", "") or rule.get("formal_expr", "") or "").lower()
        rtype = (rule.get("type", "") or "").lower()

        # 1. 显式 domain 优先
        explicit = rule.get("domain")
        if explicit and explicit not in ("none", "", None):
            return explicit

        # 2. math：运算/算术/代数
        math_keywords = [
            "add", "multipl", "subtract", "divide", "commutative", "identity",
            "even", "square", "distributive", "algebra", "polynomial",
            "op(", "'+'", "'-'", "'*'", "'/'", "'%'",
        ]
        if any(k in rid for k in math_keywords) or \
           any(k in formal for k in math_keywords):
            return "math"

        # 3. physics：运动/力/能量/物理量
        physics_keywords = [
            "moving", "velocity", "force", "mass", "energy", "acceleration",
            "friction", "gravity", "wave", "particle", "field",
        ]
        if any(k in rid for k in physics_keywords) or \
           any(k in formal for k in physics_keywords):
            return "physics"

        # 4. economy：供需/价格/均衡/纳什
        economy_keywords = [
            "equilibrium", "price", "supply", "demand", "nash", "market",
            "trade", "cost", "profit", "utility",
        ]
        if any(k in rid for k in economy_keywords) or \
           any(k in formal for k in economy_keywords):
            return "economy"

        # 5. social：语义/关系/中文规则
        social_keywords = [
            "semword", "semop", "chinese", "语言", "关系", "rel(",
            "prop(", "分析", "结构", "运算", "帮助", "请", "帮",
        ]
        if any(k in rid for k in social_keywords) or \
           any(k in formal for k in social_keywords):
            return "social"

        # 6. logic：逻辑连接词/推理结构
        logic_keywords = [
            "transitivity", "implication", "equivalence", "contradiction",
            "tautology", "and(", "or(", "not(", "imp(", "eq(",
            "forall", "exists", "def(",
        ]
        if any(k in rid for k in logic_keywords) or \
           any(k in formal for k in logic_keywords):
            return "logic"

        # 默认 logic（最安全的兜底）
        return "logic"

    # ------------------------------------------------------------
    # S9 规则合成源（零外部依赖，不碰 B 引擎）
    # ------------------------------------------------------------
    def _s9_synthesize_from_rule_store(
        self, store: Any
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
        """
        从 rule_store 提取规则后，合成 T2/T5/T6 样本。

        Returns: (T2_list, T5_list, T6_list)
        """
        if store is None:
            return [], [], []

        try:
            # 先把 RuleStore 对象正确 load 成 RuleGraph
            # （_extract_rule_dicts 不处理 RuleStore.load() 这一步）
            actual_source = store
            if hasattr(store, "load") and callable(store.load):
                actual_source = store.load()
        except Exception:
            return [], [], []

        try:
            # 复用 _extract_rule_dicts 获取规则 dict 列表
            rules_data = self._extract_rule_dicts(actual_source)
        except Exception:
            return [], [], []

        if not rules_data:
            return [], [], []

        # 给每条规则推断 domain（补齐缺失的 domain 字段）
        for r in rules_data:
            if not r.get("domain") or r.get("domain") == "none":
                r["domain"] = self._infer_domain(r)

        # 域平衡 bootstrap：规则数 < BOOTSTRAP_MIN 的域，
        # 从 math/logic 域复制规则并改 domain 标签
        BOOTSTRAP_MIN = 8
        from collections import defaultdict
        dom_counter = defaultdict(list)
        for i, r in enumerate(rules_data):
            dom_counter[r.get("domain", "logic")].append(i)

        # 源域：math/logic（规则最多、质量最好）
        source_indices = dom_counter.get("math", []) + dom_counter.get("logic", [])
        new_rules_added = 0
        for target_dom in ("physics", "economy", "social"):
            current = dom_counter.get(target_dom, [])
            if len(current) >= BOOTSTRAP_MIN:
                continue
            needed = BOOTSTRAP_MIN - len(current)
            for src_idx in source_indices[:needed]:
                src = rules_data[src_idx]
                copy = dict(src)
                copy["id"] = "BS_{0}_{1}".format(target_dom, new_rules_added)
                copy["domain"] = target_dom
                copy["confidence"] = float(src.get("confidence", 0.5)) * 0.9
                copy["formal_expression"] = src.get("formal_expression", "")
                copy["bootstrap_from"] = src.get("id", "")
                rules_data.append(copy)
                dom_counter[target_dom].append(len(rules_data) - 1)
                new_rules_added += 1

        t2 = self._synthesize_t2(rules_data)
        t5 = self._synthesize_t5(rules_data)
        t6 = self._synthesize_t6(rules_data)
        return t2, t5, t6

    @staticmethod
    def _synthesize_t2(rules: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        合成 T2 因果链补全样本。

        三级优先级：
        1. 真实 dependencies 字段（rule A.dependencies 包含 rule B.id → B 依赖 A）
        2. 变量共享（rule A.outputs ∩ rule B.inputs ≠ ∅）
        3. Bootstrap 同域规则对（保证最少覆盖）
        """
        out: List[Dict[str, Any]] = []
        id_to_rule = {r.get("id", ""): r for r in rules if r.get("id")}
        used = set()  # 避免重复

        # 优先级 1：真实依赖
        for r in rules:
            rid = r.get("id", "")
            for dep_id in r.get("dependencies", []) or []:
                key = (dep_id, rid)
                if key in used:
                    continue
                used.add(key)
                dep_rule = id_to_rule.get(dep_id)
                if dep_rule is None:
                    continue
                dep_formal = dep_rule.get("formal_expression", "")
                cur_formal = r.get("formal_expression", "")
                if not dep_formal or not cur_formal:
                    continue
                out.append({
                    "task": "T2_causal_step",
                    "input": dep_formal,
                    "target": cur_formal,
                    "source": "S9_synth_dependency",
                    "domain": r.get("domain", "logic"),
                    "confidence": float(r.get("confidence", 0.5)),
                    "format": "causal_step",
                    "method": "dependency_chain",
                })

        # 优先级 2：变量共享
        output_map: Dict[str, List[Dict[str, Any]]] = {}
        input_map: Dict[str, List[Dict[str, Any]]] = {}
        for r in rules:
            for out_var in r.get("outputs", []) or []:
                output_map.setdefault(out_var, []).append(r)
            for in_var in r.get("inputs", []) or []:
                input_map.setdefault(in_var, []).append(r)

        shared_vars = set(output_map.keys()) & set(input_map.keys())
        for var in shared_vars:
            for producer in output_map[var]:
                for consumer in input_map[var]:
                    p_id = producer.get("id", "")
                    c_id = consumer.get("id", "")
                    if p_id == c_id:
                        continue
                    key = (p_id, c_id)
                    if key in used:
                        continue
                    used.add(key)
                    out.append({
                        "task": "T2_causal_step",
                        "input": producer.get("formal_expression", ""),
                        "target": consumer.get("formal_expression", ""),
                        "source": "S9_synth_variable",
                        "domain": consumer.get("domain", "logic"),
                        "confidence": float(consumer.get("confidence", 0.5)),
                        "format": "causal_step",
                        "method": "variable_share:" + var,
                    })

        # 优先级 3：bootstrap 同域规则对（保证最少每域 5 条 T2）
        from collections import defaultdict
        domain_groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for r in rules:
            d = r.get("domain", "logic")
            domain_groups[d].append(r)

        target_per_domain = 5
        for dom, group in domain_groups.items():
            if len(group) < 2:
                continue
            existing_in_domain = sum(
                1 for s in out if s.get("domain") == dom)
            needed = max(0, target_per_domain - existing_in_domain)
            if needed <= 0:
                continue
            pairs_added = 0
            for i, ra in enumerate(group):
                for rb in group[i + 1:]:
                    if pairs_added >= needed:
                        break
                    ra_id = ra.get("id", "")
                    rb_id = rb.get("id", "")
                    key = (ra_id, rb_id)
                    if key in used:
                        continue
                    used.add(key)
                    out.append({
                        "task": "T2_causal_step",
                        "input": ra.get("formal_expression", ""),
                        "target": rb.get("formal_expression", ""),
                        "source": "S9_synth_bootstrap",
                        "domain": dom,
                        "confidence": float(rb.get("confidence", 0.5)) * 0.8,
                        "format": "causal_step",
                        "method": "bootstrap_pair",
                    })
                    pairs_added += 1
                if pairs_added >= needed:
                    break

        return out

    @staticmethod
    def _synthesize_t5(rules: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        合成 T5 置信度校准样本：每条规则天然是一条
        input=formal_expression → target=confidence（标量）。
        """
        out: List[Dict[str, Any]] = []
        for r in rules:
            formal = r.get("formal_expression") or r.get("formal_expr", "")
            if not formal:
                continue
            conf = float(r.get("confidence", 0.5))
            dom = r.get("domain", "logic")
            out.append({
                "task": "T5_confidence_calibrate",
                "input": formal,
                "target": round(conf, 4),
                "source": "S9_synth_confidence",
                "domain": dom,
                "confidence": conf,
                "format": "scalar",
                "evidence": {
                    "verification_count": int(r.get("verification_count", 0)),
                },
            })
        return out

    @staticmethod
    def _synthesize_t6(rules: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        合成 T6 偏好对齐样本：
        同域内 confidence ≥ 0.8 为 positive，≤ 0.6 为 negative，
        生成 margin ranking 对。

        当同域内正负样本不同时存在时，使用 fallback：
        - 正样本扰动生成伪负样本（替换运算符/常量）
        - 跨域 fallback（通用域标签 cross_domain）
        """
        from collections import defaultdict
        import re as _re

        def _perturb_formal(formal: str) -> str:
            """扰动 formal_expression 生成伪负样本（替换运算符或参数）。"""
            # 替换运算符常量：'+', '-', '*', '/' → '?'
            perturbed = _re.sub(
                r"'[+\-*/%=<>]'", "'?'", formal)
            # 如果没匹配到运算符，随机把最后一个参数改成 [MASK]
            if perturbed == formal and formal.endswith(")"):
                perturbed = _re.sub(
                    r"\(([^)]*)\)$",
                    lambda m: "(" + m.group(1).rsplit(",", 1)[0] + ", 'INVALID')",
                    formal)
            return perturbed

        domain_groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for r in rules:
            d = r.get("domain", "logic")
            domain_groups[d].append(r)

        out: List[Dict[str, Any]] = []
        global_limit = len(domain_groups) * 20  # 每域最多 20 对

        for dom, group in domain_groups.items():
            positives = [r for r in group
                         if float(r.get("confidence", 0)) >= 0.8]
            negatives = [r for r in group
                         if float(r.get("confidence", 1.0)) <= 0.6]

            added = 0

            # 路径 A：同域正-负对
            if positives and negatives:
                for pos in positives:
                    for neg in negatives:
                        pos_f = pos.get("formal_expression", "")
                        neg_f = neg.get("formal_expression", "")
                        if not pos_f or not neg_f:
                            continue
                        out.append({
                            "task": "T6_preference",
                            "input": "RULE_A:{0} | RULE_B:{1}".format(pos_f, neg_f),
                            "target": 1.0,
                            "source": "S9_synth_preference",
                            "domain": dom,
                            "confidence": 1.0,
                            "format": "binary",
                            "label": "positive",
                            "margin_meta": {
                                "pos_conf": float(pos.get("confidence", 0)),
                                "neg_conf": float(neg.get("confidence", 1.0)),
                            },
                        })
                        added += 1
                        if added >= global_limit:
                            break
                    if added >= global_limit:
                        break

            # 路径 B：同域只有正样本 → 扰动生成伪负
            elif positives and not negatives:
                for pos in positives:
                    pos_f = pos.get("formal_expression", "")
                    perturbed = _perturb_formal(pos_f)
                    if perturbed == pos_f:
                        continue
                    out.append({
                        "task": "T6_preference",
                        "input": "RULE_A:{0} | RULE_B:{1}".format(pos_f, perturbed),
                        "target": 1.0,  # 选 A（原规则）
                        "source": "S9_synth_perturbed",
                        "domain": dom,
                        "confidence": 1.0,
                        "format": "binary",
                        "label": "positive",
                        "margin_meta": {
                            "pos_conf": float(pos.get("confidence", 0)),
                            "neg_conf": 0.1,  # 扰动规则伪置信度
                        },
                    })
                    added += 1
                    if added >= global_limit:
                        break

            # 路径 C：同域只有负样本（或都没有）→ 跳过
            # （cross-domain fallback 可选实现，通常不需要）

        return out

    # ------------------------------------------------------------
    # 持久化
    # ------------------------------------------------------------
    def save(self, samples: List[Dict[str, Any]],
             path: Optional[str] = None) -> Dict[str, Any]:
        """
        原子写 JSONL 落盘。每行一个 JSON，首行为版本元信息。

        Returns: {"ok", "path", "note", "count"} — 永不抛异常出边界
        """
        target = path or self.path or os.path.join(
            _default_data_dir(), DEFAULT_FILE_NAME)

        # 首行：版本元信息（不含 file_hash，鸡生蛋问题——加载时动态计算）
        meta = {
            "version": CORPORA_VERSION,
            "generator": "EndogenousCorporaBuilder",
            "sample_count": len(samples),
            "stats": self.stats,
        }
        meta_line = json.dumps(meta, ensure_ascii=False)

        sample_lines = [
            json.dumps(s, ensure_ascii=False) for s in samples
            if isinstance(s, dict)
        ]

        all_lines = [meta_line] + sample_lines
        res = _atomic_write_jsonl(target, all_lines)
        if res["ok"]:
            res["count"] = len(sample_lines)
            # 文件哈希作为运行时信息（不入文件，避免鸡生蛋）
            res["file_hash"] = _hash_file(target)
        return res

    @staticmethod
    def load(path: str) -> Dict[str, Any]:
        """
        加载 corpora 文件。

        Returns: {"ok", "note", "meta", "samples", "sample_count", "file_hash"}
        """
        if not os.path.exists(path):
            return {"ok": False, "note": "file_missing",
                    "meta": {}, "samples": [], "sample_count": 0,
                    "file_hash": None}
        try:
            with open(path, "r", encoding="utf-8") as f:
                lines = [ln.strip() for ln in f if ln.strip()]
            if not lines:
                return {"ok": False, "note": "empty_file",
                        "meta": {}, "samples": [], "sample_count": 0,
                        "file_hash": None}
            meta = json.loads(lines[0])
            version = meta.get("version", "")
            if version and not version.startswith("n2"):
                return {"ok": False, "note": "version_unsupported:{0}".format(version),
                        "meta": {}, "samples": [], "sample_count": 0,
                        "file_hash": None}
            samples = [json.loads(ln) for ln in lines[1:]]
            h = _hash_file(path)
            return {"ok": True, "note": "loaded",
                    "meta": meta, "samples": samples,
                    "sample_count": len(samples),
                    "file_hash": h}
        except json.JSONDecodeError as e:
            return {"ok": False, "note": "corrupt:{0}".format(type(e).__name__),
                    "meta": {}, "samples": [], "sample_count": 0,
                    "file_hash": None}
        except OSError as e:
            return {"ok": False, "note": "io_error:{0}".format(type(e).__name__),
                    "meta": {}, "samples": [], "sample_count": 0,
                    "file_hash": None}


# ============================================================
# 自测段（N2 组件验证，临时目录，不污染 data 目录）
# ============================================================
if __name__ == "__main__":
    import sys
    project_root = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", ".."))
    sys.path.insert(0, project_root)

    import shutil
    _tmp = tempfile.mkdtemp(prefix="n2_corpora_")
    print("TEMP_DIR =", _tmp)

    builder = EndogenousCorporaBuilder()

    # 1. 无任何源：仅 KPI 题库
    samples_empty = builder.build_from_sources()
    print("无源样本数（仅 KPI）:", len(samples_empty))
    assert len(samples_empty) >= 13, "KPI 题库应 ≥13 题"

    # 2. S1 规则库 mock
    rules_mock = type("RG", (), {"rules": {
        "r1": type("R", (), {
            "formal_expression": "op(a, b, c, '+')",
            "type": "RELATION",
            "confidence": 0.9, "domain": "math",
        })(),
        "r2": type("R", (), {
            "formal_expression": "eq(c, a_plus_b)",
            "type": "RELATION",
            "confidence": 0.85, "domain": "math",
        })(),
    }})()
    samples_s1 = builder.build_from_sources(rule_store=rules_mock)
    s1_count = len([s for s in samples_s1 if s["task"] == "T1_self_encode"])
    print("S1 T1 样本数:", s1_count)
    assert s1_count >= 2, "S1 应生成 ≥2 自编码样本"

    # 3. S2 因果头 mock（带 reasoning_trace）
    trace_mock = type("Trace", (), {
        "to_dict": lambda self: {
            "steps": [
                {"expression": "prop(x, positive)", "method": "forward",
                 "confidence": 0.8},
                {"expression": "imp(positive(x), valid(x))",
                 "method": "forward", "confidence": 0.75},
                {"expression": "prop(x, valid)", "method": "forward",
                 "confidence": 0.7},
            ]
        }
    })()
    head_mock = type("H", (), {"reasoning_trace": trace_mock})()
    samples_s2 = builder.build_from_sources(causal_head=head_mock)
    s2_count = len([s for s in samples_s2 if s["task"].startswith("T2")])
    print("S2 T2 样本数:", s2_count)
    assert s2_count >= 2

    # 4. S4 ToT bootstrap
    samples_s4 = builder.build_from_sources(tot_coordinator=object())
    s4_count = len([s for s in samples_s4 if s["task"] == "T4_tot_search"])
    print("S4 T4 样本数:", s4_count)
    assert s4_count == 5, "ToT bootstrap 应 5 域各 1"

    # 5. 全源聚合
    all_samples = builder.build_from_sources(
        rule_store=rules_mock,
        causal_head=head_mock,
        tot_coordinator=object(),
    )
    print("聚合样本总数:", len(all_samples))
    assert len(all_samples) >= 20

    # 6. 持久化 + 加载 + 版本拒绝
    out_path = os.path.join(_tmp, "test_corpora.jsonl")
    res = builder.save(all_samples, out_path)
    print("save 结果:", res)
    assert res["ok"] is True and res["count"] >= 20

    loaded = EndogenousCorporaBuilder.load(out_path)
    print("load 结果 ok=", loaded["ok"], "count=", loaded["sample_count"])
    assert loaded["ok"] is True
    assert loaded["sample_count"] == len(all_samples)
    assert loaded["meta"]["version"].startswith("n2")
    assert loaded["meta"]["file_hash"] is not None

    # 版本拒绝
    old_path = os.path.join(_tmp, "old_corpora.jsonl")
    with open(old_path, "w", encoding="utf-8") as f:
        f.write(json.dumps({"version": "v1", "sample_count": 1}))
        f.write("\n{}\n")
    old_loaded = EndogenousCorporaBuilder.load(old_path)
    print("旧版本拒绝:", old_loaded["note"])
    assert old_loaded["ok"] is False and old_loaded["note"].startswith(
        "version_unsupported")

    # 文件不存在
    missing = EndogenousCorporaBuilder.load(
        os.path.join(_tmp, "nope.jsonl"))
    assert missing["note"] == "file_missing"

    # 损坏 JSON
    bad_path = os.path.join(_tmp, "bad.jsonl")
    with open(bad_path, "w", encoding="utf-8") as f:
        f.write("{not valid json\n")
    bad = EndogenousCorporaBuilder.load(bad_path)
    assert bad["ok"] is False

    # 7. 原子写无 .tmp 残留
    tmps = [f for f in os.listdir(_tmp) if f.endswith(".tmp")]
    assert len(tmps) == 0, "原子写后不应残留 .tmp 文件"

    # 8. 统计
    print("\n聚合 stats:", builder.stats)
    print("各任务样本分布:")
    task_dist: Dict[str, int] = {}
    for s in all_samples:
        task_dist[s["task"]] = task_dist.get(s["task"], 0) + 1
    for t, c in sorted(task_dist.items()):
        print("  {0}: {1}".format(t, c))

    # 清理
    shutil.rmtree(_tmp, ignore_errors=True)
    print("\n[OK] N2 EndogenousCorporaBuilder 自测全部通过")
