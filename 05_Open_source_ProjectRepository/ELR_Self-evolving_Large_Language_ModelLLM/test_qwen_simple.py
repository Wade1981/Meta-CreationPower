#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Qwen模型测试（简化版，不使用Unicode字符）
"""

import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def main():
    print("=" * 60)
    print("Qwen MODEL VERIFICATION TEST")
    print("=" * 60)
    
    try:
        from elr_sellm.core.capability_manager import get_global_capability_manager
        cm = get_global_capability_manager()
        
        # List models
        models = cm.list_models()
        qwen_models = [m for m in models if 'qwen' in m['name'].lower()]
        
        print("\nAVAILABLE QWEN MODELS:")
        for m in qwen_models:
            status = "LOADED" if m['status'] == 'loaded' else "NOT LOADED"
            print("  - %s (%s): %s" % (m['name'], m['model_id'], status))
        
        # Find loaded qwen
        loaded = [m for m in qwen_models if m['status'] == 'loaded']
        if not loaded:
            print("\nERROR: No Qwen model loaded!")
            return
        
        model_id = loaded[0]['model_id']
        print("\nUsing model: %s" % model_id)
        
        # Test inference
        test_cases = [
            "Hello",
            "What is artificial intelligence?",
            "Write a poem about summer",
            "Explain quantum computing",
        ]
        
        print("\n" + "=" * 60)
        print("TESTING INFERENCE")
        print("=" * 60)
        
        for i, prompt in enumerate(test_cases, 1):
            print("\n--- Test %d: %s" % (i, prompt))
            try:
                start = time.time()
                result = cm.invoke_model(
                    model_name=model_id,
                    prompt=prompt,
                    max_length=200,
                    temperature=0.7
                )
                elapsed = time.time() - start
                
                print("Input: %s" % prompt)
                print("Response: %s" % result.strip())
                print("Time: %.2f seconds" % elapsed)
                print("Length: %d characters" % len(result))
                
                if len(result) < 10:
                    print("WARNING: Response too short")
                elif elapsed < 0.5:
                    print("WARNING: Response too fast")
                else:
                    print("OK: Response normal")
                    
            except Exception as e:
                print("ERROR: %s" % e)
        
        print("\n" + "=" * 60)
        print("TEST COMPLETE")
        print("=" * 60)
        
    except Exception as e:
        print("ERROR: %s" % e)
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()
