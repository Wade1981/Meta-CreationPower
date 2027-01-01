#!/usr/bin/env python3
"""
测试上下文关联和指代消解功能
验证："这个理念"能够正确关联到前面讨论的"和清寂静"
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from elr_sellm.core.unified_engine import UnifiedEngine

def run_test():
    """运行测试"""
    engine = UnifiedEngine(model_available=False)
    
    print("=" * 70)
    print("ELR-SELLM 上下文关联与指代消解测试")
    print("=" * 70)
    
    print("\n测试场景：连续对话中的指代消解\n")
    
    # 第一轮：介绍核心概念
    print("对话1: 你帮我理解“和清寂静”")
    result1 = engine.process("你帮我理解“和清寂静”")
    print("响应:", result1.response)
    print("置信度:", result1.confidence)
    print()
    
    # 第二轮：使用指代提问
    print("对话2: 这个理念如何应用")
    result2 = engine.process("这个理念如何应用")
    analysis2 = engine.get_task_analysis("这个理念如何应用")
    print("响应:", result2.response)
    print("置信度:", result2.confidence)
    print("上下文关联度:", analysis2['context_relevance'])
    print()
    
    # 第三轮：继续追问
    print("对话3: 它的核心原则是什么")
    result3 = engine.process("它的核心原则是什么")
    analysis3 = engine.get_task_analysis("它的核心原则是什么")
    print("响应:", result3.response)
    print("置信度:", result3.confidence)
    print("上下文关联度:", analysis3['context_relevance'])
    print()
    
    # 第四轮：另一个概念
    print("对话4: 什么是碳硅协同")
    result4 = engine.process("什么是碳硅协同")
    print("响应:", result4.response)
    print("置信度:", result4.confidence)
    print()
    
    # 第五轮：指代新的概念
    print("对话5: 这个协同理念如何实践")
    result5 = engine.process("这个协同理念如何实践")
    analysis5 = engine.get_task_analysis("这个协同理念如何实践")
    print("响应:", result5.response)
    print("置信度:", result5.confidence)
    print("上下文关联度:", analysis5['context_relevance'])
    print()
    
    # 显示记忆统计
    print("=" * 70)
    print("记忆统计")
    print("=" * 70)
    stats = engine.get_memory_stats()
    print("对话记录:", stats['conversation_count'], "条")
    print("最近任务类型:", ", ".join(stats['recent_categories']))
    print("最近话题:")
    for topic in stats['recent_topics']:
        print("  -", topic)
    
    print("\n" + "=" * 70)
    print("测试完成！")
    print("=" * 70)

if __name__ == "__main__":
    run_test()