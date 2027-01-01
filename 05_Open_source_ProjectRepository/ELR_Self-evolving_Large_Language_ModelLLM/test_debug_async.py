#!/usr/bin/env python3
"""Debug async dialog engine"""

import time
import threading
import sys

print("[DEBUG] Importing AsyncDialogEngine...")
from elr_sellm.core.async_dialog_engine import AsyncDialogEngine

def test_debug():
    print("[DEBUG] Creating AsyncDialogEngine...")
    ade = AsyncDialogEngine(max_workers=3)
    
    print(f"[DEBUG] Engine running: {ade.running}")
    print(f"[DEBUG] Workers count: {len(ade.workers)}")
    
    def on_response(task_id, result):
        print(f"[RESPONSE] Task: {task_id[:8]}, Result: {result}")
        sys.stdout.flush()
    
    def on_thinking(task_id, steps):
        print(f"[THINKING] Task: {task_id[:8]}, Steps: {len(steps)}")
        sys.stdout.flush()
    
    ade.set_response_callback(on_response)
    ade.set_thinking_callback(on_thinking)
    
    print("[DEBUG] Submitting task...")
    task1 = ade.submit_task("Test task", "HIGH")
    print(f"[DEBUG] Task submitted: {task1[:8]}")
    print(f"[DEBUG] Task queue size: {ade.task_queue.qsize()}")
    
    print("[DEBUG] Waiting 5 seconds...")
    for i in range(5):
        print(f"[DEBUG] Waiting {i+1}/5...")
        time.sleep(1)
        print(f"[DEBUG] Queue size: {ade.task_queue.qsize()}")
        tasks = ade.get_all_tasks()
        for t in tasks:
            print(f"[DEBUG] Task {t['task_id'][:8]}: {t['status']}")
    
    ade.stop()
    print("[DEBUG] Test completed!")

if __name__ == "__main__":
    test_debug()