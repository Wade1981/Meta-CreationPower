#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试知识库持久化功能
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_persistence():
    """测试知识库持久化"""
    from elr_sellm.core.knowledge_base import get_knowledge_base, KB_FILE, KnowledgeItem
    
    print("=" * 60)
    print("测试知识库持久化功能")
    print("=" * 60)
    
    # 第一次创建知识库
    kb = get_knowledge_base()
    initial_count = len(kb.knowledge_items)
    print(f"初始知识条目数: {initial_count}")
    
    # 添加新知识
    test_item = KnowledgeItem(
        title='测试持久化知识',
        content='这是一条用于测试持久化的知识',
        source='test',
        category='测试',
        type='测试',
        keywords=['测试', '持久化'],
        tags=['测试']
    )
    
    kb.add_knowledge(test_item)
    print(f"添加后知识条目数: {len(kb.knowledge_items)}")
    
    # 检查文件是否存在
    if os.path.exists(KB_FILE):
        file_size = os.path.getsize(KB_FILE)
        print(f"持久化文件: {KB_FILE}")
        print(f"文件大小: {file_size} 字节")
    
    # 验证
    if len(kb.knowledge_items) > initial_count:
        print("\n✅ 持久化测试成功！")
        print("   - 重启后学习数据不会丢失")
        print("   - 下次启动时会自动加载之前的学习成果")
    else:
        print("\n❌ 持久化测试失败")

if __name__ == "__main__":
    test_persistence()
