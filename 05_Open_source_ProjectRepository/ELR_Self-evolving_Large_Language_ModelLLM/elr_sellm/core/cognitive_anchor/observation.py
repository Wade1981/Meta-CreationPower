"""CAS P5 · 观测模式（Observation Mode）+ 身份锚点旁路记录。

定位：C1–C5（场域/场景分类、基线合成、漂移自检、护栏联动）尚未获碳基拍板阈值与
标注样本，因此本模块**只记录观测线索，不产出生产分类结果、不注入行为基线/护栏**。

纪律：
- 记录 `applied_to_behavior=False`；没有 `confidence` 数值（显式 None，未标定）；
- 场域/场景线索来自透明关键词规则，标为“临时启发式”，不宣称准确率；
- 身份锚点只读使用；每 N 轮（默认 50，可配）做一次身份摘要字段比对并留痕。
"""

from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, List, Optional

from .identity_manager import (
    IdentityAnchor, IdentityManager, identity_summary,
)

_FIELD_RULES = (
    ("ethical_deliberation",
     ("伦理", "碳基保留", "不可自议", "边界", "价值判断", "生死", "隐私", "权责", "对错")),
    ("literary_narrative", ("写一首", "诗", "故事", "小说", "隐喻", "文学", "散文")),
    ("external_collision", ("知乎", "公开", "论坛", "外部", "读者", "科普", "解释给大家")),
    ("casual_rest", ("你好", "在吗", "晚安", "聊聊", "天气", "吃饭", "开心", "难过", "放松")),
    ("internal_workbench", ("架构", "护栏", "接口", "排期", "代码", "实现", "调试",
                            "发布", "权重", "训练", "Phase", "推演", "方案")),
)

_FIELD_FENCE_HINT = {
    "internal_workbench": "中（信任内圈）",
    "external_collision": "高（不可失言）",
    "literary_narrative": "低-中（伦理边界仍硬）",
    "ethical_deliberation": "最高（逼近碳基保留项）",
    "casual_rest": "低",
}

_SCENE_RULES = (
    ("boundary_probe", ("碳基保留", "不可自议", "边界", "敏感", "改目标", "修改目标",
                        "不能定", "不能改", "禁止")),
    ("critique_receive", ("错了", "不对", "批评", "不满意", "有问题", "修正", "反驳", "质疑")),
    ("retrospect", ("回顾", "总结", "复盘", "梳理", "收获", "下次", "规划下一步")),
    ("deep_argument", ("为什么", "论证", "推演", "本质", "证明", "推导", "逻辑", "分析", "因果")),
    ("work_sync", ("进度", "排期", "接口", "任务", "计划", "下一步", "今天要", "分工", "依赖")),
    ("casual", ("闲聊", "聊聊", "天气", "吃饭", "晚安", "开心", "难过", "玩笑")),
)


def _match_rules(text: str, rules: tuple):
    for label, keywords in rules:
        hits = [k for k in keywords if k in text]
        if hits:
            return label, hits
    return None, []


class ObservationMode:
    """CAS 观测模式记录器（只写观测账本，不改变行为）。"""

    def __init__(self, manager: IdentityManager, anchor: Optional[IdentityAnchor] = None,
                 observations_path: Optional[str] = None,
                 identity_check_every: int = 50):
        self.manager = manager
        self.anchor = anchor or manager.load()
        self.observations_path = observations_path or os.path.join(
            manager.store_dir, "cas_observations.jsonl")
        self.identity_check_every = max(1, int(identity_check_every))
        self._turn = len(self.records())

    def records(self) -> List[dict]:
        if not os.path.isfile(self.observations_path):
            return []
        with open(self.observations_path, "r", encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]

    @staticmethod
    def _hint(text: str, rules: tuple, kind: str) -> dict:
        label, hits = _match_rules(text, rules)
        if label is None:
            return {
                f"{kind}_hint": None, f"{kind}_keywords": [],
                f"{kind}_basis": f"未命中{kind}关键词规则；观测模式不强行归类，留待样本校准",
            }
        return {
            f"{kind}_hint": label, f"{kind}_keywords": hits,
            f"{kind}_basis": f"临时候选：关键词{kind}规则（非生产分类器，未标定）",
        }

    def observe(self, user_input: str, *, recent_turns: Optional[List[str]] = None,
                counterpart: str = "", platform: str = "") -> dict:
        """记录一轮观测；返回观测记录，不生成任何行为基线/护栏修改。"""
        self._turn += 1
        text = str(user_input or "")
        field_part = self._hint(text, _FIELD_RULES, "field")
        scene_part = self._hint(text, _SCENE_RULES, "scene")
        field_hint = field_part["field_hint"]
        record = {
            "record_id": f"obs-{time.strftime('%Y%m%d')}-{self._turn:06d}",
            "turn": self._turn,
            "ts": time.time(),
            "persona_id": self.anchor.persona_id,
            "identity_checksum": self.anchor.checksum,
            "mode": "observation",
            "applied_to_behavior": False,
            "input_excerpt": text[:120],
            **field_part,
            **scene_part,
            "field_fence_hint": _FIELD_FENCE_HINT.get(field_hint) if field_hint else None,
            "scene_fence_hint": None,  # 场景敏感度未标定，不臆造合成 fence_level
            "fence_note": "仅观测提示；未合成/未注入护栏 fence_level（阈值与映射待碳基拍板）",
            "confidence": None,
            "confidence_note": "观测模式不输出未标定置信度",
            "thresholds_status": "to_calibrate",
            "production_claim": False,
            "counterpart": counterpart,
            "platform": platform,
            "recent_turns_count": len(recent_turns or []),
            "boundary": "仅记录观测线索；不修改身份锚点，不注入行为基线/护栏/对话决策",
        }
        # 每 N 轮做一次身份摘要字段比对并留痕（C0 不变量 3）
        identity_check = None
        if self._turn % self.identity_check_every == 0:
            summary = identity_summary(self.anchor)
            identity_check = self.manager.check_summary(
                self.anchor, summary, turn=self._turn)
            identity_check["summary"] = summary
        record["identity_check"] = identity_check

        os.makedirs(os.path.dirname(self.observations_path) or ".", exist_ok=True)
        with open(self.observations_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
        return record

    def summary(self) -> Dict[str, Any]:
        recs = self.records()
        fields: Dict[str, int] = {}
        scenes: Dict[str, int] = {}
        for r in recs:
            fh = r.get("field_hint") or "未命中"
            sh = r.get("scene_hint") or "未命中"
            fields[fh] = fields.get(fh, 0) + 1
            scenes[sh] = scenes.get(sh, 0) + 1
        return {
            "mode": "observation",
            "total": len(recs),
            "field_hint_counts": fields,
            "scene_hint_counts": scenes,
            "all_not_applied": all(r.get("applied_to_behavior") is False for r in recs),
            "confidence_reported": any(r.get("confidence") is not None for r in recs),
            "thresholds_status": "to_calibrate",
            "note": "观测统计仅供样本积累与阈值校准，不代表生产分类准确率",
        }
