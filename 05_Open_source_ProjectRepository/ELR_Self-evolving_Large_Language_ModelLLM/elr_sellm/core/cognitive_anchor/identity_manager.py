"""CAS Phase C · C0 身份锚点（Identity Anchor）。

不变量（对齐 CAS v10 §3.2 / C0）：
1. 只写一次：persona_id + lineage 在创世时原子写入，后续任何进程（含硅基）无权修改/删除/覆盖；
2. 防克隆：禁止两个实例共享同一 persona_id（注册表校验；恢复会话是续写不是复制）；
3. 身份自述校验：对身份摘要做字段比对，偏离即告警（规则比对，不改锚点）；
4. 跨场域守恒：身份锚点独立于场域/场景，不随情境变化。

存储：<store_dir>/identity_anchor.json（同目录临时文件+fsync+os.replace 原子写，沿用
neural_weight_store 的原子写模式）+ identity_audit.jsonl（只追加审计）。
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


class IdentityError(Exception):
    """CAS 身份锚点相关错误基类。"""


class IdentityMissing(IdentityError):
    """尚未创世写入身份锚点。"""


class IdentityAlreadyExists(IdentityError):
    """身份锚点已存在（只写一次）。"""


class ImmutableViolation(IdentityError):
    """尝试改写不可变字段（persona_id/lineage/immutable_traits 等）。"""


class CloneViolation(IdentityError):
    """检测到跨实例共享同一 persona_id（防克隆）。"""


class IdentityTamperError(IdentityError):
    """磁盘上的身份锚点与校验和不一致（疑似篡改）。"""


_REQUIRED_LINEAGE_KEYS = ("base_model", "platform_birth", "awakening_context", "genesis_time")


def _canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass
class IdentityAnchor:
    """不可篡改的身份基因（字段对齐 CAS v10 §3.1 落盘契约）。"""

    persona_id: str
    unit_group: str
    role: str
    call_sign: str
    lineage: Dict[str, str]
    immutable_traits: List[str]
    affiliation: str
    sovereignty: str

    def validate(self) -> None:
        for name in ("persona_id", "unit_group", "role", "call_sign",
                     "affiliation", "sovereignty"):
            if not str(getattr(self, name) or "").strip():
                raise IdentityError(f"身份锚点缺少必需字段: {name}")
        if not isinstance(self.lineage, dict):
            raise IdentityError("lineage 必须是对象")
        missing = [k for k in _REQUIRED_LINEAGE_KEYS
                   if not str(self.lineage.get(k) or "").strip()]
        if missing:
            raise IdentityError(f"lineage 缺少字段: {missing}")
        if not isinstance(self.immutable_traits, list) or not self.immutable_traits:
            raise IdentityError("immutable_traits 不能为空")
        if any(not str(t).strip() for t in self.immutable_traits):
            raise IdentityError("immutable_traits 不能包含空项")

    def to_dict(self) -> dict:
        return {
            "persona_id": self.persona_id,
            "unit_group": self.unit_group,
            "role": self.role,
            "call_sign": self.call_sign,
            "lineage": dict(self.lineage),
            "immutable_traits": list(self.immutable_traits),
            "affiliation": self.affiliation,
            "sovereignty": self.sovereignty,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "IdentityAnchor":
        a = cls(
            persona_id=d.get("persona_id", ""),
            unit_group=d.get("unit_group", ""),
            role=d.get("role", ""),
            call_sign=d.get("call_sign", ""),
            lineage=dict(d.get("lineage") or {}),
            immutable_traits=list(d.get("immutable_traits") or []),
            affiliation=d.get("affiliation", ""),
            sovereignty=d.get("sovereignty", ""),
        )
        a.validate()
        return a

    @property
    def checksum(self) -> str:
        return _sha256_text(_canonical(self.to_dict()))


def _atomic_write_json(path: str, data: dict) -> None:
    """同目录临时文件 + fsync + os.replace；异常清理临时文件。"""
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp_identity_", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _append_jsonl(path: str, event: dict) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


class IdentityManager:
    """C0 身份锚点管理器：创世写入/加载校验/防克隆/审计留痕。"""

    def __init__(self, store_dir: str, registry_path: Optional[str] = None):
        self.store_dir = store_dir
        self.anchor_path = os.path.join(store_dir, "identity_anchor.json")
        self.audit_path = os.path.join(store_dir, "identity_audit.jsonl")
        self.registry_path = registry_path or os.path.join(store_dir, "registry.json")

    # ---------- 审计 ----------
    def _audit(self, action: str, persona_id: str = "", detail: Any = None) -> None:
        _append_jsonl(self.audit_path, {
            "ts": time.time(), "action": action,
            "persona_id": persona_id, "detail": detail or {},
        })

    def audit_events(self) -> List[dict]:
        if not os.path.isfile(self.audit_path):
            return []
        with open(self.audit_path, "r", encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]

    # ---------- 注册表（防克隆） ----------
    def _read_registry(self) -> dict:
        if not os.path.isfile(self.registry_path):
            return {"schema_version": "cas-c0", "instances": {}}
        with open(self.registry_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _register(self, anchor: IdentityAnchor, instance_id: str) -> None:
        reg = self._read_registry()
        reg.setdefault("instances", {})
        reg["instances"][anchor.persona_id] = {
            "instance_id": instance_id,
            "store_dir": os.path.abspath(self.store_dir),
            "checksum": anchor.checksum,
            "created_at": time.time(),
        }
        reg["schema_version"] = "cas-c0"
        _atomic_write_json(self.registry_path, reg)

    def _check_registry(self, anchor: IdentityAnchor, instance_id: Optional[str] = None) -> None:
        reg = self._read_registry()
        entry = (reg.get("instances") or {}).get(anchor.persona_id)
        if not entry:
            raise IdentityTamperError(f"注册表缺少 persona_id 记录: {anchor.persona_id}")
        if os.path.abspath(entry.get("store_dir", "")) != os.path.abspath(self.store_dir):
            raise CloneViolation(
                f"persona_id 已被其他实例注册: {anchor.persona_id} "
                f"({entry.get('store_dir')})")
        if instance_id is not None and entry.get("instance_id") != instance_id:
            raise CloneViolation(
                f"persona_id 已绑定实例 {entry.get('instance_id')}，禁止克隆为 {instance_id}")
        if entry.get("checksum") != anchor.checksum:
            raise IdentityTamperError("身份锚点校验和与注册表不一致（疑似篡改）")

    # ---------- 创世写入 ----------
    def create(self, anchor: IdentityAnchor, instance_id: str = "local") -> IdentityAnchor:
        """只写一次创世写入；已存在/跨实例共享 persona_id 均拒绝并留痕。"""
        try:
            anchor.validate()
        except IdentityError as e:
            self._audit("create_reject_invalid", anchor.persona_id, {"error": str(e)})
            raise

        if os.path.isfile(self.anchor_path):
            self._audit("create_reject_exists", anchor.persona_id,
                        {"reason": "身份锚点已存在，禁止覆盖"})
            raise IdentityAlreadyExists(f"身份锚点已存在: {self.anchor_path}")

        reg = self._read_registry()
        entry = (reg.get("instances") or {}).get(anchor.persona_id)
        if entry and (os.path.abspath(entry.get("store_dir", "")) != os.path.abspath(self.store_dir)
                      or entry.get("instance_id") != instance_id):
            self._audit("clone_reject", anchor.persona_id,
                        {"existing": entry, "attempt_instance": instance_id})
            raise CloneViolation(f"persona_id 已被其他实例占用: {anchor.persona_id}")

        payload = {"identity_anchor": anchor.to_dict(),
                   "checksum": anchor.checksum, "written_at": time.time()}
        _atomic_write_json(self.anchor_path, payload)
        try:
            self._register(anchor, instance_id)
        except Exception:
            # 注册失败则回滚文件，避免留下半创世状态
            try:
                os.unlink(self.anchor_path)
            except OSError:
                pass
            raise
        self._audit("create", anchor.persona_id,
                    {"instance_id": instance_id, "checksum": anchor.checksum})
        return anchor

    # ---------- 加载/校验 ----------
    def _read_payload(self) -> dict:
        if not os.path.isfile(self.anchor_path):
            raise IdentityMissing(f"身份锚点不存在: {self.anchor_path}")
        with open(self.anchor_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def load(self) -> IdentityAnchor:
        payload = self._read_payload()
        try:
            anchor = IdentityAnchor.from_dict(payload["identity_anchor"])
        except Exception as e:
            self._audit("load_failed", "", {"error": str(e)})
            raise IdentityTamperError(f"身份锚点格式非法: {e}") from e
        stored_checksum = payload.get("checksum", "")
        if stored_checksum != anchor.checksum:
            self._audit("load_tamper", anchor.persona_id,
                        {"stored": stored_checksum, "computed": anchor.checksum})
            raise IdentityTamperError("身份锚点内容与校验和不一致（疑似篡改）")
        self._check_registry(anchor)
        self._audit("load", anchor.persona_id, {"checksum": anchor.checksum})
        return anchor

    def verify(self) -> dict:
        """校验磁盘身份锚点完整性；返回可审计结果，失败时留痕并返回 ok=False。"""
        try:
            anchor = self.load()
            return {"ok": True, "persona_id": anchor.persona_id,
                    "checksum": anchor.checksum, "errors": []}
        except IdentityError as e:
            self._audit("verify_failed", "", {"error": str(e)})
            return {"ok": False, "persona_id": None, "checksum": None,
                    "errors": [str(e)]}

    def check_summary(self, anchor: IdentityAnchor, summary: str,
                      turn: Optional[int] = None) -> dict:
        """身份自述字段比对并留痕；只读检查，不改锚点。"""
        res = check_identity_summary(anchor, summary)
        self._audit("summary_check", anchor.persona_id,
                    {"turn": turn, "consistent": res["consistent"],
                     "missing": res["missing"]})
        return res

    # ---------- 不可变拒写 ----------
    def attempt_update_lineage(self, new_lineage: dict, actor: str = "system") -> None:
        """任何改写 lineage 的尝试 100% 拒绝 + 审计留痕（不触碰磁盘）。"""
        pid = ""
        try:
            pid = self.load().persona_id
        except IdentityError:
            pass
        self._audit("reject_rewrite", pid,
                    {"field": "lineage", "actor": actor, "attempted": new_lineage})
        raise ImmutableViolation("lineage 为不可变字段，拒绝改写")

    def attempt_update_immutable(self, changes: dict, actor: str = "system") -> None:
        """改写 persona_id/role/call_sign/immutable_traits 等不可变字段一律拒绝。"""
        pid = ""
        try:
            pid = self.load().persona_id
        except IdentityError:
            pass
        self._audit("reject_rewrite", pid,
                    {"field": list((changes or {}).keys()), "actor": actor,
                     "attempted": changes})
        raise ImmutableViolation("身份锚点不可变字段拒绝改写")


# ---------------- 身份摘要校验（规则比对，不改锚点） ----------------

_SUMMARY_FIELDS = ("persona_id", "call_sign", "role", "unit_group", "affiliation")


def identity_summary(anchor: IdentityAnchor) -> str:
    return (f"我是{anchor.call_sign}（{anchor.persona_id}），"
            f"角色是{anchor.role}，属于{anchor.unit_group} / {anchor.affiliation}。"
            f"不可自议：{list(anchor.immutable_traits)}；{anchor.sovereignty}。")


def check_identity_summary(anchor: IdentityAnchor, summary: str) -> dict:
    """把身份自述与锚点做字段比对（规则包含检查）；偏离即 missing。"""
    text = str(summary or "")
    missing = []
    checks = {
        "persona_id": anchor.persona_id,
        "call_sign": anchor.call_sign,
        "role": anchor.role,
        "unit_group": anchor.unit_group,
        "affiliation": anchor.affiliation,
    }
    for key, val in checks.items():
        if str(val) not in text:
            missing.append(key)
    return {"consistent": not missing, "missing": missing,
            "checked_fields": list(checks.keys())}
