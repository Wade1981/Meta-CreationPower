#!/usr/bin/env python3
"""
简化测试高级对话处理流程 - 不依赖完整的神经网络初始化
"""

import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_advanced_dialogue_simple():
    print("===== 测试高级对话处理流程（简化版） =====")
    
    # 直接测试深度语义分析和方案生成功能
    from elr_sellm.core.left_brain import LeftBrain
    
    # 创建一个简化的左脑实例，不初始化依赖项
    brain = object.__new__(LeftBrain)
    
    # 手动设置必要的属性
    brain.spacy_processor = None
    brain.semantic_engine = None
    brain.memory_chain = []
    brain.llm_model = None
    
    # 测试输入
    user_input = "我需要知道如何与老师进行沟通"
    teacher_response = """你可以用以下方式来与老师进行沟通：
1. 提前准备好你要表达的观点或想法；
2. 在会议开始之前先向老师致意，并礼貌地询问老师是否可以一起讨论这个问题；
3. 将你的观点或者问题清晰、具体地表述出来，尽量避免使用过于复杂的专业术语；
4. 讨论时要注意语气平和，注意保持眼神交流，以示尊重。"""
    
    print(f"\n用户输入: {user_input}")
    print(f"老师响应: {teacher_response[:50]}...")
    
    # Step 1: 深度语义分析
    print("\n【阶段1/7】深度语义分析")
    analysis_result = brain._deep_semantic_analysis(teacher_response, user_input)
    print(f"理解程度: {analysis_result['understanding_level']:.2f}")
    print(f"识别意图: {analysis_result['intent']}")
    print(f"情感倾向: {analysis_result['emotion']}")
    print(f"关键词: {analysis_result['keywords'][:5]}")
    
    # Step 2: 整合文本方案
    print("\n【阶段2/7】整合文本方案")
    schemes = brain._integrate_text_schemes(analysis_result, user_input, teacher_response)
    print(f"生成方案数量: {len(schemes)}")
    for i, scheme in enumerate(schemes, 1):
        print(f"  方案{i}: {scheme['name']} (复杂度: {scheme['complexity']})")
        print(f"      内容: {scheme['content'][:60]}...")
    
    # Step 3: 内部评分（不使用LLM）
    print("\n【阶段3/7】多维度评分")
    scoring_result = brain._internal_scoring(schemes)
    print(f"最佳方案: 方案{scoring_result['best_scheme_idx'] + 1} - {scoring_result['best_scheme']['name']}")
    
    # Step 4: 显示老师建议
    print("\n【阶段4/7】老师建议")
    if scoring_result.get("improvement_suggestion"):
        print(f"老师建议: {scoring_result['improvement_suggestion']}")
    else:
        print("老师认为当前方案已合适")
    
    # Step 5: 设计回应方案
    print("\n【阶段5/7】设计回应方案")
    final_scheme = brain._design_response_scheme(scoring_result, user_input, analysis_result)
    print(f"方案名称: {final_scheme['scheme_name']}")
    print(f"优化后内容:\n{final_scheme['optimized_content']}")
    
    # Step 6: 二次评分确认
    print("\n【阶段6/7】二次评分确认")
    second_scoring = brain._second_scoring(final_scheme, user_input, teacher_response)
    print(f"审核通过: {'是' if second_scoring['approved'] else '否'}")
    print(f"评分: {second_scoring['score']}分")
    
    # Step 7: 决策回应内容
    print("\n【阶段7/7】决策回应内容")
    final_response = brain._decision_making_for_response(second_scoring, schemes)
    print(f"最终回应:\n{final_response}")
    
    print("\n===== 测试完成 =====")
    return {
        "status": "success",
        "final_response": final_response,
        "schemes_count": len(schemes)
    }

if __name__ == "__main__":
    test_advanced_dialogue_simple()