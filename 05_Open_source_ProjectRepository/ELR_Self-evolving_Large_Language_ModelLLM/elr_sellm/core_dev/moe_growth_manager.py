# -*- coding: utf-8 -*-
"""
ELR-SELLM Phase N4：MoE 渐进生长管理器 + INT8 推理
------------------------------------------------
核心能力：
  1. 渐进扩容：G2→G3→G4，通过权重拷贝（左上角策略）从低 d_model 初始化高 d_model
  2. Embedding/Head 权重共享（G4 省 ~134M params）
  3. INT8 dynamic quantization 推理（torch.quantization.quantize_dynamic）
  4. Adafactor/AdamW 优化器切换（减训练内存）
  5. 权重持久化：原子写（复用 _atomic_save/load）
约束：
  - 训练在 G2/G3（fp32），推理在 G4（INT8）
  - 纯 torch + 标准库，无外部依赖
"""
from __future__ import annotations

import copy
import json
import os
from typing import Any, Dict, List, Optional, Tuple

from elr_sellm.core_dev.endogenous_trainer import (
    _atomic_save_state_dict, _atomic_load_state_dict, TRAINER_VERSION,
)
from elr_sellm.core_dev.endogenous_neural_network import (
    ENNManager, SCALE_CONFIGS,
)

try:
    import torch
    import torch.nn as nn
    import torch.optim as optim
    from torch.optim import AdamW
    HAS_TORCH = True
except Exception:
    torch = None
    nn = None
    optim = None
    AdamW = None
    HAS_TORCH = False

try:
    from torch.ao.quantization import quantize_dynamic
    HAS_QUANT = True
except Exception:
    HAS_QUANT = False


GROWTH_VERSION = "n4-v1"


def _copy_weight_top_left(src_tensor: torch.Tensor,
                          dst_tensor: torch.Tensor) -> torch.Tensor:
    """
    把 src tensor 拷贝到 dst tensor 的左上角，其余位置保留 dst 原值
    （通常是随机初始化的新参数）。
    支持 1D bias → 拷贝前 src_dim 个元素。
    """
    if src_tensor.shape == dst_tensor.shape:
        return src_tensor.clone()
    if src_tensor.dim() == 1:
        n = min(src_tensor.numel(), dst_tensor.numel())
        out = dst_tensor.clone()
        out[:n] = src_tensor[:n]
        return out
    if src_tensor.dim() == 2:
        r = min(src_tensor.shape[0], dst_tensor.shape[0])
        c = min(src_tensor.shape[1], dst_tensor.shape[1])
        out = dst_tensor.clone()
        out[:r, :c] = src_tensor[:r, :c]
        return out
    # 3D+ 用逐维裁剪兜底
    slices = tuple(slice(0, min(s, d)) for s, d in
                   zip(src_tensor.shape, dst_tensor.shape))
    out = dst_tensor.clone()
    out[slices] = src_tensor[slices]
    return out


# ============================================================
# Embedding ↔ Head 权重共享
# ============================================================
def tie_embedding_head(nn_module: nn.Module) -> None:
    """让 head.weight = embed.weight（参数别名，不额外占内存）。"""
    if hasattr(nn_module, "embed") and hasattr(nn_module, "head"):
        nn_module.head.weight = nn_module.embed.weight


