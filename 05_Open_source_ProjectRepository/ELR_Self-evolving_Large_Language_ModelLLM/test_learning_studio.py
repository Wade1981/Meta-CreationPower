#!/usr/bin/env python3
"""独立学习室测试"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'elr_sellm'))

from elr_sellm.core.learning_studio import LearningStudio
import time


def test_learning_studio():
    """测试独立学习室"""
    print("="*60)
    print("测试独立学习室")
    print("="*60)
    
    studio = LearningStudio(max_workers=2)
    
    print("\n添加学习任务:")
    
    # 添加反馈学习任务
    task1 = studio.add_task('feedback', {
        'input': '你回答错了',
        'response': '之前的回答',
        'correction': '正确答案'
    })
    print(f"  - 反馈学习任务: {task1[:12]}...")
    
    # 添加记忆增强任务
    task2 = studio.add_task('memory', {
        'topic': '架构设计',
        'importance': 0.8
    })
    print(f"  - 记忆增强任务: {task2[:12]}...")
    
    # 添加技能学习任务
    task3 = studio.add_task('skill', {
        'skill_name': 'Python编程',
        'examples': ['示例1', '示例2']
    })
    print(f"  - 技能学习任务: {task3[:12]}...")
    
    # 等待任务处理
    print("\n等待学习任务处理...")
    time.sleep(2)
    
    # 获取任务状态
    status1 = studio.get_task_status(task1)
    print(f"\n任务1状态: {status1['status']}")
    if status1['result']:
        print(f"  学习点数: {status1['result'].get('learned_count', 0)}")
    
    # 获取学习室统计
    stats = studio.get_stats()
    print(f"\n学习室统计:")
    print(f"  总任务: {stats['total_tasks']}")
    print(f"  待处理: {stats['pending']}")
    print(f"  处理中: {stats['processing']}")
    print(f"  已完成: {stats['completed']}")
    print(f"  队列大小: {stats['queue_size']}")
    
    # 测试回调
    print("\n测试学习回调...")
    
    def learning_callback(task_type, result):
        print(f"  学习完成: {task_type} -> {result.get('status')}")
    
    studio.set_callback(learning_callback)
    
    # 添加新任务测试回调
    task4 = studio.add_task('knowledge', {
        'knowledge': {'key1': 'value1', 'key2': 'value2'}
    })
    time.sleep(1)
    
    studio.stop()
    print("\n[OK] 独立学习室测试通过")


def test_collaboration_with_learning():
    """测试协同调度器集成学习室"""
    print("\n" + "="*60)
    print("测试协同调度器集成学习室")
    print("="*60)
    
    from elr_sellm.services.collaboration_orchestrator import CollaborationOrchestrator
    
    db_path = "./data/test_learning.db"
    if os.path.exists(db_path):
        os.remove(db_path)
    
    orchestrator = CollaborationOrchestrator(db_path=db_path)
    orchestrator.start_collaboration()
    
    print(f"\n学习室状态: {'已启用' if orchestrator.use_learning_studio else '未启用'}")
    
    # 正常对话
    print("\n正常对话:")
    result1 = orchestrator.process_input_with_learning("你好，这是正常对话")
    print(f"  响应: {result1['response']['result'][:30]}...")
    print(f"  触发学习: {'是' if result1.get('learning_task_id') else '否'}")
    
    # 触发学习的对话
    print("\n触发学习的对话:")
    result2 = orchestrator.process_input_with_learning("你回答错了，应该是这样")
    print(f"  响应: {result2['response']['result'][:30]}...")
    print(f"  触发学习: {'是' if result2.get('learning_task_id') else '否'}")
    if result2.get('learning_task_id'):
        print(f"  学习任务ID: {result2['learning_task_id'][:12]}...")
    
    # 获取状态
    status = orchestrator.get_status()
    print(f"\n学习室统计: {status.get('learning_stats', {})}")
    
    orchestrator.end_collaboration()
    os.remove(db_path)
    
    print("\n[OK] 协同调度器集成学习室测试通过")


def main():
    print("ELR-SELLM 独立学习室测试\n")
    
    try:
        test_learning_studio()
        test_collaboration_with_learning()
        
        print("\n" + "="*60)
        print("[SUCCESS] 所有学习室测试通过！")
        print("="*60)
        
    except Exception as e:
        print(f"\n[ERROR] 测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
