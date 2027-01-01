# coding: utf-8
"""测试完善后的左右脑架构"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 70)
print("测试完善后的左右脑架构")
print("=" * 70)

try:
    from elr_sellm.core.left_brain import get_left_brain
    from elr_sellm.core.right_brain import get_right_brain
    from elr_sellm.core.distributed_memory import DistributedMemorySystem
    from elr_sellm.services.dialogue_orchestrator import DialogueOrchestrator
    
    # 初始化组件
    print("\n[1] 初始化左脑...")
    left_brain = get_left_brain()
    
    print("\n[2] 初始化右脑...")
    right_brain = get_right_brain()
    
    print("\n[3] 初始化记忆系统...")
    memory_system = DistributedMemorySystem(db_path="./memory/test_architecture.db")
    
    print("\n[4] 初始化对话编排器...")
    orchestrator = DialogueOrchestrator(
        left_brain=left_brain,
        right_brain=right_brain,
        memory_system=memory_system
    )
    
    # 测试案例
    test_cases = [
        "如何看待《元创力》-纪实科幻小说",
        "请解释碳硅协同的核心原理",
        "和清寂静是什么意思？",
        "深度思考为什么重要？"
    ]
    
    print("\n" + "=" * 70)
    print("开始测试")
    print("=" * 70)
    
    for i, user_input in enumerate(test_cases, 1):
        print(f"\n[测试 {i}] 用户输入: {user_input}")
        print("-" * 50)
        
        try:
            response = orchestrator.chat(user_input)
            print(f"\n响应:")
            print("-" * 30)
            print(response.full_response)
            print(f"\n元信息:")
            print(f"  - 任务ID: {response.task_id}")
            print(f"  - 模式: {response.mode}")
            print(f"  - 执行时间: {response.execution_time:.3f}秒")
            
        except Exception as e:
            print(f"测试失败: {e}")
            import traceback
            traceback.print_exc()
    
    print("\n" + "=" * 70)
    print("测试完成！")
    print("=" * 70)
    
except Exception as e:
    print(f"\n初始化失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