# ============================================================
# 渐进生长：低 d_model 权重 → 高 d_model 初始化
# ============================================================
def _analytic_state_dict_shapes(
        scale: str) -> Dict[str, Tuple[int, ...]]:
    """
    从 SCALE_CONFIGS 解析出完整 ENN 的 state_dict key → shape 映射。
    不需要实例化模型！所有参数形状可以从配置项直接算出。
    """
    from elr_sellm.core_dev.endogenous_neural_network import SCALE_CONFIGS
    cfg = SCALE_CONFIGS[scale]
    d = cfg["d_model"]
    V = cfg["vocab_size"]
    n_exp = cfg["n_experts"]
    ffn = cfg["ffn"]
    nhead = cfg["nhead"]
    shared_l = cfg["shared_layers"]
    expert_l = cfg["expert_layers"]
    max_len = cfg["max_len"]

    shapes: Dict[str, Tuple[int, ...]] = {}

    # ---- 顶层 ----
    shapes["embed.weight"] = (V, d)
    shapes["pos.weight"] = (max_len, d)
    shapes["gate.weight"] = (n_exp, d)
    shapes["gate.bias"] = (n_exp,)
    shapes["head.weight"] = (V, d)
    shapes["head.bias"] = (V,)

    # ---- 辅助：单个 TransformerEncoderLayer 的参数 ----
    def _encoder_layer_shapes(prefix: str):
        # self_attn: in_proj(3d×d + 3d bias), out_proj(d×d + d bias)
        shapes[prefix + ".self_attn.in_proj_weight"] = (3 * d, d)
        shapes[prefix + ".self_attn.in_proj_bias"] = (3 * d,)
        shapes[prefix + ".self_attn.out_proj.weight"] = (d, d)
        shapes[prefix + ".self_attn.out_proj.bias"] = (d,)
        # FFN: linear1(d×ffn + ffn), linear2(ffn×d + d)
        shapes[prefix + ".linear1.weight"] = (ffn, d)
        shapes[prefix + ".linear1.bias"] = (ffn,)
        shapes[prefix + ".linear2.weight"] = (d, ffn)
        shapes[prefix + ".linear2.bias"] = (d,)
        # LayerNorm 1 & 2
        shapes[prefix + ".norm1.weight"] = (d,)
        shapes[prefix + ".norm1.bias"] = (d,)
        shapes[prefix + ".norm2.weight"] = (d,)
        shapes[prefix + ".norm2.bias"] = (d,)

    # ---- shared: TransformerEncoder 包含 shared_layers 个 layer ----
    for li in range(shared_l):
        _encoder_layer_shapes("shared.layers.{0}".format(li))

    # ---- experts: ModuleList[n_exp]，每个 expert 有 expert_layers 个 layer ----
    for ei in range(n_exp):
        for li in range(expert_l):
            _encoder_layer_shapes(
                "experts.{0}.layers.{1}".format(ei, li))

    return shapes


def grow_state_dict(src_state: Dict[str, torch.Tensor],
                    src_scale: str,
                    dst_scale: str
                    ) -> Dict[str, torch.Tensor]:
    """
    把 G{src_scale} 的 state_dict 渐进生长到 G{dst_scale}。
    内存零拷贝：直接从 SCALE_CONFIGS 解析 shape，不实例化模型。
    """
    if not HAS_TORCH:
        return {}

    # 直接从配置解析 dst tensor shape
    dst_shapes = _analytic_state_dict_shapes(dst_scale)

    grown: Dict[str, torch.Tensor] = {}
    for key, dst_shape in dst_shapes.items():
        dst_tensor = torch.randn(*dst_shape) * 0.01
        if key in src_state:
            src_tensor = src_state[key]
            grown[key] = _copy_weight_top_left(src_tensor, dst_tensor)
        else:
            grown[key] = dst_tensor
    return grown


# ============================================================
# INT8 dynamic quantization 推理
# ============================================================
def quantize_int8_inference(nn_module: nn.Module,
                            target_modules: Optional[List[str]] = None
                            ) -> nn.Module:
    """
    用 torch.ao.quantization.quantize_dynamic 对指定子模块做 INT8 量化。
    默认只量化 shared + experts（跳过 head/gate/embed），避免精度损失和 mask 冲突。
    """
    if not HAS_TORCH or not HAS_QUANT:
        return nn_module
    try:
        nn_module.eval()
        # 收集要量化的子模块实例
        modules_list = []
        if target_modules is None:
            target_modules = ["shared", "experts"]
        for name in target_modules:
            if hasattr(nn_module, name):
                modules_list.append(getattr(nn_module, name))
        if not modules_list:
            return nn_module
        q_model = quantize_dynamic(
            nn_module,
            {nn.Linear},
            dtype=torch.qint8,
            modules_to_quantize=modules_list,
        )
        return q_model
    except Exception:
        return nn_module


