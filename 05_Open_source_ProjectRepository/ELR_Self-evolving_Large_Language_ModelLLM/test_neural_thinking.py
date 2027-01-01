#!/usr/bin/env python3
"""神经网络思考系统测试"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'elr_sellm'))

from elr_sellm.core.neural_thinking import (
    NeuralIntentParser,
    NeuralReasoningEngine,
    NeuralTaskDecomposer,
    NeuralAbilityLayer,
    NeuralThinkingSystem
)


def test_neural_intent_parser():
    """测试意图解析器"""
    print("="*60)
    print("测试神经网络风格意图解析器")
    print("="*60)
    
    parser = NeuralIntentParser()
    
    test_cases = [
        "什么是异步对话模式",
        "帮我写一段代码",
        "计算2+2*3",
        "你好，最近怎么样",
        "设计一个系统架构",
        "你回答错了，应该是这样"
    ]
    
    for test in test_cases:
        result = parser.parse(test)
        print(f"\n输入: {test}")
        print(f"  意图: {result['intent_type']}")
        print(f"  优先级: {result['priority']}")
        print(f"  置信度: {result['confidence']:.2f}")
        print(f"  实体: {result['entities']}")
    
    print("\n[OK] 意图解析器测试通过")


def test_neural_reasoning_engine():
    """测试深度推理引擎"""
    print("\n" + "="*60)
    print("测试神经网络风格深度推理引擎")
    print("="*60)
    
    engine = NeuralReasoningEngine()
    
    result = engine.reason("什么是碳硅协同")
    
    print("\n推理步骤:")
    for step in result['thinking_steps']:
        print(f"  [{step['step']}] {step['description']} (置信度: {step['confidence']:.2f})")
    
    print(f"\n推理链类型: {result['reasoning_chain']['chain_type']}")
    print(f"结论: {result['conclusion']}")
    print(f"总体置信度: {result['confidence']:.2f}")
    
    print("\n[OK] 深度推理引擎测试通过")


def test_neural_task_decomposer():
    """测试任务拆解器"""
    print("\n" + "="*60)
    print("测试神经网络风格任务拆解器")
    print("="*60)
    
    decomposer = NeuralTaskDecomposer()
    
    result = decomposer.decompose("设计一个分布式系统架构")
    
    print(f"\n任务类型: {result['task_type']}")
    print(f"原始任务: {result['original_task']}")
    print(f"预计步骤: {result['estimated_steps']}")
    
    print("\n子任务:")
    for subtask in result['subtasks']:
        print(f"  - {subtask['name']} (优先级: {result['priorities'][subtask['id']]})")
    
    print("\n[OK] 任务拆解器测试通过")


def test_neural_ability_layer():
    """测试能力层"""
    print("\n" + "="*60)
    print("测试神经网络风格能力层")
    print("="*60)
    
    ability_layer = NeuralAbilityLayer()
    
    test_cases = [
        ('knowledge', '什么是机器学习'),
        ('creation', '写一首诗'),
        ('calculation', '100+200*3'),
        ('conversation', '今天天气怎么样'),
        ('command', '帮我打开文件')
    ]
    
    for task_type, content in test_cases:
        result = ability_layer.execute(task_type, content)
        print(f"\n类型: {task_type}")
        print(f"输入: {content}")
        print(f"结果: {result['result']['content']}")
        print(f"置信度: {result['confidence']:.2f}")
        print(f"耗时: {result['latency']}s")
    
    print("\n[OK] 能力层测试通过")


def test_neural_thinking_system():
    """测试完整的思考系统"""
    print("\n" + "="*60)
    print("测试完整的神经网络思考系统")
    print("="*60)
    
    system = NeuralThinkingSystem()
    
    result = system.process("什么是碳硅协同")
    
    print("\n处理结果:")
    print(f"总体置信度: {result['total_confidence']:.2f}")
    print(f"最终响应: {result['final_response']}")
    
    print("\n意图解析:")
    intent = result['full_results']['intent_parsing']
    print(f"  意图类型: {intent['intent_type']}")
    print(f"  优先级: {intent['priority']}")
    
    print("\n深度推理:")
    reasoning = result['full_results']['reasoning']
    for step in reasoning['thinking_steps']:
        print(f"  [{step['step']}] {step['description']}")
    
    print("\n任务拆解:")
    decomposition = result['full_results']['task_decomposition']
    print(f"  任务类型: {decomposition['task_type']}")
    print(f"  子任务数: {decomposition['estimated_steps']}")
    
    print("\n能力执行:")
    execution = result['full_results']['execution']
    print(f"  能力类型: {execution['ability_type']}")
    print(f"  结果: {execution['result']['content']}")
    
    print("\n[OK] 完整思考系统测试通过")


def test_thinking_steps():
    """测试思考步骤输出"""
    print("\n" + "="*60)
    print("测试思考步骤输出")
    print("="*60)
    
    system = NeuralThinkingSystem()
    
    steps = system.get_thinking_steps("设计一个智能系统")
    
    print("\n完整思考过程:")
    for i, step in enumerate(steps, 1):
        print(f"{i}. [{step['stage']}] {step['step']}")
    
    print("\n[OK] 思考步骤测试通过")


def main():
    print("ELR-SELLM 神经网络思考系统测试\n")
    
    try:
        test_neural_intent_parser()
        test_neural_reasoning_engine()
        test_neural_task_decomposer()
        test_neural_ability_layer()
        test_neural_thinking_system()
        test_thinking_steps()
        
        print("\n" + "="*60)
        print("[SUCCESS] 所有神经网络思考系统测试通过！")
        print("="*60)
        
    except Exception as e:
        print(f"\n[ERROR] 测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
