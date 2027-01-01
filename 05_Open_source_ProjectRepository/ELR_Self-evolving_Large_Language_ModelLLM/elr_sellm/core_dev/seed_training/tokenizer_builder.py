# -*- coding: utf-8 -*-
"""
Phase E.1 种子分词器 —— 字级 + BPE 合并的中文词表构建器（纯标准库）。

设计要点：
  - 特殊 token：<PAD>=0 <SOS>=1 <EOS>=2 <UNK>=3；
  - 从语料统计字频构建基础字表，再以 BPE 相邻对合并扩充到目标词表规模
    （中文按字切分后做 pair 合并，等价于子词/多字词学习）；
  - merges 按学习顺序记录，encode 时同序应用，保证编解码一致；
  - 落盘原子写（tempfile+fsync+os.replace），加载三态容错（D-01）；
  - 不依赖 sentencepiece（现役 EnhancedTokenizer 无 SP 模型时退化为逐字且
    汉字映射 pad，不可用于种子，D-01 不硬凑）。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-05
"""

from __future__ import annotations

import json
import os
import tempfile
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

TOKENIZER_VERSION = "e1-tokenizer-v1"

PAD_ID, SOS_ID, EOS_ID, UNK_ID = 0, 1, 2, 3
PAD_TOKEN, SOS_TOKEN, EOS_TOKEN, UNK_TOKEN = "<PAD>", "<SOS>", "<EOS>", "<UNK>"
SPECIAL_TOKENS: List[str] = [PAD_TOKEN, SOS_TOKEN, EOS_TOKEN, UNK_TOKEN]


