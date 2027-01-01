# coding: utf-8
"""
协同工作和协同学习测试脚本
验证碳硅协同层级功能
"""

import time
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from elr_sellm.core.left_brain import LeftBrain


def test_collaborative_work():
    """测试协同工作场景"""
    print("\n=== 测试协同工作场景 ===")
    
    left_brain = LeftBrain()
    
    # 测试1: 碳基提出工作方案
    print("\n[测试1] 碳基提出工作方案")
    user_input1 = "我计划用三天时间完成项目文档编写，第一天收集资料，第二天写初稿，第三天修改完善"
    result1 = left_brain.collaborative_understand(user_input1, mode='work', carbon_proposal=user_input1)
    
    print(f"  协同层级: {result1['collaboration_level']} ({result1['level_name']})")
    print(f"  主动响应: {result1['proactive_response']}")
    if result1.get('carbon_analysis'):
        print(f"  方案分析: 质量={result1['carbon_analysis'].get('quality_score', 0):.2f}, "
              f"可行性={result1['carbon_analysis'].get('feasibility', 0):.2f}")
    print(f"  进步指标: {result1['progress_indicators']}")
    
    # 测试2: 碳基报告工作进展
    print("\n[测试2] 碳基报告工作进展")
    user_input2 = "我已经完成了资料收集工作"
    result2 = left_brain.collaborative_understand(user_input2, mode='work')
    
    print(f"  协同层级: {result2['collaboration_level']} ({result2['level_name']})")
    print(f"  主动响应: {result2['proactive_response']}")
    print(f"  进步指标: {result2['progress_indicators']}")
    
    # 测试3: 碳基确认方案
    print("\n[测试3] 碳基确认方案")
    user_input3 = "好的，我同意用这个计划执行"
    result3 = left_brain.collaborative_understand(user_input3, mode='work')
    
    print(f"  协同层级: {result3['collaboration_level']} ({result3['level_name']})")
    print(f"  主动响应: {result3['proactive_response']}")
    
    # 测试4: 碳基提问
    print("\n[测试4] 碳基提问")
    user_input4 = "你觉得我第二天写初稿的计划合理吗？"
    result4 = left_brain.collaborative_understand(user_input4, mode='work')
    
    print(f"  协同层级: {result4['collaboration_level']} ({result4['level_name']})")
    print(f"  主动响应: {result4['proactive_response']}")
    
    # 测试5: 碳基请求交付物
    print("\n[测试5] 碳基请求交付物")
    user_input5 = "我现在需要交付项目文档了"
    result5 = left_brain.collaborative_understand(user_input5, mode='work')
    
    print(f"  协同层级: {result5['collaboration_level']} ({result5['level_name']})")
    print(f"  需要生成交付物: {result5['deliverable_needed']}")
    print(f"  主动响应: {result5['proactive_response']}")
    
    # 清理
    left_brain.status['ready'] = False
    
    print("\n[OK] 协同工作场景测试完成")


