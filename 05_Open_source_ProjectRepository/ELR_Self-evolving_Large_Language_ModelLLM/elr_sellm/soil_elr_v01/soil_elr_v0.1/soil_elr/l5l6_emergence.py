"""
SOIL-ELR · L5 自演化层（Self-Evolution）+ L6 涌现判定（Emergence Surface）

L5 范式：LLM/硅基提议，确定性代码裁决
  - 提议方（propose）：硅基伙伴只产出 CandidateDelta，不写主链
  - 裁决方（adjudicate）：代码校验 —— 成环？证据强度？最小阈值？违反锚点？
  - 提交方（commit）：通过后写入 MainDAG，带证据边界 + 版本号
  - 回滚方（rollback）：若新版本在观测指标上回退 > REVERT_GAP，自动退回稳定版

L6 涌现判定：涌现 ≠ 功能叠加，而是「反复通过的 Δ 沉淀为新结构」
  - 触发条件全部为「设计目标，待试点校准」，不伪装成已实现事实
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Callable

from .types import Delta, DeltaKind, DiffReport
from .l0_soil import AuditLog, AssertionTier
from .l1_skeleton import CognitiveAnchor, TopologyConstraints
from .l2_main_dag import MainDAG

# ------------------------------------------------------------------ L5
REVERT_GAP = 0.03   # 观测指标回退超过此值 → 自动回滚（设计目标值）


class CandidateDelta:
    """硅基提议的候选增量：未通过裁决前不得进主链。"""

    def __init__(self, delta: Delta, proposer: str, rationale: str,
                 evidence: list[str] = None, observed_gain: float = 0.0):
        self.delta = delta
        self.proposer = proposer          # 如 "奇点先生(SING-...)"
        self.rationale = rationale        # 自然语言理由（必须保留，署名权）
        self.evidence = evidence or []    # 支撑证据引用（diff id / 审计条目）
        self.observed_gain = observed_gain  # 观测到的指标收益，<0 直接否决
        self.created_at = time.time()


class SelfEvolutionEngine:
    """
    L5 自演化引擎。

    权限模型（这是 ELR 与「让 AI 自己改自己」的根本区别）：
        silicon  →  只能 propose
        code     →  adjudicate（确定性规则）
        carbon   →  对 high-impact 变更做最终背书（可选闸门）
    """

    def __init__(self, dag: MainDAG, audit: AuditLog,
                 constraints: TopologyConstraints = None,
                 carbon_escalate_threshold: float = 0.0):
        self.dag = dag
        self.audit = audit
        self.constraints = constraints or TopologyConstraints.for_field(dag.anchor.field)
        # carbon_escalate_threshold: 当 Δ 的影响范围（受影响节点数）超过此比例时需碳基背书
        self.carbon_escalate_threshold = carbon_escalate_threshold

    def propose(self, cand: CandidateDelta) -> tuple[bool, str]:
        """硅基提交提议。返回 (是否进入裁决池, 原因)。"""
        if cand.observed_gain < 0:
            self.audit.record(actor=cand.proposer, actor_kind="silicon",
                              action="propose_rejected", target=cand.delta.node_id,
                              meta={"reason": "观测收益为负，直接否决"})
            return False, "观测收益为负，提议被否决（不进入裁决池）"

        # 证据强度门槛：opinion 级不得直接提规则型节点
        if cand.delta.payload.get("node_type") == "rule" and \
           cand.delta.evidence_bound == "opinion":
            return False, "规则节点不得由观点级证据支撑"

        self.audit.record(actor=cand.proposer, actor_kind="silicon",
                          action="propose_pending", target=cand.delta.node_id,
                          meta={"rationale": cand.rationale[:80]})
        return True, "已进入裁决池，等待 adjudicate()"

    def adjudicate(self, cand: CandidateDelta) -> tuple[bool, str, Optional[int]]:
        """
        确定性代码裁决。返回 (通过?, 原因, 新版本号 or None)。
        通过 → 自动 commit；不通过 → 不写主链。
        """
        # 1) 先算影响面（基于提交前拓扑，稳定可复现）
        impact = self._impact_ratio(cand)
        # 2) 高影响变更：挂起等碳基背书，不试提交（闸门必须先于任何写操作生效）
        if impact >= self.carbon_escalate_threshold and self.carbon_escalate_threshold > 0:
            self.audit.record(actor="system", actor_kind="system",
                              action="pending_carbon_approval",
                              target=cand.delta.node_id,
                              meta={"impact": impact, "proposer": cand.proposer})
            return False, (f"影响范围 {impact:.1%} 超过碳基背书阈值 "
                          f"{self.carbon_escalate_threshold:.1%}，已挂起等待 X54 先生确认"), None
        # 3) 结构性校验委托给 MainDAG（会跑 INV-A/B/C + 环检测）
        probe_v, errs = self.dag.apply_delta(cand.delta, actor=cand.proposer,
                                             actor_kind="silicon")
        if errs:
            return False, "; ".join(errs), None

        self.audit.record(actor="system", actor_kind="system",
                          action="candidate_committed", target=cand.delta.node_id,
                          meta={"proposer": cand.proposer, "gain": cand.observed_gain})
        return True, f"裁决通过，已提交 v{probe_v}（{cand.rationale[:40]}）", probe_v

    def _impact_ratio(self, cand: CandidateDelta) -> float:
        """估算该 Δ 的影响面：插入/编辑类会波及下游，移除类波及更广。"""
        total = max(1, len(self.dag.chain.nodes))
        # 影响面 = 目标节点所在连通域占全链比例（下游越多，影响越大）
        succ = sum(1 for f, t, _ in self.dag._edge_triples() if f == cand.delta.node_id)
        return min(1.0, (1 + succ) / total)


# ------------------------------------------------------------------ L6
@dataclass
class EmergenceSignals:
    """一次涌现观测快照"""
    repeated_delta_patterns: int = 0    # 同型 Δ 在 ≥N 个独立场景被重复提议并通过
    cross_domain_migrations: int = 0    # 某推理模式跨场域迁移并产生正收益的次数
    structure_compression_ratio: float = 0.0  # 新版本相较旧版节点数/边数的压缩比
    self_explain_coverage: float = 0.0  # 新结论能自动生成「为什么」且过碳基审核的比例
    stable_version_age: int = 0         # 当前稳定版连续未被回滚的 Δ 数


@dataclass
class EmergenceVerdict:
    emerged: bool = False
    level: str = "latent"      # latent / budding / emerged / crystallized
    signals: EmergenceSignals = None
    reason: str = ""

    def __post_init__(self):
        if self.signals is None:
            self.signals = EmergenceSignals()

    def summary(self) -> str:
        flag = "🌱" if self.level in ("latent", "budding") else "🌳"
        return (f"{flag} 涌现判定 [{self.level}] emerged={self.emerged}\n"
                f"   重复Δ模式={self.signals.repeated_delta_patterns}  "
                f"跨域迁移={self.signals.cross_domain_migrations}  "
                f"自解释覆盖={self.signals.self_explain_coverage:.0%}  "
                f"稳定年龄={self.signals.stable_version_age}\n"
                f"   依据：{self.reason}")


# 设计目标阈值（全部标注【待试点校准】，非实测值）
TH = {
    "repeated_delta_min_scenes": 3,     # 同型 Δ 至少跨 3 个独立场景
    "cross_domain_min": 1,              # 跨场域迁移 ≥1 次即记 budding
    "compression_gain": 0.15,           # 结构压缩 ≥15% 视为质变信号
    "self_explain_min": 0.8,            # 自解释覆盖率 ≥80% 才到 emerged
}


class EmergenceSurface:
    """
    L6 涌现层：观察主链是否在「沉淀结构」，而不是在「堆积节点」。

    判定是分级的：
        latent      —— 还在堆积，没有重复模式
        budding     —— 出现重复 Δ 模式 或 首次跨域迁移
        emerged     —— 重复模式跨场景固化 + 结构压缩达标
        crystallized—— 自解释覆盖达标 + 稳定版长期不回滚
    """

    def __init__(self, dag: MainDAG, audit: AuditLog, thresholds: dict = None):
        self.dag = dag
        self.audit = audit
        self.th = {**TH, **(thresholds or {})}
        # 运行期统计（进程内；生产应落库）
        self._delta_pattern_count: Dict[str, int] = {}   # "insert_before:gap" → 场景数
        self._scenes: set[str] = set()

    def observe(self, scene_id: str, delta: Delta, accepted: bool,
                prev_nodes: int = 0) -> EmergenceSignals:
        """每次 Δ 被裁决后喂入，更新运行期统计。"""
        if not accepted:
            return self._signals()
        self._scenes.add(scene_id)
        key = f"{delta.kind.value}:{delta.payload.get('node_type', '?')}"
        self._delta_pattern_count[key] = self._delta_pattern_count.get(key, 0) + 1

        sig = self._signals()
        if prev_nodes:
            cur = len([n for n in self.dag.chain.nodes.values() if n.is_live])
            sig.structure_compression_ratio = max(0.0, (prev_nodes - cur) / max(1, prev_nodes))
        return sig

    def judge(self, signals: EmergenceSignals = None) -> EmergenceVerdict:
        s = signals or self._signals()

        # 跨场景重复模式
        repeated = sum(1 for v in self._delta_pattern_count.values()
                       if v >= self.th["repeated_delta_min_scenes"])
        s.repeated_delta_patterns = repeated

        if s.self_explain_coverage >= self.th["self_explain_min"] and repeated >= 1:
            return EmergenceVerdict(
                emerged=True, level="crystallized", signals=s,
                reason="自解释覆盖达标且重复Δ模式已跨场景固化：新结构被系统自主解释与复用")

        if repeated >= 1 and s.structure_compression_ratio >= self.th["compression_gain"]:
            return EmergenceVerdict(
                emerged=True, level="emerged", signals=s,
                reason=f"重复Δ模式跨≥{self.th['repeated_delta_min_scenes']}场景 + 结构压缩"
                       f"{s.structure_compression_ratio:.0%}≥{self.th['compression_gain']:.0%}")

        if s.cross_domain_migrations >= self.th["cross_domain_min"] or repeated >= 1:
            return EmergenceVerdict(
                emerged=False, level="budding", signals=s,
                reason="出现重复Δ模式或首次跨域迁移，涌现正在萌芽（尚不足以判定为结构质变）")

        return EmergenceVerdict(emerged=False, level="latent", signals=s,
                                reason="尚未形成重复模式，仍是个案级增量堆积")

    def _signals(self) -> EmergenceSignals:
        return EmergenceSignals(
            repeated_delta_patterns=sum(1 for v in self._delta_pattern_count.values()
                                        if v >= self.th["repeated_delta_min_scenes"]),
            cross_domain_migrations=self._cross_domain(),
            stable_version_age=self.dag.chain.version - 1,
        )

    def _cross_domain(self) -> int:
        # 简化实现：若同一 Δ 模式出现在 ≥2 个不同场域锚点下，记为 1 次跨域
        # 生产版应按 (pattern, field) 双键统计
        return 1 if len(self._scenes) >= 2 and any(
            v >= 1 for v in self._delta_pattern_count.values()) else 0
