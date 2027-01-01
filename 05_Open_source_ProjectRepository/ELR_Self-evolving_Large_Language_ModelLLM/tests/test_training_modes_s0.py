"""S0 平台最小骨架测试：模式接口/注册表/profile 选择器/就绪阻断/统一种子契约。"""

import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from elr_sellm.training_modes import (  # noqa: E402
    EvalReport, ModeError, ModeNotReady, ModeRegistry, ModeSelectionError,
    SeedCandidate, SeedContractError, build_seed_package, create_default_registry,
    load_profile, load_seed_package, select_mode, validate_profile,
)


def _profile(tmp_path, mode="A", *, unit="ug-test", hardware=None,
             data_policy=None, external=None, approvals=None,
             fallback="none", out_name="out"):
    p = {
        "profile_version": "1.0",
        "unit_group_id": unit,
        "selected_mode": mode,
        "fallback_policy": fallback,
        "hardware": hardware or {
            "accelerator": "cpu", "gpu_count": 0, "distributed": False,
            "cpu_cores": 12, "ram_gb": 32,
        },
        "data_policy": data_policy or {
            "allowed_sources": ["domain_docs"],
            "exclude_generated_docs": True,
            "dialog_capture_enabled": False,
        },
        "external_distill": external or {
            "enabled": False, "license_approved": False,
            "teacher_model": None, "license_ref": None,
        },
        "approvals": approvals or {"carbon_approver": None, "approved_at": None},
        "output_dir": str(tmp_path / out_name),
    }
    return p


def _c_profile(tmp_path, **kw):
    ext = {
        "enabled": True, "license_approved": True,
        "teacher_model": "demo-teacher", "license_ref": "demo-license",
        "teacher_backend": "demo-backend",
    }
    approvals = {"carbon_approver": "X54先生", "approved_at": "2026-12-23"}
    return _profile(tmp_path, "C", external=ext, approvals=approvals, **kw)


def test_registry_and_capabilities():
    reg = create_default_registry()
    assert reg.mode_ids() == ["A", "B", "C"]
    caps = {c["mode_id"]: c for c in reg.list_modes()}
    assert caps["A"]["seed_type"] == "self_trained"
    assert caps["B"]["seed_type"] == "internal_distilled"
    assert caps["C"]["seed_type"] == "external_assisted"
    assert caps["B"]["distributed_required"] is True
    assert caps["C"]["external_required"] is True
    assert caps["A"]["external_required"] is False
    assert all(c["online_training_allowed"] is False for c in caps.values())
    with pytest.raises(ModeError):
        reg.register(reg.get("A"))
    with pytest.raises(ModeError):
        reg.get("Z")


def test_selector_a_ready_and_audit(tmp_path):
    prof = _profile(tmp_path, "A")
    decision = select_mode(prof, env={})
    assert decision.ready is True
    assert decision.requested_mode == "A"
    assert decision.effective_mode == "A"
    assert decision.fallback_used is False
    assert decision.requested_by == "profile"
    assert decision.missing_requirements == []
    assert decision.profile_hash and len(decision.profile_hash) == 64
    assert os.path.isfile(decision.audit_path)
    lines = open(decision.audit_path, encoding="utf-8").readlines()
    assert len(lines) == 1
    event = json.loads(lines[0])
    assert event["event"] == "mode_selected"
    assert event["effective_mode"] == "A"
    assert event["unit_group_id"] == "ug-test"
    # CLI 覆盖显式记录
    d2 = select_mode(prof, requested_mode="A", env={})
    assert d2.requested_by == "cli_override"
    # 非法 profile 拒绝
    bad = dict(prof)
    bad["selected_mode"] = ""
    with pytest.raises(ModeSelectionError):
        validate_profile(bad)
    with pytest.raises(ModeSelectionError):
        select_mode(bad, env={})


