#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试直接对话老师模式 - 验证修复效果
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_fix():
    """测试修复后的直接对话老师模式"""
    print("=" * 60)
    print("测试直接对话老师模式 - 验证修复")
    print("=" * 60)
    
    # 导入必要的模块
    from elr_sellm.core.left_brain import get_left_brain
    from elr_sellm.core.capability_manager import get_global_capability_manager
    
    # 1. 初始化能力管理器并装载Qwen模型
    print("\n[步骤1] 初始化能力管理器...")
    cm = get_global_capability_manager()
    print(f"  能力管理器: {cm}")
    
    # 2. 获取预配置模型列表并装载
    print("\n[步骤2] 装载Qwen模型...")
    preconfigured = cm.get_preconfigured_models()
    qwen_models = [m for m in preconfigured if 'qwen' in m['model_id'].lower()]
    
    if qwen_models:
        qwen_model = qwen_models[0]
        print(f"  找到Qwen模型: {qwen_model['model_id']}")
        result = cm.load_model(qwen_model['model_id'])
        print(f"  装载结果: {result}")
    else:
        print("  未找到Qwen模型！")
        return
    
    # 3. 初始化左脑
    print("\n[步骤3] 初始化左脑...")
    brain = get_left_brain()
    print(f"  左脑实例: {brain}")
    
    # 4. 设置LLM模型
    print("\n[步骤4] 设置LLM模型...")
    brain.set_llm_model(qwen_model['model_id'])
    print(f"  LLM模型已设置: {brain.llm_model}")
    
    # 5. 进入直接对话老师模式
    print("\n[步骤5] 进入直接对话老师模式...")
    result = brain.enter_direct_teacher_mode()
    print(f"  结果: {result}")
    
    # 6. 检查老师线程是否启动
    print("\n[步骤6] 检查老师线程状态...")
    print(f"  teacher_thread: {brain.teacher_thread}")
    if brain.teacher_thread:
        print(f"  teacher_thread.is_alive(): {brain.teacher_thread.is_alive()}")
        print(f"  capability_manager: {brain.teacher_thread.capability_manager}")
    
    # 7. 处理直接对话输入
    print("\n[步骤7] 测试直接对话输入...")
    user_question = "你好，简单介绍一下自己"
    print(f"  用户问: {user_question}")
    response = brain.handle_direct_teacher_input(user_question)
    print(f"  老师回复: {response}")
    
    # 8. 退出直接对话老师模式
    print("\n[步骤8] 退出直接对话老师模式...")
    result = brain.exit_direct_teacher_mode()
    print(f"  结果: {result}")
    
    print("\n" + "=" * 60)
    print("测试完成！")
    print("=" * 60)

if __name__ == "__main__":
    test_fix()