# ============================================================
# MoEGrowthManager
# ============================================================
class MoEGrowthManager:
    """
    管理 ENN 的渐进扩容 + INT8 推理。
    用法：
      mgr = MoEGrowthManager(rb.enn)
      mgr.train_at("G2", samples)        # G2 fp32 训练
      mgr.grow_to("G3")                  # 渐进生长到 G3
      mgr.grow_to("G4")                  # 渐进生长到 G4
      mgr.quantize_int8()                # 推理 INT8
      mgr.save("/path/to/g4.pt")
      mgr.load("/path/to/g4.pt")
    """

    def __init__(self, enn_manager: ENNManager,
                 weight_path: Optional[str] = None):
        self._mgr = enn_manager
        self._weight_path = weight_path or os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "..", "data", "enn_grow.pt")
        self._quantized = False

    # ---- scale 查询 ----
    def current_scale(self) -> str:
        return self._mgr.get_scale()

    def param_count(self) -> int:
        if not self._mgr.is_ready():
            return 0
        return self._mgr.nn.param_count()

    # ---- 渐进生长 ----
    def grow_to(self, target_scale: str) -> Dict[str, Any]:
        """
        从当前 scale 渐进生长到 target_scale。
        策略：把当前权重拷贝到新模型的左上角，新位置/新层随机初始化。
        生长后可以继续 fine-tune 收敛。
        """
        if not HAS_TORCH:
            return {"ok": False, "note": "torch_unavailable"}
        if target_scale not in SCALE_CONFIGS:
            return {"ok": False, "note": "unknown_scale:{0}".format(
                target_scale)}

        src_scale = self._mgr.get_scale()
        if src_scale == target_scale:
            return {"ok": True, "note": "same_scale",
                    "param_count": self.param_count()}

        # 确保当前 ENN 已加载
        if not self._mgr.is_ready():
            return {"ok": False, "note": "enn_not_ready"}
        if self._mgr.nn is None:
            return {"ok": False, "note": "enn_not_ready"}

        # 生长：原权重 → 新 state_dict
        src_state = self._mgr.nn.state_dict()
        try:
            new_state = grow_state_dict(src_state, src_scale, target_scale)
        except Exception as e:
            return {"ok": False,
                    "note": "grow_failed:{0}:{1}".format(
                        type(e).__name__, e)}

        # 重建 ENN 到新 scale
        self._mgr.rebuild(scale=target_scale)
        if self._mgr.nn is None:
            return {"ok": False, "note": "enn_rebuild_failed"}

        # 加载生长后的权重（strict=False 允许新增参数随机）
        missing, unexpected = self._mgr.nn.load_state_dict(
            new_state, strict=False)

        # 权重共享
        tie_embedding_head(self._mgr.nn)

        self._mgr.nn.eval()
        return {
            "ok": True,
            "note": "grown",
            "from": src_scale,
            "to": target_scale,
            "param_count": self.param_count(),
            "missing": missing,
            "unexpected": unexpected,
        }

    # ---- INT8 量化 ----
    def quantize_int8(self) -> Dict[str, Any]:
        """
        对当前 ENN 做 INT8 dynamic quantization（仅推理用）。
        quantize_dynamic 返回新模型（原模型不改动），替换后 del 旧模型 + gc。
        """
        import gc as _gc
        if not self._mgr.is_ready():
            return {"ok": False, "note": "enn_not_ready"}
        if not HAS_QUANT:
            return {"ok": False, "note": "quant_unavailable"}
        try:
            old_nn = self._mgr.nn
            old_nn.eval()
            q_model = quantize_int8_inference(old_nn)
            if q_model is old_nn:
                return {"ok": False, "note": "quant_noop"}
            # 替换 + 释放旧 fp32 模型
            self._mgr.nn = q_model
            del old_nn
            _gc.collect()
            self._quantized = True
            return {"ok": True, "note": "quantized_int8",
                    "scale": self._mgr.get_scale()}
        except Exception as e:
            return {"ok": False, "note": "quant_failed:{0}:{1}".format(
                type(e).__name__, e)}

    @property
    def is_quantized(self) -> bool:
        return self._quantized

    # ---- 持久化 ----
    def save(self) -> Dict[str, Any]:
        if not self._mgr.is_ready() or self._mgr.nn is None:
            return {"ok": False, "note": "enn_not_ready"}
        state = {"enn": self._mgr.nn.state_dict()}
        meta = {
            "version": GROWTH_VERSION,
            "trainer_version": TRAINER_VERSION,
            "scale": self._mgr.get_scale(),
            "param_count": self.param_count(),
            "quantized": self._quantized,
            "tie_emb_head": True,
        }
        return _atomic_save_state_dict(state, self._weight_path, meta=meta)

    def load(self, path: Optional[str] = None) -> Dict[str, Any]:
        p = path or self._weight_path
        res = _atomic_load_state_dict(p, expected_version=GROWTH_VERSION)
        if not res["ok"]:
            return res
        meta = res["meta"]
        scale = meta.get("scale", "G2")
        # 重建 ENN 到正确 scale
        self._mgr.rebuild(scale=scale)
        if self._mgr.nn is None:
            return {"ok": False, "note": "enn_not_ready"}
        self._mgr.nn.load_state_dict(res["state_dict"]["enn"], strict=False)
        tie_embedding_head(self._mgr.nn)
        self._mgr.nn.eval()
        self._quantized = bool(meta.get("quantized", False))
        return {"ok": True, "note": "loaded",
                "scale": scale, "param_count": self.param_count(),
                "meta": meta}

    # ---- 训练辅助 ----
    def build_optimizer(self, optimizer_type: str = "adamw",
                        lr: float = 1e-4) -> Any:
        """构建优化器（支持 adamw / sgd）。"""
        if not self._mgr.is_ready() or self._mgr.nn is None:
            return None
        params = list(self._mgr.nn.parameters())
        if optimizer_type == "adamw":
            return AdamW(params, lr=lr, weight_decay=0.01)
        elif optimizer_type == "sgd":
            return optim.SGD(params, lr=lr, momentum=0.9)
        else:
            return AdamW(params, lr=lr)


