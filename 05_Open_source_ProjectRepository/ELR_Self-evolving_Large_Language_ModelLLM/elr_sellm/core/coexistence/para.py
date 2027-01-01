"""P4 PARA-ELR 异向逻辑共存模型（纯规则、纯本地、无外部依赖）。

纪律（来自 PARA-ELR 文档）：
- 逻辑身份卡永生：只追加事件、不删除；隔离状态 quarantined 可查、附理由；
- V/A/R 三维各自独立，不相加、不平均；偏低只标注、不删除；
- 两条逻辑相遇先分类再决定是否仲裁；只有 ④ 真冲突进仲裁队列；
- 裁决权归碳基，硅基卡不得以发明人署名；硅基异向逻辑需带元认知自证摘要；
- 仲裁留痕：保留败方完整逻辑卡并进入反例池。
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .. import cognitive_contract as cc

_RELATION_INFO = {
    "same_origin_divergence": {
        "label": "同源分歧", "action": "并行保留，标“规则分支”", "coexist": True,
    },
    "inter_layer_projection": {
        "label": "层间投影", "action": "不构成冲突，建立映射边", "coexist": True,
    },
    "field_variation": {
        "label": "场域变异", "action": "各自绑定场域适配器", "coexist": True,
    },
    "true_conflict": {
        "label": "真冲突", "action": "进入仲裁队列，碳基裁定", "coexist": False,
    },
    "complementary_synergy": {
        "label": "互补增效", "action": "生成双峰逻辑节点，不消解任何一方", "coexist": True,
    },
}

_LOW_ACTIONS = {"V": "标注“证据薄弱”，不删除", "A": "触发补链提示", "R": "退回场域重标，不判错"}
_NEG_CHARS = "不未无非没莫勿"
_ACCEPTANCE_VALUES = cc.LOGIC_ACCEPTANCE


def relation_label(code: str) -> str:
    return _RELATION_INFO.get(code, {}).get("label", code)


def relation_action(code: str) -> str:
    return _RELATION_INFO.get(code, {}).get("action", "")


def _next_id(prefix: str, existing: List[str]) -> str:
    date = time.strftime("%Y%m%d")
    base = f"{prefix}-{date}-"
    nums = []
    for x in existing:
        if isinstance(x, str) and x.startswith(base):
            try:
                nums.append(int(x[len(base):]))
            except ValueError:
                pass
    return f"{base}{max(nums) + 1 if nums else 1:04d}"


@dataclass
class LogicCard:
    logic_id: str
    holder: str
    holder_type: str                 # carbon / silicon
    axiom_layer: str                 # 本体论 / 结构论 / 行为论 / 工程论
    field: str
    stance: str                      # 探伤 / 辩护 / 回避
    claims: List[str]
    evidence_level: str              # 事实层 / 推断层 / 观点层 / 价值层
    confidence: float
    V: float
    A: float
    R: float
    acceptance: str = "pending"      # pending / accepted / quarantined / superseded
    relations: List[dict] = field(default_factory=list)
    metacognition: str = ""          # 硅基异向逻辑必填：为什么这么想的路径摘要
    boundary: str = ""               # 适用边界
    created_at: float = field(default_factory=time.time)

    def __post_init__(self) -> None:
        if self.holder_type not in ("carbon", "silicon"):
            raise ValueError(f"holder_type 非法: {self.holder_type!r}")
        if self.holder_type == "silicon":
            if "发明人" in self.holder:
                raise ValueError("硅基逻辑卡不得以“发明人”署名")
            if "non-inventor" not in self.holder:
                self.holder = f"{self.holder} (silicon, non-inventor)"
            if not str(self.metacognition or "").strip():
                raise ValueError("硅基异向逻辑必须提供元认知自证摘要（metacognition）")
        self.claims = [str(c).strip() for c in (self.claims or []) if str(c).strip()]
        self.validate()

    def validate(self) -> None:
        if not self.logic_id or not self.holder or not self.field or not self.axiom_layer:
            raise ValueError("逻辑卡缺少必需字段（logic_id/holder/field/axiom_layer）")
        if not self.claims:
            raise ValueError("逻辑卡至少需要一条 claims")
        if self.acceptance not in _ACCEPTANCE_VALUES:
            raise ValueError(f"acceptance 非法: {self.acceptance!r}")
        for name in ("V", "A", "R"):
            v = getattr(self, name)
            if not isinstance(v, (int, float)) or not (0.0 <= float(v) <= 1.0):
                raise ValueError(f"{name} 必须在 0..1: {v!r}")
        if not (0.0 <= float(self.confidence) <= 1.0):
            raise ValueError("confidence 必须在 0..1")

    @property
    def acceptance_score(self) -> float:
        return float(_ACCEPTANCE_VALUES.get(self.acceptance, 0.0))

    def to_dict(self) -> dict:
        return {
            "logic_id": self.logic_id, "holder": self.holder,
            "holder_type": self.holder_type, "axiom_layer": self.axiom_layer,
            "field": self.field, "stance": self.stance,
            "claims": list(self.claims), "evidence_level": self.evidence_level,
            "confidence": self.confidence, "V": self.V, "A": self.A, "R": self.R,
            "acceptance": self.acceptance, "relations": list(self.relations),
            "metacognition": self.metacognition, "boundary": self.boundary,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "LogicCard":
        return cls(
            logic_id=d["logic_id"], holder=d["holder"],
            holder_type=d.get("holder_type", "carbon"),
            axiom_layer=d.get("axiom_layer", ""), field=d.get("field", ""),
            stance=d.get("stance", ""), claims=list(d.get("claims") or []),
            evidence_level=d.get("evidence_level", ""),
            confidence=float(d.get("confidence", 0.0)),
            V=float(d.get("V", 0.0)), A=float(d.get("A", 0.0)),
            R=float(d.get("R", 0.0)), acceptance=d.get("acceptance", "pending"),
            relations=list(d.get("relations") or []),
            metacognition=d.get("metacognition", ""),
            boundary=d.get("boundary", ""),
            created_at=float(d.get("created_at", 0.0)),
        )


def vara_annotations(card: LogicCard) -> List[dict]:
    """闸门1：V/A/R 偏低只标注，不删除、不加总。"""
    notes = []
    for name in ("V", "A", "R"):
        val = float(getattr(card, name))
        if val < 0.5:
            notes.append({"dimension": name, "value": val,
                          "annotation": _LOW_ACTIONS[name], "deleted": False})
    return notes


def _bigrams(text: str) -> set:
    han = [c for c in str(text or "") if "\u4e00" <= c <= "\u9fff"]
    return {han[i] + han[i + 1] for i in range(len(han) - 1)}


def _neg_core(s: str) -> str:
    core = s.replace("并非", "")
    for neg, pos in (
        ("无效", "有效"), ("不可用", "可用"), ("不可靠", "可靠"),
        ("未过期", "过期"), ("没考虑", "考虑"), ("不支持", "支持"),
        ("不同意", "同意"), ("不一致", "一致"), ("不相同", "相同"),
        ("不是", "是"), ("不对", "对"),
    ):
        core = core.replace(neg, pos)
    for ch in _NEG_CHARS:
        core = core.replace(ch, "")
    return re.sub(r"[\s，,。；;：:！？!?”\"'（）()]", "", core)


def _neg_count(s: str) -> int:
    return sum(s.count(ch) for ch in _NEG_CHARS) + s.count("并非")


def _claims_conflict(a_claims: List[str], b_claims: List[str]) -> Optional[Tuple[str, str]]:
    for ca in a_claims:
        na, core_a = _neg_count(ca), _neg_core(ca)
        if len(core_a) < 2:
            continue
        for cb in b_claims:
            core_b = _neg_core(cb)
            if core_a == core_b and len(core_b) >= 2 and (na > 0) != (_neg_count(cb) > 0):
                return ca, cb
    return None


def _claim_overlap(a_claims: List[str], b_claims: List[str]) -> int:
    best = 0
    for ca in a_claims:
        ba = _bigrams(ca)
        for cb in b_claims:
            best = max(best, len(ba & _bigrams(cb)))
    return best


@dataclass
class RelationResult:
    relation: str
    label: str
    action: str
    reason: str
    coexist: bool
    arbitration: bool
    a_id: str = ""
    b_id: str = ""

    def to_dict(self) -> dict:
        return {
            "relation": self.relation, "label": self.label, "action": self.action,
            "reason": self.reason, "coexist": self.coexist,
            "arbitration": self.arbitration, "a_id": self.a_id, "b_id": self.b_id,
        }


def classify_relation(a: LogicCard, b: LogicCard) -> RelationResult:
    """五类关系分类：先分类，不评判；只有④真冲突标记进仲裁队列。"""
    def make(code: str, reason: str) -> RelationResult:
        info = _RELATION_INFO[code]
        return RelationResult(code, info["label"], info["action"], reason,
                              info["coexist"], code == "true_conflict",
                              a.logic_id, b.logic_id)

    if a.axiom_layer != b.axiom_layer:
        return make("inter_layer_projection",
                    f"公理层不同（{a.axiom_layer} vs {b.axiom_layer}）→ 层间投影，不构成冲突")
    if a.field != b.field:
        return make("field_variation",
                    f"同层但场域不同（{a.field} vs {b.field}）→ 场域变异，绑各自适配器")
    conflict = _claims_conflict(a.claims, b.claims)
    if conflict:
        return make("true_conflict",
                    f"同层同场域且断言互斥（{conflict[0]!r} vs {conflict[1]!r}）")
    if _claim_overlap(a.claims, b.claims) >= 2:
        return make("same_origin_divergence",
                    "同层同场域、共享事实前提但推断/规则不同 → 同源分歧，并行保留")
    return make("complementary_synergy",
                "同层同场域、断言不互斥且互补覆盖 → 互补增效，双峰并行")


class CardLedger:
    """事件溯源逻辑卡账本（JSONL 只追加；不提供删除 API）。"""

    def __init__(self, path: str):
        self.path = path
        self._events: List[dict] = []
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        self._events.append(json.loads(line))

    def _append(self, event: dict) -> None:
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
        self._events.append(event)

    def cards(self) -> Dict[str, LogicCard]:
        out: Dict[str, LogicCard] = {}
        for ev in self._events:
            typ = ev.get("event")
            if typ == "card":
                card = LogicCard.from_dict(ev["card"])
                out[card.logic_id] = card
            elif typ == "acceptance":
                cid = ev["logic_id"]
                if cid in out:
                    out[cid].acceptance = ev["status"]
            elif typ == "relation":
                cid = ev["logic_id"]
                if cid in out:
                    rel = ev["relation"]
                    if rel not in out[cid].relations:
                        out[cid].relations.append(rel)
        return out

    def card(self, logic_id: str) -> LogicCard:
        cards = self.cards()
        if logic_id not in cards:
            raise KeyError(f"未知 logic_id: {logic_id}")
        return cards[logic_id]

    def add_card(self, card: LogicCard) -> LogicCard:
        if card.logic_id in self.cards():
            raise ValueError(f"logic_id 已存在（身份卡只写一次）: {card.logic_id}")
        card.validate()
        self._append({"event": "card", "ts": time.time(), "card": card.to_dict()})
        return card

    def update_acceptance(self, logic_id: str, status: str, reason: str = "") -> None:
        if status not in _ACCEPTANCE_VALUES:
            raise ValueError(f"acceptance 非法: {status!r}")
        if logic_id not in self.cards():
            raise KeyError(f"未知 logic_id: {logic_id}")
        self._append({"event": "acceptance", "ts": time.time(), "logic_id": logic_id,
                      "status": status, "reason": reason})

    def add_relation(self, logic_id: str, relation: dict) -> None:
        if logic_id not in self.cards():
            raise KeyError(f"未知 logic_id: {logic_id}")
        self._append({"event": "relation", "ts": time.time(),
                      "logic_id": logic_id, "relation": relation})

    def events(self) -> List[dict]:
        return list(self._events)

    def lines(self) -> List[dict]:
        if not os.path.isfile(self.path):
            return []
        with open(self.path, "r", encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]

    def counterexample_pool(self) -> List[LogicCard]:
        """反例池 = 隔离但保留的异向逻辑卡（不删除，可复查/可喂给 SOIL L6）。"""
        return [c for c in self.cards().values() if c.acceptance == "quarantined"]


class ArbitrationQueue:
    """真冲突仲裁队列（JSONL 只追加；裁决权归碳基，留痕含败方逻辑卡）。"""

    def __init__(self, path: str):
        self.path = path
        self._events: List[dict] = []
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        self._events.append(json.loads(line))

    def _append(self, event: dict) -> None:
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
        self._events.append(event)

    def conflicts(self) -> Dict[str, dict]:
        out: Dict[str, dict] = {}
        for ev in self._events:
            if ev.get("event") == "open":
                c = dict(ev["conflict"])
                out[c["conflict_id"]] = c
        for ev in self._events:
            if ev.get("event") == "ruling" and ev["conflict_id"] in out:
                c = out[ev["conflict_id"]]
                c.update({
                    "status": "ruled", "ruling": ev["ruling"],
                    "basis": ev["basis"], "dissent_record": ev["dissent_record"],
                    "review_trigger": ev["review_trigger"],
                    "winner_id": ev["winner_id"], "loser_id": ev["loser_id"],
                    "ruled_by": ev["ruled_by"],
                })
        return out

    def open(self, a: LogicCard, b: LogicCard, relation: RelationResult) -> dict:
        existing = list(self.conflicts().keys())
        cid = _next_id("C", existing)
        conflict = {
            "conflict_id": cid, "type": "真冲突(④)", "status": "open",
            "parties": [f"{a.logic_id}({a.holder})", f"{b.logic_id}({b.holder})"],
            "party_ids": [a.logic_id, b.logic_id],
            "axiom_layer": a.axiom_layer, "field": a.field,
            "claims": {a.logic_id: list(a.claims), b.logic_id: list(b.claims)},
            "reason": relation.reason, "ruling": "", "basis": "",
            "dissent_record": "", "review_trigger": "",
            "created_at": time.time(),
        }
        self._append({"event": "open", "ts": time.time(), "conflict": conflict})
        return conflict

    def rule(self, conflict_id: str, winner_id: str, basis: str, ruled_by: str,
             ledger: CardLedger, review_trigger: str = "") -> dict:
        conflicts = self.conflicts()
        if conflict_id not in conflicts:
            raise KeyError(f"未知 conflict_id: {conflict_id}")
        c = conflicts[conflict_id]
        if c.get("status") == "ruled":
            raise ValueError(f"冲突已裁决，不得重写历史: {conflict_id}")
        if winner_id not in c["party_ids"]:
            raise ValueError("winner_id 必须属于冲突双方之一")
        if not str(ruled_by or "").strip() or ruled_by.startswith("SSP") or "silicon" in ruled_by.lower():
            raise PermissionError("裁决权归碳基锚定者，硅基不得裁决")
        loser_id = [x for x in c["party_ids"] if x != winner_id][0]
        winner = ledger.card(winner_id)
        loser = ledger.card(loser_id)
        ruling = f"碳基锚定者 {ruled_by} 裁定 {winner_id} 优先"
        dissent = f"{loser_id} 转入 quarantined，完整逻辑卡与理由保留；驳回依据：{basis}"
        self._append({
            "event": "ruling", "ts": time.time(), "conflict_id": conflict_id,
            "ruling": ruling, "basis": basis, "dissent_record": dissent,
            "review_trigger": review_trigger, "winner_id": winner_id,
            "loser_id": loser_id, "ruled_by": ruled_by,
        })
        ledger.update_acceptance(winner_id, "accepted", reason=ruling)
        ledger.update_acceptance(loser_id, "quarantined", reason=dissent)
        return self.conflicts()[conflict_id]


@dataclass
class GateReport:
    card: LogicCard
    relations: List[RelationResult] = field(default_factory=list)
    low_dim_annotations: List[dict] = field(default_factory=list)
    arbitration_ids: List[str] = field(default_factory=list)
    kept: bool = True
    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "logic_id": self.card.logic_id,
            "acceptance": self.card.acceptance,
            "acceptance_score": self.card.acceptance_score,
            "V": self.card.V, "A": self.card.A, "R": self.card.R,
            "low_dim_annotations": self.low_dim_annotations,
            "relations": [r.to_dict() for r in self.relations],
            "arbitration_ids": self.arbitration_ids,
            "kept": self.kept, "notes": self.notes,
        }


class CoexistenceGate:
    """闸门 0-3：存在权 → 四维评分标注 → 关系分类 → 接纳（登记为可存在，不删）。"""

    def __init__(self, ledger: CardLedger, arbitration: Optional[ArbitrationQueue] = None):
        self.ledger = ledger
        self.arbitration = arbitration

    def submit(self, card: LogicCard) -> GateReport:
        # 闸门0：存在权（硅基与碳基同表同卡同标准；校验由 LogicCard.validate 完成）
        card.validate()
        # 准备分类（与其他既有卡比较）
        existing = [c for c in self.ledger.cards().values()
                    if c.logic_id != card.logic_id]
        relations = [classify_relation(card, other) for other in existing]
        true_conflicts = [(other, rel) for other, rel in zip(existing, relations)
                          if rel.arbitration]
        # 闸门1：四维独立；偏低只标注不删除
        low_notes = vara_annotations(card)
        # 闸门3：初始接纳
        if true_conflicts:
            card.acceptance = "pending"
        elif low_notes:
            card.acceptance = "pending"
        else:
            card.acceptance = "accepted"
        # 身份卡只写一次，然后追加关系/仲裁事件
        self.ledger.add_card(card)
        arbitration_ids: List[str] = []
        for other, rel in true_conflicts:
            rel_dict = rel.to_dict()
            self.ledger.add_relation(card.logic_id, rel_dict)
            self.ledger.add_relation(other.logic_id, rel_dict)
            if self.arbitration is not None:
                c = self.arbitration.open(card, other, rel)
                arbitration_ids.append(c["conflict_id"])
        # 非冲突关系：登记为共存关系（不触发仲裁）
        for other, rel in zip(existing, relations):
            if not rel.arbitration:
                self.ledger.add_relation(card.logic_id, rel.to_dict())
                self.ledger.add_relation(other.logic_id, rel.to_dict())
        notes = []
        if true_conflicts:
            notes.append(f"存在 {len(true_conflicts)} 组真冲突 → 已进入仲裁队列，等待碳基裁定")
        if low_notes:
            notes.append("存在偏低维度：仅标注，不删除，未进主链（pending 观察池）")
        return GateReport(card=card, relations=relations,
                          low_dim_annotations=low_notes,
                          arbitration_ids=arbitration_ids, kept=True, notes=notes)
