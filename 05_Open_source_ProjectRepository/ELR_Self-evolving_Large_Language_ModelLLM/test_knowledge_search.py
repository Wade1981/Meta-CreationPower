#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试知识库和搜索引擎集成
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_knowledge_base_and_search():
    """测试知识库和搜索引擎集成"""
    from elr_sellm.core.knowledge_base import get_knowledge_base
    from elr_sellm.core.search_engine import get_search_engine
    
    print("=" * 60)
    print("测试知识库和搜索引擎集成")
    print("=" * 60)
    
    # 测试知识库
    kb = get_knowledge_base()
    print("\n【知识库测试】")
    stats = kb.get_stats()
    print("知识库统计:")
    print("  知识条目数: %d" % stats['total_items'])
    print("  分类: %s" % ", ".join(stats['categories']))
    print("  来源: %s" % ", ".join(stats['sources']))
    print("  关键词数: %d" % stats['total_keywords'])
    
    # 测试搜索
    print("\n【搜索测试】")
    engine = get_search_engine()
    
    test_queries = [
        "Python机器学习入门",
        "深度学习优化",
        "和清寂静"
    ]
    
    for query in test_queries:
        print("\n搜索: %s" % query)
        print("-" * 30)
        
        # 启用学习模式搜索
        results = engine.search(query, need_learning=True)
        
        if results['internal_results']:
            print("【内部知识库】")
            for r in results['internal_results']:
                print("  - [%s] %s" % (r['category'], r['title']))
        
        if results['external_results']:
            print("\n【外部搜索结果】")
            for r in results['external_results']:
                print("  - [%s] [%s] %s" % (r['type'], r['source'], r['title']))
        
        if results['learned_items']:
            print("\n【学习结果】")
            print("  已将 %d 条结果存入知识库" % len(results['learned_items']))
        
        print("总计结果: %d条" % results['total_results'])
    
    # 再次检查知识库统计
    stats = kb.get_stats()
    print("\n【更新后知识库统计】")
    print("知识条目数: %d" % stats['total_items'])
    
    # 测试知识点关联
    print("\n【知识点关联测试】")
    results = kb.search("机器学习")
    if results:
        item = results[0]
        print("找到知识: %s" % item['title'])
        print("关键词: %s" % ", ".join(item.get('keywords', [])))
        print("标签: %s" % ", ".join(item.get('tags', [])))
        print("特征: %s" % str(item.get('features', {})))
        print("样本: %s" % str(item.get('samples', [])[:2]))
        print("应用场景: %s" % str(item.get('applications', [])[:2]))

if __name__ == "__main__":
    test_knowledge_base_and_search()
