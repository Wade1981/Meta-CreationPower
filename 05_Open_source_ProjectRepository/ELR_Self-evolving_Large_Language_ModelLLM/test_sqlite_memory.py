#!/usr/bin/env python3
"""SQLite分布式记忆系统测试"""

import sys
import os
import shutil

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'elr_sellm'))

from elr_sellm.core.distributed_memory import DistributedMemorySystem


def test_sqlite_memory():
    """测试SQLite分布式记忆系统"""
    print("="*60)
    print("测试SQLite分布式记忆系统")
    print("="*60)
    
    db_path = "./memory/test_elr_memory.db"
    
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
    
    memory.core_spindle.update_relationship_profile({'partner_name': 'X54', 'style': '简洁实用'})
    profile = memory.core_spindle.relationship_profile
    print(f"\n关系档案: {profile}")
    
    topics = memory.core_spindle.get_all_spindle_topics()
    print(f"\n所有话题: {topics}")
    
    print("\n[OK] SQLite分布式记忆系统测试通过")


def test_persistence():
    """测试数据持久化"""
    print("\n" + "="*60)
    print("测试数据持久化")
    print("="*60)
    
    db_path = "./memory/test_elr_memory.db"
    
    memory1 = DistributedMemorySystem(db_path=db_path)
    
    stats1 = memory1.get_memory_stats()
    print(f"初始统计: {stats1}")
    
    memory2 = DistributedMemorySystem(db_path=db_path)
    stats2 = memory2.get_memory_stats()
    
    assert stats1['context_count'] == stats2['context_count']
    assert stats1['spindle_count'] == stats2['spindle_count']
    
    print(f"重新加载后统计: {stats2}")
    print("\n[OK] 数据持久化测试通过")
    
    os.remove(db_path)


def test_self_assessment():
    """测试自我评估模块"""
    print("\n" + "="*60)
    print("测试自我评估模块")
    print("="*60)
    
    db_path = "./memory/test_elr_memory.db"
    
    if os.path.exists(db_path):
        os.remove(db_path)
    
    memory = DistributedMemorySystem(db_path=db_path)
    
    reasoning_steps = [
        {'thought': '首先分析用户需求，理解核心问题'},
        {'thought': '然后检索相关记忆，寻找解决方案'},
        {'thought': '接着进行深度思考，创新解决思路'},
        {'thought': '最后综合所有信息，生成最终回答'}
    ]
    
    assessment = memory.assess_thinking_pattern(reasoning_steps)
    print(f"思维模式评估: {assessment['pattern_type']}")
    print(f"推理深度: {assessment['depth']}")
    print(f"一致性: {assessment['consistency']}")
    print(f"创新性: {assessment['creativity']}")
    print(f"适用场景: {assessment['scenario']}")
    print(f"建议: {assessment['suggestion']}")
    
    memory_chain_assessment = memory.assess_memory_chain()
    print(f"\n记忆链评估分数: {memory_chain_assessment['overall_score']}")
    
    print("\n[OK] 自我评估模块测试通过")
    
    if os.path.exists(db_path):
        os.remove(db_path)


def test_resonance_evaluation():
    """测试同频共振评估器"""
    print("\n" + "="*60)
    print("测试同频共振评估器")
    print("="*60)
    
    db_path = "./memory/test_elr_memory.db"
    
    if os.path.exists(db_path):
        os.remove(db_path)
    
    memory = DistributedMemorySystem(db_path=db_path)
    
    user_input = "我们需要保持和谐协作，保持清晰的沟通"
    system_response = "是的，和谐协作和清晰沟通是碳硅协同的核心"
    
    resonance = memory.evaluate_resonance(user_input, system_response)
    print(f"语义共鸣: {resonance['semantic_score']}")
    print(f"情感共鸣: {resonance['emotional_score']}")
    print(f"价值观共鸣: {resonance['value_score']}")
    print(f"综合共振等级: {resonance['resonance_level']}")
    
    print("\n[OK] 同频共振评估器测试通过")
    
    if os.path.exists(db_path):
        os.remove(db_path)


def main():
    print("ELR-SELLM SQLite分布式记忆系统测试\n")
    
    try:
        test_sqlite_memory()
        test_persistence()
        test_self_assessment()
        test_resonance_evaluation()
        
        print("\n" + "="*60)
        print("[SUCCESS] 所有SQLite测试通过！")
        print("="*60)
        
    except Exception as e:
        print(f"\n[ERROR] 测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()