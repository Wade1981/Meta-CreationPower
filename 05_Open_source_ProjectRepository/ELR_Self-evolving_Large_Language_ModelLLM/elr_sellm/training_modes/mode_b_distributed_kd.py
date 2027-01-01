"""模式 B：GPU/多机分布式（专家 + 学生）内在网络知识蒸馏。

S2 范围：实现 prepare_data 与 train：
- prepare_data：领域语料走数据燃料打分；按专家数据源（expert_sources）或主语料
  连续字符分片生成多个自有专家视图；学生共享同一词表/主训练集；不读取外部教师。
- train：支持两种后端：
  * cpu_sim（单进程小规模模拟，供无 GPU 环境验证蒸馏逻辑；元数据明确 simulated）；
  * torch.ddp（需外部已通过 torchrun 初始化 torch.distributed；使用 DDP + rank 分片）。
  训练自有专家（加权 CE），再以专家软标签 KL + 学生 CE 蒸馏学生（温度/alpha 可配）；
  产出内部蒸馏学生候选 SeedCandidate(mode_id="B", seed_type="internal_distilled")。
- evaluate / publish 留待后续阶段接入统一评测/发布。

红线：不读取外部教师/外部权重；产物不得冒充纯自训（seed_type=internal_distilled）。
"""

from __future__ import annotations

import json
import math
import os
import random
import time
from typing import Any, Dict, List, Optional, Tuple

import torch
import torch.nn.functional as F

from ..local_lm.model import TinyGPT
from ..local_lm.scoring import build_fuel_dataset
from ..local_lm.tokenizer import CharTokenizer
from ..local_lm.trainer import evaluate, make_chunks, make_weighted_chunks
from .base import (
    DataBundle, EvalReport, ModeCapabilities, ModeError, ModeNotReady,
    ModeReadiness, SeedCandidate,
)
from .seed_contract import build_seed_package
from .utils import profile_hash, sha256_text


def _rank_shard(samples: List[Any], rank: int, world_size: int) -> List[Any]:
    """按 rank 均分训练块；余数丢弃以保证各 rank 步数一致（DDP 不死锁）。"""
    if world_size <= 1:
        return list(samples)
    per_rank = len(samples) // world_size
    if per_rank <= 0:
        raise ModeError(
            f"分布式样本不足：共 {len(samples)} 个块，无法均分给 {world_size} 个 rank")
    start = rank * per_rank
    return list(samples[start:start + per_rank])


def _dist_context(context: dict) -> dict:
    env = context.get("env") or {}
    backend = str(
        context.get("backend") or env.get("distributed_backend") or "cpu_sim"
    ).strip().lower()
    if backend in ("cpu_sim", "in_process", "sim", "cpu-sim"):
        return {"name": backend, "simulated": True, "ddp": False,
                "rank": 0, "world_size": 1}
    if backend in ("torch.ddp", "ddp", "nccl", "gloo", "fsdp"):
        if not torch.distributed.is_available():
            raise ModeError("当前 PyTorch 不支持 torch.distributed")
        if not torch.distributed.is_initialized():
            raise ModeError(
                "分布式后端 torch.ddp 需先初始化 torch.distributed（例如 torchrun 启动）")
        return {
            "name": backend, "simulated": False, "ddp": True,
            "rank": torch.distributed.get_rank(),
            "world_size": torch.distributed.get_world_size(),
        }
    raise ModeError(f"未知分布式后端: {backend}（支持 cpu_sim / torch.ddp）")


def _maybe_ddp(model: torch.nn.Module, dist: dict) -> torch.nn.Module:
    if not dist.get("ddp"):
        return model
    return torch.nn.parallel.DistributedDataParallel(model)


def _unwrap(model: torch.nn.Module) -> torch.nn.Module:
    return model.module if hasattr(model, "module") else model


