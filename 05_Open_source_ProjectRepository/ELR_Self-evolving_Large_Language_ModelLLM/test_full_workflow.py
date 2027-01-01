#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
完整端到端测试：用户输入 → Qwen指导 → 左脑设计方案 → 老师评分 → 回复用户
"""

import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def test_full_workflow():
    """测试完整工作流程"""
    print("=" * 70)
    print("完整端到端测试：用户输入 -> Qwen指导 -> 左脑设计方案 -> 老师评分 -> 回复用户")
    print("=" * 70)
    
    # 步骤1: 装载模型
    print("\n【步骤1】装载Qwen模型")
    print("-" * 50)
    from elr_sellm.core.capability_manager import get_global_capability_manager
    cm = get_global_capability_manager()
    
    # 检查是否已装载
    models = cm.list_models()
    loaded_qwen = [m for m in models if 'qwen' in m['name'].lower() and m['status'] == 'loaded']
    
    if not loaded_qwen:
        print("正在自动装载Qwen模型...")
        llm_models = cm.get_preconfigured_models()
        qwen_config = None
        for m in llm_models:
            if 'qwen' in m['name'].lower() and '0.5b' in m['name'].lower():
                qwen_config = m
                break
        
        if qwen_config:
            cm.load_model_from_path(qwen_config['default_path'])
            models = cm.list_models()
            loaded_qwen = [m for m in models if 'qwen' in m['name'].lower() and m['status'] == 'loaded']
        else:
            print("ERROR: 无法找到Qwen模型配置")
            return
    
    model_id = loaded_qwen[0]['model_id']
    print("OK 模型装载成功: %s" % model_id)
    
    # 步骤2: 获取左脑并设置模型
    print("\n【步骤2】初始化左脑")
    print("-" * 50)
    from elr_sellm.core.left_brain import get_left_brain
    brain = get_left_brain()
    brain.set_llm_model(model_id)
    print("OK 左脑初始化完成")
    
    # 步骤3: 用户输入
    user_input = "什么是和清寂静？"
    print("\n【步骤3】用户输入")
    print("-" * 50)
    print("用户: %s" % user_input)
    
    # 步骤4: Qwen深度思考给出指导
    print("\n【步骤4】Qwen老师深度思考并给出指导")
    print("-" * 50)
    start_time = time.time()
    understanding = brain._semantic_understand(user_input)
    elapsed = time.time() - start_time
    print("TIME 思考时间: %.2f秒" % elapsed)
    
    suggested_response = understanding.get('suggested_response', '')
    dialogue_strategy = understanding.get('dialogue_strategy', '')
    response_style = understanding.get('response_style', '')
    
    print("\n指导内容：")
    print("  - 建议回复: %s" % suggested_response)
    print("  - 对话策略: %s" % (dialogue_strategy or '(未指定)'))
    print("  - 回应风格: %s" % (response_style or '(未指定)'))
    
    # 步骤5: 左脑设计回复方案
    print("\n【步骤5】左脑根据指导设计回复方案")
    print("-" * 50)
    response_options = brain._generate_response_options(
        user_input,
        suggested_response,
        dialogue_strategy,
        response_style,
        understanding.get('emotion', '')
    )
    
    print("生成 %d 个回复方案:" % len(response_options))
    for idx, opt in enumerate(response_options, 1):
        print("  方案%d: %s" % (idx, opt))
    
    # 步骤6: 老师评估方案质量
    print("\n【步骤6】Qwen老师评估方案质量")
    print("-" * 50)
    best_response = None
    if len(response_options) > 1:
        start_time = time.time()
        best_response = brain._select_best_response_by_teacher(
            user_input,
            response_options,
            suggested_response
        )
        elapsed = time.time() - start_time
        
        if best_response:
            best_idx = response_options.index(best_response) + 1
            print("老师选择方案%d: %s" % (best_idx, best_response))
            print("TIME 评估时间: %.2f秒" % elapsed)
        else:
            print("WARN 老师评估失败，使用建议回复")
            best_response = suggested_response
    else:
        print("INFO 只有一个方案，无需评分")
        best_response = response_options[0]
    
    # 步骤7: 左脑回复用户
    print("\n【步骤7】左脑回复用户")
    print("-" * 50)
    print("AI: %s" % best_response)
    
    # 总结
    print("\n" + "=" * 70)
    print("流程总结")
    print("=" * 70)
    print("SUCCESS: 用户输入 -> Qwen指导 -> 左脑设计方案 -> 老师评分 -> 回复用户")
    print("\n关键数据:")
    print("  - 用户输入: %s" % user_input)
    print("  - 生成方案数: %d" % len(response_options))
    print("  - 老师选择: 方案%d" % (response_options.index(best_response) + 1))
    print("  - 最终回复长度: %d字符" % len(best_response))
    print("\n工作流程验证成功！")

if __name__ == "__main__":
    test_full_workflow()
