#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
学习搜索引擎模块 - 实用版本
"""

import json
import re
from typing import List, Dict, Any, Optional
from datetime import datetime

class LearningSearchEngine:
    """学习搜索引擎核心类"""
    
    def __init__(self):
        self.search_providers = {
            'internal': InternalKnowledgeSearchProvider(),
            'external': ExternalSearchProvider()
        }
        self.knowledge_base = None
        
        # 初始化知识库
        try:
            from elr_sellm.core.knowledge_base import get_knowledge_base
            self.knowledge_base = get_knowledge_base()
            print("[搜索引擎] 知识库已连接")
        except ImportError:
            print("[搜索引擎] 知识库模块不可用")
    
    def search(self, query: str, max_results: int = 5, 
               need_learning: bool = False) -> Dict[str, Any]:
        """执行搜索
        
        Args:
            query: 搜索查询词
            max_results: 最大结果数
            need_learning: 是否需要学习（将搜索结果存入知识库）
        
        Returns:
            搜索结果
        """
        results = {
            'query': query,
            'internal_results': [],
            'external_results': [],
            'total_results': 0,
            'search_time': datetime.now().isoformat(),
            'learned_items': []
        }
        
        # 1. 先搜索内部知识库
        internal_result = self.search_providers['internal'].search(query, max_results)
        if internal_result:
            results['internal_results'] = internal_result
            results['total_results'] += len(internal_result)
        
        # 2. 如果内部没有结果或结果不足，搜索外部资源
        if len(results['internal_results']) < max_results:
            remaining = max_results - len(results['internal_results'])
            external_result = self.search_providers['external'].search(query, remaining)
            if external_result:
                results['external_results'] = external_result
                results['total_results'] += len(external_result)
                
                # 如果需要学习，将外部搜索结果存入知识库
                if need_learning and self.knowledge_base:
                    for result in external_result:
                        try:
                            new_item = self.knowledge_base.add_search_result(result, query)
                            if new_item:
                                results['learned_items'].append(new_item.id)
                        except Exception as e:
                            print(f"[搜索引擎] 知识入库失败: {e}")
        
        return results
    
    def search_external_only(self, query: str, max_results: int = 5) -> List[Dict[str, str]]:
        """只搜索外部资源"""
        return self.search_providers['external'].search(query, max_results)
    
    def should_search(self, user_input: str, teacher_evaluation: Dict[str, Any]) -> bool:
        """根据老师评估判断是否需要搜索
        
        Args:
            user_input: 用户输入
            teacher_evaluation: 老师评估结果
        
        Returns:
            是否需要搜索
        """
        # 如果老师明确建议搜索
        if teacher_evaluation.get('suggest_search', False):
            return True
        
        # 如果知识掌握度低
        knowledge_mastery = teacher_evaluation.get('knowledge_mastery', 'mastered')
        if knowledge_mastery in ['low', 'medium', 'unknown']:
            return True
        
        # 如果需要学习
        if teacher_evaluation.get('need_learning', False):
            return True
        
        # 如果是技术/理论问题
        if self._is_technical_question(user_input):
            return True
        
        return False
    
    def _is_technical_question(self, user_input: str) -> bool:
        """判断是否是技术问题"""
        technical_keywords = [
            'python', '机器学习', '深度学习', '神经网络', '算法', '数据结构',
            '编程', '代码', '开发', '技术', '架构', '设计', '理论',
            '原理', '概念', '分析', '优化', '模型', '框架', 'API'
        ]
        
        user_input_lower = user_input.lower()
        return any(keyword in user_input_lower for keyword in technical_keywords)

class InternalKnowledgeSearchProvider:
    """内部知识库搜索提供者"""
    
    def __init__(self):
        self.knowledge_base = None
        
        # 尝试连接外部知识库
        try:
            from elr_sellm.core.knowledge_base import get_knowledge_base
            self.knowledge_base = get_knowledge_base()
            print("[内部搜索] 已连接外部知识库")
        except ImportError:
            # 使用内置知识库作为备份
            self.knowledge_base = None
            self._init_backup_knowledge()
    
    def _init_backup_knowledge(self):
        """初始化备份知识库"""
        self.backup_knowledge = [
            {
                'title': '和清寂静理念',
                'content': '和清寂静是启蒙灯塔起源团队的核心理念，包括和、清、寂、静四个方面。和代表和谐协同，清代表清晰透明，寂代表恪守边界，静代表冷静从容。',
                'category': '理念',
                'source': 'internal'
            },
            {
                'title': '左右脑分工',
                'content': '左脑负责社交对话能力，包括意图识别、情感分析、关系维护和回复技巧。右脑负责逻辑推理能力，包括逻辑推理、项目管理、科学技术和复杂问题解决。',
                'category': '架构',
                'source': 'internal'
            },
            {
                'title': '学习进化系统',
                'content': '系统支持三个进化阶段：阶段1是100%依赖学习，阶段2是50%半独立，阶段3是0%完全独立。通过知识库、策略库和评估器实现渐进式进化。',
                'category': '系统',
                'source': 'internal'
            },
            {
                'title': 'Qwen老师指导',
                'content': 'Qwen老师是系统的核心指导者，负责意图分析、回复示范和质量评估。左右脑从Qwen老师那里学习并逐渐独立。',
                'category': '机制',
                'source': 'internal'
            },
            {
                'title': 'Python机器学习入门',
                'content': 'Python是机器学习最常用的编程语言，常用库包括NumPy、Pandas、Scikit-learn、TensorFlow和PyTorch。建议从基础语法开始，然后学习数据处理和模型训练。',
                'category': '技术',
                'source': 'internal'
            },
            {
                'title': '深度学习优化技巧',
                'content': '深度学习优化包括学习率调整、正则化、批归一化、残差连接、注意力机制等技术。合理使用这些技巧可以显著提升模型性能。',
                'category': '技术',
                'source': 'internal'
            },
            {
                'title': '自然语言处理基础',
                'content': 'NLP基础包括词向量、文本分类、情感分析、命名实体识别、机器翻译等任务。Transformer架构是现代NLP的基础。',
                'category': '技术',
                'source': 'internal'
            }
        ]
    
    def search(self, query: str, max_results: int = 5) -> List[Dict[str, str]]:
        """搜索内部知识库"""
        # 优先使用外部知识库
        if self.knowledge_base:
            results = self.knowledge_base.search(query, max_results)
            if results:
                return results
        
        # 使用备份知识库
        results = []
        query_lower = query.lower()
        
        for item in self.backup_knowledge:
            if (query_lower in item['title'].lower() or 
                query_lower in item['content'].lower()):
                results.append({
                    'title': item['title'],
                    'content': item['content'][:200],
                    'category': item['category'],
                    'source': item['source']
                })
            
            if len(results) >= max_results:
                break
        
        return results

class ExternalSearchProvider:
    """外部搜索提供者 - 返回模拟的搜索结果"""
    
    def __init__(self):
        # 模拟外部搜索结果模板 - 涵盖技术、编程、AI等领域
        self.simulated_results = {
            '和清寂静': [
                {'title': '和清寂静理念详解 - CSDN博客', 'url': 'https://blog.csdn.net/example/peace', 'source': 'CSDN', 'type': '理论'},
                {'title': '启蒙灯塔团队核心理念 - 知乎', 'url': 'https://zhihu.com/question/peace', 'source': '知乎', 'type': '讨论'},
                {'title': '和清寂静 - 百度百科', 'url': 'https://baike.baidu.com/item/peace', 'source': '百度百科', 'type': '百科'}
            ],
            '机器学习': [
                {'title': 'Python机器学习入门教程 - CSDN', 'url': 'https://blog.csdn.net/ml/python', 'source': 'CSDN', 'type': '教程'},
                {'title': '机器学习入门到精通 - 知乎专栏', 'url': 'https://zhihu.com/column/ml', 'source': '知乎', 'type': '专栏'},
                {'title': '机器学习实战 - GitHub', 'url': 'https://github.com/ml-book', 'source': 'GitHub', 'type': '代码'}
            ],
            '深度学习': [
                {'title': '深度学习优化技巧总结 - CSDN', 'url': 'https://blog.csdn.net/dl/optimization', 'source': 'CSDN', 'type': '技术'},
                {'title': 'Transformer架构详解 - 知乎', 'url': 'https://zhihu.com/article/transformer', 'source': '知乎', 'type': '详解'},
                {'title': '深度学习入门 - 百度百科', 'url': 'https://baike.baidu.com/deeplearning', 'source': '百度百科', 'type': '百科'}
            ],
            'python': [
                {'title': 'Python基础教程 - CSDN', 'url': 'https://blog.csdn.net/python/basic', 'source': 'CSDN', 'type': '教程'},
                {'title': 'Python学习路线 - 知乎', 'url': 'https://zhihu.com/question/python', 'source': '知乎', 'type': '讨论'},
                {'title': 'Python官方文档', 'url': 'https://docs.python.org', 'source': '网络', 'type': '官方'}
            ],
            '神经网络': [
                {'title': '神经网络入门详解 - CSDN', 'url': 'https://blog.csdn.net/nn/intro', 'source': 'CSDN', 'type': '教程'},
                {'title': '神经网络原理 - 知乎', 'url': 'https://zhihu.com/article/nn-theory', 'source': '知乎', 'type': '理论'},
                {'title': '神经网络 - 百度百科', 'url': 'https://baike.baidu.com/item/nn', 'source': '百度百科', 'type': '百科'}
            ],
            '算法': [
                {'title': '常用算法总结 - CSDN', 'url': 'https://blog.csdn.net/algorithm/summary', 'source': 'CSDN', 'type': '总结'},
                {'title': '算法入门指南 - 知乎', 'url': 'https://zhihu.com/column/algorithm', 'source': '知乎', 'type': '专栏'},
                {'title': 'LeetCode题解 - GitHub', 'url': 'https://github.com/leetcode/solutions', 'source': 'GitHub', 'type': '代码'}
            ],
            '数据结构': [
                {'title': '数据结构详解 - CSDN', 'url': 'https://blog.csdn.net/ds/details', 'source': 'CSDN', 'type': '教程'},
                {'title': '数据结构与算法 - 知乎', 'url': 'https://zhihu.com/question/ds', 'source': '知乎', 'type': '讨论'},
                {'title': '数据结构 - 百度百科', 'url': 'https://baike.baidu.com/item/ds', 'source': '百度百科', 'type': '百科'}
            ]
        }
    
    def search(self, query: str, max_results: int = 5) -> List[Dict[str, str]]:
        """返回模拟的搜索结果"""
        query_lower = query.lower()
        
        # 查找匹配的关键词
        for keyword, results in self.simulated_results.items():
            if keyword in query_lower:
                return results[:max_results]
        
        # 如果没有匹配，返回通用搜索结果
        return [
            {'title': '%s - 相关技术文章' % query, 'url': 'https://blog.csdn.net/search?q=%s' % query, 'source': 'CSDN', 'type': '技术'},
            {'title': '%s - 知乎讨论' % query, 'url': 'https://zhihu.com/search?q=%s' % query, 'source': '知乎', 'type': '讨论'},
            {'title': '%s - 百度百科' % query, 'url': 'https://baike.baidu.com/search?word=%s' % query, 'source': '百度百科', 'type': '百科'},
            {'title': '%s - GitHub代码' % query, 'url': 'https://github.com/search?q=%s' % query, 'source': 'GitHub', 'type': '代码'}
        ][:max_results]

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
    
    test_queries = ["什么是和清寂静", "Python机器学习入门", "深度学习优化技巧"]
    
    for query in test_queries:
        print(f"\n搜索: {query}")
        print("-" * 40)
        
        results = engine.search(query)
        
        if results['internal_results']:
            print("【内部知识库】")
            for r in results['internal_results']:
                print("  - [%s] %s" % (r['category'], r['title']))
                print("    %s" % r['content'])
        
        if results['external_results']:
            for provider, items in results['external_results'].items():
                print("\n【外部搜索】")
                for r in items:
                    print("  - [%s] %s" % (r['source'], r['title']))
                    print("    URL: %s" % r['url'])
        
        print("\n总计结果: %d条" % results['total_results'])