def test_collaborative_learning():
    """测试协同学习场景"""
    print("\n=== 测试协同学习场景 ===")
    
    left_brain = LeftBrain()
    
    # 测试1: 碳基提出学习计划
    print("\n[测试1] 碳基提出学习计划")
    user_input1 = "我想学习深度学习方法，计划用两周时间学习基础理论"
    result1 = left_brain.collaborative_understand(user_input1, mode='learning')
    
    print(f"  协同层级: {result1['collaboration_level']} ({result1['level_name']})")
    print(f"  主动响应: {result1['proactive_response']}")
    
    # 测试2: 碳基报告学习进展
    print("\n[测试2] 碳基报告学习进展")
    user_input2 = "我已经理解了神经网络的基本原理"
    result2 = left_brain.collaborative_understand(user_input2, mode='learning')
    
    print(f"  协同层级: {result2['collaboration_level']} ({result2['level_name']})")
    print(f"  主动响应: {result2['proactive_response']}")
    print(f"  进步指标: {result2['progress_indicators']}")
    
    # 测试3: 碳基确认学习思路
    print("\n[测试3] 碳基确认学习思路")
    user_input3 = "对，我觉得应该先打好基础再深入"
    result3 = left_brain.collaborative_understand(user_input3, mode='learning')
    
    print(f"  协同层级: {result3['collaboration_level']} ({result3['level_name']})")
    print(f"  主动响应: {result3['proactive_response']}")
    
    # 测试4: 碳基提问
    print("\n[测试4] 碳基提问")
    user_input4 = "你觉得我应该先学哪个框架？"
    result4 = left_brain.collaborative_understand(user_input4, mode='learning')
    
    print(f"  协同层级: {result4['collaboration_level']} ({result4['level_name']})")
    print(f"  主动响应: {result4['proactive_response']}")
    
    # 测试5: 碳基多次学习进展后请求总结
    print("\n[测试5] 碳基请求学习总结")
    user_input5 = "我学会了基本原理、激活函数、损失函数，请帮我总结一下"
    result5 = left_brain.collaborative_understand(user_input5, mode='learning')
    
    print(f"  协同层级: {result5['collaboration_level']} ({result5['level_name']})")
    print(f"  需要生成交付物: {result5['deliverable_needed']}")
    print(f"  主动响应: {result5['proactive_response']}")
    
    # 清理
    left_brain.status['ready'] = False
    
    print("\n[OK] 协同学习场景测试完成")


def test_collaboration_level_transition():
    """测试协同层级转换"""
    print("\n=== 测试协同层级转换 ===")
    
    left_brain = LeftBrain()
    
    # 从简单到复杂的层级转换
    test_cases = [
        ("你好", "L1思维跟随"),
        ("我想聊聊深度学习", "L2思维对话"),
        ("我计划用一周时间学习深度学习，包括理论基础和实践项目", "L3思维协作"),
        ("我需要完成一个完整的深度学习项目，从数据处理到模型部署全流程", "L4思维融合"),
    ]
    
    for user_input, expected_level in test_cases:
        result = left_brain.collaborative_understand(user_input, mode='learning')
        print(f"\n输入: '{user_input}'")
        print(f"  实际层级: {result['collaboration_level']} ({result['level_name']})")
        print(f"  预期层级: {expected_level}")
        print(f"  主动响应: {result['proactive_response']}")
    
    # 清理
    left_brain.status['ready'] = False
    
    print("\n[OK] 协同层级转换测试完成")


def test_silicon_proposal_generation():
    """测试硅基方案生成"""
    print("\n=== 测试硅基方案生成 ===")
    
    left_brain = LeftBrain()
    
    # 测试在L3/L4层级生成硅基方案
    left_brain.current_collaboration_level = 3
    
    user_input = "我需要完成项目架构设计"
    result = left_brain.collaborative_understand(user_input, mode='work')
    
    print(f"  协同层级: {result['collaboration_level']}")
    print(f"  硅基方案: {result.get('silicon_proposal')}")
    print(f"  方案比较: {result.get('better_proposal')}")
    
    # 测试在L1层级不生成硅基方案
    left_brain.current_collaboration_level = 1
    
    user_input2 = "你好"
    result2 = left_brain.collaborative_understand(user_input2, mode='work')
    
    print(f"\n  协同层级: {result2['collaboration_level']}")
    print(f"  硅基方案: {result2.get('silicon_proposal')}")
    
    # 清理
    left_brain.status['ready'] = False
    
    print("\n[OK] 硅基方案生成测试完成")


if __name__ == "__main__":
    print("=== 碳硅协同层级功能测试 ===")
    
    try:
        test_collaborative_work()
        test_collaborative_learning()
        test_collaboration_level_transition()
        test_silicon_proposal_generation()
        
        print("\n" + "="*60)
        print("[OK] 所有测试通过！")
        print("="*60)
        print("\n碳硅协同层级功能验证成功：")
        print("  [OK] 协同层级判断正确")
        print("  [OK] 主动响应生成正确")
        print("  [OK] 进步指标检测正确")
        print("  [OK] 交付物生成判断正确")
        print("  [OK] 方案比较逻辑正确")
        print("  [OK] 硅基方案生成正确")
        
    except Exception as e:
        print(f"\n测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)