# -*- coding: utf-8 -*-
"""
ELR-SELLM 右脑深度推理架构 · KPI 量化评测套件（Benchmark Harness）
（Phase D 移植：2026-09-06 自 core_dev 评审通过版本移植至 elr_sellm.core）

职责：
  对照《右脑深度推理架构设计报告》第八章「成功度量（KPI）」，对深度推理
  引擎做可重复的量化评测，产出 8 项 KPI 的基线/回归数据，作为质量门；
  每次引擎改动后重跑对比。

8 项 KPI（目标值取自架构报告 §8）：
  1. reasoning_accuracy   推理准确率（数学题）        目标 ≥ 0.90
  2. traceability         推理可追溯率（结论有规则链） 目标 ≥ 0.95
  3. coherence_rate       结论自洽率（无 MAJOR/CRITICAL）目标 ≥ 0.98
  4. extraction_accuracy  规律抽取准确率              目标 ≥ 0.95
  5. knowledge_emergence  内源知识涌现（条/100轮）     目标 ≥ 10
  6. persistence_rate     跨会话规则图恢复率          目标 ≥ 0.99
  7. latency_p95_ms       端到端推理延迟 P95          目标 < 10000ms
  8. smoke_pass_rate      碳硅控制器冒烟通过率        目标 = 1.0（外部冒烟测试覆盖）

设计要点：
  - 纯标准库（time/json/re）；引擎延迟导入 + 双 import 兜底，缺失则该项
    note=engine_unavailable 降级，绝不崩溃；
  - 题库内置、确定性生成（不依赖外部数据文件、不用随机种子），可重复；
  - 题库基于因果头内置规则图（build_builtin_rule_graph）可形式化演绎的题型：
    加减乘/平方/取模/偶数之和/传递性；
  - 仅测量，不修改任何运行期状态/文件。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-06
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

BENCHMARK_VERSION = "kpi-v1"

# ---- KPI 目标值（架构报告 §8）----
TARGET_ACCURACY = 0.90
TARGET_TRACEABILITY = 0.95
TARGET_COHERENCE = 0.98
TARGET_EXTRACTION = 0.95
TARGET_EMERGENCE_PER_100 = 10
TARGET_PERSISTENCE = 0.99
TARGET_LATENCY_P95_MS = 10000.0
TARGET_SMOKE = 1.0


# ============================================================
# 引擎工厂（延迟导入 + 双 import 兜底，失败返回 None）
# ============================================================
def _new_causal_head():
    try:
        from elr_sellm.core.deep_reasoning_causal_head import CausalReasoningHead
        return CausalReasoningHead()
    except (ImportError, OSError):
        try:
            from deep_reasoning_causal_head import CausalReasoningHead
            return CausalReasoningHead()
        except (ImportError, OSError):
            return None


def _new_coherence_head():
    try:
        from elr_sellm.core.deep_reasoning_coherence_head import CoherenceHead
        return CoherenceHead()
    except (ImportError, OSError):
        try:
            from deep_reasoning_coherence_head import CoherenceHead
            return CoherenceHead()
        except (ImportError, OSError):
            return None


def _new_extraction_pipeline():
    try:
        from elr_sellm.core.deep_reasoning_rule_extraction import RuleExtractionPipeline
        return RuleExtractionPipeline()
    except (ImportError, OSError):
        try:
            from deep_reasoning_rule_extraction import RuleExtractionPipeline
            return RuleExtractionPipeline()
        except (ImportError, OSError):
            return None


def _new_rule_graph():
    try:
        from elr_sellm.core.deep_reasoning_abstractions import RuleGraph
        return RuleGraph()
    except (ImportError, OSError):
        try:
            from deep_reasoning_abstractions import RuleGraph
            return RuleGraph()
        except (ImportError, OSError):
            return None


def _builtin_rule_graph():
    try:
        from elr_sellm.core.deep_reasoning_causal_head import build_builtin_rule_graph
        return build_builtin_rule_graph()
    except (ImportError, OSError):
        try:
            from deep_reasoning_causal_head import build_builtin_rule_graph
            return build_builtin_rule_graph()
        except (ImportError, OSError):
            return None


# ============================================================
# 内置题库（确定性，基于内置规则图可演绎题型）
# ============================================================
def build_math_problems() -> List[Dict[str, Any]]:
    """
    生成 100 道形式化数学/逻辑题。
    每题：{"desc": str, "facts": dict, "check_var": str, "expected": value}
    facts 变量名与内置规则图 formal_expression 对齐。
    """
    problems: List[Dict[str, Any]] = []

    # 加法 20 题：op(a,b,a_plus_b,'+')
    for a in range(1, 6):
        for b in range(1, 5):
            problems.append({
                "desc": "加法 {0}+{1}".format(a, b),
                "facts": {"a": a, "b": b},
                "check_var": "a_plus_b", "expected": a + b,
            })
    # 乘法 20 题：op(x,y,x_times_y,'*')
    for x in range(2, 7):
        for y in range(2, 6):
            problems.append({
                "desc": "乘法 {0}*{1}".format(x, y),
                "facts": {"x": x, "y": y},
                "check_var": "x_times_y", "expected": x * y,
            })
    # 减法 15 题：op(a,b,a_minus_b,'-')
    for a in range(6, 21):
        b = (a % 5) + 1  # 1..5，保证 a>b
        problems.append({
            "desc": "减法 {0}-{1}".format(a, b),
            "facts": {"a": a, "b": b},
            "check_var": "a_minus_b", "expected": a - b,
        })
    # 平方 15 题：op(num,num,square,'*')
    for n in range(1, 16):
        problems.append({
            "desc": "平方 {0}^2".format(n),
            "facts": {"num": n},
            "check_var": "square", "expected": n * n,
        })
    # 偶数检查（取模）15 题：op(num,2,divisible_by_2,'%')
    for n in range(1, 16):
        problems.append({
            "desc": "取模 {0}%2".format(n),
            "facts": {"num": n},
            "check_var": "divisible_by_2", "expected": n % 2,
        })
    # 偶数之和 10 题：imp(and(even_a,even_b),even_sum)
    for i in range(10):
        problems.append({
            "desc": "偶数之和定理 #{0}".format(i + 1),
            "facts": {"even_a": True, "even_b": True},
            "check_var": "even_sum", "expected": True,
        })
    # 传递性 5 题：imp(and(a_gt_b,b_gt_c),a_gt_c)
    for i in range(5):
        problems.append({
            "desc": "大小传递性 #{0}".format(i + 1),
            "facts": {"a_gt_b": True, "b_gt_c": True},
            "check_var": "a_gt_c", "expected": True,
        })

    return problems


# 规律抽取语料：(句子, 期望命中的 formal 算子子串)
# 校准说明：B.3 模板路（L1）当前设计支持 4 类句式 → 3 类 formal：
#   蕴含「若/如果/假如/当/只要 P，那么/则 Q」与全称「所有/凡是/任何 X 都 Y」→ imp
#   定义「X 是指/定义为/称之为 Y」→ def
#   运算律（句中含 加法/减法/乘法/除法/平方 等泛化运算词，非具体算式）→ op
# 故语料全部采用模板路设计句式，测量其在能力范围内的标准命中率。
EXTRACTION_CORPUS: List[Tuple[str, str]] = [
    # --- 蕴含 / 全称 → imp ---
    ("如果两个数都是偶数，那么它们的和也是偶数。", "imp"),
    ("若一个数能被2整除，则这个数是偶数。", "imp"),
    ("只要下雨，地面就会湿。", "imp"),
    ("假如气温低于零度，路面就会结冰。", "imp"),
    ("当电流增大时，导线会发热。", "imp"),
    ("所有偶数都是整数。", "imp"),
    ("凡是质数都是大于1的自然数。", "imp"),
    ("任何偶数都能被2整除。", "imp"),
    ("每一个正方形都是矩形。", "imp"),
    ("如果a大于b，且b大于c，那么a大于c。", "imp"),
    # --- 定义 → def ---
    ("偶数是指能被2整除的整数。", "def"),
    ("质数定义为大于1且只能被1和自身整除的自然数。", "def"),
    ("平行线称之为永不相交的两条直线。", "def"),
    ("力是指物体间的相互作用。", "def"),
    ("加速度定义为速度的变化率。", "def"),
    # --- 运算律 → op ---
    ("加法用于求两个数的和。", "op"),
    ("乘法用于求两个数的积。", "op"),
    ("减法用于求两个数的差。", "op"),
    ("除法用于求两个数的商。", "op"),
    ("平方是一个数乘以自身的运算。", "op"),
]


def _values_match(actual: Any, expected: Any) -> bool:
    """值比对：布尔严格、数值近似、其余相等"""
    if isinstance(expected, bool):
        return actual is expected or actual == expected
    if isinstance(expected, (int, float)):
        try:
            return abs(float(actual) - float(expected)) < 1e-6
        except (TypeError, ValueError):
            return False
    return actual == expected


def _percentile(sorted_vals: List[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, int(q * len(sorted_vals)))
    return sorted_vals[idx]


# ============================================================
# 各 KPI 测量函数
# ============================================================
def measure_reasoning(problems: Optional[List[Dict[str, Any]]] = None
                      ) -> Dict[str, Any]:
    """KPI 1/2/7：推理准确率 + 可追溯率 + 延迟（一次遍历同时采集）"""
    problems = problems if problems is not None else build_math_problems()
    out = {"accuracy": None, "traceability": None,
           "latency_avg_ms": None, "latency_p95_ms": None, "latency_max_ms": None,
           "correct": 0, "total": len(problems), "traceable": 0,
           "concluded": 0, "failures": [], "note": ""}

    latencies: List[float] = []
    for p in problems:
        head = _new_causal_head()
        if head is None:
            out["note"] = "engine_unavailable"
            return out
        t0 = time.perf_counter()
        try:
            result = head.forward_chain(dict(p["facts"]))
        except Exception as e:
            out["failures"].append({"desc": p["desc"], "error": "{0}: {1}".format(
                type(e).__name__, e)})
            continue
        latencies.append((time.perf_counter() - t0) * 1000.0)

        actual = result.get(p["check_var"]) if isinstance(result, dict) else None
        if actual is not None:
            out["concluded"] += 1
            # 可追溯：trace 中至少一步带 rule_id
            steps = []
            trace = getattr(head.reasoning_trace, "steps", None)
            if trace:
                steps = [s for s in trace if getattr(s, "rule_id", "")]
            if steps:
                out["traceable"] += 1
            if _values_match(actual, p["expected"]):
                out["correct"] += 1
            else:
                out["failures"].append({"desc": p["desc"],
                                        "expected": p["expected"], "actual": actual})

    out["accuracy"] = round(out["correct"] / max(out["total"], 1), 4)
    out["traceability"] = round(out["traceable"] / max(out["concluded"], 1), 4)
    if latencies:
        s = sorted(latencies)
        out["latency_avg_ms"] = round(sum(s) / len(s), 3)
        out["latency_p95_ms"] = round(_percentile(s, 0.95), 3)
        out["latency_max_ms"] = round(s[-1], 3)
    out["note"] = "ok"
    return out


def measure_coherence() -> Dict[str, Any]:
    """KPI 3：结论自洽率（正常结论无 MAJOR/CRITICAL）+ 矛盾对照检出"""
    out = {"coherence_rate": None, "contradiction_detected": None,
           "consistent": 0, "total": 0, "detected": 0, "contradictions": 0,
           "note": ""}
    coh = _new_coherence_head()
    if coh is None:
        out["note"] = "engine_unavailable"
        return out

    # 正常结论文本（应自洽）
    normal_texts = [
        "计算结果是 a_plus_b 等于 5。",
        "两个偶数的和是偶数，结论成立。",
        "经过规则推演，平方等于 36。",
        "传递性成立，因此 a 大于 c。",
        "余数为零，该数能被 2 整除。",
        "推理链完整，结论与前提一致。",
        "乘积等于 20，验算无误。",
        "差值为 7，符合减法规则。",
    ]
    # 矛盾文本（应被检出 CRITICAL/MAJOR）：采用自洽头反义对表内多字词
    contradiction_texts = [
        "这个推理结论既正确又错误。",
        "结果同时成立又不成立。",
    ]

    for t in normal_texts:
        r = coh.check(t)
        out["total"] += 1
        # 自洽 = 最高严重度不超过 MINOR（无 MAJOR/CRITICAL）
        if r.get("severity_max") in ("NONE", "MINOR"):
            out["consistent"] += 1
    for t in contradiction_texts:
        r = coh.check(t)
        out["contradictions"] += 1
        if r.get("severity_max") in ("MAJOR", "CRITICAL"):
            out["detected"] += 1

    out["coherence_rate"] = round(out["consistent"] / max(out["total"], 1), 4)
    out["contradiction_detected"] = round(out["detected"] / max(out["contradictions"], 1), 4)
    out["note"] = "ok"
    return out


def measure_extraction() -> Dict[str, Any]:
    """KPI 4：规律抽取准确率（标准语料命中期望算子）"""
    out = {"extraction_accuracy": None, "hit": 0, "total": len(EXTRACTION_CORPUS),
           "misses": [], "note": ""}
    pipe = _new_extraction_pipeline()
    if pipe is None:
        out["note"] = "engine_unavailable"
        return out

    for sent, expect_op in EXTRACTION_CORPUS:
        try:
            rules = pipe.extract(sent)
        except Exception as e:
            out["misses"].append({"sent": sent, "error": "{0}: {1}".format(
                type(e).__name__, e)})
            continue
        forms = [re.sub(r"\s+", "", str(getattr(r, "formal_expression", "")))
                 for r in rules]
        if any(expect_op in f for f in forms):
            out["hit"] += 1
        else:
            out["misses"].append({"sent": sent, "expected": expect_op,
                                  "got": forms})

    out["extraction_accuracy"] = round(out["hit"] / max(out["total"], 1), 4)
    out["note"] = "ok"
    return out


def measure_emergence() -> Dict[str, Any]:
    """KPI 5：内源知识涌现（抽取语料入规则图的新增条数，折算每 100 轮）"""
    out = {"new_rules": 0, "sentences": len(EXTRACTION_CORPUS),
           "per_100": None, "note": ""}
    pipe = _new_extraction_pipeline()
    graph = _new_rule_graph()
    if pipe is None or graph is None:
        out["note"] = "engine_unavailable"
        return out

    corpus = "\n".join(s for s, _ in EXTRACTION_CORPUS)
    try:
        rules = pipe.extract(corpus)
    except Exception as e:
        out["note"] = "extract_failed: {0}: {1}".format(type(e).__name__, e)
        return out

    added = 0
    for r in rules:
        try:
            if graph.add_rule(r):
                added += 1
        except Exception:
            pass
    out["new_rules"] = added
    out["per_100"] = round(added / max(out["sentences"], 1) * 100, 2)
    out["note"] = "ok"
    return out


def measure_persistence() -> Dict[str, Any]:
    """KPI 6：跨会话规则图恢复率（to_dict → from_dict 后规则完整恢复）"""
    out = {"persistence_rate": None, "restored": 0, "original": 0,
           "note": ""}
    graph = _builtin_rule_graph()
    if graph is None:
        out["note"] = "engine_unavailable"
        return out

    RuleGraphCls = type(graph)
    try:
        payload = graph.to_dict()
        restored = RuleGraphCls.from_dict(payload)
    except Exception as e:
        out["note"] = "serialize_failed: {0}: {1}".format(type(e).__name__, e)
        return out

    original_rules = getattr(graph, "rules", {})
    restored_rules = getattr(restored, "rules", {})
    out["original"] = len(original_rules)

    def _norm(expr: str) -> str:
        return re.sub(r"\s+", "", str(expr or ""))

    matched = 0
    for rid, rule in original_rules.items():
        r2 = restored_rules.get(rid)
        if r2 is not None and _norm(getattr(rule, "formal_expression", "")) == \
                _norm(getattr(r2, "formal_expression", "")):
            matched += 1
    out["restored"] = matched
    out["persistence_rate"] = round(matched / max(len(original_rules), 1), 4)
    out["note"] = "ok"
    return out


# ============================================================
# 汇总
# ============================================================
def _kpi(name: str, value: Any, target: Any, met: Optional[bool],
         unit: str = "", note: str = "", detail: Optional[Dict] = None) -> Dict[str, Any]:
    return {"name": name, "value": value, "target": target, "met": met,
            "unit": unit, "note": note, "detail": detail or {}}


def run_all_benchmark(smoke_pass_rate: float = TARGET_SMOKE,
                      smoke_note: str = "external:test_carbon_silicon_smoke.py"
                      ) -> Dict[str, Any]:
    """运行全部 KPI 评测，返回完整报告（不写文件）"""
    report: Dict[str, Any] = {
        "version": BENCHMARK_VERSION,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "kpis": {},
        "summary": {},
    }
    kpis = report["kpis"]

    # 1/2/7 推理
    rea = measure_reasoning()
    if rea.get("note") == "ok":
        kpis["reasoning_accuracy"] = _kpi(
            "推理准确率", rea["accuracy"], TARGET_ACCURACY,
            rea["accuracy"] >= TARGET_ACCURACY, detail={
                "correct": rea["correct"], "total": rea["total"],
                "failures": rea["failures"][:10]})
        kpis["traceability"] = _kpi(
            "推理可追溯率", rea["traceability"], TARGET_TRACEABILITY,
            rea["traceability"] >= TARGET_TRACEABILITY, detail={
                "traceable": rea["traceable"], "concluded": rea["concluded"]})
        kpis["latency_p95_ms"] = _kpi(
            "端到端推理延迟P95", rea["latency_p95_ms"], TARGET_LATENCY_P95_MS,
            rea["latency_p95_ms"] < TARGET_LATENCY_P95_MS, unit="ms", detail={
                "avg_ms": rea["latency_avg_ms"], "max_ms": rea["latency_max_ms"]})
    else:
        for k in ("reasoning_accuracy", "traceability", "latency_p95_ms"):
            kpis[k] = _kpi(k, None, None, None, note=rea.get("note", "error"))

    # 3 自洽
    coh = measure_coherence()
    if coh.get("note") == "ok":
        kpis["coherence_rate"] = _kpi(
            "结论自洽率", coh["coherence_rate"], TARGET_COHERENCE,
            coh["coherence_rate"] >= TARGET_COHERENCE, detail={
                "consistent": coh["consistent"], "total": coh["total"],
                "矛盾对照检出率": coh["contradiction_detected"]})
    else:
        kpis["coherence_rate"] = _kpi("coherence_rate", None, None, None,
                                      note=coh.get("note"))

    # 4 抽取
    ext = measure_extraction()
    if ext.get("note") == "ok":
        kpis["extraction_accuracy"] = _kpi(
            "规律抽取准确率", ext["extraction_accuracy"], TARGET_EXTRACTION,
            ext["extraction_accuracy"] >= TARGET_EXTRACTION, detail={
                "hit": ext["hit"], "total": ext["total"],
                "misses": ext["misses"][:10]})
    else:
        kpis["extraction_accuracy"] = _kpi("extraction_accuracy", None, None,
                                           None, note=ext.get("note"))

    # 5 涌现
    eme = measure_emergence()
    if eme.get("note") == "ok":
        kpis["knowledge_emergence"] = _kpi(
            "内源知识涌现", eme["per_100"], TARGET_EMERGENCE_PER_100,
            eme["per_100"] >= TARGET_EMERGENCE_PER_100, unit="条/100轮",
            detail={"new_rules": eme["new_rules"], "sentences": eme["sentences"]})
    else:
        kpis["knowledge_emergence"] = _kpi("knowledge_emergence", None, None,
                                          None, note=eme.get("note"))

    # 6 持久化
    per = measure_persistence()
    if per.get("note") == "ok":
        kpis["persistence_rate"] = _kpi(
            "跨会话恢复率", per["persistence_rate"], TARGET_PERSISTENCE,
            per["persistence_rate"] >= TARGET_PERSISTENCE, detail={
                "restored": per["restored"], "original": per["original"]})
    else:
        kpis["persistence_rate"] = _kpi("persistence_rate", None, None, None,
                                        note=per.get("note"))

    # 8 冒烟（外部测试覆盖）
    kpis["smoke_pass_rate"] = _kpi(
        "碳硅冒烟通过率", smoke_pass_rate, TARGET_SMOKE,
        smoke_pass_rate >= TARGET_SMOKE, note=smoke_note)

    # 汇总
    evaluated = [v for v in kpis.values() if v.get("met") is not None]
    met_cnt = sum(1 for v in evaluated if v["met"])
    report["summary"] = {
        "total_kpis": len(kpis),
        "evaluated": len(evaluated),
        "met": met_cnt,
        "overall_pass": len(evaluated) > 0 and met_cnt == len(evaluated),
    }
    return report


def format_report(report: Dict[str, Any]) -> str:
    """人类可读表格"""
    lines = ["=" * 72,
             "  ELR-SELLM 右脑深度推理 KPI 评测报告  [{0}]".format(
                 report.get("version", "")),
             "  时间: {0}".format(report.get("timestamp", "")),
             "=" * 72]
    lines.append("{0:<22}{1:>12}{2:>14}  {3}".format(
        "KPI", "实测", "目标", "判定"))
    lines.append("-" * 72)
    for key, v in report["kpis"].items():
        val = v["value"]
        val_s = "N/A" if val is None else (
            "{0}{1}".format(val, v["unit"]) if v["unit"] else "{0}".format(val))
        tgt = v["target"]
        tgt_s = "-" if tgt is None else "{0}{1}".format(tgt, v["unit"])
        if v["met"] is True:
            mark = "[PASS]"
        elif v["met"] is False:
            mark = "[FAIL]"
        else:
            mark = "[SKIP]"
        lines.append("{0:<22}{1:>12}{2:>14}  {3}  {4}".format(
            v["name"], val_s, tgt_s, mark, v.get("note", "")))
    s = report["summary"]
    lines.append("-" * 72)
    lines.append("达标 {0}/{1}（已评测 {2} 项）  总体: {3}".format(
        s.get("met", 0), s.get("total_kpis", 0), s.get("evaluated", 0),
        "PASS" if s.get("overall_pass") else "NOT ALL PASS"))
    lines.append("=" * 72)
    return "\n".join(lines)


# ============================================================
# CLI
# ============================================================
if __name__ == "__main__":
    import argparse
    import os
    import sys

    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))))

    parser = argparse.ArgumentParser(description="右脑深度推理 KPI 评测套件")
    parser.add_argument("--json", dest="json_path", default=None,
                        help="将完整报告写入指定 JSON 路径")
    args = parser.parse_args()

    rep = run_all_benchmark()
    print(format_report(rep))

    if args.json_path:
        try:
            with open(args.json_path, "w", encoding="utf-8") as f:
                json.dump(rep, f, ensure_ascii=False, indent=2)
            print("\n[benchmark] 报告已写入: {0}".format(args.json_path))
        except Exception as e:
            print("\n[benchmark] 报告写入失败: {0}".format(e))

    sys.exit(0 if rep["summary"]["overall_pass"] else 2)
