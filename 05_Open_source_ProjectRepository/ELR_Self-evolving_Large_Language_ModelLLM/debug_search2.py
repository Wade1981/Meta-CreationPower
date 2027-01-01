#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
详细调试搜索引擎
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def debug_search_engine():
    """详细调试搜索引擎"""
    from elr_sellm.core.search_engine import get_search_engine, BaiduGeneralSearchProvider
    
    print("=" * 60)
    print("详细调试搜索引擎")
    print("=" * 60)
    
    # 直接测试百度搜索提供者
    provider = BaiduGeneralSearchProvider()
    
    query = "Python机器学习入门"
    print(f"\n直接测试百度搜索: {query}")
    
    try:
        results = provider.search(query, max_results=5)
        print(f"搜索结果数量: {len(results)}")
        
        if results:
            print("\n搜索结果:")
            for i, r in enumerate(results, 1):
                print(f"\n结果{i}:")
                print(f"  标题: {r.get('title', '')}")
                print(f"  URL: {r.get('url', '')}")
                print(f"  来源: {r.get('source', '')}")
        else:
            print("未找到搜索结果")
            
    except Exception as e:
        print(f"搜索失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    debug_search_engine()
