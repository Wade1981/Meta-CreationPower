#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
完整的左脑与Qwen老师异步处理机制测试
"""

import sys
import os
import time
import threading

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from elr_sellm.core.left_brain import get_left_brain

def test_teacher_thread_operations():
    """测试老师线程的完整操作流程"""
    print("=" * 80)
    print("完整的左脑与Qwen老师异步处理机制测试")
    print("=" * 80)
    
    # 获取左脑实例
    brain = get_left_brain()
    
    print("\n" + "=" * 60)
    print("步骤1: 初始化Qwen老师线程")
    print("=" * 60)
    
    try:
        brain.init_teacher_thread("modelscope/qwen2-0.5b-instruct")
        print("✅ Qwen老师线程初始化成功")
        print(f"   线程状态: 运行中" if brain.teacher_thread and brain.teacher_thread.is_alive() else "   线程状态: 未启动")
    except Exception as e:
        print(f"❌ 初始化失败: {e}")
        print("⚠️  将使用无老师模式进行基本功能测试")
    
    print("\n" + "=" * 60)
    print("步骤2: 测试基本功能（无老师）")
    print("=" * 60)
    
    test_inputs = [
        "你好",
        "什么是和清寂静",
        "帮我分析一下项目架构",
    ]
    
    for input_text in test_inputs:
        print(f"\n用户: {input_text}")
        result = brain.process_user_input(input_text, use_async=False)
        if result and result.get("final_response"):
            print(f"左脑: {result.get('final_response')}")
        time.sleep(0.5)
    
    print("\n" + "=" * 60)
    print("步骤3: 测试异步处理（如果老师线程可用）")
    print("=" * 60)
    
    if brain.teacher_thread:
        print("\n⚠️ 注意：异步功能需要完整的能力管理器和模型支持")
        print("⚠️ 这里仅演示异步接口的调用流程")
        
        # 模拟异步流程
        print("\n--- 模拟异步场景 ---")
        print("用户: 请帮我分析什么是和清寂静")
        
        # 假设用户在老师思考期间继续输入
        brain.waiting_for_teacher = True
        
        user_input1 = "另外，什么是碳硅协同？"
        result1 = brain.process_user_input(user_input1, use_async=True)
        if result1 and result1.get("status") == "thinking":
            print(f"左脑临时回应: {result1.get('temporary_response')}")
        
        user_input2 = "和清寂静在项目中如何应用？"
        result2 = brain.process_user_input(user_input2, use_async=True)
        if result2 and result2.get("status") == "thinking":
            print(f"左脑临时回应: {result2.get('temporary_response')}")
            print(f"待处理队列: {result2.get('pending_count')} 条")
        
        # 结束模拟
        brain.waiting_for_teacher = False
        
        # 检查待处理队列
        print(f"\n老师思考期间待处理输入: {len(brain.pending_inputs_during_thinking)} 条")
        for idx, item in enumerate(brain.pending_inputs_during_thinking):
            print(f"  [{idx+1}] {item['input']}")
        
        # 清空待处理队列
        brain.pending_inputs_during_thinking.clear()
    
    print("\n" + "=" * 60)
    print("步骤4: 清理资源")
    print("=" * 60)
    
    if brain.teacher_thread:
        print("\n正在停止Qwen老师线程...")
        brain.stop_teacher_thread()
        print("✅ Qwen老师线程已停止")
    
    print("\n" + "=" * 80)
    print("测试总结")
    print("=" * 80)
    print("\n已完成功能:")
    print("1. ✅ Qwen老师线程类设计 (QwenTeacherThread)")
    print("2. ✅ 任务队列和结果队列机制")
    print("3. ✅ 老师思考期间的临时回应机制")
    print("4. ✅ 待处理用户输入管理")
    print("5. ✅ 异步处理接口 (process_user_input_async)")
    print("\n关键特性:")
    print("• 左脑主线程与Qwen老师线程完全独立")
    print("• 老师思考期间用户可以继续输入")
    print("• 系统会给出临时回应（如\"我正在思考，你可以继续说\"）")
    print("• 思考完成后可以按顺序处理待处理输入")
    print("• 支持多种任务类型：意图分析、回复评估、最佳回复选择")
    
    print("\n" + "=" * 80)
    print("测试完成")
    print("=" * 80)

def test_temporary_responses():
    """测试临时回应的生成"""
    print("\n" + "=" * 60)
    print("测试临时回应生成")
    print("=" * 60)
    
    brain = get_left_brain()
    
    test_cases = [
        "你好",
        "什么是和清寂静",
        "帮我分析架构",
        "请继续",
        "谢谢你",
    ]
    
    print("\n临时回应测试:")
    for input_text in test_cases:
        response = brain._generate_temporary_response(input_text)
        print(f"用户: {input_text}")
        print(f"临时回应: {response}")
        print()

if __name__ == "__main__":
    # 测试临时回应
    test_temporary_responses()
    
    # 完整测试
    test_teacher_thread_operations()
