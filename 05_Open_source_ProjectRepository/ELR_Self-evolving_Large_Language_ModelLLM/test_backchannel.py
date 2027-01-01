# coding: utf-8
"""测试接话识别和任务ID延续机制"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("="*70)
print("测试接话识别和任务ID延续机制")
print("="*70)

try:
    from elr_sellm.services.dialogue_orchestrator import DialogueOrchestrator
    from elr_sellm.core.distributed_memory import DistributedMemorySystem
    from elr_sellm.core.left_brain import get_left_brain
    from elr_sellm.core.right_brain import get_right_brain
    
    # 初始化组件
    left_brain = get_left_brain()
    right_brain = get_right_brain()
    memory_system = DistributedMemorySystem(db_path="./memory/test_backchannel.db")
    
    # 创建对话编排器
    orchestrator = DialogueOrchestrator(
        left_brain=left_brain,
        right_brain=right_brain,
        memory_system=memory_system
    )
    
    print("\n[测试场景1] 正常对话 -> 接话 -> 继续对话")
    print("-"*50)
    
    # 第一轮：正常对话
    print("\n[第一轮] 用户: 你认为碳硅协同的核心是什么？")
    response1 = orchestrator.chat("你认为碳硅协同的核心是什么？")
    print(f"         任务ID: {response1.task_id}")
    print(f"         模式: {response1.mode}")
    
    # 第二轮：接话（用户问"你想了解哪些啊"）
    print("\n[第二轮] 用户: 你想了解哪些啊")
    response2 = orchestrator.chat("你想了解哪些啊")
    print(f"         任务ID: {response2.task_id}")
    print(f"         模式: {response2.mode}")
    
    # 第三轮：继续接话
    print("\n[第三轮] 用户: 继续说")
    response3 = orchestrator.chat("继续说")
    print(f"         任务ID: {response3.task_id}")
    print(f"         模式: {response3.mode}")
    
    # 检查任务ID延续
    print("\n[验证任务ID延续]")
    prefix1 = response1.task_id[:14]  # task_xxxxxx
    prefix2 = response2.task_id[:14]
    prefix3 = response3.task_id[:14]
    
    print(f"任务1前缀: {prefix1}")
    print(f"任务2前缀: {prefix2}")
    print(f"任务3前缀: {prefix3}")
    print(f"前缀是否一致: {prefix1 == prefix2 == prefix3}")
    
    round1 = int(response1.task_id[-2:])
    round2 = int(response2.task_id[-2:])
    round3 = int(response3.task_id[-2:])
    print(f"对话轮次: {round1} -> {round2} -> {round3}")
    print(f"轮次是否递增: {round1 < round2 < round3}")
    
    # 测试场景2：新任务（非接话）
    print("\n\n[测试场景2] 新任务开始（非接话）")
    print("-"*50)
    print("\n[第四轮] 用户: 请给我介绍一下ELR系统")
    response4 = orchestrator.chat("请给我介绍一下ELR系统")
    print(f"         任务ID: {response4.task_id}")
    print(f"         新模式前缀: {response4.task_id[:14]}")
    print(f"         是否为新任务: {response4.task_id[:14] != prefix1}")
    
    print("\n" + "="*70)
    print("测试完成！")
    print("="*70)
    
except Exception as e:
    print(f"\nERROR: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)