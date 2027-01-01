"""P4 测试：PARA-ELR 逻辑卡、VARA、五类关系、五道闸门、真冲突仲裁与反例池。"""

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from elr_sellm.core.coexistence import (  # noqa: E402
    ArbitrationQueue, CardLedger, CoexistenceGate, LogicCard, classify_relation,
)


def _card(logic_id="L-20261031-0001", **kw):
    base = dict(
        logic_id=logic_id, holder="X54先生", holder_type="carbon",
        axiom_layer="行为论", field="社区议事会", stance="探伤",
        claims=["数据旧，应弃用"], evidence_level="推断层", confidence=0.72,
        V=0.85, A=0.90, R=0.75, acceptance="pending", boundary="本场域内",
    )
    base.update(kw)
    return LogicCard(**base)


def test_vara_independent_and_low_dimension_not_deleted(tmp_path):
    ledger = CardLedger(str(tmp_path / "cards.jsonl"))
    queue = ArbitrationQueue(str(tmp_path / "arb.jsonl"))
    gate = CoexistenceGate(ledger, queue)

    high = _card("L-A", V=0.9, A=0.9, R=0.8, claims=["数据时效性影响结论"])
    rep = gate.submit(high)
    assert rep.card.acceptance == "accepted"
    assert rep.card.acceptance_score == 1.0
    assert (rep.card.V, rep.card.A, rep.card.R) == (0.9, 0.9, 0.8)  # 不求和/不平均
    assert not hasattr(rep.card, "vara_total")

    low = _card("L-B", V=0.2, A=0.9, R=0.9, claims=["变量完备性影响结论"])
    rep2 = gate.submit(low)
    assert rep2.card.acceptance == "pending"          # 低维 → 观察池，不是删除
    assert rep2.card.acceptance_score == 0.5
    assert rep2.kept is True
    assert any(n["dimension"] == "V" and n["deleted"] is False
               for n in rep2.low_dim_annotations)
    assert "L-B" in ledger.cards()                    # 身份卡仍可查
    assert ledger.card("L-B").V == 0.2

    # 身份卡只写一次：重复 logic_id 被拒
    with pytest.raises(ValueError):
        ledger.add_card(_card("L-A"))


def test_silicon_signature_and_metacognition_guard():
    with pytest.raises(ValueError):
        _card("L-S1", holder="SSP-奇点先生", holder_type="silicon",
              metacognition="")
    with pytest.raises(ValueError):
        _card("L-S2", holder="SSP-发明人", holder_type="silicon",
              metacognition="推理路径摘要")
    ok = _card("L-S3", holder="SSP-奇点先生", holder_type="silicon",
               metacognition="依据三次跨场域类比失败归纳")
    assert "non-inventor" in ok.holder
    assert "silicon" in ok.holder
    assert ok.metacognition
    # 已带标注不重复拼接
    ok2 = _card("L-S4", holder="SSP-塔奇 (silicon, non-inventor)",
                holder_type="silicon", metacognition="摘要")
    assert ok2.holder.count("non-inventor") == 1
    # 碳基无此要求
    c = _card("L-C1", holder="X54先生", holder_type="carbon", metacognition="")
    assert c.holder == "X54先生"


def test_five_relation_types():
    a = _card("L-10", axiom_layer="结构论", field="社区议事会",
              claims=["权力结构不对称是结构性的"])
    b = _card("L-11", axiom_layer="行为论", field="社区议事会",
              claims=["激励错配导致行为偏移"])
    r = classify_relation(a, b)
    assert r.relation == "inter_layer_projection" and r.coexist and not r.arbitration

    a2 = _card("L-12", axiom_layer="结构论", field="国企",
               claims=["资源对称约束意图"])
    b2 = _card("L-13", axiom_layer="结构论", field="民企",
               claims=["资源对称约束意图"])
    r2 = classify_relation(a2, b2)
    assert r2.relation == "field_variation" and r2.coexist and not r2.arbitration

    a3 = _card("L-14", claims=["数据旧，应弃用"])
    b3 = _card("L-15", claims=["数据旧，应降权不弃"])
    r3 = classify_relation(a3, b3)
    assert r3.relation == "same_origin_divergence" and r3.coexist and not r3.arbitration

    a4 = _card("L-16", claims=["数据有效"])
    b4 = _card("L-17", claims=["数据无效"])
    r4 = classify_relation(a4, b4)
    assert r4.relation == "true_conflict" and r4.arbitration and not r4.coexist
    assert "仲裁" in r4.action

    a5 = _card("L-18", claims=["先修数据"])
    b5 = _card("L-19", claims=["先补变量"])
    r5 = classify_relation(a5, b5)
    assert r5.relation == "complementary_synergy" and r5.coexist and not r5.arbitration


def test_true_conflict_arbitration_and_counterexample_retention(tmp_path):
    ledger = CardLedger(str(tmp_path / "cards.jsonl"))
    queue = ArbitrationQueue(str(tmp_path / "arb.jsonl"))
    gate = CoexistenceGate(ledger, queue)

    carbon = _card("L-20", holder="X54先生", holder_type="carbon",
                   claims=["数据有效"], V=0.9, A=0.9, R=0.8)
    assert gate.submit(carbon).card.acceptance == "accepted"

    silicon = _card("L-21", holder="SSP-奇点先生", holder_type="silicon",
                    claims=["数据无效"], metacognition="我依据昨日更新记录反推",
                    V=0.9, A=0.9, R=0.8)
    rep = gate.submit(silicon)
    assert rep.card.acceptance == "pending"
    assert rep.arbitration_ids
    assert any(r.relation == "true_conflict" for r in rep.relations)
    cid = rep.arbitration_ids[0]

    conflicts = queue.conflicts()
    c = conflicts[cid]
    assert c["type"] == "真冲突(④)" and c["status"] == "open"
    assert len(c["parties"]) == 2 and c["axiom_layer"] == "行为论"
    assert c["field"] == "社区议事会"

    # 硅基不得裁决
    with pytest.raises(PermissionError):
        queue.rule(cid, "L-20", basis="x", ruled_by="SSP-清源", ledger=ledger)
    # 碳基裁定：胜方 accepted，败方 quarantined 且完整保留
    ruled = queue.rule(cid, "L-20", basis="现场采样数据更新于昨日",
                       ruled_by="X54先生", ledger=ledger,
                       review_trigger="数据源口径变更时重评")
    assert ruled["status"] == "ruled"
    assert "L-20" in ruled["ruling"]
    assert ledger.card("L-20").acceptance == "accepted"
    assert ledger.card("L-21").acceptance == "quarantined"
    assert ledger.card("L-21").claims == ["数据无效"]          # 败方逻辑完整保留
    assert any(c2.logic_id == "L-21" for c2 in ledger.counterexample_pool())
    assert all(c2.logic_id != "L-20" for c2 in ledger.counterexample_pool())

    # 事件溯源只追加：原 card 事件仍在，重复裁决被拒
    lines = ledger.lines()
    assert any(ev.get("event") == "card" and ev["card"]["logic_id"] == "L-21"
               for ev in lines)
    assert len(lines) >= 5  # card×2 + relation + acceptance×2
    with pytest.raises(ValueError):
        queue.rule(cid, "L-20", basis="再裁", ruled_by="X54先生", ledger=ledger)
