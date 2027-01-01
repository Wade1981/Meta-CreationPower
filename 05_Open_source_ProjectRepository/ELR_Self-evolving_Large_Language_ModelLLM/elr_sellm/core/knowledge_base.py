#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ELR知识库模块 - 支持知识点关联、知识特征、知识样本、知识原文、知识应用
"""

import json
import time
import hashlib
import os
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime

# 持久化文件路径
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data')
KB_FILE = os.path.join(DATA_DIR, 'knowledge_base.json')

class KnowledgeItem:
    """知识条目类"""
    
    def __init__(self, **kwargs):
        self.id = kwargs.get('id', self._generate_id())
        self.title = kwargs.get('title', '')
        self.content = kwargs.get('content', '')
        self.source = kwargs.get('source', '')
        self.url = kwargs.get('url', '')
        self.category = kwargs.get('category', '')
        self.type = kwargs.get('type', '')  # 教程、理论、百科、代码等
        
        # 知识特征
        self.features = kwargs.get('features', {})
        self.keywords = kwargs.get('keywords', [])
        self.tags = kwargs.get('tags', [])
        
        # 知识样本（示例）
        self.samples = kwargs.get('samples', [])
        
        # 知识原文（原始来源内容）
        self.raw_content = kwargs.get('raw_content', '')
        
        # 知识应用（使用场景）
        self.applications = kwargs.get('applications', [])
        
        # 知识点关联
        self.related_topics = kwargs.get('related_topics', [])  # 相关知识点ID列表
        self.parent_topic = kwargs.get('parent_topic', None)     # 父知识点ID
        self.child_topics = kwargs.get('child_topics', [])      # 子知识点ID列表
        
        # 元数据
        self.created_at = kwargs.get('created_at', datetime.now().isoformat())
        self.updated_at = kwargs.get('updated_at', datetime.now().isoformat())
        self.confidence = kwargs.get('confidence', 0.8)          # 置信度
        self.usage_count = kwargs.get('usage_count', 0)          # 使用次数
    
    def _generate_id(self) -> str:
        """生成唯一ID"""
        timestamp = str(time.time())
        return hashlib.md5(timestamp.encode()).hexdigest()[:12]
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            'id': self.id,
            'title': self.title,
            'content': self.content,
            'source': self.source,
            'url': self.url,
            'category': self.category,
            'type': self.type,
            'features': self.features,
            'keywords': self.keywords,
            'tags': self.tags,
            'samples': self.samples,
            'raw_content': self.raw_content,
            'applications': self.applications,
            'related_topics': self.related_topics,
            'parent_topic': self.parent_topic,
            'child_topics': self.child_topics,
            'created_at': self.created_at,
            'updated_at': self.updated_at,
            'confidence': self.confidence,
            'usage_count': self.usage_count
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'KnowledgeItem':
        """从字典创建对象"""
        return cls(**data)
    
    def increment_usage(self):
        """增加使用次数"""
        self.usage_count += 1
        self.updated_at = datetime.now().isoformat()

class KnowledgeBase:
    """知识库管理器"""
    
    def __init__(self):
        self.knowledge_items = {}  # {id: KnowledgeItem}
        self.index = {}            # 关键词索引 {keyword: [id1, id2, ...]}
        self.category_index = {}   # 分类索引 {category: [id1, id2, ...]}
        self.source_index = {}     # 来源索引 {source: [id1, id2, ...]}
        
        # 确保数据目录存在
        self._ensure_data_dir()
        
        # 先尝试从文件加载持久化数据
        if not self._load_from_file():
            # 如果没有持久化数据，加载初始知识
            self._load_initial_knowledge()
        
        print(f"[知识库] 初始化完成，共 {len(self.knowledge_items)} 条知识")
    
    def _ensure_data_dir(self):
        """确保数据目录存在"""
        if not os.path.exists(DATA_DIR):
            os.makedirs(DATA_DIR)
            print(f"[知识库] 创建数据目录: {DATA_DIR}")
    
    def _load_from_file(self) -> bool:
        """从文件加载知识库"""
        if not os.path.exists(KB_FILE):
            print(f"[知识库] 未找到持久化文件: {KB_FILE}")
            return False
        
        try:
            with open(KB_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            if 'knowledge_items' in data:
                for item_data in data['knowledge_items']:
                    item = KnowledgeItem.from_dict(item_data)
                    self.knowledge_items[item.id] = item
                    self._update_indexes(item)
            
            print(f"[知识库] 从文件加载了 {len(self.knowledge_items)} 条知识")
            return True
        except Exception as e:
            print(f"[知识库] 加载文件失败: {e}")
            return False
    
    def save_to_file(self):
        """保存知识库到文件"""
        try:
            data = {
                'knowledge_items': [item.to_dict() for item in self.knowledge_items.values()],
                'saved_at': datetime.now().isoformat()
            }
            
            with open(KB_FILE, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            
            print(f"[知识库] 已保存 {len(self.knowledge_items)} 条知识到文件")
            return True
        except Exception as e:
            print(f"[知识库] 保存文件失败: {e}")
            return False
    
    def _update_indexes(self, item: KnowledgeItem):
        """更新索引"""
        for keyword in item.keywords:
            if keyword not in self.index:
                self.index[keyword] = []
            if item.id not in self.index[keyword]:
                self.index[keyword].append(item.id)
        
        if item.category not in self.category_index:
            self.category_index[item.category] = []
        if item.id not in self.category_index[item.category]:
            self.category_index[item.category].append(item.id)
        
        if item.source not in self.source_index:
            self.source_index[item.source] = []
        if item.id not in self.source_index[item.source]:
            self.source_index[item.source].append(item.id)
    
    def _load_initial_knowledge(self):
        """加载初始知识"""
        initial_knowledge = [
            {
                'title': '和清寂静理念',
                'content': '和清寂静是启蒙灯塔起源团队的核心理念，包括和、清、寂、静四个方面。和代表和谐协同，清代表清晰透明，寂代表恪守边界，静代表冷静从容。',
                'source': 'internal',
                'category': '理念',
                'type': '理论',
                'features': {
                    'domain': '团队文化',
                    'complexity': 'low',
                    'importance': 'high'
                },
                'keywords': ['和清寂静', '理念', '团队文化'],
                'tags': ['理念', '文化', '团队'],
                'samples': [
                    '和：碳硅协同，和而不同，协同共生，开放包容',
                    '清：透明决策，明确分工，硅基专注，清晰沟通',
                    '寂：恪守边界，深度思考，尊重专注，心流状态',
                    '静：冷静应对，循序渐进，持续优化，平衡发展'
                ],
                'applications': [
                    '团队协作指导',
                    '项目管理原则',
                    '个人修养提升'
                ],
                'related_topics': [],
                'confidence': 0.95
            },
            {
                'title': '左右脑分工',
                'content': '左脑负责社交对话能力，包括意图识别、情感分析、关系维护和回复技巧。右脑负责逻辑推理能力，包括逻辑推理、项目管理、科学技术和复杂问题解决。',
                'source': 'internal',
                'category': '架构',
                'type': '理论',
                'features': {
                    'domain': 'AI架构',
                    'complexity': 'medium',
                    'importance': 'high'
                },
                'keywords': ['左右脑', '分工', '架构'],
                'tags': ['架构', 'AI', '分工'],
                'samples': [
                    '左脑：意图识别 → 情感分析 → 回复生成',
                    '右脑：逻辑推理 → 方案设计 → 问题解决'
                ],
                'applications': [
                    '对话系统设计',
                    '智能助手架构',
                    '知识管理系统'
                ],
                'related_topics': [],
                'confidence': 0.9
            },
            {
                'title': 'Python机器学习入门',
                'content': 'Python是机器学习最常用的编程语言，常用库包括NumPy、Pandas、Scikit-learn、TensorFlow和PyTorch。建议从基础语法开始，然后学习数据处理和模型训练。',
                'source': 'internal',
                'category': '技术',
                'type': '教程',
                'features': {
                    'domain': '机器学习',
                    'complexity': 'medium',
                    'importance': 'high'
                },
                'keywords': ['Python', '机器学习', '入门'],
                'tags': ['Python', '机器学习', 'AI'],
                'samples': [
                    'import numpy as np',
                    'from sklearn.model_selection import train_test_split',
                    'model = LinearRegression()'
                ],
                'applications': [
                    '数据分析',
                    '预测建模',
                    '推荐系统'
                ],
                'related_topics': [],
                'confidence': 0.85
            },
            {
                'title': '深度学习优化技巧',
                'content': '深度学习优化包括学习率调整、正则化、批归一化、残差连接、注意力机制等技术。合理使用这些技巧可以显著提升模型性能。',
                'source': 'internal',
                'category': '技术',
                'type': '技术',
                'features': {
                    'domain': '深度学习',
                    'complexity': 'high',
                    'importance': 'high'
                },
                'keywords': ['深度学习', '优化', '技巧'],
                'tags': ['深度学习', '优化', '神经网络'],
                'samples': [
                    'optimizer = AdamW(model.parameters(), lr=1e-4)',
                    'model = torch.nn.Sequential(BatchNorm1d(64), ...)',
                    'output = attention(query, key, value)'
                ],
                'applications': [
                    '模型训练优化',
                    '性能提升',
                    '超参数调优'
                ],
                'related_topics': [],
                'confidence': 0.88
            },
            {
                'title': '自然语言处理基础',
                'content': 'NLP基础包括词向量、文本分类、情感分析、命名实体识别、机器翻译等任务。Transformer架构是现代NLP的基础。',
                'source': 'internal',
                'category': '技术',
                'type': '理论',
                'features': {
                    'domain': '自然语言处理',
                    'complexity': 'medium',
                    'importance': 'high'
                },
                'keywords': ['NLP', '自然语言处理', 'Transformer'],
                'tags': ['NLP', 'Transformer', '文本处理'],
                'samples': [
                    'tokenizer = BertTokenizer.from_pretrained("bert-base-chinese")',
                    'embedding = model(input_ids)'
                ],
                'applications': [
                    '聊天机器人',
                    '文本分类',
                    '机器翻译'
                ],
                'related_topics': [],
                'confidence': 0.92
            }
        ]
        
        for item in initial_knowledge:
            kb_item = KnowledgeItem(**item)
            self.knowledge_items[kb_item.id] = kb_item
            self._update_indexes(kb_item)
    
    def add_knowledge(self, item: KnowledgeItem, auto_save: bool = True):
        """添加知识条目"""
        self.knowledge_items[item.id] = item
        
        # 更新索引
        self._update_indexes(item)
        
        # 自动保存到文件
        if auto_save:
            self.save_to_file()
    
    def search(self, query: str, max_results: int = 5) -> List[Dict[str, Any]]:
        """搜索知识库"""
        query_lower = query.lower()
        results = set()
        
        # 关键词匹配
        for keyword in self.index:
            if keyword.lower() in query_lower:
                results.update(self.index[keyword])
        
        # 标题和内容匹配
        for item_id, item in self.knowledge_items.items():
            if (query_lower in item.title.lower() or 
                query_lower in item.content.lower()):
                results.add(item_id)
        
        # 转换为结果列表
        result_list = []
        for item_id in list(results)[:max_results]:
            item = self.knowledge_items[item_id]
            item.increment_usage()
            result_list.append(item.to_dict())
        
        return result_list
    
    def get_by_id(self, item_id: str) -> Optional[KnowledgeItem]:
        """根据ID获取知识条目"""
        return self.knowledge_items.get(item_id)
    
    def get_by_category(self, category: str) -> List[Dict[str, Any]]:
        """根据分类获取知识条目"""
        results = []
        if category in self.category_index:
            for item_id in self.category_index[category]:
                item = self.knowledge_items[item_id]
                results.append(item.to_dict())
        return results
    
    def add_search_result(self, search_result: Dict[str, str], user_query: str):
        """将搜索结果添加到知识库"""
        features = self._extract_features(search_result, user_query)
        keywords = self._extract_keywords(search_result)
        
        item = KnowledgeItem(
            title=search_result.get('title', ''),
            content=search_result.get('content', '')[:500],
            source=search_result.get('source', 'external'),
            url=search_result.get('url', ''),
            category=self._infer_category(search_result),
            type=search_result.get('type', 'unknown'),
            features=features,
            keywords=keywords,
            tags=keywords[:5],
            raw_content=search_result.get('content', ''),
            related_topics=self._find_related_topics(keywords)
        )
        
        self.add_knowledge(item)
        print(f"[知识库] 已添加知识: {item.title}")
        return item
    
    def _extract_features(self, result: Dict[str, str], query: str) -> Dict[str, str]:
        """提取知识特征"""
        return {
            'domain': self._infer_domain(query),
            'complexity': 'medium',
            'importance': 'medium',
            'query': query,
            'source_type': result.get('type', 'unknown')
        }
    
    def _extract_keywords(self, result: Dict[str, str]) -> List[str]:
        """提取关键词"""
        title = result.get('title', '')
        content = result.get('content', '')
        
        keywords = []
        
        # 从标题提取
        technical_keywords = [
            'python', '机器学习', '深度学习', '神经网络', '算法', '数据结构',
            '编程', '代码', '开发', '技术', '架构', '设计', '理论',
            '原理', '概念', '分析', '优化', '模型', '框架', 'API',
            '计算机', '人工智能', 'NLP', 'CV', 'TensorFlow', 'PyTorch',
            '和清寂静', '左右脑', '意图识别', '情感分析'
        ]
        
        text = (title + ' ' + content).lower()
        for keyword in technical_keywords:
            if keyword.lower() in text and keyword not in keywords:
                keywords.append(keyword)
        
        return keywords
    
    def _infer_category(self, result: Dict[str, str]) -> str:
        """推断分类"""
        title = result.get('title', '').lower()
        content = result.get('content', '').lower()
        
        if any(word in title or word in content for word in ['理念', '文化', '团队']):
            return '理念'
        elif any(word in title or word in content for word in ['架构', '设计', '系统']):
            return '架构'
        elif any(word in title or word in content for word in ['技术', '教程', '入门', '详解']):
            return '技术'
        else:
            return '其他'
    
    def _infer_domain(self, query: str) -> str:
        """推断领域"""
        query_lower = query.lower()
        
        domain_keywords = {
            '机器学习': ['机器学习', 'ML', '模型训练'],
            '深度学习': ['深度学习', 'DL', '神经网络', 'Transformer'],
            'NLP': ['NLP', '自然语言', '文本', '对话'],
            '计算机视觉': ['CV', '图像', '视觉'],
            '团队文化': ['理念', '文化', '团队', '和清寂静'],
            'AI架构': ['架构', '左右脑', '系统设计']
        }
        
        for domain, keywords in domain_keywords.items():
            if any(keyword in query_lower for keyword in keywords):
                return domain
        
        return '通用'
    
    def _find_related_topics(self, keywords: List[str]) -> List[str]:
        """查找相关知识点"""
        related_ids = []
        for keyword in keywords:
            if keyword in self.index:
                related_ids.extend(self.index[keyword])
        return list(set(related_ids))[:3]
    
    def get_stats(self) -> Dict[str, Any]:
        """获取知识库统计信息"""
        return {
            'total_items': len(self.knowledge_items),
            'categories': list(self.category_index.keys()),
            'sources': list(self.source_index.keys()),
            'total_keywords': len(self.index)
        }

# 全局知识库实例
_global_knowledge_base = None

def get_knowledge_base() -> KnowledgeBase:
    """获取全局知识库实例"""
    global _global_knowledge_base
    if _global_knowledge_base is None:
        _global_knowledge_base = KnowledgeBase()
    return _global_knowledge_base

if __name__ == "__main__":
    # 测试知识库
    kb = get_knowledge_base()
    
    print("=" * 60)
    print("知识库测试")
    print("=" * 60)
    
    stats = kb.get_stats()
    print("知识库统计:")
    print("  知识条目数: %d" % stats['total_items'])
    print("  分类: %s" % ", ".join(stats['categories']))
    print("  来源: %s" % ", ".join(stats['sources']))
    print("  关键词数: %d" % stats['total_keywords'])
    
    print("\n搜索测试:")
    results = kb.search("Python机器学习")
    print("搜索 'Python机器学习' 找到 %d 条结果" % len(results))
    for r in results:
        print("  - [%s] %s" % (r['category'], r['title']))
    
    print("\n添加搜索结果测试:")
    test_result = {
        'title': '深度学习入门教程 - CSDN',
        'content': '深度学习是机器学习的一个分支，使用多层神经网络进行特征学习...',
        'source': 'CSDN',
        'url': 'https://blog.csdn.net/dl/intro',
        'type': '教程'
    }
    new_item = kb.add_search_result(test_result, "深度学习入门")
    print("已添加知识: %s" % new_item.title)
    
    stats = kb.get_stats()
    print("更新后知识条目数: %d" % stats['total_items'])
