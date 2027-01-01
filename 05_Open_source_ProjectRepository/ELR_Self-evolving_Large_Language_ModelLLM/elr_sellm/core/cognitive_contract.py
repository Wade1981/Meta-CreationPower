"""ELR-SELLM 涌现与认知体系 · 共享契约（P0）。

统一三套参考实现中的命名/状态/枚举与阈值入口，避免：
1. PLE 六类、HGRCOP/SOIL 五类、PARA 五类、涌现四态互相混用；
2. 阈值散落在各模块常量中、被误当成已标定值；
3. 事实图谱与运行时涌现图写入同一命名空间。
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List

SCHEMA_VERSION = "cog-v1"

CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "configs", "cognitive_thresholds.json",
)

# PLE 六类问题（与 ple_hgrcop.types.IssueType 保持一致）
PLE_ISSUE_TYPES = (
    "fact_error", "logic_jump", "over_confidence",
    "missing_premise", "redundant_step", "direction_wrong",
)

# HGRCOP/SOIL / PLE-HGRCOP 的图差异五分类
CHANGE_TYPES = ("added", "removed", "content_changed", "confidence_shift", "branch_split")

# SOIL Delta 六类（与 soil_elr.types.DeltaKind 一致）
SOIL_DELTA_KINDS = ("add_node", "insert_before", "edit_content",
                    "confidence_shift", "remove_node", "add_edge")

# PARA-ELR 异向逻辑五类关系
PARA_RELATIONS = ("same_origin_divergence", "inter_layer_projection",
                  "field_variation", "true_conflict", "complementary_synergy")

# 白箱涌现四态（顺序即等级）
EMERGENCE_LEVELS = ("latent", "budding", "emerged", "crystallized")

# 逻辑卡接纳状态（数值仅为文档排序口径，待校准）
LOGIC_ACCEPTANCE = {
    "pending": 0.5,
    "accepted": 1.0,
    "quarantined": 0.2,
    "superseded": 0.0,
}

# 两张图必须隔离：事实图谱只读，运行时涌现图独立存储
GRAPH_NAMESPACES = {
    "fact": "local_lm.kg",
    "runtime": "emergence_runtime",
}

_ALLOWED_STATUS = {"design_target", "to_calibrate", "measured", "code_default"}


def load_thresholds(path: str = CONFIG_PATH) -> Dict[str, Any]:
    """读取阈值配置并校验元数据；任何缺失 source/status 都直接报错。"""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    errors = validate_thresholds(data)
    if errors:
        raise ValueError("阈值配置校验失败: " + "; ".join(errors))
    return data


def validate_thresholds(data: Dict[str, Any]) -> List[str]:
    """返回配置问题列表（空列表表示通过）。"""
    errs: List[str] = []
    if not isinstance(data, dict):
        return ["配置顶层必须是对象"]
    if data.get("schema_version") != SCHEMA_VERSION:
        errs.append(f"schema_version 必须为 {SCHEMA_VERSION}")
    thresholds = data.get("thresholds")
    if not isinstance(thresholds, dict):
        errs.append("缺少 thresholds 对象")
        return errs
    for group, items in thresholds.items():
        if not isinstance(items, dict):
            errs.append(f"{group} 必须是对象")
            continue
        for key, meta in items.items():
            if not isinstance(meta, dict):
                errs.append(f"{group}.{key} 缺少元数据对象")
                continue
            if "value" not in meta:
                errs.append(f"{group}.{key} 缺少 value")
            if not meta.get("source"):
                errs.append(f"{group}.{key} 缺少 source")
            if meta.get("status") not in _ALLOWED_STATUS:
                errs.append(f"{group}.{key} status 非法: {meta.get('status')!r}")
    return errs


def get_threshold(group: str, key: str, path: str = CONFIG_PATH) -> Any:
    """取单个阈值（用于后续模块接线；返回 value）。"""
    data = load_thresholds(path)
    return data["thresholds"][group][key]["value"]
