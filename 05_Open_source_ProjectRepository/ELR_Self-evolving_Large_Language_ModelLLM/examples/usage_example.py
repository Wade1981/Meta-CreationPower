#!/usr/bin/env python3
"""
ELR 自迭代语言模型使用示例
"""

import sys
import os

# 添加项目根目录到路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from model.model import ELRSELLM
from iteration.self_iteration import SelfIteration

def main():
    """
    主函数
    """
    print("=== ELR 自迭代语言模型使用示例 ===")
    
    # 1. 初始化模型
    print("\n1. 初始化模型...")
    model = ELRSELLM()
    print(f"模型信息: {model.get_model_info()}")
    
    # 2. 测试模型生成
    print("\n2. 测试模型生成...")
    prompts = [
        "ELR 是什么?",
        "如何使用 ELR?",
        "ELR 支持哪些编程语言?"
    ]
    
    for prompt in prompts:
        print(f"\n输入: {prompt}")
        response = model.generate(prompt, max_length=100)
        print(f"输出: {response}")
    
    # 3. 初始化自迭代机制
    print("\n3. 初始化自迭代机制...")
    iteration = SelfIteration()
    
    # 4. 添加反馈
    print("\n4. 添加反馈...")
    feedbacks = [
        ("ELR 是什么?", "ELR 是启蒙灯塔运行时", 5, "回答准确"),
        ("如何使用 ELR?", "你可以通过命令行使用 ELR", 3, "回答不够详细"),
        ("ELR 支持哪些编程语言?", "ELR 支持多种编程语言", 4, "回答简洁明了")
    ]
    
    for prompt, response, rating, comment in feedbacks:
        iteration.add_feedback(prompt, response, rating, comment)
        print(f"添加反馈: 评分={rating}, 评论={comment}")
    
    # 5. 分析反馈
    print("\n5. 分析反馈...")
    analysis = iteration.analyze_feedback()
    print(f"反馈分析: {analysis}")
    
    # 6. 生成优化计划
    print("\n6. 生成优化计划...")
    plan = iteration.generate_optimization_plan()
    print(f"优化计划: {plan}")
    
    # 7. 记录迭代
    print("\n7. 记录迭代...")
    iteration.record_iteration(
        {"accuracy": "提高了回答的准确性", "speed": "优化了推理速度"},
        {"inference_time": "0.5s", "accuracy": "85%", "memory_usage": "1.5GB"}
    )
    
    # 8. 获取迭代历史
    print("\n8. 获取迭代历史...")
    history = iteration.get_iteration_history()
    print(f"迭代历史: {history}")
    
    print("\n=== 示例完成 ===")

if __name__ == "__main__":
    main()