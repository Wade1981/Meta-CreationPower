# -*- coding: utf-8 -*-
"""
ELR-SELLM Edge · 神经元涌现模块（基础模块）

用法：
    from elr_sellm.core.emergence import EmergenceHub, LearningScene

设计说明：
  neuron_kernel.py —— 神经元涌现基座（Neuron = 节点 / Synapse = 边 / Spike = Δ）
  scenes.py        —— 场景适配器（学习 / 碳硅对话碰撞 / 反思 / 跨域迁移）
  runner.py        —— 三场景端到端演示（python -m elr_sellm.core.emergence.runner）
"""

from .neuron_kernel import (
    CellAssembly, EmergenceHub, NeuronEmergenceKernel, NeuronState, Synapse,
)
from .scenes import (
    CrossDomainScene, DialogueCollisionScene, LearningScene, ReflectionScene,
    SceneResult,
)

__all__ = [
    "NeuronEmergenceKernel", "EmergenceHub", "NeuronState", "Synapse", "CellAssembly",
    "LearningScene", "DialogueCollisionScene", "ReflectionScene", "CrossDomainScene",
    "SceneResult",
]
