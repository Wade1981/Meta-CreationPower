# -*- coding: utf-8 -*-
"""
Phase E.1 种子模型 —— Decoder-only 因果 GQA 中文小 Transformer。

设计要点：
  - 结构由 seed_config 驱动（育种侧/端侧唯一事实源），禁止硬编码维度；
  - 注意力为包内自建 CausalGQAAttention（现役 ernie_components.ERNIEAttention
    的 GQA 仅声明参数、forward 仍按 num_heads 投影且无因果掩码，不可直接用）；
  - RMSNorm/SwiGLU 复用现役 ernie_components 组件；
  - LoRA 低秩适配器（rank=8，仅 q/v 投影）：基座冻结、B 零初始化保证注入初期
    输出恒等，端侧生长增量 <5MB；
  - 离线育种包：torch 为直接依赖（非右脑运行期路径，无需延迟导入降级）。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-05
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import torch
import torch.nn as nn
import torch.nn.functional as F

try:  # 复用现役归一化/前馈组件
    from elr_sellm.core_dev.ernie_components import RMSNorm, SwiGLU
except (ImportError, OSError):  # 裸路径兜底（离线脚本直接运行时）
    from ernie_components import RMSNorm, SwiGLU


# ------------------------------------------------------------
# 因果分组查询注意力（GQA + causal mask + padding mask）
# ------------------------------------------------------------

class CausalGQAAttention(nn.Module):
    """因果掩码的分组查询注意力：num_heads 个查询头共享 kv_groups 组 KV。"""

    def __init__(self, hidden_dim: int, num_heads: int, kv_groups: int,
                 max_seq_len: int) -> None:
        super().__init__()
        if num_heads % kv_groups != 0:
            raise ValueError("num_heads({0}) 必须能被 kv_groups({1}) 整除".format(
                num_heads, kv_groups))
        self.hidden_dim = hidden_dim
        self.num_heads = num_heads
        self.kv_groups = kv_groups
        self.head_dim = hidden_dim // num_heads
        self.repeat_factor = num_heads // kv_groups

        self.q_proj = nn.Linear(hidden_dim, num_heads * self.head_dim, bias=False)
        self.k_proj = nn.Linear(hidden_dim, kv_groups * self.head_dim, bias=False)
        self.v_proj = nn.Linear(hidden_dim, kv_groups * self.head_dim, bias=False)
        self.o_proj = nn.Linear(num_heads * self.head_dim, hidden_dim, bias=False)

        # 因果掩码：上三角 -inf（persistent=False 不进 state_dict）
        causal = torch.triu(torch.full((max_seq_len, max_seq_len), float("-inf")),
                            diagonal=1)
        self.register_buffer("causal_mask", causal, persistent=False)

    def forward(self, x: torch.Tensor,
                padding_mask: Optional[torch.Tensor] = None) -> torch.Tensor:
        """
        x: (B, T, H)；padding_mask: (B, T)，1=有效 token、0=pad。
        """
        B, T, _ = x.shape
        hd = self.head_dim
        q = self.q_proj(x).view(B, T, self.num_heads, hd).transpose(1, 2)
        k = self.k_proj(x).view(B, T, self.kv_groups, hd).transpose(1, 2)
        v = self.v_proj(x).view(B, T, self.kv_groups, hd).transpose(1, 2)

        # KV 上采样到查询头数
        if self.repeat_factor > 1:
            k = k.repeat_interleave(self.repeat_factor, dim=1)
            v = v.repeat_interleave(self.repeat_factor, dim=1)

        scores = torch.matmul(q, k.transpose(-2, -1)) / math.sqrt(hd)
        scores = scores + self.causal_mask[:T, :T].unsqueeze(0).unsqueeze(0)
        if padding_mask is not None:
            # (B,T) -> (B,1,1,T)，pad key 列置 -inf（用 masked_fill，
            # 避免 (1-mask)*(-inf) 在有效位产生 0*-inf=NaN）
            scores = scores.masked_fill(
                padding_mask[:, None, None, :] == 0, float("-inf"))

        attn = F.softmax(scores, dim=-1)
        # 全 -inf 行（pad query）softmax 会产生 NaN，清零兜底
        attn = torch.nan_to_num(attn, nan=0.0)
        out = torch.matmul(attn, v)
        out = out.transpose(1, 2).contiguous().view(B, T, self.num_heads * hd)
        return self.o_proj(out)


class CausalDecoderBlock(nn.Module):
    """Pre-norm 解码器块：attn 残差 + SwiGLU 前馈残差。"""

    def __init__(self, hidden_dim: int, num_heads: int, kv_groups: int,
                 max_seq_len: int, intermediate_multiplier: int = 2) -> None:
        super().__init__()
        self.norm1 = RMSNorm(hidden_dim)
        self.attn = CausalGQAAttention(hidden_dim, num_heads, kv_groups, max_seq_len)
        self.norm2 = RMSNorm(hidden_dim)
        self.ffn = SwiGLU(hidden_dim, hidden_dim * intermediate_multiplier, hidden_dim)

    def forward(self, x: torch.Tensor,
                padding_mask: Optional[torch.Tensor] = None) -> torch.Tensor:
        x = x + self.attn(self.norm1(x), padding_mask)
        x = x + self.ffn(self.norm2(x))
        return x


# ------------------------------------------------------------
# LoRA 低秩适配器
# ------------------------------------------------------------

class LoRALinear(nn.Module):
    """冻结基线性层 + 低秩增量：output = base(x) + (alpha/rank) * B(A(x))。

    B 零初始化 → 注入初期增量为 0（输出与基座恒等），训练后逐步生效。
    """

    def __init__(self, base: nn.Linear, rank: int = 8, alpha: int = 16) -> None:
        super().__init__()
        self.base = base
        for p in self.base.parameters():
            p.requires_grad_(False)
        in_f = base.in_features
        out_f = base.out_features
        self.rank = rank
        self.scaling = alpha / rank
        self.lora_A = nn.Linear(in_f, rank, bias=False)
        self.lora_B = nn.Linear(rank, out_f, bias=False)
        nn.init.kaiming_uniform_(self.lora_A.weight, a=math.sqrt(5))
        nn.init.zeros_(self.lora_B.weight)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.base(x) + self.lora_B(self.lora_A(x)) * self.scaling


def inject_lora(model: nn.Module, lora_cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    把 target_modules 指定的投影层（q_proj/v_proj）替换为 LoRALinear，
    冻结基座全部参数、仅 LoRA 增量可训。

    Returns:
        {replaced, target_names, trainable_params, total_params, note}
    """
    lora_cfg = lora_cfg or {"rank": 8, "alpha": 16,
                            "target_modules": ["q_proj", "v_proj"]}
    rank = int(lora_cfg.get("rank", 8))
    alpha = int(lora_cfg.get("alpha", 16))
    targets = tuple(lora_cfg.get("target_modules", ["q_proj", "v_proj"]))

    # 先收集再替换（遍历中修改模块树会报错）
    to_replace: List[Tuple[nn.Module, str, nn.Linear]] = []
    for parent in model.modules():
        for name, child in parent.named_children():
            if isinstance(child, nn.Linear) and name.endswith(targets):
                to_replace.append((parent, name, child))

    for parent, name, child in to_replace:
        setattr(parent, name, LoRALinear(child, rank=rank, alpha=alpha))

    # 冻结全部，再放开 lora 参数
    for p in model.parameters():
        p.requires_grad_(False)
    trainable = 0
    for m in model.modules():
        if isinstance(m, LoRALinear):
            for p in m.lora_A.parameters():
                p.requires_grad_(True)
                trainable += p.numel()
            for p in m.lora_B.parameters():
                p.requires_grad_(True)
                trainable += p.numel()

    total = sum(p.numel() for p in model.parameters())
    return {
        "replaced": len(to_replace),
        "target_names": sorted({n for _, n, _ in to_replace}),
        "trainable_params": trainable,
        "total_params": total,
        "note": "lora_injected" if to_replace else "no_target_found",
    }


