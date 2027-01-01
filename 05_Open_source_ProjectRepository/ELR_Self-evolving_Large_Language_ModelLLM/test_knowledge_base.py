#!/usr/bin/env python3
"""
测试可扩展知识库功能
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from elr_sellm.infra.knowledge_base import KnowledgeBase, KnowledgeCategory


def test_knowledge_base():
    """测试知识库基本功能"""
    print("="*70)
    print("测试知识库功能")
    print("="*70)
    
    kb = KnowledgeBase()
    
    # 1. 测试默认知识
    print("\n1. 测试默认知识:")
    stats = kb.get_stats()
    print("   总知识条目:", stats['total_knowledge'])
    print("   分类统计:", stats['categories'])
    
    # 2. 测试搜索
    print("\n2. 测试搜索功能:")
    queries = ["碳硅", "和清", "记忆", "Python"]
    for query in queries:
        results = kb.search_knowledge(query, top_k=1)
        if results:
            print("   搜索", query, ": 找到", results[0]['key'])
        else:
            print("   搜索", query, ": 未找到")
    
    # 3. 测试添加新知识
    print("\n3. 测试添加新知识:")
    kb.add_knowledge(
        "Python",
        "Python是一种高级编程语言，以其简洁的语法和强大的生态系统著称。",
        category=KnowledgeCategory.GENERAL_KNOWLEDGE.value,
        importance=0.8,
        keywords=["编程", "语言", "代码"],
        aliases=["Python语言", "Py"]
    )
    print("   添加了Python知识")
    
    kb.add_knowledge(
        "项目简介",
        "ELR-SELLM是启蒙灯塔起源团开发的碳硅协同智能系统，基于和清寂静原则构建。",
        category=KnowledgeCategory.PROJECT_INFO.value,
        importance=0.9,
        keywords=["项目", "系统", "协同"],
        aliases=["ELR-SELLM介绍"]
    )
    print("   添加了项目简介知识")
    
    # 4. 再次搜索新添加的知识
    print("\n4. 测试搜索新添加的知识:")
    search_results = kb.search_knowledge("Python", top_k=2)
    for result in search_results:
        print("   【", result['key'], "】(得分:", result['score'], ")")
    
    # 5. 测试按分类浏览
    print("\n5. 测试按分类浏览:")
    for cat in ['elr_core', 'general_knowledge', 'project_info']:
        cat_items = kb.get_by_category(cat)
        print("   ", cat, "分类:", len(cat_items), "条知识")
    
    # 6. 测试获取统计
    print("\n6. 查看最新统计:")
    new_stats = kb.get_stats()
    print("   总知识条目:", new_stats['total_knowledge'])
    print("   分类分布:", new_stats['categories'])
    
    print("\n" + "="*70)
    print("知识库测试完成！")
    print("="*70)
    
    print("\n现在你可以:")
    print("   1. 运行 start_elr_sellm.py 开始对话")
    print("   2. 在对话中输入 'knowledge' 进入知识管理")
    print("   3. 添加你想让系统了解的知识")


if __name__ == "__main__":
    test_knowledge_base()