def test_selector_b_blocked_no_silent_fallback(tmp_path):
    prof = _profile(
        tmp_path, "B",
        hardware={"accelerator": "gpu", "gpu_count": 1, "distributed": True,
                  "cpu_cores": 12, "ram_gb": 32},
        data_policy={"allowed_sources": ["domain_docs"], "exclude_generated_docs": True},
    )
    decision = select_mode(prof, env={})   # 无 distributed_backend
    assert decision.ready is False
    assert decision.effective_mode is None
    assert decision.fallback_used is False
    assert any("distributed_backend" in m for m in decision.missing_requirements)
    assert os.path.isfile(decision.audit_path)
    event = json.loads(open(decision.audit_path, encoding="utf-8").readlines()[-1])
    assert event["event"] == "mode_blocked"
    with pytest.raises(ModeNotReady) as exc:
        decision.require_ready()
    assert "distributed_backend" in " ".join(exc.value.missing)

    # 补齐后端与 GPU 条件后 B 就绪
    ready = select_mode(prof, env={"distributed_backend": "torch.ddp"})
    assert ready.ready is True and ready.effective_mode == "B"

    # 缺 GPU/分布式声明时明确阻断
    prof2 = _profile(tmp_path, "B", out_name="out2")
    d2 = select_mode(prof2, env={"distributed_backend": "torch.ddp"})
    assert d2.ready is False
    assert any("hardware.distributed=true" in m for m in d2.missing_requirements)
    assert any("gpu_count" in m for m in d2.missing_requirements)


def test_selector_explicit_fallback_and_c_gate(tmp_path):
    # B 缺后端但显式 fallback A：允许且留痕
    prof_b_fb = _profile(
        tmp_path, "B", fallback="A",
        hardware={"accelerator": "gpu", "gpu_count": 1, "distributed": True,
                  "cpu_cores": 12, "ram_gb": 32},
        data_policy={"allowed_sources": ["domain_docs"], "exclude_generated_docs": True},
    )
    d = select_mode(prof_b_fb, env={})
    assert d.ready is True
    assert d.effective_mode == "A"
    assert d.fallback_used is True and d.fallback_from == "B"
    assert any("distributed_backend" in m for m in d.missing_requirements)
    event = json.loads(open(d.audit_path, encoding="utf-8").readlines()[-1])
    assert event["fallback_used"] is True and event["fallback_from"] == "B"

    # 禁用回退时不得降级
    d_no = select_mode(prof_b_fb, env={}, allow_fallback=False)
    assert d_no.ready is False and d_no.effective_mode is None

    # C 默认阻断：缺开关/许可/审批/后端/事实网关
    prof_c_default = _profile(tmp_path, "C", out_name="out_c")
    dc = select_mode(prof_c_default, env={})
    assert dc.ready is False
    miss = " | ".join(dc.missing_requirements)
    assert "external_distill.enabled=true" in miss
    assert "license_approved=true" in miss
    assert "carbon_approver" in miss
    assert "teacher_backend_available" in miss
    assert "fact_guard_available=true" in miss

    # 全部前置就绪才可选 C
    prof_c_ok = _c_profile(tmp_path, out_name="out_c_ok")
    dc_ok = select_mode(prof_c_ok, env={
        "teacher_backend_available": True, "fact_guard_available": True})
    assert dc_ok.ready is True and dc_ok.effective_mode == "C"
    assert dc_ok.missing_requirements == []

    # 缺事实核验网关仍阻断
    dc_no_guard = select_mode(prof_c_ok, env={
        "teacher_backend_available": True, "fact_guard_available": False})
    assert dc_no_guard.ready is False
    assert any("fact_guard_available" in m for m in dc_no_guard.missing_requirements)


def test_multi_group_profiles_isolated(tmp_path):
    p_a = _profile(tmp_path, "A", unit="group-A", out_name="groupA")
    p_c = _c_profile(tmp_path, unit="group-C", out_name="groupC")
    da = select_mode(p_a, env={})
    dc = select_mode(p_c, env={
        "teacher_backend_available": True, "fact_guard_available": True})
    assert da.ready and dc.ready
    assert da.effective_mode == "A" and dc.effective_mode == "C"
    assert da.audit_path != dc.audit_path
    assert os.path.isfile(da.audit_path) and os.path.isfile(dc.audit_path)
    ea = json.loads(open(da.audit_path, encoding="utf-8").readline())
    ec = json.loads(open(dc.audit_path, encoding="utf-8").readline())
    assert ea["unit_group_id"] == "group-A" and ec["unit_group_id"] == "group-C"
    # 示例 profile 可读取且校验通过
    example = os.path.join(ROOT, "elr_sellm", "training_modes", "profiles",
                           "example_profile_a.json")
    ep = load_profile(example)
    validate_profile(ep)
    assert ep["selected_mode"] == "A"


