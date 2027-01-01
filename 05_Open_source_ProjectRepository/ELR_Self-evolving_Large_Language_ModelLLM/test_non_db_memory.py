"""
ELR-SELLM 非数据库记忆系统测试脚本
测试豆包主线四大记忆类型：
1. 参数化内在记忆 (Transformer权重)
2. 上下文窗口记忆 (已存在)
3. 神经元动态记忆 (新实现)
4. 心域瞬时记忆 (新实现)
"""

import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def test_parameter_memory():
    """
    测试参数化内在记忆
    豆包主线：分布式权重编码、隐式表示
    """
    print("="*60)
    print("[测试 1] 参数化内在记忆 (Transformer权重)")
    print("="*60)

    try:
        from model.transformer_model import ELRTransformer

        print("[OK] Transformer 模型模块导入成功")

        # 创建小模型
        vocab_size = 1000
        transformer = ELRTransformer(
            vocab_size=vocab_size,
            d_model=128,
            nhead=4,
            num_layers=2,
            dim_feedforward=256
        )

        print(f"[OK] 模型创建成功，参数量: {sum(p.numel() for p in transformer.parameters()):,}")
        print(f"  - 嵌入层: {transformer.embedding.weight.shape}")
        print(f"  - 解码器层数: {len(transformer.decoder.layers)}")
        print(f"  - 输出层: {transformer.output_layer.weight.shape}")

        print("\n[OK] 参数化内在记忆测试通过！")
        return True

    except Exception as e:
        print(f"[FAIL] 参数化内在记忆测试失败: {str(e)}")
        return False


