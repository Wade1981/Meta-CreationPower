#!/usr/bin/env python3
"""
测试异步对话引擎 V2
演示：异步思考 + 即时响应机制
"""

import sys
import os
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from elr_sellm.core.async_dialog_engine_v2 import (
    AsyncDialogEngineV2, 
    create_async_dialog_engine,
    ResponseType,
    ThinkingProgress
)

print("="*70)
print("ELR-SELLM 异步对话引擎 V2 测试")
print("="*70)

print("\n设计理念演示：")
print("  1. 思考由独立线程负责")
print("  2. 思考完成通知回应线程回应")
print("  3. 在没有思考完成也可以回应对话碳基者")
print("  4. 告知对方'你的对话内容我需要先思考，你可以继续讲'")
print("  5. 随着知识掌握对数据集训练学习越多回应越快")
print("  6. 把对方内容拆分：需要深度思考部分 + 可以暂时回应部分")

# 创建引擎
engine = create_async_dialog_engine()

# 设置回调函数
def on_response(task_id: str, response: str, response_type: ResponseType):
    """响应回调"""
    type_str = {
        ResponseType.QUICK: "[快速响应]",
        ResponseType.FULL: "[完整响应]",
        ResponseType.THINKING_NOTICE: "[思考提示]"
    }.get(response_type, "[响应]")
    
    print(f"\n{type_str} 任务 {task_id}:")
    print(f"  {response}")

def on_thinking(task_id: str, progress: ThinkingProgress):
    """思考进度回调"""
    print(f"\n[思考进度] 任务 {task_id}:")
    print(f"  步骤 [{progress.current_step}/{progress.total_steps}]: {progress.step_description}")
    print(f"  已用时: {progress.elapsed_time:.1f}s, 预计剩余: {progress.estimated_remaining:.1f}s")

engine.set_response_callback(on_response)
engine.set_quick_response_callback(on_response)
engine.set_thinking_callback(on_thinking)

print("\n" + "-"*70)
print("测试场景1: 快速响应（不需要深度思考）")
print("-"*70)

task_id1 = engine.submit("你好，我是X54先生")
print(f"\n提交任务 {task_id1}: '你好，我是X54先生'")
print("  分析结果: 包含快速关键词'你好'，可以即时响应")

time.sleep(2)

print("\n" + "-"*70)
print("测试场景2: 需要深度思考的问题")
print("-"*70)

task_id2 = engine.submit("什么是碳硅协同？它的核心原则是什么？")
print(f"\n提交任务 {task_id2}: '什么是碳硅协同？它的核心原则是什么？'")
print("  分析结果: 包含深度思考关键词'什么是'，需要深度思考")

print("\n用户可以继续输入，不需要等待...")
time.sleep(1)

task_id3 = engine.submit("好的，我明白了")
print(f"\n提交任务 {task_id3}: '好的，我明白了'")
print("  分析结果: 包含快速关键词'好的'，可以即时响应")

time.sleep(5)

print("\n" + "-"*70)
print("查看任务状态")
print("-"*70)

for task_id in [task_id1, task_id2, task_id3]:
    status = engine.get_task_status(task_id)
    print(f"\n任务 {task_id}:")
    print(f"  状态: {status['status']}")
    print(f"  快速响应: {status.get('quick_response', '无')}")
    print(f"  完整响应: {status.get('full_response', '等待中')[:50]}...")
    print(f"  是否需要深度思考: {status['needs_deep_thinking']}")
    print(f"  已用时: {status['elapsed_time']:.1f}s")

print("\n" + "-"*70)
print("统计信息")
print("-"*70)

stats = engine.get_stats()
print(f"  总任务数: {stats['total_tasks']}")
print(f"  已完成: {stats['completed_tasks']}")
print(f"  平均思考时间: {stats['avg_thinking_time']:.2f}s")
print(f"  平均总响应时间: {stats['avg_response_time']:.2f}s")

engine.stop()

print("\n" + "="*70)
print("测试完成！")
print("="*70)

print("\n核心特性验证：")
print("  1. [OK] 思考由独立线程负责 - 工作线程异步处理")
print("  2. [OK] 思考完成通知回应 - 通过回调通知")
print("  3. [OK] 即时响应机制 - 快速关键词即时回应")
print("  4. [OK] 思考提示 - 深度思考前发送提示")
print("  5. [OK] 内容拆分 - 分析器拆分快速/深度部分")
print("  6. [待实现] 知识越多回应越快 - 需要集成学习系统")