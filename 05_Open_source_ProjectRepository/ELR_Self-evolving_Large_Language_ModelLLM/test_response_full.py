#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试左脑回复方案生成和老师评分功能（自动装载模型）
"""

import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def load_model_and_test():
    """装载模型并测试"""
    print("=" * 60)
    print("TEST RESPONSE OPTIONS WITH QWEN")
    print("=" * 60)
    
    # 装载模型
    print("\nStep 1: Loading Qwen model...")
    from elr_sellm.core.capability_manager import get_global_capability_manager
    cm = get_global_capability_manager()
    
    # 检查是否已装载
    models = cm.list_models()
    loaded_qwen = [m for m in models if 'qwen' in m['name'].lower() and m['status'] == 'loaded']
    
    if not loaded_qwen:
        # 尝试自动装载
        print("Loading Qwen model automatically...")
        llm_models = cm.get_preconfigured_models()
        qwen_config = None
        for m in llm_models:
            if 'qwen' in m['name'].lower() and '0.5b' in m['name'].lower():
                qwen_config = m
                break
        
        if qwen_config:
            success = cm.load_model_from_path(qwen_config['default_path'])
            if success:
                print("Model loaded successfully!")
                models = cm.list_models()
                loaded_qwen = [m for m in models if 'qwen' in m['name'].lower() and m['status'] == 'loaded']
            else:
                print("Failed to load model")
                return
        else:
            print("No Qwen config found")
            return
    
    model_id = loaded_qwen[0]['model_id']
    print("Using model: %s" % model_id)
    
    # 设置左脑模型
    from elr_sellm.core.left_brain import get_left_brain
    brain = get_left_brain()
    brain.set_llm_model(model_id)
    
    print("\nStep 2: Testing response options generation...")
    
    # 测试案例
    test_cases = [
        ("什么是和清寂静？", "和清寂静是启蒙灯塔起源团队的核心理念，包括和、清、寂、静四个方面。", "", "", "中性"),
        ("你好", "你好！很高兴认识你！", "友好简洁", "亲切", "积极"),
        ("请帮我分析架构", "好的，我来帮你分析架构。首先需要了解你的需求。", "专业详细", "正式", "中性"),
    ]
    
    for user_input, suggested_response, strategy, style, emotion in test_cases:
        print("\n--- Test: %s" % user_input)
        print("Suggested: %s" % suggested_response)
        
        # 生成回复方案
        options = brain._generate_response_options(
            user_input,
            suggested_response,
            strategy,
            style,
            emotion
        )
        
        print("Generated %d options:" % len(options))
        for idx, opt in enumerate(options, 1):
            print("  %d: %s" % (idx, opt))
        
        # 测试老师评分
        if len(options) > 1:
            print("\nAsking teacher to select best...")
            try:
                start = time.time()
                best = brain._select_best_response_by_teacher(
                    user_input,
                    options,
                    suggested_response
                )
                elapsed = time.time() - start
                
                if best:
                    idx = options.index(best) + 1
                    print("Teacher selected option %d: %s" % (idx, best[:30] + "..." if len(best) > 30 else best))
                    print("Time: %.2f seconds" % elapsed)
                else:
                    print("Teacher selection failed")
            except Exception as e:
                print("Error: %s" % e)
    
    print("\n" + "=" * 60)
    print("TEST COMPLETE")
    print("=" * 60)

if __name__ == "__main__":
    load_model_and_test()
