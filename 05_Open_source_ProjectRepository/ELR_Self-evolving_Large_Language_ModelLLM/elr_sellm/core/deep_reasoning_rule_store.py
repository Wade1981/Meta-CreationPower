# -*- coding: utf-8 -*-
"""
ELR-SELLM 右脑深度推理架构 · Phase D.1
规则库持久化与加载层（Rule Store）—— 规则自演化闭环的存储地基
（Phase D 移植：2026-09-06 自 core_dev 评审通过版本移植至 elr_sellm.core）

职责：把因果头规则图（RuleGraph）跨会话落盘 / 启动加载，让抽取并经演化的
规则不再随进程结束而丢失。本身不做演化决策（那是 D.2/D.3 RuleEvolutionManager
的职责），只提供安全、原子、容错的存储能力与规则生命周期分层标记。

设计要点：
  - 原子写：先写临时文件再 os.replace 替换，杜绝半写损坏；
  - 加载容错（D-01 缺失可见）：文件缺失 / JSON 损坏 / 格式非法 一律回退空规则图，
    并在 last_load_note 显式记录原因，绝不崩溃、绝不编造规则；
  - 规则分层：active（活跃参与推理）/ dormant（休眠保留）/ archive（归档留档），
    层级存于 rule.metadata["lifecycle"]，默认 active；
  - 复用 A.2：序列化/反序列化完全走 RuleGraph.to_dict / from_dict（自动重建索引与边）；
  - 纯标准库，Python 3.9 兼容。

存储格式（JSON）：
  {
    "version": "d1",
    "saved_at": <ts>,
    "graph": { "rules": [...], "edges": [...], "exported_at": ... },  # RuleGraph.to_dict()
    "lifecycle_stats": {"active": n, "dormant": n, "archive": n}
  }
  加载时同时兼容「裸 RuleGraph 格式」（顶层即 rules/edges）。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-04
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from typing import Any, Dict, Optional

try:
    from elr_sellm.core.deep_reasoning_abstractions import RuleGraph
except (ImportError, OSError):
    try:
        from deep_reasoning_abstractions import RuleGraph
    except (ImportError, OSError):
        RuleGraph = None


# ============================================================
# 规则生命周期分层
# ============================================================
LIFECYCLE_ACTIVE = "active"      # 活跃：参与因果演绎/搜索
LIFECYCLE_PROMOTED = "promoted"  # 固化：高置信多次验证的长期规则，参与推理且优先级高（D.3）
LIFECYCLE_DORMANT = "dormant"    # 休眠：保留但不主动参与（长期未用/低置信）
LIFECYCLE_ARCHIVE = "archive"    # 归档：极低置信/反复证伪，移出活跃池但留档可恢复
# 参与推理的层级（休眠/归档不参与）；promoted 与 active 均参与
PARTICIPATING_LAYERS = (LIFECYCLE_ACTIVE, LIFECYCLE_PROMOTED)
LIFECYCLE_LAYERS = (LIFECYCLE_ACTIVE, LIFECYCLE_PROMOTED, LIFECYCLE_DORMANT, LIFECYCLE_ARCHIVE)

_STORE_VERSION = "d1"
_META_LIFECYCLE = "lifecycle"


def _default_store_path() -> str:
    """默认规则库路径：<包根>/elr_sellm/data/rule_store.json"""
    # core/deep_reasoning_rule_store.py → 上两级为 elr_sellm/
    pkg_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(pkg_dir, "data", "rule_store.json")


class RuleStore:
    """
    规则库持久化层

    用法：
        store = RuleStore()                      # 用默认路径 elr_sellm/data/rule_store.json
        store = RuleStore(path="/abs/rule.json") # 或指定路径（测试/多库）
        store.save(rule_graph)                   # 原子落盘
        graph = store.load()                     # 启动加载（缺失/损坏回退空图）
    """

    def __init__(self, path: Optional[str] = None) -> None:
        self.path = path or _default_store_path()
        self.last_save_path: Optional[str] = None
        self.last_saved_at: Optional[float] = None
        self.last_load_note: str = "not_loaded"

    # ============================================================
    # 保存
    # ============================================================

    def save(self, graph: Any, path: Optional[str] = None) -> Dict[str, Any]:
        """
        原子落盘规则图。

        Returns:
            {"ok": bool, "path": str, "rule_count": int, "saved_at": ts, "note": str}
        """
        target = path or self.path
        RuleStore._ensure_dir(target)

        lifecycle_stats = self.count_by_layer(graph)
        payload = {
            "version": _STORE_VERSION,
            "saved_at": time.time(),
            "graph": graph.to_dict() if hasattr(graph, "to_dict") else graph,
            "lifecycle_stats": lifecycle_stats,
        }

        tmp_path = None
        try:
            # 原子写：同目录临时文件 + os.replace（同卷原子替换）
            dir_name = os.path.dirname(os.path.abspath(target)) or "."
            fd, tmp_path = tempfile.mkstemp(
                prefix=".rule_store_", suffix=".tmp", dir=dir_name)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, target)   # 原子替换
            tmp_path = None

            self.last_save_path = target
            self.last_saved_at = payload["saved_at"]
            return {
                "ok": True,
                "path": target,
                "rule_count": len(getattr(graph, "rules", {}) or {}),
                "saved_at": payload["saved_at"],
                "lifecycle_stats": lifecycle_stats,
                "note": "saved",
            }
        except Exception as e:
            return {"ok": False, "path": target, "rule_count": 0,
                    "saved_at": None, "note": "save_failed: {0}".format(e)}
        finally:
            # 异常时清理残留临时文件
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    # ============================================================
    # 加载
    # ============================================================

    def load(self, path: Optional[str] = None) -> Any:
        """
        加载规则图；缺失/损坏/格式非法一律回退空 RuleGraph（D-01 缺失可见）。

        Returns:
            RuleGraph（空图表示无可用持久化规则）；原因见 self.last_load_note
        """
        target = path or self.path
        empty = self._empty_graph()

        if not os.path.exists(target):
            self.last_load_note = "file_missing"
            return empty

        try:
            with open(target, "r", encoding="utf-8") as f:
                payload = json.load(f)
        except (json.JSONDecodeError, OSError, UnicodeDecodeError) as e:
            self.last_load_note = "corrupt: {0}".format(type(e).__name__)
            return empty

        if not isinstance(payload, dict):
            self.last_load_note = "invalid_format: root_not_object"
            return empty

        # 兼容两种格式：包装格式 {version, graph:{rules,edges}} 或裸 RuleGraph {rules,edges}
        graph_data = payload.get("graph") if "graph" in payload else payload
        if not isinstance(graph_data, dict) or "rules" not in graph_data:
            self.last_load_note = "invalid_format: no_rules"
            return empty

        try:
            graph = RuleGraph.from_dict(graph_data) if RuleGraph else None
            if graph is None:
                self.last_load_note = "abstractions_unavailable"
                return empty
        except Exception as e:
            self.last_load_note = "rebuild_failed: {0}".format(type(e).__name__)
            return self._empty_graph()

        self.last_load_note = "loaded"
        return graph

    # ============================================================
    # 生命周期分层辅助
    # ============================================================

    @staticmethod
    def set_lifecycle(rule: Any, layer: str) -> bool:
        """标记规则生命周期层级（写入 rule.metadata['lifecycle']）"""
        if layer not in LIFECYCLE_LAYERS:
            return False
        meta = getattr(rule, "metadata", None)
        if meta is None:
            return False
        meta[_META_LIFECYCLE] = layer
        return True

    @staticmethod
    def get_lifecycle(rule: Any) -> str:
        """读取规则层级，未标记默认 active"""
        meta = getattr(rule, "metadata", {}) or {}
        layer = meta.get(_META_LIFECYCLE, LIFECYCLE_ACTIVE)
        return layer if layer in LIFECYCLE_LAYERS else LIFECYCLE_ACTIVE

    @classmethod
    def count_by_layer(cls, graph: Any) -> Dict[str, int]:
        """统计图中各层级规则数量"""
        stats = {layer: 0 for layer in LIFECYCLE_LAYERS}
        rules = getattr(graph, "rules", {}) or {}
        for r in rules.values():
            stats[cls.get_lifecycle(r)] += 1
        return stats

    @classmethod
    def rules_in_layer(cls, graph: Any, layer: str) -> list:
        """返回指定层级的规则列表"""
        rules = getattr(graph, "rules", {}) or {}
        return [r for r in rules.values() if cls.get_lifecycle(r) == layer]

    @classmethod
    def is_participating(cls, rule: Any) -> bool:
        """规则是否参与推理（active/promoted 参与；dormant/archive 不参与）"""
        return cls.get_lifecycle(rule) in PARTICIPATING_LAYERS

    @classmethod
    def participating_rule_ids(cls, graph: Any) -> set:
        """返回图中参与推理的规则 ID 集合（供因果头过滤休眠/归档规则）"""
        rules = getattr(graph, "rules", {}) or {}
        return {rid for rid, r in rules.items() if cls.is_participating(r)}

    # ============================================================
    # 内部
    # ============================================================

    @staticmethod
    def _empty_graph():
        return RuleGraph() if RuleGraph else None

    @staticmethod
    def _ensure_dir(path: str) -> None:
        d = os.path.dirname(os.path.abspath(path))
        if d and not os.path.exists(d):
            os.makedirs(d, exist_ok=True)


# ============================================================
# 自测入口
# ============================================================

if __name__ == "__main__":
    import sys as _sys
    import tempfile as _tf
    _proj_root = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))
    if _proj_root not in _sys.path:
        _sys.path.insert(0, _proj_root)
    from elr_sellm.core.deep_reasoning_abstractions import Rule, RuleType, RuleSource

    store = RuleStore(path=os.path.join(_tf.gettempdir(), "_rule_store_selftest.json"))
    g = RuleGraph()
    g.add_rule(Rule(id="T-1", type=RuleType.THEOREM, name="测试蕴含",
                    formal_expression="imp(下雨, 地面湿)", inputs=["下雨"], outputs=["地面湿"],
                    source=RuleSource.EXTRACTED, confidence=0.85))
    print("save:", store.save(g))
    g2 = store.load()
    print("load note:", store.last_load_note, "| rules:", len(g2.rules),
          "| layer stats:", store.count_by_layer(g2))
    # 坏文件回退
    with open(store.path, "w", encoding="utf-8") as f:
        f.write("{ this is not json")
    g3 = store.load()
    print("corrupt load note:", store.last_load_note, "| rules:", len(g3.rules))
