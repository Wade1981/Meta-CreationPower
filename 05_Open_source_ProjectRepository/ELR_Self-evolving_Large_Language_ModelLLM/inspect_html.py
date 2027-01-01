#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
检查HTML中的链接格式
"""

import requests

def inspect_html():
    """检查HTML内容"""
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
    
    # 查找包含 'href' 的行
    lines = html.split('\n')
    href_lines = [line for line in lines if 'href' in line.lower()]
    
    print(f"包含href的行数: {len(href_lines)}")
    print("\n前20个包含href的行:")
    for i, line in enumerate(href_lines[:20], 1):
        print(f"\n{i}: {line[:200]}")

if __name__ == "__main__":
    inspect_html()
