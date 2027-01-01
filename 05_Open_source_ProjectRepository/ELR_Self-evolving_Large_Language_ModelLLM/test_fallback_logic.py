#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试Qwen老师兜底逻辑
"""

import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from elr_sellm.core.left_brain import get_left_brain

def test_fallback_logic():
    """测试兜底逻辑"""
    print("=" * 80)
    print("测试Qwen老师兜底逻辑")
    print("=" * 80)
    
    # 获取左脑实例
    brain = get_left_brain()
    
    # 检查llm_model是否设置
    print(f"\n左脑LLM模型: {brain.llm_model or '未设置'}")
    
    if not brain.llm_model:
        print("\n⚠️  警告：左脑未设置LLM模型")
        print("请先装载Qwen模型")
        return
    
    print("\n" + "=" * 60)
    print("测试场景")
    print("=" * 60)
    
    test_inputs = [
        "中午好，夏天很热需要吃什么解热",
        "厦门夏天如何啊",
        "什么是和清寂静",
        "你好",
    ]
    
    for input_text in test_inputs:
        print(f"\n{'='*60}")
        print(f"测试输入: {input_text}")
        print("="*60)
        
        try:
            # 调用语义理解
            understanding = brain._semantic_understand(input_text)
            
            # 打印结果
            print("\n【解析结果】")
            print(f"  Qwen原始输出: {understanding.get('qwen_intent_understanding', '')[:100]}...")
            print(f"  建议回复: {understanding.get('suggested_response') or '(无)'}")
            print(f"  对话策略: {understanding.get('dialogue_strategy') or '(无)'}")
            print(f"  回应风格: {understanding.get('response_style') or '(无)'}")
            
            # 检查是否有建议回复
            if understanding.get('suggested_response'):
                print("\n✅ 成功获取建议回复！")
                
                # 测试生成回复方案
                response_options = brain._generate_response_options(
                    input_text,
                    understanding['suggested_response'],
                    understanding.get('dialogue_strategy', ''),
                    understanding.get('response_style', ''),
                    understanding.get('emotion', '')
                )
                
                print(f"\n生成 {len(response_options)} 个回复方案:")
                for idx, opt in enumerate(response_options, 1):
                    print(f"  方案{idx}: {opt}")
                
            else:
                print("\n❌ 没有获取到建议回复")
                
        except Exception as e:
            print(f"\n❌ 测试出错: {e}")
            import traceback
            traceback.print_exc()
        
        print()

if __name__ == "__main__":
    test_fallback_logic()
