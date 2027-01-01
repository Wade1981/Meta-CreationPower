# -*- coding: utf-8 -*-
"""
ESRA.2 — 内源退让与前进模型（ESRA）协议库持久化

依据：docs/deep_reasoning/ELR-SELLM_内源退让与前进模型.md（§6 协议层）
计划：docs/deep_reasoning/ESRA-内源退让与前进模型开发计划-20261018.md

职责：
  - ProtocolItem：协议项 (condition, preferred_module, confidence, evidence)
    condition = 六维特征区间 {feature: (lo, hi)} + 可选 mind_band（心境 certainty 带）
    evidence 按碳基伙伴分桶（§9.3 多伙伴隔离：伙伴间不互相污染协议证据）
  - ESRAProtocolStore：协议匹配 / 生长更新 / 原子写持久化 / 跨会话容错加载
    更新规则（§6.2）：成功 +0.1，证伪 −0.05，置信度钳制 [0,1]
    无证据不建协议（D-01：失败交互不生成新协议条目）

设计要点：
  - 纯标准库；原子写 tmp+fsync+replace（D.1 RuleStore 同模式），绝不抛异常出边界
  - 加载容错三态 + 显式 note（file_missing / corrupt / invalid_format / version_unsupported）
  - 版本字段 "esra2"，不匹配即拒绝
  - 落盘节流：每 save_every 次更新落一次盘（未到点 note=throttled）
  - 默认路径 <elr_sellm>/data/esra/protocol_store.json（__file__ 上溯两级，全相对）

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-10-18
"""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Tuple


_STORE_VERSION = "esra2"
_FEATURE_KEYS = ("uncert", "data", "prec", "novel", "exp", "trust")

# 更新规则（§6.2）
_CONF_GAIN = 0.1        # 协议被验证（任务成功）
_CONF_PENALTY = 0.05    # 协议被证伪（任务失败）
_CONF_INIT = 0.6        # 新协议初始置信度
_AUTO_BAND = 0.1        # 自动建协议时特征区间半宽


def _clamp01(v: Any) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0.0
    return 0.0 if f < 0.0 else (1.0 if f > 1.0 else f)


def _feature_value(features: Any, key: str) -> Optional[float]:
    """鸭式读取特征值：TaskFeatures 对象属性或 dict 键；缺失返回 None"""
    if features is None:
        return None
    if isinstance(features, dict):
        v = features.get(key)
    else:
        v = getattr(features, key, None)
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _mind_certainty(mind_state: Any) -> Optional[float]:
    """鸭式读取心境 certainty：对象属性 / dict 键；不可得返回 None"""
    if mind_state is None:
        return None
    v = mind_state.get("certainty") if isinstance(mind_state, dict) \
        else getattr(mind_state, "certainty", None)
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _band_of(certainty: float) -> str:
    if certainty >= 0.7:
        return "high"
    if certainty >= 0.4:
        return "mid"
    return "low"


@dataclass
class ProtocolItem:
    """
    协议项：(condition, mind_band) → preferred_module
    condition: {feature: (lo, hi)}，空 dict 表示通用协议（匹配任意特征）
    mind_band: None | "high" | "mid" | "low"（None 表示不约束心境）
    evidence: {partner_id: {"ok": n, "fail": n}}（按碳基伙伴分桶，§9.3）
    """
    protocol_id: str
    preferred_module: str
    confidence: float = _CONF_INIT
    condition: Dict[str, Tuple[float, float]] = field(default_factory=dict)
    mind_band: Optional[str] = None
    evidence: Dict[str, Dict[str, int]] = field(default_factory=dict)

    def matches(self, features: Any, mind_state: Any = None) -> bool:
        """特征区间全含 + 心境带匹配（mind_state 不可得时带约束放行）"""
        for key, bounds in self.condition.items():
            v = _feature_value(features, key)
            if v is None:
                return False
            try:
                lo, hi = float(bounds[0]), float(bounds[1])
            except (TypeError, ValueError, IndexError):
                return False
            if not (lo <= v <= hi):
                return False
        if self.mind_band is not None:
            cert = _mind_certainty(mind_state)
            if cert is not None and _band_of(cert) != self.mind_band:
                return False
        return True

    def record_evidence(self, partner_id: str, success: bool) -> None:
        bucket = self.evidence.setdefault(str(partner_id), {"ok": 0, "fail": 0})
        bucket["ok" if success else "fail"] += 1

    def as_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        # condition 的 tuple 区间转 list，保证 JSON 安全
        d["condition"] = {k: [float(v[0]), float(v[1])]
                          for k, v in self.condition.items()}
        return d

    @staticmethod
    def from_dict(d: Any) -> Optional["ProtocolItem"]:
        """容错反序列化；结构非法返回 None（绝不编造数据）"""
        if not isinstance(d, dict):
            return None
        pid = d.get("protocol_id")
        module = d.get("preferred_module")
        if not isinstance(pid, str) or not isinstance(module, str) or not module:
            return None
        cond: Dict[str, Tuple[float, float]] = {}
        raw_cond = d.get("condition") or {}
        if not isinstance(raw_cond, dict):
            return None
        for k, b in raw_cond.items():
            if k not in _FEATURE_KEYS:
                return None
            try:
                cond[k] = (_clamp01(b[0]), _clamp01(b[1]))
            except (TypeError, IndexError):
                return None
        band = d.get("mind_band")
        if band is not None and band not in ("high", "mid", "low"):
            return None
        ev: Dict[str, Dict[str, int]] = {}
        raw_ev = d.get("evidence") or {}
        if isinstance(raw_ev, dict):
            for partner, bucket in raw_ev.items():
                if not isinstance(bucket, dict):
                    continue
                try:
                    ev[str(partner)] = {
                        "ok": max(0, int(bucket.get("ok", 0))),
                        "fail": max(0, int(bucket.get("fail", 0))),
                    }
                except (TypeError, ValueError):
                    continue
        return ProtocolItem(
            protocol_id=pid,
            preferred_module=module,
            confidence=_clamp01(d.get("confidence", _CONF_INIT)),
            condition=cond,
            mind_band=band,
            evidence=ev)


