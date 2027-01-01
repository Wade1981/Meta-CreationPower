import os
import psutil
import torch
import torch.nn as nn

def get_memory_usage():
    """获取当前进程的内存使用情况"""
    process = psutil.Process(os.getpid())
    mem_info = process.memory_info()
    return {
        'rss': mem_info.rss / (1024 ** 2),  # MB
        'vms': mem_info.vms / (1024 ** 2),  # MB
        'available': psutil.virtual_memory().available / (1024 ** 2)  # MB
    }

def analyze_model_size(model, model_name):
    """分析模型参数数量和内存占用"""
    total_params = 0
    param_sizes = []
    
    for name, param in model.named_parameters():
        param_size = param.numel() * param.element_size() / (1024 ** 2)  # MB
        total_params += param.numel()
        param_sizes.append((name, param_size))
    
    # 按大小排序
    param_sizes.sort(key=lambda x: x[1], reverse=True)
    
    print(f"\n=== {model_name} ===")
    print(f"总参数量: {total_params:,}")
    print(f"总内存占用: {sum(p[1] for p in param_sizes):.2f} MB")
    print("Top 10 最大参数:")
    for name, size in param_sizes[:10]:
        print(f"  {name}: {size:.2f} MB")
    
    return sum(p[1] for p in param_sizes)

def main():
    print("===== 内存分析工具 =====")
    initial_mem = get_memory_usage()
    print(f"初始内存使用: {initial_mem['rss']:.2f} MB")
    print(f"可用内存: {initial_mem['available']:.2f} MB")
    
    # 分析各个模型组件的内存占用
    hidden_dim = 768
    vocab_size = 50000
    num_layers = 6
    num_heads = 12
    
    total_memory = 0
    
    # 1. 词嵌入层
    print("\n--- 词嵌入层 ---")
    embedding = nn.Embedding(vocab_size, hidden_dim)
    emb_mem = analyze_model_size(embedding, "词嵌入层")
    total_memory += emb_mem
    del embedding
    
    # 2. Transformer解码器层
    print("\n--- Transformer解码器层 ---")
    decoder_layer = nn.TransformerDecoderLayer(
        d_model=hidden_dim,
        nhead=num_heads,
        dim_feedforward=hidden_dim * 4,
        batch_first=True
    )
    layer_mem = analyze_model_size(decoder_layer, "单解码器层")
    print(f"6层解码器总内存: {layer_mem * 6:.2f} MB")
    total_memory += layer_mem * 6
    del decoder_layer
    
    # 3. Transformer编码器层
    print("\n--- Transformer编码器层 ---")
    encoder_layer = nn.TransformerEncoderLayer(
        d_model=hidden_dim,
        nhead=num_heads,
        dim_feedforward=hidden_dim * 4,
        batch_first=True
    )
    encoder_mem = analyze_model_size(encoder_layer, "单编码器层")
    print(f"6层编码器总内存: {encoder_mem * 6:.2f} MB")
    total_memory += encoder_mem * 6
    del encoder_layer
    
    # 4. 多层感知机
    print("\n--- 典型MLP层 ---")
    mlp = nn.Sequential(
        nn.Linear(hidden_dim, hidden_dim),
        nn.ReLU(),
        nn.Linear(hidden_dim, hidden_dim)
    )
    mlp_mem = analyze_model_size(mlp, "MLP层")
    print(f"假设有10个MLP层: {mlp_mem * 10:.2f} MB")
    total_memory += mlp_mem * 10
    del mlp
    
    # 5. 多头注意力
    print("\n--- 多头注意力 ---")
    mha = nn.MultiheadAttention(embed_dim=hidden_dim, num_heads=num_heads, batch_first=True)
    mha_mem = analyze_model_size(mha, "多头注意力")
    print(f"假设有5个注意力层: {mha_mem * 5:.2f} MB")
    total_memory += mha_mem * 5
    del mha
    
    # 汇总
    print("\n" + "="*50)
    print(f"估计总模型参数内存: {total_memory:.2f} MB")
    print(f"估计总显存占用(含优化器等): {total_memory * 1.5:.2f} MB")
    print(f"估计峰值内存(含中间张量): {total_memory * 2:.2f} MB")
    
    # 检查实际可用内存
    available_gb = psutil.virtual_memory().available / (1024 ** 3)
    print(f"\n系统可用内存: {available_gb:.2f} GB")
    if available_gb < 8.0:
        print("警告: 可用内存不足8GB，可能无法加载完整模型")
    
    # 检查是否有其他进程占用内存
    print("\n--- 内存占用最高的进程 ---")
    for proc in sorted(psutil.process_iter(['pid', 'name', 'memory_info']), 
                       key=lambda p: p.info['memory_info'].rss, reverse=True)[:5]:
        try:
            mem_mb = proc.info['memory_info'].rss / (1024 ** 2)
            print(f"PID {proc.info['pid']}: {proc.info['name']} - {mem_mb:.2f} MB")
        except:
            pass

if __name__ == "__main__":
    main()
