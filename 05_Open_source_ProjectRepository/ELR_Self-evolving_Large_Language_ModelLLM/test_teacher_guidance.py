#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试Qwen老师的指导和建议回复功能
"""

import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from elr_sellm.core.left_brain import get_left_brain

def test_teacher_guidance():
    """测试Qwen老师的指导和建议回复功能"""
    print("=" * 80)
    print("测试Qwen老师的指导和建议回复功能")
    print("=" * 80)
    
    # 获取左脑实例
    brain = get_left_brain()
    
    # 检查llm_model是否设置
    print(f"\n左脑LLM模型: {brain.llm_model or '未设置'}")
    
    if not brain.llm_model:
        print("\n⚠️  警告：左脑未设置LLM模型")
        print("请先在菜单中选择【3. 装载预配置模型】装载Qwen模型")
        print("然后再测试本功能")
        return
    
    print("\n" + "=" * 60)
    print("测试场景")
    print("=" * 60)
    
    test_inputs = [
        "你好",
        "什么是和清寂静",
        "请帮我分析一下项目架构",
        "如何更好地学习？",
    ]
    
    for input_text in test_inputs:
        print(f"\n{'='*60}")
        print(f"测试输入: {input_text}")
        print("="*60)
        
        try:
            # 调用语义理解
            understanding = brain._semantic_understand(input_text)
            
            # 打印解析结果
            print("\n【Qwen老师指导内容】")
            print(f"  - 建议回复: {understanding.get('suggested_response') or '(无)'}")
            print(f"  - 对话策略: {understanding.get('dialogue_strategy') or '(无)'}")
            print(f"  - 回应风格: {understanding.get('response_style') or '(无)'}")
            print(f"  - 情感: {understanding.get('emotion') or '(无)'}")
            print(f"  - 知识掌握: {understanding.get('knowledge_mastery') or '(无)'}")
            print(f"  - 是否需要深度思考: {understanding.get('needs_deep_thinking')}")
            
            # 检查是否有建议回复
            if understanding.get('suggested_response'):
                print("\n✅ Qwen老师给出了建议回复！")
                
                # 测试生成多个回复方案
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
                
                # 测试让老师评分
                if len(response_options) > 1:
                    print("\n正在请老师评分...")
                    best = brain._select_best_response_by_teacher(
                        input_text,
                        response_options,
                        understanding['suggested_response']
                    )
                    if best:
                        print(f"\n✅ 老师选择了: {best}")
                    else:
                        print("\n⚠️  老师评分失败")
                else:
                    print("\n⚠️  只有一个方案，不需要评分")
            else:
                print("\n❌ Qwen老师没有给出建议回复")
                print("提示：这可能是模型返回格式问题或模型太小无法理解指令")
            
        except Exception as e:
            print(f"\n❌ 测试出错: {e}")
            import traceback
            traceback.print_exc()
        
        print()

if __name__ == "__main__":
    test_teacher_guidance()
