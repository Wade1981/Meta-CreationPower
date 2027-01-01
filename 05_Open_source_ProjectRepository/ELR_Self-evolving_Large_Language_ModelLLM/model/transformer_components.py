"""
ELR-SELLM Transformer核心组件
基于PyTorch实现现代化Transformer架构
用于云大脑复杂任务处理
"""

import math

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    TORCH_AVAILABLE = True
except (ImportError, OSError) as e:
    torch = None
    nn = None
    F = None
    TORCH_AVAILABLE = False
    print(f"[Transformer组件] torch不可用: {e}")


class PositionalEncoding(nn.Module):
    """
    位置编码 - 为输入序列添加位置信息
    使用正弦/余弦函数编码位置
    """
    
    def __init__(self, d_model: int, max_len: int = 5000, dropout: float = 0.1):
        super().__init__()
        self.dropout = nn.Dropout(p=dropout)
        
        position = torch.arange(max_len).unsqueeze(1)
        div_term = torch.exp(torch.arange(0, d_model, 2) * (-math.log(10000.0) / d_model))
        
        pe = torch.zeros(max_len, 1, d_model)
        pe[:, 0, 0::2] = torch.sin(position * div_term)
        pe[:, 0, 1::2] = torch.cos(position * div_term)
        self.register_buffer('pe', pe)
    
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """
        Args:
            x: Tensor, shape [seq_len, batch_size, d_model]
        """
        x = x + self.pe[:x.size(0)]
        return self.dropout(x)


class MultiHeadAttention(nn.Module):
    """
    多头注意力机制
    将输入线性变换为多个头，并行计算注意力
    输入输出格式: [seq_len, batch_size, d_model]
    """
    
    def __init__(self, d_model: int, nhead: int, dropout: float = 0.1):
        super().__init__()
        self.d_model = d_model
        self.nhead = nhead
        self.head_dim = d_model // nhead
        
        assert self.head_dim * nhead == d_model, "d_model must be divisible by nhead"
        
        self.q_proj = nn.Linear(d_model, d_model)
        self.k_proj = nn.Linear(d_model, d_model)
        self.v_proj = nn.Linear(d_model, d_model)
        self.out_proj = nn.Linear(d_model, d_model)
        
        self.dropout = nn.Dropout(dropout)
    
    def forward(
        self,
        query: torch.Tensor,
        key: torch.Tensor,
        value: torch.Tensor,
        attn_mask: torch.Tensor = None,
        key_padding_mask: torch.Tensor = None
    ) -> torch.Tensor:
        """
        Args:
            query: [seq_len_q, batch_size, d_model]
            key: [seq_len_k, batch_size, d_model]
            value: [seq_len_v, batch_size, d_model]
            attn_mask: [seq_len_q, seq_len_k] or broadcastable
            key_padding_mask: [batch_size, seq_len_k]
        
        Returns:
            output: [seq_len_q, batch_size, d_model]
        """
        seq_len_q, batch_size, _ = query.size()
        seq_len_k = key.size(0)
        
        q = self.q_proj(query)  # [seq_len_q, batch_size, d_model]
        k = self.k_proj(key)    # [seq_len_k, batch_size, d_model]
        v = self.v_proj(value)  # [seq_len_v, batch_size, d_model]
        
        # 分割为多个头: [seq_len, batch_size * nhead, head_dim]
        q = q.contiguous().view(seq_len_q, batch_size * self.nhead, self.head_dim).transpose(0, 1)
        k = k.contiguous().view(seq_len_k, batch_size * self.nhead, self.head_dim).transpose(0, 1)
        v = v.contiguous().view(seq_len_k, batch_size * self.nhead, self.head_dim).transpose(0, 1)
        
        # 现在形状: [batch_size * nhead, seq_len, head_dim]
        # 计算注意力分数: [batch_size * nhead, seq_len_q, seq_len_k]
        attn_scores = torch.matmul(q, k.transpose(-2, -1)) / math.sqrt(self.head_dim)
        
        if attn_mask is not None:
            if attn_mask.dim() == 2:
                attn_mask = attn_mask.unsqueeze(0)
            attn_scores = attn_scores.masked_fill(attn_mask == 0, float('-inf'))
        
        if key_padding_mask is not None:
            key_padding_mask = key_padding_mask.repeat_interleave(self.nhead, dim=0)
            attn_scores = attn_scores.masked_fill(key_padding_mask.unsqueeze(1), float('-inf'))
        
        attn_weights = F.softmax(attn_scores, dim=-1)
        attn_weights = self.dropout(attn_weights)
        
        # 加权求和: [batch_size * nhead, seq_len_q, head_dim]
        output = torch.matmul(attn_weights, v)
        
        # 合并多头: [seq_len_q, batch_size, d_model]
        output = output.transpose(0, 1).contiguous().view(seq_len_q, batch_size, self.d_model)
        
        output = self.out_proj(output)
        
        return output


class FeedForwardNetwork(nn.Module):
    """
    前馈网络 - Transformer中的MLP组件
    """
    
    def __init__(self, d_model: int, dim_feedforward: int = 2048, dropout: float = 0.1):
        super().__init__()
        self.linear1 = nn.Linear(d_model, dim_feedforward)
        self.linear2 = nn.Linear(dim_feedforward, d_model)
        self.dropout = nn.Dropout(dropout)
        self.activation = nn.GELU()
    
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """
        Args:
            x: [seq_len, batch_size, d_model]
        
        Returns:
            output: [seq_len, batch_size, d_model]
        """
        x = self.linear1(x)
        x = self.activation(x)
        x = self.dropout(x)
        x = self.linear2(x)
        return x