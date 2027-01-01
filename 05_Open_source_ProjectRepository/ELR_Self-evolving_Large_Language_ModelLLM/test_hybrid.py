#!/usr/bin/env python3
"""
测试混合路由器
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 60)
print("ELR-SELLM Hybrid Mode Test")
print("=" * 60)

from model.hybrid_router import HybridRouter, ModeStrategy

print("\n[1/6] Initializing hybrid router...")
try:
    router = HybridRouter(strategy=ModeStrategy.AUTO)
    print("  OK: Initialized successfully")
    print(f"  Strategy: {router.strategy}")
    print(f"  Advanced dependencies: {'Available' if router._has_advanced else 'Not available'}")
except Exception as e:
    print(f"  ERROR: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

print("\n[2/6] Checking resources...")
try:
    resources = router.check_resources()
    print(f"  Available memory: {resources['memory_available_gb']:.2f} GB")
    print(f"  GPU available: {'Yes' if resources['gpu_available'] else 'No'}")
    print(f"  Can run advanced mode: {'Yes' if resources['can_run_advanced'] else 'No'}")
except Exception as e:
    print(f"  ERROR: {e}")

print("\n[3/6] Loading models...")
try:
    router.load_models(native_only=False)
    print("  OK: Native mode loaded successfully")
    if router.advanced_loaded:
        print("  OK: Advanced mode loaded successfully")
    else:
        print("  INFO: Advanced mode not loaded (dependencies may not be installed)")
except Exception as e:
    print(f"  ERROR: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

print("\n[4/6] Testing text generation...")
try:
    result = router.generate("Hello, please introduce yourself", max_length=100)
    print("  OK: Generation successful")
    print(f"  Result: {result}")
except Exception as e:
    print(f"  ERROR: {e}")

print("\n[5/6] Testing chat...")
try:
    messages = [{"role": "user", "content": "Hello, who are you?"}]
    response = router.chat(messages, max_length=100)
    print("  OK: Chat successful")
    print(f"  Response: {response}")
except Exception as e:
    print(f"  ERROR: {e}")

print("\n[6/6] Checking statistics...")
try:
    stats = router.get_stats()
    print("  OK: Got stats successfully")
    print(f"  Strategy: {stats['strategy']}")
    print(f"  Native requests: {stats['stats']['native_requests']}")
    print(f"  Advanced requests: {stats['stats']['advanced_requests']}")
    print(f"  Fallback count: {stats['stats']['fallback_count']}")
except Exception as e:
    print(f"  ERROR: {e}")

print("\n" + "=" * 60)
print("Test Complete!")
print("=" * 60)

print("\nTips:")
print("  To test advanced mode, install full dependencies first:")
print("    pip install -r requirements.txt")
print("  To test API:")
print("    python -m uvicorn api.main:app --host 0.0.0.0 --port 8085")
