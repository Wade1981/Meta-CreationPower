#!/usr/bin/env python3
# 直接设置原生模式
import requests
import json
import time

base_url = "http://localhost:8085/api/v1"

print("强制切换到原生模式...")
print("-" * 60)

# 1. 停止服务并重新加载，或者直接设置策略
print("\n1. 设置策略为原生模式...")
try:
    resp = requests.post(f"{base_url}/hybrid/set-strategy?strategy=native", timeout=10)
    print(f"   状态: {resp.status_code}")
    print(f"   响应: {json.dumps(resp.json(), ensure_ascii=False, indent=2)}")
except Exception as e:
    print(f"   错误: {e}")

# 2. 检查状态
print("\n2. 检查混合模式状态...")
try:
    resp = requests.get(f"{base_url}/hybrid/status", timeout=10)
    print(f"   状态: {resp.status_code}")
    print(f"   响应: {json.dumps(resp.json(), ensure_ascii=False, indent=2)}")
except Exception as e:
    print(f"   错误: {e}")

# 3. 现在让我们直接测试用原生模型
print("\n3. 直接测试原生模式...")
try:
    import sys
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    
    from model.native_model import get_default_chat_model
    
    chat = get_default_chat_model()
    print(f"   原生模型回复: {chat.chat('你好，请问你是谁？')}")
    
except Exception as e:
    print(f"   错误: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "-" * 60)
print("完成！")
