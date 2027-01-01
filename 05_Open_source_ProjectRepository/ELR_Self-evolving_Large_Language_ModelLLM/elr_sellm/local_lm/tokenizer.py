"""字级词表：中文按字符切分，无需额外分词依赖，词表可保存与增量扩充。"""

from __future__ import annotations

import json
import os
from collections import Counter
from typing import Dict, List, Optional

SPECIALS = ["<pad>", "<bos>", "<eos>", "<unk>"]


class CharTokenizer:
    def __init__(self, vocab: Optional[List[str]] = None):
        self.vocab: List[str] = list(vocab) if vocab else list(SPECIALS)
        self.stoi: Dict[str, int] = {ch: i for i, ch in enumerate(self.vocab)}
        self.pad_id = self.stoi["<pad>"]
        self.bos_id = self.stoi["<bos>"]
        self.eos_id = self.stoi["<eos>"]
        self.unk_id = self.stoi["<unk>"]

    # ---------------- 构建 ----------------
    @classmethod
    def from_text(cls, text: str, min_freq: int = 2, max_vocab: int = 6000) -> "CharTokenizer":
        # 换行符必须进词表：它是"一句回答结束"的唯一显式信号，
        # 若把它当 <unk>，模型就只能学会用 unk 断句，解码时又被跳过，造成句子粘连。
        counts = Counter(text)
        keep = [ch for ch, c in counts.most_common() if c >= min_freq][: max_vocab - len(SPECIALS)]
        # 稳定排序：按频次降序，频次相同按字符编码，保证多次构建结果一致
        keep.sort(key=lambda ch: (-counts[ch], ord(ch)))
        return cls(SPECIALS + keep)

    @property
    def vocab_size(self) -> int:
        return len(self.vocab)

    # ---------------- 编解码 ----------------
    def encode(self, text: str, add_bos: bool = False, add_eos: bool = False) -> List[int]:
        ids = [self.bos_id] if add_bos else []
        ids.extend(self.stoi.get(ch, self.unk_id) for ch in text)
        if add_eos:
            ids.append(self.eos_id)
        return ids

    def decode(self, ids: List[int]) -> str:
        chars = []
        for i in ids:
            if i < 0 or i >= len(self.vocab):
                continue
            ch = self.vocab[i]
            if ch in SPECIALS:
                continue
            chars.append(ch)
        return "".join(chars)

    # ---------------- 持久化 ----------------
    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"vocab": self.vocab}, f, ensure_ascii=False)

    @classmethod
    def load(cls, path: str) -> "CharTokenizer":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return cls(data["vocab"])
