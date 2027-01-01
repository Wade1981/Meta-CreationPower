"""P0 契约与阈值配置测试。"""

import copy
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from elr_sellm.core import cognitive_contract as cc


def test_enum_dictionaries_present():
    assert cc.SCHEMA_VERSION == "cog-v1"
    assert len(cc.PLE_ISSUE_TYPES) == 6
    assert len(cc.CHANGE_TYPES) == 5
    assert len(cc.SOIL_DELTA_KINDS) == 6
    assert len(cc.PARA_RELATIONS) == 5
    assert cc.EMERGENCE_LEVELS == ("latent", "budding", "emerged", "crystallized")
    assert set(cc.LOGIC_ACCEPTANCE) == {"pending", "accepted", "quarantined", "superseded"}
    assert cc.GRAPH_NAMESPACES["fact"] != cc.GRAPH_NAMESPACES["runtime"]


def test_threshold_config_loads_and_has_metadata():
    data = cc.load_thresholds()
    assert data["schema_version"] == cc.SCHEMA_VERSION
    th = data["thresholds"]
    # 实际代码默认值必须与契约一致
    assert th["ple"]["alpha"]["value"] == 0.5
    assert th["ple"]["min_confidence"]["value"] == 0.5
    assert th["soil"]["zero_delta_conf"]["value"] == 0.15
    assert th["soil"]["self_explain_min"]["value"] == 0.8
    assert th["emergence"]["assoc_threshold"]["value"] == 2
    assert th["emergence"]["assembly_min_coact"]["value"] == 3
    assert th["emergence"]["assembly_min_scenes"]["value"] == 2
    assert th["persona"]["gamma"]["value"] == 0.95
    assert th["persona"]["drift_threshold"]["status"] == "to_calibrate"
    assert th["persona"]["tau_self"]["value"] is None
    # 每项都必须有 source/status，且 status 合法
    for group, items in th.items():
        for key, meta in items.items():
            assert meta.get("source"), f"{group}.{key} 缺 source"
            assert meta.get("status") in {"design_target", "to_calibrate", "measured", "code_default"}


def test_validation_rejects_missing_status_or_source():
    data = cc.load_thresholds()
    broken = copy.deepcopy(data)
    del broken["thresholds"]["ple"]["alpha"]["status"]
    errs = cc.validate_thresholds(broken)
    assert any("ple.alpha" in e for e in errs)

    broken2 = copy.deepcopy(data)
    broken2["thresholds"]["ple"]["alpha"]["source"] = ""
    errs2 = cc.validate_thresholds(broken2)
    assert any("ple.alpha" in e for e in errs2)


def test_get_threshold_helper():
    assert cc.get_threshold("emergence", "assoc_threshold") == 2
    assert cc.get_threshold("persona", "tau_self") is None
