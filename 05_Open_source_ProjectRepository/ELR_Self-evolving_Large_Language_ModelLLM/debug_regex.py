#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
调试正则表达式匹配
"""

import requests
import re

def test_regex():
    """测试正则表达式"""
    url = "https://www.baidu.com/s"
    params = {
        'wd': 'Python机器学习入门'
    }
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Referer': 'https://www.baidu.com/',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8'
    }
    
    response = requests.get(url, params=params, headers=headers, timeout=10)
    html = response.text
    
    print(f"HTML长度: {len(html)}")
    
    # 测试不同的正则表达式
    patterns = [
        r'<div class="result-op[^"]*".*?<a[^>]*href="([^"]+)"[^>]*>([^<]+)</a>',
        r'<a[^>]*href="([^"]+)"[^>]*>([^<]+)</a>',
        r'<h3[^>]*><a[^>]*href="([^"]+)"[^>]*>([^<]+)</a>',
        r'<a.*?href="([^"]+)".*?>([^<]+)</a>'
    ]
    
    for i, pattern in enumerate(patterns, 1):
        matches = re.findall(pattern, html, re.DOTALL)
        print(f"\n模式{i}: {pattern[:50]}...")
        print(f"  匹配数量: {len(matches)}")
        if matches:
            print(f"  前3个匹配:")
            for j, match in enumerate(matches[:3], 1):
                print(f"    {j}. URL: {match[0][:50]}...")
                print(f"       标题: {match[1]}")

if __name__ == "__main__":
    test_regex()
