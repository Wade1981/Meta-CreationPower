#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试学习搜索引擎
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def test_search_engine():
    """测试搜索引擎"""
    from elr_sellm.core.search_engine import get_search_engine
    
    print("=" * 60)
    print("学习搜索引擎测试")
    print("=" * 60)
    
    engine = get_search_engine()
    
    test_queries = [
        "什么是和清寂静",
        "Python机器学习入门",
        "深度学习优化技巧"
    ]
    
    for query in test_queries:
        print(f"\n搜索: {query}")
        print("-" * 40)
        
        try:
            results = engine.search(query, max_results=3)
            
            print(f"内部结果: {len(results['internal_results'])}条")
            if results['internal_results']:
                for r in results['internal_results']:
                    print(f"  - {r['title']}")
            
            print(f"\n外部结果来源: {list(results['external_results'].keys())}")
            for provider, items in results['external_results'].items():
                print(f"\n【{provider}】")
                for r in items:
                    print(f"  • {r['title']}")
                    if r.get('url'):
                        print(f"    URL: {r['url']}")
            
            print(f"\n总计结果: {results['total_results']}条")
            
        except Exception as e:
            print(f"搜索失败: {e}")
            import traceback
            traceback.print_exc()
    
    print("\n" + "=" * 60)
    print("测试完成")
    print("=" * 60)

if __name__ == "__main__":
    test_search_engine()
