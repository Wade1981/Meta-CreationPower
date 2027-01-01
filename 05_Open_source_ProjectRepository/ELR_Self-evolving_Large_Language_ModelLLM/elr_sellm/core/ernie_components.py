import torch
import torch.nn as nn
import torch.nn.functional as F
import os
import re

try:
    import sentencepiece as spm
    SENTENCEPIECE_AVAILABLE = True
except ImportError:
    SENTENCEPIECE_AVAILABLE = False


class EnhancedTokenizer:
    """增强型分词器 - 借鉴ERNIE的SentencePiece实现
    
    支持：
    - SentencePiece子词切分（可选）
    - ERNIE风格特殊token
    - 推理可视化标签（<think>/</think>）
    - 工具调用标签（<tool_call>/<tool_output>）
    """
    
    def __init__(self, model_path=None):
        self.sp_model = None
        if SENTENCEPIECE_AVAILABLE and model_path and os.path.exists(model_path):
            try:
                self.sp_model = spm.SentencePieceProcessor()
                self.sp_model.Load(model_path)
            except Exception as e:
                print(f"Failed to load SentencePiece model: {e}")
        
        # ERNIE风格特殊token定义
        self.special_tokens = {
            'cls_token': '<mask:0>',
            'sep_token': '<|endofprompt|>',
            'bos_token': '<s>',
            'eos_token': '</s>',
            'pad_token': '<pad>',
            'mask_token': '<mask>',
            'image_start_token': '<|IMAGE_START|>',
            'image_end_token': '<|IMAGE_END|>',
            'think_start_token': '<think>',
            'think_end_token': '</think>',
            'tool_call_token': '<tool_call>',
            'tool_output_token': '<tool_output>'
        }
        
        # 构建词汇表
        self._build_vocab()
    
    def _build_vocab(self):
        """构建词汇表"""
        self.token_to_id = {}
        self.id_to_token = {}
        idx = 0
        
        # 添加特殊token
        for token in self.special_tokens.values():
            if token not in self.token_to_id:
                self.token_to_id[token] = idx
                self.id_to_token[idx] = token
                idx += 1
        
        # 如果有SentencePiece模型，添加其词汇
        if self.sp_model:
            for i in range(self.sp_model.get_piece_size()):
                piece = self.sp_model.id_to_piece(i)
                if piece not in self.token_to_id:
                    self.token_to_id[piece] = idx
                    self.id_to_token[idx] = piece
                    idx += 1
        
        self.vocab_size = idx
    
    def tokenize(self, text, add_special_tokens=False):
        """分词 - 支持子词切分"""
        # 预处理：移除多余空格
        text = re.sub(r'\s+', ' ', text).strip()
        
        if self.sp_model:
            tokens = self.sp_model.encode_as_pieces(text)
        else:
            tokens = list(text)
        
        if add_special_tokens:
            return [self.special_tokens['cls_token']] + tokens + [self.special_tokens['sep_token']]
        
        return tokens
    
    def encode(self, text, add_special_tokens=True):
        """编码为ID序列"""
        tokens = self.tokenize(text, add_special_tokens)
        return [self.token_to_id.get(t, self.token_to_id[self.special_tokens['pad_token']]) for t in tokens]
    
    def decode(self, ids, skip_special_tokens=True):
        """解码为文本"""
        tokens = []
        for id_ in ids:
            token = self.id_to_token.get(id_, '')
            if skip_special_tokens and token in self.special_tokens.values():
                continue
            tokens.append(token)
        
        if self.sp_model:
            return self.sp_model.decode(tokens)
        return ''.join(tokens)
    
    def add_special_tokens(self, special_tokens_dict):
        """添加自定义特殊token"""
        for key, token in special_tokens_dict.items():
            if token not in self.token_to_id:
                self.special_tokens[key] = token
                self.token_to_id[token] = self.vocab_size
                self.id_to_token[self.vocab_size] = token
                self.vocab_size += 1
    
    def get_vocab(self):
        """获取词汇表"""
        return self.token_to_id
    
    def __len__(self):
        """词汇表大小"""
        return self.vocab_size

class RMSNorm(nn.Module):
    """ERNIE风格的RMS归一化
    相比传统LayerNorm省略均值中心化，计算更高效
    """
    def __init__(self, hidden_size, eps=1e-6):
        super().__init__()
        self.weight = nn.Parameter(torch.ones(hidden_size))
        self.eps = eps

    def forward(self, hidden_states):
        variance = hidden_states.pow(2).mean(-1, keepdim=True)
        hidden_states = hidden_states * torch.rsqrt(variance + self.eps)
        return self.weight * hidden_states

