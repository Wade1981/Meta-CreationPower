
# -*- coding: utf-8 -*-
"""测试语义引擎集成"""

import sys
import os

# 确保工作目录正确
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 70)
print("测试语义引擎集成")
print("=" * 70)

print("\n1. 测试导入 deep_semantic_transformer...")
try:
    from elr_sellm.core.deep_semantic_transformer import get_semantic_engine
    print("   ✓ deep_semantic_transformer 导入成功")
    
    semantic_engine = get_semantic_engine()
    print(f"   ✓ 语义引擎初始化成功")
    
    # 测试简单功能
    test_text = "夏天很热"
    result = semantic_engine.understand(test_text)
    print(f"   ✓ 语义理解测试: {result}")
    
except Exception as e:
    print(f"   ✗ 错误: {e}")
    import traceback
    traceback.print_exc()

print("\n2. 测试导入 left_brain...")
try:
    from elr_sellm.core.left_brain import get_left_brain
    print("   ✓ left_brain 导入成功")
    
    left_brain = get_left_brain()
    print(f"   ✓ 左脑初始化成功")
    
    # 检查语义引擎是否可用
    print(f"   - 语义引擎可用: {hasattr(left_brain, 'semantic_engine') and left_brain.semantic_engine is not None")
    print(f"   - 语义空间地图大小: {len(getattr(left_brain, 'semantic_space_map', {})) if hasattr(left_brain, 'semantic_space_map') else 0")
    
except Exception as e:
    print(f"   ✗ 错误: {e}")
    import traceback
    traceback.print_exc()

print("\n3. 测试导入 dialogue_orchestrator...")
try:
    from elr_sellm.services.dialogue_orchestrator import DialogueOrchestrator
    print("   ✓ dialogue_orchestrator 导入成功")
except Exception as e:
    print(f"   ✗ 错误: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 70)
print("测试完成！")
print("=" * 70)
