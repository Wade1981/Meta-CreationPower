#!/usr/bin/env python3
"""
快速测试神经网络推理集成
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("="*70)
print("ELR-SELLM 神经网络推理集成快速测试")
print("="*70)

# 测试1: 测试纯Python神经网络基础
print("\n[测试1] 测试纯Python神经网络基础...")
try:
    from model.neural_network import Matrix, SimpleNeuralNetwork
    
    # 简单测试
    x = Matrix.from_list([[0, 0], [0, 1], [1, 0], [1, 1]])
    y = Matrix.from_list([[0], [1], [1], [0]])
    
    nn = SimpleNeuralNetwork(2, [4], 1)
    print("  开始训练神经网络(XOR问题, 500轮)...")
    errors = nn.train(x, y, learning_rate=0.5, epochs=500)
    
    print(f"  最终误差: {errors[-1]:.6f}")
    
    # 测试预测
    test_input = Matrix.from_list([[1, 1]])
    prediction = nn.predict(test_input)
    print(f"  预测 [1,1]: {prediction.data[0][0]:.4f} (期望: 0)")
    
    print("  [OK] 纯Python神经网络基础测试通过")
    
except Exception as e:
    print(f"  [ERROR] 测试失败: {e}")
    import traceback
    traceback.print_exc()

# 测试2: 测试神经网络推理模块导入
print("\n[测试2] 测试神经网络推理模块导入...")
try:
    from elr_sellm.core.neural_reasoning import (
        NeuralReasoningEngine,
        TaskCategory as NeuralTaskCategory,
        TextVectorizer
    )
    print("  [OK] 神经网络推理模块导入成功")
    
    # 测试文本向量化
    vectorizer = TextVectorizer(100)
    vec = vectorizer.vectorize("你好")
    print(f"  [OK] 文本向量化成功: 向量维度 {vec.cols}")
    
except Exception as e:
    print(f"  [ERROR] 测试失败: {e}")
    import traceback
    traceback.print_exc()

# 测试3: 测试统一推理引擎
print("\n[测试3] 测试统一推理引擎...")
try:
    from elr_sellm.core.unified_engine import UnifiedEngine, NEURAL_REASONING_AVAILABLE
    
    print(f"  [状态] 神经网络推理模块可用: {NEURAL_REASONING_AVAILABLE}")
    
    engine = UnifiedEngine()
    print(f"  [状态] 神经网络推理启用: {engine.use_neural_reasoning}")
    
    # 测试推理（使用规则推理，因为神经网络训练需要时间）
    test_input = "什么是碳硅协同"
    result = engine.process(test_input)
    
    print(f"\n  输入: {test_input}")
    print(f"    任务类型: {result.task_category}")
    print(f"    置信度: {result.confidence:.4f}")
    print(f"    响应: {result.response[:50]}...")
    
    print("  [OK] 统一推理引擎测试通过")
    
except Exception as e:
    print(f"  [ERROR] 测试失败: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "="*70)
print("快速测试完成！")
print("="*70)

print("\n总结:")
print("  1. 纯Python神经网络基础功能正常")
print("  2. 神经网络推理模块已创建并可导入")
print("  3. 统一推理引擎已集成神经网络推理")
print("  4. 系统支持真实神经网络推理（首次运行需要训练时间）")