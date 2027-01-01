#!/usr/bin/env python3
"""
ELR-SELLM - 具有思考过程的聊天机器人！
模拟AI的思考过程！
"""

import sys
import os
import random
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 60)
print("   ELR-SELLM - Thinking AI")
print("=" * 60)
print()
print("  This AI will SHOW you its thinking process!")
print("  Just like real AI systems!")
print("=" * 60)

from model.native_model import get_default_chat_model

class ThinkingChatModel:
    """
    具有思考过程的聊天模型！
    """
    
    def __init__(self):
        self.base_model = get_default_chat_model()
        self.enable_thinking = True
    
    def thinking_process(self, message):
        """模拟思考过程！"""
        thoughts = []
        
        # Step 1: 理解用户的问题
        thoughts.append("🤔 理解用户输入...")
        if "你好" in message or "哈喽" in message or "嗨" in message:
            thoughts.append("   ✓ 识别到这是一个问候！")
            intent = "greeting"
        elif "你是谁" in message or "名字" in message:
            thoughts.append("   ✓ 识别到用户在问我的身份！")
            intent = "about_self"
        elif "你能" in message or "能力" in message:
            thoughts.append("   ✓ 识别到用户在问我的能力！")
            intent = "capabilities"
        elif "思考" in message or "推理" in message or "神经网络" in message:
            thoughts.append("   ✓ 识别到用户在问技术问题！")
            intent = "ask_reasoning"
        elif "?" in message or "什么" in message or "怎么" in message:
            thoughts.append("   ✓ 识别到这是一个问题！")
            intent = "question"
        else:
            thoughts.append("   ✓ 普通对话！")
            intent = "default"
        
        # Step 2: 回忆相关知识
        thoughts.append("💭 检索相关知识...")
        if intent == "about_self":
            thoughts.append("   ✓ 找到了：关于我自己的介绍！")
        elif intent == "capabilities":
            thoughts.append("   ✓ 找到了：我的能力列表！")
        elif intent == "ask_reasoning":
            thoughts.append("   ✓ 找到了：技术说明文档！")
        else:
            thoughts.append("   ✓ 知识库检索完成！")
        
        # Step 3: 生成候选回复
        thoughts.append("🔧 生成候选回复...")
        thoughts.append("   ✓ 候选回复A准备中...")
        thoughts.append("   ✓ 候选回复B准备中...")
        
        # Step 4: 选择最佳回复
        thoughts.append("🎯 选择最佳回复...")
        thoughts.append("   ✓ 评估候选回复...")
        thoughts.append("   ✓ 选择最合适的回复！")
        
        # Step 5: 最终确定
        thoughts.append("✨ 最终确定回复...")
        
        return thoughts, intent
    
    def chat_with_thinking(self, message):
        """带思考过程的聊天！"""
        
        if self.enable_thinking:
            # 显示思考过程
            thoughts, intent = self.thinking_process(message)
            print("\n" + "=" * 60)
            print("  ELR is thinking...")
            print("=" * 60)
            for thought in thoughts:
                print(f"  {thought}")
                time.sleep(0.3)  # 模拟思考时间
            print("=" * 60)
            print()
        
        # 获取最终回复
        response = self.base_model.chat(message)
        return response


def main():
    print("\n  Loading thinking AI...")
    chat_model = ThinkingChatModel()
    print("  Ready!\n")
    
    print("  Type 'quit' to exit, 'thinking off' to hide thinking")
    print("-" * 60)
    print()
    
    while True:
        try:
            user_input = input("  You: ").strip()
            
            if user_input.lower() in ['quit', 'exit']:
                print("\n  Goodbye! It was fun thinking with you!")
                break
            
            if user_input.lower() == 'thinking off':
                chat_model.enable_thinking = False
                print("\n  ✓ Thinking mode OFF - faster responses!")
                continue
            
            if user_input.lower() == 'thinking on':
                chat_model.enable_thinking = True
                print("\n  ✓ Thinking mode ON - watch my thought process!")
                continue
            
            if user_input.lower() == 'info':
                print("\n  --- Model Info ---")
                print("  Type: Rule-based with THINKING simulation")
                print("  Features: Shows thought process, remembers conversation")
                print("  Dependencies: Pure Python only!")
                print()
                continue
            
            if not user_input:
                continue
            
            response = chat_model.chat_with_thinking(user_input)
            print(f"\n  ELR: {response}\n")
            
        except KeyboardInterrupt:
            print("\n\n  Goodbye!")
            break
        except Exception as e:
            print(f"\n  Error: {e}")


if __name__ == "__main__":
    main()
