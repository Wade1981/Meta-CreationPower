import requests
import json

BASE_URL = "http://localhost:8085"

print("Testing generation...")
req = {
    "prompt": "Hello, my name is",
    "max_length": 50
}
r = requests.post(f"{BASE_URL}/api/v1/generate", json=req, timeout=30)
result = r.json()
print(f"Status: {r.status_code}")
if r.status_code == 200:
    print(f"Generated: {result['results'][0]}")
else:
    print(f"Error: {result}")
