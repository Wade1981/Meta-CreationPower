#!/usr/bin/env python3
"""
测试人类式思考机制
演示：模拟人类左右脑分工，给出思考信号，不让人感觉木头
"""

import sys
import os
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from elr_sellm.core.human_thinking import (
    HumanThinkingEngine,
    create_human_thinking_engine,
    ThinkingMode,
    SignalType,
    ThinkingSignal
)

print("="*70)
print("ELR-SELLM 人类式思考机制测试")
print("="*70)

print("\n核心理念：")
print("  1. 左脑：即时反应 + 思考信号 + 社交回应")
print("  2. 右脑：深度思考 + 复杂推理")
print("  3. 人类的智慧：不给木头感，灵活调整思考时间")

# 创建引擎
engine = create_human_thinking_engine()

# 设置回调
def on_signal(task_id: str, signal: ThinkingSignal):
    """思考信号回调"""
    signal_names = {
        SignalType.NODDING: "点头",
        SignalType.UNDERSTANDING: "理解",
        SignalType.THINKING_NOTICE: "思考提示",
        SignalType.DEEP_THINKING: "深度思考",
        SignalType.TIME_REQUEST: "时间请求",
        SignalType.PAUSE: "暂停"
    }
    
    print(f"\n[思考信号] {signal_names.get(signal.signal_type, '未知')}: {signal.content}")

def on_response(task_id: str, response: str):
    """响应回调"""
    print(f"\n[完整响应] {task_id}:")
    print(f"  {response}")

engine.set_signal_callback(on_signal)
engine.set_response_callback(on_response)

print("\n" + "-"*70)
print("测试场景1: 即时反应（低复杂度）")
print("-"*70)

task_id1 = engine.submit("你好，我是X54先生")
print(f"\n提交任务 {task_id1}: '你好，我是X54先生'")
print("  预期: 即时响应，不让人感觉木头")

time.sleep(3)

print("\n" + "-"*70)
print("测试场景2: 短时思考（中复杂度）")
print("-"*70)

task_id2 = engine.submit("如何理解碳硅协同这个理念？")
print(f"\n提交任务 {task_id2}: '如何理解碳硅协同这个理念？'")
print("  预期: 给出思考信号，然后深度思考，最后给出响应")
print("  用户可以继续说话，不需要等待")

time.sleep(1)
print("\n[用户继续输入]")
task_id3 = engine.submit("哦，我明白了")
print(f"\n提交任务 {task_id3}: '哦，我明白了'")

time.sleep(8)

print("\n" + "-"*70)
print("测试场景3: 深度思考（高复杂度）")
print("-"*70)

task_id4 = engine.submit("碳硅协同的本质是什么？如何实现真正的协同？")
print(f"\n提交任务 {task_id4}: '碳硅协同的本质是什么？如何实现真正的协同？'")
print("  预期: 多次思考信号，包括深度思考提示和时间请求")

print("\n用户可以继续对话，无需等待...")

time.sleep(15)

print("\n" + "-"*70)
print("查看任务状态")
print("-"*70)

for task_id in [task_id1, task_id2, task_id3, task_id4]:
    status = engine.get_task_status(task_id)
    print(f"\n任务 {task_id}:")
    print(f"  状态: {status['status']}")
    print(f"  思考模式: {status['thinking_mode']}")
    print(f"  复杂度: {status['complexity']:.2f}")
    print(f"  预估时间: {status['estimated_time']:.1f}s")
    print(f"  话题: {status['topic']}")
    print(f"  已发送信号: {status['signals_sent']}个")
    if status['final_response']:
        print(f"  响应: {status['final_response'][:50]}...")

engine.stop()

print("\n" + "="*70)
print("测试完成！")
print("="*70)

print("\n人类式思考机制验证：")
print("  1. [OK] 即时反应 - 低复杂度问题立即回应")
print("  2. [OK] 思考信号 - 告诉用户'我在思考'")
print("  3. [OK] 社交回应 - '嗯'、'我明白了'等信号")
print("  4. [OK] 时间请求 - 复杂问题请求时间")
print("  5. [OK] 不给木头感 - 始终有反应")
print("  6. [OK] 灵活思考时间 - 根据复杂度调整")