# ------------------------------------------------------------
# 种子 Transformer
# ------------------------------------------------------------

class SeedTransformer(nn.Module):
    """Decoder-only 因果语言模型（种子基座）。"""

    def __init__(self, config: Dict[str, Any]) -> None:
        super().__init__()
        self.config = config
        self.vocab_size = int(config["vocab_size"])
        self.hidden_dim = int(config["hidden_dim"])
        self.num_layers = int(config["num_layers"])
        self.num_heads = int(config["num_heads"])
        self.kv_groups = int(config["kv_groups"])
        self.max_seq_len = int(config["max_seq_len"])
        head_dim = int(config.get("head_dim", self.hidden_dim // self.num_heads))
        if self.hidden_dim != self.num_heads * head_dim:
            raise ValueError("hidden_dim 必须等于 num_heads*head_dim")

        self.token_embedding = nn.Embedding(self.vocab_size, self.hidden_dim)
        self.blocks = nn.ModuleList([
            CausalDecoderBlock(
                self.hidden_dim, self.num_heads, self.kv_groups,
                self.max_seq_len,
                intermediate_multiplier=int(config.get("intermediate_multiplier", 2)))
            for _ in range(self.num_layers)
        ])
        self.final_norm = RMSNorm(self.hidden_dim)
        self.lm_head = nn.Linear(self.hidden_dim, self.vocab_size, bias=False)

        if config.get("tie_embeddings"):
            self.lm_head.weight = self.token_embedding.weight

        self.apply(self._init_weights)

    @staticmethod
    def _init_weights(module: nn.Module) -> None:
        if isinstance(module, nn.Linear):
            nn.init.normal_(module.weight, mean=0.0, std=0.02)
            if module.bias is not None:
                nn.init.zeros_(module.bias)
        elif isinstance(module, nn.Embedding):
            nn.init.normal_(module.weight, mean=0.0, std=0.02)

    @classmethod
    def from_config(cls, config: Dict[str, Any]) -> "SeedTransformer":
        return cls(config)

    def forward(self, input_ids: torch.Tensor,
                attention_mask: Optional[torch.Tensor] = None) -> torch.Tensor:
        """
        input_ids: (B, T) long；attention_mask: (B, T) 1=有效 0=pad。
        返回 logits: (B, T, vocab)。
        """
        x = self.token_embedding(input_ids)
        for block in self.blocks:
            x = block(x, attention_mask)
        x = self.final_norm(x)
        return self.lm_head(x)

    def count_parameters(self, trainable_only: bool = False) -> int:
        if trainable_only:
            return sum(p.numel() for p in self.parameters() if p.requires_grad)
        return sum(p.numel() for p in self.parameters())

    @torch.no_grad()
    def generate(self, input_ids: Any, max_new_tokens: int = 50,
                 temperature: float = 1.0, top_k: Optional[int] = None,
                 eos_id: Optional[int] = None) -> torch.Tensor:
        """
        自回归生成。temperature<=0 走贪心解码；否则按温度/top-k 采样。
        input_ids 可为 list[int] 或 (B,T) 张量；返回 (B, T+new) 张量。
        """
        self.eval()
        if isinstance(input_ids, (list, tuple)):
            ids = torch.tensor([list(input_ids)], dtype=torch.long)
        else:
            ids = input_ids.clone().long()
        for _ in range(max_new_tokens):
            cond = ids[:, -self.max_seq_len:]
            logits = self(cond)[:, -1, :]
            if temperature and temperature > 0:
                logits = logits / temperature
                if top_k and top_k > 0 and top_k < logits.size(-1):
                    kth = torch.topk(logits, top_k, dim=-1).values[:, -1:]
                    logits = torch.where(logits < kth,
                                         torch.full_like(logits, float("-inf")), logits)
                probs = F.softmax(logits, dim=-1)
                next_id = torch.multinomial(probs, num_samples=1)
            else:
                next_id = logits.argmax(dim=-1, keepdim=True)
            ids = torch.cat([ids, next_id], dim=1)
            if eos_id is not None and bool((next_id.squeeze(-1) == eos_id).all()):
                break
        return ids
