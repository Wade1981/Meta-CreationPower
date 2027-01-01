#!/usr/bin/env python3
# 快速测试脚本 - 验证硅基伙伴核心功能

import sys
import os

sys.path.insert(0, '.')

print("="*60)
print("Silicon Partner Core Function Test")
print("="*60)

print("\n[1/5] Importing modules...")
try:
    from silicon_partner.core import (
        DeepThinkingEngine,
        MemoryCalibrator,
        SelfIterationEngine
    )
    print("  OK - Core modules imported")
except Exception as e:
    print(f"  ERROR - Import failed: {e}")
    sys.exit(1)

print("\n[2/5] Testing thinking engine...")
try:
    thinker = DeepThinkingEngine()
    test_input = "Hello, help me analyze this problem"

    analysis = thinker.analyze_request(test_input)
    print("  OK - Analysis complete")
    print(f"    Intent: {analysis['intent']}")
    print(f"    Complexity: {analysis['complexity']}")
    print(f"    Estimated time: {analysis['estimated_time']}")
except Exception as e:
    print(f"  ERROR - Thinking engine failed: {e}")
    import traceback
    traceback.print_exc()

print("\n[3/5] Testing memory calibrator...")
try:
    memory = MemoryCalibrator()
    memory.add_memory("I like solving problems", "human")
    memory.add_memory("I am an AI assistant", "ai")
    stats = memory.get_memory_stats()
    print("  OK - Memory system working")
    print(f"    Human memories: {stats['human_memory_count']}")
    print(f"    AI memories: {stats['ai_memory_count']}")
except Exception as e:
    print(f"  ERROR - Memory system failed: {e}")
    import traceback
    traceback.print_exc()

print("\n[4/5] Testing self-iteration engine...")
try:
    iterator = SelfIterationEngine()
    iterator.collect_feedback("response", "Great answer!", rating=5)
    analysis = iterator.analyze_feedback()
    goals = iterator.generate_optimization_plan()
    print("  OK - Iteration engine working")
    print(f"    Feedback count: {analysis.get('total_feedback', 0)}")
    print(f"    Optimization goals: {len(goals)}")
except Exception as e:
    print(f"  ERROR - Iteration engine failed: {e}")
    import traceback
    traceback.print_exc()

print("\n[5/5] Testing collaboration orchestrator...")
try:
    from silicon_partner.services import CollaborationOrchestrator

    orchestrator = CollaborationOrchestrator()

    result = orchestrator.start_collaboration("Testing the collaboration system")

    full_status = orchestrator.get_full_status()
    print("  OK - Collaboration system working")
    print(f"    State: {full_status['collaboration_state']}")
    print(f"    Frequency: {full_status['resonance']['current_frequency']}")
except Exception as e:
    print(f"  ERROR - Collaboration orchestrator failed: {e}")
    import traceback
    traceback.print_exc()


print("\n" + "="*60)
print("Core Function Tests Complete!")
print("="*60)
print("\nYou can run:")
print("  python start_silicon_partner.py")
print("\nFor full experience!")
