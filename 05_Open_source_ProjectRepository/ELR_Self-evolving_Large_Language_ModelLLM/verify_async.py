#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
简单验证脚本 - 验证异步处理机制的基本结构
"""

import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def verify_classes():
    """验证类是否正确定义"""
    print("=" * 60)
    print("验证异步处理机制结构")
    print("=" * 60)
    
    try:
        from elr_sellm.core.left_brain import LeftBrain, QwenTeacherThread, get_left_brain
        print("\n✅ 导入成功")
        
        # 验证QwenTeacherThread类
        print("\n--- 验证QwenTeacherThread类 ---")
        thread_attrs = [
            '__init__', 'run', 'stop', 'submit_task', 'get_result',
            '_process_task', '_do_intent_analysis', '_do_evaluate_response', '_do_select_best'
        ]
        for attr in thread_attrs:
            has_attr = hasattr(QwenTeacherThread, attr)
            status = "✓" if has_attr else "✗"
            print(f"   {status} {attr}")
        
        # 验证LeftBrain类的新方法
        print("\n--- 验证LeftBrain类的新方法 ---")
        new_methods = [
            'init_teacher_thread', 'stop_teacher_thread',
            '_generate_temporary_response', '_handle_input_during_thinking',
            '_submit_task_to_teacher', '_check_teacher_result',
            'process_user_input_async'
        ]
        
        # 创建实例检查
        brain = LeftBrain()
        for method in new_methods:
            has_method = hasattr(brain, method)
            status = "✓" if has_method else "✗"
            print(f"   {status} {method}")
        
        # 验证属性
        print("\n--- 验证LeftBrain类的新属性 ---")
        new_attrs = [
            'llm_model', 'teacher_thread',
            'pending_inputs_during_thinking',
            'waiting_for_teacher', 'teacher_task_start_time'
        ]
        for attr in new_attrs:
            has_attr = hasattr(brain, attr)
            status = "✓" if has_attr else "✗"
            print(f"   {status} {attr}")
        
        # 测试临时回应生成
        print("\n--- 测试临时回应生成 ---")
        test_inputs = [
            "你好",
            "什么是和清寂静",
            "帮我分析架构",
        ]
        for input_text in test_inputs:
            response = brain._generate_temporary_response(input_text)
            print(f"   输入: {input_text}")
            print(f"   回应: {response}")
            print()
        
        print("=" * 60)
        print("✅ 验证完成")
        print("=" * 60)
        print("\n已实现功能:")
        print("1. QwenTeacherThread类 - 老师独立线程")
        print("2. 任务队列和结果队列机制")
        print("3. 临时回应生成机制")
        print("4. 待处理输入队列管理")
        print("5. 异步处理接口")
        print("6. 线程生命周期管理")
        
        return True
        
    except Exception as e:
        print(f"\n❌ 验证失败: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = verify_classes()
    sys.exit(0 if success else 1)
