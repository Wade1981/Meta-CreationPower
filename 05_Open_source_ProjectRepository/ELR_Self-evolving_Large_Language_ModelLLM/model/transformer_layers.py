"""
ELR-SELLM Transformer编码器和解码器层
基于PyTorch实现现代化Transformer架构
"""

try:
    import torch
    import torch.nn as nn
    TORCH_AVAILABLE = True
except (ImportError, OSError) as e:
    torch = None
    nn = None
    TORCH_AVAILABLE = False
    print(f"[Transformer层] torch不可用: {e}")

if TORCH_AVAILABLE:
    from .transformer_components import MultiHeadAttention, FeedForwardNetwork


class TransformerEncoderLayer(nn.Module):
    """
    Transformer编码器层
    包含：多头注意力 + 前馈网络 + 残差连接 + 层归一化
    """
    
    def __init__(
        self,
        d_model: int,
        nhead: int,
        dim_feedforward: int = 2048,
        dropout: float = 0.1,
        norm_first: bool = False
    ):
        super().__init__()
        self.self_attn = MultiHeadAttention(d_model, nhead, dropout)
        self.feed_forward = FeedForwardNetwork(d_model, dim_feedforward, dropout)
        
        # 层归一化
        self.norm1 = nn.LayerNorm(d_model)
        self.norm2 = nn.LayerNorm(d_model)
        
        # dropout层
        self.dropout1 = nn.Dropout(dropout)
        self.dropout2 = nn.Dropout(dropout)
        
        self.norm_first = norm_first
    
    def forward(
        self,
        src: torch.Tensor,
        src_mask: torch.Tensor = None,
        src_key_padding_mask: torch.Tensor = None
    ) -> torch.Tensor:
        """
        Args:
            src: [seq_len, batch_size, d_model]
            src_mask: [seq_len, seq_len] 注意力掩码
            src_key_padding_mask: [batch_size, seq_len] padding掩码
        
        Returns:
            output: [seq_len, batch_size, d_model]
        """
        if self.norm_first:
            # 预归一化模式
            x = src
            x = x + self._sa_block(self.norm1(x), src_mask, src_key_padding_mask)
            x = x + self._ff_block(self.norm2(x))
            return x
        else:
            # 后归一化模式（原始Transformer）
            x = src
            x = self.norm1(x + self._sa_block(x, src_mask, src_key_padding_mask))
            x = self.norm2(x + self._ff_block(x))
            return x
    
    def _sa_block(
        self,
        x: torch.Tensor,
        attn_mask: torch.Tensor,
        key_padding_mask: torch.Tensor
    ) -> torch.Tensor:
        """自注意力子块"""
        x = self.self_attn(
            query=x,
            key=x,
            value=x,
            attn_mask=attn_mask,
            key_padding_mask=key_padding_mask
        )
        return self.dropout1(x)
    
    def _ff_block(self, x: torch.Tensor) -> torch.Tensor:
        """前馈网络子块"""
        x = self.feed_forward(x)
        return self.dropout2(x)


