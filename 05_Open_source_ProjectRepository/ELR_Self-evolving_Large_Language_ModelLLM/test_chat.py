import requests
import json

BASE_URL = "http://localhost:8085"

print("Testing chat...")
req = {
    "message": "Hello, how are you?",
    "max_length": 100
}
r = requests.post(f"{BASE_URL}/api/v1/chat", json=req, timeout=30)
result = r.json()
print(f"Status: {r.status_code}")
if r.status_code == 200:
    print(f"Response: {result['response']}")
else:
    print(f"Error: {result}")
