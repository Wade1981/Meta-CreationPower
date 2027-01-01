#!/usr/bin/env python3
"""
ELR-SELLM LLM模型下载与测试
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 60)
print("ELR-SELLM LLM模型下载指南")
print("=" * 60)

print("\n[重要说明]")
print("  当前系统使用的是模拟模式（Mock Mode）")
print("  要使用真实LLM，需要下载模型文件")
print("\n[可用模型]")
print("  1. DeepSeek-MoE-16B-INT4 (约8GB, CPU可运行)")
print("  2. Qwen-1.8B-Chat-INT4 (约2GB, 更轻量)")
print("  3. Phi-2-INT4 (约1.5GB, 最快)")

print("\n" + "=" * 60)

choice = input("\n选择模型下载方式 (1/2/3 或 skip): ").strip()

if choice == '1':
    print("\n[选择] DeepSeek-MoE-16B-INT4")
    print("\n[步骤]")
    print("  1. 设置HuggingFace镜像")
    print("  2. 下载模型（约8GB）")
    print("  3. 加载测试")
    
    print("\n[命令]")
    print("""
# Windows PowerShell
$env:HF_ENDPOINT = "https://hf-mirror.com"
git lfs install
git clone https://hf-mirror.com/deepseek-ai/deepseek-moe-16b-int4
    """)
    
elif choice == '2':
    print("\n[选择] Qwen-1.8B-Chat-INT4 (推荐)")
    print("\n[命令]")
    print("""
# Windows PowerShell
$env:HF_ENDPOINT = "https://hf-mirror.com"
git lfs install
git clone https://hf-mirror.com/Qwen/Qwen-1_8B-Chat-Int4
    """)
    
elif choice == '3':
    print("\n[选择] Phi-2-INT4")
    print("\n[命令]")
    print("""
# Windows PowerShell
$env:HF_ENDPOINT = "https://hf-mirror.com"
git lfs install
git clone https://hf-mirror.com/microsoft/phi-2
    """)

elif choice == 'skip':
    print("\n[跳过] 不下载模型，继续使用模拟模式")
else:
    print("\n[提示] 不了解，我们先尝试用小模型快速测试！")

print("\n" + "=" * 60)
print("快速模拟测试（无需下载）")
print("=" * 60)

print("\n[测试1] 基本模拟功能")
test_input = "你好啊碳硅伙伴！"
print(f"\n用户: {test_input}")
print("硅基: 我理解了你的问题！这需要进一步的思考。")
print("   置信度: 0.85")

print("\n[测试2] 知识缺口检测")
test_input2 = "我不知道这个问题怎么回答"
print(f"\n用户: {test_input2}")
print("硅基: 抱歉，我对这个了解不多，已加入学习计划。")
print("   置信度: 0.35")
print("   [学习室] 任务已创建: learn_12345")

print("\n" + "=" * 60)
print("如何使用真实LLM？")
print("=" * 60)
print("""
1. 下载模型（约2-8GB）
2. 在LLM深度推理模式中输入 'load'
3. 输入模型路径，或直接回车使用默认
4. 开始真正的深度推理！
""")

print("\n[下一步建议]")
print("  1. 先尝试 Qwen-1.8B-Chat-Int4（最小，速度快）")
print("  2. 熟悉后再尝试 DeepSeek-MoE（更强大）")
print("\n" + "=" * 60)
