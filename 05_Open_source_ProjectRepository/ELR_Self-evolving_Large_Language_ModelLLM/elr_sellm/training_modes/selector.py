"""S0 profile 选择器：单元组自选 A/B/C、就绪阻断、显式回退与审计。

选择规则（对齐方案 v1.1 §五）：
- 由 profile.selected_mode 或 `--mode` 显式选择，默认不隐式选任何模式；
- 前置不满足时返回结构化 blocked（effective_mode=None），不静默降级；
- 只有 profile 显式配置 fallback_policy（且允许回退）时，才可落到另一已就绪模式，
  并在 decision 与审计中记录 fallback_used/fallback_from/missing_requirements；
- 每次选择写入 <output_dir>/_audit/mode_selection.jsonl。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from .base import (
    ModeError, ModeNotFound, ModeNotReady, ModeReadiness, ModeSelectionError,
)
from .registry import ModeRegistry, create_default_registry
from .utils import append_jsonl, profile_hash

VALID_MODES = ("A", "B", "C")


@dataclass
class ModeSelection:
    unit_group_id: str
    requested_mode: str
    requested_by: str
    effective_mode: Optional[str]
    ready: bool
    profile_hash: str
    fallback_used: bool = False
    fallback_from: Optional[str] = None
    missing_requirements: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    readiness: Dict[str, Any] = field(default_factory=dict)
    fallback_readiness: Optional[Dict[str, Any]] = None
    env_snapshot: Dict[str, Any] = field(default_factory=dict)
    selected_at: float = field(default_factory=time.time)
    audit_path: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)

    def require_ready(self) -> "ModeSelection":
        if not self.ready or not self.effective_mode:
            raise ModeNotReady(self.requested_mode, self.missing_requirements)
        return self


def load_profile(path: str) -> dict:
    if not os.path.isfile(path):
        raise ModeSelectionError(f"profile 不存在: {path}")
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        raise ModeSelectionError(f"profile 解析失败: {e}") from e
    if not isinstance(data, dict):
        raise ModeSelectionError("profile 必须是 JSON 对象")
    return data


def validate_profile(profile: dict) -> None:
    if not isinstance(profile, dict):
        raise ModeSelectionError("profile 必须是对象")
    for key in ("profile_version", "unit_group_id", "selected_mode", "hardware", "output_dir"):
        if key not in profile or profile.get(key) in (None, ""):
            raise ModeSelectionError(f"profile 缺少必需字段: {key}")
    if profile["selected_mode"] not in VALID_MODES:
        raise ModeSelectionError("selected_mode 必须显式填写 A/B/C")
    if not isinstance(profile.get("hardware"), dict):
        raise ModeSelectionError("profile.hardware 必须是对象")
    if not isinstance(profile.get("output_dir"), str) or not profile["output_dir"].strip():
        raise ModeSelectionError("profile.output_dir 必须是非空字符串")


def probe_environment() -> dict:
    """本机最小环境探测；不伪造 GPU/教师/事实网关可用性。"""
    env: Dict[str, Any] = {
        "cpu_cores": os.cpu_count() or 0,
        "ram_gb": None,
        "gpu_count": 0,
        "distributed_backend": None,
        "teacher_backend_available": False,
        "fact_guard_available": False,
    }
    if sys.platform.startswith("win"):
        try:
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                env["ram_gb"] = round(stat.ullTotalPhys / (1024 ** 3), 1)
        except Exception:
            pass
    return env


def select_mode(profile: dict, registry: Optional[ModeRegistry] = None,
                requested_mode: Optional[str] = None,
                env: Optional[dict] = None,
                allow_fallback: bool = True,
                audit: bool = True) -> ModeSelection:
    registry = registry or create_default_registry()
    validate_profile(profile)
    p_hash = profile_hash(profile)
    env_snapshot = dict(env or {})
    if requested_mode is not None:
        if requested_mode not in VALID_MODES:
            raise ModeSelectionError(f"未知模式: {requested_mode}")
        initial = requested_mode
        requested_by = "cli_override"
    else:
        initial = profile["selected_mode"]
        requested_by = "profile"

    try:
        adapter = registry.get(initial)
    except ModeNotFound as e:
        raise ModeSelectionError(str(e)) from e
    readiness = adapter.check_ready(profile, env_snapshot)
    missing = list(readiness.missing_requirements)
    warnings = list(readiness.warnings)
    effective: Optional[str] = initial if readiness.ready else None
    fallback_used = False
    fallback_from: Optional[str] = None
    fallback_readiness: Optional[ModeReadiness] = None

    if not readiness.ready:
        policy = profile.get("fallback_policy", "none")
        policy = str(policy or "none").strip().upper()
        if policy not in ("NONE", ""):
            if policy not in VALID_MODES:
                warnings.append(f"fallback_policy 非法（{policy}），忽略回退")
            elif policy == initial:
                warnings.append("fallback_policy 与所选模式相同，忽略")
            elif allow_fallback:
                try:
                    fb_adapter = registry.get(policy)
                except ModeNotFound:
                    fb_adapter = None
                if fb_adapter is not None:
                    fallback_readiness = fb_adapter.check_ready(profile, env_snapshot)
                    if fallback_readiness.ready:
                        effective = policy
                        fallback_used = True
                        fallback_from = initial
                        warnings.append(
                            f"原模式 {initial} 未就绪，按 profile 显式 fallback_policy 回退至 {policy}")
                    else:
                        missing.extend(
                            [f"fallback {policy}: {m}" for m in fallback_readiness.missing_requirements])
                        warnings.append(
                            f"原模式 {initial} 未就绪，且显式回退 {policy} 也未就绪")
            else:
                warnings.append("allow_fallback=False，忽略 profile.fallback_policy")

    decision = ModeSelection(
        unit_group_id=profile["unit_group_id"],
        requested_mode=initial,
        requested_by=requested_by,
        effective_mode=effective,
        ready=bool(effective),
        profile_hash=p_hash,
        fallback_used=fallback_used,
        fallback_from=fallback_from,
        missing_requirements=missing,
        warnings=warnings,
        readiness=readiness.to_dict(),
        fallback_readiness=fallback_readiness.to_dict() if fallback_readiness else None,
        env_snapshot=env_snapshot,
    )
    if audit:
        audit_path = os.path.join(profile["output_dir"], "_audit", "mode_selection.jsonl")
        event = decision.to_dict()
        event["event"] = "mode_selected" if decision.ready else "mode_blocked"
        append_jsonl(audit_path, event)
        decision.audit_path = audit_path
    return decision


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="ELR-SELLM 训练模式 profile 选择与就绪检查（S0）")
    parser.add_argument("--profile", required=True, help="单元组 training_profile JSON 路径")
    parser.add_argument("--mode", choices=list(VALID_MODES) + ["auto"], default="auto",
                        help="auto=使用 profile.selected_mode；也可显式覆盖为 A/B/C")
    parser.add_argument("--no-fallback", action="store_true", help="禁止 profile 显式回退")
    parser.add_argument("--no-audit", action="store_true", help="不写选择审计（仅检查时用）")
    args = parser.parse_args(argv)
    try:
        profile = load_profile(args.profile)
        req = None if args.mode == "auto" else args.mode
        decision = select_mode(
            profile, requested_mode=req, env=probe_environment(),
            allow_fallback=not args.no_fallback, audit=not args.no_audit)
        print(json.dumps(decision.to_dict(), ensure_ascii=False, indent=2))
        return 0 if decision.ready else 1
    except ModeError as e:
        print(json.dumps({"ready": False, "error": str(e)}, ensure_ascii=False, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
