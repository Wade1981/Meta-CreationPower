"""模式 A：强 CPU 单机 + 对话同频（周期离线增量）。

S1 范围：实现 prepare_data 与 train：
- prepare_data：领域语料走既有数据燃料打分（可限定 corpus_roots），叠加经核验的
  本地对话样本（默认 output_dir/dialogue_samples.jsonl，或 context 指定路径）；
  未核验/受策略排除/重复/损坏样本一律拒收并计数；不写全局 checkpoints。
- train：从 DataBundle 训练 TinyGPT（可选从已有权重/词表增量续训）；只做离线
  批量训练，不接在线热训；产物写入独立输出目录并返回 SeedCandidate。
- evaluate / publish 仍留待后续阶段实现。
"""

from __future__ import annotations

import json
import math
import os
import random
import re
import time
from collections import Counter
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

_ALLOWED_SAMPLE_DEBRIS = ("用户：", "回复：", "```", "<", ">", "\\")


def _normalize_text(s: str) -> str:
    return re.sub(r"\s+", "", str(s or ""))


def _load_verified_dialogue(path: str) -> Tuple[List[dict], dict]:
    """读取本地对话样本 JSONL；只有显式核验且未被策略排除的样本才可进训练。"""
    stats: Dict[str, Any] = {
        "path": os.path.basename(path),
        "total_lines": 0,
        "accepted": 0,
        "rejected": 0,
        "reject_reasons": {},
        "accepted_chars": 0,
    }
    reasons: Counter = Counter()
    samples: List[dict] = []
    seen = set()
    with open(path, "r", encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            stats["total_lines"] += 1
            try:
                rec = json.loads(line)
            except Exception:
                reasons["malformed_json"] += 1
                continue
            if not isinstance(rec, dict):
                reasons["not_object"] += 1
                continue
            q = str(rec.get("question") or "").strip()
            a = str(rec.get("answer") or "").strip()
            if len(q) < 2 or len(a) < 2:
                reasons["empty_question_or_answer"] += 1
                continue
            if rec.get("blocked") is True or rec.get("include_training") is False \
                    or rec.get("kind") in ("blocked", "unsafe"):
                reasons["policy_excluded"] += 1
                continue
            verified = rec.get("verified") is True or rec.get("carbon_verified") is True
            if not verified:
                reasons["unverified"] += 1
                continue
            if any(d in q or d in a for d in _ALLOWED_SAMPLE_DEBRIS):
                reasons["format_debris"] += 1
                continue
            key = _normalize_text(q) + "\x00" + _normalize_text(a)
            if key in seen:
                reasons["duplicate"] += 1
                continue
            seen.add(key)
            raw_w = rec.get("score", rec.get("weight", 1.0))
            try:
                w = float(raw_w)
            except (TypeError, ValueError):
                w = 1.0
            w = max(0.1, min(1.5, w))
            samples.append({
                "question": q,
                "answer": a,
                "weight": w,
                "source": str(rec.get("source") or "dialogue"),
                "verified_by": "carbon_verified" if rec.get("carbon_verified") is True else "verified",
                "turn_id": rec.get("turn_id"),
            })
            stats["accepted_chars"] += len(q) + len(a)
    stats["accepted"] = len(samples)
    stats["rejected"] = stats["total_lines"] - len(samples)
    stats["reject_reasons"] = dict(reasons)
    return samples, stats


def _join_weighted(parts: List[Tuple[str, float]], sep: str = "\n") -> Tuple[str, List[float]]:
    texts: List[str] = []
    weights: List[float] = []
    for i, (t, w) in enumerate(parts):
        if i:
            texts.append(sep)
            weights.extend([1.0] * len(sep))
        texts.append(t)
        weights.extend([w] * len(t))
    return "".join(texts), weights


class ModeAAdapter:
    mode_id = "A"
    seed_type = "self_trained"

    def capabilities(self) -> ModeCapabilities:
        return ModeCapabilities(
            mode_id="A",
            mode_name="强 CPU 单机 + 对话同频（周期离线增量）",
            seed_type="self_trained",
            description="单机 CPU 训练种子；对话数据经验证/打分后周期离线增量训练；禁止在线热训",
            hardware_requirements=["cpu_single", "output_dir"],
            distributed_required=False,
            external_required=False,
            online_training_allowed=False,
        )

    def check_ready(self, profile: dict, env: Optional[dict] = None) -> ModeReadiness:
        env = env or {}
        hw = profile.get("hardware") or {}
        missing = []
        warnings = []
        cpu = hw.get("cpu_cores", env.get("cpu_cores"))
        if not isinstance(cpu, (int, float)) or cpu <= 0:
            missing.append("hardware.cpu_cores>0")
        ram = hw.get("ram_gb", env.get("ram_gb"))
        if not isinstance(ram, (int, float)) or ram <= 0:
            missing.append("hardware.ram_gb>0")
        elif ram < 8:
            warnings.append("hardware.ram_gb<8，训练/推理内存余量可能不足")
        if not str(profile.get("output_dir") or "").strip():
            missing.append("output_dir")
        if not isinstance(profile.get("data_policy"), dict):
            missing.append("data_policy")
        else:
            if profile["data_policy"].get("exclude_generated_docs") is not True:
                warnings.append("建议 data_policy.exclude_generated_docs=true 以防自产自训污染")
        if (profile.get("external_distill") or {}).get("enabled") is True:
            warnings.append("A 模式为纯自训，忽略 external_distill.enabled=true；不加载外部教师")
        if hw.get("accelerator") not in (None, "", "cpu"):
            warnings.append("A 模式按 CPU 单机执行，不启用 GPU/分布式配置")
        if hw.get("distributed") is True:
            warnings.append("A 模式不使用分布式后端")
        return ModeReadiness(
            mode_id="A", ready=not missing,
            missing_requirements=missing, warnings=warnings,
        )

    # ---------------- data ----------------
    def _dialogue_path(self, profile: dict, context: dict) -> Optional[str]:
        explicit = context.get("dialogue_path")
        if explicit:
            if not os.path.isfile(explicit):
                raise ModeError(f"对话样本文件不存在: {explicit}")
            return explicit
        data_dir = context.get("data_dir")
        if data_dir:
            cand = os.path.join(data_dir, "dialogue_samples.jsonl")
            if os.path.isfile(cand):
                return cand
        out = profile.get("output_dir")
        if out:
            cand = os.path.join(out, "dialogue_samples.jsonl")
            if os.path.isfile(cand):
                return cand
        return None

    def prepare_data(self, context: dict) -> DataBundle:
        """构建领域语料（打分）+ 经核验本地对话样本的 DataBundle；不写全局产物。"""
        context = context or {}
        profile = context.get("profile")
        if not isinstance(profile, dict):
            raise ModeError("模式 A prepare_data 需要 context['profile']")
        readiness = self.check_ready(profile, context.get("env") or {})
        if not readiness.ready:
            raise ModeNotReady("A", readiness.missing_requirements)

        min_score = float(context.get("min_score", 0.70))
        val_ratio = float(context.get("val_ratio", 0.05))
        seed = int(context.get("seed", 20261030))
        roots = context.get("corpus_roots")
        roots_list = list(roots) if roots else None
        fuel = build_fuel_dataset(
            min_score=min_score, val_ratio=val_ratio, seed=seed,
            write_artifacts=False, roots=roots_list,
        )
        train_text = fuel["train_text"]
        val_text = fuel["val_text"]
        train_weights = list(fuel["train_weights"])

        dialogue_samples: List[dict] = []
        dialogue_stats: Dict[str, Any] = {
            "path": None, "total_lines": 0, "accepted": 0, "rejected": 0,
            "reject_reasons": {}, "accepted_chars": 0,
        }
        dlg_path = self._dialogue_path(profile, context)
        if dlg_path is not None:
            dialogue_samples, dialogue_stats = _load_verified_dialogue(dlg_path)
        if dialogue_samples:
            parts = [(f"用户：{s['question']}\n回复：{s['answer']}\n", s["weight"])
                     for s in dialogue_samples]
            dlg_text, dlg_weights = _join_weighted(parts, sep="\n")
            sep = "\n\n"
            train_text = train_text + sep + dlg_text
            train_weights = train_weights + [1.0] * len(sep) + dlg_weights

        if len(train_text) != len(train_weights):
            raise ModeError("prepare_data 内部错误：train_text 与权重长度不一致")

        # 对话样本是否被纳入的指纹（文本 + 权重规整化后哈希）
        fingerprint_src = (
            f"train_chars={len(train_text)}|val_chars={len(val_text)}|"
            f"accepted_dlg={dialogue_stats.get('accepted', 0)}|"
            f"corpus={fuel['stats'].get('summary', '')}"
        )
        meta: Dict[str, Any] = {
            "mode": "A",
            "profile_hash": profile_hash(profile),
            "unit_group_id": profile.get("unit_group_id"),
            "min_score": min_score,
            "val_ratio": val_ratio,
            "seed": seed,
            "corpus_roots": roots_list,
            "corpus_summary": fuel["stats"].get("summary"),
            "fuel_stats": fuel["stats"],
            "dialogue_stats": dialogue_stats,
            "train_chars": len(train_text),
            "val_chars": len(val_text),
            "train_weight_mean": (
                round(sum(train_weights) / max(1, len(train_weights)), 4)
            ),
            "data_fingerprint": sha256_text(fingerprint_src),
            "online_training": False,
        }
        return DataBundle(
            samples=dialogue_samples,
            metadata=meta,
            train_text=train_text,
            val_text=val_text,
            train_weights=train_weights,
        )

    # ---------------- train ----------------
    def train(self, context: dict) -> SeedCandidate:
        """周期离线训练一次；返回 SeedCandidate（未评测/未发布）。"""
        context = context or {}
        profile = context.get("profile")
        if not isinstance(profile, dict):
            raise ModeError("模式 A train 需要 context['profile']")
        readiness = self.check_ready(profile, context.get("env") or {})
        if not readiness.ready:
            raise ModeNotReady("A", readiness.missing_requirements)

        bundle = context.get("data_bundle")
        if bundle is None:
            bundle = self.prepare_data(context)
        if not isinstance(bundle, DataBundle):
            raise ModeError("context['data_bundle'] 必须是 DataBundle")
        train_text = bundle.train_text or bundle.metadata.get("train_text", "")
        val_text = bundle.val_text or bundle.metadata.get("val_text", "")
        train_weights = bundle.train_weights or bundle.metadata.get("train_weights") or []
        if not train_text or not val_text:
            raise ModeError("DataBundle 缺少 train_text/val_text")
        if len(train_text) != len(train_weights):
            raise ModeError("DataBundle 的 train_text 与 train_weights 长度不一致")

        block = int(context.get("block", 192))
        batch_size = int(context.get("batch_size", 16))
        epochs = int(context.get("epochs", 1))
        lr = float(context.get("lr", 3e-4))
        max_steps = int(context.get("max_steps_per_epoch", 0))
        seed = int(context.get("seed", bundle.metadata.get("seed", 20261030)))
        if block < 4 or batch_size < 1 or epochs < 1:
            raise ModeError("训练参数非法：block>=4, batch_size>=1, epochs>=1")
        torch.manual_seed(seed)
        random.seed(seed)

        init_weights = context.get("init_weights")
        init_vocab = context.get("init_vocab")
        ckpt = None
        if init_weights or init_vocab:
            if not (init_weights and init_vocab and os.path.isfile(init_weights)
                    and os.path.isfile(init_vocab)):
                raise ModeError("增量训练需同时提供存在的 init_weights 与 init_vocab")
            ckpt = torch.load(init_weights, map_location="cpu", weights_only=False)
            cfg = ckpt.get("config") or {}
            tok = CharTokenizer.load(init_vocab)
            d_model = int(cfg.get("d_model", 320))
            nhead = int(cfg.get("nhead", 4))
            num_layers = int(cfg.get("num_layers", 4))
            max_len = int(cfg.get("max_len", block + 4))
            if tok.vocab_size != int(cfg.get("vocab_size", tok.vocab_size)):
                raise ModeError("init_vocab 与 init_weights 的 vocab_size 不一致")
            if block + 1 > max_len:
                raise ModeError(f"block={block} 超过种子 max_len-1={max_len - 1}")
            model = TinyGPT(vocab_size=tok.vocab_size, d_model=d_model, nhead=nhead,
                            num_layers=num_layers, max_len=max_len, dropout=0.15)
            model.load_state_dict(ckpt["state_dict"])
            resumed = True
        else:
            d_model = int(context.get("d_model", 320))
            nhead = int(context.get("nhead", 4))
            num_layers = int(context.get("num_layers", 4))
            max_len = block + 4
            if d_model % nhead != 0:
                raise ModeError("d_model 必须能被 nhead 整除")
            tok = CharTokenizer.from_text(
                train_text,
                min_freq=int(context.get("min_freq", 2)),
                max_vocab=int(context.get("max_vocab", 6000)),
            )
            model = TinyGPT(vocab_size=tok.vocab_size, d_model=d_model, nhead=nhead,
                            num_layers=num_layers, max_len=max_len, dropout=0.15)
            resumed = False

        train_ids = tok.encode(train_text)
        if len(train_ids) != len(train_weights):
            raise ModeError("编码后 train_ids 与权重长度不一致（应为字级词表 1 字=1 token）")
        train_samples = make_weighted_chunks(train_ids, train_weights, block, stride=block)
        if not train_samples:
            raise ModeError(f"训练文本不足一个 block（需 >={block + 1} 字符）")
        val_ids = tok.encode(val_text)
        val_samples = make_chunks(val_ids, block, stride=block)
        if not val_samples:
            raise ModeError(f"验证文本不足一个 block（需 >={block + 1} 字符）")

        opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
        limit = len(train_samples) if max_steps <= 0 else min(len(train_samples), max_steps)
        total_steps = math.ceil(limit / batch_size) * epochs
        sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(1, total_steps))

        out_dir = context.get("output_dir") or os.path.join(
            profile["output_dir"], "mode_a", time.strftime("run_%Y%m%d_%H%M%S"))
        os.makedirs(out_dir, exist_ok=True)
        weights_path = os.path.join(out_dir, "weights.pt")
        vocab_path = os.path.join(out_dir, "vocab.json")
        meta_path = os.path.join(out_dir, "train_meta.json")

        history: List[dict] = []
        step = 0
        for epoch in range(epochs):
            model.train()
            random.shuffle(train_samples)
            running = 0.0
            for i in range(0, limit, batch_size):
                batch = train_samples[i: i + batch_size]
                if not batch:
                    break
                x = torch.stack([b[0] for b in batch])
                y = torch.stack([b[1] for b in batch])
                w = torch.stack([b[2] for b in batch])
                logits, _ = model(x)
                token_loss = F.cross_entropy(
                    logits.view(-1, logits.size(-1)), y.view(-1), reduction="none"
                ).view(x.size(0), x.size(1))
                sample_loss = token_loss.mean(dim=1)
                loss = (sample_loss * w).sum() / w.sum().clamp_min(1e-6)
                opt.zero_grad()
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                opt.step()
                sched.step()
                running += float(loss.detach())
                step += 1
            val_loss = evaluate(model, val_samples, batch_size)
            ppl = math.exp(min(20.0, val_loss))
            history.append({
                "epoch": epoch + 1,
                "val_loss": round(val_loss, 4),
                "ppl": round(ppl, 2),
                "steps": step,
            })

        config = {
            "vocab_size": tok.vocab_size,
            "d_model": d_model,
            "nhead": nhead,
            "num_layers": num_layers,
            "max_len": max_len,
        }
        meta = {
            "mode": "A",
            "source_mode": "A",
            "unit_group_id": profile.get("unit_group_id"),
            "profile_hash": profile_hash(profile),
            "vocab_size": tok.vocab_size,
            "params": model.num_params(),
            "train_samples": len(train_samples),
            "val_samples": len(val_samples),
            "block": block,
            "batch_size": batch_size,
            "epochs": epochs,
            "lr": lr,
            "seed": seed,
            "resumed_from": os.path.basename(init_weights) if resumed else None,
            "unk_tokens": int(sum(1 for i in train_ids if i == tok.unk_id)),
            "history": history,
            "data_summary": {
                "corpus_summary": bundle.metadata.get("corpus_summary"),
                "dialogue_stats": bundle.metadata.get("dialogue_stats"),
                "data_fingerprint": bundle.metadata.get("data_fingerprint"),
                "train_chars": len(train_text),
                "val_chars": len(val_text),
            },
            "online_training": False,
            "trained_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        torch.save({"state_dict": model.state_dict(), "config": config, "meta": meta},
                   weights_path)
        tok.save(vocab_path)
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)

        seed_version = context.get("seed_version") or (
            f"0.1.0-modeA-{time.strftime('%Y%m%d%H%M%S')}")
        return SeedCandidate(
            mode_id="A",
            seed_type="self_trained",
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
        """结构性冒烟：加载权重/词表、配置一致、前向有限；不代表语言质量。"""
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
        """评测候选种子：model_sanity（结构冒烟）/ behavior26（固定 26 题行为观测）。

        注意：当前行为合格线仍是待碳基校准的临时结构安全门，不宣称语言质量达标。
        """
        if not isinstance(candidate, SeedCandidate):
            raise ModeError("evaluate 需要 SeedCandidate")
        if candidate.mode_id != "A":
            raise ModeError(f"模式 A 适配器不能评测 mode_id={candidate.mode_id}")
        suite_name = (suite or "model_sanity").strip().lower()
        ok, sanity = self._model_sanity(candidate)
        if suite_name in ("model_sanity", "sanity", "contract"):
            return EvalReport(
                suite="model_sanity",
                passed=ok,
                metrics={"sanity": sanity},
                notes="结构冒烟仅验证可加载/配置词表一致/前向有限，不代表语言质量；质量阈值待碳基拍板",
            )
        if suite_name not in ("behavior26", "behavior"):
            raise ModeError(
                f"未知评测套件: {suite}（支持 model_sanity / behavior26）")
        if not ok:
            return EvalReport(
                suite="behavior26", passed=False,
                metrics={"sanity": sanity, "total": 0},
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
                metrics={"sanity": sanity, "total": 0},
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
                "total": len(rows),
                "stats": stats,
                "source_annotated": annotated_n,
                "unannotated_nonempty": unannotated,
                "elapsed_seconds": round(time.time() - t_start, 2),
                "threshold_status": "待碳基校准；当前仅结构安全门（可加载+前向有限+无未标注非空+无异常）",
            },
            notes="行为评测用于观测路径分布；passed 仅表示结构安全门，不代表语言质量达标",
        )

    def publish(self, candidate: SeedCandidate, report: EvalReport, package_dir: str):
        """把已通过评测的模式 A 候选接入统一 seed_contract，生成只读 SeedPackage。"""
        if not isinstance(candidate, SeedCandidate):
            raise ModeError("publish 需要 SeedCandidate")
        if not isinstance(report, EvalReport):
            raise ModeError("publish 需要 EvalReport")
        if candidate.mode_id != "A" or candidate.seed_type != "self_trained":
            raise ModeError("模式 A publish 只接受 mode_id=A / seed_type=self_trained")
        if report.passed is not True:
            raise ModeError("评测未通过（passed!=True），禁止发布种子")
        return build_seed_package(package_dir, candidate, report)
