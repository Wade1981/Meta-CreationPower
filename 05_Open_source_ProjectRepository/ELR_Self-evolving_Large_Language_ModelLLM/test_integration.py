#!/usr/bin/env python3
"""协同调度器与记忆系统集成测试"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'elr_sellm'))

from elr_sellm.services.collaboration_orchestrator import CollaborationOrchestrator


def test_integration():
    """测试协同调度器与记忆系统集成"""
    print("="*60)
    print("测试协同调度器与记忆系统集成")
    print("="*60)
    
    db_path = "./data/test_collab_memory.db"
    if os.path.exists(db_path):
        os.remove(db_path)
    
    orchestrator = CollaborationOrchestrator(db_path=db_path)
    
    print("\n[Step 1] 开始协同对话")
    result = orchestrator.start_collaboration()
    print(f"协同级别: {result['collaboration_level']}")
    print(f"记忆系统: {'已启用' if result.get('memory_enabled') else '未启用'}")
    
    print("\n[Step 2] 处理第一条输入")
    response1 = orchestrator.process_input("关于架构设计，我希望简洁", priority="HIGH")
    print(f"响应: {response1['response']['result']}")
    print(f"记忆ID: {response1.get('memory_id')}")
    print(f"相关记忆: {response1.get('related_memory_count', 0)} 条")
    
    print("\n[Step 3] 处理第二条输入")
    response2 = orchestrator.process_input("性能方面，响应速度要快", priority="NORMAL")
    print(f"响应: {response2['response']['result']}")
    print(f"记忆ID: {response2.get('memory_id')}")
    print(f"相关记忆: {response2.get('related_memory_count', 0)} 条")
    
    print("\n[Step 4] 检索相关记忆")
    response3 = orchestrator.process_input("架构和性能都很重要", priority="NORMAL")
    print(f"响应: {response3['response']['result']}")
    print(f"相关记忆: {response3.get('related_memory_count', 0)} 条")
    
    print("\n[Step 5] 获取协同状态")
    status = orchestrator.get_status()
    print(f"协同级别: {status['collaboration_level']}")
    print(f"总交互数: {status['total_interactions']}")
    print(f"记忆启用: {status.get('memory_enabled')}")
    if status.get('memory_stats'):
        print(f"记忆统计: {status['memory_stats']}")
    if status.get('related_topics'):
        print(f"相关话题: {status['related_topics']}")
    
    print("\n[Step 6] 结束协同对话")
    end_result = orchestrator.end_collaboration()
    print(f"摘要: {end_result['summary']}")
    print(f"总交互: {end_result['total_interactions']}")
    
    print("\n[OK] 协同调度器与记忆系统集成测试通过")
    
    os.remove(db_path)


def test_memory_enhancement():
    """测试记忆增强效果"""
    print("\n" + "="*60)
    print("测试记忆增强效果")
    print("="*60)
    
    db_path = "./data/test_memory_enhance.db"
    if os.path.exists(db_path):
        os.remove(db_path)
    
    orchestrator = CollaborationOrchestrator(db_path=db_path)
    orchestrator.start_collaboration()
    
    print("\n添加多轮对话:")
    inputs = [
        "我们讨论一下项目的架构设计",
        "架构要简洁清晰",
        "性能优化很重要",
        "用户体验要友好"
    ]
    
    for i, input_text in enumerate(inputs, 1):
        print(f"\n对话 {i}: {input_text}")
        response = orchestrator.process_input(input_text, priority="NORMAL")
        print(f"响应: {response['response']['result'][:60]}...")
        if response.get('related_memory_count', 0) > 0:
            print(f"[记忆增强] 相关记忆 {response['related_memory_count']} 条")
    
    print("\n\n最终记忆统计:")
    stats = orchestrator.get_memory_stats()
    print(f"上下文记忆: {stats.get('context_count', 0)}")
    print(f"主轴记忆: {stats.get('spindle_count', 0)}")
    print(f"偏好设置: {stats.get('preference_count', 0)}")
    
    print("\n[OK] 记忆增强效果测试通过")
    
    os.remove(db_path)


def main():
    print("ELR-SELLM 协同调度器与记忆系统集成测试\n")
    
    try:
        test_integration()
        test_memory_enhancement()
        
        print("\n" + "="*60)
        print("[SUCCESS] 所有集成测试通过！")
        print("="*60)
        
    except Exception as e:
        print(f"\n[ERROR] 测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
