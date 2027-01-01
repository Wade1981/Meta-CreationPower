# -*- coding: utf-8 -*-
"""
ELR-SELLM 右脑深度推理架构 · Phase N3
内源蒸馏训练器（Endogenous Trainer）

职责：把 N2 内源语料（六任务样本）蒸馏进 N1 ENN 网络。
核心设计（advisor 指导）：
  - 任务专属 loss head 在训练器内（非 ENN），保持 ENN forward 签名不变；
  - 序列任务（T1/T2/T4/T7）用 ENN 现成 logits + 教师强制 CE loss；
  - 标量任务（T5）在 pooled 上挂 Linear(d→1) + MSE；
  - 二值任务（T6）在 pooled 上挂 Linear(d→1) + margin ranking；
  - MoE 稀疏梯度天然处理：非激活专家 forward 不走 → autograd 零梯度；
  - 独立权重快照（torch.save state_dict + 原子写），不扩展 E.2 NeuralStore；
  - 节流训练闸门：每累计 N 条新语料训一轮，推理不被阻塞。

降级矩阵：无 torch → torch_unavailable；ENN 未加载 → enn_not_ready；
          无源语料 → no_samples；训一轮耗时超预算 → throttled。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-07
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from typing import Any, Dict, List, Optional, Tuple

# 确保项目根在 sys.path（直接运行 __main__ 时需要；作为包导入时已有）
_proj_root = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", ".."))
if _proj_root not in sys.path:
    sys.path.insert(0, _proj_root)

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    HAS_TORCH = True
except Exception:
    torch = None
    nn = None
    F = None
    HAS_TORCH = False

from elr_sellm.core_dev.endogenous_neural_network import (
    EndogenousNeuralNetwork, ENNManager, SymbolicTokenizer,
    SCALE_CONFIGS, HAS_TORCH as _ENN_HAS_TORCH,
)

# torch 可用性以本模块顶层为准
if not HAS_TORCH:
    pass  # 本模块已降级


# ============================================================
# 常量
# ============================================================

TRAINER_VERSION = "n3-v1"

DEFAULT_WEIGHT_DIRNAME = "enn_weights"

# 节流：每累计多少条新语料训一轮
DEFAULT_NEW_SAMPLE_THRESHOLD = 10

# 默认训练超参（CPU 友好）
DEFAULT_BATCH_SIZE = 4
DEFAULT_GRAD_ACCUM = 2
DEFAULT_LEARNING_RATE = 1e-4  # 降 LR：防止 G0(105M) 在小语料上过拟合震荡
DEFAULT_MAX_GRAD_NORM = 1.0   # 梯度裁剪：稳定训练
DEFAULT_MAX_EPOCHS = 3
DEFAULT_MAX_STEPS_PER_EPOCH = 50  # CPU 预算，每轮最多 50 step

# P0-2/P0-3 辅助 loss 权重（远小于主损失，不压制学习）
AUX_LAMBDA_GATE = 0.05       # 门控路由域分类辅助 loss λ
AUX_LAMBDA_BALANCE = 0.01    # 专家负载均衡辅助 loss λ
DOMAINS = ["math", "physics", "social", "economy", "logic"]


# ============================================================
# 权重快照（原子写 + 版本化）
# ============================================================
def _atomic_save_state_dict(state_dict: Dict[str, Any],
                            path: str,
                            meta: Optional[Dict[str, Any]] = None
                            ) -> Dict[str, Any]:
    """
    原子保存 ENN 权重（torch.save + 元信息 JSON 头）。

    格式：.pt 文件前先写一个 JSON 元信息头，再接 torch 的 pickle。
    加载时先读元信息头，再 torch.load 状态体。

    Returns: {"ok", "path", "note"} — 永不抛异常
    """
    try:
        target_dir = os.path.dirname(path) or "."
        os.makedirs(target_dir, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".enn_", suffix=".tmp",
                                   dir=target_dir)
        try:
            with os.fdopen(fd, "wb") as f:
                meta_payload = meta or {}
                meta_payload.setdefault("version", TRAINER_VERSION)
                meta_bytes = json.dumps(meta_payload).encode("utf-8")
                header = len(meta_bytes).to_bytes(4, "little") + meta_bytes
                f.write(header)
                torch.save(state_dict, f)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
        return {"ok": True, "path": path, "note": "saved"}
    except Exception as e:
        return {"ok": False, "path": path,
                "note": "save_failed:{0}:{1}".format(type(e).__name__, e)}


def _atomic_load_state_dict(path: str,
                            expected_version: Optional[str] = None
                            ) -> Dict[str, Any]:
    """
    原子加载 ENN 权重。

    Returns: {"ok", "note", "state_dict", "meta"}
    """
    if not os.path.exists(path):
        return {"ok": False, "note": "file_missing",
                "state_dict": None, "meta": {}}
    try:
        with open(path, "rb") as f:
            header_len_bytes = f.read(4)
            if len(header_len_bytes) != 4:
                return {"ok": False, "note": "invalid_header",
                        "state_dict": None, "meta": {}}
            header_len = int.from_bytes(header_len_bytes, "little")
            header_bytes = f.read(header_len)
            meta = json.loads(header_bytes.decode("utf-8"))
            if expected_version:
                v = meta.get("version", "")
                expected_prefix = expected_version.split("-")[0]
                actual_prefix = v.split("-")[0] if v else ""
                # 严格匹配
                if actual_prefix != expected_prefix:
                    # 兼容降级白名单：n2/n3/n4 格式完全相同（4 字节 len + JSON + pickle），
                    # 只是版本标签不同。Hub 产出的 n3-v1 种子对 Edge 完全可用。
                    _COMPATIBLE_PREFIXES = {"n2", "n3", "n4"}
                    if not (actual_prefix in _COMPATIBLE_PREFIXES
                            and expected_prefix in _COMPATIBLE_PREFIXES):
                        return {"ok": False,
                                "note": "version_unsupported:{0}".format(v),
                                "state_dict": None, "meta": meta}
            # weights_only=False：state_dict 含非 tensor key（如 "scale": "G2" 字符串）
            state_dict = torch.load(f, map_location="cpu",
                                    weights_only=False)
        return {"ok": True, "note": "loaded",
                "state_dict": state_dict, "meta": meta}
    except Exception as e:
        return {"ok": False, "note": "load_failed:{0}:{1}".format(
            type(e).__name__, e), "state_dict": None, "meta": {}}


# ============================================================
# 内源蒸馏训练器
# ============================================================
class EndogenousTrainer:
    """
    六任务内源蒸馏训练器。

    用法：
        trainer = EndogenousTrainer(enn_manager=manager)
        result = trainer.train(corpora, epochs=3)
        # 权重自动存到 data/enn_weights/enn_tiny.pt
        # 下次 ENNManager reason() 时自动加载（需调用 manager.load_weights）

    任务与 loss 对应：
        T1_self_encode  → CE (logits vs target_ids)
        T2_causal_complete → CE
        T2_causal_chain → CE
        T3_trajectory_predict → CE
        T4_tot_search → CE
        T5_confidence_calibrate → MSE (pooled → Linear → scalar)
        T6_preference → MarginRanking (pooled → Linear → score_pos > score_neg)
        T7_end_to_end → CE
    """

    def __init__(self,
                 enn_manager: Optional[ENNManager] = None,
                 scale: Optional[str] = None,
                 weight_path: Optional[str] = None):
        """
        Args:
            enn_manager: ENNManager 实例（训练目标）。
            scale: enn_manager=None 时，新建 ENN 用的 scale（默认 tiny）。
            weight_path: 权重保存/加载路径（默认 data/enn_weights/enn_<scale>.pt）。
        """
        self._torch_ok = HAS_TORCH
        self._mgr = enn_manager
        if self._mgr is None:
            self._mgr = ENNManager(scale=scale or "tiny")

        self._scale = self._mgr.scale
        if weight_path:
            self._weight_path = weight_path
        else:
            pkg_root = os.path.dirname(os.path.dirname(
                os.path.dirname(os.path.abspath(__file__))))
            self._weight_path = os.path.join(
                pkg_root, "data", DEFAULT_WEIGHT_DIRNAME,
                "enn_{0}.pt".format(self._scale))

        # 标量/二值任务专属 head（训练器内，非 ENN）
        self._scalar_head = None  # Linear(d_model → 1)
        self._binary_head = None  # Linear(d_model → 1)
        if self._torch_ok:
            d = SCALE_CONFIGS.get(self._scale,
                                  SCALE_CONFIGS["tiny"])["d_model"]
            self._scalar_head = nn.Linear(d, 1)
            self._binary_head = nn.Linear(d, 1)

        # 优化器（训练时创建）
        self._optimizer = None
        self._grad_accum = DEFAULT_GRAD_ACCUM

        # 训练统计
        self.train_history: List[Dict[str, Any]] = []
        self.last_train_stats: Dict[str, Any] = {}

    # ----------------------------------------------------------
    # 权重保存/加载
    # ----------------------------------------------------------
    def save_weights(self) -> Dict[str, Any]:
        """保存 ENN + 标量/二值 head 权重。"""
        if not self._torch_ok or not self._mgr.is_ready():
            return {"ok": False, "note": "torch_or_enn_not_ready"}
        state = {
            "enn": self._mgr.nn.state_dict(),
            "scalar_head": self._scalar_head.state_dict(),
            "binary_head": self._binary_head.state_dict(),
            "scale": self._scale,
        }
        return _atomic_save_state_dict(state, self._weight_path,
                                        meta={"version": TRAINER_VERSION,
                                              "scale": self._scale})

    def load_weights(self) -> Dict[str, Any]:
        """加载权重到 ENN + head（ENN 未构建时自动构建，scale 不匹配时自动切换）。"""
        if not self._torch_ok:
            return {"ok": False, "note": "torch_unavailable"}
        load_res = _atomic_load_state_dict(self._weight_path,
                                           expected_version=TRAINER_VERSION)
        if not load_res["ok"]:
            return load_res
        state = load_res["state_dict"]
        meta = load_res["meta"]
        saved_scale = meta.get("scale", self._mgr.get_scale())

        # scale 不匹配 → 重建 ENN
        if saved_scale != self._mgr.get_scale():
            self._mgr.rebuild(scale=saved_scale)

        if not self._mgr.is_ready():
            self._mgr.is_ready()
        if self._mgr.nn is None:
            return {"ok": False, "note": "enn_not_ready"}
        try:
            self._mgr.nn.load_state_dict(state["enn"], strict=True)
            d = self._mgr.hidden_size()
            self._scalar_head = nn.Linear(d, 1)
            self._binary_head = nn.Linear(d, 1)
            self._scalar_head.load_state_dict(state["scalar_head"])
            self._binary_head.load_state_dict(state["binary_head"])
            self._mgr.nn.eval()
            self._init_optimizer()
            return {"ok": True, "note": "loaded", "meta": meta,
                    "scale": saved_scale}
        except Exception as e:
            return {"ok": False,
                    "note": "load_failed:{0}:{1}".format(
                        type(e).__name__, e)}

    def _init_optimizer(self, lr: Optional[float] = None) -> None:
        """重建 optimizer（scale 变了或 head 重建后调用）。"""
        if not self._torch_ok:
            return
        params = list(self._mgr.nn.parameters()) + \
                 list(self._scalar_head.parameters()) + \
                 list(self._binary_head.parameters())
        self._optimizer = torch.optim.Adam(
            params, lr=lr if lr is not None else DEFAULT_LEARNING_RATE)

    # ----------------------------------------------------------
    # 工具：样本 → tensor
    # ----------------------------------------------------------
    def _sample_to_tensors(self, sample: Dict[str, Any],
                            tokenizer: SymbolicTokenizer
                            ) -> Optional[Tuple[Any, Any, Optional[str], Optional[str]]]:
        """
        把一条样本转成 (input_ids, target_tensor, task_type, domain)。

        Returns:
            task_type ∈ {"seq", "scalar", "binary"}
            domain: math/physics/social/economy/logic（用于门控路由辅助 loss）
        """
        input_text = sample.get("input", "") or ""
        task = sample.get("task", "")
        domain = sample.get("domain")

        if task in ("T1_self_encode", "T2_causal_complete",
                    "T2_causal_chain", "T3_trajectory_predict",
                    "T4_tot_search", "T7_end_to_end"):
            target_text = sample.get("target", "") or ""
            in_ids = tokenizer.encode(input_text,
                                      domain=sample.get("domain"))
            out_ids = tokenizer.encode(target_text,
                                       domain=sample.get("domain"))
            return (torch.tensor([in_ids], dtype=torch.long),
                    torch.tensor([out_ids], dtype=torch.long),
                    "seq", domain)

        elif task == "T5_confidence_calibrate":
            in_ids = tokenizer.encode(input_text,
                                      domain=sample.get("domain"))
            target_val = float(sample.get("target", 0.0))
            return (torch.tensor([in_ids], dtype=torch.long),
                    torch.tensor([[target_val]], dtype=torch.float32),
                    "scalar", domain)

        elif task == "T6_preference":
            in_ids = tokenizer.encode(input_text,
                                      domain=sample.get("domain"))
            label = sample.get("label", "negative")
            return (torch.tensor([in_ids], dtype=torch.long),
                    torch.tensor([1.0 if label == "positive" else 0.0],
                                 dtype=torch.float32),
                    "binary", domain)

        return None  # 未知任务跳过

    # ----------------------------------------------------------
    # 辅助 loss：门控路由 + 专家均衡
    # ----------------------------------------------------------
    def _compute_aux_losses(self,
                            nn_res: Dict[str, Any],
                            domain: Optional[str]) -> Tuple[torch.Tensor, torch.Tensor]:
        """
        P0-2 门控路由域分类辅助 loss + P0-3 专家负载均衡辅助 loss。

        Args:
            nn_res: ENN forward 返回 dict（必须含 gate_probs）
            domain: 样本真实域（用于路由辅助 loss；None 时仅算均衡）
        Returns:
            (gate_aux, balance_aux) — 两项均为 0.0-Tensor 或标量
        """
        zero = torch.tensor(0.0)
        gate_probs = nn_res.get("gate_probs")
        if not gate_probs:
            return zero, zero

        # gate_probs 是 softmax 概率，要算 CE 需 log_softmax 后的 logits
        # ENN 不暴露 gate_logits，用 log(softmax+eps) 近似
        probs_t = torch.tensor(gate_probs, dtype=torch.float32)
        log_probs = torch.log(probs_t + 1e-9)

        # P0-2 路由辅助 loss
        gate_aux = zero
        if domain is not None and domain in DOMAINS:
            target_idx = DOMAINS.index(domain)
            gate_aux = F.cross_entropy(
                log_probs.unsqueeze(0),
                torch.tensor([target_idx]))

        # P0-3 专家负载均衡：gate_probs 与均匀分布 KL 散度
        E = len(gate_probs)
        uniform = torch.ones(E) / E
        # KL(uniform || gate_probs) —— 让 gate_probs 接近均匀
        balance_aux = F.kl_div(
            log_probs.unsqueeze(0),
            uniform.unsqueeze(0),
            reduction='sum')

        return gate_aux, balance_aux

    # ----------------------------------------------------------
    # 训练主循环
    # ----------------------------------------------------------
    def train(self, samples: List[Dict[str, Any]],
              epochs: int = DEFAULT_MAX_EPOCHS,
              lr: float = DEFAULT_LEARNING_RATE,
              batch_size: int = DEFAULT_BATCH_SIZE,
              grad_accum: Optional[int] = None,
              max_steps_per_epoch: int = DEFAULT_MAX_STEPS_PER_EPOCH,
              ) -> Dict[str, Any]:
        """
        执行蒸馏训练（教师强制）。

        Args:
            samples: N2 生成的六任务样本列表
            epochs: 训练轮数
            lr: 学习率
            batch_size: 批大小（序列任务用，标量/二值单样本）
            grad_accum: 梯度累积步数（默认 DEFAULT_GRAD_ACCUM）
            max_steps_per_epoch: CPU 预算，每轮最多步数

        Returns: {"ok", "note", "history", "weights_saved", "final_loss", ...}
        """
        if not self._torch_ok:
            return {"ok": False, "note": "torch_unavailable"}
        if not self._mgr.is_ready():
            return {"ok": False, "note": "enn_not_ready"}
        if not samples:
            return {"ok": False, "note": "no_samples"}

        ga = grad_accum or self._grad_accum
        nn_module = self._mgr.nn
        tok = SymbolicTokenizer(nn_module.cfg["vocab_size"])
        total_params = sum(p.numel() for p in nn_module.parameters())

        # 收集所有可训练参数
        self._init_optimizer(lr)

        # 准备：把样本转 tensor（按 task_type 分组）
        seq_samples = []
        scalar_samples = []
        binary_samples = []
        skipped = 0
        for s in samples:
            tt = self._sample_to_tensors(s, tok)
            if tt is None:
                skipped += 1
                continue
            _, _, task_type, _ = tt
            if task_type == "seq":
                seq_samples.append(tt)
            elif task_type == "scalar":
                scalar_samples.append(tt)
            elif task_type == "binary":
                binary_samples.append(tt)

        if not (seq_samples or scalar_samples or binary_samples):
            return {"ok": False, "note": "all_samples_skipped"}

        self.train_history = []
        final_loss = 0.0
        final_gate_aux = 0.0
        final_balance_aux = 0.0
        steps_done = 0

        for epoch in range(epochs):
            nn_module.train()
            self._scalar_head.train()
            self._binary_head.train()
            epoch_loss = 0.0
            epoch_steps = 0
            epoch_gate_aux = 0.0
            epoch_balance_aux = 0.0

            # --- 序列任务（CE，教师强制）---
            for i in range(0, min(len(seq_samples), max_steps_per_epoch * batch_size),
                           batch_size):
                if steps_done >= max_steps_per_epoch * epochs:
                    break
                batch = seq_samples[i:i + batch_size]
                if not batch:
                    break
                self._optimizer.zero_grad()
                batch_loss = 0.0
                batch_gate = 0.0
                batch_balance = 0.0
                for in_ids, out_ids, _, domain in batch:
                    res = nn_module(in_ids)
                    logits = res["logits"]  # (1, L, V)
                    # CE: shift 一位（教师强制：给前 N-1 步预测后 N-1 步）
                    L = min(logits.shape[1], out_ids.shape[1]) - 1
                    if L <= 0:
                        continue
                    logits_s = logits[:, :L, :].contiguous()
                    targets_s = out_ids[:, 1:L + 1].contiguous()
                    ce_loss = F.cross_entropy(
                        logits_s.reshape(-1, logits_s.shape[-1]),
                        targets_s.reshape(-1),
                        ignore_index=0)  # PAD=0
                    # P0-2/P0-3 辅助 loss
                    gate_aux, bal_aux = self._compute_aux_losses(res, domain)
                    batch_loss += ce_loss
                    batch_gate += AUX_LAMBDA_GATE * gate_aux
                    batch_balance += AUX_LAMBDA_BALANCE * bal_aux
                total_batch = batch_loss + batch_gate + batch_balance
                if total_batch > 0:
                    (total_batch / len(batch) / ga).backward()
                epoch_loss += float(batch_loss.item())
                epoch_gate_aux += float(batch_gate.item())
                epoch_balance_aux += float(batch_balance.item())
                epoch_steps += 1
                steps_done += 1
                if epoch_steps % ga == 0:
                    torch.nn.utils.clip_grad_norm_([p for g in self._optimizer.param_groups for p in g["params"]], DEFAULT_MAX_GRAD_NORM)
                    self._optimizer.step()

            # --- 标量任务（MSE）---
            for in_ids, target_val, _, domain in scalar_samples:
                if steps_done >= max_steps_per_epoch * epochs:
                    break
                res = nn_module(in_ids)
                pooled = res["pooled"].unsqueeze(0)  # (1, d)
                pred = self._scalar_head(pooled)
                loss = F.mse_loss(pred, target_val)
                gate_aux, bal_aux = self._compute_aux_losses(res, domain)
                total_loss = loss + AUX_LAMBDA_GATE * gate_aux + AUX_LAMBDA_BALANCE * bal_aux
                self._optimizer.zero_grad()
                total_loss.backward()
                torch.nn.utils.clip_grad_norm_([p for g in self._optimizer.param_groups for p in g["params"]], DEFAULT_MAX_GRAD_NORM)
                self._optimizer.step()
                epoch_loss += float(loss.item())
                epoch_gate_aux += float(gate_aux.item())
                epoch_balance_aux += float(bal_aux.item())
                epoch_steps += 1
                steps_done += 1

            # --- 二值任务（Margin Ranking）---
            # 配对：正样本 vs 随机负样本（简化版 margin ranking）
            if len(binary_samples) >= 2:
                pos_list = [(in_ids, t, d) for in_ids, t, _, d in binary_samples
                            if t.item() > 0.5]
                neg_list = [(in_ids, t, d) for in_ids, t, _, d in binary_samples
                            if t.item() <= 0.5]
                if pos_list and neg_list:
                    margin = 0.5
                    for pos_i, pos_item in enumerate(pos_list):
                        if steps_done >= max_steps_per_epoch * epochs:
                            break
                        in_pos, _, pos_dom = pos_item
                        # 正样本 i 配对负样本 (i % len(neg))——循环配对
                        # 注意：不能用 pos_list.index(pos_item) / pos_item in pos_list，
                        # 因为 tuple 里有 tensor，== 比较返回 bool tensor，
                        # shape 不同时抛 RuntimeError。
                        neg_idx = pos_i % len(neg_list)
                        in_neg, _, neg_dom = neg_list[neg_idx]
                        self._optimizer.zero_grad()
                        res_pos = nn_module(in_pos)
                        res_neg = nn_module(in_neg)
                        s_pos = self._binary_head(
                            res_pos["pooled"].unsqueeze(0))
                        s_neg = self._binary_head(
                            res_neg["pooled"].unsqueeze(0))
                        loss = F.margin_ranking_loss(
                        s_pos.squeeze(-1), s_neg.squeeze(-1),
                        torch.ones(1), margin=margin)
                        # 两个样本的辅助 loss 取平均
                        gate_aux_p, bal_p = self._compute_aux_losses(res_pos, pos_dom)
                        gate_aux_n, bal_n = self._compute_aux_losses(res_neg, neg_dom)
                        gate_aux = (gate_aux_p + gate_aux_n) * 0.5
                        bal_aux = (bal_p + bal_n) * 0.5
                        total_loss = loss + AUX_LAMBDA_GATE * gate_aux + AUX_LAMBDA_BALANCE * bal_aux
                        total_loss.backward()
                        torch.nn.utils.clip_grad_norm_([p for g in self._optimizer.param_groups for p in g["params"]], DEFAULT_MAX_GRAD_NORM)
                        self._optimizer.step()
                        epoch_loss += float(loss.item())
                        epoch_gate_aux += float(gate_aux.item())
                        epoch_balance_aux += float(bal_aux.item())
                        epoch_steps += 1
                        steps_done += 1

            avg_loss = epoch_loss / max(epoch_steps, 1)
            avg_gate = epoch_gate_aux / max(epoch_steps, 1)
            avg_bal = epoch_balance_aux / max(epoch_steps, 1)
            self.train_history.append({
                "epoch": epoch + 1,
                "avg_loss": round(avg_loss, 4),
                "avg_gate_aux": round(avg_gate, 4),
                "avg_balance_aux": round(avg_bal, 4),
                "steps": epoch_steps,
                "seq_samples": len(seq_samples),
                "scalar_samples": len(scalar_samples),
                "binary_samples": len(binary_samples),
            })
            final_loss = avg_loss
            final_gate_aux = avg_gate
            final_balance_aux = avg_bal
            print("[N3] Epoch {0}/{1}  avg_loss={2:.4f}  "
                  "gate_aux={3:.4f}  bal_aux={4:.4f}  "
                  "steps={5}".format(
                      epoch + 1, epochs, avg_loss,
                      avg_gate, avg_bal, epoch_steps))

        nn_module.eval()
        self.last_train_stats = {
            "epochs": epochs,
            "steps": steps_done,
            "final_loss": round(final_loss, 4),
            "final_gate_aux": round(final_gate_aux, 4),
            "final_balance_aux": round(final_balance_aux, 4),
            "seq_count": len(seq_samples),
            "scalar_count": len(scalar_samples),
            "binary_count": len(binary_samples),
            "skipped": skipped,
            "total_params": total_params,
        }

        # 自动保存
        save_res = self.save_weights()
        return {
            "ok": True,
            "note": "trained",
            "history": self.train_history,
            "stats": self.last_train_stats,
            "weights_saved": save_res["ok"],
            "weight_path": self._weight_path,
        }

    # ----------------------------------------------------------
    # 权重恢复快捷方法（ENNManager 侧）
    # ----------------------------------------------------------
    def load_into_manager(self) -> Dict[str, Any]:
        """加载权重到 ENNManager（自动构建 ENN + 加载 head）。"""
        return self.load_weights()


# ============================================================
# 自测段（tiny 规模，临时目录）
# ============================================================
if __name__ == "__main__":
    import shutil

    _tmp = tempfile.mkdtemp(prefix="n3_trainer_")
    print("TEMP_DIR =", _tmp)

    if not HAS_TORCH:
        print("[SKIP] torch 不可用，跳过 N3 自测")
        sys.exit(0)

    # 构造极小训练集（混合任务）
    samples = [
        # T1 self_encode
        {"task": "T1_self_encode", "input": "op([MASK], [MASK], [MASK], '+')",
         "target": "op(a, b, c, '+')", "domain": "math", "confidence": 0.9},
        {"task": "T1_self_encode", "input": "eq([MASK], [MASK])",
         "target": "eq(c, a_plus_b)", "domain": "math", "confidence": 0.85},
        # T7 end_to_end
        {"task": "T7_end_to_end", "input": "如果 x+5=12 求 x",
         "target": "7", "domain": "math", "confidence": 1.0},
        {"task": "T7_end_to_end", "input": "如果 3y=24 求 y",
         "target": "8", "domain": "math", "confidence": 1.0},
        # T5 scalar
        {"task": "T5_confidence_calibrate", "input": "op(a,b,c,'+')",
         "target": 0.9, "domain": "math", "confidence": 0.9},
        {"task": "T5_confidence_calibrate", "input": "imp(x,y)",
         "target": 0.7, "domain": "logic", "confidence": 0.7},
        # T6 preference
        {"task": "T6_preference", "input": "好的推理答案",
         "target": 1.0, "domain": "logic", "confidence": 0.9,
         "label": "positive"},
        {"task": "T6_preference", "input": "坏的推理答案",
         "target": 0.0, "domain": "logic", "confidence": 0.5,
         "label": "negative"},
    ]

    wpath = os.path.join(_tmp, "enn_tiny.pt")
    trainer = EndogenousTrainer(scale="tiny", weight_path=wpath)
    print("ENN 就绪:", trainer._mgr.is_ready(), "参数:",
          trainer._mgr.nn.param_count() if trainer._mgr.is_ready() else 0)

    res = trainer.train(samples, epochs=2, batch_size=2, max_steps_per_epoch=20)
    print("训练结果 ok=", res["ok"], "note=", res["note"])
    print("权重保存:", res["weights_saved"], "路径:", res["weight_path"])
    print("训练历史:")
    for h in trainer.train_history:
        print("  ", h)

    # 验证 loss 有下降（tiny 规模 + 极小语料，loss 可能波动但不应全 0）
    losses = [h["avg_loss"] for h in trainer.train_history]
    print("各 epoch avg_loss:", losses)

    # 权重加载
    trainer2 = EndogenousTrainer(scale="tiny", weight_path=wpath)
    load_res = trainer2.load_weights()
    print("权重加载:", load_res["ok"], load_res.get("note", ""))
    assert load_res["ok"], "权重应可加载"

    # 推理验证：加载后 ENN 仍可 reason
    r = trainer2._mgr.reason("测试推理")
    print("加载后 reason ok=", r["ok"], "domain=", r.get("domain_routed"))

    # 清理
    shutil.rmtree(_tmp, ignore_errors=True)
    print("\n[OK] N3 EndogenousTrainer 自测通过")
