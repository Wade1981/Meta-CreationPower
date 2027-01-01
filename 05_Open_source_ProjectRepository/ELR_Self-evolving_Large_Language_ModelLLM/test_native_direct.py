#!/usr/bin/env python3
# 测试原生模式
import requests
import json
import time

base_url = "http://localhost:8085/api/v1"

print("切换到原生模式...")
print("-" * 60)

# 1. 卸载当前模型
print("\n1. 卸载当前模型...")
try:
    resp = requests.post(f"{base_url}/model/unload", timeout=10)
    print(f"   状态: {resp.status_code}")
    print(f"   响应: {json.dumps(resp.json(), ensure_ascii=False, indent=2)}")
except Exception as e:
    print(f"   错误: {e}")

# 2. 直接测试混合路由器 API
print("\n2. 检查混合模式状态...")
try:
    resp = requests.get(f"{base_url}/hybrid/status", timeout=10)
    print(f"   状态: {resp.status_code}")
    print(f"   响应: {json.dumps(resp.json(), ensure_ascii=False, indent=2)}")
except Exception as e:
    print(f"   错误: {e}")

# 3. 先直接加载原生模型
print("\n3. 手动加载原生模式模型...")
try:
    import sys
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    
    from model.model import ELRSELLM
    model = ELRSELLM(device="cpu", mode="native")
    success = model.load()
    print(f"   原生模型加载: {success}")
    
    print("\n4. 直接测试原生聊天...")
    messages = [{"role": "user", "content": "你好，请问你是谁？"}]
    response = model.chat(messages, max_length=100)
    print(f"   回复: {response}")
    
    print("\n5. 直接测试原生生成...")
    result = model.generate("Hello, what is your name?", max_length=100)
    print(f"   结果: {result}")
    
except Exception as e:
    print(f"   错误: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "-" * 60)
print("测试完成！")