def test_seed_contract_roundtrip_and_negative_cases(tmp_path):
    weights = tmp_path / "w.pt"
    vocab = tmp_path / "v.json"
    weights.write_bytes(b"demo-weights-s0-contract")
    vocab.write_text('{"vocab":["<pad>","<bos>","<eos>","<unk>","字"]}',
                     encoding="utf-8")
    config = {"d_model": 32, "nhead": 4, "num_layers": 1,
              "max_len": 64, "vocab_size": 5}
    report = EvalReport(suite="s0-contract-fixture", passed=True,
                        metrics={"note": "contract fixture only"},
                        notes="S0 契约测试夹具，不代表模型质量")

    def cand(mode, seed_type, *, external=None, approvals=None, fallback_from=None):
        return SeedCandidate(
            mode_id=mode, seed_type=seed_type,
            weights_path=str(weights), vocab_path=str(vocab),
            config=dict(config), training_meta={"fixture": True},
            unit_group_id="ug-test", profile_hash="a" * 64,
            fallback_from=fallback_from, external_teacher=external,
            approvals=approvals or {"carbon_approver": None},
            seed_version="0.1.0-s0test",
        )

    # A 正常发布与只读装载
    pkg_a = build_seed_package(str(tmp_path / "seedA"), cand("A", "self_trained"), report)
    assert pkg_a.manifest.source_mode == "A"
    assert pkg_a.manifest.seed_type == "self_trained"
    assert pkg_a.manifest.read_only is True
    assert pkg_a.manifest.external_teacher is None
    for fn in ("manifest.json", "weights.pt", "vocab.json", "config.json", "eval_report.json"):
        assert os.path.isfile(os.path.join(pkg_a.package_dir, fn))
    loaded = load_seed_package(pkg_a.package_dir)
    assert loaded.manifest.to_dict() == pkg_a.manifest.to_dict()

    # C 正常发布（含 external_teacher + 碳基审批）
    ext = {"model_name": "demo-teacher", "version": "1.0",
           "license_ref": "demo-license", "approver": "X54先生", "hash": "b" * 64}
    pkg_c = build_seed_package(
        str(tmp_path / "seedC"),
        cand("C", "external_assisted", external=ext,
             approvals={"carbon_approver": "X54先生"}),
        EvalReport(suite="s0-contract-fixture", passed=True),
    )
    assert pkg_c.manifest.seed_type == "external_assisted"
    assert pkg_c.manifest.external_teacher["model_name"] == "demo-teacher"
    assert load_seed_package(pkg_c.package_dir).manifest.source_mode == "C"

    # 显式回退记录
    pkg_fb = build_seed_package(
        str(tmp_path / "seedFB"),
        cand("A", "self_trained", fallback_from="B"),
        report,
    )
    assert pkg_fb.manifest.fallback_from == "B"

    # 反例 1：评测未通过禁止发布
    with pytest.raises(SeedContractError):
        build_seed_package(str(tmp_path / "seedFail"),
                           cand("A", "self_trained"),
                           EvalReport(suite="s", passed=False))
    # 反例 2：C 缺 external_teacher
    with pytest.raises(SeedContractError):
        build_seed_package(str(tmp_path / "seedCMiss"),
                           cand("C", "external_assisted",
                                approvals={"carbon_approver": "X54先生"}),
                           report)
    # 反例 3：A 携带 external_teacher（模式隔离）
    with pytest.raises(SeedContractError):
        build_seed_package(str(tmp_path / "seedAMix"),
                           cand("A", "self_trained", external=ext), report)
    # 反例 4：source_mode 与 seed_type 不匹配
    with pytest.raises(SeedContractError):
        build_seed_package(str(tmp_path / "seedMismatch"),
                           cand("B", "self_trained"), report)
    # 反例 5：fallback_from 等于 source_mode
    with pytest.raises(SeedContractError):
        build_seed_package(str(tmp_path / "seedFB2"),
                           cand("A", "self_trained", fallback_from="A"), report)
    # 反例 6：目标目录已存在禁止覆盖
    with pytest.raises(SeedContractError):
        build_seed_package(str(tmp_path / "seedA"), cand("A", "self_trained"), report)

    # 反例 7：装载后权重被篡改 → 哈希校验拒绝
    with open(pkg_a.weights_path, "ab") as f:
        f.write(b"tamper")
    with pytest.raises(SeedContractError):
        load_seed_package(pkg_a.package_dir)
