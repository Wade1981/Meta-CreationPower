#!/usr/bin/env python3
# ELR-SELLM Native Mode Simple Test
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 60)
print("ELR-SELLM Native Mode Test")
print("=" * 60)

# Test native_model
print("\n[1/5] Testing native_model module...")
try:
    from model.native_model import (
        MarkovLanguageModel,
        SimpleChatModel,
        get_default_markov_model,
        get_default_chat_model
    )
    print("  OK: native_model imported successfully")
except Exception as e:
    print(f"  ERROR: Import failed: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# Test Markov model
print("\n[2/5] Testing Markov model...")
try:
    model = get_default_markov_model()
    print("  OK: Model loaded")
    
    result = model.generate("Hello, my name is", max_length=50, temperature=0.7)
    print(f"  OK: Generate result: {result}")
except Exception as e:
    print(f"  ERROR: Test failed: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# Test chat model
print("\n[3/5] Testing Chat model...")
try:
    chat_model = get_default_chat_model()
    print("  OK: Chat model loaded")
    
    response = chat_model.chat("Hello, how are you?")
    print(f"  OK: Chat response: {response}")
except Exception as e:
    print(f"  ERROR: Test failed: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# Test ELRSELLM main class
print("\n[4/5] Testing ELRSELLM main class...")
try:
    from model.model import ELRSELLM
    
    model = ELRSELLM(device="cpu", mode="native")
    print(f"  OK: ELRSELLM initialized (mode: {model.current_mode})")
    
    success = model.load()
    if success:
        print("  OK: Model loaded")
        
        results = model.generate("Hello, my name is")
        print(f"  OK: Generation: {results[0]}")
        
        messages = [{"role": "user", "content": "Hello!"}]
        chat_result = model.chat(messages)
        print(f"  OK: Chat: {chat_result}")
    else:
        print("  ERROR: Model load failed")
except Exception as e:
    print(f"  ERROR: Test failed: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# Done
print("\n[5/5] All tests passed!")
print("\n" + "=" * 60)
print("ELR-SELLM Native Mode Works!")
print("=" * 60)
