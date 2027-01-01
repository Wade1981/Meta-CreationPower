#!/usr/bin/env python3
# 测试异步对话功能

import sys
import os
sys.path.insert(0, '.')

from silicon_partner.core.async_thinking_engine import ResponseScheduler, ResponsePriority

print("="*60)
print("Async Thinking Engine Test")
print("="*60)

print("\n[1] 创建调度器...")
scheduler = ResponseScheduler()
print("  OK")

print("\n[2] 提交多个任务（模拟连续输入）...")
print("  输入1: '你好，我有一个紧急问题！'")
r1 = scheduler.process_input("你好，我有一个紧急问题！")
print(f"    任务ID: {r1['task_id']}, 优先级: {r1['priority']}")

print("  输入2: '这个问题有点复杂，需要仔细思考'")
r2 = scheduler.process_input("这个问题有点复杂，需要仔细思考")
print(f"    任务ID: {r2['task_id']}, 优先级: {r2['priority']}")

print("  输入3: '帮我分析一下这个数据'")
r3 = scheduler.process_input("帮我分析一下这个数据")
print(f"    任务ID: {r3['task_id']}, 优先级: {r3['priority']}")

print("\n[3] 等待响应（模拟异步接收）...")
print("  注意：紧急任务应该先完成！")

import time
for i in range(10):
    if scheduler.has_new_response():
        response = scheduler.get_next_response()
        print(f"\n  [响应] {response['result']}")

    time.sleep(0.5)

print("\n[4] 检查是否有更多响应...")
remaining = scheduler.thinking_engine.task_queue.qsize()
print(f"  剩余待处理任务: {remaining}")

print("\n" + "="*60)
print("测试完成！")
print("="*60)
