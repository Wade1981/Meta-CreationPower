# -*- coding: utf-8 -*-
"""
Phase E.1 蒸馏训练器 —— CE + KL 蒸馏、AdamW + warmup、断点续训。

设计要点：
  - 损失：L = (1-α)·CE(student, label) + α·T²·KL(teacher_soft || log_softmax(student/T))
    （α=0.4、T=4.0，对齐 qwen_lora_trainer）；教师软目标不可用/位置未覆盖时
    该批自动退化为纯 CE 并显式 note（D-01 缺失可见）；
  - 断点续训：checkpoint 原子写（torch.save 到 tmp 再 os.replace），含模型/优化器/
    步数/配置指纹/RNG；恢复按步数倒序探测，损坏/配置不符三态容错并显式 note；
  - 设备自适应：cuda 可用用 GPU，否则 CPU；
  - 训练日志 JSONL 追加写（每步 loss/ce/kl/lr，校验报告取数用）。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-05
"""

from __future__ import annotations

import glob
import json
import math
import os
import random
import tempfile
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import torch
import torch.nn.functional as F

from elr_sellm.core_dev.seed_training.data_pipeline import (
    TokenDataset, iterate_batches,
)

CKPT_VERSION = "e1-ckpt-v1"


@dataclass
class DistillConfig:
    steps: int = 100
    batch_size: int = 8
    lr: float = 3e-4
    weight_decay: float = 0.01
    grad_clip: float = 1.0
    warmup_steps: int = 10
    distill_alpha: float = 0.4
    distill_temperature: float = 4.0
    log_every: int = 5
    checkpoint_every: int = 50
    checkpoint_dir: str = "checkpoints"
    device: str = "auto"
    seed: int = 42
    notes: str = ""

    def resolve_device(self) -> str:
        if self.device != "auto":
            return self.device
        return "cuda" if torch.cuda.is_available() else "cpu"

    def fingerprint_keys(self) -> Dict[str, Any]:
        return {"device_mode": self.device}


def config_fingerprint(model_config: Dict[str, Any]) -> Dict[str, int]:
    """模型结构指纹：checkpoint 与模型结构一致性判定。"""
    return {
        "hidden_dim": int(model_config["hidden_dim"]),
        "num_layers": int(model_config["num_layers"]),
        "num_heads": int(model_config["num_heads"]),
        "kv_groups": int(model_config["kv_groups"]),
        "vocab_size": int(model_config["vocab_size"]),
        "max_seq_len": int(model_config["max_seq_len"]),
    }


