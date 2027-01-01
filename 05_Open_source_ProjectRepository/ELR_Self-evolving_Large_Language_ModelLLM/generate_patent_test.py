# coding: utf-8
"""测试专利文档生成 - 独立模型架构"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("="*70)
print("测试专利文档生成 - 独立模型架构")
print("="*70)

try:
    from elr_sellm.core.distributed_memory import DistributedMemorySystem
    from elr_sellm.core.left_brain import get_left_brain
    from elr_sellm.core.right_brain import get_right_brain
    from elr_sellm.modes.work_mode import WorkMode
    from elr_sellm.core.patent_generator import get_patent_generator
    
    print("\n[1] 初始化核心组件...")
    left_brain = get_left_brain()
    right_brain = get_right_brain()
    memory_system = DistributedMemorySystem(db_path="./memory/patent_test.db")
    
    print("[2] 创建专利生成器（独立模型）...")
    patent_generator = get_patent_generator()
    print(f"支持的技术领域: {patent_generator.get_supported_fields()}")
    
    print("\n[3] 创建工作模式实例...")
    work_mode = WorkMode(
        memory_system=memory_system,
        left_brain=left_brain,
        right_brain=right_brain,
        async_engine=None
    )
    
    print("\n[4] 通过工作模式调用专利生成器...")
    result = work_mode.process(
        user_input="双向学习机制 碳硅协同对话系统的双向学习方法及系统",
        deliverable_type='patent'
    )
    
    print("\n" + "="*70)
    print("专利文档生成成功！")
    print("="*70)
    print(f"项目ID: {result['project_id']}")
    print(f"交付物类型: {result['deliverable_type']}")
    print(f"执行时间: {result['execution_time']}秒")
    
    if result.get('deliverable'):
        deliverable = result['deliverable']
        print(f"\n交付物状态: {deliverable.get('status')}")
        print(f"专利标题: {deliverable.get('title')}")
        print(f"文件路径: {deliverable.get('file_path')}")
        
        # 显示部分内容
        content = deliverable.get('content', '')
        print("\n专利文档预览（前500字符）:")
        print("-"*50)
        print(content[:500] + "..." if len(content) > 500 else content)
        
except Exception as e:
    print("\nERROR:", str(e)[:500])
    import traceback
    traceback.print_exc()
    sys.exit(1)