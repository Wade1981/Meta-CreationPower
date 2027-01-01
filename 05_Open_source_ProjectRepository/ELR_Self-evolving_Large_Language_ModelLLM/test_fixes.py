#!/usr/bin/env python3
"""测试修复的两个问题"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("测试1: 检查right_brain.py的f-string语法...")
try:
    from elr_sellm.core.right_brain import RightBrain
    print("  ✓ right_brain.py 导入成功 - f-string语法错误已修复")
except SyntaxError as e:
    print(f"  ✗ right_brain.py 语法错误: {e}")
except Exception as e:
    print(f"  ! right_brain.py 其他错误: {e}")

print("\n测试2: 检查create_carbon_silicon_fusion_engine参数...")
try:
    from elr_sellm.core import create_carbon_silicon_fusion_engine
    # 测试只传递knowledge_base和device参数
    result = create_carbon_silicon_fusion_engine(knowledge_base=None, device='cpu')
    print("  ✓ create_carbon_silicon_fusion_engine调用成功 - 参数错误已修复")
except TypeError as e:
    print(f"  ✗ create_carbon_silicon_fusion_engine 参数错误: {e}")
except Exception as e:
    print(f"  ! create_carbon_silicon_fusion_engine 其他错误: {e}")

print("\n测试完成！")