# -*- coding: utf-8 -*-
"""
ELR-SELLM Edge · 神经元涌现基座（Neuron Emergence Kernel）

定位：把 soil_elr_v01 的六层白箱土壤，实化为**单体用户版（Edge）的基础模块**，
并为「神经元涌现」提供最小可跑的神经元层：

    神经元(Neuron)  = 主 DAG 的活节点（概念/知识/观点）      —— 连接的载体
    突触(Synapse)   = 受锚点约束的边 + 可塑权重            —— 结构前提
    放电(Spike)     = 一次激活传播（能量沿突触衰减）        —— 信号载体
    可塑性          = 共激活 → LTP 增强；无共激活 → LTD 衰减
    细胞集群(Assembly) = 跨多轮反复共激活的神经元子集        —— 涌现的结构单位

纪律（与和清寂静一致）：
  · 结构写入全部走 soil_elr 的 MainDAG.apply_delta（INV-A/B/C 不被绕过）
  · 硅基只提议联想边，是否落图由确定性代码裁决（SelfEvolutionEngine）
  · 原始输入 root 永不被覆盖，所有神经元均可回溯到 root
  · 一切阈值标注【待试点校准】，不伪装为实测值

与 Transformer 的映射边界（诚实标注）：
  残差流主干、增量写入、反馈回传 → 成立；
  浮点非线性激活、参数规模阈值 → 无对应物，本层用「能量门限 + 共激活频次」作代理。
"""

from __future__ import annotations

import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

# ------------------------------------------------------------------ 依赖装载
def _load_soil():
    """优先按已安装包导入；否则从 elr_sellm/soil_elr_v01 注入路径。

    这是唯一一处做路径兼容的地方，避免把 30+ 个文件重复拷贝进 core。
    """
    try:
        import soil_elr  # type: ignore
        return soil_elr
    except ImportError:
        p = Path(__file__).resolve().parents[2] / "soil_elr_v01" / "soil_elr_v0.1"
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
        import soil_elr  # type: ignore
        return soil_elr


soil = _load_soil()

from soil_elr import (                                     # noqa: E402
    AuditLog, CognitiveAnchor, Delta, DeltaKind, EdgeSpec,
    EmergenceSurface, FactGate, MainDAG, NodeType, TopologyConstraints,
    CandidateDelta, SelfEvolutionEngine,
)

# ------------------------------------------------------------------ 可塑性常数（设计目标，待校准）
LTP_RATE = 0.35        # 共激活 → 突触增强幅度
LTD_RATE = 0.08        # 静默 → 突触衰减幅度
SPIKE_DECAY = 0.55     # 每跳能量衰减
SPIKE_GATE = 0.05      # 传导门限：低于此能量不传导（符号版「非线性门限」）
MIN_COACT_ENERGY = 0.5   # 共激活门限：只统计同轮被「同时高能刺激」的神经元（种子级）
ASSOC_THRESHOLD = 2    # 同对神经元共激活达到此次数 → 提议联想边
ASSEMBLY_MIN_COACT = 3 # 细胞集群的最低共激活强度
ASSEMBLY_MIN_SCENES = 2 # 细胞集群需跨的最少场景数

LEVEL_ORDER = {"latent": 0, "budding": 1, "emerged": 2, "crystallized": 3}


# ------------------------------------------------------------------ 神经元 / 突触 / 集群
@dataclass
class NeuronState:
    node_id: str
    activation_count: int = 0
    total_energy: float = 0.0
    potential: float = 0.0
    born_version: int = 1
    scenes: set = field(default_factory=set)
    assembly_id: str = ""


@dataclass
class Synapse:
    src: str
    dst: str
    weight: float = 0.5
    relation: str = "details"
    co_activations: int = 0
    last_potentiated: float = 0.0


@dataclass
class CellAssembly:
    """细胞集群：跨场景反复共激活的神经元子集 —— ELR 涌现的结构单位。"""
    assembly_id: str
    members: tuple
    strength: float
    scenes: set
    born_version: int = 1

    def summary(self) -> str:
        return (f"[{self.assembly_id}] 成员={len(self.members)} "
                f"强度={self.strength:.2f} 跨场景={len(self.scenes)}")


