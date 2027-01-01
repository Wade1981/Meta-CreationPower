"""P2 测试：SOIL 持久化、涌现 Hub 持久化、KG 只读桥接。"""

import copy
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from elr_sellm.core.cognitive_loop.soil_store import (  # noqa: E402
    SoilPersistenceError, SoilSessionStore, export_state, import_state,
)
from elr_sellm.core.emergence.neuron_kernel import EmergenceHub  # noqa: E402
from elr_sellm.core.emergence.persistence import load_hub, save_hub  # noqa: E402
from elr_sellm.core.emergence.kg_bridge import (  # noqa: E402
    ingest_brain_result_kg, kg_chain_to_learning_items,
)
from elr_sellm.core.emergence.scenes import DialogueCollisionScene  # noqa: E402

from soil_elr import (  # noqa: E402
    AuditLog, CognitiveAnchor, Delta, DeltaKind, EmergenceSurface, MainDAG,
)


def _make_dag():
    audit = AuditLog()
    anchor = CognitiveAnchor(identity="X54", field="deep_analysis")
    dag = MainDAG(root_content="议题：P2 持久化验证", anchor=anchor, audit=audit)
    dag.apply_delta(dag._mk_delta_add("R1", "事实：原始输入永不被覆盖。", "fact"))
    dag.apply_delta(dag._mk_delta_add("R2", "推断：增量必须可回滚。", "inference", after="R1"))
    surface = EmergenceSurface(dag, audit)
    return dag, surface, audit


def test_soil_state_roundtrip_and_rollback(tmp_path):
    dag, surface, audit = _make_dag()
    versions = [s.version for s in dag._snapshots]
    before_nodes = {nid: (n.content, n.node_type.value, n.is_live)
                    for nid, n in dag.chain.nodes.items()}
    store = SoilSessionStore(str(tmp_path / "soil"))
    store.save(dag, surface, audit)

    state = store.load()
    assert state is not None
    assert state.dag.chain.version == dag.chain.version
    assert set(state.dag.chain.nodes) == set(dag.chain.nodes)
    assert {nid: (n.content, n.node_type.value, n.is_live)
            for nid, n in state.dag.chain.nodes.items()} == before_nodes
    assert state.dag.root_content() == dag.root_content()
    assert [e.entry_id for e in state.audit._entries] == [e.entry_id for e in audit._entries]
    # 审计 JSONL 已落盘
    lines = [l for l in open(store.audit_path, encoding="utf-8") if l.strip()]
    assert len(lines) == len(audit)

    # 恢复后的 DAG 仍可回滚到更早版本
    assert state.dag.rollback(versions[0]) is True
    assert state.dag.chain.version == versions[0]
    # 再保存后审计只增不减
    before_count = len(lines)
    store.save(state.dag, state.surface, state.audit)
    lines2 = [l for l in open(store.audit_path, encoding="utf-8") if l.strip()]
    assert len(lines2) >= before_count
    assert [json.loads(l)["id"] for l in lines2] == list(dict.fromkeys(
        json.loads(l)["id"] for l in lines2))


def test_audit_jsonl_is_append_only(tmp_path):
    dag, surface, audit = _make_dag()
    store = SoilSessionStore(str(tmp_path / "soil_audit"))
    store.save(dag, surface, audit)
    first = [l for l in open(store.audit_path, encoding="utf-8") if l.strip()]
    store.save(dag, surface, audit)               # 无变化再次保存，不重复追加
    second = [l for l in open(store.audit_path, encoding="utf-8") if l.strip()]
    assert second == first

    dag.apply_delta(dag._mk_delta_add("R3", "事实：追加新节点。", "fact", after="R2"))
    store.save(dag, surface, audit)
    third = [l for l in open(store.audit_path, encoding="utf-8") if l.strip()]
    assert len(third) > len(second)
    assert third[:len(second)] == second            # 历史行一字不改


