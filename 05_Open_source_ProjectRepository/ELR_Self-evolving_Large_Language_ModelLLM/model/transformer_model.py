"""
ELR-SELLM Transformer完整模型
基于PyTorch实现现代化Transformer架构
支持因果语言建模和文本生成
"""

import math
from typing import Optional, List, Dict, Any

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
    print(f"[Transformer模型] torch不可用: {e}")

if TORCH_AVAILABLE:
    from .transformer_components import PositionalEncoding
    from .transformer_layers import (
        TransformerEncoder,
        TransformerDecoder,
        TransformerEncoderLayer,
        TransformerDecoderLayer
    )


class Transformer(nn.Module):
    """
    完整的Transformer模型
    包含编码器和解码器，适用于序列到序列任务
    """
    
    def __init__(
        self,
        d_model: int = 512,
        nhead: int = 8,
        num_encoder_layers: int = 6,
        num_decoder_layers: int = 6,
        dim_feedforward: int = 2048,
        dropout: float = 0.1,
        activation: str = 'gelu',
        norm_first: bool = False
    ):
        super().__init__()
        
        # 编码器层
        encoder_layer = TransformerEncoderLayer(
            d_model=d_model,
            nhead=nhead,
            dim_feedforward=dim_feedforward,
            dropout=dropout,
            norm_first=norm_first
        )
        encoder_norm = nn.LayerNorm(d_model) if norm_first else None
        self.encoder = TransformerEncoder(encoder_layer, num_encoder_layers, encoder_norm)
        
        # 解码器层
        decoder_layer = TransformerDecoderLayer(
            d_model=d_model,
            nhead=nhead,
            dim_feedforward=dim_feedforward,
            dropout=dropout,
            norm_first=norm_first
        )
        decoder_norm = nn.LayerNorm(d_model)
        self.decoder = TransformerDecoder(decoder_layer, num_decoder_layers, decoder_norm)
        
        self._reset_parameters()
        
        self.d_model = d_model
        self.nhead = nhead
    
    def _reset_parameters(self):
        """初始化参数"""
        for p in self.parameters():
            if p.dim() > 1:
                nn.init.xavier_uniform_(p)
    
    def forward(
        self,
        src: torch.Tensor,
        tgt: torch.Tensor,
        src_mask: torch.Tensor = None,
        tgt_mask: torch.Tensor = None,
        memory_mask: torch.Tensor = None,
        src_key_padding_mask: torch.Tensor = None,
        tgt_key_padding_mask: torch.Tensor = None,
        memory_key_padding_mask: torch.Tensor = None
    ) -> torch.Tensor:
        """
        Args:
            src: [src_len, batch_size] 或 [src_len, batch_size, d_model]
            tgt: [tgt_len, batch_size] 或 [tgt_len, batch_size, d_model]
        
        Returns:
            output: [tgt_len, batch_size, d_model]
        """
        memory = self.encoder(
            src,
            mask=src_mask,
            src_key_padding_mask=src_key_padding_mask
        )
        
        output = self.decoder(
            tgt,
            memory,
            tgt_mask=tgt_mask,
            memory_mask=memory_mask,
            tgt_key_padding_mask=tgt_key_padding_mask,
            memory_key_padding_mask=memory_key_padding_mask
        )
        
        return output


