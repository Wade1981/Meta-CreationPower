"""同伴互蒸导出端：把本机对「已验收样本」的下一 token 分布写成 top-k 交换记录。

协议与 data_pipeline.PeerTeacherProvider（导入端）严格对齐：

    {"v":1,"from":<硅基ID>,"ts":<unix>,"model":<ckpt名>,"gen":<代数>,
     "tokenizer_sha":<分词器指纹>,"text":<脱敏原文>,"label":"correct",
     "topic":<主题>,"temp":<温度>,"topk":[[[tid,prob],...],...],
     "mass":<top-k 平均覆盖率>,"truncated":false,"sha":<原文指纹>}

topk[i] 对应「第 i 个位置的下一 token 分布」，编码与 TokenDataset 一致
（encode(add_special=True)），因此导入端无需二次对齐。

导出规则（对应计划八·4）：只导 label=correct、默认关闭（--enable 或
ELR_PEER_EXPORT=on）、脱敏、batch 内与历史文件去重、按 topic 限流、
原子写入（.tmp -> os.replace），避免导入端读到半行。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import socket
import time
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import torch

from elr_sellm.core_dev.seed_training.seed_model import SeedTransformer
from elr_sellm.core_dev.seed_training.tokenizer_builder import SeedTokenizer

PROTOCOL_VERSION = 1

# 脱敏：手机号、邮箱、身份证、内网 IP、Windows/Unix 绝对路径、API Key 形态
REDACT_RULES: Sequence[Tuple[re.Pattern, str]] = (
    (re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"), "<PHONE>"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "<EMAIL>"),
    (re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)"), "<IDCARD>"),
    (re.compile(r"\b(?:10|172|192)\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"), "<IP>"),
    (re.compile(r"[A-Za-z]:\\[^\s\"']+"), "<PATH>"),
    (re.compile(r"\b(?:sk|pk)-[A-Za-z0-9]{16,}\b"), "<KEY>"),
)


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def redact(text: str) -> str:
    for pattern, repl in REDACT_RULES:
        text = pattern.sub(repl, text)
    return text


class PeerExporter:
    """把本机冻结种子的软标签导出到交换箱。模型只读，不参与梯度。"""

    def __init__(self, tokenizer: SeedTokenizer, model: Any, out_dir: str,
                 k: int = 8, temperature: float = 2.0, max_len: int = 512,
                 gen: Optional[int] = None, peer_id: Optional[str] = None,
                 tokenizer_path: Optional[str] = None,
                 model_name: str = "seed",
                 allow_labels: Sequence[str] = ("correct",),
                 max_per_topic: int = 200,
                 min_mass: float = 0.5,
                 min_pos_mass: float = 0.1) -> None:
        self.tokenizer = tokenizer
        self.model = model
        self.out_dir = out_dir
        self.k = max(1, int(k))
        self.temperature = max(1e-3, float(temperature))
        self.max_len = max(2, int(max_len))
        self.gen = gen
        self.peer_id = peer_id or os.environ.get("ELR_PEER_ID") or socket.gethostname()
        self.model_name = model_name
        self.tokenizer_sha = (_sha256_file(tokenizer_path)
                              if tokenizer_path and os.path.exists(tokenizer_path) else "")
        self.allow_labels = tuple(allow_labels)
        self.max_per_topic = max(1, int(max_per_topic))
        self.min_mass = max(0.0, float(min_mass))
        self.min_pos_mass = max(0.0, float(min_pos_mass))

    def _soft_topk(self, text: str
                   ) -> Tuple[List[int], List[List[List[Any]]], bool, float, int, int]:
        """返回 (ids, topk, truncated, mass, kept, total_pos)。

        mass 是各位置 top-k 覆盖率（截断前）的均值，分母含被丢弃的位置，
        因此保持保守口径；min_pos_mass 以下的单行直接置空（教师在此位置
        弃权），导入端按零行跳过，避免把平坦分布归一化成假尖峰。
        """
        ids = list(self.tokenizer.encode(text, add_special=True))
        truncated = len(ids) > self.max_len
        if truncated:
            ids = ids[:self.max_len]
        if len(ids) < 2:
            return ids, [], truncated, 0.0, 0, 0
        with torch.no_grad():
            logits = self.model(torch.tensor([ids], dtype=torch.long))
        probs = torch.softmax(logits[0].float() / self.temperature, dim=-1)
        k = min(self.k, probs.size(-1))
        top_p, top_i = torch.topk(probs, k, dim=-1)
        topk: List[List[List[Any]]] = []
        mass_sum = 0.0
        kept = 0
        total_pos = int(top_p.size(0))
        for pos in range(total_pos):
            row_p = top_p[pos]
            row_i = top_i[pos]
            row_mass = float(row_p.sum())
            mass_sum += row_mass
            if row_mass < self.min_pos_mass:
                topk.append([])
                continue
            kept += 1
            total = row_mass or 1.0
            topk.append([[int(row_i[j]), round(float(row_p[j]) / total, 6)]
                         for j in range(k)])
        mass = mass_sum / max(1, total_pos)
        return ids, topk, truncated, mass, kept, total_pos

    def export_items(self, items: Iterable[Dict[str, Any]],
                     limit: int = 5000) -> Dict[str, int]:
        stats = {"written": 0, "skipped_label": 0, "skipped_dup": 0,
                 "skipped_short": 0, "skipped_topic": 0, "skipped_lowmass": 0,
                 "skipped_nopos": 0, "positions_dropped": 0,
                 "mass_mean": 0.0, "mass_mean_rejected": 0.0}
        if not items:
            return stats
        os.makedirs(self.out_dir, exist_ok=True)
        seen = self._existing_fingerprints()
        topic_count: Dict[str, int] = {}
        mass_total = 0.0
        rejected_mass_total = 0.0
        rejected_count = 0
        records: List[Dict[str, Any]] = []
        for item in items:
            if stats["written"] >= limit:
                break
            label = str(item.get("label", "")).lower()
            if label not in self.allow_labels:
                stats["skipped_label"] += 1
                continue
            raw = str(item.get("text", "")).strip()
            if len(raw) < 4:
                stats["skipped_short"] += 1
                continue
            text = redact(raw)
            sha = _sha256_text(text)
            if sha in seen:
                stats["skipped_dup"] += 1
                continue
            topic = str(item.get("topic", "") or "未分类")
            if topic_count.get(topic, 0) >= self.max_per_topic:
                stats["skipped_topic"] += 1
                continue
            ids, topk, truncated, mass, kept, total_pos = self._soft_topk(text)
            if ids and not topk:
                stats["skipped_short"] += 1
                continue
            stats["positions_dropped"] += total_pos - kept
            if kept == 0:
                stats["skipped_nopos"] += 1
                rejected_mass_total += mass
                rejected_count += 1
                continue
            if mass < self.min_mass:
                stats["skipped_lowmass"] += 1
                rejected_mass_total += mass
                rejected_count += 1
                continue
            seen.add(sha)
            topic_count[topic] = topic_count.get(topic, 0) + 1
            mass_total += mass
            records.append({
                "v": PROTOCOL_VERSION,
                "from": self.peer_id,
                "ts": int(time.time()),
                "model": self.model_name,
                "gen": self.gen,
                "tokenizer_sha": self.tokenizer_sha,
                "text": text,
                "label": label,
                "topic": topic,
                "temp": self.temperature,
                "topk": topk,
                "mass": round(mass, 6),
                "pos_kept_ratio": round(kept / max(1, total_pos), 4),
                "truncated": truncated,
                "sha": sha,
            })
            stats["written"] += 1
        if records:
            path = os.path.join(
                self.out_dir,
                "{0}__{1}__{2:04d}.jsonl".format(
                    re.sub(r"[^\w.-]", "_", self.peer_id), int(time.time()), len(records)))
            self._atomic_write(path, records)
            stats["file"] = path
        if stats["written"]:
            stats["mass_mean"] = round(mass_total / stats["written"], 6)
        if rejected_count:
            stats["mass_mean_rejected"] = round(rejected_mass_total / rejected_count, 6)
        return stats

    def _existing_fingerprints(self) -> set:
        seen = set()
        if not os.path.isdir(self.out_dir):
            return seen
        for name in os.listdir(self.out_dir):
            if not name.endswith(".jsonl"):
                continue
            try:
                with open(os.path.join(self.out_dir, name), "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        rec = json.loads(line)
                        sha = rec.get("sha") or _sha256_text(str(rec.get("text", "")))
                        if sha:
                            seen.add(sha)
            except Exception:
                continue
        return seen

    @staticmethod
    def _atomic_write(path: str, records: List[Dict[str, Any]]) -> None:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            for rec in records:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)


def load_seed_model(ckpt_path: str, config_path: str,
                    device: str = "cpu") -> SeedTransformer:
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    payload = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    state = payload.get("model_state", payload) if isinstance(payload, dict) else payload
    model = SeedTransformer.from_config(cfg)
    model.load_state_dict(state, strict=True)
    model.eval()
    model.to(device)
    for p in model.parameters():
        p.requires_grad_(False)
    return model


def _read_items(path: str) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            items.append(json.loads(line))
    return items


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="ELR-SELLM 同伴互蒸导出端")
    p.add_argument("--input", required=True, help="待导出 JSONL：{text,label,topic}")
    p.add_argument("--out", default="exchange/peer", help="交换箱目录")
    p.add_argument("--workdir", default="seeds", help="种子工作目录")
    p.add_argument("--model", default=None, help="检查点（默认 <workdir>/seed_base_v1.pt）")
    p.add_argument("--config", default=None, help="模型配置（默认 <workdir>/seed_config.json）")
    p.add_argument("--tokenizer", default=None, help="分词器（默认 <workdir>/seed_tokenizer.json）")
    p.add_argument("--k", type=int, default=8)
    p.add_argument("--temp", type=float, default=2.0)
    p.add_argument("--max-len", type=int, default=512)
    p.add_argument("--gen", type=int, default=None, help="本机代数（用于阻断回声）")
    p.add_argument("--peer-id", default=None)
    p.add_argument("--limit", type=int, default=5000)
    p.add_argument("--min-mass", type=float, default=0.5,
                   help="top-k 平均覆盖率下限，低于则跳过（防模型未成型时的假自信）")
    p.add_argument("--min-pos-mass", type=float, default=0.1,
                   help="单个位置的 top-k 覆盖率下限，低于则该位置弃权（写零行）")
    p.add_argument("--enable", action="store_true",
                   help="显式开启导出（默认关闭，也可设 ELR_PEER_EXPORT=on）")
    args = p.parse_args(argv)

    if not args.enable and os.environ.get("ELR_PEER_EXPORT", "").lower() != "on":
        print(json.dumps({"ok": False, "reason": "export_disabled",
                          "hint": "需 --enable 或 ELR_PEER_EXPORT=on"}, ensure_ascii=False))
        return 3

    model_path = args.model or os.path.join(args.workdir, "seed_base_v1.pt")
    config_path = args.config or os.path.join(args.workdir, "seed_config.json")
    tok_path = args.tokenizer or os.path.join(args.workdir, "seed_tokenizer.json")
    for path, reason in ((model_path, "ckpt_missing"), (config_path, "config_missing"),
                         (tok_path, "tokenizer_missing")):
        if not os.path.exists(path):
            print(json.dumps({"ok": False, "reason": reason, "path": path},
                             ensure_ascii=False))
            return 2

    tok, note = SeedTokenizer.load(tok_path)
    if tok is None:
        print(json.dumps({"ok": False, "reason": "tokenizer_load_failed", "note": note},
                         ensure_ascii=False))
        return 2
    model = load_seed_model(model_path, config_path)
    exporter = PeerExporter(
        tokenizer=tok, model=model, out_dir=args.out, k=args.k,
        temperature=args.temp, max_len=args.max_len, gen=args.gen,
        peer_id=args.peer_id, tokenizer_path=tok_path,
        model_name=os.path.basename(model_path),
        min_mass=args.min_mass, min_pos_mass=args.min_pos_mass)
    stats = exporter.export_items(_read_items(args.input), limit=args.limit)
    stats["ok"] = True
    print(json.dumps(stats, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
