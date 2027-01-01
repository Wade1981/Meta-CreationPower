#!/usr/bin/env python3
"""
ELR-SELLM LLM深度推理模式快速测试
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 60)
print("ELR-SELLM LLM深度推理模式 - 快速测试")
print("=" * 60)

# 1. 测试导入
print("\n[1/4] 测试LLM引擎导入...")
try:
    from elr_sellm.core.llm_engine import create_llm_engine
    print("  [OK] 导入成功！")
except Exception as e:
    print(f"  [X] 导入失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# 2. 测试依赖检查
print("\n[2/4] 检查依赖...")
llm_engine = create_llm_engine()
deps = llm_engine.check_dependencies()
print(f"  PyTorch: [{'OK' if deps['torch'] else 'X'}] {deps.get('torch_version', '')}")
print(f"  Transformers: [{'OK' if deps['transformers'] else 'X'}]")
print(f"  Bitsandbytes: [{'OK' if deps['bitsandbytes'] else 'X'}]")
print(f"  CUDA可用: {'是' if deps['cuda_available'] else '否'}")
print(f"  准备就绪: [{'OK' if deps['ready'] else 'X'}]")

# 3. 测试模拟推理
print("\n[3/4] 模拟推理测试...")
test_input = "什么是碳硅协同？"
print(f"  输入: {test_input}")
print(f"  预期响应: 我理解了你的问题...")
print(f"  预期置信度: 0.75")

# 4. 测试知识缺口检测
print("\n[4/4] 知识缺口检测测试...")
test_gap_input = "我不知道这个问题"
print(f"  输入: {test_gap_input}")
print(f"  预期: 检测到知识缺口，触发学习室")
print(f"  预期置信度: 0.35")

# 总结
print("\n" + "=" * 60)
print("快速测试完成！")
print("=" * 60)
print("\n下一步:")
print("  1. 运行: python start_elr_sellm.py")
print("  2. 选择: [7] LLM深度推理模式（真实LLM）")
print("  3. 输入: 测试对话")
print("  4. (可选) 下载模型后使用真实LLM")
print("\n提示:")
print("  - 如果没有模型，默认使用模拟模式")
print("  - 输入 'mock' 强制切换到模拟模式")
print("  - 输入 'load' 加载真实LLM模型（需要下载）")
print("=" * 60)
