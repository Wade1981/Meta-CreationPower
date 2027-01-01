"""推理入口：加载自训权重，对用户输入生成回应；未训练时明确降级。"""

from __future__ import annotations

import os
from typing import Optional

import torch

from .model import TinyGPT
from .tokenizer import CharTokenizer
from .trainer import CKPT_DIR, VOCAB_PATH, WEIGHT_PATH
from .kg import KnowledgeGraph
from .retrieval import ParagraphIndex, best_sentence, make_context, latin_tokens
from .retrieval import content_bigrams as _content_bigrams


class LocalDialogueEngine:
    """完全本地、零第三方权重的对话引擎。

    责任边界：只负责"把提示续写成一句通顺的领域内回应"，
    检索事实与安全过滤由上层（左脑/神经元层）负责。
    """

    def __init__(self, weight_path: str = WEIGHT_PATH, vocab_path: str = VOCAB_PATH):
        self.ready = False
        self.model: Optional[TinyGPT] = None
        self.tok: Optional[CharTokenizer] = None
        self.meta: dict = {}
        self.last_source: Optional[str] = None   # 最近一次回复的语料来源（可溯源）
        if os.path.isfile(weight_path) and os.path.isfile(vocab_path):
            try:
                self._load(weight_path, vocab_path)
                self.ready = True
            except Exception as e:      # 权重损坏时不影响主流程
                print(f"[自训模型] 加载失败: {e}")

    def _load(self, weight_path: str, vocab_path: str) -> None:
        ckpt = torch.load(weight_path, map_location="cpu", weights_only=False)
        cfg = ckpt.get("config", {})
        self.tok = CharTokenizer.load(vocab_path)
        self.model = TinyGPT(vocab_size=self.tok.vocab_size,
                             d_model=cfg.get("d_model", 256),
                             nhead=cfg.get("nhead", 4),
                             num_layers=cfg.get("num_layers", 4),
                             max_len=cfg.get("max_len", 320))
        self.model.load_state_dict(ckpt["state_dict"])
        self.model.eval()
        self.meta = ckpt.get("meta", {})

    def status(self) -> str:
        if not self.ready:
            return "NO 未训练"
        hist = self.meta.get("history") or []
        ppl = hist[-1].get("ppl") if hist else "?"
        return f"OK 已加载(ppl={ppl})"

    def generate(self, prompt: str, max_new_tokens: int = 80,
                 temperature: float = 0.75, top_k: int = 12) -> str:
        if not (self.ready and self.model and self.tok):
            return ""
        ids = torch.tensor([self.tok.encode(prompt, add_bos=True)], dtype=torch.long)
        prompt_len = ids.shape[1]
        out = self.model.generate(ids, max_new_tokens=max_new_tokens,
                                  temperature=temperature, top_k=top_k,
                                  eos_id=self.tok.eos_id)
        # 只解码新生成的 token：提示本身不回吐（按字符切片比按字符串前缀更可靠）
        text = self.tok.decode(out[0, prompt_len:].tolist())
        return text.strip()

    def reply(self, user_input: str) -> str:
        """面向对话的包装：术语直答优先，其次检索锚定 + 模型改写，失败退回原文。

        分工：知识图谱术语节点命中时直接给原文事实（说对且可溯源，不经模型）；
        否则检索保证"说对"（事实可溯源），模型负责"说好"（组织成句）；
        模型输出过不了闸门时返回检索命中的原文句子——宁可引用语料，不说错话；
        检索也无命中时返回空串，由上层走模板兜底；无锚点不放行模型输出。
        """
        # 第 0 级：知识图谱术语直答（事实即原文句，逐条附来源，核验权在用户）
        try:
            kg_hits = KnowledgeGraph.get().search(user_input)
        except Exception as e:
            print(f"[自训模型] 图谱查询失败: {e}")
            kg_hits = []
        if kg_hits:
            self.last_source = kg_hits[0].source
            return " ".join(f"{t.fact}（出自《{_source_name(t)}》）" for t in kg_hits)

        hit = None
        latin_vocab = None
        try:
            idx = ParagraphIndex.get()
            hits = idx.search(user_input, top_k=1)
            hit = hits[0] if hits else None
            # 合法拉丁词表 = 全语料术语 ∪ 用户输入自带的词（复述用户用词不算乱码）
            latin_vocab = idx.latin_vocab() | latin_tokens(user_input)
        except Exception as e:
            print(f"[自训模型] 检索失败: {e}")

        if hit is not None:
            ui = user_input[:80]                    # prompt 总长受模型 max_len 限制
            ctx = make_context(hit, max_chars=max(60, 170 - len(ui)))
            prompt = f"语料：{ctx}\n用户：{ui}\n回复："
        else:
            prompt = f"用户：{user_input}\n回复："

        text = self.generate(prompt, max_new_tokens=64)
        text = text.split("\n")[0].strip()          # 只取第一行，避免续写到下一个样本
        text = " ".join(text.split())
        # 无锚点不放行：检索未命中时模型输出不展示给用户，交上层模板兜底
        if hit is not None and _acceptable(text, user_input, latin_vocab) and _anchor_consistent(text, hit):
            self.last_source = hit.source
            # 折中方案：改写放行必须附来源，事实核验显式交给用户
            return f"{text}（改写自《{_source_name(hit)}》）"
        if hit is not None:
            self.last_source = hit.source
            return f"{best_sentence(hit)}（出自《{_source_name(hit)}》）"
        return ""


