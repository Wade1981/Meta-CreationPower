#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试学习搜索引擎集成
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_search_engine_integration():
    """测试搜索引擎集成"""
    from elr_sellm.core.search_engine import get_search_engine
    
    print("=" * 60)
    print("测试学习搜索引擎集成")
    print("=" * 60)
    
    engine = get_search_engine()
    
    test_queries = [
        "什么是和清寂静",
        "Python机器学习入门",
        "深度学习优化技巧",
        "神经网络原理",
        "算法入门"
    ]
    
    for query in test_queries:
        print("\n搜索: %s" % query)
        print("-" * 40)
        
        results = engine.search(query)
        
        if results['internal_results']:
            print("【内部知识库】")
            for r in results['internal_results']:
                print("  - [%s] %s" % (r['category'], r['title']))
                print("    %s" % r['content'][:100] + "...")
        
        if results['external_results']:
            print("\n【外部搜索结果】")
            for r in results['external_results']:
                print("  - [%s] [%s] %s" % (r['type'], r['source'], r['title']))
                if r.get('url'):
                    print("    URL: %s" % r['url'])
        
        print("\n总计结果: %d条" % results['total_results'])

if __name__ == "__main__":
    test_search_engine_integration()
