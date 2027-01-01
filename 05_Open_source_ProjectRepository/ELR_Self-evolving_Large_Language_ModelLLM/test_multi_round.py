#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试多轮对话学习机制
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_multi_round_learning():
    """测试多轮对话学习"""
    from elr_sellm.core.left_brain import get_left_brain
    from elr_sellm.core.capability_manager import get_global_capability_manager
    
    print("=" * 60)
    print("测试多轮对话学习机制")
    print("=" * 60)
    
    # 初始化能力管理器并装载Qwen模型
    cm = get_global_capability_manager()
    
    # 获取预配置模型列表并装载
    preconfigured = cm.get_preconfigured_models()
    qwen_models = [m for m in preconfigured if 'qwen' in m['model_id'].lower()]
    
    if qwen_models:
        qwen_model = qwen_models[0]
        print(f"装载Qwen模型: {qwen_model['model_id']}")
        cm.load_model(qwen_model['model_id'])
    
    # 初始化左脑
    brain = get_left_brain()
    
    # 测试多轮学习对话
    test_inputs = [
        "什么是机器学习？",
        "什么是深度学习？与机器学习有什么区别？"
    ]
    
    for user_input in test_inputs:
        print(f"\n用户输入: {user_input}")
        print("-" * 40)
        
        # 启动多轮学习对话
        response = brain.start_learning_conversation(user_input, max_rounds=2)
        
        print(f"\n最终回复: {response}")
        print("=" * 60)

if __name__ == "__main__":
    test_multi_round_learning()