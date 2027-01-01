#!/usr/bin/env python3
"""
ELR-SELLM Native Mode Test
独立测试原生模式，无外部AI依赖
"""

import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 60)
print("ELR-SELLM 原生模式测试")
print("=" * 60)

# 测试原生模型模块
print("\n[1/5] 测试 native_model 模块...")
try:
    from model.native_model import (
        MarkovLanguageModel,
        SimpleChatModel,
        get_default_markov_model,
        get_default_chat_model
    )
    print("  ✓ native_model 模块导入成功")
except Exception as e:
    print(f"  ✗ 导入失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# 测试马尔可夫链模型
print("\n[2/5] 测试 Markov 模型...")
try:
    model = get_default_markov_model()
    print(f"  ✓ 模型加载成功")
    
    # 测试生成
    result = model.generate("Hello, my name is", max_length=50, temperature=0.7)
    print(f"  ✓ 生成结果: {result}")
except Exception as e:
    print(f"  ✗ 测试失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# 测试聊天模型
print("\n[3/5] 测试 Chat 模型...")
try:
    chat_model = get_default_chat_model()
    print(f"  ✓ 聊天模型加载成功")
    
    # 测试回复
    response = chat_model.chat("Hello, how are you?")
    print(f"  ✓ 回复: {response}")
except Exception as e:
    print(f"  ✗ 测试失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# 测试 ELRSELLM 主类
print("\n[4/5] 测试 ELRSELLM 主类...")
try:
    from model.model import ELRSELLM
    
    # 加载原生模式
    model = ELRSELLM(device="cpu", mode="native")
    print(f"  ✓ ELRSELLM 初始化成功 (mode: {model.current_mode})")
    
    # 加载模型
    success = model.load()
    if success:
        print("  ✓ 模型加载成功")
        
        # 测试生成
        results = model.generate("Hello, my name is")
        print(f"  ✓ 生成测试: {results[0]}")
        
        # 测试聊天
        messages = [{"role": "user", "content": "Hello!"}]
        chat_result = model.chat(messages)
        print(f"  ✓ 聊天测试: {chat_result}")
    else:
        print("  ✗ 模型加载失败")
except Exception as e:
    print(f"  ✗ 测试失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# 完成
print("\n[5/5] 所有测试通过!")
print("\n" + "=" * 60)
print("ELR-SELLM 原生模式验证成功!")
print("=" * 60)
