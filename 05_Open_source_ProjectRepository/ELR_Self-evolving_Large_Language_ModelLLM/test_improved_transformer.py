
# -*- coding: utf-8 -*-
"""测试改进后的内部Transformer对话引擎"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 70)
print("测试改进后的内部Transformer语义引擎")
print("=" * 70)

try:
    from elr_sellm.core.left_brain import get_left_brain
    
    print("\n正在初始化左脑...")
    left_brain = get_left_brain()
    print("✅ 左脑初始化成功！")
    
    # 测试一些对话
    test_inputs = [
        "晚上好！",
        "你叫什么名字？",
        "今天天气好热啊！",
        "夏天来了，好想吃冰淇淋！",
        "你好，能帮我个忙吗？",
        "我今天好开心！",
        "为什么天会下雨呢？"
    ]
    
    print("\n" + "=" * 70)
    print("开始测试对话...")
    print("=" * 70)
    
    for i, user_input in enumerate(test_inputs, 1):
        print(f"\n【测试 {i}】")
        print(f"你: {user_input}")
        print("-" * 70)
        
        response = left_brain.chat_with_internal_transformer(
            user_input=user_input,
            show_details=True
        )
        
        print(f"硅基: {response}")
        
        # 同时记录到记忆系统
        try:
            learn_result = left_brain.learn_from_conversation(
                user_input=user_input,
                ai_response=response,
                topic="测试对话",
                emotion="neutral"
            )
            print(f"\n💾 对话已记录到语义记忆系统！")
        except Exception as e:
            print(f"\n⚠️  记录失败: {e}")
        
        print("\n" + "=" * 70)
    
    print("\n🎉 测试完成！现在你可以运行完整的测试体验对话了！")
    print("\n提示: 运行 'python test_internal_transformer.py' 进行完整交互式体验")
    
except Exception as e:
    print(f"\n❌ 初始化失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
