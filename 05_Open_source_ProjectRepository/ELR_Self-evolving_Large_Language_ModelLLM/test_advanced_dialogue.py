#!/usr/bin/env python3
"""
测试高级对话处理流程
"""

from elr_sellm.core.left_brain import get_left_brain

def test_advanced_dialogue():
    print("===== 测试高级对话处理流程 =====")
    
    # 获取左脑实例
    brain = get_left_brain()
    
    # 测试输入
    user_input = "我需要知道如何与老师进行沟通"
    teacher_response = """你可以用以下方式来与老师进行沟通：
1. 提前准备好你要表达的观点或想法；
2. 在会议开始之前先向老师致意，并礼貌地询问老师是否可以一起讨论这个问题；
3. 将你的观点或者问题清晰、具体地表述出来，尽量避免使用过于复杂的专业术语；
4. 讨论时要注意语气平和，注意保持眼神交流，以示尊重。"""
    
    print(f"\n用户输入: {user_input}")
    print(f"老师响应: {teacher_response[:50]}...")
    
    # 执行高级对话处理
    result = brain.advanced_dialogue_process(user_input, teacher_response)
    
    print(f"\n===== 测试结果 =====")
    print(f"状态: {result.get('status')}")
    print(f"处理时间: {result.get('processing_time', 0):.2f}秒")
    print(f"最终响应:\n{result.get('final_response', '无')}")
    
    # 输出各阶段详情
    if 'schemes' in result:
        print(f"\n生成的方案数量: {len(result['schemes'])}")
        for i, scheme in enumerate(result['schemes'], 1):
            print(f"  方案{i}: {scheme['name']} - 复杂度: {scheme['complexity']}")
    
    if 'first_scoring' in result:
        print(f"\n最佳方案索引: {result['first_scoring'].get('best_scheme_idx', 0) + 1}")
    
    return result

if __name__ == "__main__":
    test_advanced_dialogue()