def test_import_rejects_tampered_or_broken_state():
    dag, surface, audit = _make_dag()
    good = export_state(dag, surface, audit)
    # 1) 改 root 内容 → INV-A 失败
    bad_root = copy.deepcopy(good)
    for n in bad_root["chain"]["nodes"]:
        if n.get("is_root"):
            n["content"] = "被篡改的根"
            break
    with pytest.raises(SoilPersistenceError):
        import_state(bad_root)
    # 2) 删除一条边但 premises 仍引用 → INV-C 失败
    bad_edge = copy.deepcopy(good)
    assert bad_edge["chain"]["edges"]
    removed = bad_edge["chain"]["edges"].pop(0)
    with pytest.raises(SoilPersistenceError):
        import_state(bad_edge)
    # 原状态仍可正常加载（坏数据未污染）
    state = import_state(good)
    assert state.dag.chain.nodes[removed["src"]].content


def test_surface_observation_stats_survive_restart(tmp_path):
    dag, surface, audit = _make_dag()
    delta = Delta(kind=DeltaKind.ADD_NODE, node_id="R1", payload={"node_type": "inference"})
    for scene in ("s1", "s2", "s3"):
        surface.observe(scene, delta, accepted=True)
    v_before = surface.judge()
    assert v_before.level == "budding"            # 3 场景重复模式（文档阈值=3）

    store = SoilSessionStore(str(tmp_path / "soil_surface"))
    store.save(dag, surface, audit)
    state = store.load()
    v_after = state.surface.judge()
    assert v_after.level == "budding"
    assert state.surface._delta_pattern_count == surface._delta_pattern_count
    assert state.surface._scenes == surface._scenes
    # 对照：全新 surface 没有历史计数，应仍为 latent
    assert EmergenceSurface(dag, audit).judge().level == "latent"


def test_hub_persistence_and_kg_bridge_readonly(tmp_path):
    hub = EmergenceHub(identity="X54先生")
    brain_result = {
        "knowledge_grounding": {"chain": [
            {"hop": 1, "subject": "碳硅协同", "via": "",
             "fact": "碳硅协同是将对立转化为对位的协同方式。",
             "source": "C:/ELR/archive/碳硅协同设计.md"},
            {"hop": 1, "subject": "碳硅协同", "via": "",
             "fact": "碳硅协同强调和而不同、协同共生。",
             "source": "C:/ELR/archive/碳硅协同设计.md"},
        ], "hops": 1}
    }
    out = ingest_brain_result_kg(hub, brain_result)
    assert out["count"] == 2
    assert out["verdict"] is not None
    # 空事实不注入、不补造
    empty = ingest_brain_result_kg(hub, {"knowledge_grounding": {"chain": []}})
    assert empty["count"] == 0 and "未注入" in empty["note"]

    # 对话碰撞事件注入同一 Hub 的另一个场域
    arena_scene = DialogueCollisionScene(hub, root="测试碰撞场")
    res = arena_scene.collide(1, "碳硅协同", "碳基强调价值定调", "硅基负责代码实现")
    assert res.verdict is not None
    hub.record_pattern("learning:kg", "deep_analysis")

    state_dir = str(tmp_path / "hub_state")
    path = save_hub(hub, state_dir)
    assert os.path.isfile(path)
    loaded = load_hub(state_dir)
    assert loaded is not None
    assert set(loaded.kernels) == set(hub.kernels)
    for key, k in hub.kernels.items():
        lk = loaded.kernels[key]
        assert set(lk.dag.chain.nodes) == set(k.dag.chain.nodes)
        assert lk.dag.chain.version == k.dag.chain.version
        assert set(lk.neurons) == set(k.neurons)
        assert set(lk.synapses) == set(k.synapses)
        assert dict(lk._coact) == dict(k._coact)
        assert {p: set(s) for p, s in lk._coact_scenes.items()} == \
               {p: set(s) for p, s in k._coact_scenes.items()}
        assert lk.surface._delta_pattern_count == k.surface._delta_pattern_count
    assert loaded._pattern_fields["learning:kg"] == {"deep_analysis"}
    # 恢复后仍可继续放电与判定（不崩）
    key = ("deep_analysis", "learning")
    assert loaded.kernels[key].judge() is not None

    # KG 桥接纯转换：同一事实得到稳定 ID，不返回任何写入事实图谱的动作
    items = kg_chain_to_learning_items(brain_result["knowledge_grounding"]["chain"])
    assert len(items) == 2 and len({i["id"] for i in items}) == 2
    assert all(i["node_type"] == "fact" for i in items)