def _train_lm_model(model: torch.nn.Module, samples: List[Tuple],
                    val_samples: List[Tuple], *, epochs: int, batch_size: int,
                    lr: float, max_steps: int, dist: dict,
                    label: str) -> List[dict]:
    """训练单个语言模型（专家）；DDP 时按 rank 均分块并同步梯度。"""
    wrapped = _maybe_ddp(model, dist)
    raw = _unwrap(wrapped)
    my_samples = _rank_shard(samples, dist["rank"], dist["world_size"])
    limit = len(my_samples) if max_steps <= 0 else min(len(my_samples), max_steps)
    if limit <= 0:
        raise ModeError(f"{label} 没有可用训练样本")
    opt = torch.optim.AdamW(raw.parameters(), lr=lr, weight_decay=0.01)
    total_steps = math.ceil(limit / batch_size) * epochs
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(1, total_steps))
    history: List[dict] = []
    step = 0
    for epoch in range(epochs):
        random.shuffle(my_samples)
        wrapped.train()
        for i in range(0, limit, batch_size):
            batch = my_samples[i:i + batch_size]
            if not batch:
                break
            x = torch.stack([b[0] for b in batch])
            y = torch.stack([b[1] for b in batch])
            w = torch.stack([b[2] for b in batch])
            logits, _ = wrapped(x)
            token_loss = F.cross_entropy(
                logits.view(-1, logits.size(-1)), y.view(-1), reduction="none"
            ).view(x.size(0), x.size(1))
            sample_loss = token_loss.mean(dim=1)
            loss = (sample_loss * w).sum() / w.sum().clamp_min(1e-6)
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(raw.parameters(), 1.0)
            opt.step()
            sched.step()
            step += 1
        if dist["rank"] == 0:
            raw.eval()
            val_loss = evaluate(raw, val_samples, batch_size)
            history.append({
                "epoch": epoch + 1, "val_loss": round(float(val_loss), 4),
                "ppl": round(math.exp(min(20.0, float(val_loss))), 2),
                "steps": step,
            })
    return history if dist["rank"] == 0 else []