class ESRAProtocolStore:
    """
    协议库：匹配 / 生长 / 原子写持久化 / 容错加载
    save_every: 每 N 次 update 自动落盘一次（0 = 关闭自动落盘，仅手动 save）
    """

    def __init__(self,
                 path: Optional[str] = None,
                 save_every: int = 10,
                 autoload: bool = True) -> None:
        if path is None:
            pkg_root = os.path.abspath(os.path.join(
                os.path.dirname(__file__), ".."))
            path = os.path.join(pkg_root, "data", "esra", "protocol_store.json")
        self.path = path
        self.save_every = max(0, int(save_every))
        self.protocols: List[ProtocolItem] = []
        self.last_load_note: str = ""
        self._updates_since_save = 0
        self._seq = 0
        if autoload:
            self.load()

    # ------------------------------------------------------------------
    # 匹配（供 ESRAController._match_protocol 鸭式调用）
    # ------------------------------------------------------------------

    def match(self, features: Any, mind_state: Any = None,
              partner_id: str = "default") -> Optional[ProtocolItem]:
        """返回置信度最高的匹配协议；无匹配返回 None"""
        best: Optional[ProtocolItem] = None
        for p in self.protocols:
            if not p.matches(features, mind_state):
                continue
            if best is None or p.confidence > best.confidence:
                best = p
        return best

    # ------------------------------------------------------------------
    # 生长更新（§6.2；兑现反馈驱动，ESRA.5 对接 feedback 回路）
    # ------------------------------------------------------------------

    def update(self,
               features: Any,
               module: str,
               success: bool,
               mind_state: Any = None,
               partner_id: str = "default") -> Dict[str, Any]:
        """
        成功：命中同模块协议 → conf +0.1；无命中 → 以当前特征自动建协议
        失败：命中同模块协议 → conf −0.05；无命中 → 不建协议（无证据不贴标签）
        """
        module = str(module) if module else ""
        if not module:
            return {"ok": False, "note": "empty_module"}

        hit = None
        for p in self.protocols:
            if p.preferred_module == module and p.matches(features, mind_state):
                if hit is None or p.confidence > hit.confidence:
                    hit = p

        if hit is not None:
            delta = _CONF_GAIN if success else -_CONF_PENALTY
            hit.confidence = _clamp01(hit.confidence + delta)
            hit.record_evidence(partner_id, success)
            note = "reinforced" if success else "weakened"
            pid = hit.protocol_id
        elif success:
            self._seq += 1
            cond: Dict[str, Tuple[float, float]] = {}
            for key in _FEATURE_KEYS:
                v = _feature_value(features, key)
                if v is None:
                    continue
                cond[key] = (_clamp01(v - _AUTO_BAND), _clamp01(v + _AUTO_BAND))
            cert = _mind_certainty(mind_state)
            item = ProtocolItem(
                protocol_id="proto_%05d" % self._seq,
                preferred_module=module,
                confidence=_CONF_INIT,
                condition=cond,
                mind_band=_band_of(cert) if cert is not None else None)
            item.record_evidence(partner_id, True)
            self.protocols.append(item)
            note = "created"
            pid = item.protocol_id
        else:
            return {"ok": True, "note": "no_evidence_no_create",
                    "protocol_id": None}

        self._updates_since_save += 1
        result = {"ok": True, "note": note, "protocol_id": pid}
        if self.save_every and self._updates_since_save >= self.save_every:
            result["save"] = self.save()
        else:
            result["save"] = {"ok": True, "note": "throttled"}
        return result

    # ------------------------------------------------------------------
    # 持久化（D.1 原子写模式；绝不抛异常出边界）
    # ------------------------------------------------------------------

    def save(self, path: Optional[str] = None) -> Dict[str, Any]:
        target = path or self.path
        tmp_path = None
        try:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            payload = {
                "version": _STORE_VERSION,
                "seq": self._seq,
                "protocols": [p.as_dict() for p in self.protocols],
            }
            fd, tmp_path = tempfile.mkstemp(
                prefix=".esra_proto_", suffix=".tmp",
                dir=os.path.dirname(target))
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, target)
            tmp_path = None
            self._updates_since_save = 0
            return {"ok": True, "path": target, "note": "saved"}
        except Exception as e:
            return {"ok": False, "path": target,
                    "note": "save_failed: %s: %s" % (type(e).__name__, e)}
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    def load(self, path: Optional[str] = None) -> Dict[str, Any]:
        target = path or self.path
        self.protocols = []
        if not os.path.exists(target):
            self.last_load_note = "file_missing"
            return {"ok": True, "note": "file_missing", "count": 0}
        try:
            with open(target, "r", encoding="utf-8") as f:
                payload = json.load(f)
        except Exception as e:
            self.last_load_note = "corrupt: %s" % type(e).__name__
            return {"ok": False, "note": self.last_load_note, "count": 0}
        if not isinstance(payload, dict):
            self.last_load_note = "invalid_format: not_a_dict"
            return {"ok": False, "note": self.last_load_note, "count": 0}
        if payload.get("version") != _STORE_VERSION:
            self.last_load_note = "version_unsupported"
            return {"ok": False, "note": "version_unsupported", "count": 0}
        raw_list = payload.get("protocols")
        if not isinstance(raw_list, list):
            self.last_load_note = "invalid_format: protocols_not_list"
            return {"ok": False, "note": self.last_load_note, "count": 0}
        items: List[ProtocolItem] = []
        for d in raw_list:
            item = ProtocolItem.from_dict(d)
            if item is not None:
                items.append(item)
        try:
            self._seq = max(int(payload.get("seq", 0)), len(items))
        except (TypeError, ValueError):
            self._seq = len(items)
        self.protocols = items
        self.last_load_note = "loaded"
        return {"ok": True, "note": "loaded", "count": len(items)}

    # ------------------------------------------------------------------
    # 回显
    # ------------------------------------------------------------------

    def get_summary(self) -> Dict[str, Any]:
        return {
            "path": self.path,
            "protocol_count": len(self.protocols),
            "seq": self._seq,
            "last_load_note": self.last_load_note,
            "updates_since_save": self._updates_since_save,
            "confidences": {p.protocol_id: round(p.confidence, 4)
                            for p in self.protocols},
        }


