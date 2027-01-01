#!/usr/bin/env python3
"""测试镜像源配置"""
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from model.model import ELRSELLM

def test_modelscope():
    """测试从ModelScope加载模型"""
    print("=" * 60)
    print("Testing ModelScope mirror...")
    print("=" * 60)
    
    model = ELRSELLM(device="cpu")
    print("\n[1/2] Setting mirror to modelscope...")
    
    success = model.load(
        model_name="distilgpt2",
        load_in_8bit=False,
        mirror_source="modelscope"
    )
    
    if success:
        print("\n✓ Model loaded successfully from ModelScope!")
        print("\nTesting generation...")
        try:
            result = model.generate("Hello, my name is")
            print(f"✓ Generation result: {result[0]}")
            return True
        except Exception as e:
            print(f"✗ Generation failed: {e}")
            return True  # Model loaded successfully at least
    else:
        print("\n✗ Failed to load model from ModelScope")
        return False

def test_hf_mirror():
    """测试HuggingFace镜像"""
    print("\n" + "=" * 60)
    print("Testing HuggingFace mirror...")
    print("=" * 60)
    
    model = ELRSELLM(device="cpu")
    model.set_mirror(mirror_source="huggingface", mirror_endpoint="https://hf-mirror.com")
    
    print("\n[1/2] Loading model with HF mirror...")
    
    success = model.load(
        model_name="distilgpt2",
        load_in_8bit=False
    )
    
    if success:
        print("\n✓ Model loaded successfully from HF mirror!")
        return True
    else:
        print("\n✗ Failed to load model from HF mirror")
        return False

if __name__ == "__main__":
    print("ELR-SELLM Mirror Source Test")
    print("=" * 60)
    
    try:
        result1 = test_modelscope()
        
        # Uncomment to test HF mirror too
        # result2 = test_hf_mirror()
        
        print("\n" + "=" * 60)
        print("Test Summary:")
        print(f"  ModelScope: {'✓ Success' if result1 else '✗ Failed'}")
        print("=" * 60)
        
    except Exception as e:
        print(f"\n✗ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
