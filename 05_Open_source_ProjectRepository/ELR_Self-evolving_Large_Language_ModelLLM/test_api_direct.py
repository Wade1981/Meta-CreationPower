#!/usr/bin/env python3
# 测试聊天API
import requests
import json

base_url = "http://localhost:8085/api/v1"

print("测试聊天API...")
print("-" * 60)

# 1. 检查健康状态
print("\n1. 检查服务状态...")
try:
    resp = requests.get(f"{base_url}/health", timeout=10)
    print(f"   状态: {resp.status_code}")
    print(f"   响应: {json.dumps(resp.json(), ensure_ascii=False, indent=2)}")
except Exception as e:
    print(f"   错误: {e}")
    import traceback
    traceback.print_exc()

# 2. 测试聊天API
print("\n2. 测试聊天功能...")
try:
    data = {
        "message": "你好，请问你是谁？",
        "max_length": 100
    }
    resp = requests.post(f"{base_url}/chat", json=data, timeout=30)
    print(f"   状态: {resp.status_code}")
    print(f"   响应: {json.dumps(resp.json(), ensure_ascii=False, indent=2)}")
except Exception as e:
    print(f"   错误: {e}")
    import traceback
    traceback.print_exc()

# 3. 测试生成API
print("\n3. 测试生成功能...")
try:
    data = {
        "prompt": "Hello, what is your name?",
        "max_length": 100
    }
    resp = requests.post(f"{base_url}/generate", json=data, timeout=30)
    print(f"   状态: {resp.status_code}")
    print(f"   响应: {json.dumps(resp.json(), ensure_ascii=False, indent=2)}")
except Exception as e:
    print(f"   错误: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "-" * 60)
print("测试完成！")
