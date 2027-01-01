#!/usr/bin/env python3
"""Simple async dialog test"""

import time
import threading
import sys

from elr_sellm.core.async_dialog_engine import AsyncDialogEngine

def test_simple():
    print("[TEST] Starting async dialog engine test...")
    print("=" * 50)
    
    ade = AsyncDialogEngine(max_workers=3)
    
    def on_response(task_id, result):
        print(f"[RESPONSE] Task: {task_id[:8]}, Result: {result}")
        sys.stdout.flush()
    
    def on_thinking(task_id, steps):
        print(f"[THINKING] Task: {task_id[:8]}, Steps: {len(steps)}/{4}")
        for i, step in enumerate(steps, 1):
            print(f"  [{i}] {step}")
        sys.stdout.flush()
    
    ade.set_response_callback(on_response)
    ade.set_thinking_callback(on_thinking)
    
    print("[INFO] Submitting task 1...")
    task1 = ade.submit_task("What is async dialog?", "HIGH")
    
    print("[INFO] Waiting for processing...")
    time.sleep(3)
    
    print("[INFO] Submitting task 2...")
    task2 = ade.submit_task("Explain it", "NORMAL")
    
    print("[INFO] Waiting for completion...")
    time.sleep(3)
    
    ade.stop()
    print("[TEST] Test completed!")

if __name__ == "__main__":
    test_simple()