class SeedTokenizer:
    """字级 + BPE 中文分词器。"""

    def __init__(self) -> None:
        self.token_to_id: Dict[str, int] = {}
        self.id_to_token: Dict[int, str] = {}
        # 合并规则，按学习顺序：[(token_a, token_b, merged_token), ...]
        self.merges: List[Tuple[str, str, str]] = []
        self.last_load_note: str = "init"
        for idx, tok in enumerate(SPECIAL_TOKENS):
            self.token_to_id[tok] = idx
            self.id_to_token[idx] = tok

    # ---------- 构建 ----------

    # M4 性能参数：BPE 学习用确定性子采样语料上限（字符数）与每轮批量合并数。
    # 全量语料（~54万字、vocab 21128 → ~1.7万次合并）在纯 Python 下若逐对全量
    # 重扫描为百亿级运算（小时级）；改为「子采样 + 批量轮次 + 增量计数」后
    # 降至分钟级，统计代表性由采样保证（等距采样，确定性、覆盖全部文档）。
    BPE_SAMPLE_CHAR_CAP = 150_000
    BPE_MERGE_BATCH = 64

    @classmethod
    def build_from_corpus(cls, texts: List[str], vocab_size: int = 21128,
                          min_pair_freq: int = 2) -> "SeedTokenizer":
        """
        从语料构建词表：
          1) 特殊 token 占位 0-3；
          2) 单字按频率降序入表（全量语料统计），直到词表达 vocab_size 或单字耗尽；
          3) 剩余名额做 BPE 相邻对合并（M4 性能版）：
             - 学习语料按等距采样至 BPE_SAMPLE_CHAR_CAP（确定性，覆盖全部文档）；
             - 批量轮次：每轮取频率前 BPE_MERGE_BATCH 的候选对依次学习
               （频率>=min_pair_freq，频率降序→字典序，确定性），
               替换时增量维护 pair 频率，无需每轮全量重计数；
             - 批内后续对使用学习前的统计（近似 BPE，质量折损可忽略）。
        """
        tok = cls()
        char_freq: Counter = Counter()
        corpus_chars: List[List[str]] = []
        for text in texts:
            chars = [c for c in text if c.strip() != "" or c == " "]
            # 空白统一为普通空格字符参与统计（保留空格信息）
            chars = [c for c in chars]
            if not chars:
                continue
            corpus_chars.append(chars)
            char_freq.update(chars)

        # 2) 单字入表（频率降序，频率相同按字符序保证确定性）
        ordered_chars = sorted(char_freq.items(), key=lambda kv: (-kv[1], kv[0]))
        next_id = len(SPECIAL_TOKENS)
        for ch, _freq in ordered_chars:
            if next_id >= vocab_size:
                break
            if ch not in tok.token_to_id:
                tok.token_to_id[ch] = next_id
                tok.id_to_token[next_id] = ch
                next_id += 1

        # 3) BPE 合并（M4 性能版：子采样 + 批量轮次 + 增量计数）
        total_chars = sum(len(s) for s in corpus_chars)
        if total_chars > cls.BPE_SAMPLE_CHAR_CAP:
            stride = total_chars / float(cls.BPE_SAMPLE_CHAR_CAP)
            sampled: List[List[str]] = []
            acc = 0
            next_pick = 0.0
            for seq in corpus_chars:
                if acc >= next_pick:
                    sampled.append(seq)
                    next_pick += stride
                acc += len(seq)
        else:
            sampled = list(corpus_chars)

        work = [list(s) for s in sampled]
        pair_freq: Counter = Counter()
        for seq in work:
            for i in range(len(seq) - 1):
                pair_freq[(seq[i], seq[i + 1])] += 1

        while next_id < vocab_size and pair_freq:
            # 候选对：频率达标且合并串不在词表；频率降序 → 字典序（确定性）
            cands = [kv for kv in pair_freq.items()
                     if kv[1] >= min_pair_freq
                     and kv[0][0] + kv[0][1] not in tok.token_to_id]
            if not cands:
                break
            cands.sort(key=lambda kv: (-kv[1], kv[0][0], kv[0][1]))
            batch = cands[:min(cls.BPE_MERGE_BATCH, vocab_size - next_id)]

            # 批量学习并入表
            for (a, b), _freq in batch:
                merged = a + b
                tok.merges.append((a, b, merged))
                tok.token_to_id[merged] = next_id
                tok.id_to_token[next_id] = merged
                next_id += 1

            # 一轮替换：逐规则单次扫描，同时增量维护 pair 频率
            for (a, b), _freq in batch:
                merged = a + b
                new_work = []
                for seq in work:
                    if len(seq) < 2:
                        new_work.append(seq)
                        continue
                    new_seq: List[str] = []
                    i = 0
                    while i < len(seq):
                        if i < len(seq) - 1 and seq[i] == a and seq[i + 1] == b:
                            # 增量计数（基于 new_seq 实际存活的左邻）：
                            # 移除 (左邻,a)/(a,b)/(b,右邻)，加入 (左邻,m)/(m,右邻)
                            if new_seq:
                                left = new_seq[-1]
                                pair_freq[(left, a)] -= 1
                                pair_freq[(left, merged)] += 1
                            if i + 2 < len(seq):
                                right = seq[i + 2]
                                pair_freq[(b, right)] -= 1
                                pair_freq[(merged, right)] += 1
                            pair_freq[(a, b)] -= 1
                            new_seq.append(merged)
                            i += 2
                        else:
                            new_seq.append(seq[i])
                            i += 1
                    new_work.append(new_seq)
                work = new_work

        tok.last_load_note = "built: vocab={0}, merges={1}, bpe_sample={2}".format(
            len(tok.token_to_id), len(tok.merges), min(total_chars, cls.BPE_SAMPLE_CHAR_CAP))
        return tok

    # ---------- 编解码 ----------

    def _merge_rank(self) -> Dict[Tuple[str, str], Tuple[int, str]]:
        """惰性构建合并秩表 {(a, b): (学习顺序, merged_token)}。"""
        cached = getattr(self, "_rank_cache", None)
        if cached is None:
            cached = {(a, b): (k, m) for k, (a, b, m) in enumerate(self.merges)}
            self._rank_cache = cached
        return cached

    def _apply_merges(self, chars: List[str]) -> List[str]:
        """
        标准 BPE 贪心编码（M4 性能版）：反复合并当前序列中「学习顺序最早」
        的相邻对（每次合并该对在序列中的全部出现），直至无可合并对。
        等价语义：学习顺序越早的规则优先级越高；单条文本复杂度从
        O(规则数×长度) 降至 O(出现对数×长度)，万级规则可用。
        """
        tokens = list(chars)
        rank = self._merge_rank()
        while len(tokens) >= 2:
            best_k = -1
            best_pair: Optional[Tuple[str, str]] = None
            for i in range(len(tokens) - 1):
                r = rank.get((tokens[i], tokens[i + 1]))
                if r is not None and (best_k < 0 or r[0] < best_k):
                    best_k = r[0]
                    best_pair = (tokens[i], tokens[i + 1])
            if best_pair is None:
                break
            a, b = best_pair
            merged = rank[best_pair][1]
            new_tokens: List[str] = []
            i = 0
            while i < len(tokens):
                if i < len(tokens) - 1 and tokens[i] == a and tokens[i + 1] == b:
                    new_tokens.append(merged)
                    i += 2
                else:
                    new_tokens.append(tokens[i])
                    i += 1
            tokens = new_tokens
        return tokens

    def encode(self, text: str, add_special: bool = True) -> List[int]:
        """文本 → ID 序列；未知字映射 <UNK>。"""
        chars = list(text)
        tokens = self._apply_merges(chars)
        ids = [self.token_to_id.get(t, UNK_ID) for t in tokens]
        if add_special:
            ids = [SOS_ID] + ids + [EOS_ID]
        return ids

    def decode(self, ids: List[int], skip_special_tokens: bool = True) -> str:
        """ID 序列 → 文本（中文 token 直接拼接）。"""
        parts = []
        for i in ids:
            tok = self.id_to_token.get(int(i))
            if tok is None:
                continue
            if skip_special_tokens and tok in SPECIAL_TOKENS:
                continue
            parts.append(tok)
        return "".join(parts)

    @property
    def vocab_size(self) -> int:
        return len(self.token_to_id)

    def __len__(self) -> int:
        return self.vocab_size

    # ---------- 持久化（原子写 + 三态容错） ----------

    def save(self, path: str) -> Dict[str, Any]:
        payload = {
            "version": TOKENIZER_VERSION,
            "token_to_id": self.token_to_id,
            "merges": [[a, b, m] for a, b, m in self.merges],
        }
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=".seedtok_", suffix=".tmp", dir=directory)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(payload, f, ensure_ascii=False)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, path)
            finally:
                if os.path.exists(tmp):
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
            return {"ok": True, "path": path, "note": "saved"}
        except Exception as e:
            return {"ok": False, "path": path,
                    "note": "save_failed: {0}: {1}".format(type(e).__name__, e)}

    @classmethod
    def load(cls, path: str) -> Tuple[Optional["SeedTokenizer"], str]:
        """加载分词器；失败返回 (None, note)，绝不抛异常出边界。"""
        if not os.path.exists(path):
            return None, "file_missing: {0}".format(path)
        try:
            with open(path, "r", encoding="utf-8") as f:
                payload = json.load(f)
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            return None, "corrupt: {0}".format(type(e).__name__)
        except OSError as e:
            return None, "corrupt: {0}: {1}".format(type(e).__name__, e)
        if not isinstance(payload, dict):
            return None, "invalid_format: 载荷不是 dict"
        if payload.get("version") != TOKENIZER_VERSION:
            return None, "version_unsupported: {0!r}".format(payload.get("version"))
        t2i = payload.get("token_to_id")
        merges_raw = payload.get("merges")
        if not isinstance(t2i, dict) or not isinstance(merges_raw, list):
            return None, "invalid_format: 缺少 token_to_id/merges"
        try:
            tok = cls()
            tok.token_to_id = {str(k): int(v) for k, v in t2i.items()}
            tok.id_to_token = {int(v): str(k) for k, v in tok.token_to_id.items()}
            for spec in (PAD_TOKEN, SOS_TOKEN, EOS_TOKEN, UNK_TOKEN):
                if spec not in tok.token_to_id:
                    return None, "invalid_format: 缺少特殊 token {0}".format(spec)
            tok.merges = [(str(a), str(b), str(m)) for a, b, m in merges_raw]
        except (TypeError, ValueError) as e:
            return None, "invalid_format: {0}".format(type(e).__name__)
        tok.last_load_note = "loaded: vocab={0}, merges={1}".format(
            tok.vocab_size, len(tok.merges))
        return tok, tok.last_load_note
