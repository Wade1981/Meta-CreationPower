#!/usr/bin/env python3
"""Simple ModelScope test with ASCII characters only"""
import sys

def test_modelscope_import():
    """Test ModelScope import"""
    print("=" * 60)
    print("Testing ModelScope import...")
    print("=" * 60)
    
    try:
        import modelscope
        print(f"[OK] ModelScope version: {modelscope.__version__}")
        
        from modelscope import AutoTokenizer, AutoModelForCausalLM
        print("[OK] ModelScope components imported successfully")
        return True
    except Exception as e:
        print(f"[FAIL] ModelScope import failed: {e}")
        return False

def test_connectivity():
    """Test basic connectivity"""
    print("\n" + "=" * 60)
    print("Testing connectivity...")
    print("=" * 60)
    
    try:
        import requests
        print("\nChecking ModelScope website...")
        try:
            r = requests.get("https://modelscope.cn", timeout=10)
            print(f"[OK] Can connect to ModelScope: {r.status_code}")
            return True
        except Exception as e:
            print(f"[FAIL] Cannot connect to ModelScope: {e}")
            
        print("\nChecking HF mirror...")
        try:
            r = requests.get("https://hf-mirror.com", timeout=10)
            print(f"[OK] Can connect to HF mirror: {r.status_code}")
            return True
        except Exception as e:
            print(f"[FAIL] Cannot connect to HF mirror: {e}")
            
        return False
    except Exception as e:
        print(f"[FAIL] Error: {e}")
        return False

if __name__ == "__main__":
    print("ELR-SELLM Network Test")
    print("=" * 60)
    
    result1 = test_modelscope_import()
    result2 = test_connectivity()
    
    print("\n" + "=" * 60)
    print("Test Summary:")
    print(f"  ModelScope import: {'[OK]' if result1 else '[FAIL]'}")
    print(f"  Network connectivity: {'[OK]' if result2 else '[FAIL]'}")
    print("=" * 60)
