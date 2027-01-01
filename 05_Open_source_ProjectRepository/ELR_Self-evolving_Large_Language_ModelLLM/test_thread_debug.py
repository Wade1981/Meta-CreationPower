#!/usr/bin/env python3
"""Debug thread execution"""

import time
import threading
import sys

print("[DEBUG] Testing thread execution...")

def worker_thread(queue, running_flag):
    print("[WORKER] Worker started")
    while running_flag[0]:
        try:
            item = queue.get(timeout=0.5)
            print(f"[WORKER] Got item: {item}")
            time.sleep(1)
            queue.task_done()
            print(f"[WORKER] Completed item")
        except Exception as e:
            print(f"[WORKER] Exception: {e}")
            time.sleep(0.1)
    print("[WORKER] Worker stopped")

def test_thread():
    import queue
    
    q = queue.PriorityQueue()
    running = [True]
    
    worker = threading.Thread(target=worker_thread, args=(q, running), daemon=True)
    worker.start()
    
    print("[MAIN] Adding task to queue...")
    q.put((1, "test_task"))
    
    print("[MAIN] Waiting 3 seconds...")
    time.sleep(3)
    
    running[0] = False
    worker.join(timeout=2)
    print("[MAIN] Test completed!")

if __name__ == "__main__":
    test_thread()