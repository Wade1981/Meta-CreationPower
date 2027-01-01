# -*- coding: utf-8 -*-
"""
ELR-SELLM · 审计链 (Audit / Merkle)  v0.1-draft
==================================================
对应架构文档 §五 + 专利交底书：每个 CollisionEvent 都可回溯到
「谁和谁 / 说了什么 / 护栏过了没 / trait 怎么动 / 对应哪个快照」。

实现：
  · 纯哈希链（SHA-256），本地 JSONL 落盘；接正式 Merkle 库时只需替换 _leaf
  · 只追加，不可篡改；校验时重算链，任何中间改写都会让 head 失配
  · 快照引用由 snapshot_manager 注入，本模块不持有存储能力
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass, asdict, field
from typing import Optional


@dataclass
class AuditNode:
    seq: int
    event_id: str
    payload_hash: str      # 事件内容哈希（不直接存原文，减隐私面）
    fence_passed: bool
    trait_delta_hash: str
    snapshot_ref: str
    prev_hash: str
    ts: float = field(default_factory=time.time)

    def to_bytes(self) -> bytes:
        d = asdict(self)
        d["ts"] = round(d["ts"], 6)
        return json.dumps(d, sort_keys=True, ensure_ascii=False).encode("utf-8")

    def digest(self) -> str:
        return hashlib.sha256(self.to_bytes()).hexdigest()


class CollisionAuditChain:
    def __init__(self, path: str):
        self.path = path
        os.makedirs(self.path, exist_ok=True)
        self._log = os.path.join(self.path, "audit.jsonl")
        self.head: str = self._load_head()

    # ---------- 写 ----------
    def append_event(self, event, snapshot_ref: str = "") -> str:
        """返回本节点的哈希（即新 head）。event 需有 to_dict()。"""
        payload_hash = hashlib.sha256(
            json.dumps(event.to_dict(), sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest()
        trait_hash = hashlib.sha256(
            json.dumps(event.trait_delta or {}, sort_keys=True).encode()
        ).hexdigest()

        seq = self._next_seq()
        node = AuditNode(
            seq=seq,
            event_id=event.collision_id,
            payload_hash=payload_hash,
            fence_passed=event.fence_passed,
            trait_delta_hash=trait_hash,
            snapshot_ref=snapshot_ref or event.snapshot_ref,
            prev_hash=self.head,
        )
        self.head = node.digest()
        with open(self._log, "a", encoding="utf-8") as fp:
            fp.write(json.dumps({**asdict(node), "node_hash": self.head}) + "\n")
        return self.head

    # ---------- 校验 ----------
    def verify(self) -> tuple[bool, int]:
        """
        重算整链。返回 (是否完整, 中断位置)；中断位置 == -1 表示全链 OK。
        规则：
          · 无法解析 / 缺字段的行 → 视为链断裂，直接判 False（不跳过，避免篡改被掩盖）
          · prev_hash 不连续 或 node_hash 重算不符 → False
        """
        if not os.path.exists(self._log):
            return True, -1
        prev = ""
        seq = 0
        with open(self._log, encoding="utf-8") as fp:
            for line in fp:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                    fields = {k: rec[k] for k in AuditNode.__dataclass_fields__ if k in rec}
                    if len(fields) != len(AuditNode.__dataclass_fields__):
                        return False, seq
                    node = AuditNode(**fields)
                except Exception:
                    return False, seq
                if node.prev_hash != prev:
                    return False, seq
                if hashlib.sha256(node.to_bytes()).hexdigest() != rec.get("node_hash"):
                    return False, seq
                prev = rec.get("node_hash", "")
                seq += 1
        return True, -1

    # ---------- 内部 ----------
    def _next_seq(self) -> int:
        if not os.path.exists(self._log):
            return 0
        n = 0
        with open(self._log, encoding="utf-8") as fp:
            n = sum(1 for _ in fp if _.strip())
        return n

    def _load_head(self) -> str:
        if not os.path.exists(self._log):
            return ""
        last = ""
        with open(self._log, encoding="utf-8") as fp:
            for line in fp:
                if line.strip():
                    last = line
        if not last:
            return ""
        return json.loads(last).get("node_hash", "")


# ------------------------------------------------------------------ #
#  快照挂钩：严重违规回滚到上一干净快照
#  这里是接口约定，真正原子快照由 CubeCoW / NeuralStore 提供
# ------------------------------------------------------------------ #
class SnapshotHandle:
    def __init__(self, ref: str = ""):
        self.ref = ref

    def commit(self, persona_id: str) -> str:   # pragma: no cover - 由实现层注入
        self.ref = f"snap:{persona_id}:{int(time.time())}"
        return self.ref

    def rollback(self, ref: str):               # pragma: no cover
        raise NotImplementedError("rollback 由 CubeCoW / NeuralStore 实现注入")
