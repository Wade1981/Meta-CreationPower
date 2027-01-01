#!/usr/bin/env python3
"""Test API with model loading"""
import requests
import json

def test_api():
    """Test API model loading"""
    print("=" * 60)
    print("Testing ELR-SELLM API...")
    print("=" * 60)
    
    base_url = "http://localhost:8085"
    
    try:
        # Test health
        print("\n[1/4] Testing health check...")
        r = requests.get(f"{base_url}/api/v1/health", timeout=5)
        print(f"[OK] Health: {r.json()}")
        
        # Test model status
        print("\n[2/4] Checking model status...")
        r = requests.get(f"{base_url}/api/v1/model/status", timeout=5)
        print(f"[OK] Status: {r.json()}")
        
        # Load model
        print("\n[3/4] Loading model (this may take a few minutes)...")
        r = requests.post(
            f"{base_url}/api/v1/model/load?model_name=distilgpt2&load_in_8bit=false",
            timeout=600  # 10 minutes timeout
        )
        print(f"[Response] Status: {r.status_code}")
        print(f"[Response] Body: {r.json()}")
        
        if r.status_code == 200:
            print("\n[OK] Model loaded successfully!")
            
            # Test generation
            print("\n[4/4] Testing text generation...")
            gen_req = {
                "prompt": "Hello, my name is",
                "max_length": 50,
                "temperature": 0.7,
                "top_p": 0.9
            }
            r = requests.post(f"{base_url}/api/v1/generate", json=gen_req, timeout=30)
            if r.status_code == 200:
                result = r.json()
                print(f"[OK] Generated: {result['results'][0]}")
                return True
            else:
                print(f"[FAIL] Generation failed: {r.text}")
                return False
        else:
            print(f"[FAIL] Model load failed: {r.text}")
            return False
            
    except Exception as e:
        print(f"[FAIL] Error: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    result = test_api()
    print("\n" + "=" * 60)
    print(f"Result: {'[OK] SUCCESS' if result else '[FAIL]'}")
    print("=" * 60)