# ---------------------------------------------------------------------------
# 自测（临时目录，不触碰 data 运行期目录）
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import shutil
    import sys
    sys.path.insert(0, os.path.abspath(os.path.join(
        os.path.dirname(__file__), "..", "..")))

    tmp = tempfile.mkdtemp(prefix="esra_proto_selftest_")
    try:
        store = ESRAProtocolStore(path=os.path.join(tmp, "p.json"), save_every=1)
        assert store.last_load_note == "file_missing"

        f = {"uncert": 0.8, "data": 0.2, "prec": 0.3,
             "novel": 0.6, "exp": 0.1, "trust": 0.9}
        r1 = store.update(f, "M_int", True)
        assert r1["note"] == "created" and r1["save"]["ok"]
        hit = store.match(f)
        assert hit is not None and hit.preferred_module == "M_int"
        assert abs(hit.confidence - _CONF_INIT) < 1e-9

        r2 = store.update(f, "M_int", True)
        assert r2["note"] == "reinforced"
        assert abs(hit.confidence - (_CONF_INIT + _CONF_GAIN)) < 1e-9

        r3 = store.update(f, "M_int", False)
        assert r3["note"] == "weakened"

        r4 = store.update(f, "M_sym", False)
        assert r4["note"] == "no_evidence_no_create"

        # 跨会话恢复
        store2 = ESRAProtocolStore(path=os.path.join(tmp, "p.json"))
        assert store2.last_load_note == "loaded"
        assert len(store2.protocols) == 1
        print("跨会话恢复:", store2.get_summary()["confidences"])
        print("ESRA.2 esra_protocol_store 自测通过")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
