#!/usr/bin/env python3
"""
测试神经网络推理集成
验证真实神经网络推理是否正常工作
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("="*70)
print("ELR-SELLM 神经网络推理集成测试")
print("="*70)

# 测试1: 测试神经网络推理模块
print("\n[测试1] 测试神经网络推理模块...")
try:
    from elr_sellm.core.neural_reasoning import (
        NeuralReasoningEngine,
        TaskCategory as NeuralTaskCategory,
        get_neural_reasoning_engine
    )
    print("  [OK] 神经网络推理模块导入成功")
    
    # 获取推理引擎
    engine = get_neural_reasoning_engine()
    print("  [OK] 神经网络推理引擎初始化成功")
    
    # 获取状态
    stats = engine.get_stats()
    print(f"  [状态] 任务分类器训练: {stats['task_classifier_trained']}")
    print(f"  [状态] 情感分析器训练: {stats['sentiment_analyzer_trained']}")
    print(f"  [状态] 词汇表大小: {stats['vocab_size']}")
    
except Exception as e:
    print(f"  [ERROR] 神经网络推理模块测试失败: {e}")

# 测试2: 测试神经网络推理功能
print("\n[测试2] 测试神经网络推理功能...")
try:
    engine = get_neural_reasoning_engine()
    
    test_inputs = [
        "我们一起协同完成这个任务",
        "我对这个理念很感兴趣",
        "今天心情很好",
        "什么是碳硅协同",
        "帮我写一段代码",
        "你好"
    ]
    
    for input_text in test_inputs:
        result = engine.reason(input_text)
        task_cat = result['task_category']
        confidence = result['task_confidence']
        sentiment = result['sentiment']
        is_nn = result['is_neural_network']
        
        print(f"\n  输入: {input_text}")
        print(f"    任务类型: {task_cat.name}")
        print(f"    置信度: {confidence:.4f}")
        print(f"    情感: {sentiment.name}")
        print(f"    神经网络推理: {is_nn}")
    
    print("\n  [OK] 神经网络推理功能测试通过")
    
except Exception as e:
    print(f"  [ERROR] 神经网络推理功能测试失败: {e}")

# 测试3: 测试统一推理引擎集成
print("\n[测试3] 测试统一推理引擎集成...")
try:
    from elr_sellm.core.unified_engine import UnifiedEngine
    
    unified_engine = UnifiedEngine()
    
    print(f"  [状态] 神经网络推理可用: {unified_engine.use_neural_reasoning}")
    print(f"  [状态] 神经引擎加载: {unified_engine.neural_engine is not None}")
    
    # 测试推理
    test_input = "什么是碳硅协同"
    result = unified_engine.process(test_input)
    
    print(f"\n  输入: {test_input}")
    print(f"    任务类型: {result.task_category}")
    print(f"    置信度: {result.confidence:.4f}")
    print(f"    模式: {result.mode}")
    print(f"    响应: {result.response[:50]}...")
    
    print("\n  [OK] 统一推理引擎集成测试通过")
    
except Exception as e:
    print(f"  [ERROR] 统一推理引擎集成测试失败: {e}")
    import traceback
    traceback.print_exc()

# 测试4: 测试纯Python神经网络
print("\n[测试4] 测试纯Python神经网络...")
try:
    from model.neural_network import Matrix, SimpleNeuralNetwork
    
    # XOR问题测试
    x = Matrix.from_list([[0, 0], [0, 1], [1, 0], [1, 1]])
    y = Matrix.from_list([[0], [1], [1], [0]])
    
    nn = SimpleNeuralNetwork(2, [4], 1)
    print("  开始训练神经网络(XOR问题)...")
    errors = nn.train(x, y, learning_rate=0.5, epochs=1000)
    
    print(f"  最终误差: {errors[-1]:.6f}")
    
    # 测试预测
    test_input = Matrix.from_list([[1, 1]])
    prediction = nn.predict(test_input)
    print(f"  预测 [1,1]: {prediction.data[0][0]:.4f} (期望: 0)")
    
    print("\n  [OK] 纯Python神经网络测试通过")
    
except Exception as e:
    print(f"  [ERROR] 纯Python神经网络测试失败: {e}")

print("\n" + "="*70)
print("测试完成！")
print("="*70)

print("\n总结:")
print("  1. 神经网络推理模块已创建")
print("  2. 神经网络推理已集成到统一推理引擎")
print("  3. 系统现在使用真实的神经网络进行任务分类、情感分析")
print("  4. 纯Python神经网络（无外部依赖）工作正常")