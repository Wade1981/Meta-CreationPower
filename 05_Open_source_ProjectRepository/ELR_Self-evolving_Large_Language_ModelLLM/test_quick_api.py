#!/usr/bin/env python3
"""Simple API test with pre-downloaded model"""
import requests
import time

BASE_URL = "http://localhost:8085"

def test_health():
    print("Testing health check...")
    r = requests.get(f"{BASE_URL}/api/v1/health", timeout=5)
    print(f"✓ Health: {r.status_code}")
    return r.status_code == 200

def test_load_model():
    print("\nStarting model load...")
    r = requests.post(f"{BASE_URL}/api/v1/model/load?model_name=distilgpt2&load_in_8bit=false", timeout=60)
    print(f"Load response: {r.status_code}")
    print(r.json())
    return r.status_code == 200

def poll_progress():
    print("\nPolling for progress...")
    for i in range(30):
        r = requests.get(f"{BASE_URL}/api/v1/model/progress", timeout=5)
        p = r.json()
        print(f"  {p['step']}/{p['total_steps']}: {p['current_step']} [{p['status']}]")
        if p['status'] == 'success':
            print("\n✓ Model loaded!")
            return True
        time.sleep(2)
    return False

def test_generate():
    print("\nTesting generation...")
    req = {"prompt": "Hello, my name is", "max_length": 50}
    r = requests.post(f"{BASE_URL}/api/v1/generate", json=req, timeout=30)
    print(f"✓ Generation: {r.status_code}")
    result = r.json()
    print(f"Generated: {result['results'][0]}")
    return r.status_code == 200

if __name__ == "__main__":
    print("="*60)
    print("ELR-SELLM Quick API Test")
    print("="*60)
    
    test_health()
    test_load_model()
    
    if poll_progress():
        test_generate()
    
    print("\n" + "="*60)
    print("Done!")
    print("="*60)
