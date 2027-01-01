"""P3 COG-ELR 逻辑验证与碳硅互检（L0-L4）。

定位：只做逻辑体检与差异报告，**不自动修改 DAG，不自动合并结论，不判定事实真伪**。
- L0 公理基座：机械可判定的违规才拦截（防御式话术、无事实/推断的单结论链、
  无来源事实、置信度越界、边引用缺失节点）；跨场域投影差异自动标注“需人工确认”。
- L1 元认知：规则识别探伤/辩护/回避姿态；碳基步骤按事实/推断/观点/价值分层。
- L2 逻辑链：节点前置、悬空节点、结论支撑路径数（三角校验）、碳硅对齐率与差异。
- L3 自洽：矛盾、循环、置信度非增（配置开关）、场域一致性；创意场域豁免 L3。
- L4 可用性：可编译/可验证/可回溯 + 涌现元认知接纳度评分（权重/阈值为配置设计目标）。
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .. import cognitive_contract as cc
from ..cognitive_loop.chain_adapter import ensure_ple_import_path

ensure_ple_import_path()
from ple_hgrcop.types import ReasoningChain  # noqa: E402

_DEFENSIVE_MARKERS = (
    "虽然", "整体上是对的", "总体上是对的", "本质是对的", "问题不大",
    "瑕不掩瑜", "大差不差", "别太较真",
)
_EVASIVE_MARKERS = ("不重要", "换个话题", "先不说", "关注别的", "不谈这个")
_PROBING_MARKERS = ("漏洞", "破缺", "缺陷", "漏洞可能", "不足", "风险", "问题在")
_SUBJECTIVE_MARKERS = ("我觉得", "我认为", "个人感觉", "我感觉", "直觉上")
_ACTION_CUES = ("需要", "需", "应", "建议", "更新", "补充", "核验", "验证",
                "检查", "修正", "回滚", "增加", "删除", "调整", "对比", "改为")
_VERIFY_CUES = ("对比", "验证", "测量", "检测", "检查", "复核", "指标",
                "观测", "可观测", "可对比", "差异", "测试")
_NEG_CHARS = "不未无非没莫勿"
_CLAUSE_SPLIT = re.compile(r"[，,；;。！？!?\n]+")


# ---------------- L1 元认知 ----------------

@dataclass
class CarbonStep:
    index: int
    text: str
    layer: str          # fact / inference / opinion / value
    annotation: str


def analyze_stance(text: str) -> str:
    """规则识别认知姿态：探伤 / 辩护 / 回避 / 未识别（安全默认不抬举）。"""
    t = str(text or "")
    if any(m in t for m in _EVASIVE_MARKERS):
        return "回避"
    if any(m in t for m in _DEFENSIVE_MARKERS) and (
            "虽然" in t or any(m in t for m in ("整体上是对的", "总体上是对的",
                                                "本质是对的", "问题不大", "大差不差"))):
        return "辩护"
    if any(m in t for m in _PROBING_MARKERS):
        return "探伤"
    return "未识别"


def extract_carbon_steps(text: str) -> List[CarbonStep]:
    """规则抽取碳基推理步骤（启发式，不等于语义理解；未抽取部分显式标未明示依据）。"""
    steps: List[CarbonStep] = []
    for clause in _CLAUSE_SPLIT.split(str(text or "")):
        s = clause.strip()
        if len(s) < 3:
            continue
        if any(m in s for m in ("我觉得", "我认为", "个人感觉", "应该", "值得", "更好", "优先")):
            layer, note = "value" if any(m in s for m in ("应该", "值得", "更好", "优先")) else "opinion"
            annotation = "主观判断（需显式化价值排序）" if layer == "value" else "观点层（不可当事实）"
        elif any(m in s for m in ("所以", "因此", "推断", "说明", "意味着", "结论")):
            layer, note = "inference", "合理推断（需前提支撑）"
            annotation = note
        elif any(m in s for m in ("数据", "事实", "统计", "原文", "去年", "来源",
                                  "没考虑", "没有", "已", "是")):
            layer, annotation = "fact", "可核验（需来源）"
        else:
            layer, annotation = "inference", "未明示依据（按推断处理，待确认）"
        steps.append(CarbonStep(index=len(steps) + 1, text=s, layer=layer, annotation=annotation))
    return steps


def _extract_anchors(text: str) -> List[dict]:
    """从文本中启发式提取隐含锚点（仅列出显式线索，不臆测）。"""
    anchors: List[dict] = []
    for sent in re.split(r"[。！？!?\n]+", str(text or "")):
        s = sent.strip()
        if not s:
            continue
        if any(m in s for m in ("优先", "首先", "最重要", "首要", "必须")):
            anchors.append({"type": "价值层", "text": s[:80],
                            "note": "隐含价值排序，需显式化"})
        elif any(m in s for m in ("数据", "统计", "事实")):
            anchors.append({"type": "事实层", "text": s[:80], "note": "可交叉核验"})
        elif any(m in s for m in ("我觉得", "我认为", "应该")):
            anchors.append({"type": "观点层", "text": s[:80], "note": "个人判断，非事实"})
    return anchors


# ---------------- 工具函数 ----------------

def _bigrams(text: str) -> set:
    han = [c for c in str(text or "") if "\u4e00" <= c <= "\u9fff"]
    return {han[i] + han[i + 1] for i in range(len(han) - 1)}


def _sim(a: str, b: str) -> int:
    """字面二元组交集数（仅用于对齐与跳跃提示，不是语义相似度）。"""
    return len(_bigrams(a) & _bigrams(b))


def _strip_punct(s: str) -> str:
    return re.sub(r"[\s，,。；;：:！？!?、“”\"'（）()《》【】\-—…]", "", str(s or ""))


def _neg_count(s: str) -> int:
    return sum(s.count(t) for t in _NEG_CHARS) + s.count("并非")


def _neg_core(s: str) -> str:
    core = s.replace("并非", "")
    for ch in _NEG_CHARS:
        core = core.replace(ch, "")
    return core


def _find_contradictions(nodes: Dict[str, Any]) -> List[dict]:
    hits = []
    items = [(nid, _strip_punct(n.content)) for nid, n in nodes.items() if n.content]
    for i in range(len(items)):
        id_a, a = items[i]
        ca, na = _neg_core(a), _neg_count(a)
        if len(ca) < 2:
            continue
        for j in range(i + 1, len(items)):
            id_b, b = items[j]
            cb, nb = _neg_core(b), _neg_count(b)
            if ca == cb and ca == cb and len(cb) >= 2 and (na > 0) != (nb > 0):
                hits.append({"a": id_a, "b": id_b,
                             "message": f"疑似矛盾：{id_a} 与 {id_b} 同一断言一正一否"})
    return hits


def _find_cycle(chain: ReasoningChain) -> List[str]:
    adj: Dict[str, List[str]] = {}
    for src, dst in chain.edges:
        adj.setdefault(src, []).append(dst)
    color: Dict[str, int] = {}
    stack: List[str] = []
    found: List[str] = []

    def dfs(u: str) -> bool:
        color[u] = 1
        stack.append(u)
        for v in adj.get(u, []):
            if color.get(v, 0) == 1:
                idx = stack.index(v) if v in stack else 0
                found.extend(stack[idx:] + [v])
                return True
            if color.get(v, 0) == 0 and dfs(v):
                return True
        stack.pop()
        color[u] = 2
        return False

    for nid in chain.nodes:
        if color.get(nid, 0) == 0 and dfs(nid):
            break
    return found


def _count_root_paths(chain: ReasoningChain, target: str, cap: int = 20) -> int:
    rev: Dict[str, List[str]] = {}
    for src, dst in chain.edges:
        rev.setdefault(dst, []).append(src)
    memo: Dict[str, int] = {}

    def count(nid: str, seen: set) -> int:
        if nid in seen:
            return 0
        if nid in memo:
            return memo[nid]
        parents = [p for p in rev.get(nid, []) if p in chain.nodes]
        if not parents:
            memo[nid] = 1
            return 1
        total = 0
        seen2 = seen | {nid}
        for p in parents:
            total += count(p, seen2)
            if total >= cap:
                total = cap
                break
        memo[nid] = total
        return total

    return count(target, set())


# ---------------- L0 ----------------

def _l0_axioms(chain: ReasoningChain, sources: Optional[Dict[str, str]],
               carbon_text: str, field: str) -> dict:
    violations: List[dict] = []
    notes: List[str] = []
    all_text = carbon_text + "\n" + "\n".join(n.content for n in chain.nodes.values())
    conclusion = chain.nodes.get(chain.conclusion_id)
    trial_text = (conclusion.content if conclusion else "") + "\n" + carbon_text

    # 1) 真实 > 完美：防御式/回避式话术不伪装成"逻辑通过"
    if analyze_stance(trial_text) == "辩护":
        violations.append({"axiom": "真实>完美", "code": "defensive_stance",
                           "message": "出现辩护式话术（虽然…整体上是对的/问题不大），拒绝伪装均衡"})
    # 2) 对称为体，破缺为用：链必须定位事实或推断，不能只有孤立结论
    kinds = [n.node_type for n in chain.nodes.values()]
    if not chain.nodes:
        violations.append({"axiom": "对称破缺", "code": "empty_chain",
                           "message": "空推理链，无可验证破缺"})
    elif len(chain.nodes) == len([n for n in chain.nodes.values() if n.node_type == "conclusion"]) \
            and len(chain.nodes) >= 1:
        violations.append({"axiom": "对称破缺", "code": "conclusion_only",
                           "message": "只有结论节点，未定位事实/推断破缺点"})
    # 3) 映射同构/投影分化：跨场域类比自动不可判定 → 记录不拦截
    notes.append("映射同构/投影分化：跨场域类比的投影差异需人工确认，本层不自动判定")
    # 4) 逻辑链可审计：置信度合法、事实有来源（如提供 sources）、边不悬空
    for nid, n in chain.nodes.items():
        if not (0.0 <= float(n.confidence) <= 1.0):
            violations.append({"axiom": "逻辑链可审计", "code": f"bad_confidence:{nid}",
                               "message": f"节点 {nid} 置信度越界: {n.confidence}"})
        if not str(n.content or "").strip():
            violations.append({"axiom": "逻辑链可审计", "code": f"empty_node:{nid}",
                               "message": f"节点 {nid} 内容为空"})
        if n.node_type == "fact" and sources is not None and not str(sources.get(nid, "")).strip():
            violations.append({"axiom": "逻辑链可审计", "code": f"fact_no_source:{nid}",
                               "message": f"事实节点 {nid} 无来源，无法回溯"})
    for src, dst in chain.edges:
        if src not in chain.nodes or dst not in chain.nodes:
            violations.append({"axiom": "逻辑链可审计", "code": "dangling_edge",
                               "message": f"边引用不存在节点: {src}->{dst}"})
    return {"passed": len(violations) == 0, "violations": violations, "notes": notes}


# ---------------- L2 ----------------

def _l2_selfcheck(chain: ReasoningChain) -> dict:
    incoming: Dict[str, int] = {nid: 0 for nid in chain.nodes}
    for src, dst in chain.edges:
        if dst in incoming:
            incoming[dst] += 1
    nodes_without_premises = []
    for nid, n in chain.nodes.items():
        if n.node_type == "fact":
            continue
        if not n.premises and incoming.get(nid, 0) == 0:
            nodes_without_premises.append(nid)
    dangling = [nid for nid, n in chain.nodes.items()
                if n.node_type != "fact" and incoming.get(nid, 0) == 0]
    conclusion = chain.conclusion_id
    paths = _count_root_paths(chain, conclusion) if conclusion in chain.nodes else 0
    return {
        "node_count": len(chain.nodes),
        "edge_count": len(chain.edges),
        "facts": sum(1 for n in chain.nodes.values() if n.node_type == "fact"),
        "inferences": sum(1 for n in chain.nodes.values() if n.node_type == "inference"),
        "conclusion_present": conclusion in chain.nodes,
        "nodes_without_premises": nodes_without_premises,
        "dangling_nodes": dangling,
        "root_paths_to_conclusion": paths,
        "triangle_ok": paths >= 2,          # 结论至少两条独立路径支撑（设计目标）
    }


def _alignment(chain: ReasoningChain, carbon_text: str) -> dict:
    steps = extract_carbon_steps(carbon_text)
    if not steps:
        return {"rate": None, "matched": 0, "total": 0, "diffs": [],
                "arbitration_required": False,
                "note": "未提供碳基文本或规则未抽取到步骤"}
    chain_nodes = {nid: n for nid, n in chain.nodes.items()}
    matched_steps = 0
    matched_node_ids = set()
    diffs: List[dict] = []
    for step in steps:
        best_id, best_score = None, 0
        for nid, n in chain_nodes.items():
            sc = _sim(step.text, n.content)
            if sc > best_score:
                best_id, best_score = nid, sc
        matched = best_score >= 2
        if matched:
            matched_steps += 1
            matched_node_ids.add(best_id)
        else:
            if step.layer == "fact":
                diffs.append({"type": "carbon_missing", "layer": "fact",
                              "text": step.text,
                              "action": "前提不一致：核查事实来源，不自动补造"})
            elif step.layer == "inference":
                diffs.append({"type": "carbon_missing", "layer": "inference",
                              "text": step.text,
                              "action": "推理规则不一致：检查是否使用了不同场域适配器"})
            else:
                diffs.append({"type": "carbon_missing", "layer": step.layer,
                              "text": step.text, "action": "主观判断，仅记录不裁决"})
    for nid, n in chain_nodes.items():
        if nid in matched_node_ids:
            continue
        if n.node_type == "conclusion":
            diffs.append({"type": "silicon_extra", "layer": "conclusion",
                          "node_id": nid, "text": n.content,
                          "action": "结论不一致：标记待碳基仲裁，不自动合并"})
        elif n.node_type == "fact":
            diffs.append({"type": "silicon_extra", "layer": "fact",
                          "node_id": nid, "text": n.content[:80],
                          "action": "硅基额外事实步骤：碳基未提及，核查必要性与来源"})
        else:
            diffs.append({"type": "silicon_extra", "layer": "inference",
                          "node_id": nid, "text": n.content[:80],
                          "action": "硅基额外推理步骤：检查是否缺少碳基前提"})

    # 结论是否出现明确冲突（碳基有结论步骤但未对齐任何硅基结论节点）
    arbitration = any(d["type"] == "silicon_extra" and d["layer"] == "conclusion"
                      for d in diffs)
    return {
        "rate": round(matched_steps / len(steps), 4),
        "matched": matched_steps,
        "total": len(steps),
        "diffs": diffs,
        "arbitration_required": arbitration,
        "steps": [{"index": s.index, "text": s.text, "layer": s.layer,
                   "annotation": s.annotation} for s in steps],
    }


# ---------------- L3 ----------------

def _l3_consistency(chain: ReasoningChain, field: str) -> dict:
    if "创意" in field or "creative" in field.lower():
        return {"skipped": True, "reason": "创意场域按文档豁免 L3 自洽校验",
                "violations": [], "warnings": []}
    conf_th = cc.get_threshold("logic_check", "l3_confidence_non_increasing")
    violations: List[dict] = []
    warnings: List[dict] = []

    # 内部矛盾
    for hit in _find_contradictions(chain.nodes):
        violations.append({"code": "contradiction", **hit})
    # 循环依赖
    cycle = _find_cycle(chain)
    if cycle:
        violations.append({"code": "cycle", "message": "推理图存在循环依赖: " + " -> ".join(cycle)})
    # 置信度非增
    if conf_th:
        for nid, n in chain.nodes.items():
            if not n.premises:
                continue
            p_conf = [chain.nodes[p].confidence for p in n.premises if p in chain.nodes]
            if p_conf and n.confidence > min(p_conf) + 1e-9:
                violations.append({
                    "code": "confidence_inversion", "node_id": nid,
                    "message": f"节点 {nid} 置信度 {n.confidence:.2f} 高于前提最低 {min(p_conf):.2f}",
                })
    # 跳跃提示（字面重叠为 0，仅告警不硬判）
    for nid, n in chain.nodes.items():
        if not n.premises:
            continue
        prem_text = "".join(chain.nodes[p].content for p in n.premises if p in chain.nodes)
        if prem_text and _sim(n.content, prem_text) == 0:
            warnings.append({"code": "possible_jump", "node_id": nid,
                             "message": f"节点 {nid} 与前提字面二元组无重叠，疑似跳跃（待人工复核）"})
    # 场域一致性
    if "深度论证" in field or "deep" in field.lower() or field == "deep_analysis":
        conclusion = chain.nodes.get(chain.conclusion_id)
        if conclusion and any(m in conclusion.content for m in _SUBJECTIVE_MARKERS):
            violations.append({"code": "field_subjective",
                               "message": f"{field} 场域结论出现主观判断词，应以证据引用代替"})
    return {"skipped": False, "violations": violations, "warnings": warnings}


# ---------------- L4 ----------------

def _l4_usability(chain: ReasoningChain, sources: Optional[Dict[str, str]]) -> dict:
    conclusion = chain.nodes.get(chain.conclusion_id)
    c_text = conclusion.content if conclusion else ""
    all_text = c_text + "".join(n.content for n in chain.nodes.values())
    compilable = any(c in c_text for c in _ACTION_CUES)
    verifiable = any(c in all_text for c in _VERIFY_CUES)
    facts = [nid for nid, n in chain.nodes.items() if n.node_type == "fact"]
    if sources is None:
        traceable = False
        trace_note = "未提供来源映射，无法核对事实来源"
    else:
        missing = [nid for nid in facts if not str(sources.get(nid, "")).strip()]
        nonroot_missing_prem = [
            nid for nid, n in chain.nodes.items()
            if n.node_type != "fact" and not n.premises
        ]
        traceable = not missing and not nonroot_missing_prem
        trace_note = ("来源映射完整且前置齐全" if traceable
                      else f"缺来源事实: {missing}；无前置非事实节点: {nonroot_missing_prem}")
    checks = {"compilable": compilable, "verifiable": verifiable, "traceable": traceable}
    serviceable = all(checks.values())
    return {"checks": checks, "serviceable": serviceable,
            "usability_score": sum(1 for v in checks.values() if v) / 3.0,
            "traceability_note": trace_note}


def compute_acceptance(usability: float, frequency: float, consistency: float,
                       explainability: float) -> dict:
    """涌现元认知接纳度（公式权重为文档设计目标，阈值待校准）。"""
    th = cc.load_thresholds()["thresholds"]["logic_check"]
    w = th["meta_accept_weights"]["value"]
    score = (usability * w["usability"] + frequency * w["frequency"] +
             consistency * w["consistency"] + explainability * w["explainability"])
    solidify = float(th["meta_solidify_min"]["value"])
    manual = float(th["meta_manual_review_below"]["value"])
    if score >= solidify:
        label = "可固化（设计目标阈值，待校准）"
    elif score < manual:
        label = "需人工复核（设计目标阈值，待校准）"
    else:
        label = "观察中"
    return {
        "score": round(score, 4), "label": label,
        "inputs": {"usability": round(usability, 4), "frequency": round(frequency, 4),
                   "consistency": round(consistency, 4),
                   "explainability": round(explainability, 4)},
        "thresholds": {"solidify_min": solidify, "manual_review_below": manual,
                       "status": "design_target/待校准"},
    }


# ---------------- 主入口 ----------------

@dataclass
class LogicAuditReport:
    field: str
    l0: dict
    l1: dict = field(default_factory=dict)
    l2: dict = field(default_factory=dict)
    l3: dict = field(default_factory=dict)
    l4: dict = field(default_factory=dict)
    alignment: dict = field(default_factory=dict)
    acceptance: dict = field(default_factory=dict)
    arbitration_required: bool = False
    skipped_layers: List[str] = field(default_factory=list)
    generated_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "field": self.field, "generated_at": self.generated_at,
            "l0": self.l0, "l1": self.l1, "l2": self.l2, "l3": self.l3,
            "l4": self.l4, "alignment": self.alignment,
            "acceptance": self.acceptance,
            "arbitration_required": self.arbitration_required,
            "skipped_layers": self.skipped_layers,
        }


def verify_chain(chain: ReasoningChain, field: str = "deep_analysis",
                 sources: Optional[Dict[str, str]] = None,
                 carbon_text: str = "",
                 frequency_score: float = 0.0) -> LogicAuditReport:
    """对推理链执行 COG-ELR L0-L4 审计；只读，不修改 chain。

    frequency_score 需由试点/碳基采纳数据提供；未提供时默认 0 并在 acceptance 中可见，
    不伪造频次。
    """
    if not isinstance(chain, ReasoningChain):
        raise TypeError("verify_chain 需要 ple_hgrcop.types.ReasoningChain")
    l0 = _l0_axioms(chain, sources, carbon_text, field)
    report = LogicAuditReport(field=field, l0=l0)
    if not l0["passed"]:
        report.skipped_layers = ["L1", "L2", "L3", "L4"]
        report.l1 = report.l2 = report.l3 = report.l4 = {}
        report.alignment = {}
        report.acceptance = {}
        return report

    steps = extract_carbon_steps(carbon_text)
    conclusion = chain.nodes.get(chain.conclusion_id)
    l1 = {
        "carbon_stance": analyze_stance(carbon_text) if carbon_text else "未提供碳基文本",
        "silicon_stance": analyze_stance(conclusion.content if conclusion else ""),
        "anchors": _extract_anchors(carbon_text),
        "layer_counts": {
            "fact": sum(1 for s in steps if s.layer == "fact"),
            "inference": sum(1 for s in steps if s.layer == "inference"),
            "opinion": sum(1 for s in steps if s.layer == "opinion"),
            "value": sum(1 for s in steps if s.layer == "value"),
        },
        "note": "规则抽取，非模型语义理解；未抽取项不补造",
    }
    l2 = _l2_selfcheck(chain)
    l3 = _l3_consistency(chain, field)
    l4 = _l4_usability(chain, sources)
    align = _alignment(chain, carbon_text) if carbon_text else {
        "rate": None, "matched": 0, "total": 0, "diffs": [],
        "arbitration_required": False, "note": "未提供碳基文本",
    }
    consistency = 1.0 if (l3.get("skipped") or not l3.get("violations")) else \
        max(0.0, 1.0 - 0.25 * len(l3["violations"]))
    explainability = 1.0 if l4["checks"]["traceable"] else (
        0.5 if l4["usability_score"] > 0 and sources else 0.0)
    acceptance = compute_acceptance(
        usability=l4["usability_score"], frequency=float(frequency_score),
        consistency=consistency, explainability=explainability,
    )

    report.l1, report.l2, report.l3, report.l4 = l1, l2, l3, l4
    report.alignment = align
    report.acceptance = acceptance
    report.arbitration_required = bool(align.get("arbitration_required"))
    return report