class TransformerDecoderLayer(nn.Module):
    """
    Transformer解码器层
    包含：自注意力 + 编码器-解码器注意力 + 前馈网络 + 残差连接 + 层归一化
    """
    
    def __init__(
        self,
        d_model: int,
        nhead: int,
        dim_feedforward: int = 2048,
        dropout: float = 0.1,
        norm_first: bool = False
    ):
        super().__init__()
        self.self_attn = MultiHeadAttention(d_model, nhead, dropout)
        self.cross_attn = MultiHeadAttention(d_model, nhead, dropout)
        self.feed_forward = FeedForwardNetwork(d_model, dim_feedforward, dropout)
        
        # 层归一化
        self.norm1 = nn.LayerNorm(d_model)
        self.norm2 = nn.LayerNorm(d_model)
        self.norm3 = nn.LayerNorm(d_model)
        
        # dropout层
        self.dropout1 = nn.Dropout(dropout)
        self.dropout2 = nn.Dropout(dropout)
        self.dropout3 = nn.Dropout(dropout)
        
        self.norm_first = norm_first
    
    def forward(
        self,
        tgt: torch.Tensor,
        memory: torch.Tensor,
        tgt_mask: torch.Tensor = None,
        memory_mask: torch.Tensor = None,
        tgt_key_padding_mask: torch.Tensor = None,
        memory_key_padding_mask: torch.Tensor = None
    ) -> torch.Tensor:
        """
        Args:
            tgt: [tgt_len, batch_size, d_model] - 解码器输入
            memory: [src_len, batch_size, d_model] - 编码器输出
            tgt_mask: [tgt_len, tgt_len] - 解码器自注意力掩码
            memory_mask: [tgt_len, src_len] - 编码器-解码器注意力掩码
            tgt_key_padding_mask: [batch_size, tgt_len] - 解码器padding掩码
            memory_key_padding_mask: [batch_size, src_len] - 编码器padding掩码
        
        Returns:
            output: [tgt_len, batch_size, d_model]
        """
        if self.norm_first:
            # 预归一化模式
            x = tgt
            x = x + self._sa_block(self.norm1(x), tgt_mask, tgt_key_padding_mask)
            x = x + self._mha_block(self.norm2(x), memory, memory_mask, memory_key_padding_mask)
            x = x + self._ff_block(self.norm3(x))
            return x
        else:
            # 后归一化模式（原始Transformer）
            x = tgt
            x = self.norm1(x + self._sa_block(x, tgt_mask, tgt_key_padding_mask))
            x = self.norm2(x + self._mha_block(x, memory, memory_mask, memory_key_padding_mask))
            x = self.norm3(x + self._ff_block(x))
            return x
    
    def _sa_block(
        self,
        x: torch.Tensor,
        attn_mask: torch.Tensor,
        key_padding_mask: torch.Tensor
    ) -> torch.Tensor:
        """解码器自注意力子块"""
        x = self.self_attn(
            query=x,
            key=x,
            value=x,
            attn_mask=attn_mask,
            key_padding_mask=key_padding_mask
        )
        return self.dropout1(x)
    
    def _mha_block(
        self,
        x: torch.Tensor,
        memory: torch.Tensor,
        attn_mask: torch.Tensor,
        key_padding_mask: torch.Tensor
    ) -> torch.Tensor:
        """编码器-解码器交叉注意力子块"""
        x = self.cross_attn(
            query=x,
            key=memory,
            value=memory,
            attn_mask=attn_mask,
            key_padding_mask=key_padding_mask
        )
        return self.dropout2(x)
    
    def _ff_block(self, x: torch.Tensor) -> torch.Tensor:
        """前馈网络子块"""
        x = self.feed_forward(x)
        return self.dropout3(x)


class TransformerEncoder(nn.Module):
    """
    Transformer编码器
    由多个编码器层堆叠而成
    """
    
    def __init__(
        self,
        encoder_layer: TransformerEncoderLayer,
        num_layers: int,
        norm: nn.Module = None
    ):
        super().__init__()
        self.layers = nn.ModuleList([encoder_layer for _ in range(num_layers)])
        self.num_layers = num_layers
        self.norm = norm
    
    def forward(
        self,
        src: torch.Tensor,
        mask: torch.Tensor = None,
        src_key_padding_mask: torch.Tensor = None
    ) -> torch.Tensor:
        """
        Args:
            src: [seq_len, batch_size, d_model]
            mask: [seq_len, seq_len]
            src_key_padding_mask: [batch_size, seq_len]
        
        Returns:
            output: [seq_len, batch_size, d_model]
        """
        output = src
        
        for layer in self.layers:
            output = layer(output, src_mask=mask, src_key_padding_mask=src_key_padding_mask)
        
        if self.norm is not None:
            output = self.norm(output)
        
        return output


class TransformerDecoder(nn.Module):
    """
    Transformer解码器
    由多个解码器层堆叠而成
    """
    
    def __init__(
        self,
        decoder_layer: TransformerDecoderLayer,
        num_layers: int,
        norm: nn.Module = None
    ):
        super().__init__()
        self.layers = nn.ModuleList([decoder_layer for _ in range(num_layers)])
        self.num_layers = num_layers
        self.norm = norm
    
    def forward(
        self,
        tgt: torch.Tensor,
        memory: torch.Tensor,
        tgt_mask: torch.Tensor = None,
        memory_mask: torch.Tensor = None,
        tgt_key_padding_mask: torch.Tensor = None,
        memory_key_padding_mask: torch.Tensor = None
    ) -> torch.Tensor:
        """
        Args:
            tgt: [tgt_len, batch_size, d_model]
            memory: [src_len, batch_size, d_model]
            tgt_mask: [tgt_len, tgt_len]
            memory_mask: [tgt_len, src_len]
            tgt_key_padding_mask: [batch_size, tgt_len]
            memory_key_padding_mask: [batch_size, src_len]
        
        Returns:
            output: [tgt_len, batch_size, d_model]
        """
        output = tgt
        
        for layer in self.layers:
            output = layer(
                output,
                memory,
                tgt_mask=tgt_mask,
                memory_mask=memory_mask,
                tgt_key_padding_mask=tgt_key_padding_mask,
                memory_key_padding_mask=memory_key_padding_mask
            )
        
        if self.norm is not None:
            output = self.norm(output)
        
        return output