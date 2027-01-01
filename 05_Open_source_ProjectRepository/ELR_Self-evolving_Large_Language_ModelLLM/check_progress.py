import requests
import time

BASE_URL = "http://localhost:8085"

print("Checking progress...")
for i in range(10):
    r = requests.get(f"{BASE_URL}/api/v1/model/progress", timeout=5)
    p = r.json()
    print(f"[{i}] Step {p['step']}/{p['total_steps']}: {p['current_step']} [{p['status']}]")
    if p['status'] == 'success':
        print("\nSUCCESS! Model loaded.")
        break
    time.sleep(2)
