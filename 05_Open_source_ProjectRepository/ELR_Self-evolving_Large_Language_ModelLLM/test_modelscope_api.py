#!/usr/bin/env python3
"""Test ModelScope in API context"""
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from model.model import ELRSELLM

def test_modelscope_api():
    """Test ModelScope with API-like context"""
    print("=" * 60)
    print("Testing ModelScope in API context...")
    print("=" * 60)
    
    try:
        # Initialize model
        print("\n[1/3] Initializing model...")
        model = ELRSELLM(device="cpu")
        print("[OK] Model initialized")
        
        # Load with ModelScope
        print("\n[2/3] Loading model with ModelScope...")
        success = model.load(
            model_name="distilgpt2",
            load_in_8bit=False,
            mirror_source="modelscope"
        )
        
        if success:
            print("[OK] Model loaded successfully from ModelScope!")
            
            # Test generation
            print("\n[3/3] Testing generation...")
            results = model.generate("Hello, my name is", max_length=50)
            print(f"[OK] Generated: {results[0]}")
            
            return True
        else:
            print("[FAIL] Model load failed")
            return False
            
    except Exception as e:
        print(f"[FAIL] Error: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    result = test_modelscope_api()
    
    print("\n" + "=" * 60)
    print(f"Result: {'[OK] SUCCESS' if result else '[FAIL]'}")
    print("=" * 60)
