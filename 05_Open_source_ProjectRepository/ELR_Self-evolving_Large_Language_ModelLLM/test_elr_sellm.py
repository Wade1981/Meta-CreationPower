#!/usr/bin/env python3
"""ELR-SELLM 基础架构测试脚本"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from elr_sellm.core import (
    FrequencyResonator,
    ThoughtChainManager,
    MemoryChainSystem,
    AsyncDialogEngine,
    MemoryCalibrator,
    SelfIterationEngine,
    IntentParser,
    AbilityDispatcher,
    KnowledgeModel,
    CreationModel,
    CalculationModel,
    ConversationModel
)

from elr_sellm.services import (
    CollaborationOrchestrator,
    FrequencyResonatorService,
    VisualizationService
)

from elr_sellm.infra import (
    MemoryStore,
    KnowledgeGraph,
    FeedbackLibrary
)

def test_core_components():
    """测试核心组件"""
    print("=" * 60)
    print("测试核心组件")
    print("=" * 60)
    
    # 测试频率共振器
    print("\n1. 频率共振器测试")
    resonator = FrequencyResonator()
    emotion = resonator.analyze_emotion("今天很开心！")
    print(f"   情感分析: {emotion}")
    response = resonator.resonate("你好啊")
    print(f"   共振响应: {response}")
    
    # 测试思维链管理器
    print("\n2. 思维链管理器测试")
    tcm = ThoughtChainManager()
    chain_id = tcm.create_chain("测试思考")
    print(f"   创建思维链: {chain_id}")
    
    # 测试记忆链系统
    print("\n3. 记忆链系统测试")
    mcs = MemoryChainSystem()
    mem_id = mcs.encode_memory("测试记忆", "short")
    print(f"   创建记忆: {mem_id}")
    
    # 测试异步对话引擎
    print("\n4. 异步对话引擎测试")
    ade = AsyncDialogEngine(max_workers=2)
    task_id = ade.submit_task("测试异步任务", "HIGH")
    print(f"   提交任务: {task_id}")
    ade.stop()
    
    # 测试意图解析器
    print("\n5. 意图解析器测试")
    parser = IntentParser()
    intent = parser.parse("什么是人工智能？")
    print(f"   意图解析: {intent}")
    
    # 测试能力调度器
    print("\n6. 能力调度器测试")
    dispatcher = AbilityDispatcher()
    dispatcher.register_model("knowledge", KnowledgeModel())
    result = dispatcher.dispatch("knowledge", "测试知识问答")
    print(f"   调度结果: {result['status']}")
    
    print("\n[OK] 所有核心组件测试通过！")

def test_services():
    """测试服务层"""
    print("\n" + "=" * 60)
    print("测试服务层")
    print("=" * 60)
    
    # 测试协同调度器
    print("\n1. 协同调度器测试")
    orchestrator = CollaborationOrchestrator()
    result = orchestrator.start_collaboration()
    print(f"   启动协同: {result['status']}")
    
    # 测试频率共振服务
    print("\n2. 频率共振服务测试")
    frs = FrequencyResonatorService()
    result = frs.tune_frequency("我很高兴！")
    print(f"   共振分数: {result['resonance_score']}")
    
    # 测试可视化服务
    print("\n3. 可视化服务测试")
    vs = VisualizationService()
    viz = vs.visualize_thinking(["步骤1", "步骤2", "步骤3"])
    print("   可视化输出:\n", viz[:100] + "...")
    
    print("\n[OK] 所有服务层测试通过！")

def test_infra():
    """测试基础设施层"""
    print("\n" + "=" * 60)
    print("测试基础设施层")
    print("=" * 60)
    
    # 测试记忆存储
    print("\n1. 记忆存储测试")
    ms = MemoryStore()
    mem_id = ms.save_short_term("测试存储")
    print(f"   保存记忆: {mem_id}")
    
    # 测试知识图谱
    print("\n2. 知识图谱测试")
    kg = KnowledgeGraph()
    kg.add_node("test", "测试节点")
    print(f"   图谱统计: {kg.get_stats()}")
    
    # 测试反馈库
    print("\n3. 反馈库测试")
    fl = FeedbackLibrary()
    fb_id = fl.add_feedback("测试输入", "测试响应", 4)
    print(f"   添加反馈: {fb_id}")
    
    print("\n[OK] 所有基础设施层测试通过！")

def test_integration():
    """测试集成功能"""
    print("\n" + "=" * 60)
    print("测试集成功能")
    print("=" * 60)
    
    # 创建完整的协同对话
    print("\n1. 完整协同对话测试")
    orchestrator = CollaborationOrchestrator()
    frs = FrequencyResonatorService()
    vs = VisualizationService()
    
    orchestrator.start_collaboration()
    
    user_inputs = ["你好！", "什么是碳硅协同？", "谢谢！"]
    
    for input_text in user_inputs:
        print(f"\n   用户: {input_text}")
        
        # 频率共振
        resonance = frs.tune_frequency(input_text)
        print(f"   共振响应: {resonance['response']}")
        
        # 处理输入
        result = orchestrator.process_input(input_text)
        print(f"   处理结果: {result['response']['result']}")
    
    orchestrator.end_collaboration()
    
    print("\n[OK] 集成测试通过！")

def main():
    """主测试函数"""
    print("=" * 60)
    print("ELR-SELLM 基础架构测试")
    print("=" * 60)
    
    try:
        test_core_components()
        test_services()
        test_infra()
        test_integration()
        
        print("\n" + "=" * 60)
        print("[SUCCESS] 所有测试通过！")
        print("=" * 60)
        
    except Exception as e:
        print(f"\n[ERROR] 测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()