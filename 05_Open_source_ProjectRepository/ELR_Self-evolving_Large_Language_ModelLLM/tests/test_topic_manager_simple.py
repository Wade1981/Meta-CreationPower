# coding: utf-8
"""
话题上下文管理器简单测试脚本
"""

import time
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from elr_sellm.core.topic_context_manager import get_global_topic_manager


def test_topic_manager():
    """测试话题上下文管理器"""
    print("=== 测试话题上下文管理器 ===")
    
    topic_manager = get_global_topic_manager()
    
    # 创建工作话题
    work_topic_id = topic_manager.create_topic(
        initial_tokens=[1, 2, 3],
        alias="project_x",
        topic_type='work'
    )
    print(f"创建工作话题: {work_topic_id}")
    
    # 创建学习话题
    learning_topic_id = topic_manager.create_topic(
        initial_tokens=[4, 5, 6],
        alias="ml_study",
        topic_type='learning'
    )
    print(f"创建学习话题: {learning_topic_id}")
    
    # 创建普通话题
    general_topic_id = topic_manager.create_topic(
        initial_tokens=[7, 8, 9],
        alias="chat",
        topic_type='general'
    )
    print(f"创建普通话题: {general_topic_id}")
    
    # 添加对话轮次
    topic_manager.add_to_topic(work_topic_id, [10, 11, 12])
    topic_manager.add_to_topic(learning_topic_id, [13, 14, 15])
    
    print("\n测试工作/学习话题不被自动清理...")
    
    # 修改last_accessed模拟时间流逝（超过24小时）
    for topic_id in [work_topic_id, learning_topic_id, general_topic_id]:
        if topic_id in topic_manager.topics:
            topic_manager.topics[topic_id].last_accessed = time.time() - 25 * 3600
    
    # 执行清理
    topic_manager._cleanup_expired_topics()
    
    # 验证工作/学习话题保留，普通话题被清理
    assert work_topic_id in topic_manager.topics, "工作话题应该被保留"
    assert learning_topic_id in topic_manager.topics, "学习话题应该被保留"
    assert general_topic_id not in topic_manager.topics, "普通话题应该被清理"
    
    print("[OK] 工作话题保留")
    print("[OK] 学习话题保留")
    print("[OK] 普通话题被清理")
    
    # 验证提醒被创建
    reminders = topic_manager.get_pending_reminders_for_diplomat()
    assert len(reminders) >= 2, "应该生成工作和学习话题的提醒"
    
    print(f"[OK] 生成了 {len(reminders)} 个提醒")
    
    # 打印提醒内容
    for r in reminders:
        print(f"提醒: {r['message']}")
    
    return True


if __name__ == "__main__":
    print("=== 话题上下文管理器简单测试 ===")
    
    try:
        test_topic_manager()
        print("\n=== 所有测试通过 ===")
    except Exception as e:
        print(f"测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)