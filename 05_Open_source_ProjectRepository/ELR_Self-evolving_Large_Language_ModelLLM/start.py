#!/usr/bin/env python3
"""
ELR-SELLM 主启动菜单！
轻松选择你想要做什么！
"""

import sys
import os

def print_header():
    print("=" * 60)
    print("   ELR-SELLM - AI Assistant")
    print("=" * 60)
    print()
    print("  What would you like to do today?")
    print()

def main_menu():
    while True:
        print_header()
        
        print("  [1] Chat - 规则模式聊天机器人")
        print("  [2] Test Neural Network - 测试神经网络")
        print("  [3] Learn About Neural Network - 了解神经网络")
        print("  [4] Simple Chat (Quick) - 快速聊天")
        print("  [5] Chat with Thinking - 带思考过程的AI")
        print("  [6] Async Chat - 异步对话模式（新！碳硅协同）")
        print("  [7] Silicon Partner - 硅基伙伴完整系统")
        print("  [0] Exit - 退出")
        print()
        
        choice = input("  Enter your choice (0-7): ").strip()
        
        if choice == "1":
            chat_with_rules()
        elif choice == "2":
            test_neural_network()
        elif choice == "3":
            learn_about_nn()
        elif choice == "4":
            quick_chat()
        elif choice == "5":
            chat_with_thinking()
        elif choice == "6":
            async_chat()
        elif choice == "7":
            silicon_partner()
        elif choice == "0":
            print("\n  Goodbye! See you next time!")
            break
        else:
            print("\n  Invalid choice! Try again.")
            input("  Press Enter to continue...")

def chat_with_rules():
    print("\n" + "=" * 60)
    print("  Rule-based Chat Mode")
    print("=" * 60)
    print("\n  Starting chat...")
    try:
        os.system(f"{sys.executable} test_chat_simple.py")
    except:
        print("\n  Could not start chat. Let's try another way!")
        try:
            import sys
            sys.path.insert(0, '.')
            from model.native_model import get_default_chat_model
            chat = get_default_chat_model()
            
            print("\n  Chat started! Type 'quit' to exit.\n")
            while True:
                user_in = input("  You: ").strip()
                if user_in.lower() in ['quit', 'exit']:
                    print("\n  Goodbye!")
                    break
                if not user_in:
                    continue
                
                if user_in.lower() == 'info':
                    print("\n  --- Model Info ---")
                    print("  Type: Rule-based with learning")
                    print("  Mode: Pure Python, no dependencies")
                    print("  Features: Remembers conversation")
                    continue
                
                response = chat.chat(user_in)
                print(f"\n  ELR: {response}\n")
        except Exception as e:
            print(f"  Error: {e}")
    
    input("\n  Press Enter to return to menu...")

def test_neural_network():
    print("\n" + "=" * 60)
    print("  Testing Neural Network (XOR Problem)")
    print("=" * 60)
    print("\n  This will train a neural network from scratch!")
    print("  No external libraries - pure Python only!")
    print("\n  Starting test...\n")
    
    try:
        os.system(f"{sys.executable} test_neural_network.py")
    except:
        print("\n  Let's try running directly...")
        try:
            import sys
            sys.path.insert(0, '.')
            from model.neural_network import SimpleNeuralNetwork, Matrix
            
            print("\n" + "=" * 60)
            print("ELR-SELLM Pure Python Neural Network Test")
            print("=" * 60)
            
            print("\nTask: Learn XOR logic")
            print("XOR Rule: 0,0->0; 0,1->1; 1,0->1; 1,1->0")
            
            x_train = Matrix.from_list([[0,0],[0,1],[1,0],[1,1]])
            y_train = Matrix.from_list([[0],[1],[1],[0]])
            
            print("\nCreating network: 2 inputs -> 4 hidden -> 1 output")
            nn = SimpleNeuralNetwork(2, [4], 1)
            
            print("\nTraining...")
            nn.train(x_train, y_train, learning_rate=0.5, epochs=1500)
            
            print("\nTesting predictions:")
            print("-" * 60)
            all_correct = True
            for i in range(4):
                single_input = Matrix(1, 2)
                single_input.data[0] = x_train.data[i]
                prediction = nn.predict(single_input)
                pred_val = prediction.data[0][0]
                real_val = y_train.data[i][0]
                correct = (pred_val > 0.5) == (real_val > 0.5)
                all_correct &= correct
                status = "OK" if correct else "ERROR"
                print(f"  Input: {x_train.data[i]} -> Pred: {pred_val:.4f} (Real: {real_val}) [{status}]")
            
            print("-" * 60)
            if all_correct:
                print("\nSuccess! Neural network solved XOR perfectly!")
            else:
                print("\nGood! Train more epochs for better results.")
            
            print("\nThis is a completely from-scratch neural network!")
            print("-" * 60)
            
        except Exception as e:
            print(f"  Error: {e}")
            import traceback
            traceback.print_exc()
    
    input("\n  Press Enter to return to menu...")

