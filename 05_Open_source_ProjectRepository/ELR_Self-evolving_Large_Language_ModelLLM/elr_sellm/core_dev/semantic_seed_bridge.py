# -*- coding: utf-8 -*-
"""
ELR-SELLM 右脑深度推理架构 · Phase C+.1
左脑→右脑语义种子桥（Semantic Seed Bridge）—— 内源知识涌现的「播种半边」闭环

职责（架构报告 §5.1 方向 A 第 1/2 条，与 C.3-b 规则回写桥方向 B 合起来构成
左右脑双向认知通道）：
  ① 事实通道：左脑 semantic_map 中在本轮话语里出现的语词（词→操作锚点），
     转写为右脑 forward_chain 的初始事实 {"semword_<词>": True}；
  ② 规则通道：左脑已 solidified（置信度>0.8 且验证次数>10）的语词，转写为
     规则图的 RELATION 类种子规则 prop(semword_<词>, semop_<操作>) 注入因果头
     规则图。种子规则来源标记为 external（左脑回写锚点），入图后仍须经后续
     轮次 D.2 验证/裁决才会升权——外部锚点不直接信任（边界原则 3）。

点火闭环：本轮话语出现词 W（事实 semword_W=True）→ 种子规则 prop 点火 →
正向链推出 semword_W_has_semop_Op=True（左脑已固化的「词→操作」语义成果
直接成为右脑推理事实），内源冷启动覆盖率提升。

设计要点：
  - 双闸门（架构报告 §5.1 方向A：solidified = 验证次数>10 且 置信度>0.8，
    严格不等号，边界点不播种——宁缺毋滥）；forgotten 词一律不播种；
  - 松耦合：左脑引擎用鸭子类型（具备 get_semantic_map_snapshot 方法即可），
    经全局工厂懒获取；左脑不可用时 note=no_engine 静默降级，绝不阻断右脑；
  - 幂等：种子规则经因果管线 inject_rules_into_head 按 formal_expression
    归一化去重入图，跨轮重复播种自动 skipped_dup；
  - 节流：每轮最多 max_rules_per_round 条规则 / max_facts_per_round 个事实
    （端侧 CPU 预算，与 D.2 persist_if_needed 同模式）；
  - 事实匹配用中文最大正向匹配（长词优先、非重叠），近似左脑分词的词图解析，
    不调用左脑 understand()（避免 Q-learning/外部探索等副作用双计）；
  - 纯标准库 + 规则原子类延迟导入，Python 3.9 兼容；任何异常不抛出组件边界。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-07
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

# 规则原子类（纯标准库模块，延迟导入兜底，缺失时规则通道降级为只产事实）
try:
    from elr_sellm.core_dev.deep_reasoning_abstractions import (
        Rule, RuleType, RuleSource)
except (ImportError, OSError):  # pragma: no cover - 同包内不会发生，防御性兜底
    Rule = None
    RuleType = None
    RuleSource = None

# 哨兵：区分「未传参（自动经全局工厂获取）」与「显式 None（强制无左脑，测降级）」
_AUTO = object()

# 播种闸门默认值（架构报告 §5.1 方向A：验证次数>10 且 置信度>0.8，严格不等号）
DEFAULT_CONFIDENCE_THRESHOLD = 0.8
DEFAULT_MIN_VERIFICATIONS = 10
DEFAULT_MAX_RULES_PER_ROUND = 10
DEFAULT_MAX_FACTS_PER_ROUND = 32

# 词/操作长度限制（过长不作为变量名种子，避免污染规则图）
MAX_WORD_LEN = 12
MAX_OP_LEN = 24

# 变量名前缀（事实键 / 规则形式化表达式共用，保证 facts↔rules 对得上）
FACT_PREFIX = "semword_"
OP_PREFIX = "semop_"
DERIVED_MID = "_has_"

# 种子规则 metadata 来源标记
SEED_ORIGIN = "semantic_seed_bridge"


class SemanticSeedBridge:
    """
    语义种子桥接器（支撑组件，非五引擎槽位）。

    用法：
        bridge = SemanticSeedBridge()                  # 左脑经全局工厂懒获取
        bridge = SemanticSeedBridge(engine=left_engine)  # 直接注入
        report = bridge.harvest(raw_text="请帮我算加法")
        # report["rules"]  → 待注入因果头的 RELATION 种子规则（Rule 列表）
        # report["facts"]  → forward_chain 初始事实 dict
    """

    def __init__(self,
                 confidence_threshold: float = DEFAULT_CONFIDENCE_THRESHOLD,
                 min_verifications: int = DEFAULT_MIN_VERIFICATIONS,
                 max_rules_per_round: int = DEFAULT_MAX_RULES_PER_ROUND,
                 max_facts_per_round: int = DEFAULT_MAX_FACTS_PER_ROUND,
                 engine: Any = _AUTO) -> None:
        self.confidence_threshold = float(confidence_threshold)
        self.min_verifications = int(min_verifications)
        self.max_rules_per_round = int(max_rules_per_round)
        self.max_facts_per_round = int(max_facts_per_round)
        self._engine: Any = None if engine is _AUTO else engine
        self._auto_engine: bool = engine is _AUTO
        self.last_note: str = "not_run"
        # 累计统计（跨轮）
        self.total_rounds: int = 0
        self.total_rules_candidate: int = 0
        self.total_facts: int = 0
        self._rule_seq: int = 0

    # ------------------------------------------------------------
    # 左脑引擎管理（鸭子类型 + 全局工厂懒获取）
    # ------------------------------------------------------------

    def attach_engine(self, engine: Any) -> None:
        """显式注入/更换/清除（传 None）左脑语义建构引擎"""
        self._engine = engine
        self._auto_engine = False

    @staticmethod
    def _is_engine(obj: Any) -> bool:
        """鸭子类型：左脑引擎必须提供 get_semantic_map_snapshot 方法"""
        return obj is not None and callable(
            getattr(obj, "get_semantic_map_snapshot", None))

    def _resolve_engine(self) -> Any:
        """解析左脑引擎：显式注入优先；自动模式经全局工厂懒获取（不缓存 None）"""
        if not self._auto_engine:
            return self._engine
        try:
            from elr_sellm.core_dev.semantic_construction_engine import (
                get_global_construction_engine)
            return get_global_construction_engine()
        except (ImportError, OSError):
            return None

    def _get_snapshot(self) -> "tuple":
        """取左脑语义映射快照；返回 (snapshot, note)。任何异常不外抛。"""
        engine = self._resolve_engine()
        if not self._is_engine(engine):
            return {}, "no_engine"
        try:
            snapshot = engine.get_semantic_map_snapshot()
        except Exception:
            return {}, "snapshot_failed"
        if not isinstance(snapshot, dict) or not snapshot:
            return {}, "snapshot_empty"
        return snapshot, "ok"

    # ------------------------------------------------------------
    # 变量名转写（词/操作 → 事实变量名）
    # ------------------------------------------------------------

    @staticmethod
    def _safe_token(text: Any, max_len: int) -> Optional[str]:
        """
        词/操作 → 变量名安全片段：保留中文/字母/数字/下划线，其余替为 '_'。
        非法（空/超长/纯符号）返回 None。
        """
        if text is None:
            return None
        s = str(text).strip()
        if not s or len(s) > max_len:
            return None
        out = []
        for ch in s:
            if ("一" <= ch <= "鿿" or ch.isalnum() or ch == "_"):
                out.append(ch)
            else:
                out.append("_")
        token = "".join(out).strip("_")
        # 必须含至少一个中文或字母数字字符（纯标点替换后为空则拒）
        if not token or not any(
                ("一" <= c <= "鿿" or c.isalnum()) for c in token):
            return None
        return token

    @classmethod
    def fact_key(cls, word: str) -> Optional[str]:
        """词 → 事实变量名 semword_<词>"""
        tok = cls._safe_token(word, MAX_WORD_LEN)
        return FACT_PREFIX + tok if tok else None

    @classmethod
    def op_key(cls, operation: str) -> Optional[str]:
        """操作 → 操作变量名 semop_<操作>"""
        tok = cls._safe_token(operation, MAX_OP_LEN)
        return OP_PREFIX + tok if tok else None

    @classmethod
    def derived_key(cls, word: str, operation: str) -> Optional[str]:
        """种子规则点火后的派生事实名 semword_<词>_has_semop_<操作>"""
        fk = cls.fact_key(word)
        ok = cls.op_key(operation)
        if not fk or not ok:
            return None
        return fk + DERIVED_MID + ok

    # ------------------------------------------------------------
    # 规则通道：solidified 语词 → RELATION 种子规则
    # ------------------------------------------------------------

    def _entry_passes_gate(self, entry: Any) -> bool:
        """种子闸门：status=solidified 且 置信度>阈值（严格）且 验证次数>下限（严格）"""
        if not isinstance(entry, dict):
            return False
        if entry.get("status") != "solidified":
            return False
        try:
            conf = float(entry.get("confidence", 0.0) or 0.0)
            ver = int(entry.get("verification_count", 0) or 0)
        except (TypeError, ValueError):
            return False
        # 严格不等号：恰达边界（0.80 / 10）不播种
        return conf > self.confidence_threshold and ver > self.min_verifications

    def _build_seed_rule(self, word: str, entry: Dict[str, Any]) -> Optional[Any]:
        """单个 solidified 条目 → RELATION 种子规则；不合法返回 None"""
        if Rule is None or RuleType is None or RuleSource is None:
            return None
        operation = str(entry.get("operation", "") or "").strip()
        fk = self.fact_key(word)
        ok = self.op_key(operation)
        dk = self.derived_key(word, operation)
        if not fk or not ok or not dk or not operation:
            return None
        try:
            conf = max(0.0, min(1.0, float(entry.get("confidence", 0.5))))
            ver = max(0, int(entry.get("verification_count", 0)))
        except (TypeError, ValueError):
            conf, ver = 0.5, 0
        self._rule_seq += 1
        return Rule(
            id="SEED-{0:05d}".format(self._rule_seq),
            type=RuleType.RELATION,
            name="语义种子：{0}→{1}".format(word, operation),
            formal_expression="prop({0},{1})".format(fk, ok),
            inputs=[fk],
            outputs=[dk],
            description="左脑solidified语义词锚点（词→操作），C+.1种子桥入图，待D.2验证",
            confidence=conf,
            verification_count=ver,
            source=RuleSource.EXTERNAL,
            metadata={
                "origin": SEED_ORIGIN,
                "semantic_word": str(word),
                "semantic_operation": operation,
                "lifecycle": "active",
                "seed_gate": "solidified",
            },
        )

    def collect_seed_rules(self, snapshot: Dict[str, Any]) -> List[Any]:
        """
        遍历快照，筛 solidified 条目 → 种子规则。

        去重：按 formal_expression 归一化（同词同操作只一条）；
        节流：按 (验证次数, 置信度) 降序，取前 max_rules_per_round 条。
        """
        candidates = []
        seen_expr = set()
        for word, entry in snapshot.items():
            if not self._entry_passes_gate(entry):
                continue
            rule = self._build_seed_rule(word, entry)
            if rule is None:
                continue
            norm = re.sub(r"\s+", "", rule.formal_expression)
            if norm in seen_expr:
                continue
            seen_expr.add(norm)
            candidates.append(rule)
        if not candidates:
            return []
        ordered = sorted(
            candidates,
            key=lambda r: (r.verification_count, r.confidence),
            reverse=True,
        )
        return ordered[: self.max_rules_per_round]

    # ------------------------------------------------------------
    # 事实通道：本轮话语出现的语词 → forward_chain 初始事实
    # ------------------------------------------------------------

    @staticmethod
    def _match_words_in_text(words: List[str], text: str) -> List[str]:
        """
        中文最大正向匹配：长词优先、非重叠覆盖；每个词命中一次即计。
        近似左脑分词的词图解析，避免短词子串误命中（如「加」误匹配「加油」）。
        """
        if not text or not words:
            return []
        used = [False] * len(text)
        found: List[str] = []
        for w in sorted(words, key=len, reverse=True):
            start = 0
            while True:
                idx = text.find(w, start)
                if idx < 0:
                    break
                end = idx + len(w)
                if not any(used[idx:end]):
                    for i in range(idx, end):
                        used[i] = True
                    found.append(w)
                    break  # 同一词命中一处即可（事实为布尔存在性）
                start = idx + 1
        return found

    def collect_seed_facts(self, snapshot: Dict[str, Any],
                           raw_text: str) -> Dict[str, Any]:
        """
        快照中置信度>0 且未遗忘的语词，若在本轮话语中出现 → 初始事实。

        事实键 semword_<词>=True 表示「本轮话语出现了左脑可解析的语词」，
        供种子规则 prop 点火推出词→操作锚点。
        """
        facts: Dict[str, Any] = {}
        if not raw_text or not isinstance(snapshot, dict):
            return facts
        eligible = []
        for word, entry in snapshot.items():
            if not isinstance(entry, dict):
                continue
            if entry.get("status") == "forgotten":
                continue
            try:
                conf = float(entry.get("confidence", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            if conf <= 0.0:
                continue
            if self.fact_key(word) is None:
                continue
            eligible.append(str(word))
        for w in self._match_words_in_text(eligible, str(raw_text)):
            fk = self.fact_key(w)
            if fk and fk not in facts:
                facts[fk] = True
                if len(facts) >= self.max_facts_per_round:
                    break
        return facts

    # ------------------------------------------------------------
    # 主入口
    # ------------------------------------------------------------

    def harvest(self, raw_text: str = "", engine: Any = _AUTO) -> Dict[str, Any]:
        """
        一轮语义种子采收：快照 → 种子规则 + 本轮事实。

        Returns（不抛异常出边界）：
            {
              "ok": bool, "note": str,
              "rules": List[Rule],          # 待因果管线注入的种子规则
              "facts": Dict[str, bool],     # forward_chain 初始事实
              "rules_candidate": int,       # 本轮闸门通过的规则数
              "facts_count": int,
              "snapshot_size": int,
            }
        """
        self.total_rounds += 1
        report: Dict[str, Any] = {
            "ok": False, "note": "", "rules": [], "facts": {},
            "rules_candidate": 0, "facts_count": 0, "snapshot_size": 0,
        }
        try:
            if engine is not _AUTO:
                # 单次调用显式指定引擎（不改变挂载状态）
                snap_source = engine
                if not self._is_engine(snap_source):
                    report["note"] = "no_engine"
                    self.last_note = report["note"]
                    return report
                try:
                    snapshot = snap_source.get_semantic_map_snapshot()
                except Exception:
                    report["note"] = "snapshot_failed"
                    self.last_note = report["note"]
                    return report
                if not isinstance(snapshot, dict) or not snapshot:
                    report["note"] = "snapshot_empty"
                    self.last_note = report["note"]
                    return report
            else:
                snapshot, note = self._get_snapshot()
                if note != "ok":
                    report["note"] = note
                    self.last_note = note
                    return report

            report["snapshot_size"] = len(snapshot)
            rules = self.collect_seed_rules(snapshot)
            facts = self.collect_seed_facts(snapshot, raw_text)
            report["rules"] = rules
            report["facts"] = facts
            report["rules_candidate"] = len(rules)
            report["facts_count"] = len(facts)
            self.total_rules_candidate += len(rules)
            self.total_facts += len(facts)

            if rules or facts:
                report["ok"] = True
                report["note"] = "harvested"
            else:
                report["ok"] = True
                report["note"] = "no_seed"
            self.last_note = report["note"]
        except Exception as e:
            report["note"] = "harvest_failed: {0}: {1}".format(
                type(e).__name__, e)
            self.last_note = report["note"]
        return report

    def get_summary(self) -> Dict[str, Any]:
        return {
            "total_rounds": self.total_rounds,
            "total_rules_candidate": self.total_rules_candidate,
            "total_facts": self.total_facts,
            "last_note": self.last_note,
            "confidence_threshold": self.confidence_threshold,
            "min_verifications": self.min_verifications,
            "max_rules_per_round": self.max_rules_per_round,
            "max_facts_per_round": self.max_facts_per_round,
        }


# ============================================================
# 自测段（python -m elr_sellm.core_dev.semantic_seed_bridge）
# ============================================================
if __name__ == "__main__":
    import os
    import sys

    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))))

    class _FakeEngine:
        def __init__(self, snap):
            self._snap = snap

        def get_semantic_map_snapshot(self):
            return dict(self._snap)

    def _entry(op, conf, ver, status="solidified"):
        return {"operation": op, "confidence": conf,
                "verification_count": ver, "status": status, "source": "learned"}

    bridge = SemanticSeedBridge(engine=None)  # 显式无左脑：降级路径
    rep0 = bridge.harvest("加法")
    assert rep0["note"] == "no_engine" and rep0["rules"] == []
    print("无左脑降级:", rep0["note"])

    snap = {
        "加法": _entry("add", 0.95, 20),
        "等于": _entry("equal", 0.81, 11),
        "边界置信": _entry("compare", 0.80, 20),       # 恰 0.80 不播种
        "边界验证": _entry("solve", 0.90, 10),         # 恰 10 次不播种
        "成长期": _entry("add", 0.90, 20, status="growing"),
        "遗忘词": _entry("add", 0.95, 20, status="forgotten"),
    }
    eng = _FakeEngine(snap)
    rep = bridge.harvest("请帮我算加法，等于多少", engine=eng)
    assert rep["note"] == "harvested", rep["note"]
    assert rep["rules_candidate"] == 2, rep["rules_candidate"]
    names = [r.name for r in rep["rules"]]
    assert any("加法" in n for n in names) and any("等于" in n for n in names)
    assert "semword_加法" in rep["facts"], rep["facts"]
    print("播种规则:", rep["rules_candidate"], "事实:", rep["facts_count"])

    # 端到端点火：种子规则入真因果头 + 事实驱动 forward_chain
    from elr_sellm.core_dev.deep_reasoning_causal_head import CausalReasoningHead
    from elr_sellm.core_dev.deep_reasoning_causal_pipeline import CausalPipeline
    head = CausalReasoningHead()
    pipe = CausalPipeline()
    inj = pipe.inject_rules_into_head(head, rep["rules"])
    assert inj["injected"] == 2, inj
    result = head.reason("请帮我算加法", facts=rep["facts"])
    derived = [c["conclusion"] for c in result["conclusions"]]
    assert any("semword_加法_has_semop_add" in d for d in derived), derived
    print("种子规则点火成功，派生事实:",
          [d for d in derived if "has_semop" in d])

    # 幂等：第二轮同快照入图全部去重
    rep2 = bridge.harvest("加法", engine=eng)
    inj2 = pipe.inject_rules_into_head(head, rep2["rules"])
    assert inj2["injected"] == 0 and inj2["skipped_dup"] == 2, inj2
    print("跨轮幂等去重: skipped_dup =", inj2["skipped_dup"])
    print("自测通过：语义种子桥闸门/转写/事实匹配/点火/幂等正常")