# 生成结果里出现这些片段，说明模型在重复语料格式或解码标记，而不是在回答
_FORMAT_DEBRIS = ("用户：", "回复：", "```", "<", ">", "\\")


def _ngrams(text: str, n: int = 4) -> set:
    return {text[i:i + n] for i in range(len(text) - n + 1)}


def _source_name(hit) -> str:
    return hit.source.replace("\\", "/").split("/")[-1]


def _anchor_consistent(text: str, hit, min_overlap: int = 1) -> bool:
    """锚点一致性（字面联系下限）：放行的改写须携带锚段落至少一处连续 4 字片段。

    定位（折中方案）：只拦"完全脱离锚点的自由发挥"，拦不住语序反转——
    反转的兜底是强制来源标注：出处可见，用户可直接核验原文。
    此前 min_overlap=2 实测会拦死 5.6M 模型的全部改写，通道名存实亡。
    """
    return len(_ngrams(text) & _ngrams(hit.text)) >= min_overlap


def _acceptable(text: str, user_input: str, latin_vocab=None) -> bool:
    """句子级闸门：不合格就交模板兜底，宁可少说也不说错。

    四条硬约束（都是实测中真实出现过的退化形态）：
    1. 不能是提示/语料格式残片（"用户：""回复：" 等）；
    2. 必须是一句收尾完整的话（以句末标点结束），否则是断在半句；
    3. 领域问答必须命中用户输入里的至少一个实词二元组，否则答非所问；
    4. 拉丁 token 必须是语料或用户输入里存在的技术词——长度≥4 且查无此词
       判定为解码乱跳的乱码拼合（实测案例："bramody""ygrent"）。
    """
    if not _looks_chinese(text):
        return False
    if any(d in text for d in _FORMAT_DEBRIS):
        return False
    if len(text) < 8:
        return False
    if text[-1] not in "。！？…”":
        return False
    keys = _content_bigrams(user_input)
    if keys and not any(k in text for k in keys):
        return False
    if latin_vocab is not None:
        for tok in latin_tokens(text):
            if len(tok) >= 4 and tok not in latin_vocab:
                return False
    return True


def _looks_chinese(text: str, min_ratio: float = 0.5) -> bool:
    """拒绝非中文/符号噪声的输出，宁可交给模板兜底也不吐乱码。"""
    han = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
    return han >= 4 and han >= len(text) * min_ratio
