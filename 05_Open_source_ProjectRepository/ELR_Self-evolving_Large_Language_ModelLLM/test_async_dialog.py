#!/usr/bin/env python3
"""异步对话模式测试脚本"""

import time
import threading
import sys

sys.stdout.reconfigure(encoding='utf-8')

from elr_sellm.core.async_dialog_engine import AsyncDialogEngine

def test_async_dialog():
    print("[TEST] 测试异步对话模式...")
    print("=" * 50)
    
    ade = AsyncDialogEngine(max_workers=3)
    
    def on_response(task_id, result):
        print(f"\n[硅基响应] {result}")
    
    def on_thinking(task_id, steps):
        print(f"\n[硅基思考]")
        for i, step in enumerate(steps, 1):
            print(f"  [{i}/{len(steps)}] {step}")
    
    ade.set_response_callback(on_response)
    ade.set_thinking_callback(on_thinking)
    
    print("输入 'quit' 退出测试")
    print("-" * 50)
    
    def simulate_user_inputs():
        inputs = [
            ("什么是异步对话模式", "HIGH"),
            ("你能解释一下吗", "NORMAL"),
            ("这个概念很有意思", "LOW")
        ]
        
        for text, priority in inputs:
            print(f"\n你 > {text}")
            task_id = ade.submit_task(text, priority)
            print(f"[系统] 已收到！优先级: {priority} | 任务ID: {task_id[:8]}")
            time.sleep(1)
    
    input_thread = threading.Thread(target=simulate_user_inputs, daemon=True)
    input_thread.start()
    
    time.sleep(8)
    
    ade.stop()
    print("\n[TEST] 测试完成！")

if __name__ == "__main__":
    test_async_dialog()