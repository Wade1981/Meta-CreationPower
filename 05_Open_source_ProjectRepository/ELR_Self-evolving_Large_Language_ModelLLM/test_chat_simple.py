#!/usr/bin/env python3
# 直接测试原生模式的聊天功能 - 学习版！
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 60)
print("ELR-SELLM - 原生模式 学习版")
print("=" * 60)

print("\n📚 工作原理说明：")
print("  - 当前模式：基于规则+关键词匹配（IF-ELSE）")
print("  - 不是神经网络，但会从对话中学习！")
print("  - 输入 'info' 查看学习状态")
print("  - 输入 'quit' 或 'exit' 退出\n")

# 直接导入原生模型
from model.native_model import get_default_chat_model

print("正在初始化...")
chat = get_default_chat_model()
print("初始化完成！\n")

print("=" * 60)
print("开始对话！")
print("-" * 60)

while True:
    try:
        user_input = input("\n你: ").strip()
        
        if user_input.lower() in ['quit', 'exit']:
            print("\n再见！期待下次和你聊天！")
            break
        
        if user_input.lower() == 'info':
            # 显示学习信息
            print(f"\n📊 ELR-SELLM 学习状态：")
            print(f"   对话历史数: {len(chat.conversation_memory)}")
            print(f"   学习到的回复: {len(chat.learned_responses)}")
            print(f"   工作方式: 规则匹配 + 对话记忆")
            continue
        
        if not user_input:
            continue
        
        response = chat.chat(user_input)
        print(f"\nELR: {response}")
        
    except KeyboardInterrupt:
        print("\n\n再见！期待下次和你聊天！")
        break
    except Exception as e:
        print(f"\n错误: {e}")
