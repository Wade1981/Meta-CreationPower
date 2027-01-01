# -*- coding: utf-8 -*-
"""
Phase E.1 育种数据管线 —— 语料读取、规则转例句、批量编码、教师软标签。

设计要点：
  - read_corpus：纯文本语料（每行一条样本）；
  - rules_to_examples：D.1 RuleGraph/Rule 或规则 dict 列表 → 模板化中文例句，
    让种子先天带启蒙规则基因（鸭子类型：getattr/dict 双通道，不依赖规则类）；
  - TokenDataset/collate：SeedTokenizer 编码（SOS/EOS）、右填充、attention_mask、
    标签 pad 位 -100；
  - 教师软标签：SoftTargetProvider 协议 = soft_targets(batch) -> (B,T,V) 学生词表
    概率张量或 None；HuggingFaceTeacherProvider 懒加载 Qwen2-0.5B，跨分词器
    按 surface 字符串偏移对齐教师/学生位置，top-k 概率散射到学生词表；
    教师不可用/加载失败 → available=False + 显式 note，训练自动降级纯 CE（D-01）；
  - 教师前向结果按样本文本 sha256 内存缓存（断点续训/多轮不重复推理）。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-05
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections import OrderedDict
from typing import Any, Callable, Dict, List, Optional, Sequence

import torch

# ------------------------------------------------------------
# 语料读取
# ------------------------------------------------------------

def read_corpus(path: str) -> List[str]:
    """读取纯文本语料：每行一条，去空白，空行跳过。"""
    texts: List[str] = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                texts.append(line)
    return texts


def corpus_stats(texts: Sequence[str]) -> Dict[str, Any]:
    """语料分域统计：总量/去重后/重复数/长度分布/中日韩占比。

    训练前先看清语料构成，避免英文短句污染中文生成（W1-3）。
    """
    total = len(texts)
    seen = set()
    uniq: List[str] = []
    for t in texts:
        if t not in seen:
            seen.add(t)
            uniq.append(t)
    lengths = sorted(len(t) for t in uniq) or [0]
    cjk = sum(1 for t in uniq if cjk_ratio(t) >= 0.3)
    return {
        "total": total,
        "unique": len(uniq),
        "duplicates": total - len(uniq),
        "avg_len": round(sum(lengths) / max(len(lengths), 1), 2),
        "p50_len": lengths[len(lengths) // 2],
        "p95_len": lengths[min(int(len(lengths) * 0.95), len(lengths) - 1)],
        "cjk_lines": cjk,
        "cjk_ratio": round(cjk / max(len(uniq), 1), 4),
    }


def cjk_ratio(text: str) -> float:
    """中日韩字符占比（用于中文语料分域判定）。"""
    if not text:
        return 0.0
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    return cjk / len(text)


def _rule_field(rule: Any, key: str) -> Any:
    """鸭子类型读取规则字段：dict 用 get，对象用 getattr。"""
    if isinstance(rule, dict):
        return rule.get(key)
    return getattr(rule, key, None)


# ------------------------------------------------------------
# 规则 → 训练例句
# ------------------------------------------------------------

_RULE_TEMPLATES = [
    "规则「{name}」：{formal}",
    "规律提炼：{inputs}会导致{outputs}，即{formal}",
    "请记住这条规则：{name}。{formal}",
]


def rules_to_examples(rules: Any, max_examples: Optional[int] = None) -> List[str]:
    """
    把规则（RuleGraph 或 list[Rule|dict]）转成训练例句。
    规则对象需含 name/formal_expression（inputs/outputs 可选）。
    无 formal_expression 的规则跳过（D-01：不编造规则内容）。
    """
    # RuleGraph：取 .rules dict 的 values
    rules_map = getattr(rules, "rules", None)
    if isinstance(rules_map, dict):
        rule_list = list(rules_map.values())
    elif isinstance(rules, (list, tuple)):
        rule_list = list(rules)
    else:
        return []

    examples: List[str] = []
    seen = set()
    for idx, rule in enumerate(rule_list):
        formal = _rule_field(rule, "formal_expression")
        if not formal:
            continue
        name = _rule_field(rule, "name") or "规则{0}".format(idx)
        inputs = _rule_field(rule, "inputs") or []
        outputs = _rule_field(rule, "outputs") or []
        inputs_s = "、".join(str(i) for i in inputs) if inputs else "前提条件"
        outputs_s = "、".join(str(o) for o in outputs) if outputs else "相应结果"
        for tpl in _RULE_TEMPLATES:
            text = tpl.format(name=name, formal=formal,
                              inputs=inputs_s, outputs=outputs_s)
            if text not in seen:
                seen.add(text)
                examples.append(text)
        if max_examples is not None and len(examples) >= max_examples:
            break
    return examples[:max_examples] if max_examples is not None else examples


# ------------------------------------------------------------
# 数据集与批处理
# ------------------------------------------------------------

class TokenDataset(torch.utils.data.Dataset):
    """文本 → id 序列数据集（右填充由 collate 完成）。"""

    def __init__(self, tokenizer: Any, texts: Sequence[str],
                 max_seq_len: int = 512) -> None:
        self.tokenizer = tokenizer
        self.max_seq_len = max_seq_len
        self.texts = list(texts)
        self.samples: List[Dict[str, Any]] = []
        for text in self.texts:
            ids = tokenizer.encode(text, add_special=True)
            ids = ids[:max_seq_len]
            self.samples.append({"ids": ids, "text": text})

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, idx: int) -> Dict[str, Any]:
        return self.samples[idx]


def collate_batch(batch: Sequence[Dict[str, Any]], pad_id: int = 0) -> Dict[str, Any]:
    """右填充成批：input_ids/attention_mask/labels（pad 位 label=-100）。"""
    max_len = max(len(item["ids"]) for item in batch)
    input_ids, attention_mask, labels, texts = [], [], [], []
    for item in batch:
        ids = list(item["ids"])
        pad_n = max_len - len(ids)
        input_ids.append(ids + [pad_id] * pad_n)
        attention_mask.append([1] * len(ids) + [0] * pad_n)
        labels.append(ids[1:] + [-100] + [-100] * pad_n)  # next-token 对齐
        texts.append(item["text"])
    return {
        "input_ids": torch.tensor(input_ids, dtype=torch.long),
        "attention_mask": torch.tensor(attention_mask, dtype=torch.long),
        "labels": torch.tensor(labels, dtype=torch.long),
        "texts": texts,
    }


def iterate_batches(dataset: TokenDataset, batch_size: int,
                    shuffle: bool = True, pad_id: int = 0,
                    generator: Optional[torch.Generator] = None):
    """无限批迭代器（按 epoch 重洗），产出 collate 后的 batch dict。"""
    import random
    while True:
        indices = list(range(len(dataset)))
        if shuffle:
            random.shuffle(indices)
        for start in range(0, len(indices), batch_size):
            chunk = [dataset[i] for i in indices[start:start + batch_size]]
            yield collate_batch(chunk, pad_id=pad_id)


# ------------------------------------------------------------
# 教师软标签
# ------------------------------------------------------------

def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _normalize_surface(s: str) -> str:
    """归一化 token surface：去 SentencePiece 空格标记（▁/Ġ）与空白。"""
    s = s.replace("▁", "").replace("Ġ", "").replace("Ċ", "")
    s = re.sub(r"\s+", "", s)
    return s


def align_positions(student_pieces: Sequence[str],
                    teacher_pieces: Sequence[str]) -> List[int]:
    """
    按 surface 字符累计偏移对齐：teacher 位置 → student 位置。
    两边归一化后拼接应近似同一文本；教师 piece 的起始偏移落在哪个
    学生 piece 区间内，就映射到该学生位置。长度不一致也能尽力对齐。
    """
    s_starts: List[int] = []
    cursor = 0
    for p in student_pieces:
        s_starts.append(cursor)
        cursor += len(_normalize_surface(p))
    s_total = max(cursor, 1)

    mapping: List[int] = []
    t_cursor = 0.0
    for i, p in enumerate(teacher_pieces):
        plen = max(len(_normalize_surface(p)), 1)
        target = int(t_cursor)
        # 找包含该偏移的学生 piece（最后一个起点 <= target）
        si = 0
        for j, start in enumerate(s_starts):
            if start <= target:
                si = j
            else:
                break
        mapping.append(min(si, len(student_pieces) - 1))
        t_cursor += plen
    return mapping


class HuggingFaceTeacherProvider:
    """
    Qwen2-0.5B 教师软标签提供者（懒加载，失败降级）。

    跨分词器蒸馏：教师 logits → 温度 softmax → top-k → 每个教师 token 的
    surface 字符串经学生分词器编码 → 概率质量散射到学生词表；位置按 surface
    偏移对齐（中文 BBPE 近字级，对齐可靠）。
    """

    def __init__(self, student_tokenizer: Any, vocab_size: int,
                 model_name: str = "Qwen/Qwen2-0.5B-Instruct",
                 temperature: float = 4.0, top_k: int = 64,
                 device: Optional[str] = None,
                 cache_cap: int = 256,
                 allow_download: bool = False,
                 loader: Optional[Callable[[], Any]] = None) -> None:
        self.student_tokenizer = student_tokenizer
        self.vocab_size = vocab_size
        self.model_name = model_name
        self.temperature = temperature
        self.top_k = top_k
        self.allow_download = bool(allow_download)
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        # 软标签内存缓存上限（LRU）：全量语料数千唯一样本 × (T,V) fp32 张量
        # 不设上限会耗尽内存（M4 实测 5936 样本 × ~5MB ≈ 30GB），必须封顶。
        self.cache_cap = max(int(cache_cap), 1)
        self._loader = loader  # 可注入的加载函数（测试用）
        self.model = None
        self.hf_tokenizer = None
        self.available = False
        self.note = "not_loaded"
        self._cache: "OrderedDict[str, torch.Tensor]" = OrderedDict()
        self.calls = 0
        self.cache_hits = 0

    def preflight(self) -> Dict[str, Any]:
        """
        教师可用性预检（不加载权重、不联网下载）。

        仅检查依赖是否可导入、模型路径能否本地解析，避免训练全程静默降级
        纯 CE（D-01 缺失可见）。返回 {available, reason, hint}。
        """
        info: Dict[str, Any] = {"available": False, "reason": "not_checked",
                                "hint": "", "model_name": self.model_name}
        try:
            import transformers  # noqa: F401
        except Exception as e:
            info["reason"] = "transformers_missing"
            info["hint"] = ("transformers 未安装（{0}）；"
                            "pip install transformers>=4.30.0 后方可启用蒸馏，"
                            "否则只能纯 CE 训练").format(type(e).__name__)
            return info
        if os.path.isdir(self.model_name):
            info.update({"available": True, "reason": "local_dir"})
            return info
        try:
            from transformers import AutoTokenizer
            AutoTokenizer.from_pretrained(self.model_name, local_files_only=True)
            info.update({"available": True, "reason": "hf_cache"})
            return info
        except Exception:
            info["reason"] = "model_not_cached"
            info["hint"] = ("教师模型未在本地缓存：可联网拉取或 --teacher-model 指向本地目录；"
                            "否则本轮为纯 CE 训练，质量由 PPL 门把关")
            return info

    def _ensure_model(self) -> bool:
        if self.available:
            return True
        if self.model is not None:
            return True
        try:
            if self._loader is not None:
                self.model, self.hf_tokenizer = self._loader()
            else:
                from transformers import AutoModelForCausalLM, AutoTokenizer
                # 默认禁止隐式联网下载：避免 huggingface.co 超时重试把训练卡死
                kwargs = {} if self.allow_download else {"local_files_only": True}
                self.hf_tokenizer = AutoTokenizer.from_pretrained(
                    self.model_name, **kwargs)
                self.model = AutoModelForCausalLM.from_pretrained(
                    self.model_name, **kwargs)
                self.model.eval()
                self.model.to(self.device)
            self.available = True
            self.note = "teacher_loaded:{0}".format(self.model_name)
        except Exception as e:
            self.available = False
            self.model = None
            self.hf_tokenizer = None
            self.note = "teacher_unavailable: {0}: {1}".format(
                type(e).__name__, str(e)[:120])
        return self.available

    # ----- 单样本散射（学生词表分布） -----

    def _scatter_sample(self, text: str, t_len: int) -> Optional[torch.Tensor]:
        """对一条文本跑教师前向，返回 (t_len, V_student) 概率（温度 softmax）。"""
        import torch.nn.functional as F
        enc = self.hf_tokenizer(text, return_tensors="pt")
        input_ids = enc["input_ids"].to(self.device)
        with torch.no_grad():
            logits = self.model(input_ids).logits  # (1, Tt, Vt)
        probs_t = F.softmax(logits[0] / self.temperature, dim=-1).cpu()

        t_tokens = [self.hf_tokenizer.convert_ids_to_tokens(int(i))
                    for i in input_ids[0].cpu().tolist()]
        s_tokens = [self.student_tokenizer.id_to_token.get(i, "")
                    for i in self.student_tokenizer.encode(text, add_special=True)]
        t_pieces = [t for t in t_tokens]
        s_pieces = s_tokens
        mapping = align_positions(s_pieces, t_pieces)

        V = self.vocab_size
        out = torch.zeros(t_len, V)
        topk = min(self.top_k, probs_t.size(-1))
        top_vals, top_ids = probs_t.topk(topk, dim=-1)
        for t_pos in range(min(probs_t.size(0), t_len)):
            s_pos = mapping[min(t_pos, len(mapping) - 1)]
            row = torch.zeros(V)
            mass = 0.0
            for k in range(topk):
                tid = int(top_ids[t_pos, k])
                val = float(top_vals[t_pos, k])
                if val <= 0:
                    continue
                surface = _normalize_surface(
                    self.hf_tokenizer.convert_ids_to_tokens(tid))
                if not surface:
                    continue
                sids = self.student_tokenizer.encode(surface, add_special=False)
                sids = [i for i in sids if i < V]
                if not sids:
                    continue
                share = val / len(sids)
                for sid in sids:
                    row[sid] += share
                    mass += share
            if mass > 0:
                row /= mass  # 重归一化（丢弃无法映射的质量）
            out[s_pos] += row
        # 未被任何教师位置覆盖的学生位置保持零（训练端跳过 KL）
        return out

    def soft_targets(self, batch: Dict[str, Any]) -> Optional[torch.Tensor]:
        """返回 (B, T, V) 软目标；不可用/失败返回 None。"""
        if not self._ensure_model():
            return None
        B, T = batch["input_ids"].shape
        V = self.vocab_size
        out = torch.zeros(B, T, V)
        try:
            for b, text in enumerate(batch["texts"]):
                key = _sha256_text(text)
                if key in self._cache:
                    self._cache.move_to_end(key)
                    soft = self._cache[key]
                    self.cache_hits += 1
                else:
                    self.calls += 1
                    soft = self._scatter_sample(text, T)
                    if soft is None:
                        return None
                    self._cache[key] = soft
                    if len(self._cache) > self.cache_cap:
                        self._cache.popitem(last=False)  # LRU 淘汰最旧
                n = min(soft.size(0), T)
                out[b, :n] = soft[:n]
        except Exception as e:
            self.note = "teacher_forward_failed: {0}: {1}".format(
                type(e).__name__, str(e)[:120])
            return None
        return out


class SeedTeacherProvider:
    """种子教师：以 Hub 下发或上一代冻结种子为老师（ELR 代际棘轮）。

    与 HF 教师同协议（preflight / soft_targets / note）。同分词器同词表，
    logits 位置天然对齐，无需跨词表散射；教师冻结（eval + no_grad）。

    若教师与当前训练目标为同一文件，KL 恒为 0（自洽无增益），preflight 拒绝。
    """

    def __init__(self, student_tokenizer: Any, vocab_size: int,
                 ckpt_path: str, config_path: Optional[str] = None,
                 temperature: float = 2.0, device: Optional[str] = None,
                 student_target: Optional[str] = None) -> None:
        self.student_tokenizer = student_tokenizer
        self.vocab_size = int(vocab_size)
        self.ckpt_path = ckpt_path
        self.config_path = config_path or os.path.join(
            os.path.dirname(os.path.abspath(ckpt_path)), "seed_config.json")
        self.temperature = float(temperature)
        self.device = device or "cpu"
        self.model_name = ckpt_path
        self.student_target = student_target
        self.model = None
        self.note = "not_loaded"

    def preflight(self) -> Dict[str, Any]:
        info: Dict[str, Any] = {"available": False, "reason": "not_checked",
                                "hint": "", "model_name": self.ckpt_path,
                                "kind": "seed"}
        if not os.path.exists(self.ckpt_path):
            info["reason"] = "ckpt_missing"
            info["hint"] = ("种子教师需一个冻结检查点：由 Hub 下发或上一代训练产出，"
                            "用 --self-teacher-ckpt 指定")
            return info
        if self.student_target and os.path.abspath(self.ckpt_path) == \
                os.path.abspath(self.student_target):
            info["reason"] = "same_as_student"
            info["hint"] = "教师与当前训练目标同一文件，KL 恒为 0；请改用上一代检查点"
            return info
        if not os.path.exists(self.config_path):
            info["reason"] = "config_missing"
            info["hint"] = "缺少 seed_config.json，无法重建同形教师"
            return info
        info.update({"available": True, "reason": "frozen_ckpt"})
        return info

    def _ensure_model(self) -> bool:
        if self.model is not None:
            return True
        try:
            from elr_sellm.core_dev.seed_training.seed_model import SeedTransformer
            with open(self.config_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            payload = torch.load(self.ckpt_path, map_location="cpu",
                                 weights_only=False)
            state = payload.get("model_state", payload) if isinstance(
                payload, dict) else payload
            model = SeedTransformer.from_config(cfg)
            model.load_state_dict(state, strict=True)
            model.eval()
            model.to(self.device)
            for p in model.parameters():
                p.requires_grad_(False)
            self.model = model
            self.note = "seed_teacher_loaded:{0}".format(
                os.path.basename(self.ckpt_path))
        except Exception as e:
            self.model = None
            self.note = "seed_teacher_unavailable: {0}: {1}".format(
                type(e).__name__, str(e)[:120])
        return self.model is not None

    def soft_targets(self, batch: Dict[str, Any]) -> Optional[torch.Tensor]:
        if not self._ensure_model():
            return None
        import torch.nn.functional as F
        try:
            with torch.no_grad():
                logits = self.model(batch["input_ids"].to(self.device))
            if int(logits.size(-1)) != self.vocab_size:
                self.note = "seed_teacher_vocab_mismatch: {0}!={1}".format(
                    logits.size(-1), self.vocab_size)
                return None
            return F.softmax(logits / self.temperature, dim=-1).cpu()
        except Exception as e:
            self.note = "seed_teacher_forward_failed: {0}: {1}".format(
                type(e).__name__, str(e)[:120])
            return None


class PeerTeacherProvider:
    """同伴教师：与其他 ELR-SELLM 硅基伙伴对话互蒸，读取交换箱软标签。

    交换箱 JSONL（一行一条）：
        {"text": "原句", "topk": [[token_id, prob], ...], "from": "edge-xxx"}
    topk 按位置对齐（第 i 项=第 i 个位置对下一 token 的分布）。同伴与本机
    同属 ELR 分词器体系，token id 直接可用；未命中的样本留零行，训练端按
    soft.sum(-1) > 0 自动跳过（distill_trainer._losses）。
    """

    def __init__(self, student_tokenizer: Any, vocab_size: int,
                 inbox: str, temperature: float = 1.0,
                 device: Optional[str] = None) -> None:
        self.student_tokenizer = student_tokenizer
        self.vocab_size = int(vocab_size)
        self.inbox = inbox
        self.temperature = float(temperature)
        self.device = device or "cpu"
        self.model_name = inbox
        self.note = "not_loaded"
        self.records: Dict[str, List[List[List[float]]]] = {}

    def preflight(self) -> Dict[str, Any]:
        info: Dict[str, Any] = {"available": False, "reason": "not_checked",
                                "hint": "", "model_name": self.inbox,
                                "kind": "peer"}
        if not os.path.isdir(self.inbox):
            info["reason"] = "inbox_missing"
            info["hint"] = ("同伴互蒸需交换箱目录（--peer-inbox），"
                            "内含其他 ELR-SELLM 导出的 *.jsonl 软标签记录")
            return info
        files = [p for p in os.listdir(self.inbox) if p.endswith(".jsonl")]
        if not files:
            info["reason"] = "inbox_empty"
            info["hint"] = "交换箱无 *.jsonl 记录，等待同伴导出后重试"
            return info
        info.update({"available": True, "reason": "exchange_found",
                     "files": len(files)})
        return info

    def _ensure_loaded(self) -> bool:
        if self.records:
            return True
        try:
            for name in sorted(os.listdir(self.inbox)):
                if not name.endswith(".jsonl"):
                    continue
                path = os.path.join(self.inbox, name)
                with open(path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        rec = json.loads(line)
                        text = rec.get("text", "")
                        topk = rec.get("topk") or []
                        if text and topk:
                            self.records[_sha256_text(text)] = topk
            self.note = "peer_loaded:{0}".format(len(self.records))
        except Exception as e:
            self.note = "peer_load_failed: {0}: {1}".format(
                type(e).__name__, str(e)[:120])
            self.records = {}
        return bool(self.records)

    def soft_targets(self, batch: Dict[str, Any]) -> Optional[torch.Tensor]:
        if not self._ensure_loaded():
            return None
        B, T = batch["input_ids"].shape
        V = self.vocab_size
        out = torch.zeros(B, T, V)
        hit = 0
        try:
            for b, text in enumerate(batch["texts"]):
                topk = self.records.get(_sha256_text(text))
                if not topk:
                    continue
                hit += 1
                for pos in range(min(len(topk), T)):
                    row = out[b, pos]
                    for tid, prob in topk[pos]:
                        tid = int(tid)
                        if 0 <= tid < V:
                            row[tid] += float(prob)
                    s = float(row.sum())
                    if s > 0:
                        row /= s
            if hit == 0:
                self.note = "peer_no_record_in_batch"
                return None
            self.note = "peer_hit:{0}/{1}".format(hit, B)
            return out
        except Exception as e:
            self.note = "peer_forward_failed: {0}: {1}".format(
                type(e).__name__, str(e)[:120])
            return None


class FakeSoftProvider:
    """测试用教师：直接在学生词表上产出尖峰软目标（标签平滑式）。"""

    def __init__(self, vocab_size: int, peak: float = 0.9) -> None:
        self.vocab_size = vocab_size
        self.peak = peak
        self.calls = 0
        self.note = "fake_teacher"

    def soft_targets(self, batch: Dict[str, Any]) -> torch.Tensor:
        self.calls += 1
        B, T = batch["input_ids"].shape
        labels = batch["labels"]
        probs = torch.full((B, T, self.vocab_size),
                           (1.0 - self.peak) / max(self.vocab_size - 1, 1))
        valid = labels >= 0
        idx = labels.clamp(min=0).unsqueeze(-1)
        probs = probs.scatter(-1, idx, torch.where(
            valid.unsqueeze(-1), torch.tensor(self.peak),
            torch.tensor((1.0 - self.peak) / max(self.vocab_size - 1, 1))))
        # pad 位置零（训练端按 mask 跳过）
        probs = probs * valid.unsqueeze(-1).float()
        return probs
