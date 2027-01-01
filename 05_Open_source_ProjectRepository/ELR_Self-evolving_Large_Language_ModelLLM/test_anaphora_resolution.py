#!/usr/bin/env python3
"""
直接测试指代消解功能
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from elr_sellm.core.unified_engine import UnifiedEngine

def run_test():
    """运行测试"""
    engine = UnifiedEngine(model_available=False)
    
    print("=" * 70)
    print("ELR-SELLM 指代消解直接测试")
    print("=" * 70)
    
    # 手动添加对话历史
    print("\n添加对话历史：")
    engine.conversation_history.append({
        'input': '我昨天去公园散步，感觉很开心',
        'intent_type': 'emotion_exchange',
        'task_category': 'emotion_exchange',
        'confidence': 0.8,
        'key_points': ['公园', '开心', '散步'],
        'sentiment': 'positive',
        'timestamp': 1.0
    })
    print("  - 我昨天去公园散步，感觉很开心")
    
    # 测试指代消解
    test_inputs = [
        '那里有好看的花吗',
        '那个地方真不错',
        '它让我心情很好'
    ]
    
    print("\n测试指代消解：")
    for test_input in test_inputs:
        print(f"\n输入: {test_input}")
        resolved = engine._resolve_anaphora(test_input)
        print(f"消解后: {resolved}")
        
        # 测试上下文关联
        context = engine._retrieve_context_related(test_input)
        print(f"找到 {len(context)} 条相关记录")
        if context:
            print(f"  相关记录: {context[0]['input'][:30]}")
    
    print("\n" + "=" * 70)
    print("测试完成！")
    print("=" * 70)

if __name__ == "__main__":
    run_test()
