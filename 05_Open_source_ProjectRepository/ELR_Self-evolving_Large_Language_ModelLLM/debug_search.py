#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
调试搜索引擎
"""

import requests

def test_baidu_search():
    """测试百度搜索"""
    url = "https://www.baidu.com/s"
    params = {
        'wd': 'Python机器学习入门'
    }
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Referer': 'https://www.baidu.com/',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8'
    }
    
    try:
        response = requests.get(url, params=params, headers=headers, timeout=10)
        print(f"状态码: {response.status_code}")
        print(f"编码: {response.encoding}")
        print(f"内容长度: {len(response.text)}")
        print("\n前500字符:")
        print(response.text[:500])
    except Exception as e:
        print(f"错误: {e}")

if __name__ == "__main__":
    test_baidu_search()
