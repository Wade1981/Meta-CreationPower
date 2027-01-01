#!/usr/bin/env python3
"""
测试上下文关联功能
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from elr_sellm.core.unified_engine import UnifiedEngine

def test_context_association():
    """测试上下文关联功能"""
    print("=" * 60)
    print("测试上下文关联功能")
    print("=" * 60)
    
    # 创建引擎
    engine = UnifiedEngine(model_available=False)
    
    # 第一轮对话
    print("\n\n>>> 第一轮对话")
    print("-" * 60)
    
    user_input1 = "什么是碳硅协同"
    print(f"用户: {user_input1}")
    
    result1 = engine.process(user_input1)
    
    print(f"\n[意图解析]")
    print(f"  类型: {result1.response.split('，')[0] if '，' in result1.response else '对话'}")
    print(f"  置信度: {result1.confidence:.2f}")
    
    # 检查上下文关联
    context1 = engine._retrieve_context_related(user_input1)
    print(f"  上下文关联: {'有' if context1 else '无'}")
    
    print(f"\n[响应]")
    print(result1.response)
    
    print(f"\n[记忆] 已保存")
    
    # 第二轮对话（应该有关联）
    print("\n\n>>> 第二轮对话")
    print("-" * 60)
    
    user_input2 = "硅基和人类有什么区别"
    print(f"用户: {user_input2}")
    
    result2 = engine.process(user_input2)
    
    print(f"\n[意图解析]")
    print(f"  类型: {result2.response.split('，')[0] if '，' in result2.response else '对话'}")
    print(f"  置信度: {result2.confidence:.2f}")
    
    # 检查上下文关联
    context2 = engine._retrieve_context_related(user_input2)
    print(f"  上下文关联: {'有' if context2 else '无'}")
    if context2:
        print(f"    关联话题: {context2[0]['input']}")
    
    print(f"\n[响应]")
    print(result2.response)
    
    print(f"\n[记忆] 已保存")
    
    # 第三轮对话
    print("\n\n>>> 第三轮对话")
    print("-" * 60)
    
    user_input3 = "碳硅协同有什么优势"
    print(f"用户: {user_input3}")
    
    result3 = engine.process(user_input3)
    
    print(f"\n[意图解析]")
    print(f"  类型: {result3.response.split('，')[0] if '，' in result3.response else '对话'}")
    print(f"  置信度: {result3.confidence:.2f}")
    
    # 检查上下文关联
    context3 = engine._retrieve_context_related(user_input3)
    print(f"  上下文关联: {'有' if context3 else '无'}")
    if context3:
        print(f"    关联话题: {context3[0]['input']}")
    
    print(f"\n[响应]")
    print(result3.response)
    
    print(f"\n[记忆] 已保存")
    
    # 查看记忆统计
    print("\n\n>>> 记忆统计")
    print("-" * 60)
    
    stats = engine.get_memory_stats()
    print(f"对话记录: {stats['conversation_count']}条")
    print(f"已学话题: {stats['learned_topics']}个")
    print(f"最近话题:")
    for topic in stats['recent_topics']:
        print(f"  - {topic}")
    
    print("\n\n" + "=" * 60)
    print("测试完成！")
    print("=" * 60)

if __name__ == "__main__":
    test_context_association()
