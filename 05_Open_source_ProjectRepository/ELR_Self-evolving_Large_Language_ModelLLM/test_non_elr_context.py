#!/usr/bin/env python3
"""
测试非ELR核心知识的上下文关联推理
验证：普通对话中的上下文关联是否有效
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from elr_sellm.core.unified_engine import UnifiedEngine

def run_test():
    """运行测试"""
    engine = UnifiedEngine(model_available=False)
    
    print("=" * 70)
    print("ELR-SELLM 非ELR核心知识的上下文关联测试")
    print("=" * 70)
    
    print("\n测试场景：普通对话中的上下文关联\n")
    
    # 第一轮：介绍一个普通话题
    print("对话1: 我昨天去公园散步，感觉很开心")
    result1 = engine.process("我昨天去公园散步，感觉很开心")
    print("响应:", result1.response)
    print("置信度:", result1.confidence)
    print()
    
    # 第二轮：关联前面对话
    print("对话2: 那里有好看的花吗")
    result2 = engine.process("那里有好看的花吗")
    analysis2 = engine.get_task_analysis("那里有好看的花吗")
    print("响应:", result2.response)
    print("置信度:", result2.confidence)
    print("上下文关联度:", analysis2['context_relevance'])
    print()
    
    # 第三轮：继续关联
    print("对话3: 我还拍了很多照片")
    result3 = engine.process("我还拍了很多照片")
    analysis3 = engine.get_task_analysis("我还拍了很多照片")
    print("响应:", result3.response)
    print("置信度:", result3.confidence)
    print("上下文关联度:", analysis3['context_relevance'])
    print()
    
    # 第四轮：谈论另一个话题
    print("对话4: 今天天气怎么样")
    result4 = engine.process("今天天气怎么样")
    print("响应:", result4.response)
    print("置信度:", result4.confidence)
    print()
    
    # 第五轮：回到公园话题
    print("对话5: 对了，我在公园碰到了一个朋友")
    result5 = engine.process("对了，我在公园碰到了一个朋友")
    analysis5 = engine.get_task_analysis("对了，我在公园碰到了一个朋友")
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