# ============================================================
# P1-6: N4.5 生长闸门自动化（GrowthGate）
# 纯标准库，无 torch 依赖；根据规则密度 + 训练收敛 + 域覆盖判定是否该 grow
# ============================================================

# 各 scale 触发生长的规则数阈值（规则越多 → 需要更大的模型容量）
_RULE_THRESHOLDS = {
    "tiny": {"next": "G0", "rule_count": 0},       # tiny→G0：有规则就升
    "G0":   {"next": "G1", "rule_count": 50},      # 50 条规则
    "G1":   {"next": "G2", "rule_count": 200},     # 200 条规则
    "G2":   {"next": "G3", "rule_count": 500},     # 500 条规则（知识密度足够）
    "G3":   {"next": "G4", "rule_count": 2000},    # 2000 条规则
    "G4":   {"next": None, "rule_count": None},    # G4 是硬件 fp32 极限（进程 6.2GB，需 ≥32GB RAM）
}

# 收敛判据：最近 K epoch loss 下降百分比
_CONVERGENCE_WINDOW = 5          # 看最近 5 个 epoch
_CONVERGENCE_THRESHOLD = 0.05    # 下降 <5% → 认为收敛，可以 grow

# 域覆盖：需要五域中有多少域有仿真轨迹
_MIN_DOMAIN_COVERAGE = 4