class SwiGLU(nn.Module):
    """ERNIE风格的SwiGLU激活函数
    相比传统ReLU具有更好的梯度流动特性
    """
    def __init__(self, input_dim, hidden_dim, output_dim):
        super().__init__()
        self.w1 = nn.Linear(input_dim, hidden_dim)
        self.w2 = nn.Linear(input_dim, hidden_dim)
        self.w3 = nn.Linear(hidden_dim, output_dim)

    def forward(self, x):
        gate = F.silu(self.w1(x))
        x_v = self.w2(x)
        return self.w3(gate * x_v)

class ERNIEAttention(nn.Module):
    """ERNIE风格的多头注意力机制
    支持分组查询注意力（GQA）以降低计算复杂度
    """
    def __init__(self, hidden_dim, num_heads, num_kv_heads=None):
        super().__init__()
        self.hidden_dim = hidden_dim
        self.num_heads = num_heads
        self.num_kv_heads = num_kv_heads if num_kv_heads else num_heads
        
        # GQA分组
        self.is_gqa = self.num_kv_heads != self.num_heads
        self.head_dim = hidden_dim // num_heads
        
        # 投影层
        self.q_proj = nn.Linear(hidden_dim, hidden_dim)
        self.k_proj = nn.Linear(hidden_dim, hidden_dim)
        self.v_proj = nn.Linear(hidden_dim, hidden_dim)
        self.o_proj = nn.Linear(hidden_dim, hidden_dim)

    def forward(self, query, key=None, value=None, attention_mask=None, attn_mask=None):
        # 兼容单参数调用和三参数调用
        if key is None:
            key = query
        if value is None:
            value = key
        
        batch_size, query_seq_len, hidden_dim = query.size()
        _, key_seq_len, _ = key.size()
        
        # QKV投影 - 使用各自的seq_len
        q = self.q_proj(query).view(batch_size, query_seq_len, self.num_heads, self.head_dim).transpose(1, 2)
        k = self.k_proj(key).view(batch_size, key_seq_len, self.num_heads, self.head_dim).transpose(1, 2)
        v = self.v_proj(value).view(batch_size, key_seq_len, self.num_heads, self.head_dim).transpose(1, 2)
        
        # 计算注意力得分
        scores = torch.matmul(q, k.transpose(-2, -1)) / (self.head_dim ** 0.5)
        
        # 处理两种掩码格式
        if attention_mask is not None:
            scores = scores + attention_mask
        if attn_mask is not None:
            scores = scores + attn_mask
        
        attn_weights = F.softmax(scores, dim=-1)
        output = torch.matmul(attn_weights, v)
        
        # 输出投影 - 使用query的seq_len
        output = output.transpose(1, 2).contiguous().view(batch_size, query_seq_len, hidden_dim)
        return self.o_proj(output), attn_weights

class ERNIETransformerBlock(nn.Module):
    """ERNIE风格的Transformer块
    集成RMSNorm、SwiGLU、改进注意力
    """
    def __init__(self, hidden_dim, num_heads, ff_dim=None):
        super().__init__()
        self.norm1 = RMSNorm(hidden_dim)
        self.attention = ERNIEAttention(hidden_dim, num_heads)
        self.norm2 = RMSNorm(hidden_dim)
        
        ff_dim = ff_dim if ff_dim else hidden_dim * 4
        self.feed_forward = SwiGLU(hidden_dim, ff_dim, hidden_dim)

    def forward(self, hidden_states, attention_mask=None):
        # 注意力子层
        residual = hidden_states
        hidden_states = self.norm1(hidden_states)
        hidden_states, _ = self.attention(hidden_states, attention_mask)  # 只取输出
        hidden_states = hidden_states + residual
        
        # 前馈子层
        residual = hidden_states
        hidden_states = self.norm2(hidden_states)
        hidden_states = self.feed_forward(hidden_states)
        hidden_states = hidden_states + residual
        
        return hidden_states

class ERNIEEncoder(nn.Module):
    """ERNIE风格的Transformer编码器
    用于深度语义理解
    """
    def __init__(self, hidden_dim=768, num_layers=6, num_heads=12):
        super().__init__()
        self.layers = nn.ModuleList([
            ERNIETransformerBlock(hidden_dim, num_heads)
            for _ in range(num_layers)
        ])
        self.final_norm = RMSNorm(hidden_dim)

    def forward(self, hidden_states, attention_mask=None):
        for layer in self.layers:
            hidden_states = layer(hidden_states, attention_mask)
        return self.final_norm(hidden_states)