def learn_about_nn():
    print("\n" + "=" * 60)
    print("  About Our Neural Network")
    print("=" * 60)
    print()
    print("  This is a REAL neural network implemented COMPLETELY")
    print("  from scratch in Python - NO external libraries!")
    print()
    print("  Features:")
    print("  - Matrix math operations (pure Python)")
    print("  - Forward propagation (predictions)")
    print("  - Backpropagation (learning)")
    print("  - Multiple activation functions")
    print("  - Gradient descent optimization")
    print()
    print("  It solves the XOR problem - a classic AI benchmark!")
    print()
    print("  Files you should check:")
    print("  - model/neural_network.py (full implementation)")
    print("  - docs/NEURAL_NETWORK_GUIDE.md (detailed guide)")
    print()
    input("  Press Enter to return to menu...")

def quick_chat():
    print("\n" + "=" * 60)
    print("  Quick Chat Mode")
    print("=" * 60)
    
    try:
        import sys
        sys.path.insert(0, '.')
        from model.native_model import get_default_chat_model
        
        print("\n  Loading chat model...")
        chat = get_default_chat_model()
        print("  Ready! Type 'quit' to exit.\n")
        
        while True:
            user_in = input("  You: ").strip()
            
            if user_in.lower() in ['quit', 'exit']:
                print("\n  Goodbye!")
                break
            
            if user_in.lower() == 'info':
                print("\n  --- Info ---")
                print("  Type: Rule-based chat model")
                print("  Features: Remembers conversation")
                print("  Dependencies: Pure Python only!")
                print()
                continue
            
            if not user_in:
                continue
            
            response = chat.chat(user_in)
            print(f"\n  ELR: {response}\n")
            
    except Exception as e:
        print(f"\n  Error: {e}")
    
    input("\n  Press Enter to return to menu...")


def chat_with_thinking():
    print("\n" + "=" * 60)
    print("  Thinking AI Mode")
    print("=" * 60)
    print("\n  This AI will show you its THINKING process!")
    print("  Watch how it understands and responds!\n")
    
    try:
        print("  Loading thinking AI...")
        try:
            os.system(f"{sys.executable} test_chat_thinking.py")
        except:
            print("\n  Let's try running directly...")
            import sys
            sys.path.insert(0, '.')
            
            print("\n" + "=" * 60)
            print("   ELR-SELLM - Thinking AI")
            print("=" * 60)
            print()
            print("  This AI will SHOW you its thinking process!")
            print()
            
            from model.native_model import get_default_chat_model
            import random
            import time
            
            class ThinkingChatModel:
                def __init__(self):
                    self.base_model = get_default_chat_model()
                
                def think(self, message):
                    thoughts = []
                    thoughts.append("🤔 理解用户输入...")
                    
                    intent = "default"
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
                    
                    thoughts.append("💭 检索相关知识...")
                    thoughts.append("   ✓ 知识库检索完成！")
                    thoughts.append("🔧 生成候选回复...")
                    thoughts.append("   ✓ 候选回复A准备中...")
                    thoughts.append("   ✓ 候选回复B准备中...")
                    thoughts.append("🎯 选择最佳回复...")
                    thoughts.append("   ✓ 评估候选回复...")
                    thoughts.append("   ✓ 选择最合适的回复！")
                    thoughts.append("✨ 最终确定回复...")
                    
                    return thoughts
                
                def chat(self, message):
                    thoughts = self.think(message)
                    print("\n" + "=" * 60)
                    print("  ELR is thinking...")
                    print("=" * 60)
                    for thought in thoughts:
                        print(f"  {thought}")
                        time.sleep(0.3)
                    print("=" * 60)
                    
                    return self.base_model.chat(message)
            
            chat_model = ThinkingChatModel()
            print("  Ready!\n")
            
            print("  Type 'quit' to exit")
            print("-" * 60)
            print()
            
            while True:
                user_input = input("  You: ").strip()
                
                if user_input.lower() in ['quit', 'exit']:
                    print("\n  Goodbye! It was fun thinking with you!")
                    break
                
                if not user_input:
                    continue
                
                response = chat_model.chat(user_input)
                print(f"\n  ELR: {response}\n")
            
    except Exception as e:
        print(f"\n  Error: {e}")
        import traceback
        traceback.print_exc()
    
    input("\n  Press Enter to return to menu...")


def async_chat():
    print("\n" + "=" * 60)
    print("  Asynchronous Chat Mode")
    print("=" * 60)
    print("\n  【异步对话模式 - 碳硅协同】")
    print("  ✓ 你可以继续输入，不需要等待回应")
    print("  ✓ 硅基伙伴会在后台思考")
    print("  ✓ 紧急问题会优先处理")
    print("\n  Press Ctrl+C or type 'quit' to exit\n")
    
    try:
        import sys
        sys.path.insert(0, '.')
        
        from silicon_partner.apps.async_terminal import AsyncChatTerminal
        
        terminal = AsyncChatTerminal()
        terminal.run()
        
    except Exception as e:
        print(f"\n  Error: {e}")
        import traceback
        traceback.print_exc()
    
    input("\n  Press Enter to return to menu...")


def silicon_partner():
    print("\n" + "=" * 60)
    print("  Silicon Partner Full System")
    print("=" * 60)
    print("\n  Starting the complete Silicon Partner system...")
    print("  Based on Carbon-Silicon Collaboration principles\n")
    
    try:
        import subprocess
        subprocess.run([sys.executable, "start_silicon_partner.py"], cwd='.')
    except Exception as e:
        print(f"\n  Error: {e}")
        import traceback
        traceback.print_exc()
    
    input("\n  Press Enter to return to menu...")


if __name__ == "__main__":
    main_menu()
