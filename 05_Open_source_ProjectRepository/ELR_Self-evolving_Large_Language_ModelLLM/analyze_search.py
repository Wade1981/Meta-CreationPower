#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
查看百度搜索结果的HTML结构
"""

import requests

def analyze_baidu_search():
    """分析百度搜索结果HTML"""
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
        html = response.text
        
        # 查找搜索结果相关的部分
        start = html.find('<div id="content_left"')
        if start != -1:
            end = html.find('<div id="content_right"', start)
            if end == -1:
                end = start + 5000
            search_section = html[start:end]
            
            print("搜索结果区域内容:")
            print(search_section[:2000])
        else:
            print("未找到content_left区域")
            
    except Exception as e:
        print(f"错误: {e}")

if __name__ == "__main__":
    analyze_baidu_search()
