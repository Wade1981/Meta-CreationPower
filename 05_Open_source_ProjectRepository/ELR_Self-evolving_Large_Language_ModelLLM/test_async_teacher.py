#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试左脑与Qwen老师的异步处理机制
"""

import sys
import os
import time
import threading

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from elr_sellm.core.left_brain import get_left_brain

def simulate_user_input(brain, delay, message):
    """模拟用户输入"""
    time.sleep(delay)
    print(f"\n===== 用户输入 [{delay}秒后]: {message} =====")
    result = brain.process_user_input(message, use_async=True)
    if result:
        if result.get("status") == "thinking":
            print(f"左脑临时回应: {result.get('temporary_response')}")
        else:
            print(f"左脑回应: {result.get('final_response')}")

def test_async_processing():
    """测试异步处理"""
    print("=" * 80)
    print("测试左脑与Qwen老师的异步处理机制")
    print("=" * 80)
    
    # 获取左脑实例
    brain = get_left_brain()
    
    # 初始化Qwen老师线程
    print("\n--- 初始化Qwen老师线程 ---")
    try:
        brain.init_teacher_thread("modelscope/qwen2-0.5b-instruct")
        print("✅ Qwen老师线程初始化成功")
    except Exception as e:
        print(f"❌ 初始化失败: {e}")
        print("使用无老师模式继续测试...")
    
    print("\n--- 开始测试异步处理 ---")
    
    # 测试场景：用户在老师思考期间继续输入
    try:
        # 第一次输入，触发老师思考
        print("\n--- 测试1: 第一次输入 ---")
        user_input1 = "请帮我分析什么是和清寂静"
        print(f"用户: {user_input1}")
        
        result1 = brain.process_user_input(user_input1)
        if result1.get("status") == "thinking":
            print(f"左脑临时回应: {result1.get('temporary_response')}")
        else:
            print(f"左脑回应: {result1.get('final_response')}")
        
        # 模拟在老师思考期间继续输入
        print("\n--- 测试2: 老师思考期间的用户输入 ---")
        user_input2 = "另外，什么是碳硅协同？"
        result2 = brain.process_user_input(user_input2, use_async=True)
        
        if result2:
            if result2.get("status") == "thinking":
                print(f"左脑临时回应: {result2.get('temporary_response')}")
                print(f"待处理队列: {result2.get('pending_count')} 条")
        
        # 第三次输入
        time.sleep(1)
        print("\n--- 测试3: 继续输入 ---")
        user_input3 = "和清寂静在项目中如何应用？"
        result3 = brain.process_user_input(user_input3, use_async=True)
        
        if result3:
            if result3.get("status") == "thinking":
                print(f"左脑临时回应: {result3.get('temporary_response')}")
                print(f"待处理队列: {result3.get('pending_count')} 条")
        
        # 检查老师结果
        print("\n--- 检查老师思考结果 ---")
        for i in range(10):
            result = brain._check_teacher_result(timeout=1)
            if result:
                print(f"✅ 收到老师结果: {result}")
                break
            else:
                print(f"等待老师思考... ({i+1}/10)")
        else:
            print("⏱️  老师思考超时")
        
        # 检查待处理输入
        print(f"\n老师思考期间待处理输入: {len(brain.pending_inputs_during_thinking)} 条")
        for idx, item in enumerate(brain.pending_inputs_during_thinking):
            print(f"  [{idx+1}] {item['input'][:50]}...")
        
    except Exception as e:
        print(f"❌ 测试出错: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # 停止老师线程
        print("\n--- 停止Qwen老师线程 ---")
        brain.stop_teacher_thread()
    
    print("\n" + "=" * 80)
    print("测试完成")
    print("=" * 80)

if __name__ == "__main__":
    test_async_processing()