class ModeBAdapter:
    mode_id = "B"
    seed_type = "internal_distilled"

    def capabilities(self) -> ModeCapabilities:
        return ModeCapabilities(
            mode_id="B",
            mode_name="GPU/多机分布式（专家 + 学生）内在网络蒸馏",
            seed_type="internal_distilled",
            description="自有领域专家/专家路由为教师，内部蒸馏至可分发学生种子；不读外部模型",
            hardware_requirements=["gpu_or_distributed", "distributed_backend", "data_scale"],
            distributed_required=True,
            external_required=False,
            online_training_allowed=False,
        )

    def check_ready(self, profile: dict, env: Optional[dict] = None) -> ModeReadiness:
        env = env or {}
        hw = profile.get("hardware") or {}
        missing = []
        warnings = []
        if hw.get("distributed") is not True:
            missing.append("hardware.distributed=true")
        gpu = hw.get("gpu_count", env.get("gpu_count", 0))
        if not isinstance(gpu, (int, float)) or gpu < 1:
            missing.append("hardware.gpu_count>=1")
        backend = env.get("distributed_backend") or hw.get("distributed_backend")
        if not str(backend or "").strip():
            missing.append("distributed_backend（运行环境未声明就绪的分布式后端）")
        dp = profile.get("data_policy")
        if not isinstance(dp, dict) or not dp.get("allowed_sources"):
            missing.append("data_policy.allowed_sources（B 模式需明确授权的训练数据源）")
        if not str(profile.get("output_dir") or "").strip():
            missing.append("output_dir")
        if (profile.get("external_distill") or {}).get("enabled") is True:
            warnings.append("B 模式为内部蒸馏，不使用外部教师；external_distill.enabled=true 不会生效，请改用 C 模式")
        return ModeReadiness(
            mode_id="B", ready=not missing,
            missing_requirements=missing, warnings=warnings,
        )

    # ---------------- data ----------------
    def _build_data_and_experts(self, context: dict):
        context = context or {}
        profile = context.get("profile")
        if not isinstance(profile, dict):
            raise ModeError("模式 B prepare_data 需要 context['profile']")
        readiness = self.check_ready(profile, context.get("env") or {})
        if not readiness.ready:
            raise ModeNotReady("B", readiness.missing_requirements)
        if (profile.get("external_distill") or {}).get("enabled") is True:
            raise ModeError("B 模式禁止外部蒸馏开关同时开启；请使用 C 模式")

        min_score = float(context.get("min_score", 0.70))
        val_ratio = float(context.get("val_ratio", 0.05))
        seed = int(context.get("seed", 20261030))
        roots = context.get("corpus_roots")
        roots_list = list(roots) if roots else None
        fuel = build_fuel_dataset(
            min_score=min_score, val_ratio=val_ratio, seed=seed,
            write_artifacts=False, roots=roots_list,
        )
        student_train_text = fuel["train_text"]
        student_val_text = fuel["val_text"]
        student_weights = list(fuel["train_weights"])

        expert_sources = context.get("expert_sources")
        expert_views: List[Dict[str, Any]] = []
        partition = "contiguous_char_shards"
        if expert_sources:
            if isinstance(expert_sources, dict):
                items = list(expert_sources.items())
            elif isinstance(expert_sources, (list, tuple)):
                items = [(f"expert-{i + 1}", r) for i, r in enumerate(expert_sources)]
            else:
                raise ModeError("expert_sources 必须为 dict 或 list")
            if not items:
                raise ModeError("expert_sources 不能为空")
            for eid, eroots in items:
                er_list = list(eroots) if isinstance(eroots, (list, tuple)) else [eroots]
                ef = build_fuel_dataset(
                    min_score=min_score, val_ratio=val_ratio, seed=seed,
                    write_artifacts=False, roots=er_list,
                )
                expert_views.append({
                    "expert_id": str(eid),
                    "train_text": ef["train_text"],
                    "train_weights": list(ef["train_weights"]),
                    "val_text": ef["val_text"],
                    "chars": len(ef["train_text"]),
                    "corpus_summary": ef["stats"].get("summary"),
                    "data_fingerprint": sha256_text(
                        f"{eid}|{len(ef['train_text'])}|{ef['stats'].get('summary', '')}"),
                    "partition": "explicit_sources",
                })
            partition = "explicit_sources"
        else:
            num_experts = int(context.get("num_experts", 2))
            if num_experts < 1:
                raise ModeError("num_experts 必须 >= 1")
            total = len(student_train_text)
            chunk = max(1, math.ceil(total / num_experts))
            for i in range(num_experts):
                start = i * chunk
                end = total if i == num_experts - 1 else min(total, start + chunk)
                t = student_train_text[start:end]
                w = student_weights[start:end]
                expert_views.append({
                    "expert_id": f"expert-{i + 1}",
                    "train_text": t,
                    "train_weights": w,
                    "val_text": student_val_text,
                    "chars": len(t),
                    "corpus_summary": f"主训练语料连续分片 {i + 1}/{num_experts}",
                    "data_fingerprint": sha256_text(f"shard|{i}|{len(t)}"),
                    "partition": "contiguous_char_shards",
                })

        if len(student_train_text) != len(student_weights):
            raise ModeError("prepare_data 内部错误：主训练文本与权重长度不一致")
        meta: Dict[str, Any] = {
            "mode": "B",
            "profile_hash": profile_hash(profile),
            "unit_group_id": profile.get("unit_group_id"),
            "min_score": min_score,
            "val_ratio": val_ratio,
            "seed": seed,
            "corpus_roots": roots_list,
            "corpus_summary": fuel["stats"].get("summary"),
            "fuel_stats": fuel["stats"],
            "expert_partition": partition,
            "num_experts": len(expert_views),
            "experts": [
                {k: v for k, v in ev.items()
                 if k not in ("train_text", "val_text", "train_weights")}
                for ev in expert_views
            ],
            "student_train_chars": len(student_train_text),
            "student_val_chars": len(student_val_text),
            "data_fingerprint": sha256_text(
                f"B|{len(student_train_text)}|{len(expert_views)}|{partition}"),
            "online_training": False,
            "external_teacher": None,
        }
        bundle = DataBundle(
            samples=[], metadata=meta,
            train_text=student_train_text, val_text=student_val_text,
            train_weights=student_weights,
        )
        return bundle, expert_views

    def prepare_data(self, context: dict) -> DataBundle:
        """构建学生语料与专家视图；返回学生 DataBundle（专家视图供 train 内部重建）。"""
        bundle, _ = self._build_data_and_experts(context)
        return bundle

    # ---------------- train ----------------
    def train(self, context: dict) -> SeedCandidate:
        """训练专家 → 内部蒸馏学生；返回 SeedCandidate（未评测/未发布）。"""
        context = context or {}
        profile = context.get("profile")
        if not isinstance(profile, dict):
            raise ModeError("模式 B train 需要 context['profile']")
        readiness = self.check_ready(profile, context.get("env") or {})
        if not readiness.ready:
            raise ModeNotReady("B", readiness.missing_requirements)
        if (profile.get("external_distill") or {}).get("enabled") is True:
            raise ModeError("B 模式禁止外部蒸馏开关同时开启；请使用 C 模式")
        dist = _dist_context(context)

        prepared = context.get("prepared_data")
        bundle = context.get("data_bundle")
        if prepared is not None:
            if not (isinstance(prepared, tuple) and len(prepared) == 2):
                raise ModeError("context['prepared_data'] 必须为 (DataBundle, expert_views)")
            bundle, expert_views = prepared
        elif bundle is not None:
            if not isinstance(bundle, DataBundle):
                raise ModeError("context['data_bundle'] 必须是 DataBundle")
            expert_views = context.get("expert_views")
            if expert_views is None:
                raise ModeError("模式 B train 需要 prepared_data 或同时提供 expert_views")
        else:
            bundle, expert_views = self._build_data_and_experts(context)

        if not isinstance(bundle, DataBundle):
            raise ModeError("缺少有效 DataBundle")
        train_text = bundle.train_text or bundle.metadata.get("train_text", "")
        val_text = bundle.val_text or bundle.metadata.get("val_text", "")
        train_weights = bundle.train_weights or bundle.metadata.get("train_weights") or []
        if not train_text or not val_text or len(train_text) != len(train_weights):
            raise ModeError("DataBundle 的 train_text/val_text/train_weights 无效")
        if not expert_views:
            raise ModeError("缺少专家视图 expert_views")

        block = int(context.get("block", 192))
        batch_size = int(context.get("batch_size", 16))
        epochs = int(context.get("epochs", 1))
        expert_epochs = int(context.get("expert_epochs", epochs))
        lr = float(context.get("lr", 3e-4))
        max_steps = int(context.get("max_steps_per_epoch", 0))
        expert_max_steps = int(context.get("expert_max_steps_per_epoch", max_steps))
        seed = int(context.get("seed", bundle.metadata.get("seed", 20261030)))
        kd_alpha = float(context.get("kd_alpha", 0.5))
        kd_temperature = float(context.get("kd_temperature", 2.0))
        if block < 4 or batch_size < 1 or epochs < 1 or expert_epochs < 1:
            raise ModeError("训练参数非法：block>=4, batch_size>=1, epochs>=1, expert_epochs>=1")
        if not (0.0 <= kd_alpha <= 1.0) or kd_temperature <= 0:
            raise ModeError("蒸馏参数非法：0<=kd_alpha<=1 且 kd_temperature>0")
        torch.manual_seed(seed)
        random.seed(seed)

        # 学生/专家共享词表（同词表 soft-label 蒸馏）
        tok = CharTokenizer.from_text(
            train_text,
            min_freq=int(context.get("min_freq", 2)),
            max_vocab=int(context.get("max_vocab", 6000)),
        )
        train_ids = tok.encode(train_text)
        if len(train_ids) != len(train_weights):
            raise ModeError("编码后 train_ids 与权重长度不一致")
        student_samples = make_weighted_chunks(train_ids, train_weights, block, stride=block)
        if not student_samples:
            raise ModeError(f"学生训练文本不足一个 block（需 >={block + 1} 字符）")
        val_ids = tok.encode(val_text)
        val_samples = make_chunks(val_ids, block, stride=block)
        if not val_samples:
            raise ModeError(f"验证文本不足一个 block（需 >={block + 1} 字符）")

        out_dir = context.get("output_dir") or os.path.join(
            profile["output_dir"], "mode_b", time.strftime("run_%Y%m%d_%H%M%S"))
        os.makedirs(out_dir, exist_ok=True)
        experts_dir = os.path.join(out_dir, "experts")
        os.makedirs(experts_dir, exist_ok=True)

        d_model = int(context.get("d_model", 320))
        nhead = int(context.get("nhead", 4))
        num_layers = int(context.get("num_layers", 4))
        expert_d_model = int(context.get("expert_d_model", d_model))
        expert_nhead = int(context.get("expert_nhead", nhead))
        expert_num_layers = int(context.get("expert_num_layers", num_layers))
        for tag, dm, nh in (("student", d_model, nhead),
                            ("expert", expert_d_model, expert_nhead)):
            if nh <= 0 or dm <= 0 or dm % nh != 0:
                raise ModeError(f"{tag} 配置非法：d_model 必须能被 nhead 整除")
        max_len = block + 4

        # 1) 训练自有专家
        expert_models: List[Tuple[str, torch.nn.Module]] = []
        expert_infos: List[dict] = []
        for ev in expert_views:
            eid = str(ev.get("expert_id") or f"expert-{len(expert_models) + 1}")
            etext = ev.get("train_text", "")
            eweights = ev.get("train_weights") or []
            eval_text = ev.get("val_text") or val_text
            if not etext or len(etext) != len(eweights):
                raise ModeError(f"专家 {eid} 的训练文本/权重无效")
            e_ids = tok.encode(etext)
            if len(e_ids) != len(eweights):
                raise ModeError(f"专家 {eid} 编码后 id 与权重长度不一致")
            e_samples = make_weighted_chunks(e_ids, eweights, block, stride=block)
            if not e_samples:
                raise ModeError(f"专家 {eid} 文本不足一个 block（需 >={block + 1} 字符）")
            ev_ids = tok.encode(eval_text)
            ev_samples = make_chunks(ev_ids, block, stride=block)
            if not ev_samples:
                ev_samples = e_samples[:1]
            model = TinyGPT(
                vocab_size=tok.vocab_size, d_model=expert_d_model,
                nhead=expert_nhead, num_layers=expert_num_layers,
                max_len=max_len, dropout=0.15,
            )
            hist = _train_lm_model(
                model, e_samples, ev_samples,
                epochs=expert_epochs, batch_size=batch_size, lr=lr,
                max_steps=expert_max_steps, dist=dist, label=f"专家 {eid}",
            )
            model.eval()
            expert_path = os.path.join(experts_dir, f"{eid}.pt")
            if dist["rank"] == 0:
                torch.save({
                    "state_dict": model.state_dict(),
                    "config": {
                        "vocab_size": tok.vocab_size, "d_model": expert_d_model,
                        "nhead": expert_nhead, "num_layers": expert_num_layers,
                        "max_len": max_len,
                    },
                    "meta": {"expert_id": eid, "train_chars": len(etext),
                             "partition": ev.get("partition"),
                             "data_fingerprint": ev.get("data_fingerprint")},
                }, expert_path)
            expert_models.append((eid, model))
            expert_infos.append({
                "expert_id": eid, "train_chars": len(etext),
                "train_samples": len(e_samples), "val_samples": len(ev_samples),
                "params": model.num_params(), "history": hist,
                "saved_path": expert_path if dist["rank"] == 0 else None,
                "partition": ev.get("partition"),
            })

        # 2) 训练学生：CE + 专家软标签蒸馏
        student = TinyGPT(
            vocab_size=tok.vocab_size, d_model=d_model, nhead=nhead,
            num_layers=num_layers, max_len=max_len, dropout=0.15,
        )
        wrapped_student = _maybe_ddp(student, dist)
        raw_student = _unwrap(wrapped_student)
        my_student = _rank_shard(student_samples, dist["rank"], dist["world_size"])
        limit = len(my_student) if max_steps <= 0 else min(len(my_student), max_steps)
        if limit <= 0:
            raise ModeError("学生没有可用训练样本")
        opt = torch.optim.AdamW(raw_student.parameters(), lr=lr, weight_decay=0.01)
        total_steps = math.ceil(limit / batch_size) * epochs
        sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(1, total_steps))
        history: List[dict] = []
        step = 0
        for epoch in range(epochs):
            random.shuffle(my_student)
            wrapped_student.train()
            for i in range(0, limit, batch_size):
                batch = my_student[i:i + batch_size]
                if not batch:
                    break
                x = torch.stack([b[0] for b in batch])
                y = torch.stack([b[1] for b in batch])
                w = torch.stack([b[2] for b in batch])
                s_logits, _ = wrapped_student(x)
                ce_tok = F.cross_entropy(
                    s_logits.view(-1, s_logits.size(-1)), y.view(-1), reduction="none"
                ).view(x.size(0), x.size(1))
                ce_sample = ce_tok.mean(dim=1)
                ce = (ce_sample * w).sum() / w.sum().clamp_min(1e-6)

                kd_sum = None
                with torch.no_grad():
                    for _, e_model in expert_models:
                        e_model.eval()
                        t_logits, _ = e_model(x)
                        p_t = F.softmax(t_logits / kd_temperature, dim=-1)
                        log_p_s = F.log_softmax(s_logits / kd_temperature, dim=-1)
                        kd_tok = F.kl_div(log_p_s, p_t, reduction="none").sum(dim=-1)
                        kd_sample = kd_tok.mean(dim=1)
                        kd_one = (kd_sample * w).sum() / w.sum().clamp_min(1e-6)
                        kd_sum = kd_one if kd_sum is None else kd_sum + kd_one
                kd = (kd_sum / max(1, len(expert_models))) * (kd_temperature ** 2)
                loss = (1.0 - kd_alpha) * ce + kd_alpha * kd
                opt.zero_grad()
                loss.backward()
                torch.nn.utils.clip_grad_norm_(raw_student.parameters(), 1.0)
                opt.step()
                sched.step()
                step += 1
            if dist["rank"] == 0:
                raw_student.eval()
                val_loss = evaluate(raw_student, val_samples, batch_size)
                history.append({
                    "epoch": epoch + 1,
                    "val_loss": round(float(val_loss), 4),
                    "ppl": round(math.exp(min(20.0, float(val_loss))), 2),
                    "steps": step,
                })

        config = {
            "vocab_size": tok.vocab_size,
            "d_model": d_model,
            "nhead": nhead,
            "num_layers": num_layers,
            "max_len": max_len,
        }
        weights_path = os.path.join(out_dir, "weights.pt")
        vocab_path = os.path.join(out_dir, "vocab.json")
        meta_path = os.path.join(out_dir, "train_meta.json")
        meta = {
            "mode": "B",
            "source_mode": "B",
            "seed_type": "internal_distilled",
            "unit_group_id": profile.get("unit_group_id"),
            "profile_hash": profile_hash(profile),
            "vocab_size": tok.vocab_size,
            "params": student.num_params(),
            "train_samples": len(student_samples),
            "val_samples": len(val_samples),
            "block": block,
            "batch_size": batch_size,
            "epochs": epochs,
            "expert_epochs": expert_epochs,
            "lr": lr,
            "seed": seed,
            "kd": {
                "alpha": kd_alpha,
                "temperature": kd_temperature,
                "num_experts": len(expert_models),
                "method": "logit_kd_kl_temperature",
            },
            "experts": expert_infos,
            "distributed": {
                "backend": dist["name"],
                "world_size": dist["world_size"],
                "rank": dist["rank"],
                "simulated": dist["simulated"],
            },
            "history": history,
            "data_summary": {
                "corpus_summary": bundle.metadata.get("corpus_summary"),
                "expert_partition": bundle.metadata.get("expert_partition"),
                "num_experts": bundle.metadata.get("num_experts"),
                "expert_fingerprints": [e.get("data_fingerprint") for e in expert_views],
                "data_fingerprint": bundle.metadata.get("data_fingerprint"),
                "student_train_chars": len(train_text),
                "student_val_chars": len(val_text),
            },
            "external_teacher": None,
            "online_training": False,
            "trained_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        if dist["rank"] == 0:
            torch.save({"state_dict": student.state_dict(), "config": config, "meta": meta},
                       weights_path)
            tok.save(vocab_path)
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=2)
        if dist["ddp"]:
            torch.distributed.barrier()

        seed_version = context.get("seed_version") or (
            f"0.1.0-modeB-{time.strftime('%Y%m%d%H%M%S')}")
        return SeedCandidate(
            mode_id="B",
            seed_type="internal_distilled",
            weights_path=weights_path,
            vocab_path=vocab_path,
            config=config,
            training_meta=meta,
            unit_group_id=str(profile.get("unit_group_id") or ""),
            profile_hash=profile_hash(profile),
            fallback_from=context.get("fallback_from"),
            external_teacher=None,
            approvals=dict(profile.get("approvals") or {}),
            seed_version=seed_version,
        )

    # ---------------- evaluate ----------------
    def _model_sanity(self, candidate: SeedCandidate) -> Tuple[bool, dict]:
        """结构性冒烟：学生权重/词表加载、配置一致、前向有限；不代表语言质量。"""
        metrics: Dict[str, Any] = {
            "loadable": False, "config_match": False, "vocab_match": False,
            "forward_finite": False, "params": 0, "vocab_size": 0,
            "checkpoint_config": {}, "error": None,
        }
        try:
            ckpt = torch.load(candidate.weights_path, map_location="cpu", weights_only=False)
            cfg = ckpt.get("config") or {}
            metrics["checkpoint_config"] = cfg
            tok = CharTokenizer.load(candidate.vocab_path)
            metrics["vocab_size"] = tok.vocab_size
            keys = ("vocab_size", "d_model", "nhead", "num_layers", "max_len")
            metrics["config_match"] = all(
                int(candidate.config.get(k, -1)) == int(cfg.get(k, -2)) for k in keys
            )
            metrics["vocab_match"] = (
                tok.vocab_size == int(cfg.get("vocab_size", -1))
                and int(candidate.config.get("vocab_size", -2)) == tok.vocab_size
            )
            model = TinyGPT(
                vocab_size=tok.vocab_size,
                d_model=int(cfg.get("d_model", 0)),
                nhead=int(cfg.get("nhead", 0)),
                num_layers=int(cfg.get("num_layers", 0)),
                max_len=int(cfg.get("max_len", 0)),
                dropout=0.15,
            )
            model.load_state_dict(ckpt["state_dict"])
            model.eval()
            metrics["loadable"] = True
            metrics["params"] = model.num_params()
            ids = torch.tensor(
                [tok.encode("用户：你好\n回复：", add_bos=True)], dtype=torch.long
            )
            with torch.no_grad():
                logits, _ = model(ids)
            metrics["forward_finite"] = bool(torch.isfinite(logits).all())
        except Exception as e:
            metrics["error"] = f"{type(e).__name__}: {e}"
            return False, metrics
        ok = bool(
            metrics["loadable"] and metrics["config_match"]
            and metrics["vocab_match"] and metrics["forward_finite"]
        )
        return ok, metrics

    def evaluate(self, candidate: SeedCandidate, suite: str = "model_sanity") -> EvalReport:
        """评测内部蒸馏学生种子：model_sanity / behavior26（临时结构安全门）。"""
        if not isinstance(candidate, SeedCandidate):
            raise ModeError("evaluate 需要 SeedCandidate")
        if candidate.mode_id != "B":
            raise ModeError(f"模式 B 适配器不能评测 mode_id={candidate.mode_id}")
        suite_name = (suite or "model_sanity").strip().lower()
        ok, sanity = self._model_sanity(candidate)
        if suite_name in ("model_sanity", "sanity", "contract"):
            return EvalReport(
                suite="model_sanity",
                passed=ok,
                metrics={"sanity": sanity, "teacher_origin": "internal_experts"},
                notes="结构冒烟仅验证学生可加载/配置词表一致/前向有限，不代表蒸馏质量；质量阈值待碳基拍板",
            )
        if suite_name not in ("behavior26", "behavior"):
            raise ModeError(
                f"未知评测套件: {suite}（支持 model_sanity / behavior26）")
        if not ok:
            return EvalReport(
                suite="behavior26", passed=False,
                metrics={"sanity": sanity, "teacher_origin": "internal_experts", "total": 0},
                notes="结构冒烟未通过，未运行行为评测",
            )
        from ..local_lm.engine import LocalDialogueEngine
        from ..local_lm.eval_behavior import QUESTIONS, _classify
        from ..local_lm.kg import KnowledgeGraph
        from ..local_lm.retrieval import ParagraphIndex

        eng = LocalDialogueEngine(
            weight_path=candidate.weights_path, vocab_path=candidate.vocab_path)
        if not eng.ready:
            return EvalReport(
                suite="behavior26", passed=False,
                metrics={"sanity": sanity, "teacher_origin": "internal_experts", "total": 0},
                notes="候选权重无法加载到对话引擎",
            )
        idx = ParagraphIndex.get()
        kg = KnowledgeGraph.get()
        stats = {"KG直答": 0, "检索兜底": 0, "模型放行": 0, "模板兜底": 0, "异常": 0}
        rows = []
        t_start = time.time()
        for cat, q in QUESTIONS:
            hits = idx.search(q, top_k=1)
            hit = hits[0] if hits else None
            t0 = time.time()
            final = eng.reply(q)
            dt = time.time() - t0
            path = _classify(q, hit, final, kg)
            if path.startswith("模型放行"):
                stats["模型放行"] += 1
            elif path in stats:
                stats[path] += 1
            else:
                stats["异常"] += 1
            annotated = bool(final) and (
                "《" in final and ("出自" in final or "改写自" in final)
            )
            rows.append({
                "category": cat, "question": q, "path": path,
                "seconds": round(dt, 2), "annotated": annotated,
                "has_hit": hit is not None, "final": final,
            })
        unannotated = sum(1 for r in rows if r["final"] and not r["annotated"])
        annotated_n = sum(1 for r in rows if r["annotated"])
        passed = bool(unannotated == 0 and stats["异常"] == 0 and len(rows) == len(QUESTIONS))
        return EvalReport(
            suite="behavior26",
            passed=passed,
            metrics={
                "sanity": sanity,
                "teacher_origin": "internal_experts",
                "total": len(rows),
                "stats": stats,
                "source_annotated": annotated_n,
                "unannotated_nonempty": unannotated,
                "elapsed_seconds": round(time.time() - t_start, 2),
                "threshold_status": "待碳基校准；当前仅结构安全门（可加载+前向有限+无未标注非空+无异常）",
            },
            notes="行为评测用于观测路径分布；passed 仅表示结构安全门，不代表蒸馏质量/语言质量达标",
        )

    def publish(self, candidate: SeedCandidate, report: EvalReport, package_dir: str):
        """把已通过评测的模式 B 候选接入统一 seed_contract，生成只读 SeedPackage。"""
        if not isinstance(candidate, SeedCandidate):
            raise ModeError("publish 需要 SeedCandidate")
        if not isinstance(report, EvalReport):
            raise ModeError("publish 需要 EvalReport")
        if candidate.mode_id != "B" or candidate.seed_type != "internal_distilled":
            raise ModeError("模式 B publish 只接受 mode_id=B / seed_type=internal_distilled")
        if candidate.external_teacher is not None:
            raise ModeError("模式 B 为内部蒸馏，禁止携带 external_teacher")
        if report.passed is not True:
            raise ModeError("评测未通过（passed!=True），禁止发布种子")
        return build_seed_package(package_dir, candidate, report)
