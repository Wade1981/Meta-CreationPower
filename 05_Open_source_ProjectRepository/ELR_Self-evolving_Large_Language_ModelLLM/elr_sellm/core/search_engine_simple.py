#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
学习搜索引擎模块 - 简化版
"""

import requests
import json
import re
from typing import List, Dict, Any, Optional

class LearningSearchEngine:
    """学习搜索引擎核心类"""
    
    def __init__(self):
        self.search_providers = {
            'baidu': BaiduMobileSearchProvider()
        }
    
    def search(self, query: str, max_results: int = 5) -> Dict[str, Any]:
        """执行搜索"""
        results = {
            'query': query,
            'internal_results': [],
            'external_results': {},
            'total_results': 0
        }
        
        # 1. 内部知识库检索（如果存在）
        internal_result = self._search_internal_knowledge_base(query)
        if internal_result:
            results['internal_results'] = internal_result
        
        # 2. 如果内部没有结果，搜索外部资源
        if not results['internal_results']:
            for provider_name, provider in self.search_providers.items():
                try:
                    external_result = provider.search(query, max_results)
                    if external_result:
                        results['external_results'][provider_name] = external_result
                        results['total_results'] += len(external_result)
                except Exception as e:
                    print(f"[搜索引擎] {provider_name}搜索失败: {e}")
        
        return results
    
    def _search_internal_knowledge_base(self, query: str) -> List[Dict[str, str]]:
        """搜索内部知识库"""
        try:
            from elr_sellm.core.knowledge_base import get_knowledge_base
            kb = get_knowledge_base()
            
            results = kb.search(query)
            if results:
                return [{
                    'title': r.get('title', ''),
                    'content': r.get('content', '')[:200],
                    'source': 'internal'
                } for r in results]
        except ImportError:
            pass
        except Exception as e:
            print(f"[搜索引擎] 内部知识库搜索失败: {e}")
        
        return []

class BaiduMobileSearchProvider:
    """百度移动端搜索提供者 - 使用更简单的API"""
    
    def search(self, query: str, max_results: int = 5) -> List[Dict[str, str]]:
        """使用百度移动端搜索"""
        # 使用百度移动端搜索API
        url = "https://m.baidu.com/s"
        params = {
            'word': query,
            'pn': 0
        }
        
        headers = {
            'User-Agent': 'Mozilla/5.0 (Linux; Android 6.0; Nexus 5 Build/MRA58N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36',
            'Referer': 'https://m.baidu.com/'
        }
        
        try:
            response = requests.get(url, params=params, headers=headers, timeout=10)
            html = response.text
            
            results = []
            
            # 使用更简单的模式匹配搜索结果
            # 移动端页面结构更简单
            # 匹配格式: <a href="url" ...>标题</a>
            pattern = r'<a[^>]*href="([^"]+)"[^>]*>([^<]+)</a>'
            matches = re.findall(pattern, html)
            
            for url, title in matches[:max_results * 2]:  # 取多一些结果过滤
                # 过滤掉非搜索结果的链接
                if not url.startswith('http'):
                    continue
                
                # 判断来源平台
                source = self._identify_source(url)
                
                # 过滤掉百度自己的链接和广告
                if 'baidu' in url.lower() and 'http' in url:
                    if 'baidu.com/s?wd=' in url:
                        continue
                
                results.append({
                    'title': title.strip(),
                    'content': '',
                    'url': url,
                    'source': source
                })
            
            return results[:max_results]
            
        except Exception as e:
            print(f"百度移动端搜索失败: {e}")
            return []
    
    def _identify_source(self, url: str) -> str:
        """根据URL识别来源平台"""
        url_lower = url.lower()
        if 'csdn.net' in url_lower:
            return 'CSDN'
        elif 'zhihu.com' in url_lower:
            return '知乎'
        elif 'baike.baidu.com' in url_lower:
            return '百度百科'
        elif 'weibo.com' in url_lower:
            return '微博'
        elif 'jianshu.com' in url_lower:
            return '简书'
        elif 'segmentfault.com' in url_lower:
            return '思否'
        elif 'cnblogs.com' in url_lower:
            return '博客园'
        elif 'github.com' in url_lower:
            return 'GitHub'
        else:
            return '网络'

# 全局搜索引擎实例
_global_search_engine = None

def get_search_engine() -> LearningSearchEngine:
    """获取全局搜索引擎实例"""
    global _global_search_engine
    if _global_search_engine is None:
        _global_search_engine = LearningSearchEngine()
    return _global_search_engine

if __name__ == "__main__":
    # 测试搜索引擎
    engine = LearningSearchEngine()
    
    query = "Python机器学习入门"
    print(f"搜索: {query}")
    results = engine.search(query)
    
    print("\n=== 搜索结果 ===")
    if results['internal_results']:
        print("\n【内部知识库】")
        for r in results['internal_results']:
            print(f"- {r['title']}: {r['content']}")
    
    if results['external_results']:
        for provider, items in results['external_results'].items():
            print(f"\n【{provider.upper()}搜索结果】")
            for r in items:
                print(f"  * [{r['source']}] {r['title']}")
                print(f"    URL: {r['url']}")
    
    print(f"\n总计结果: {results['total_results']}条")
