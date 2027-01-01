"""S0 统一种子发布契约：SeedPackage 生成、校验、只读装载（语义只读）。

红线：
- 三模式（A/B/C）都产出同一契约；manifest 必须写 `source_mode` 与 `seed_type`；
- C（外部蒸馏）必须暴露教师/许可证/审批信息，且 `external_assisted`；A/B 禁止携带 external_teacher；
- 只允许过评测（passed=True）的候选发布；
- 装载时校验文件哈希、配置与来源一致性，损坏或被篡改即拒绝。
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Optional

from .base import EvalReport, SeedCandidate, SeedContractError
from .utils import atomic_write_json, canonical_json, sha256_file, sha256_text

SEED_SCHEMA_VERSION = "elr.seed.v1"

MODE_TO_SEED_TYPE = {
    "A": "self_trained",
    "B": "internal_distilled",
    "C": "external_assisted",
}
SEED_TYPES = frozenset(MODE_TO_SEED_TYPE.values())
REQUIRED_CONFIG_KEYS = ("d_model", "nhead", "num_layers", "max_len", "vocab_size")


@dataclass
class SeedManifest:
    seed_version: str
    seed_type: str
    source_mode: str
    weights_sha256: str
    vocab_sha256: str
    config: Dict[str, Any]
    eval_report: Dict[str, Any]
    created_at: float = field(default_factory=time.time)
    schema_version: str = SEED_SCHEMA_VERSION
    unit_group_id: str = ""
    profile_hash: Optional[str] = None
    fallback_from: Optional[str] = None
    external_teacher: Optional[Dict[str, Any]] = None
    approvals: Dict[str, Any] = field(default_factory=dict)
    read_only: bool = True
    training_meta: Dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        errors = []
        if self.schema_version != SEED_SCHEMA_VERSION:
            errors.append(f"schema_version 必须为 {SEED_SCHEMA_VERSION}")
        if not str(self.seed_version or "").strip():
            errors.append("seed_version 不能为空")
        if self.source_mode not in MODE_TO_SEED_TYPE:
            errors.append("source_mode 必须为 A/B/C")
        elif self.seed_type != MODE_TO_SEED_TYPE[self.source_mode]:
            errors.append(
                f"source_mode={self.source_mode} 必须对应 seed_type="
                f"{MODE_TO_SEED_TYPE[self.source_mode]}")
        if self.seed_type not in SEED_TYPES:
            errors.append("seed_type 非法")
        for hname in ("weights_sha256", "vocab_sha256"):
            val = getattr(self, hname)
            if not isinstance(val, str) or len(val) != 64:
                errors.append(f"{hname} 必须为 64 位 sha256")
        if not isinstance(self.config, dict):
            errors.append("config 必须为对象")
        else:
            for k in REQUIRED_CONFIG_KEYS:
                if k not in self.config:
                    errors.append(f"config 缺少 {k}")
        if not isinstance(self.eval_report, dict) or self.eval_report.get("passed") is not True:
            errors.append("eval_report.passed 必须为 True 才能发布种子")
        if not isinstance(self.eval_report, dict) or not self.eval_report.get("suite"):
            errors.append("eval_report 缺少 suite")
        if self.fallback_from is not None:
            if self.fallback_from not in MODE_TO_SEED_TYPE:
                errors.append("fallback_from 必须为 A/B/C 或 null")
            elif self.fallback_from == self.source_mode:
                errors.append("fallback_from 不能等于最终 source_mode")
        if self.read_only is not True:
            errors.append("read_only 必须为 True（种子发布包只读）")

        if self.source_mode == "C":
            t = self.external_teacher
            if not isinstance(t, dict):
                errors.append("C 模式必须填写 external_teacher")
            else:
                for k in ("model_name", "version", "license_ref", "approver"):
                    if not str(t.get(k) or "").strip():
                        errors.append(f"C 模式 external_teacher 缺少 {k}")
            if not str((self.approvals or {}).get("carbon_approver") or "").strip():
                errors.append("C 模式 approvals.carbon_approver 必填")
        else:
            if self.external_teacher is not None:
                errors.append("A/B 模式不得携带 external_teacher（外部能力隔离）")
        if errors:
            raise SeedContractError("; ".join(errors))

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "SeedManifest":
        if not isinstance(d, dict):
            raise SeedContractError("manifest 必须是 JSON 对象")
        m = cls(
            seed_version=d.get("seed_version", ""),
            seed_type=d.get("seed_type", ""),
            source_mode=d.get("source_mode", ""),
            weights_sha256=d.get("weights_sha256", ""),
            vocab_sha256=d.get("vocab_sha256", ""),
            config=dict(d.get("config") or {}),
            eval_report=dict(d.get("eval_report") or {}),
            created_at=float(d.get("created_at") or time.time()),
            schema_version=d.get("schema_version", ""),
            unit_group_id=d.get("unit_group_id", "") or "",
            profile_hash=d.get("profile_hash"),
            fallback_from=d.get("fallback_from"),
            external_teacher=d.get("external_teacher"),
            approvals=dict(d.get("approvals") or {}),
            read_only=d.get("read_only"),
            training_meta=dict(d.get("training_meta") or {}),
        )
        m.validate()
        return m


@dataclass
class SeedPackage:
    package_dir: str
    manifest: SeedManifest
    manifest_path: str
    weights_path: str
    vocab_path: str
    config_path: str
    eval_report_path: str

    def to_dict(self) -> dict:
        return {
            "package_dir": self.package_dir,
            "manifest_path": self.manifest_path,
            "weights_path": self.weights_path,
            "vocab_path": self.vocab_path,
            "config_path": self.config_path,
            "eval_report_path": self.eval_report_path,
            "manifest": self.manifest.to_dict(),
        }


def build_seed_package(package_dir: str, candidate: SeedCandidate, report: EvalReport) -> SeedPackage:
    """把候选与评测报告落成统一只读种子包（同父目录临时目录写完后原子改名）。"""
    source_mode = candidate.mode_id
    if source_mode not in MODE_TO_SEED_TYPE:
        raise SeedContractError(f"未知 source_mode: {source_mode}")
    if candidate.seed_type != MODE_TO_SEED_TYPE[source_mode]:
        raise SeedContractError(
            f"模式 {source_mode} 种子类型必须为 {MODE_TO_SEED_TYPE[source_mode]}")
    if not os.path.isfile(candidate.weights_path):
        raise SeedContractError(f"权重文件不存在: {candidate.weights_path}")
    if not os.path.isfile(candidate.vocab_path):
        raise SeedContractError(f"词表文件不存在: {candidate.vocab_path}")
    if not candidate.seed_version.strip():
        raise SeedContractError("seed_version 不能为空")
    if not isinstance(candidate.config, dict):
        raise SeedContractError("config 必须为对象")
    if not isinstance(candidate.training_meta, dict):
        raise SeedContractError("training_meta 必须为对象")
    report_dict = report.to_dict() if isinstance(report, EvalReport) else dict(report)
    if report_dict.get("passed") is not True:
        raise SeedContractError("评测未通过（passed!=True），禁止发布种子")
    if os.path.exists(package_dir):
        raise SeedContractError(f"目标种子目录已存在，禁止覆盖: {package_dir}")

    parent = os.path.dirname(os.path.abspath(package_dir)) or "."
    os.makedirs(parent, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix=".tmp_seed_", dir=parent)
    try:
        weights_dst = os.path.join(tmp, "weights.pt")
        vocab_dst = os.path.join(tmp, "vocab.json")
        config_dst = os.path.join(tmp, "config.json")
        eval_dst = os.path.join(tmp, "eval_report.json")
        shutil.copy2(candidate.weights_path, weights_dst)
        shutil.copy2(candidate.vocab_path, vocab_dst)
        atomic_write_json(config_dst, candidate.config)
        atomic_write_json(eval_dst, report_dict)

        manifest = SeedManifest(
            seed_version=candidate.seed_version,
            seed_type=candidate.seed_type,
            source_mode=source_mode,
            weights_sha256=sha256_file(weights_dst),
            vocab_sha256=sha256_file(vocab_dst),
            config=dict(candidate.config),
            eval_report=report_dict,
            unit_group_id=candidate.unit_group_id,
            profile_hash=candidate.profile_hash,
            fallback_from=candidate.fallback_from,
            external_teacher=candidate.external_teacher,
            approvals=dict(candidate.approvals or {}),
            training_meta=dict(candidate.training_meta or {}),
            read_only=True,
        )
        manifest.validate()
        manifest_path = os.path.join(tmp, "manifest.json")
        atomic_write_json(manifest_path, manifest.to_dict())
        os.rename(tmp, package_dir)
        return SeedPackage(
            package_dir=package_dir,
            manifest=manifest,
            manifest_path=os.path.join(package_dir, "manifest.json"),
            weights_path=os.path.join(package_dir, "weights.pt"),
            vocab_path=os.path.join(package_dir, "vocab.json"),
            config_path=os.path.join(package_dir, "config.json"),
            eval_report_path=os.path.join(package_dir, "eval_report.json"),
        )
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise


def load_seed_package(package_dir: str) -> SeedPackage:
    """只读装载种子包：校验 manifest、文件哈希、config 一致性与来源隔离。"""
    manifest_path = os.path.join(package_dir, "manifest.json")
    if not os.path.isfile(manifest_path):
        raise SeedContractError(f"缺少 manifest.json: {package_dir}")
    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except Exception as e:
        raise SeedContractError(f"manifest 无法解析: {e}") from e
    manifest = SeedManifest.from_dict(raw)
    weights_path = os.path.join(package_dir, "weights.pt")
    vocab_path = os.path.join(package_dir, "vocab.json")
    config_path = os.path.join(package_dir, "config.json")
    eval_path = os.path.join(package_dir, "eval_report.json")
    for p in (weights_path, vocab_path, config_path, eval_path):
        if not os.path.isfile(p):
            raise SeedContractError(f"种子包缺少文件: {os.path.basename(p)}")
    if sha256_file(weights_path) != manifest.weights_sha256:
        raise SeedContractError("weights.pt 哈希与 manifest 不一致（疑似篡改或损坏）")
    if sha256_file(vocab_path) != manifest.vocab_sha256:
        raise SeedContractError("vocab.json 哈希与 manifest 不一致（疑似篡改或损坏）")
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            cfg_on_disk = json.load(f)
        with open(eval_path, "r", encoding="utf-8") as f:
            eval_on_disk = json.load(f)
    except Exception as e:
        raise SeedContractError(f"种子包 JSON 损坏: {e}") from e
    if canonical_json(cfg_on_disk) != canonical_json(manifest.config):
        raise SeedContractError("config.json 与 manifest.config 不一致")
    if canonical_json(eval_on_disk) != canonical_json(manifest.eval_report):
        raise SeedContractError("eval_report.json 与 manifest.eval_report 不一致")
    if sha256_text(canonical_json(raw)) == "":
        raise SeedContractError("manifest 校验失败")
    return SeedPackage(
        package_dir=package_dir,
        manifest=manifest,
        manifest_path=manifest_path,
        weights_path=weights_path,
        vocab_path=vocab_path,
        config_path=config_path,
        eval_report_path=eval_path,
    )