# ------------------------------------------------------------------ 基座内核
class NeuronEmergenceKernel:
    """单个场域内的神经元涌现基座（一个场域 = 一条残差主 DAG）。"""

    def __init__(self, root_content: str, anchor: CognitiveAnchor,
                 hub: "EmergenceHub" = None, knowledge_graph=None,
                 thresholds: dict = None):
        self.anchor = anchor
        self.hub = hub
        self.kg = knowledge_graph
        self.audit = AuditLog()
        self.gate = FactGate()

        # 神经元基座放宽单节点出度：root 是一级知识神经元的挂载点，
        # 知识图谱天然扇形，5 的限制会拦住正常学习（仍然是「受控」而非「自由图」）
        base = TopologyConstraints.for_field(anchor.field)
        self.constraints = TopologyConstraints(
            field=base.field, allow_analogy=base.allow_analogy,
            allow_opinion_as_evidence=base.allow_opinion_as_evidence,
            max_out_degree=max(base.max_out_degree, 48),
            require_evidence_for_supports=base.require_evidence_for_supports,
        )
        self.dag = MainDAG(root_content, anchor, self.audit, constraints=self.constraints)
        self.surface = EmergenceSurface(self.dag, self.audit, thresholds or {})
        self.evolver = SelfEvolutionEngine(self.dag, self.audit, constraints=self.constraints)

        self.neurons: dict[str, NeuronState] = {}
        self.synapses: dict[tuple, Synapse] = {}
        self._coact: Counter = Counter()          # (a,b) 规范化元组 → 共激活轮次
        self._coact_scenes: dict = {}             # (a,b) → 参与过的场景集合
        self._assoc_tried: set = set()
        self._scenes: set = set()
        self.emergent_associations: list = []     # 由共激活自动生成的联想边
        self.assemblies: dict[str, CellAssembly] = {}
        self.th = thresholds or {}

        self._neuron(self.dag.chain.root_id)

    # ---------------- 基础读接口
    @property
    def field(self) -> str:
        return self.anchor.field

    def _live_ids(self) -> set:
        return {n.node_id for n in self.dag.chain.nodes.values() if n.is_live}

    def has_live(self, node_id: str) -> bool:
        n = self.dag.chain.nodes.get(node_id)
        return bool(n and n.is_live)

    def _has_edge(self, src: str, dst: str) -> bool:
        return any(e.src == src and e.dst == dst for e in self.dag.chain.edges)

    def _neuron(self, node_id: str) -> NeuronState:
        st = self.neurons.get(node_id)
        if st is None:
            node = self.dag.chain.nodes.get(node_id)
            st = NeuronState(node_id=node_id,
                             born_version=getattr(node, "version_born", 1))
            self.neurons[node_id] = st
        return st

    def _synapse(self, src: str, dst: str) -> Synapse:
        syn = self.synapses.get((src, dst))
        if syn is None:
            e = next((e for e in self.dag.chain.edges
                      if e.src == src and e.dst == dst), None)
            syn = Synapse(src=src, dst=dst,
                          weight=getattr(e, "weight", 0.5) if e else 0.5,
                          relation=getattr(e, "relation", "details") if e else "details")
            self.synapses[(src, dst)] = syn
        return syn

    # ---------------- 结构写入（全部经 MainDAG 不变量校验）
    def add_neuron(self, node_id: str, content: str, node_type: str = "inference",
                   evidence: str = None, actor: str = "X54先生",
                   actor_kind: str = "carbon", intent: str = "propose_delta"):
        """把一个知识/观点编码为神经元（走 L0 事实闸门 + L2 残差追加）。"""
        if node_id in self.dag.chain.nodes:
            return False, f"神经元 {node_id} 已存在（残差纪律：不覆盖，请派生新版本）"
        ticket = self.gate.gate(content, intent=intent)
        if not ticket.allowed:
            return False, ticket.reason
        ev = evidence or ticket.tier
        delta = self.dag._mk_delta_add(node_id, content, node_type=node_type,
                                       evidence_bound=ev)
        v, errs = self.dag.apply_delta(delta, actor=actor, actor_kind=actor_kind)
        if errs:
            return False, "; ".join(errs)
        st = self._neuron(node_id)
        st.born_version = v
        self._kg_node(node_id, content, ticket.tier)
        return True, f"神经元 {node_id} 已写入（{ticket.admission_tag} v{v}）"

    def link(self, src: str, dst: str, relation: str = "details",
             weight: float = 0.5, evidence: str = "inference",
             actor: str = "硅基伙伴", actor_kind: str = "silicon"):
        """建立一条受锚点约束的突触（走 ADD_EDGE Δ）。"""
        if not (self.has_live(src) and self.has_live(dst)):
            return False, "突触端点不在活神经元集合内"
        if self._has_edge(src, dst):
            return False, "突触已存在（残差纪律：不重复追加）"
        delta = Delta(kind=DeltaKind.ADD_EDGE, node_id=dst, evidence_bound=evidence,
                      payload={"src": src, "dst": dst, "relation": relation})
        v, errs = self.dag.apply_delta(delta, actor=actor, actor_kind=actor_kind)
        if errs:
            return False, "; ".join(errs)
        self.synapses[(src, dst)] = Synapse(src, dst, weight=weight, relation=relation)
        self._kg_edge(src, dst, relation, weight)
        return True, f"突触 {src} --{relation}--> {dst} (w={weight:.2f}, v{v})"

    # ---------------- 放电：激活传播 + 可塑性
    def _neighbors(self, nid: str) -> dict:
        """双向邻接（神经元激活不区分方向），权重取突触可塑值。

        root 是「原始输入锚」，不是神经元：绝不参与放电传播。
        否则 root 会把所有一级子节点一次性激活，联想边会爆炸成噪声图
        —— 这正是「随机连接无法涌现有用功能」的符号版翻车现场。
        """
        live = self._live_ids()
        root = self.dag.chain.root_id
        out = {}
        for e in self.dag.chain.edges:
            if e.src == root or e.dst == root:
                continue
            if e.src == nid and e.dst in live:
                w = self._synapse(e.src, e.dst).weight
                out[e.dst] = max(out.get(e.dst, 0.0), w)
            elif e.dst == nid and e.src in live:
                w = self._synapse(e.dst, e.src).weight
                out[e.src] = max(out.get(e.src, 0.0), w)
        return out

    def spike(self, seeds, scene_id: str, energy: float = 1.0,
              decay: float = SPIKE_DECAY, max_hops: int = 2) -> dict:
        """一次放电：从种子神经元出发沿突触传播，并据此更新可塑性。"""
        live = self._live_ids()
        seeds = [s for s in seeds if s in live]
        if not seeds:
            return {}
        act: dict[str, float] = {}
        frontier: dict[str, float] = {}
        for s in seeds:
            act[s] = energy
            frontier[s] = energy
        for _ in range(max_hops):
            nxt: dict[str, float] = {}
            for nid, e in frontier.items():
                for nb, w in self._neighbors(nid).items():
                    v = e * w * decay
                    if v < SPIKE_GATE:      # 能量门限：弱信号不传导
                        continue
                    nxt[nb] = max(nxt.get(nb, 0.0), v)
            for nid, v in nxt.items():
                act[nid] = max(act.get(nid, 0.0), v)
            frontier = nxt
            if not frontier:
                break

        # 神经元状态更新
        for nid, a in act.items():
            st = self._neuron(nid)
            st.activation_count += 1
            st.total_energy += a
            st.potential = min(1.0, st.potential + a)
            st.scenes.add(scene_id)

        # 共激活统计 + Hebbian 可塑 + 联想边提议
        root = self.dag.chain.root_id
        strong = sorted([n for n, a in act.items()
                         if a >= MIN_COACT_ENERGY and n != root])
        for i, a in enumerate(strong):
            for b in strong[i + 1:]:
                key = (a, b) if a < b else (b, a)
                self._coact[key] += 1
                self._coact_scenes.setdefault(key, set()).add(scene_id)
                self._potentiate(a, b)
                self._potentiate(b, a)
                self._maybe_associate(key[0], key[1], scene_id)

        self._scenes.add(scene_id)
        self.audit.record(actor=self.anchor.identity, actor_kind="system",
                          action="spike", target=f"{len(act)} neurons",
                          meta={"scene": scene_id, "seed": seeds[:3],
                                "activated": len(act)})
        return act

    def _potentiate(self, a: str, b: str):
        syn = self.synapses.get((a, b))
        if syn is None:
            return
        syn.co_activations += 1
        syn.weight = min(1.0, syn.weight + LTP_RATE * (1.0 - syn.weight))
        syn.last_potentiated = time.time()

    def decay_synapses(self):
        """LTD：长期未参与共激活的突触衰减（对应「不用则弱」）。"""
        for (a, b), syn in self.synapses.items():
            if syn.co_activations == 0:
                syn.weight = max(0.05, syn.weight - LTD_RATE)

    def _maybe_associate(self, a: str, b: str, scene_id: str):
        """无结构边但反复共激活 → 硅基提议联想边，代码裁决后才落图。

        这是「对话碰撞中信息连接联想涌现」的核心机制：
        联想不是被写死的，而是由共激活频次自然长出来的。
        """
        key = (a, b)
        if key in self._assoc_tried:
            return
        root = self.dag.chain.root_id
        if a == root or b == root:
            return
        if self._has_edge(a, b) or self._has_edge(b, a):
            return
        cnt = self._coact[key]
        if cnt < self.th.get("assoc_threshold", ASSOC_THRESHOLD):
            return
        # 跨场景门槛：只在同一个场景里反复顺带激活，不足以长成联想边；
        # 必须是「换了一个场景还一起亮」，才配得上「关联」二字。
        if len(self._coact_scenes.get(key, ())) < self.th.get("assoc_min_scenes", 2):
            return
        rel = "analogy" if self.constraints.allow_analogy else "details"
        delta = Delta(kind=DeltaKind.ADD_EDGE, node_id=b, evidence_bound="inference",
                      payload={"src": a, "dst": b, "relation": rel})
        cand = CandidateDelta(
            delta=delta, proposer="硅基·联想引擎",
            rationale=f"神经元 {a} 与 {b} 在 {scene_id} 等场景共激活 {cnt} 次、"
                      f"且无结构边，建议建立 {rel} 关联",
            evidence=[scene_id], observed_gain=cnt / 10.0)
        self._assoc_tried.add(key)
        ok, _ = self.evolver.propose(cand)
        if not ok:
            return
        ok2, msg2, v = self.evolver.adjudicate(cand)
        if ok2:
            self.synapses[(a, b)] = Synapse(a, b, weight=0.5, relation=rel)
            self.emergent_associations.append(
                {"src": a, "dst": b, "relation": rel, "coact": cnt,
                 "scene": scene_id, "version": v, "reason": msg2})
            self.audit.record(actor="硅基·联想引擎", actor_kind="silicon",
                              action="emergent_association", target=f"{a}->{b}",
                              meta={"coact": cnt, "relation": rel})

    # ---------------- 细胞集群检测
    def scan_assemblies(self, min_coact: int = None,
                        min_scenes: int = None) -> list:
        """把反复共激活的神经元并成细胞集群（连通分量）。"""
        min_coact = min_coact or self.th.get("assembly_min_coact", ASSEMBLY_MIN_COACT)
        min_scenes = min_scenes or self.th.get("assembly_min_scenes", ASSEMBLY_MIN_SCENES)
        pairs = [(k, c) for k, c in self._coact.items() if c >= min_coact]

        parent = {}

        def find(x):
            parent.setdefault(x, x)
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(x, y):
            rx, ry = find(x), find(y)
            if rx != ry:
                parent[rx] = ry

        for (a, b), _ in pairs:
            union(a, b)

        comps: dict[str, list] = defaultdict(list)
        for nid in list(parent.keys()):
            comps[find(nid)].append(nid)

        out = []
        for members in comps.values():
            if len(members) < 2:
                continue
            scenes = set()
            for m in members:
                scenes |= self._neuron(m).scenes
            if len(scenes) < min_scenes:
                continue
            strength = sum(self._coact[(a, b)] for (a, b) in self._coact
                           if a in members and b in members) / max(1, len(members))
            aid = "A" + str(abs(hash(tuple(sorted(members)))) % 10000).zfill(4)
            asm = self.assemblies.get(aid)
            if asm is None:
                asm = CellAssembly(assembly_id=aid, members=tuple(sorted(members)),
                                   strength=strength, scenes=scenes,
                                   born_version=self.dag.chain.version)
                self.assemblies[aid] = asm
            else:
                asm.strength = strength
                asm.scenes |= scenes
            for m in members:
                self._neuron(m).assembly_id = aid
            out.append(asm)
        return out

    # ---------------- 涌现判定（土壤 L6 + 神经元层增强）
    def self_explain_coverage(self) -> float:
        """自解释覆盖率：参与 meta 边（对自己推理给出解释）的活神经元占比。

        同时计入 meta 边的起点（解释中枢）与终点（被解释者），
        口径 = 「本场域有多少神经元被系统自己解释过」。
        """
        live = [n.node_id for n in self.dag.chain.nodes.values()
                if n.is_live and not n.is_root]
        if not live:
            return 0.0
        meta = [e for e in self.dag.chain.edges if e.relation == "meta"]
        covered = {e.dst for e in meta} | {e.src for e in meta}
        return len(set(live) & covered) / len(live)

    def judge(self):
        """返回 EmergenceVerdict。土壤判定为下限，细胞集群可向上提升等级。"""
        base = self.surface.judge()
        asm = self.scan_assemblies()
        crystal = [a for a in asm if len(a.scenes) >= 2]

        level = base.level
        reason = base.reason
        emerged = base.emerged

        if asm and LEVEL_ORDER[level] < LEVEL_ORDER["emerged"]:
            level = "emerged"
            emerged = True
            reason = (f"检出 {len(asm)} 个细胞集群（跨≥2场景反复共激活）："
                      f"{asm[0].summary()}，结构自组织成立")
        if crystal and LEVEL_ORDER[level] < LEVEL_ORDER["crystallized"] and \
                self.self_explain_coverage() >= 0.8:
            level = "crystallized"
            emerged = True
            reason = (f"细胞集群跨场景固化 + 自解释覆盖 "
                      f"{self.self_explain_coverage():.0%}，已具备自主复用与自解释")

        base.level = level
        base.emerged = emerged
        base.reason = reason
        base.signals.self_explain_coverage = self.self_explain_coverage()
        base.signals.cross_domain_migrations = (
            self.hub.cross_domain_count() if self.hub else 0)
        base.signals.repeated_delta_patterns = max(
            base.signals.repeated_delta_patterns, len(asm))
        self.audit.record(actor="system", actor_kind="system",
                          action="emergence_judged", target=self.anchor.tag(),
                          meta={"level": level, "assemblies": len(asm),
                                "associations": len(self.emergent_associations)})
        return base

    def note_pattern(self, key: str):
        """登记一个跨场域可比较的模式（供 Hub 统计迁移）。"""
        if self.hub:
            self.hub.record_pattern(key, self.field)

    # ---------------- 知识图谱桥接（与 infra.KnowledgeGraph 对接）
    def _kg_node(self, node_id: str, content: str, tier: str):
        if not self.kg:
            return
        self.kg.add_node(node_id, content[:60],
                         {"tier": tier, "field": self.field,
                          "anchor": self.anchor.tag()})

    def _kg_edge(self, src: str, dst: str, relation: str, weight: float):
        if not self.kg:
            return
        self.kg.add_edge(src, dst, relation,
                         {"weight": weight, "field": self.field})

    # ---------------- 报告
    def report(self) -> str:
        v = self.judge()
        live = len(self._live_ids())
        asm = self.scan_assemblies()
        lines = [
            f"═══ 神经元涌现基座 [{self.anchor.tag()}] ═══",
            f"  活神经元={live}  突触={len(self.dag.chain.edges)}  "
            f"放电总次数={sum(s.activation_count for s in self.neurons.values())}",
            f"  细胞集群={len(asm)}  联想边(自动长成)={len(self.emergent_associations)}",
            "  " + v.summary().replace("\n", "\n  "),
        ]
        if self.emergent_associations:
            lines.append("  联想边明细：")
            for a in self.emergent_associations[-5:]:
                lines.append(f"    · {a['src']} --{a['relation']}--> {a['dst']} "
                             f"(共激活{a['coact']}次, v{a['version']})")
        return "\n".join(lines)


