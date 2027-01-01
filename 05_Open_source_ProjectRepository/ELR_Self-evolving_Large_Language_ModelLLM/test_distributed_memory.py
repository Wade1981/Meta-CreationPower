#!/usr/bin/env python3
"""分布式记忆系统测试"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'elr_sellm'))

from elr_sellm.core.distributed_memory import (
    KeyPointExtractor,
    ContextMemory,
    CoreSpindleMemory,
    DistributedMemorySystem,
    SQLiteMemoryStorage
)


def test_key_point_extractor():
    """测试要点提取器"""
    print("="*60)
    print("测试要点提取器")
    print("="*60)
    
    extractor = KeyPointExtractor()
    
    test_cases = [
        "关于项目架构设计，我希望采用简洁的方案，不要过于复杂",
        "我们讨论一下用户界面的问题，重要的是响应速度要快",
        "我喜欢简约的设计，避免不必要的装饰，重点关注功能"
    ]
    
    for text in test_cases:
        print(f"\n输入: {text[:60]}...")
        points = extractor.extract_key_points(text)
        print(f"话题: {points['topic']}")
        print(f"偏好: {points['preferences']}")
        print(f"关键词: {points['keywords'][:5]}")
        print(f"重要性: {points['importance']}")
    
    print("\n[OK] 要点提取器测试通过")


def test_context_memory():
    """测试近期上下文记忆"""
    print("\n" + "="*60)
    print("测试近期上下文记忆")
    print("="*60)
    
    storage = SQLiteMemoryStorage("./memory/test_context.db")
    extractor = KeyPointExtractor()
    context = ContextMemory(storage, max_items=5)
    
    test_contents = [
        "今天讨论了项目的架构设计",
        "我们决定采用分布式架构",
        "响应速度是关键指标",
        "需要考虑资源优化",
        "用户体验要友好",
        "代码要简洁易读"
    ]
    
    for content in test_contents:
        context.add(content, extractor)
        print(f"添加: {content[:30]}...")
    
    all_context = context.get_all()
    print(f"\n当前记忆数: {len(all_context)}")
    
    results = context.recall("架构")
    print(f"\n检索'架构'结果: {len(results)}")
    for result in results[:2]:
        print(f"  - {result['content']}")
    
    if os.path.exists("./memory/test_context.db"):
        os.remove("./memory/test_context.db")
    
    print("\n[OK] 上下文记忆测试通过")


def test_core_spindle_memory():
    """测试核心主轴记忆"""
    print("\n" + "="*60)
    print("测试核心主轴记忆")
    print("="*60)
    
    storage = SQLiteMemoryStorage("./memory/test_spindle.db")
    spindle = CoreSpindleMemory(storage, max_topics=3)
    extractor = KeyPointExtractor()
    
    points1 = extractor.extract_key_points("关于架构，我们偏好简洁的设计")
    spindle.add_topic_spindle("架构", points1)
    
    points2 = extractor.extract_key_points("性能方面，响应速度必须快")
    spindle.add_topic_spindle("性能", points2)
    
    spindle.add_preference("design", "简洁")
    spindle.add_preference("performance", "快速")
    spindle.add_preference("experience", "友好")
    
    spindle.update_relationship_profile({
        'partner_name': 'X54',
        'preference_style': 'practical'
    })
    
    result = spindle.recall_spindle("架构")
    print(f"检索话题'架构': {result is not None}")
    if result:
        print(f"访问次数: {result['access_count']}")
    
    summary = spindle.get_summary()
    print(f"\n话题数: {summary['topic_count']}")
    print(f"偏好: {summary['preferences']}")
    
    if os.path.exists("./memory/test_spindle.db"):
        os.remove("./memory/test_spindle.db")
    
    print("\n[OK] 核心主轴记忆测试通过")


def test_distributed_memory_system():
    """测试分布式记忆系统"""
    print("\n" + "="*60)
    print("测试分布式记忆系统")
    print("="*60)
    
    db_path = "./memory/test_distributed.db"
    if os.path.exists(db_path):
        os.remove(db_path)
    
    memory = DistributedMemorySystem(db_path=db_path)
    
    conversations = [
        "你好，我是X54先生，我们今天讨论一下项目设计",
        "我希望架构简洁，不要太复杂，这是重点",
        "性能方面，响应速度必须要快，这很重要",
        "用户体验也要友好，避免复杂的操作"
    ]
    
    print("\n添加对话:")
    for conv in conversations:
        memory.add_conversation(conv)
        print(f"  - {conv[:40]}...")
    
    print(f"\n记忆统计: {memory.get_memory_stats()}")
    
    results = memory.recall_context("架构")
    print(f"\n检索'架构': {len(results)} 个相关")
    for result in results[:2]:
        print(f"  - {result['content']}")
    
    summary = memory.get_relationship_summary()
    print(f"\n关系摘要: 话题数 {summary['topic_count']}")
    
    # 测试自我评估
    reasoning_steps = [
        {'thought': '分析用户需求'},
        {'thought': '检索相关记忆'},
        {'thought': '进行深度思考'},
        {'thought': '生成回答'}
    ]
    assessment = memory.assess_thinking_pattern(reasoning_steps)
    print(f"\n思维模式评估: {assessment['pattern_type']}")
    
    # 测试共振评估
    resonance = memory.evaluate_resonance("你好", "你好！")
    print(f"共振等级: {resonance['resonance_level']}")
    
    print("\n[OK] 分布式记忆系统测试通过")
    
    if os.path.exists(db_path):
        os.remove(db_path)


def main():
    print("ELR-SELLM 分布式记忆系统测试\n")
    
    try:
        test_key_point_extractor()
        test_context_memory()
        test_core_spindle_memory()
        test_distributed_memory_system()
        
        print("\n" + "="*60)
        print("[SUCCESS] 所有测试通过！")
        print("="*60)
        
    except Exception as e:
        print(f"\n[ERROR] 测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()