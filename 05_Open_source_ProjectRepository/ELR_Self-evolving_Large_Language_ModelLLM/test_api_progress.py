#!/usr/bin/env python3
"""Test API with real-time progress tracking"""
import requests
import time
import json

BASE_URL = "http://localhost:8085"

def test_health():
    """Test health check"""
    print("=" * 60)
    print("Testing health check...")
    try:
        r = requests.get(f"{BASE_URL}/api/v1/health", timeout=5)
        print(f"Status: {r.status_code}")
        print(f"Response: {r.json()}")
        return r.status_code == 200
    except Exception as e:
        print(f"Error: {e}")
        return False

def test_load_model_with_progress():
    """Test model loading with progress tracking"""
    print("\n" + "=" * 60)
    print("Testing model loading with progress...")
    
    try:
        # Start loading
        print("\n1. Starting model load...")
        r = requests.post(f"{BASE_URL}/api/v1/model/load?model_name=distilgpt2&load_in_8bit=false", timeout=30)
        print(f"Start response: {r.status_code}")
        print(r.json())
        
        if r.status_code != 200:
            print("Failed to start model load")
            return False
        
        # Poll for progress
        print("\n2. Polling for progress...")
        max_polls = 120  # 10 minutes max
        poll_count = 0
        last_step = 0
        
        while poll_count < max_polls:
            r = requests.get(f"{BASE_URL}/api/v1/model/progress", timeout=5)
            progress = r.json()
            
            current_step = progress.get("step", 0)
            if current_step != last_step:
                last_step = current_step
                print(f"  Progress: Step {progress.get('step')}/{progress.get('total_steps')} - {progress.get('current_step')} - Status: {progress.get('status')}")
            
            if progress.get("status") == "success":
                print("\n✓ Model loaded successfully!")
                return True
            elif progress.get("status") == "error":
                print(f"\n✗ Error: {progress.get('error')}")
                return False
            
            poll_count += 1
            time.sleep(5)
        
        print("\n✗ Timeout waiting for model to load")
        return False
        
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_generation():
    """Test text generation"""
    print("\n" + "=" * 60)
    print("Testing text generation...")
    
    try:
        req = {
            "prompt": "Hello, my name is",
            "max_length": 50,
            "temperature": 0.7
        }
        r = requests.post(f"{BASE_URL}/api/v1/generate", json=req, timeout=30)
        print(f"Status: {r.status_code}")
        result = r.json()
        print(f"Generated: {result.get('results')[0]}")
        return r.status_code == 200
    except Exception as e:
        print(f"Error: {e}")
        return False

def main():
    print("=" * 60)
    print("ELR-SELLM API Test Suite")
    print("=" * 60)
    
    results = {}
    
    results["health"] = test_health()
    results["load"] = test_load_model_with_progress()
    if results["load"]:
        results["generate"] = test_generation()
    
    print("\n" + "=" * 60)
    print("Test Results:")
    for key, val in results.items():
        status = "✓ PASS" if val else "✗ FAIL"
        print(f"  {key:12s}: {status}")
    print("=" * 60)
    
    all_passed = all(results.values())
    exit(0 if all_passed else 1)

if __name__ == "__main__":
    main()
