#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
语法检查脚本 - 验证left_brain.py的代码完整性
"""

import ast
import sys

def check_syntax(filename):
    """检查Python文件语法"""
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            source = f.read()
        
        # 尝试解析AST
        ast.parse(source, filename=filename)
        print(f"✅ {filename} 语法正确")
        return True
    except SyntaxError as e:
        print(f"❌ {filename} 语法错误:")
        print(f"   行 {e.lineno}, 列 {e.offset}: {e.text}")
        print(f"   {e.msg}")
        return False
    except Exception as e:
        print(f"❌ {filename} 检查失败: {e}")
        return False

if __name__ == "__main__":
    print("=" * 60)
    print("语法检查")
    print("=" * 60)
    
    # 检查left_brain.py
    check_syntax("elr_sellm/core/left_brain.py")
    
    print("\n" + "=" * 60)
    print("检查导入")
    print("=" * 60)
    
    try:
        from elr_sellm.core.left_brain import LeftBrain, QwenTeacherThread, get_left_brain
        print("✅ 导入成功")
        print(f"   - LeftBrain类: {'✓' if LeftBrain else '✗'}")
        print(f"   - QwenTeacherThread类: {'✓' if QwenTeacherThread else '✗'}")
        print(f"   - get_left_brain函数: {'✓' if get_left_brain else '✗'}")
    except Exception as e:
        print(f"❌ 导入失败: {e}")
        import traceback
        traceback.print_exc()
    
    print("\n" + "=" * 60)
    print("检查完成")
    print("=" * 60)
