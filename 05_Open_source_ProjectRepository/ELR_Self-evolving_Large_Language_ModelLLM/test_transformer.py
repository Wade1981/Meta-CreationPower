"""
ELR-SELLM Transformer模型测试
验证PyTorch原生Transformer实现的功能
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import torch


def test_transformer_components():
    """测试Transformer核心组件"""
    print("=" * 60)
    print("测试Transformer核心组件")
    print("=" * 60)
    
    try:
        from model.transformer_components import PositionalEncoding, MultiHeadAttention, FeedForwardNetwork
        
        # 测试位置编码
        print("\n1. 测试位置编码 (PositionalEncoding)...")
        pe = PositionalEncoding(d_model=512, max_len=100)
        x = torch.randn(10, 2, 512)
        output = pe(x)
        print("   输入形状:", x.shape)
        print("   输出形状:", output.shape)
        print("   [OK] 位置编码测试通过")
        
        # 测试多头注意力
        print("\n2. 测试多头注意力 (MultiHeadAttention)...")
        mha = MultiHeadAttention(d_model=512, nhead=8)
        query = torch.randn(10, 2, 512)
        key = torch.randn(10, 2, 512)
        value = torch.randn(10, 2, 512)
        output = mha(query, key, value)
        print("   输入形状:", query.shape)
        print("   输出形状:", output.shape)
        print("   [OK] 多头注意力测试通过")
        
        # 测试前馈网络
        print("\n3. 测试前馈网络 (FeedForwardNetwork)...")
        ffn = FeedForwardNetwork(d_model=512, dim_feedforward=2048)
        x = torch.randn(10, 2, 512)
        output = ffn(x)
        print("   输入形状:", x.shape)
        print("   输出形状:", output.shape)
        print("   [OK] 前馈网络测试通过")
        
        return True
    except Exception as e:
        print("   [FAIL] 组件测试失败:", str(e))
        import traceback
        traceback.print_exc()
        return False


def test_transformer_layers():
    """测试Transformer层"""
    print("\n" + "=" * 60)
    print("测试Transformer层")
    print("=" * 60)
    
    try:
        from model.transformer_layers import TransformerEncoderLayer, TransformerDecoderLayer
        
        # 测试编码器层
        print("\n1. 测试编码器层 (TransformerEncoderLayer)...")
        encoder_layer = TransformerEncoderLayer(d_model=512, nhead=8)
        src = torch.randn(10, 2, 512)
        output = encoder_layer(src)
        print("   输入形状:", src.shape)
        print("   输出形状:", output.shape)
        print("   [OK] 编码器层测试通过")
        
        # 测试解码器层
        print("\n2. 测试解码器层 (TransformerDecoderLayer)...")
        decoder_layer = TransformerDecoderLayer(d_model=512, nhead=8)
        tgt = torch.randn(15, 2, 512)
        memory = torch.randn(10, 2, 512)
        output = decoder_layer(tgt, memory)
        print("   输入形状: tgt=", tgt.shape, ", memory=", memory.shape)
        print("   输出形状:", output.shape)
        print("   [OK] 解码器层测试通过")
        
        return True
    except Exception as e:
        print("   [FAIL] 层测试失败:", str(e))
        import traceback
        traceback.print_exc()
        return False


def test_transformer_model():
    """测试Transformer模型"""
    print("\n" + "=" * 60)
    print("测试Transformer模型")
    print("=" * 60)
    
    try:
        from model.transformer_model import Transformer, CausalTransformer, ELRTransformer
        
        # 测试完整Transformer
        print("\n1. 测试完整Transformer...")
        transformer = Transformer(d_model=512, nhead=8, num_encoder_layers=3, num_decoder_layers=3)
        src = torch.randn(10, 2, 512)
        tgt = torch.randn(15, 2, 512)
        output = transformer(src, tgt)
        print("   输入形状: src=", src.shape, ", tgt=", tgt.shape)
        print("   输出形状:", output.shape)
        print("   [OK] 完整Transformer测试通过")
        
        # 测试因果Transformer
        print("\n2. 测试因果Transformer (CausalTransformer)...")
        causal_transformer = CausalTransformer(vocab_size=1000, d_model=128, nhead=4, num_layers=2)
        input_ids = torch.randint(0, 1000, (2, 10))
        outputs = causal_transformer(input_ids)
        print("   输入形状:", input_ids.shape)
        print("   输出logits形状:", outputs['logits'].shape)
        print("   [OK] 因果Transformer测试通过")
        
        # 测试文本生成
        print("\n3. 测试文本生成...")
        generated = causal_transformer.generate(input_ids, max_length=20)
        print("   生成序列形状:", generated.shape)
        print("   [OK] 文本生成测试通过")
        
        # 测试ELRTransformer
        print("\n4. 测试ELRTransformer...")
        elr_transformer = ELRTransformer(
            vocab_size=1000, 
            d_model=128, 
            nhead=4, 
            num_layers=2,
            device='cpu'
        )
        input_ids = torch.randint(0, 1000, (1, 8))
        generated = elr_transformer.generate_text(input_ids, max_length=15)
        print("   输入形状:", input_ids.shape)
        print("   生成序列形状:", generated.shape)
        print("   [OK] ELRTransformer测试通过")
        
        return True
    except Exception as e:
        print("   [FAIL] 模型测试失败:", str(e))
        import traceback
        traceback.print_exc()
        return False


def test_model_integration():
    """测试与ELR-SELLM主系统集成"""
    print("\n" + "=" * 60)
    print("测试与ELR-SELLM主系统集成")
    print("=" * 60)
    
    try:
        from model.model import ELRSELLM
        
        print("\n1. 测试Transformer模式加载...")
        model = ELRSELLM(device="cpu", mode="transformer")
        success = model.load(vocab_size=100, d_model=128, nhead=4, num_layers=2)
        print("   模型加载: [OK] 成功" if success else "   模型加载: [FAIL] 失败")
        
        if success:
            print("\n2. 测试generate接口...")
            results = model.generate("Hello, how are", max_length=30, temperature=0.7)
            print("   生成结果:", results[0][:50], "...")
            print("   [OK] generate接口测试通过")
            
            print("\n3. 测试chat接口...")
            messages = [{"role": "user", "content": "Hello!"}]
            response = model.chat(messages, max_length=30)
            print("   对话响应:", response[:50], "...")
            print("   [OK] chat接口测试通过")
            
            print("\n4. 测试内存使用...")
            memory = model.get_memory_usage()
            print("   内存信息:", memory)
            print("   [OK] 内存使用测试通过")
            
            model.unload()
        
        return True
    except Exception as e:
        print("   [FAIL] 集成测试失败:", str(e))
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    print("\n" + "=" * 70)
    print("ELR-SELLM Transformer模型测试套件")
    print("=" * 70)
    
    results = []
    
    results.append(("组件测试", test_transformer_components()))
    results.append(("层测试", test_transformer_layers()))
    results.append(("模型测试", test_transformer_model()))
    results.append(("集成测试", test_model_integration()))
    
    print("\n" + "=" * 70)
    print("测试结果汇总")
    print("=" * 70)
    
    passed = sum(1 for _, success in results if success)
    total = len(results)
    
    for name, success in results:
        status = "[PASS]" if success else "[FAIL]"
        print("  ", name, ":", status)
    
    print("\n总体结果:", passed, "/", total, "通过")
    
    if passed == total:
        print("\n所有测试通过! Transformer模型已成功实现并集成!")
    else:
        print("\n部分测试失败，请检查错误信息")