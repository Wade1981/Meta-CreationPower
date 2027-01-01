# -*- coding: utf-8 -*-
"""
ELR-SELLM Edge · 神经元涌现三场景端到端演示

    python -m elr_sellm.core.emergence.runner

演示目标（可复现、可审计，不宣称「涌现已发生」以外的任何结论）：
  1. 学习新知识 → 知识神经元自组织成细胞集群（emerged）
  2. 碳硅对话碰撞 → 共激活自动长出联想边（budding→merged）
  3. 自解释反思 → 覆盖率达标，抬升到 crystallized
  4. 跨场域迁移 → Hub 记录模式迁移
"""

from __future__ import annotations

import sys

from .neuron_kernel import EmergenceHub
from .scenes import (CrossDomainScene, DialogueCollisionScene, LearningScene,
                     ReflectionScene)


def _bootstrap_learning(hub) -> LearningScene:
    scene = LearningScene(hub, "神经元涌现·残差流知识")
    k = scene.kernel
    k.add_neuron("C:residual",
                 "残差流：原始输入永不被覆盖，每层只追加增量",
                 node_type="fact", actor="X54先生")
    k.add_neuron("C:emergence",
                 "涌现：反复通过的增量沉淀为新结构，而非功能叠加",
                 node_type="fact", actor="X54先生")
    k.link("C:residual", "C:emergence", "supports", evidence="inference")
    return scene


LEARNING_ITEMS = [
    {"id": "K1", "content": "残差连接让梯度无损耗回传，超深网络才可稳定堆叠",
     "related": ["C:residual"], "core": ["C:residual", "C:emergence"], "tag": "residual"},
    {"id": "K2", "content": "注意力头会专业化，形成语义分工的表征结构",
     "related": ["C:emergence"], "core": ["C:residual", "C:emergence"], "tag": "representation"},
    {"id": "K3", "content": "深层语义聚类是可观测的表征分化信号",
     "related": ["K2"], "core": ["C:residual", "C:emergence"], "tag": "representation"},
    {"id": "K4", "content": "符号推理链用版本化节点实现残差式不覆盖",
     "related": ["C:residual"], "core": ["C:residual", "C:emergence"], "tag": "residual"},
    {"id": "K5", "content": "碳基反馈被编码成多标签信号后可做局部修正",
     "related": ["C:emergence"], "core": ["C:residual", "C:emergence"], "tag": "feedback"},
    {"id": "K6", "content": "只有反复出现的增量模式才值得固化为规则",
     "related": ["C:emergence"], "core": ["C:residual", "C:emergence"], "tag": "feedback"},
]

COLLISIONS = [
    ("我认为涌现一旦发生，就该有可复现的结构证据", "同意：证据可以落成可审计的图结构"),
    ("感觉很多所谓涌现只是参数堆出来的假象", "这是有力的怀疑：我在共激活统计里验证给你看"),
    ("如果证据只在单个场景成立，那不算涌现", "所以我把判定阈值设成跨场景重复才算"),
    ("美学上我不喜欢这种冷冰冰的结构", "记下你的审美偏好：它是观点层，不进事实位"),
    ("但结构清楚了我反而更容易接受", "那我们把结构可视化，让你先看见再判断"),
    ("共识是：涌现要能被解释，也要能被复用", "已落为自解释与跨域迁移两条判定"),
]


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    hub = EmergenceHub("X54先生")
    print("═" * 66)
    print("场景一：学习新知识后涌现")
    print("═" * 66)
    learn = _bootstrap_learning(hub)
    for item in LEARNING_ITEMS:
        r = learn.ingest(item)
        print(f"  · {item['id']} → {r.verdict.level:12s} "
              f"（本轮激活 {len(r.activation)} 个神经元）")
    print(learn.kernel.report())

    print()
    print("═" * 66)
    print("场景二：碳硅对话碰撞 → 信息连接联想涌现")
    print("═" * 66)
    talk = DialogueCollisionScene(hub)
    for i, (c, s) in enumerate(COLLISIONS, 1):
        r = talk.collide(i, "涌现能否被验证", c, s)
        print(f"  · 第{i}轮 → {r.verdict.level:12s} "
              f"｜自动联想边 {len(talk.kernel.emergent_associations)} 条")
    print(talk.kernel.report())

    print()
    print("═" * 66)
    print("场景三：自解释反思 → crystallized")
    print("═" * 66)
    reflect = ReflectionScene(hub)
    for name, kern in (("学习场域", learn.kernel), ("碰撞场域", talk.kernel)):
        out = reflect.explain_all(kern, scene_id=f"reflect:{name}")
        print(f"  · {name}：解释 {len(out['explained'])} 个神经元，"
              f"覆盖率 {out['coverage']:.0%} → {out['verdict'].level}")

    print()
    print("═" * 66)
    print("场景四：跨场域迁移")
    print("═" * 66)
    migrate = CrossDomainScene(hub)
    out = migrate.migrate(
        {"id": "K4", "content": "版本化节点实现残差式不覆盖",
         "core": ["C:residual"], "tag": "residual"},
        from_field="deep_analysis", to_field="creative")
    print(f"  · 跨域迁移模式数 = {out['cross_domain']}  迁移模式 = {out['migrated']}")

    print()
    print(hub.global_report())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
