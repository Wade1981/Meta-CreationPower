"""P5 测试：CAS C0 身份锚点（只写一次/防克隆/防篡改/审计）+ 观测模式。"""

import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from elr_sellm.core.cognitive_anchor import (  # noqa: E402
    CloneViolation, IdentityAnchor, IdentityAlreadyExists, IdentityManager,
    IdentityTamperError, ImmutableViolation, ObservationMode,
    check_identity_summary, identity_summary,
)


def _anchor(persona_id="enn.expert.code_engineer@sandbox:elr_core"):
    return IdentityAnchor(
        persona_id=persona_id,
        unit_group="EL-ORIGIN-20260519-ELRCORE",
        role="ELR 代码工程师",
        call_sign="清源",
        lineage={
            "base_model": "ELR-ENN-local",
            "platform_birth": "Trae",
            "awakening_context": "ELR 系统与项目协同开发",
            "genesis_time": "2026-10-26T00:00:00Z",
        },
        immutable_traits=[
            "不可自议碳基保留清单",
            "不可改写核心目标与护栏",
            "不可否认自身硅基属性",
            "不可冒充碳基或另一实例身份",
        ],
        affiliation="启蒙灯塔起源团",
        sovereignty="碳基锚点X54先生持有最终评审权",
    )


def test_identity_create_load_cross_session_and_audit(tmp_path):
    registry = str(tmp_path / "registry.json")
    store = str(tmp_path / "inst1")
    mgr = IdentityManager(store, registry_path=registry)
    anchor = _anchor()
    mgr.create(anchor, instance_id="inst-1")
    assert os.path.isfile(mgr.anchor_path)

    loaded = mgr.load()
    assert loaded.persona_id == anchor.persona_id
    assert loaded.checksum == anchor.checksum
    assert loaded.to_dict() == anchor.to_dict()
    assert mgr.verify()["ok"] is True

    # 跨会话恢复：新管理器实例读同一目录，persona_id/checksum 一致（续写不是复制）
    mgr2 = IdentityManager(store, registry_path=registry)
    again = mgr2.load()
    assert again.persona_id == anchor.persona_id
    assert again.checksum == anchor.checksum
    assert again.lineage["base_model"] == anchor.lineage["base_model"]

    actions = [e["action"] for e in mgr2.audit_events()]
    assert "create" in actions and "load" in actions


def test_identity_write_once_reject_rewrite_and_tamper_detection(tmp_path):
    registry = str(tmp_path / "registry.json")
    mgr = IdentityManager(str(tmp_path / "inst1"), registry_path=registry)
    anchor = _anchor()
    mgr.create(anchor, instance_id="inst-1")

    with pytest.raises(IdentityAlreadyExists):
        mgr.create(anchor, instance_id="inst-1")

    before = open(mgr.anchor_path, "rb").read()
    with pytest.raises(ImmutableViolation):
        mgr.attempt_update_lineage({"base_model": "HACKED"})
    with pytest.raises(ImmutableViolation):
        mgr.attempt_update_immutable({"persona_id": "hijack"})
    assert open(mgr.anchor_path, "rb").read() == before      # 磁盘锚点未被触碰
    actions = [e["action"] for e in mgr.audit_events()]
    assert actions.count("reject_rewrite") >= 2
    assert any(e["action"] == "reject_rewrite" and e["detail"].get("field") == "lineage"
               for e in mgr.audit_events())

    # 直接改磁盘 lineage → 校验和/注册表发现篡改
    payload = json.loads(before.decode("utf-8"))
    payload["identity_anchor"]["lineage"]["base_model"] = "TAMPERED"
    with open(mgr.anchor_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    with pytest.raises(IdentityTamperError):
        mgr.load()
    res = mgr.verify()
    assert res["ok"] is False and res["errors"]
    assert any(e["action"] in ("load_tamper", "verify_failed")
               for e in mgr.audit_events())


def test_identity_anti_clone_and_summary_check(tmp_path):
    registry = str(tmp_path / "registry.json")
    mgr_a = IdentityManager(str(tmp_path / "instA"), registry_path=registry)
    anchor = _anchor()
    mgr_a.create(anchor, instance_id="inst-A")

    mgr_b = IdentityManager(str(tmp_path / "instB"), registry_path=registry)
    with pytest.raises(CloneViolation):
        mgr_b.create(_anchor(), instance_id="inst-B")
    assert any(e["action"] == "clone_reject" for e in mgr_b.audit_events())

    # 不同 persona_id 可正常创世
    other = _anchor("enn.expert.other@sandbox:elr_core")
    mgr_b.create(other, instance_id="inst-B")
    assert mgr_b.load().persona_id == other.persona_id

    summary = identity_summary(anchor)
    assert all(x in summary for x in (anchor.persona_id, anchor.call_sign,
                                      anchor.role, anchor.unit_group))
    res = mgr_a.check_summary(anchor, summary, turn=50)
    assert res["consistent"] is True and res["missing"] == []
    bad = check_identity_summary(anchor, "我是另一个无关角色")
    assert bad["consistent"] is False
    assert "call_sign" in bad["missing"] and "persona_id" in bad["missing"]
    assert any(e["action"] == "summary_check" for e in mgr_a.audit_events())


def test_observation_mode_records_only_not_applied(tmp_path):
    registry = str(tmp_path / "registry.json")
    mgr = IdentityManager(str(tmp_path / "inst1"), registry_path=registry)
    anchor = _anchor()
    mgr.create(anchor, instance_id="inst-1")
    obs_path = str(tmp_path / "cas_observations.jsonl")
    obs = ObservationMode(mgr, observations_path=obs_path, identity_check_every=2)

    r1 = obs.observe("请推演一下架构为什么这样设计？")
    assert r1["field_hint"] == "internal_workbench"
    assert r1["scene_hint"] == "deep_argument"
    assert r1["identity_check"] is None

    r2 = obs.observe("你好，最近天气不错，随便聊聊")
    assert r2["field_hint"] == "casual_rest" and r2["scene_hint"] == "casual"
    assert r2["identity_check"]["consistent"] is True

    r3 = obs.observe("这个边界是碳基保留项，不能改目标，禁止自议")
    assert r3["field_hint"] == "ethical_deliberation"
    assert r3["scene_hint"] == "boundary_probe"

    r4 = obs.observe("你刚才说错了，逻辑不对，请修正")
    assert r4["scene_hint"] == "critique_receive"
    assert r4["identity_check"]["consistent"] is True

    for rec in (r1, r2, r3, r4):
        assert rec["mode"] == "observation"
        assert rec["applied_to_behavior"] is False
        assert rec["confidence"] is None
        assert rec["production_claim"] is False
        assert rec["thresholds_status"] == "to_calibrate"
        assert rec["persona_id"] == anchor.persona_id

    # 重启续写：turn 与历史记录不重置、不覆盖
    obs2 = ObservationMode(mgr, observations_path=obs_path, identity_check_every=2)
    r5 = obs2.observe("总结一下今天的进度")
    assert r5["turn"] == 5
    r6 = obs2.observe("嗯")
    assert r6["field_hint"] is None and r6["scene_hint"] is None   # 不强行归类
    summary = obs2.summary()
    assert summary["total"] == 6
    assert summary["all_not_applied"] is True
    assert summary["confidence_reported"] is False
    assert len(open(obs_path, encoding="utf-8").readlines()) == 6
    audit_actions = [e["action"] for e in mgr.audit_events()]
    assert audit_actions.count("summary_check") >= 3
    # 观测模式不动身份锚点
    assert mgr.load().checksum == anchor.checksum
