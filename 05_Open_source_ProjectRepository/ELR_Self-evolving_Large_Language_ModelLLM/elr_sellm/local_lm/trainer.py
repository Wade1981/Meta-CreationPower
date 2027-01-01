"""训练入口：语料 -> 字级词表 -> TinyGPT -> 权重快照。

用法：
    python -m elr_sellm.local_lm.trainer --epochs 3 --steps 600

产物默认写入 elr_sellm/local_lm/checkpoints/：
    vocab.json / elr_lm_v1.pt / train_meta.json
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import time
from typing import List, Tuple

import torch
import torch.nn.functional as F

from .corpus import build_corpus, build_dialogue_text, split_train_val
from .model import TinyGPT
from .scoring import build_fuel_dataset
from .tokenizer import CharTokenizer

PKG_DIR = os.path.dirname(os.path.abspath(__file__))
CKPT_DIR = os.path.join(PKG_DIR, "checkpoints")
VOCAB_PATH = os.path.join(CKPT_DIR, "vocab.json")
WEIGHT_PATH = os.path.join(CKPT_DIR, "elr_lm_v1.pt")
META_PATH = os.path.join(CKPT_DIR, "train_meta.json")


def make_chunks(ids: List[int], block: int, stride: int) -> List[Tuple[torch.Tensor, torch.Tensor]]:
    """把长序列切成 (x, y) 训练对，y 为 x 右移一位。"""
    samples: List[Tuple[torch.Tensor, torch.Tensor]] = []
    for i in range(0, max(1, len(ids) - block), stride):
        chunk = ids[i: i + block + 1]
        if len(chunk) < block + 1:
            break
        x = torch.tensor(chunk[:-1], dtype=torch.long)
        y = torch.tensor(chunk[1:], dtype=torch.long)
        samples.append((x, y))
    return samples


def make_weighted_chunks(ids: List[int], char_weights: List[float], block: int,
                         stride: int) -> List[Tuple[torch.Tensor, torch.Tensor, torch.Tensor]]:
    """带样本权重的切块：一个块的权重 = 块内逐字权重的均值（字级词表 1 字 = 1 token）。"""
    samples: List[Tuple[torch.Tensor, torch.Tensor, torch.Tensor]] = []
    for i in range(0, max(1, len(ids) - block), stride):
        chunk = ids[i: i + block + 1]
        if len(chunk) < block + 1:
            break
        w = sum(char_weights[i: i + block + 1]) / len(chunk)
        x = torch.tensor(chunk[:-1], dtype=torch.long)
        y = torch.tensor(chunk[1:], dtype=torch.long)
        samples.append((x, y, torch.tensor(max(0.05, w), dtype=torch.float32)))
    return samples


@torch.no_grad()
def evaluate(model: TinyGPT, val_samples, batch_size: int, max_batches: int = 40) -> float:
    model.eval()
    total, count = 0.0, 0
    for i in range(0, min(len(val_samples), max_batches * batch_size), batch_size):
        batch = val_samples[i: i + batch_size]
        if not batch:
            break
        x = torch.stack([b[0] for b in batch])
        y = torch.stack([b[1] for b in batch])
        _, loss = model(x, y)
        total += float(loss)
        count += 1
    return total / max(1, count)


def _save(model: TinyGPT, tok: CharTokenizer, meta: dict, block: int,
          d_model: int, num_layers: int) -> None:
    """落盘权重+词表+元信息；每轮都保存，便于中途评估最新状态。"""
    os.makedirs(CKPT_DIR, exist_ok=True)
    torch.save({"state_dict": model.state_dict(),
                "config": {"vocab_size": tok.vocab_size, "d_model": d_model, "nhead": 4,
                           "num_layers": num_layers, "max_len": block + 4},
                "meta": meta}, WEIGHT_PATH)
    tok.save(VOCAB_PATH)
    with open(META_PATH, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)


def train(epochs: int = 3, block: int = 192, batch_size: int = 16, lr: float = 4e-4,
          max_steps_per_epoch: int = 600, seed: int = 20261030,
          d_model: int = 192, num_layers: int = 3, data_score: bool = True,
          min_score: float = 0.70, resume: bool = False) -> dict:
    torch.manual_seed(seed)
    random.seed(seed)

    fuel_stats = None
    if data_score:
        fuel = build_fuel_dataset(min_score=min_score, seed=seed)
        train_text, val_text = fuel["train_text"], fuel["val_text"]
        train_weights = fuel["train_weights"]
        fuel_stats = fuel["stats"]
        corpus_summary = fuel_stats["summary"]
    else:
        corpus, stats = build_corpus()
        if stats.chars < 100_000:
            raise RuntimeError(f"语料过少（{stats.chars} 字符），请先补充文档")
        dialogue = build_dialogue_text(corpus)
        full_text = corpus + "\n\n" + dialogue + "\n\n" + dialogue
        train_text, val_text = split_train_val(full_text)
        train_weights = None
        corpus_summary = stats.summary()

    ckpt = None
    base_validation = None
    if resume and os.path.isfile(VOCAB_PATH) and os.path.isfile(WEIGHT_PATH):
        tok = CharTokenizer.load(VOCAB_PATH)
        ckpt = torch.load(WEIGHT_PATH, map_location="cpu", weights_only=False)
        cfg = ckpt.get("config", {})
        d_model = int(cfg.get("d_model", d_model))
        num_layers = int(cfg.get("num_layers", num_layers))
        hist = (ckpt.get("meta") or {}).get("history") or []
        base_validation = hist[-1] if hist else None
    else:
        tok = CharTokenizer.from_text(train_text, min_freq=2, max_vocab=6000)
    tok.save(VOCAB_PATH)

    train_ids = tok.encode(train_text)
    if data_score and train_weights is not None:
        if len(train_ids) != len(train_weights):
            raise RuntimeError("打分权重与字符序列长度不一致（字级词表应为 1 字 = 1 token）")
        train_samples = make_weighted_chunks(train_ids, train_weights, block, stride=block)
    else:
        train_samples = [(x, y, torch.tensor(1.0)) for x, y in make_chunks(train_ids, block, block)]
    val_samples = make_chunks(tok.encode(val_text), block, stride=block)

    model = TinyGPT(vocab_size=tok.vocab_size, d_model=d_model, nhead=4,
                    num_layers=num_layers, max_len=block + 4, dropout=0.15)
    if ckpt is not None:
        model.load_state_dict(ckpt["state_dict"])
        print(f"[续训] 已从 {WEIGHT_PATH} 加载权重（vocab_size={tok.vocab_size}）")
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
    if max_steps_per_epoch <= 0:            # 0/负数 = 每轮用全量样本
        max_steps_per_epoch = len(train_samples)
    # T_max 必须按优化器步数（batch 数）计：v3 误用样本数，调度被放大 batch 倍，
    # 余弦几乎不走、lr 实际恒定，本次修正
    total_steps = math.ceil(min(len(train_samples), max_steps_per_epoch) / batch_size) * epochs
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(1, total_steps))

    meta = {
        "corpus": corpus_summary,
        "data_scoring": {
            "enabled": data_score,
            "min_score": min_score if data_score else None,
            "stats": fuel_stats,
        },
        "resume": ckpt is not None,
        "base_validation": base_validation,
        "vocab_size": tok.vocab_size,
        "params": model.num_params(),
        "train_samples": len(train_samples),
        "val_samples": len(val_samples),
        "epochs": epochs,
        "block": block,
        "batch_size": batch_size,
        "lr": lr,
        "d_model": d_model,
        "num_layers": num_layers,
        "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "history": [],
    }
    print(f"[语料] {corpus_summary}")
    print(f"[词表] vocab_size={tok.vocab_size}")
    print(f"[模型] params={model.num_params() / 1e6:.2f}M  block={block}  d_model={d_model}  layers={num_layers}")
    print(f"[打分] {'开启' if data_score else '关闭'}  min_score={min_score if data_score else '-'}")

    step = 0
    for epoch in range(epochs):
        model.train()
        random.shuffle(train_samples)
        limit = min(len(train_samples), max_steps_per_epoch)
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
            if step % 50 == 0:
                print(f"  epoch {epoch + 1} step {step} loss={running / 50:.4f}")
                running = 0.0

        val_loss = evaluate(model, val_samples, batch_size)
        ppl = math.exp(min(20.0, val_loss))
        meta["history"].append({"epoch": epoch + 1, "val_loss": round(val_loss, 4),
                                "ppl": round(ppl, 2), "steps": step})
        print(f"[验证] epoch {epoch + 1}: loss={val_loss:.4f} ppl={ppl:.2f}")
        _save(model, tok, meta, block, d_model, num_layers)
        print(f"[保存] epoch {epoch + 1} -> {WEIGHT_PATH}")

    _save(model, tok, meta, block, d_model, num_layers)
    print(f"[保存] {WEIGHT_PATH}")
    print(f"[保存] {VOCAB_PATH}")
    return meta


def main() -> None:
    parser = argparse.ArgumentParser(description="ELR 自训语言模型")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--steps", type=int, default=600, dest="steps")
    parser.add_argument("--block", type=int, default=192)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--lr", type=float, default=4e-4)
    parser.add_argument("--d_model", type=int, default=192, dest="d_model")
    parser.add_argument("--layers", type=int, default=3, dest="layers")
    parser.add_argument("--no-score", action="store_true", dest="no_score",
                        help="关闭数据燃料打分（全量等权，旧版行为对照用）")
    parser.add_argument("--min-score", type=float, default=0.70, dest="min_score",
                        help="数据燃料拒收阈值（默认 0.70）")
    parser.add_argument("--resume", action="store_true",
                        help="从当前检查点继续训练（沿用已有词表与权重）")
    args = parser.parse_args()
    train(epochs=args.epochs, block=args.block, batch_size=args.batch,
          lr=args.lr, max_steps_per_epoch=args.steps,
          d_model=args.d_model, num_layers=args.layers,
          data_score=not args.no_score, min_score=args.min_score, resume=args.resume)


if __name__ == "__main__":
    main()
