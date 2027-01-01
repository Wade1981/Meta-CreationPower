#!/usr/bin/env python3
"""
测试碳硅协同融合引擎
验证: 人类式思考 + AI Token系统 + Transformer云大脑的真正融合
"""

import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 80)
print("ELR-SELLM 碳硅协同融合引擎测试")
print("=" * 80)

# 1. 测试导入
print("\n[1/6] 测试模块导入...")
try:
    from elr_sellm.core import CarbonSiliconFusionEngine
    from elr_sellm.core import create_carbon_silicon_fusion_engine
    print("  [OK] 模块导入成功")
except Exception as e:
    print(f"  [FAIL] 模块导入失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# 2. 创建临时知识库
print("\n[2/6] 准备知识库...")
try:
    from elr_sellm.infra.knowledge_base import KnowledgeBase
    
    knowledge_base = KnowledgeBase()
    # 添加一些测试知识
    knowledge_base.add_knowledge("碳硅协同", "碳基伙伴与硅基伙伴基于平等、尊重、协同原则的共生关系形态")
    knowledge_base.add_knowledge("和清寂静", "ELR的核心价值观：和谐、清晰、专注、平静")
    knowledge_base.add_knowledge("Transformer", "基于注意力机制的深度学习架构，用于序列建模")
    print("  [OK] 知识库准备完成，知识数量:", len(knowledge_base.knowledge))
except Exception as e:
    print(f"  [FAIL] 知识库准备失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# 3. 创建融合引擎
print("\n[3/6] 创建碳硅协同融合引擎...")
try:
    fusion_engine = create_carbon_silicon_fusion_engine(knowledge_base, device='cpu')
    print("  [OK] 融合引擎创建成功")
    
    status = fusion_engine.get_status()
    print(f"  左脑层可用: {status['left_brain_available']}")
    print(f"  右脑层可用: {status['right_brain_available']}")
except Exception as e:
    print(f"  [FAIL] 融合引擎创建失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# 4. 测试左脑层
print("\n[4/6] 测试左脑层...")
try:
    left_result = fusion_engine.left_brain.process("什么是碳硅协同？")
    print(f"  [OK] 左脑层处理成功")
    print(f"  响应长度: {len(left_result.get('response', ''))}")
    print(f"  反应时间: {left_result.get('reaction_time', 0):.3f}秒")
    
    token_info = left_result.get('token_info', {})
    if token_info.get('input_tokens'):
        print(f"  Token分析: {len(token_info['input_tokens'])}个token")
    
    if left_result.get('thinking_steps'):
        print(f"  思考步骤: {len(left_result['thinking_steps'])}步")
except Exception as e:
    print(f"  [FAIL] 左脑层测试失败: {e}")
    import traceback
    traceback.print_exc()

# 5. 测试右脑层
print("\n[5/6] 测试右脑层...")
try:
    right_result = fusion_engine.right_brain.process("什么是Transformer？", {})
    print(f"  [OK] 右脑层处理成功")
    print(f"  响应长度: {len(right_result.get('response', ''))}")
    print(f"  处理时间: {right_result.get('processing_time', 0):.3f}秒")
    
    if right_result.get('insights'):
        print(f"  知识洞察: {len(right_result['insights'])}条")
    
    if right_result.get('thinking_steps'):
        print(f"  思考步骤: {len(right_result['thinking_steps'])}步")
except Exception as e:
    print(f"  [FAIL] 右脑层测试失败: {e}")
    import traceback
    traceback.print_exc()

# 6. 测试完整融合流程
print("\n[6/6] 测试完整融合流程...")
test_questions = [
    "你好",
    "什么是碳硅协同？",
    "请解释一下和清寂静",
    "Transformer是什么？"
]

all_passed = True
for i, question in enumerate(test_questions, 1):
    try:
        print(f"\n  测试 {i}/{len(test_questions)}: {question}")
        start_time = time.time()
        fusion_result = fusion_engine.process(question)
        elapsed = time.time() - start_time
        
        print(f"    [OK] 处理成功，耗时: {elapsed:.3f}秒")
        print(f"    融合模式: {fusion_result.fusion_mode}")
        print(f"    置信度: {fusion_result.confidence:.2f}")
        print(f"    思考步骤: {len(fusion_result.thinking_steps)}步")
        
        left_resp = fusion_result.left_brain_response or ""
        right_resp = fusion_result.right_brain_response or ""
        final_resp = fusion_result.final_response or ""
        
        print(f"    左脑回应: {len(left_resp)}字符")
        print(f"    右脑回应: {len(right_resp)}字符")
        if isinstance(final_resp, str):
            print(f"    最终回应: {final_resp[:50]}...")
        else:
            print(f"    最终回应: {final_resp}")
        
    except Exception as e:
        print(f"    [FAIL] 处理失败: {e}")
        all_passed = False
        import traceback
        traceback.print_exc()

# 检查状态
print("\n" + "=" * 80)
status = fusion_engine.get_status()
print("测试完成，引擎状态:")
print(f"  总处理次数: {status['fusion_history_count']}")
print(f"  上次处理耗时: {status['last_processing_time']:.3f}秒")
print("=" * 80)

# 关闭引擎
fusion_engine.shutdown()

if all_passed:
    print("\n[SUCCESS] 所有测试通过！碳硅协同融合引擎已就绪！")
else:
    print("\n[WARNING] 部分测试失败，请检查错误信息")
    sys.exit(1)
