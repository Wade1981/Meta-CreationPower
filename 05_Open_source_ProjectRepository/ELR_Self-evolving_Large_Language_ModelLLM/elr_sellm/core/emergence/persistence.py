"""P2 涌现内核持久化：EmergenceHub / NeuronEmergenceKernel 状态跨进程落盘与恢复。

保存内容包括每个场域内核的主 DAG、审计、涌现观察统计、神经元/突触/共激活/
细胞集群/联想边；恢复时每个内核的 DAG 都重过 soil_store 的 INV-A/B/C 校验。
"""

from __future__ import annotations

import json
import os
import time
from collections import defaultdict

from .. import cognitive_contract as cc
from ..cognitive_loop.soil_store import (
    SoilPersistenceError, _atomic_write_json, export_state, import_state,
)
from .neuron_kernel import (
    CellAssembly, EmergenceHub, NeuronEmergenceKernel, NeuronState,
    SelfEvolutionEngine, Synapse,
)

HUB_STATE_FILE = "hub_state.json"


def _kernel_to_dict(k: NeuronEmergenceKernel) -> dict:
    return {
        "state": export_state(k.dag, k.surface, k.audit),
        "neurons": {
            nid: {
                "activation_count": st.activation_count,
                "total_energy": st.total_energy,
                "potential": st.potential,
                "born_version": st.born_version,
                "scenes": sorted(st.scenes),
                "assembly_id": st.assembly_id,
            }
            for nid, st in k.neurons.items()
        },
        "synapses": [
            {"src": s.src, "dst": s.dst, "weight": s.weight, "relation": s.relation,
             "co_activations": s.co_activations, "last_potentiated": s.last_potentiated}
            for s in k.synapses.values()
        ],
        "coact": [{"a": pair[0], "b": pair[1], "count": cnt}
                  for pair, cnt in k._coact.items()],
        "coact_scenes": [
            {"a": pair[0], "b": pair[1], "scenes": sorted(sc)}
            for pair, sc in k._coact_scenes.items()
        ],
        "assoc_tried": [list(pair) for pair in k._assoc_tried],
        "scenes": sorted(k._scenes),
        "emergent_associations": list(k.emergent_associations),
        "assemblies": [
            {"assembly_id": a.assembly_id, "members": list(a.members),
             "strength": a.strength, "scenes": sorted(a.scenes),
             "born_version": a.born_version}
            for a in k.assemblies.values()
        ],
    }


def save_hub(hub: EmergenceHub, directory: str) -> str:
    os.makedirs(directory, exist_ok=True)
    data = {
        "schema_version": cc.SCHEMA_VERSION,
        "kind": "emergence_hub",
        "saved_at": time.time(),
        "identity": hub.identity,
        "pattern_fields": {key: sorted(fields)
                           for key, fields in hub._pattern_fields.items()},
        "kernels": [
            {"field": key[0], "situation": key[1], "kernel": _kernel_to_dict(k)}
            for key, k in hub.kernels.items()
        ],
    }
    path = os.path.join(directory, HUB_STATE_FILE)
    _atomic_write_json(path, data)
    return path


def _restore_kernel(hub: EmergenceHub, kd: dict, thresholds: dict) -> NeuronEmergenceKernel:
    field = kd["field"]
    situation = kd["situation"]
    payload = kd.get("kernel") or kd
    st = import_state(payload["state"])
    if st.dag.anchor.field != field or st.dag.anchor.situation != situation:
        raise SoilPersistenceError(
            f"内核锚点与键不一致: key=({field},{situation}) "
            f"anchor=({st.dag.anchor.field},{st.dag.anchor.situation})")

    kernel = NeuronEmergenceKernel(
        st.dag.root_content(), st.dag.anchor, hub=hub,
        knowledge_graph=hub.kg, thresholds=thresholds,
    )
    # 用恢复后的对象替换构造期新建对象
    kernel.dag = st.dag
    kernel.audit = st.audit
    kernel.surface = st.surface
    kernel.evolver = SelfEvolutionEngine(st.dag, st.audit,
                                         constraints=st.dag.constraints)

    kernel.neurons = {}
    for nid, d in (payload.get("neurons") or {}).items():
        kernel.neurons[nid] = NeuronState(
            node_id=nid,
            activation_count=int(d.get("activation_count", 0)),
            total_energy=float(d.get("total_energy", 0.0)),
            potential=float(d.get("potential", 0.0)),
            born_version=int(d.get("born_version", 1)),
            scenes=set(d.get("scenes") or []),
            assembly_id=d.get("assembly_id", ""),
        )

    kernel.synapses = {}
    for d in payload.get("synapses") or []:
        kernel.synapses[(d["src"], d["dst"])] = Synapse(
            src=d["src"], dst=d["dst"], weight=float(d.get("weight", 0.5)),
            relation=d.get("relation", "details"),
            co_activations=int(d.get("co_activations", 0)),
            last_potentiated=float(d.get("last_potentiated", 0.0)),
        )

    kernel._coact = type(kernel._coact)()
    for d in payload.get("coact") or []:
        kernel._coact[(d["a"], d["b"])] = int(d.get("count", 0))
    kernel._coact_scenes = {
        (d["a"], d["b"]): set(d.get("scenes") or [])
        for d in (payload.get("coact_scenes") or [])
    }
    kernel._assoc_tried = {tuple(p) for p in (payload.get("assoc_tried") or [])}
    kernel._scenes = set(payload.get("scenes") or [])
    kernel.emergent_associations = list(payload.get("emergent_associations") or [])
    kernel.assemblies = {}
    for d in payload.get("assemblies") or []:
        asm = CellAssembly(
            assembly_id=d["assembly_id"], members=tuple(d.get("members") or []),
            strength=float(d.get("strength", 0.0)),
            scenes=set(d.get("scenes") or []),
            born_version=int(d.get("born_version", 1)),
        )
        kernel.assemblies[asm.assembly_id] = asm
    kernel.kg = hub.kg
    return kernel


def load_hub(directory: str, identity: str | None = None,
             thresholds: dict | None = None, knowledge_graph=None):
    """读取目录下的 hub_state.json；不存在返回 None；损坏/校验失败抛错。"""
    path = os.path.join(directory, HUB_STATE_FILE)
    if not os.path.isfile(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or data.get("kind") != "emergence_hub":
        raise SoilPersistenceError("不是 emergence_hub 数据")
    if data.get("schema_version") != cc.SCHEMA_VERSION:
        raise SoilPersistenceError(f"schema_version 不匹配: {data.get('schema_version')!r}")

    hub = EmergenceHub(identity=identity or data.get("identity", "X54先生"),
                       knowledge_graph=knowledge_graph, thresholds=thresholds)
    hub._pattern_fields = defaultdict(set)
    for key, fields in (data.get("pattern_fields") or {}).items():
        hub._pattern_fields[key] = set(fields)
    for kd in data.get("kernels") or []:
        kernel = _restore_kernel(hub, kd, thresholds or {})
        hub.kernels[(kd["field"], kd["situation"])] = kernel
    return hub
