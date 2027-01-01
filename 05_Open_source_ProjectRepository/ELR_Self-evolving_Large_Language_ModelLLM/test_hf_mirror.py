#!/usr/bin/env python3
"""Test HuggingFace mirror"""
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_hf_mirror():
    """Test HF mirror directly with transformers"""
    print("=" * 60)
    print("Testing HuggingFace Mirror...")
    print("=" * 60)
    
    # Set HF mirror
    os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
    print(f"\n[1/3] Set HF_ENDPOINT to: {os.environ.get('HF_ENDPOINT')}")
    
    try:
        from transformers import AutoTokenizer, AutoModelForCausalLM
        
        print("\n[2/3] Loading tokenizer...")
        tokenizer = AutoTokenizer.from_pretrained("distilgpt2")
        print(f"[OK] Tokenizer loaded")
        
        print("\n[3/3] Loading model...")
        model = AutoModelForCausalLM.from_pretrained("distilgpt2")
        print(f"[OK] Model loaded")
        
        # Test generation
        print("\nTesting generation...")
        inputs = tokenizer("Hello, my name is", return_tensors="pt")
        outputs = model.generate(**inputs, max_length=50)
        result = tokenizer.decode(outputs[0], skip_special_tokens=True)
        print(f"[OK] Generation: {result}")
        
        return True
        
    except Exception as e:
        print(f"[FAIL] Error: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    print("HF Mirror Test")
    print("=" * 60)
    
    result = test_hf_mirror()
    
    print("\n" + "=" * 60)
    print(f"Test Result: {'[OK] Success' if result else '[FAIL]'}")
    print("=" * 60)