# ------------------------------------------------------------------ 跨场域 Hub
class EmergenceHub:
    """场域容器：一个场域一条主 DAG（因为边规则随场域切换），
    Hub 负责跨场域的模式迁移统计 —— 这是「跨域类比涌现」的判定口。"""

    def __init__(self, identity: str = "X54先生", knowledge_graph=None,
                 thresholds: dict = None):
        self.identity = identity
        self.kg = knowledge_graph
        self.th = thresholds or {}
        self.kernels: dict = {}
        self._pattern_fields: dict = defaultdict(set)

    def kernel(self, field: str, root_content: str,
               situation: str = "") -> NeuronEmergenceKernel:
        key = (field, situation)
        if key not in self.kernels:
            anchor = CognitiveAnchor(identity=self.identity, field=field,
                                     situation=situation)
            self.kernels[key] = NeuronEmergenceKernel(
                root_content, anchor, hub=self, knowledge_graph=self.kg,
                thresholds=self.th)
        return self.kernels[key]

    def record_pattern(self, key: str, field: str):
        self._pattern_fields[key].add(field)

    def cross_domain_count(self) -> int:
        """同一模式在 ≥2 个场域出现过 → 计 1 次跨域迁移（设计目标口径）。"""
        return sum(1 for fields in self._pattern_fields.values() if len(fields) >= 2)

    def migrated_patterns(self) -> list:
        return [k for k, f in self._pattern_fields.items() if len(f) >= 2]

    def judge_all(self) -> dict:
        return {f"{k[0]}#{k[1]}": v.judge() for k, v in self.kernels.items()}

    def global_report(self) -> str:
        lines = [f"╔══ EmergenceHub 全局报告（identity={self.identity}）══╗"]
        for k, kern in self.kernels.items():
            lines.append(kern.report())
        lines.append(f"║ 跨场域迁移模式数 = {self.cross_domain_count()}")
        for p in self.migrated_patterns():
            lines.append(f"║   · {p} → {sorted(self._pattern_fields[p])}")
        lines.append("╚" + "═" * 46 + "╝")
        return "\n".join(lines)
