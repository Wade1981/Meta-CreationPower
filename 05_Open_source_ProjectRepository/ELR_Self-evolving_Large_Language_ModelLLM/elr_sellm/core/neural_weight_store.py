# -*- coding: utf-8 -*-
"""
ELR-SELLM 右脑深度推理架构 · Phase E.2
神经种子适配器持久化层（Neural Weight Store）—— 端侧自生长闭环的存储地基

职责：把端侧 LoRA 适配器权重（可训练、<10MB 的生长增量）与训练元数据跨会话
落盘 / 启动加载，让硅基伙伴在交互中学到的神经调整不再随进程结束而丢失。
种子基座（~300MB，算力中心育种产出）冻结、不复制，只记录其 sha256 用于绑定校验。

设计要点（对齐 D.1 RuleStore 的成熟模式）：
  - 原子写：同目录临时文件 + fsync + os.replace，杜绝半写损坏，异常清理 .tmp；
  - 加载容错（D-01 缺失可见）：文件缺失 / JSON 损坏 / 格式非法 / 存储版本不支持 /
    基座版本不匹配 一律回退「无适配器（纯种子基座）」，并在 last_load_note 显式
    记录原因，绝不崩溃、绝不把来历不明的权重注入模型；
  - 基座绑定：保存时记录 base_sha（种子文件 sha256），加载时可校验——适配器与
    基座版本不匹配则丢弃适配器（版本错配的低秩增量会污染输出）；
  - 张量转换：torch.Tensor / numpy.ndarray / 原生 list 均可保存（torch/numpy 延迟
    导入，模块本身纯标准库，无 torch 环境也能完成存取与降级）；
  - 纯标准库，Python 3.9 兼容。

存储格式（JSON）：
  {
    "version": "e2",
    "saved_at": <ts>,
    "base_sha": "<种子基座 sha256，可为 null（未绑定）>",
    "adapter": {"<权重名>": <嵌套 list 数值树>},
    "param_count": <适配器标量参数总数>,
    "meta": {"train_steps": n, "sample_count": n, "avg_loss": float|null,
             "last_trained_at": ts, "base_version": str|null, "adapter_rank": int|null}
  }

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-04
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from typing import Any, Dict, Optional

_STORE_VERSION = "e2"

# 训练元数据默认值（加载缺失字段时的兜底）
_DEFAULT_META = {
    "train_steps": 0,        # 累计训练步数
    "sample_count": 0,       # 累计学习样本数
    "avg_loss": None,        # 最近平均损失
    "last_trained_at": None, # 最后训练时间
    "base_version": None,    # 种子基座版本标签
    "adapter_rank": None,    # LoRA 秩
}


def _default_store_path() -> str:
    """默认适配器路径：<包根>/elr_sellm/data/neural_adapter.json"""
    # core/neural_weight_store.py → 上两级为 elr_sellm/
    pkg_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(pkg_dir, "data", "neural_adapter.json")


def compute_file_sha256(path: str, chunk_size: int = 1 << 20) -> str:
    """计算文件 sha256（分块读取，适配数百 MB 种子基座）"""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            block = f.read(chunk_size)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def _tensor_to_list(x: Any) -> Any:
    """
    把权重张量转换为 JSON 可序列化的嵌套 list。
    支持 torch.Tensor（鸭子类型，不 import torch）/ numpy.ndarray / 原生数值结构。
    """
    # torch.Tensor：.detach().cpu().tolist()
    if hasattr(x, "detach") and callable(getattr(x, "detach", None)):
        return x.detach().cpu().tolist()
    if isinstance(x, (list, tuple)):
        return [_tensor_to_list(v) for v in x]
    if isinstance(x, bool):
        return int(x)
    if isinstance(x, (int, float)):
        return x
    # numpy.ndarray：.tolist()
    if hasattr(x, "tolist") and callable(getattr(x, "tolist", None)):
        return x.tolist()
    # numpy 标量（np.float32 等）：.item()
    if hasattr(x, "item") and callable(getattr(x, "item", None)):
        return x.item()
    raise TypeError("不支持的权重张量类型: {0}".format(type(x).__name__))


def _count_leaves(x: Any) -> int:
    """统计数值树中的标量参数数"""
    if isinstance(x, list):
        return sum(_count_leaves(v) for v in x)
    return 1


def _is_numeric_tree(x: Any) -> bool:
    """校验加载出的权重树是否全为数值"""
    if isinstance(x, list):
        return all(_is_numeric_tree(v) for v in x)
    return isinstance(x, (int, float)) and not isinstance(x, bool)


class NeuralStore:
    """
    神经适配器持久化层

    用法：
        store = NeuralStore()                            # 默认 elr_sellm/data/neural_adapter.json
        store.save(lora_state_dict, meta={...}, base_sha=seed_sha)  # 原子落盘
        result = store.load()                            # 启动加载（缺失/损坏/错配回退空）
        result = store.load_tensors(base_path=seed_path) # 直接拿 torch 张量（延迟导入 torch）
    """

    def __init__(self, path: Optional[str] = None) -> None:
        self.path = path or _default_store_path()
        self.last_save_path: Optional[str] = None
        self.last_saved_at: Optional[float] = None
        self.last_load_note: str = "not_loaded"

    # ============================================================
    # 保存
    # ============================================================

    def save(self, adapter_weights: Dict[str, Any], meta: Optional[Dict[str, Any]] = None,
             base_sha: Optional[str] = None, path: Optional[str] = None) -> Dict[str, Any]:
        """
        原子落盘 LoRA 适配器权重与训练元数据。

        Args:
            adapter_weights: {权重名: torch.Tensor / np.ndarray / list}，非空
            meta: 训练元数据（train_steps/sample_count/avg_loss 等，缺省补默认）
            base_sha: 种子基座 sha256（绑定校验用，未绑定时可传 None）
        Returns:
            {"ok": bool, "path": str, "param_count": int, "saved_at": ts, "note": str}
        """
        target = path or self.path
        self._ensure_dir(target)

        tmp_path = None
        try:
            if not isinstance(adapter_weights, dict) or not adapter_weights:
                raise ValueError("adapter_weights 必须是非空 dict")

            adapter: Dict[str, Any] = {}
            param_count = 0
            for name, w in adapter_weights.items():
                if not isinstance(name, str):
                    raise ValueError("权重名必须是字符串: {0!r}".format(name))
                tree = _tensor_to_list(w)
                if not _is_numeric_tree(tree):
                    raise ValueError("权重 {0} 含非数值内容".format(name))
                adapter[name] = tree
                param_count += _count_leaves(tree)

            full_meta = dict(_DEFAULT_META)
            if meta:
                for k, v in meta.items():
                    full_meta[k] = v
            if full_meta.get("last_trained_at") is None:
                full_meta["last_trained_at"] = time.time()

            payload = {
                "version": _STORE_VERSION,
                "saved_at": time.time(),
                "base_sha": base_sha,
                "adapter": adapter,
                "param_count": param_count,
                "meta": full_meta,
            }

            # 原子写：同目录临时文件 + os.replace（同卷原子替换）
            dir_name = os.path.dirname(os.path.abspath(target)) or "."
            fd, tmp_path = tempfile.mkstemp(
                prefix=".neural_store_", suffix=".tmp", dir=dir_name)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, target)
            tmp_path = None

            self.last_save_path = target
            self.last_saved_at = payload["saved_at"]
            return {
                "ok": True,
                "path": target,
                "param_count": param_count,
                "saved_at": payload["saved_at"],
                "note": "saved",
            }
        except Exception as e:
            return {"ok": False, "path": target, "param_count": 0,
                    "saved_at": None,
                    "note": "save_failed: {0}: {1}".format(type(e).__name__, e)}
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

    def load(self, path: Optional[str] = None,
             expected_base_sha: Optional[str] = None,
             base_path: Optional[str] = None) -> Dict[str, Any]:
        """
        加载适配器；任何异常/错配一律回退空结果（D-01 缺失可见，绝不注入来历不明权重）。

        Args:
            expected_base_sha: 期望的种子基座 sha（不一致则丢弃适配器）
            base_path: 种子基座文件路径（给出则现场算 sha 比对）
        Returns:
            {"loaded": bool, "adapter": {名: 嵌套list}, "meta": {...},
             "base_sha": str|None, "param_count": int, "saved_at": ts|None,
             "note": str}
            note 取值：file_missing / corrupt:* / invalid_format:* / version_unsupported:* /
                      version_mismatch / loaded / loaded_verified / loaded_unbound
        """
        target = path or self.path

        if not os.path.exists(target):
            self.last_load_note = "file_missing"
            return self._empty_result("file_missing")

        try:
            with open(target, "r", encoding="utf-8") as f:
                payload = json.load(f)
        except (json.JSONDecodeError, OSError, UnicodeDecodeError) as e:
            self.last_load_note = "corrupt: {0}".format(type(e).__name__)
            return self._empty_result(self.last_load_note)

        if not isinstance(payload, dict):
            self.last_load_note = "invalid_format: root_not_object"
            return self._empty_result(self.last_load_note)

        ver = payload.get("version")
        if ver is not None and ver != _STORE_VERSION:
            self.last_load_note = "version_unsupported: {0}".format(ver)
            return self._empty_result(self.last_load_note)

        adapter = payload.get("adapter")
        if not isinstance(adapter, dict) or not adapter:
            self.last_load_note = "invalid_format: no_adapter"
            return self._empty_result(self.last_load_note)

        for name, tree in adapter.items():
            if not isinstance(name, str) or not _is_numeric_tree(tree):
                self.last_load_note = "invalid_format: bad_adapter_tensor"
                return self._empty_result(self.last_load_note)

        # 基座绑定校验
        payload_sha = payload.get("base_sha")
        expected = expected_base_sha
        if expected is None and base_path is not None:
            try:
                expected = compute_file_sha256(base_path)
            except OSError:
                expected = None  # 基座文件不可读 → 不做绑定校验，按未校验加载

        if expected is not None:
            if payload_sha is None:
                note = "loaded_unbound"      # 适配器未记录基座来源：可用但未验证
            elif payload_sha != expected:
                self.last_load_note = "version_mismatch"
                return self._empty_result("version_mismatch")
            else:
                note = "loaded_verified"     # 基座 sha 一致：已验证
        else:
            note = "loaded"

        meta = payload.get("meta")
        if not isinstance(meta, dict):
            meta = {}

        result = {
            "loaded": True,
            "adapter": adapter,
            "meta": meta,
            "base_sha": payload_sha,
            "param_count": sum(_count_leaves(v) for v in adapter.values()),
            "saved_at": payload.get("saved_at"),
            "note": note,
        }
        self.last_load_note = note
        return result

    def load_tensors(self, path: Optional[str] = None,
                     expected_base_sha: Optional[str] = None,
                     base_path: Optional[str] = None,
                     device: str = "cpu") -> Dict[str, Any]:
        """
        加载并转换为 torch 张量（torch 延迟导入；无 torch 环境返回 tensors=None 并标注）。
        返回在 load() 结果基础上增加 "tensors": {名: torch.Tensor} 与 "device"。
        """
        result = self.load(path=path, expected_base_sha=expected_base_sha,
                           base_path=base_path)
        if not result["loaded"]:
            result["tensors"] = None
            return result

        try:
            import torch
        except ImportError:
            result["tensors"] = None
            result["note"] = result["note"] + "+torch_unavailable"
            self.last_load_note = result["note"]
            return result

        tensors = {}
        for name, tree in result["adapter"].items():
            tensors[name] = torch.tensor(tree, dtype=torch.float32, device=device)
        result["tensors"] = tensors
        result["device"] = str(next(iter(tensors.values())).device) if tensors else None
        return result

    # ============================================================
    # 内部
    # ============================================================

    @staticmethod
    def _empty_result(note: str) -> Dict[str, Any]:
        return {"loaded": False, "adapter": {}, "meta": {}, "base_sha": None,
                "param_count": 0, "saved_at": None, "note": note}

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

    store = NeuralStore(path=os.path.join(_tf.gettempdir(), "_neural_store_selftest.json"))
    weights = {"lora_A": [[0.1, 0.2], [0.3, 0.4]], "lora_B": [1.0, 2.0, 3.0]}
    print("save:", store.save(weights, meta={"train_steps": 10}, base_sha="abc"))
    r = store.load()
    print("load note:", r["note"], "| params:", r["param_count"],
          "| steps:", r["meta"].get("train_steps"), "| tensors:", list(r["adapter"].keys()))
    r2 = store.load(expected_base_sha="WRONG")
    print("mismatch note:", r2["note"], "| loaded:", r2["loaded"])
    with open(store.path, "w", encoding="utf-8") as f:
        f.write("{ broken json")
    r3 = store.load()
    print("corrupt note:", r3["note"], "| loaded:", r3["loaded"])
