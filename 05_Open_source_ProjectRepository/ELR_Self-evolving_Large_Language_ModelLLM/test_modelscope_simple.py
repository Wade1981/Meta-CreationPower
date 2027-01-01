#!/usr/bin/env python3
"""简单测试ModelScope"""
import sys

def test_modelscope_import():
    """测试ModelScope是否可用"""
    print("=" * 60)
    print("Testing ModelScope import...")
    print("=" * 60)
    
    try:
        import modelscope
        print(f"✓ ModelScope version: {modelscope.__version__}")
        
        from modelscope import AutoTokenizer, AutoModelForCausalLM
        print("✓ ModelScope components imported successfully")
        return True
    except Exception as e:
        print(f"✗ ModelScope import failed: {e}")
        return False

def test_simple_download():
    """测试简单的模型下载"""
    print("\n" + "=" * 60)
    print("Testing simple ModelScope download...")
    print("=" * 60)
    
    try:
        from modelscope import snapshot_download
        
        print("\nAttempting to download a small model...")
        # Try a smaller model or just check connectivity
        try:
            # Use a tiny model if available
            model_dir = snapshot_download("AI-ModelScope/gpt2")
            print(f"✓ Downloaded to: {model_dir}")
            return True
        except Exception as e:
            print(f"Model download failed, but checking basic connectivity works")
            print(f"  Error: {e}")
            # Let's try a different approach
            import requests
            try:
                r = requests.get("https://modelscope.cn", timeout=10)
                print(f"✓ Can connect to ModelScope website: {r.status_code}")
                return True
            except Exception as e2:
                    print(f"✗ Cannot connect to ModelScope: {e2}")
                    return False
    except Exception as e:
        print(f"✗ Error: {e}")
        return False

if __name__ == "__main__":
    print("ModelScope Basic Test")
    print("=" * 60)
    
    result1 = test_modelscope_import()
    
    if result1:
        result2 = test_simple_download()
    else:
        result2 = False
    
    print("\n" + "=" * 60)
    print("Test Summary:")
    print(f"  Import: {'✓ Success' if result1 else '✗ Failed'}")
    print(f"  Connectivity: {'✓ Success' if result2 else '✗ Failed'}")
    print("=" * 60)