class CausalTransformer(nn.Module):
    """
    因果Transformer - 用于语言建模和文本生成
    仅包含解码器（类似GPT架构）
    """
    
    def __init__(
        self,
        vocab_size: int,
        d_model: int = 512,
        nhead: int = 8,
        num_layers: int = 6,
        dim_feedforward: int = 2048,
        dropout: float = 0.1,
        max_seq_len: int = 1024,
        tie_weights: bool = True
    ):
        super().__init__()
        
        self.vocab_size = vocab_size
        self.d_model = d_model
        self.nhead = nhead
        self.num_layers = num_layers
        self.max_seq_len = max_seq_len
        
        # 词嵌入层
        self.embedding = nn.Embedding(vocab_size, d_model)
        
        # 位置编码
        self.pos_encoder = PositionalEncoding(
            d_model=d_model,
            max_len=max_seq_len,
            dropout=dropout
        )
        
        # 解码器层（因果注意力）
        decoder_layer = TransformerDecoderLayer(
            d_model=d_model,
            nhead=nhead,
            dim_feedforward=dim_feedforward,
            dropout=dropout,
            norm_first=False
        )
        self.decoder = TransformerDecoder(decoder_layer, num_layers, nn.LayerNorm(d_model))
        
        # 输出层
        self.output_layer = nn.Linear(d_model, vocab_size)
        
        # 权重绑定（词嵌入和输出层共享权重）
        if tie_weights:
            self.output_layer.weight = self.embedding.weight
        
        self._reset_parameters()
    
    def _reset_parameters(self):
        """初始化参数"""
        nn.init.normal_(self.embedding.weight, mean=0, std=self.d_model ** -0.5)
        for p in self.decoder.parameters():
            if p.dim() > 1:
                nn.init.xavier_uniform_(p)
    
    def _generate_causal_mask(self, seq_len: int) -> torch.Tensor:
        """生成因果掩码（下三角矩阵）"""
        mask = torch.tril(torch.ones(seq_len, seq_len))
        mask = mask.masked_fill(mask == 0, float('-inf')).masked_fill(mask == 1, float(0.0))
        return mask
    
    def forward(
        self,
        input_ids: torch.Tensor,
        attention_mask: torch.Tensor = None,
        labels: torch.Tensor = None
    ) -> Dict[str, torch.Tensor]:
        """
        Args:
            input_ids: [batch_size, seq_len] - 输入token ID序列
            attention_mask: [batch_size, seq_len] - attention掩码
            labels: [batch_size, seq_len] - 标签（用于训练）
        
        Returns:
            outputs: Dict containing 'logits' and optionally 'loss'
        """
        batch_size, seq_len = input_ids.size()
        
        # 词嵌入 + 位置编码 [seq_len, batch_size, d_model]
        x = self.embedding(input_ids).transpose(0, 1)
        x = self.pos_encoder(x)
        
        # 生成因果掩码 [seq_len, seq_len]
        causal_mask = self._generate_causal_mask(seq_len).to(x.device)
        
        # 解码器前向传播
        output = self.decoder(
            tgt=x,
            memory=x,  # 自回归模式，memory=tgt
            tgt_mask=causal_mask,
            tgt_key_padding_mask=attention_mask
        )
        
        # 输出层 [batch_size, seq_len, vocab_size]
        logits = self.output_layer(output.transpose(0, 1))
        
        outputs = {'logits': logits}
        
        # 计算损失
        if labels is not None:
            loss_fn = nn.CrossEntropyLoss()
            loss = loss_fn(
                logits.view(-1, self.vocab_size),
                labels.view(-1)
            )
            outputs['loss'] = loss
        
        return outputs
    
    @torch.no_grad()
    def generate(
        self,
        input_ids: torch.Tensor,
        max_length: int = 100,
        temperature: float = 1.0,
        top_k: int = 50,
        top_p: float = 1.0,
        repetition_penalty: float = 1.0,
        num_return_sequences: int = 1
    ) -> torch.Tensor:
        """
        文本生成
        
        Args:
            input_ids: [batch_size, seq_len] - 输入序列
            max_length: 最大生成长度
            temperature: 温度系数，控制随机性
            top_k: Top-K采样
            top_p: Nucleus采样
            repetition_penalty: 重复惩罚
            num_return_sequences: 返回序列数
        
        Returns:
            generated_ids: [batch_size * num_return_sequences, max_length]
        """
        self.eval()
        
        batch_size = input_ids.size(0)
        
        # 扩展输入以生成多个序列
        if num_return_sequences > 1:
            input_ids = input_ids.repeat(num_return_sequences, 1)
        
        generated = input_ids
        
        for _ in range(max_length - input_ids.size(1)):
            # 获取最后生成的token
            current_input = generated[:, -self.max_seq_len:]
            
            # 前向传播
            outputs = self.forward(current_input)
            next_token_logits = outputs['logits'][:, -1, :]
            
            # 温度缩放
            if temperature != 1.0:
                next_token_logits = next_token_logits / temperature
            
            # 重复惩罚
            if repetition_penalty != 1.0:
                for i in range(batch_size * num_return_sequences):
                    for token in set(generated[i].tolist()):
                        if next_token_logits[i, token] < 0:
                            next_token_logits[i, token] *= repetition_penalty
                        else:
                            next_token_logits[i, token] /= repetition_penalty
            
            # Top-K过滤
            if top_k is not None and top_k > 0:
                top_k = min(top_k, next_token_logits.size(-1))
                indices_to_remove = next_token_logits < torch.topk(next_token_logits, top_k)[0][..., -1, None]
                next_token_logits[indices_to_remove] = float('-inf')
            
            # Top-P过滤
            if top_p is not None and top_p < 1.0:
                sorted_logits, sorted_indices = torch.sort(next_token_logits, descending=True)
                cumulative_probs = torch.cumsum(F.softmax(sorted_logits, dim=-1), dim=-1)
                
                # 移除累积概率超过top_p的token
                sorted_indices_to_remove = cumulative_probs > top_p
                sorted_indices_to_remove[..., 1:] = sorted_indices_to_remove[..., :-1].clone()
                sorted_indices_to_remove[..., 0] = 0
                
                indices_to_remove = sorted_indices[sorted_indices_to_remove]
                next_token_logits[torch.arange(batch_size * num_return_sequences).unsqueeze(1), indices_to_remove] = float('-inf')
            
            # 采样下一个token
            # 先处理logits中的inf/nan值
            next_token_logits = torch.clamp(next_token_logits, min=-1e10, max=1e10)
            next_token_logits = torch.nan_to_num(next_token_logits, nan=0.0, posinf=1e10, neginf=-1e10)
            
            # 数值稳定的softmax
            next_token_logits = next_token_logits - next_token_logits.max(dim=-1, keepdim=True).values
            probs = F.softmax(next_token_logits, dim=-1)
            
            # 再次确保概率有效
            probs = torch.nan_to_num(probs, nan=1e-10, posinf=1.0, neginf=1e-10)
            probs = torch.clamp(probs, min=1e-10, max=1.0)
            probs = probs / probs.sum(dim=-1, keepdim=True)
            
            next_token = torch.multinomial(probs, num_samples=1)
            
            # 拼接结果
            generated = torch.cat([generated, next_token], dim=1)
        
        return generated


