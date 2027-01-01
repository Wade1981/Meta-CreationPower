
# -*- coding: utf-8 -*-
"""测试内部纯Python Transformer语义引擎对话功能"""

import sys
import os

# 确保工作目录正确
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 70)
print("ELR-SELLM 内部 Transformer 语义引擎对话测试")
print("=" * 70)

print("\n[1/5] 初始化左脑和语义引擎...")
try:
    from elr_sellm.core.left_brain import get_left_brain
    left_brain = get_left_brain()
    print("  ✓ 左脑初始化成功")
except Exception as e:
    print(f"  ✗ 初始化失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

print("\n[2/5] 检查语义引擎状态...")
status = left_brain.get_semantic_status()
print(f"  ✓ 语义引擎可用: {status['semantic_engine_available']}")
print(f"  ✓ 语义空间大小: {status['semantic_space_size']}")

if not status['semantic_engine_available']:
    print("\n  ✗ 语义引擎不可用，退出测试")
    sys.exit(1)

print("\n" + "=" * 70)
print("内部 Transformer 语义引擎对话测试")
print("=" * 70)
print("说明:")
print("  - 直接输入文本进行对话")
print("  - 输入 'quit' 或 'exit' 退出")
print("  - 输入 'status' 查看状态")
print("=" * 70)
print()

while True:
    try:
        # 获取用户输入
        user_input = input("你 > ").strip()
        
        if not user_input:
            continue
        
        if user_input.lower() in ['quit', 'exit', '退出']:
            print("\n再见！")
            break
        
        if user_input.lower() in ['status', '状态']:
            status = left_brain.get_semantic_status()
            print(f"\n[系统状态]")
            print(f"  语义空间大小: {status['semantic_space_size']}")
            print(f"  聚类数量: {status['clusters_count']}")
            print(f"  注意力权重: {status['attention_weights_count']}")
            continue
        
        # 使用内部 Transformer 引擎生成回复
        print("\n[硅基-Transformer] 正在处理...")
        response = left_brain.chat_with_internal_transformer(
            user_input=user_input,
            show_details=True
        )
        
        # 输出最终回复
        print(f"\n[硅基-Transformer] {response}")
        
        # 同时记录到记忆系统
        if hasattr(left_brain, 'learn_from_conversation'):
            try:
                learn_result = left_brain.learn_from_conversation(
                    user_input=user_input,
                    ai_response=response,
                    topic="测试对话",
                    emotion="neutral"
                )
                print(f"\n[记忆系统] 对话已记录，语义向量维度: {len(learn_result.get('semantic_vector', []))}")
            except Exception as e:
                print(f"\n[记忆系统] 记录失败: {e}")
        
        print("\n" + "-" * 70)
        
    except KeyboardInterrupt:
        print("\n\n再见！")
        break
    except Exception as e:
        print(f"\n错误: {e}")
        import traceback
        traceback.print_exc()
