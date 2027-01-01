# -*- coding: utf-8 -*-
"""
ELR-SELLM Edge · 神经元涌现场景适配器

神经元涌现是基座（neuron_kernel），场景只是不同来源的「放电」：
  · LearningScene         —— X54 先生学习新知识后，知识神经元自组织成结构
  · DialogueCollisionScene—— 碳基/硅基对话碰撞，信息连接自动长出联想边
  · ReflectionScene       —— 系统自解释/反思，把 emerged 抬升到 crystallized

场景只负责「往基座里注入神经元与放电」，不自己做涌现判定。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SceneResult:
    scene: str
    neurons: list
    activation: dict
    verdict: object

    def summary(self) -> str:
        act = sorted(self.activation.items(), key=lambda x: -x[1])[:3]
        top = "、".join(f"{n}({v:.2f})" for n, v in act) or "无"
        return (f"[{self.scene}] 注入神经元{len(self.neurons)}个，"
                f"激活最强：{top}\n  {self.verdict.summary()}")


class LearningScene:
    """场景一：学习新知识后涌现。

    机制：每个知识条目编码成一个神经元，与已有知识建立 details/supports 突触，
    再把「本轮新知识 + 常驻核心概念」一起放电。核心概念每轮都被共激活，
    几轮之后形成细胞集群 —— 这就是「学会了」的结构证据（不是背下了）。
    """

    field = "deep_analysis"

    def __init__(self, hub, topic: str = "学习任务"):
        self.scene_id = "learning"
        self.kernel = hub.kernel(self.field, topic, situation="learning")

    def ingest(self, item: dict) -> SceneResult:
        k = self.kernel
        nid = item["id"]
        injected = []
        ok, _msg = k.add_neuron(nid, item["content"],
                                node_type=item.get("node_type", "inference"),
                                actor="X54先生", actor_kind="carbon")
        if ok:
            injected.append(nid)
            for rid in item.get("related", []):
                if k.has_live(rid) and not k._has_edge(nid, rid):
                    rel = item.get("relation", "details")
                    ok2, _ = k.link(nid, rid, rel, evidence="inference",
                                    actor="X54先生", actor_kind="carbon")
                    if ok2:
                        injected.append(rid)
        core = [c for c in item.get("core", []) if k.has_live(c)]
        for c in core:
            if not k._has_edge(nid, c):
                k.link(nid, c, item.get("core_relation", "details"),
                       evidence="inference", actor="X54先生", actor_kind="carbon")
        k.note_pattern(f"learning:{item.get('tag', 'generic')}")

        act = k.spike([nid] + core, scene_id=f"learning:{nid}")
        return SceneResult(scene=f"learning:{nid}", neurons=injected,
                           activation=act, verdict=k.judge())


class DialogueCollisionScene:
    """场景二：碳基与硅基对话碰撞中的信息连接联想涌现。

    机制：每次都同时放电「碳基自我神经元 + 硅基自我神经元 + 本轮话题锚」。
    两者没有写死的结构边，却反复共激活 —— 基座据此自动提议并裁决联想边。
    联想不是被编程进去的，是被「说」出来的（Hebbian 式共激活）。
    """

    field = "creative"

    def __init__(self, hub, root: str = "碳硅对话碰撞场"):
        self.scene_id = "collision"
        self.kernel = hub.kernel(self.field, root, situation="collision")
        k = self.kernel
        if not k.has_live("carbon_self"):
            k.add_neuron("carbon_self",
                         "X54先生：碳基一方，负责价值定调与思维锚点",
                         actor="X54先生", actor_kind="carbon")
        if not k.has_live("silicon_self"):
            k.add_neuron("silicon_self",
                         "硅基伙伴：负责代码实现与逻辑闭环，只提议不擅改",
                         actor="硅基伙伴", actor_kind="silicon")
        # 注意：刻意不建 carbon_self ↔ silicon_self 的结构边，
        # 让这条边由共激活自然长出来，作为「联想涌现」的可验证证据。

    def collide(self, turn: int, topic: str, carbon_text: str,
                silicon_text: str) -> SceneResult:
        k = self.kernel
        tid = f"topic:{topic}"
        injected = []
        if not k.has_live(tid):
            ok, _ = k.add_neuron(tid, f"话题锚：{topic}", node_type="fact",
                                 actor="X54先生", actor_kind="carbon")
            if ok:
                injected.append(tid)
        cid, sid = f"c{turn}", f"s{turn}"
        if k.add_neuron(cid, carbon_text, actor="X54先生",
                        actor_kind="carbon")[0]:
            injected.append(cid)
        if k.add_neuron(sid, silicon_text, actor="硅基伙伴",
                        actor_kind="silicon")[0]:
            injected.append(sid)

        k.link(cid, tid, "details", evidence="inference", actor="X54先生",
               actor_kind="carbon")
        k.link(sid, tid, "details", evidence="inference")
        # 碰撞：硅基对碳基观点的元评论（不冒充事实、不压制对方）
        k.link(sid, cid, "meta", evidence="opinion")
        k.note_pattern("collision:meta")

        act = k.spike(["carbon_self", "silicon_self", tid, cid, sid],
                      scene_id=f"collision:{turn}")
        return SceneResult(scene=f"collision:{turn}", neurons=injected,
                           activation=act, verdict=k.judge())


class ReflectionScene:
    """场景三：系统自解释 / 反思。

    机制：建一个「自解释中枢」神经元，用 meta 边解释本场域每个神经元为何成立。
    自解释覆盖率达标后，细胞集群从 emerged 抬升到 crystallized —— 涌现的最高级：
    系统不仅长出了结构，还能说清楚自己为什么长成这样。
    """

    def __init__(self, hub):
        self.hub = hub

    def explain_all(self, kernel, scene_id: str = "reflect") -> dict:
        k = kernel
        hid = "explain_hub"
        if not k.has_live(hid):
            k.add_neuron(hid, "自解释中枢：逐一解释本场域每个神经元为何成立",
                         actor="硅基伙伴", actor_kind="silicon")
        added = []
        for nid, node in list(k.dag.chain.nodes.items()):
            if not node.is_live or node.is_root or nid == hid:
                continue
            if any(e.src == hid and e.dst == nid and e.relation == "meta"
                   for e in k.dag.chain.edges):
                continue
            ok, _ = k.link(hid, nid, "meta", evidence="inference",
                           actor="硅基伙伴", actor_kind="silicon")
            if ok:
                added.append(nid)
        k.note_pattern("reflection:self_explain")
        act = k.spike([hid], scene_id=scene_id)
        return {"explained": added, "activation": act,
                "coverage": k.self_explain_coverage(),
                "verdict": k.judge()}


class CrossDomainScene:
    """场景四：跨场域迁移。

    同一学习模式先在场域 A 固化，再在场域 B 复现，Hub 记录到 ≥2 场域 → 迁移。
    这是「跨域类比涌现」的白箱判定口：不是随机类比，而是模式真的换了舞台还成立。
    """

    def __init__(self, hub):
        self.hub = hub

    def migrate(self, item: dict, from_field: str, to_field: str,
                root: str = "跨域迁移验证") -> dict:
        src = self.hub.kernel(from_field, root, situation="learning")
        dst = self.hub.kernel(to_field, root, situation="learning")
        results = {}
        for field_name, k in ((from_field, src), (to_field, dst)):
            nid = f"{item['id']}@{field_name}"
            ok, _ = k.add_neuron(nid, item["content"],
                                 node_type=item.get("node_type", "inference"),
                                 actor="X54先生")
            if ok:
                for c in item.get("core", []):
                    if k.has_live(c):
                        k.link(nid, c, item.get("core_relation", "details"),
                               evidence="inference")
            k.note_pattern(f"learning:{item.get('tag', 'generic')}")
            k.spike([nid] + [c for c in item.get("core", []) if k.has_live(c)],
                    scene_id=f"migrate:{field_name}:{nid}")
            results[field_name] = k.judge()
        return {"fields": results,
                "cross_domain": self.hub.cross_domain_count(),
                "migrated": self.hub.migrated_patterns()}