class ELRTransformer(CausalTransformer):
    """
    ELR-SELLM专用Transformer模型
    提供更友好的接口用于集成到ELR系统
    """
    
    def __init__(
        self,
        vocab_size: int,
        d_model: int = 512,
        nhead: int = 8,
        num_layers: int = 6,
        dim_feedforward: int = 2048,
        dropout: float = 0.1,
        max_seq_len: int = 1024,
        device: str = 'cpu'
    ):
        super().__init__(
            vocab_size=vocab_size,
            d_model=d_model,
            nhead=nhead,
            num_layers=num_layers,
            dim_feedforward=dim_feedforward,
            dropout=dropout,
            max_seq_len=max_seq_len
        )
        
        self.device = torch.device(device)
        self.to(self.device)
    
    def load_weights(self, path: str):
        """加载预训练权重"""
        state_dict = torch.load(path, map_location=self.device)
        self.load_state_dict(state_dict)
    
    def save_weights(self, path: str):
        """保存模型权重"""
        torch.save(self.state_dict(), path)
    
    def train_step(
        self,
        input_ids: torch.Tensor,
        labels: torch.Tensor,
        optimizer: torch.optim.Optimizer
    ) -> float:
        """单步训练"""
        self.train()
        optimizer.zero_grad()
        
        outputs = self.forward(input_ids, labels=labels)
        loss = outputs['loss']
        
        loss.backward()
        optimizer.step()
        
        return loss.item()
    
    def generate_text(
        self,
        input_ids: torch.Tensor,
        **kwargs
    ) -> torch.Tensor:
        """生成文本（简化接口）"""
        input_ids = input_ids.to(self.device)
        return self.generate(input_ids, **kwargs)