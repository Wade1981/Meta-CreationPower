#!/usr/bin/env python3
"""
测试上下文管理深度推理功能
演示：如何识别任务类型、提取关键点、智能学习触发
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from elr_sellm.core.unified_engine import UnifiedEngine

def run_test():
    """运行测试"""
    engine = UnifiedEngine(model_available=False)
    
    print("=" * 70)
    print("ELR-SELLM 上下文管理深度推理测试")
    print("=" * 70)
    
    test_cases = [
        {
            'input': '什么是碳硅协同？',
            'description': '核心知识问答'
        },
        {
            'input': '我们一起设计一个协同任务的流程',
            'description': '协同任务'
        },
        {
            'input': '我对间性关系这个理念很感兴趣，想深入探讨',
            'description': '理念交流'
        },
        {
            'input': '今天心情不太好，感觉有点烦躁',
            'description': '情感交流'
        },
        {
            'input': '帮我写一段Python代码来实现这个功能',
            'description': '创作任务'
        },
        {
            'input': '你理解啥啊',
            'description': '普通对话（非核心知识）'
        },
        {
            'input': '如何实现上下文关联深度推理？',
            'description': '知识问答（非核心）'
        },
        {
            'input': '和清寂静的四个原则是什么？',
            'description': '核心知识问答'
        }
    ]
    
    print("\n测试用例分析：\n")
    
    for i, case in enumerate(test_cases, 1):
        user_input = case['input']
        description = case['description']
        
        print("-" * 70)
        print("测试用例 %d: %s" % (i, description))
        print("-" * 70)
        print("输入: %s" % user_input)
        print("-" * 70)
        
        # 处理输入
        result = engine.process(user_input)
        
        # 获取任务分析
        analysis = engine.get_task_analysis(user_input)
        
        print("[任务分类]")
        print("  类型: %s" % analysis['task_category'])
        print("  优先级: %s" % analysis['priority'])
        print("  情感: %s" % analysis['sentiment'])
        print()
        print("[推理结果]")
        print("  置信度: %.2f" % analysis['confidence'])
        print("  上下文关联: %.2f" % analysis['context_relevance'])
        
        if analysis['key_points']:
            print("  关键点: %s" % ', '.join(analysis['key_points']))
        
        print()
        print("[学习计划]")
        if analysis['should_learn']:
            priority_map = {1: '高', 2: '中', 3: '低'}
            print("  状态: 触发学习")
            print("  主题: %s" % analysis['learning_topic'])
            print("  优先级: %s" % priority_map.get(analysis['learning_priority'], '中'))
            print("  原因: %s" % analysis['learning_reason'])
        else:
            print("  状态: 不需要学习")
        
        print()
        print("[响应] %s" % result.response[:80])
        print()
    
    # 测试上下文关联
    print("=" * 70)
    print("上下文关联测试")
    print("=" * 70)
    
    print("\n连续对话测试：\n")
    
    # 第一轮对话
    print("对话1: 什么是碳硅协同？")
    result1 = engine.process("什么是碳硅协同？")
    print("响应: %s" % result1.response)
    print("置信度: %.2f" % result1.confidence)
    print()
    
    # 第二轮对话（关联第一轮）
    print("对话2: 它的核心原则是什么？")
    result2 = engine.process("它的核心原则是什么？")
    analysis2 = engine.get_task_analysis("它的核心原则是什么？")
    print("响应: %s" % result2.response)
    print("置信度: %.2f" % result2.confidence)
    print("上下文关联度: %.2f" % analysis2['context_relevance'])
    print()
    
    # 第三轮对话（继续关联）
    print("对话3: 如何在实践中应用？")
    result3 = engine.process("如何在实践中应用？")
    analysis3 = engine.get_task_analysis("如何在实践中应用？")
    print("响应: %s" % result3.response)
    print("置信度: %.2f" % result3.confidence)
    print("上下文关联度: %.2f" % analysis3['context_relevance'])
    print()
    
    # 显示记忆统计
    print("=" * 70)
    print("记忆统计")
    print("=" * 70)
    stats = engine.get_memory_stats()
    print("对话记录: %d 条" % stats['conversation_count'])
    print("最近任务类型: %s" % ', '.join(stats['recent_categories']))
    print("最近话题:")
    for topic in stats['recent_topics']:
        print("  - %s" % topic)
    
    print("\n" + "=" * 70)
    print("测试完成！")
    print("=" * 70)

if __name__ == "__main__":
    run_test()