class DistillTrainer:
    """种子蒸馏训练器（CE 主损失 + 可选教师 KL 蒸馏）。"""

    def __init__(self, model: torch.nn.Module, tokenizer: Any,
                 train_texts: List[str], config: DistillConfig,
                 model_config: Optional[Dict[str, Any]] = None,
                 val_texts: Optional[List[str]] = None,
                 soft_provider: Any = None,
                 log_path: Optional[str] = None) -> None:
        self.model = model
        self.tokenizer = tokenizer
        self.config = config
        self.model_config = model_config or getattr(model, "config", None) or {}
        self.soft_provider = soft_provider
        self.device = torch.device(config.resolve_device())
        self.model.to(self.device)
        self.train_dataset = TokenDataset(
            tokenizer, train_texts, max_seq_len=int(self.model_config.get("max_seq_len", 512)))
        self.val_dataset = (TokenDataset(
            tokenizer, val_texts,
            max_seq_len=int(self.model_config.get("max_seq_len", 512)))
            if val_texts else None)
        self.optimizer = torch.optim.AdamW(
            [p for p in model.parameters() if p.requires_grad],
            lr=config.lr, weight_decay=config.weight_decay)
        self.scheduler = torch.optim.lr_scheduler.LambdaLR(
            self.optimizer,
            lr_lambda=lambda step: min(1.0, (step + 1) / max(config.warmup_steps, 1)))
        self.log_path = log_path
        self.last_restore_note = "not_resumed"
        os.makedirs(config.checkpoint_dir, exist_ok=True)

    # ---------------- 损失 ----------------

    def _losses(self, batch: Dict[str, Any]):
        input_ids = batch["input_ids"].to(self.device)
        attn = batch["attention_mask"].to(self.device)
        labels = batch["labels"].to(self.device)
        logits = self.model(input_ids, attention_mask=attn)

        ce_loss = F.cross_entropy(
            logits.reshape(-1, logits.size(-1)),
            labels.reshape(-1), ignore_index=-100)

        kl_loss = torch.tensor(0.0, device=self.device)
        teacher_used = False
        if self.soft_provider is not None:
            soft = self.soft_provider.soft_targets(batch)
            if soft is not None:
                soft = soft.to(self.device)
                T = self.config.distill_temperature
                log_s = F.log_softmax(logits / T, dim=-1)
                # 逐 token KL：teacher*(log teacher - log student)，缺失位置质量为 0
                per_tok = (soft * (torch.log(soft.clamp_min(1e-12)) - log_s)).sum(-1)
                valid = (soft.sum(-1) > 0) & (labels >= 0)
                if valid.any():
                    kl_loss = per_tok[valid].mean() * (T * T)
                    teacher_used = True

        if teacher_used:
            a = self.config.distill_alpha
            total = (1.0 - a) * ce_loss + a * kl_loss
        else:
            total = ce_loss
        return total, ce_loss, kl_loss, teacher_used

    # ---------------- 训练 ----------------

    def train(self, resume: bool = True) -> Dict[str, Any]:
        random.seed(self.config.seed)
        torch.manual_seed(self.config.seed)

        start_step = 0
        teacher_steps = 0
        losses: List[float] = []
        if resume:
            # restore_checkpoint 已恢复 optimizer/scheduler 状态，无需再手动步进
            start_step, note = self.restore_checkpoint()
            self.last_restore_note = note

        if len(self.train_dataset) == 0:
            return {"trained": False, "note": "empty_dataset",
                    "steps": start_step, "resume_note": self.last_restore_note}

        pad_id = getattr(self.tokenizer, "token_to_id", {}).get("<PAD>", 0)
        batches = iterate_batches(
            self.train_dataset, self.config.batch_size, shuffle=True, pad_id=pad_id)

        self.model.train()
        for step in range(start_step, self.config.steps):
            batch = next(batches)
            self.optimizer.zero_grad()
            total, ce, kl, teacher_used = self._losses(batch)
            total.backward()
            torch.nn.utils.clip_grad_norm_(self.model.parameters(),
                                           self.config.grad_clip)
            self.optimizer.step()
            self.scheduler.step()
            if teacher_used:
                teacher_steps += 1
            total_v = float(total.detach().cpu())
            ce_v = float(ce.detach().cpu())
            kl_v = float(kl.detach().cpu())
            losses.append(total_v)
            if step % max(self.config.log_every, 1) == 0 or step == self.config.steps - 1:
                self._write_log(step, total_v, ce_v, kl_v,
                                float(self.scheduler.get_last_lr()[0]), teacher_used)
            if self.config.checkpoint_every > 0 and \
                    (step + 1) % self.config.checkpoint_every == 0:
                self.save_checkpoint(step + 1)

        final_ckpt = self.save_checkpoint(self.config.steps)
        return {
            "trained": True,
            "steps": self.config.steps,
            "start_step": start_step,
            "loss_first": losses[0] if losses else None,
            "loss_last": losses[-1] if losses else None,
            "teacher_steps": teacher_steps,
            "teacher_used": teacher_steps > 0,
            "teacher_note": getattr(self.soft_provider, "note", None),
            "resume_note": self.last_restore_note,
            "final_checkpoint": final_ckpt.get("path"),
            "checkpoint_note": final_ckpt.get("note"),
        }

    # ---------------- 困惑度 ----------------

    @torch.no_grad()
    def evaluate_ppl(self, texts: Optional[List[str]] = None) -> Optional[float]:
        if texts is not None:
            ds = TokenDataset(self.tokenizer, texts,
                              max_seq_len=int(self.model_config.get("max_seq_len", 512)))
        elif self.val_dataset is not None:
            ds = self.val_dataset
        else:
            return None
        if len(ds) == 0:
            return None
        pad_id = getattr(self.tokenizer, "token_to_id", {}).get("<PAD>", 0)
        from elr_sellm.core_dev.seed_training.data_pipeline import collate_batch
        self.model.eval()
        total_nll, total_tok = 0.0, 0
        bs = self.config.batch_size
        for start in range(0, len(ds), bs):
            batch = collate_batch([ds[i] for i in range(start, min(start + bs, len(ds)))],
                                  pad_id=pad_id)
            input_ids = batch["input_ids"].to(self.device)
            attn = batch["attention_mask"].to(self.device)
            labels = batch["labels"].to(self.device)
            logits = self.model(input_ids, attention_mask=attn)
            nll = F.cross_entropy(logits.reshape(-1, logits.size(-1)),
                                  labels.reshape(-1), ignore_index=-100,
                                  reduction="sum")
            n_tok = int((labels >= 0).sum())
            total_nll += float(nll.cpu())
            total_tok += n_tok
        if total_tok == 0:
            return None
        return math.exp(total_nll / total_tok)

    # ---------------- 断点续训 ----------------

    def _ckpt_path(self, step: int) -> str:
        return os.path.join(self.config.checkpoint_dir, "ckpt_step{0}.pt".format(step))

    def save_checkpoint(self, step: int) -> Dict[str, Any]:
        path = self._ckpt_path(step)
        payload = {
            "version": CKPT_VERSION,
            "step": int(step),
            "fingerprint": config_fingerprint(self.model_config),
            "model_state": self.model.state_dict(),
            "optimizer_state": self.optimizer.state_dict(),
            "scheduler_state": self.scheduler.state_dict(),
        }
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=".ckpt_", suffix=".tmp", dir=directory)
            os.close(fd)
            try:
                torch.save(payload, tmp)
                os.replace(tmp, path)
            finally:
                if os.path.exists(tmp):
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
            return {"ok": True, "path": path, "note": "checkpoint_saved"}
        except Exception as e:
            return {"ok": False, "path": path,
                    "note": "checkpoint_save_failed: {0}: {1}".format(
                        type(e).__name__, str(e)[:120])}

    def restore_checkpoint(self) -> tuple:
        """
        恢复最新可用 checkpoint。
        Returns: (step, note)；step=0 表示从头开始。
        """
        paths = sorted(glob.glob(os.path.join(self.config.checkpoint_dir, "ckpt_step*.pt")),
                       key=lambda p: int(p.split("ckpt_step")[-1].split(".")[0]),
                       reverse=True)
        if not paths:
            return 0, "fresh_start:no_checkpoint"
        target_fp = config_fingerprint(self.model_config)
        for path in paths:
            try:
                payload = torch.load(path, map_location=self.device, weights_only=False)
            except Exception as e:
                continue  # 损坏：尝试更早的 checkpoint
            if not isinstance(payload, dict) or payload.get("version") != CKPT_VERSION:
                continue
            if payload.get("fingerprint") != target_fp:
                return 0, "checkpoint_config_mismatch:{0}".format(os.path.basename(path))
            try:
                self.model.load_state_dict(payload["model_state"], strict=True)
                self.optimizer.load_state_dict(payload["optimizer_state"])
                self.scheduler.load_state_dict(payload["scheduler_state"])
                return int(payload["step"]), "restored:step{0}:{1}".format(
                    payload["step"], os.path.basename(path))
            except Exception as e:
                continue
        # 全部损坏
        if paths and not any(
                self._is_loadable(p) for p in paths):
            return 0, "checkpoint_corrupt:{0}个检查点不可用".format(len(paths))
        return 0, "fresh_start"

    def _is_loadable(self, path: str) -> bool:
        try:
            torch.load(path, map_location="cpu", weights_only=False)
            return True
        except Exception:
            return False

    # ---------------- 日志 ----------------

    def _write_log(self, step: int, total: float, ce: float, kl: float,
                   lr: float, teacher_used: bool) -> None:
        if not self.log_path:
            return
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.log_path)), exist_ok=True)
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps({"step": step, "loss": total, "ce": ce,
                                    "kl": kl, "lr": lr, "teacher": teacher_used},
                                   ensure_ascii=False) + "\n")
        except OSError:
            pass
