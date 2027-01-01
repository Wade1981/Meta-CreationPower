"""
ELR-SELLM LLM深度推理测试脚本

测试神经网络深度推理引擎的功能
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from elr_sellm.core.llm_engine import create_llm_engine


def test_dependency_check():
    """测试依赖检查"""
    print("=" * 60)
    print("测试1: 依赖检查")
    print("=" * 60)
    
    engine = create_llm_engine()
    deps = engine.check_dependencies()
    
    print("\n依赖状态:")
    print(f"  PyTorch: [OK] if deps['torch'] else [X] {deps.get('torch_version', '')}")
    print(f"  Transformers: [OK] if deps['transformers'] else [X]")
    print(f"  Bitsandbytes: [OK] if deps['bitsandbytes'] else [X]")
    print(f"  CUDA可用: {'是' if deps['cuda_available'] else '否'}")
    print(f"  准备就绪: [OK] if deps['ready'] else [X]")
    
    if deps['ready']:
        print("\n[OK] 所有依赖已安装!")
        return True
    else:
        print("\n[X] 缺少依赖，请先运行安装脚本:")
        print("   python scripts/install_llm_dependencies.py")
        return False


def test_mock_reasoning():
    """测试模拟推理（无LLM时）"""
    print("\n" + "=" * 60)
    print("测试2: 模拟推理演示")
    print("=" * 60)
    
    # 创建一个简单的模拟推理引擎
    class MockReasoning:
        def __init__(self):
            self.knowledge_base = {
                '碳硅协同': '碳硅协同是碳基伙伴与硅基伙伴基于平等、尊重的协同关系。',
                'ELR': 'ELR是启蒙灯塔起源团队开发的自进化大语言模型。',
                '异步对话': '异步对话模式允许用户无需等待AI响应即可继续输入。'
            }
        
        def reason(self, query):
            # 简单检索
            for key, value in self.knowledge_base.items():
                if key in query:
                    return {
                        'response': value,
                        'confidence': 0.9,
                        'source': 'knowledge_base'
                    }
            
            # 未找到
            return {
                'response': f'抱歉，我对"{query}"了解不多。这已加入我的学习计划。',
                'confidence': 0.3,
                'source': 'unknown',
                'needs_learning': True
            }
    
    mock = MockReasoning()
    
    test_queries = [
        "什么是碳硅协同？",
        "ELR是什么？",
        "异步对话模式是什么？",
        "量子计算是什么？"
    ]
    
    print("\n模拟推理测试:")
    for query in test_queries:
        result = mock.reason(query)
        print(f"\n问: {query}")
        print(f"答: {result['response']}")
        print(f"置信度: {result['confidence']:.2f}")
        if result.get('needs_learning'):
            print("[学习] 已触发学习机制")
    
    return True


def test_knowledge_gap_detection():
    """测试知识缺口检测"""
    print("\n" + "=" * 60)
    print("测试3: 知识缺口检测")
    print("=" * 60)
    
    class KnowledgeGapDetector:
        def __init__(self, threshold=0.7):
            self.threshold = threshold
            self.unknown_topics = []
        
        def detect(self, query, confidence):
            if confidence < self.threshold:
                gap = {
                    'has_gap': True,
                    'confidence': confidence,
                    'query': query,
                    'required_help': [
                        '请提供相关背景信息',
                        '请详细描述您的问题'
                    ],
                    'learning_task': {
                        'task_id': f"learn_{int(time.time())}",
                        'topic': query,
                        'status': 'pending'
                    }
                }
                self.unknown_topics.append(gap)
                return gap
            
            return {'has_gap': False, 'confidence': confidence}
    
    import time
    detector = KnowledgeGapDetector(threshold=0.7)
    
    test_cases = [
        ("什么是碳硅协同", 0.9),
        ("量子计算原理", 0.35),
        ("深度学习", 0.6),
        ("区块链技术", 0.25)
    ]
    
    print("\n知识缺口检测:")
    for query, conf in test_cases:
        gap = detector.detect(query, conf)
        print(f"\n查询: {query}")
        print(f"置信度: {conf:.2f}")
        if gap['has_gap']:
            print(f"  [!] 发现知识缺口!")
            print(f"  需要帮助: {', '.join(gap['required_help'])}")
            print(f"  学习任务: {gap['learning_task']['task_id']}")
        else:
            print(f"  [OK] 知识充足")
    
    print(f"\n总计未知话题: {len(detector.unknown_topics)}")
    
    return True


def show_next_steps():
    """显示下一步"""
    print("\n" + "=" * 60)
    print("下一步操作")
    print("=" * 60)
    
    print("""
1. [安装依赖]
   运行: python scripts/install_llm_dependencies.py

2. [下载模型]
   - DeepSeek-MoE-16B-INT4 (8GB内存)
   - Qwen-1.8B-INT4 (2GB内存，更轻量)

3. [测试LLM加载]
   from elr_sellm.core.llm_engine import create_llm_engine
   engine = create_llm_engine()
   result = engine.load_model('你的模型路径')
   print(result)

4. [集成到主程序]
   编辑 start_elr_sellm.py，选择选项3使用神经网络模式

5. [查看文档]
   - docs/神经网络深度推理实施指南.md
   - scripts/MODEL_DOWNLOAD_GUIDE.txt
""")


def main():
    """主函数"""
    print("=" * 60)
    print("ELR-SELLM 神经网络深度推理测试")
    print("=" * 60)
    
    try:
        # 测试1: 依赖检查
        deps_ready = test_dependency_check()
        
        # 测试2: 模拟推理
        test_mock_reasoning()
        
        # 测试3: 知识缺口检测
        test_knowledge_gap_detection()
        
        # 下一步
        show_next_steps()
        
        print("\n" + "=" * 60)
        print("测试完成!")
        print("=" * 60)
        
    except Exception as e:
        print(f"\n[X] 测试失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
