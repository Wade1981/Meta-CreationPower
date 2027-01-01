#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试左脑回复方案生成和老师评分功能
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def test_response_options():
    """测试回复方案生成和老师评分"""
    print("=" * 60)
    print("TEST RESPONSE OPTIONS GENERATION")
    print("=" * 60)
    
    from elr_sellm.core.left_brain import get_left_brain
    
    brain = get_left_brain()
    
    # 检查LLM模型
    if not brain.llm_model:
        print("ERROR: No LLM model set for left brain")
        print("Please load Qwen model first")
        return
    
    print("Left Brain LLM Model: %s" % brain.llm_model)
    
    # 测试案例
    test_cases = [
        ("什么是和清寂静？", "和清寂静是启蒙灯塔起源团队的核心理念，包括和、清、寂、静四个方面。", "", "", "中性"),
        ("你好", "你好！很高兴认识你！", "友好简洁", "亲切", "积极"),
        ("请帮我分析架构", "好的，我来帮你分析架构。首先需要了解你的需求。", "专业详细", "正式", "中性"),
    ]
    
    print("\n" + "=" * 60)
    print("TESTING RESPONSE OPTIONS GENERATION")
    print("=" * 60)
    
    for user_input, suggested_response, strategy, style, emotion in test_cases:
        print("\n--- Test Case ---")
        print("User Input: %s" % user_input)
        print("Suggested Response: %s" % suggested_response)
        
        # 生成回复方案
        options = brain._generate_response_options(
            user_input,
            suggested_response,
            strategy,
            style,
            emotion
        )
        
        print("Generated %d response options:" % len(options))
        for idx, opt in enumerate(options, 1):
            print("  Option %d: %s" % (idx, opt))
        
        # 测试老师评分
        if len(options) > 1:
            print("\nAsking teacher to select best response...")
            best = brain._select_best_response_by_teacher(
                user_input,
                options,
                suggested_response
            )
            
            if best:
                print("Teacher selected: %s" % best)
                idx = options.index(best) + 1
                print("Option %d selected!" % idx)
            else:
                print("Teacher selection failed, using suggested response")
    
    print("\n" + "=" * 60)
    print("TEST COMPLETE")
    print("=" * 60)

if __name__ == "__main__":
    test_response_options()