class GrowthGate:
    """
    N4.5 生长闸门：根据规则密度 + 训练收敛 + 域覆盖判定是否该 grow_to(target_scale)。
    纯标准库，无 torch 依赖；所有判定因子都是可序列化的 dict，方便跨进程传递。

    三因子同时满足才触发（ALL 逻辑）：
      1. rule_count ≥ 该 scale 阈值（知识密度驱动）
      2. loss_history 最近 K epoch 下降 <5%（收敛判据：当前 scale 已经榨干）
      3. domain_coverage ≥ 最小域覆盖（五域至少有 4 域有仿真轨迹）

    硬件边界：G4 在 fp32 下需 ≥32GB RAM（进程 6.2GB），因此 G3→G4 默认只建议
    在 INT8 推理时触发（由调用方通过 allow_g4_int8=True 显式打开）。
    """

    def __init__(self, rule_count: int = 0,
                 loss_history: Optional[List[float]] = None,
                 domain_coverage: Optional[Dict[str, bool]] = None,
                 current_scale: str = "G0",
                 allow_g4_int8: bool = False) -> None:
        self.rule_count = int(rule_count)
        self.loss_history = list(loss_history or [])
        self.domain_coverage = dict(domain_coverage or {})
        self.current_scale = current_scale
        self.allow_g4_int8 = bool(allow_g4_int8)

    # ------------------------------------------------------------
    # 单因子判定（公开，方便调用方按需读取）
    # ------------------------------------------------------------

    def check_rule_density(self) -> Dict[str, Any]:
        """规则密度是否达标。"""
        t = _RULE_THRESHOLDS.get(self.current_scale, {})
        next_scale = t.get("next")
        threshold = t.get("rule_count")
        if next_scale is None or threshold is None:
            return {"ok": False, "next_scale": None, "reason": "at_max_scale",
                    "rule_count": self.rule_count, "threshold": None}
        ok = self.rule_count >= threshold
        return {"ok": ok, "next_scale": next_scale,
                "reason": None if ok else "rules_not_enough",
                "rule_count": self.rule_count, "threshold": threshold}

    def check_convergence(self) -> Dict[str, Any]:
        """最近 K epoch loss 是否收敛（下降 <5%）。"""
        if len(self.loss_history) < 2:
            return {"ok": False, "convergence": 1.0, "reason": "insufficient_history"}
        window = self.loss_history[-_CONVERGENCE_WINDOW:]
        first, last = window[0], window[-1]
        if first <= 0:
            return {"ok": False, "convergence": 1.0, "reason": "zero_loss"}
        drop = (first - last) / abs(first)
        ok = drop < _CONVERGENCE_THRESHOLD
        return {"ok": ok, "convergence": round(drop, 4),
                "reason": None if ok else "still_improving",
                "window_start": first, "window_end": last}

    def check_domain_coverage(self) -> Dict[str, Any]:
        """五域覆盖是否达标。"""
        covered = sum(1 for v in self.domain_coverage.values() if v)
        ok = covered >= _MIN_DOMAIN_COVERAGE
        return {"ok": ok, "covered": covered,
                "min_required": _MIN_DOMAIN_COVERAGE,
                "reason": None if ok else "insufficient_domains"}

    # ------------------------------------------------------------
    # 综合判定
    # ------------------------------------------------------------

    def should_grow(self) -> Dict[str, Any]:
        """
        三因子 AND 判定是否应该触发 grow_to(next_scale)。

        Returns:
            {"should_grow": bool, "next_scale": str|None,
             "reason": str, "rule": {...}, "convergence": {...}, "domain": {...}}
            reason 可能值：at_max_scale / rules_not_enough / still_improving /
                         insufficient_domains / g4_blocked_fp32 / ok
        """
        r = self.check_rule_density()
        if not r["ok"]:
            return {"should_grow": False, "next_scale": r["next_scale"],
                    "reason": r["reason"], "rule": r, "convergence": {},
                    "domain": {}}

        c = self.check_convergence()
        if not c["ok"]:
            return {"should_grow": False, "next_scale": r["next_scale"],
                    "reason": c["reason"], "rule": r, "convergence": c,
                    "domain": {}}

        d = self.check_domain_coverage()
        if not d["ok"]:
            return {"should_grow": False, "next_scale": r["next_scale"],
                    "reason": d["reason"], "rule": r, "convergence": c,
                    "domain": d}

        # G3→G4 硬件边界：fp32 极限
        if r["next_scale"] == "G4" and not self.allow_g4_int8:
            return {"should_grow": False, "next_scale": "G4",
                    "reason": "g4_blocked_fp32",
                    "rule": r, "convergence": c, "domain": d}

        return {"should_grow": True, "next_scale": r["next_scale"],
                "reason": "ok", "rule": r, "convergence": c, "domain": d}

    # ------------------------------------------------------------
    # 便捷：从已有 dict 重建
    # ------------------------------------------------------------

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "GrowthGate":
        return cls(
            rule_count=data.get("rule_count", 0),
            loss_history=data.get("loss_history"),
            domain_coverage=data.get("domain_coverage"),
            current_scale=data.get("current_scale", "G0"),
            allow_g4_int8=bool(data.get("allow_g4_int8", False)),
        )


# ============================================================
# 便捷函数：一键从低到高生长 + 保存
# ============================================================
def grow_and_save(enn_manager: ENNManager,
                  target: str = "G4",
                  weight_path: Optional[str] = None
                  ) -> Dict[str, Any]:
    """从当前 scale 逐步生长到 target，权重共享 + 保存。"""
    gm = MoEGrowthManager(enn_manager, weight_path=weight_path)
    cur = gm.current_scale()
    order = ["tiny", "G0", "G1", "G2", "G3", "G4"]
    if cur not in order or target not in order:
        return {"ok": False, "note": "invalid_scale"}
    path_start = order.index(cur)
    path_end = order.index(target)
    if path_end < path_start:
        return {"ok": False, "note": "cannot_shrink_scale"}

    # 逐步生长
    for step in range(path_start + 1, path_end + 1):
        next_scale = order[step]
        res = gm.grow_to(next_scale)
        if not res["ok"]:
            return res

    # 保存
    save_res = gm.save()
    save_res["grown_from"] = cur
    save_res["grown_to"] = target
    return save_res
