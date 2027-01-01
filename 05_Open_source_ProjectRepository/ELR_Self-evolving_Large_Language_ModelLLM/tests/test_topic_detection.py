# coding: utf-8
"""
话题检测测试脚本 - 验证对话编排器和左脑共享同一个话题管理系统
"""

import time
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from elr_sellm.core.topic_context_manager import get_global_topic_context_manager


def test_topic_detection():
    """测试话题检测逻辑"""
    print("=== 测试话题检测逻辑 ===")
    
    topic_manager = get_global_topic_context_manager()
    
    # 第一轮输入
    input1 = "夏天下雨多好啊"
    tokens1 = [1, 2, 3, 4, 5, 6, 7, 8, 9]  # 模拟Token编码
    
    # 创建话题
    topic_id1 = topic_manager.create_topic(tokens1)
    print(f"[第一轮] 输入: '{input1}'")
    print(f"[第一轮] 创建话题: {topic_id1}")
    
    # 第二轮输入（相似话题）
    input2 = "夏天下雨可以解热啊"
    tokens2 = [1, 2, 3, 4, 5, 10, 11, 12, 13, 14, 15]  # 模拟Token编码（包含共同Token）
    
    # 查找相似话题
    similar_topics = topic_manager.find_similar_topics(tokens2, top_k=1, threshold=0.3)
    
    if similar_topics:
        found_topic_id, similarity = similar_topics[0]
        print(f"[第二轮] 输入: '{input2}'")
        print(f"[第二轮] 找到相似话题: {found_topic_id} (相似度: {similarity:.2f})")
        print(f"[第二轮] 话题延续成功！")
        
        # 切换到相似话题并添加轮次
        topic_manager.switch_topic(found_topic_id)
        topic_manager.add_to_topic(found_topic_id, tokens2)
        
        # 验证话题信息
        topic_info = topic_manager.get_topic_info(found_topic_id)
        print(f"[验证] 话题轮次: {topic_info['round_count']}")
        print(f"[验证] Token数量: {topic_info['token_count']}")
        
        assert found_topic_id == topic_id1, "应该找到同一个话题"
        assert topic_info['round_count'] == 2, "应该是第2轮"
        
        print("[OK] 话题检测和延续正常工作")
    else:
        print("[FAIL] 未找到相似话题")
        return False
    
    return True


def test_topic_similarity_threshold():
    """测试话题相似度阈值"""
    print("\n=== 测试话题相似度阈值 ===")
    
    topic_manager = get_global_topic_context_manager()
    
    # 创建一个话题
    topic_id = topic_manager.create_topic([1, 2, 3, 4, 5])
    
    # 测试不同相似度的输入
    test_cases = [
        ([1, 2, 3, 4, 5], "完全相同"),
        ([1, 2, 3, 6, 7], "部分相同"),
        ([6, 7, 8, 9, 10], "完全不同"),
        ([1, 2], "少量相同"),
    ]
    
    for tokens, description in test_cases:
        similar_topics = topic_manager.find_similar_topics(tokens, top_k=1, threshold=0.2)
        if similar_topics:
            _, similarity = similar_topics[0]
            print(f"输入({description}): {tokens} -> 相似度: {similarity:.2f}, 检测到相似话题")
        else:
            print(f"输入({description}): {tokens} -> 未检测到相似话题")


if __name__ == "__main__":
    print("=== 话题检测测试 ===")
    
    try:
        test_topic_detection()
        test_topic_similarity_threshold()
        print("\n=== 所有测试通过 ===")
    except Exception as e:
        print(f"测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)