#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试直接对话老师模式和训练模式切换
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_direct_teacher_mode():
    """测试直接对话老师模式"""
    from elr_sellm.core.left_brain import get_left_brain
    from elr_sellm.core.capability_manager import get_global_capability_manager
    
    print("=" * 60)
    print("测试直接对话老师模式")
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
    
    # 测试1: 检查直接对话请求
    test_input = "请让我和老师对话"
    is_request = brain.check_direct_teacher_request(test_input)
    print(f"\n测试1: 检测直接对话请求")
    print(f"  输入: {test_input}")
    print(f"  检测结果: {is_request}")
    
    # 测试2: 进入直接对话老师模式
    print(f"\n测试2: 进入直接对话老师模式")
    result = brain.enter_direct_teacher_mode()
    print(f"  结果: {result}")
    
    # 测试3: 处理直接对话输入
    print(f"\n测试3: 处理直接对话输入")
    user_question = "什么是机器学习？"
    print(f"  用户问: {user_question}")
    response = brain.handle_direct_teacher_input(user_question)
    print(f"  老师回复: {response}")
    
    # 测试4: 退出直接对话老师模式
    print(f"\n测试4: 退出直接对话老师模式")
    result = brain.exit_direct_teacher_mode()
    print(f"  结果: {result}")
    
    # 测试5: 训练模式切换
    print(f"\n测试5: 进入左脑训练模式")
    result = brain.enter_training_mode('left_brain')
    print(f"  结果: {result}")
    
    print(f"\n测试6: 获取训练状态")
    status = brain.get_training_status()
    print(f"  状态: {status}")
    
    print(f"\n测试7: 退出训练模式")
    result = brain.exit_training_mode()
    print(f"  结果: {result}")
    
    print("\n" + "=" * 60)
    print("测试完成！")

if __name__ == "__main__":
    test_direct_teacher_mode()