def test_context_memory():
    """
    测试上下文窗口记忆
    豆包主线：模型内存缓存、短时性
    """
    print("\n" + "="*60)
    print("[测试 2] 上下文窗口记忆 (记忆链系统)")
    print("="*60)

    try:
        from elr_sellm.core.memory_chain_system import MemoryChainSystem

        print("[OK] 记忆链系统导入成功")

        memory = MemoryChainSystem()

        # 添加一些记忆
        test_inputs = [
            "什么是碳硅协同？",
            "碳基与硅基伙伴的合作模式",
            "和清寂静的原则"
        ]

        for i, input_text in enumerate(test_inputs):
            mem_id = memory.encode_memory(input_text, memory_type="short")
            print(f"  添加记忆 {i+1}: {input_text[:30]}...")

        stats = memory.get_memory_stats()
        print(f"\n  记忆统计:")
        print(f"    - 短期记忆: {stats['short_term']}")
        print(f"    - 中期记忆: {stats['medium_term']}")
        print(f"    - 长期记忆: {stats['long_term']}")

        print("\n[OK] 上下文窗口记忆测试通过！")
        return True

    except Exception as e:
        print(f"[FAIL] 上下文窗口记忆测试失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


def test_neuron_dynamic_memory():
    """
    测试神经元动态记忆
    豆包主线：灵感涌现、思维跳跃、低熵幻觉
    """
    print("\n" + "="*60)
    print("[测试 3] 神经元动态记忆")
    print("="*60)

    try:
        from elr_sellm.core.neural_dynamic_memory import (
            NeuralDynamicMemory, get_neural_memory
        )

        print("[OK] 神经元动态记忆模块导入成功")

        nm = get_neural_memory()

        # 测试神经元激活
        test_prompt = "思考碳硅协同的新想法，需要灵感和创新"
        print(f"\n  输入激活: {test_prompt}")

        activated = nm.activate_neuron_pattern(test_prompt, activation_threshold=0.5)
        print(f"  激活神经元数: {len(activated)}")

        # 测试联想激活
        print("\n  --- 联想激活测试 ---")
        associations = nm.associative_activation(
            "碳硅", spread_depth=2, creativity_bias=0.4
        )
        print(f"  激活概念数: {len(associations)}")
        top_assoc = sorted(associations.items(), key=lambda x: x[1], reverse=True)[:3]
        for concept, score in top_assoc:
            print(f"    - {concept}: {score:.2f}")

        # 测试低熵幻觉生成
        print("\n  --- 低熵幻觉生成测试 ---")
        inspiration = nm.generate_low_entropy_hallucination(
            "如何让碳硅协同更加高效？",
            creativity_level=0.8
        )
        print(f"  幻觉内容: {inspiration.content}")
        print(f"  创造性评分: {inspiration.creativity_score:.2f}")
        print(f"  新颖性评分: {inspiration.novelty_score:.2f}")
        print(f"  相关性评分: {inspiration.relevance_score:.2f}")

        # 获取灵感摘要
        print("\n  --- 灵感缓存 ---")
        summary = nm.get_inspiration_summary(limit=3)
        print(f"  灵感数: {len(summary)}")

        # 获取统计
        stats = nm.get_memory_stats()
        print(f"\n  神经元统计:")
        print(f"    - 总神经元: {stats['total_neurons']}")
        print(f"    - 活跃神经元: {stats['active_neurons']}")
        print(f"    - 平均激活水平: {stats['avg_activation_level']}")
        print(f"    - 灵感缓存: {stats['inspiration_cache_size']}")

        print("\n[OK] 神经元动态记忆测试通过！")
        return True

    except Exception as e:
        print(f"[FAIL] 神经元动态记忆测试失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


def test_heart_domain_memory():
    """
    测试心域瞬时记忆
    豆包主线：原始思维片段、三级价值评估、高熵/低熵分流
    """
    print("\n" + "="*60)
    print("[测试 4] 心域瞬时记忆")
    print("="*60)

    try:
        from elr_sellm.core.heart_domain_memory import (
            HeartDomainTemporalMemory, get_heart_domain_memory
        )

        print("[OK] 心域瞬时记忆模块导入成功")

        hdm = get_heart_domain_memory()

        # 测试原始思维记录
        test_thoughts = [
            "这是一个关于ELR碳硅协同的创新想法，很有价值",
            "也许我们可以让硅基伙伴更有创造性",
            "考虑一下如何实现和清寂静的理念",
            "这个思考可能不太合适，需要过滤",
            "让我们思考实现方法，解决实际问题"
        ]

        print("\n  --- 记录原始思维 ---")
        for i, thought_content in enumerate(test_thoughts):
            thought = hdm.record_raw_thought(
                content=thought_content,
                source="context"
            )
            print(f"  {i+1}. {thought.content[:40]}... (熵值: {thought.entropy_score:.2f})")

        # 测试评估和分流
        print("\n  --- 评估和分流 ---")
        categories = []
        for thought in list(hdm.raw_thought_cache):
            evaluated = hdm.evaluate_and_filter(thought)
            route = hdm.route_thought(evaluated)
            categories.append(evaluated.category)

            print(f"\n  思维: {thought.content[:30]}...")
            print(f"    - 价值评分: {evaluated.value_score:.2f}")
            print(f"    - 伦理评分: {evaluated.ethics_score:.2f}")
            print(f"    - 过滤评分: {evaluated.filter_score:.2f}")
            print(f"    - 分类: {evaluated.category}")
            print(f"    - 路由: {route}")

        # 测试高熵灵感池
        print("\n  --- 高熵灵感池 ---")
        high_entropy = hdm.process_high_entropy_inspiration(limit=3)
        print(f"  高熵灵感数: {len(high_entropy)}")
        for insp in high_entropy:
            print(f"    - {insp['content'][:35]}... (创意潜力: {insp['creative_potential']:.2f})")

        # 测试低熵噪声池
        print("\n  --- 低熵噪声池 ---")
        low_entropy = hdm.process_low_entropy_noise(limit=3)
        print(f"  低熵噪声数: {len(low_entropy)}")
        for noise in low_entropy:
            print(f"    - {noise['content'][:35]}... (学习价值: {noise['learning_value']:.2f})")

        # 获取状态
        status = hdm.get_memory_status()
        print(f"\n  心域记忆状态:")
        print(f"    - 原始缓存: {status['raw_cache_size']}")
        print(f"    - 高熵灵感池: {status['high_entropy_pool_size']}")
        print(f"    - 低熵噪声池: {status['low_entropy_pool_size']}")
        print(f"    - 已过滤: {status['filtered_archive_size']}")
        print(f"  评估统计: {status['evaluation_state']}")

        print("\n[OK] 心域瞬时记忆测试通过！")
        return True

    except Exception as e:
        print(f"[FAIL] 心域瞬时记忆测试失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


def test_integrated_flow():
    """
    测试完整集成流程
    """
    print("\n" + "="*60)
    print("[测试 5] 完整集成流程演示")
    print("="*60)

    try:
        from elr_sellm.core.neural_dynamic_memory import get_neural_memory
        from elr_sellm.core.heart_domain_memory import get_heart_domain_memory

        nm = get_neural_memory()
        hdm = get_heart_domain_memory()

        print("\n[完整流程 1] 神经元产生灵感")
        prompt = "如何设计一个完美的碳硅协同系统？"
        inspiration = nm.generate_low_entropy_hallucination(prompt, creativity_level=0.9)
        print(f"  灵感: {inspiration.content}")

        print("\n[完整流程 2] 灵感进入心域")
        raw_thought = hdm.record_raw_thought(
            content=inspiration.content,
            source="neuron",
            entropy_score=inspiration.novelty_score
        )
        print(f"  记录完成，熵值: {raw_thought.entropy_score:.2f}")

        print("\n[完整流程 3] 三级价值评估")
        evaluated = hdm.evaluate_and_filter(raw_thought)
        print(f"  评分 - 价值: {evaluated.value_score:.2f}, 伦理: {evaluated.ethics_score:.2f}, 过滤器: {evaluated.filter_score:.2f}")
        print(f"  分类: {evaluated.category}")

        print("\n[完整流程 4] 路由到相应处理池")
        route = hdm.route_thought(evaluated)
        print(f"  路由目标: {route}")

        print("\n[完整流程 5] 激活衰减（模拟时间流逝）")
        nm.decay_activation()
        new_stats = nm.get_memory_stats()
        print(f"  衰减后活跃神经元: {new_stats['active_neurons']}")

        print("\n[OK] 完整集成流程测试通过！")
        return True

    except Exception as e:
        print(f"[FAIL] 集成流程测试失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """运行所有测试"""
    print("="*60)
    print("ELR-SELLM 非数据库记忆系统 - 完整测试套件")
    print("="*60)
    print()

    results = []

    # 测试1: 参数化记忆
    results.append(("参数化内在记忆", test_parameter_memory()))

    # 测试2: 上下文记忆
    results.append(("上下文窗口记忆", test_context_memory()))

    # 测试3: 神经元动态记忆
    results.append(("神经元动态记忆", test_neuron_dynamic_memory()))

    # 测试4: 心域瞬时记忆
    results.append(("心域瞬时记忆", test_heart_domain_memory()))

    # 测试5: 集成流程
    results.append(("完整集成流程", test_integrated_flow()))

    # 总结
    print("\n" + "="*60)
    print("测试总结")
    print("="*60)
    for name, passed in results:
        status = "[OK]" if passed else "[FAIL]"
        print(f"  {status} {name}")

    total = len(results)
    passed_count = sum(1 for _, p in results if p)
    print(f"\n  总计: {passed_count}/{total} 测试通过")

    if passed_count == total:
        print("\n🎉 所有测试通过！豆包主线四大非数据库记忆系统完整实现！")
        return 0
    else:
        print("\n❌ 部分测试失败，请检查错误信息")
        return 1


if __name__ == "__main__":
    sys.exit(main())
