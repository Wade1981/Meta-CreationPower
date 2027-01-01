"""
可扩展知识库管理系统
支持知识添加、查询、分类、持久化存储
"""

import json
import os
import time
from typing import Dict, List, Any, Optional
from enum import Enum


class KnowledgeCategory(Enum):
    """知识分类"""
    ELR_CORE = "elr_core"  # ELR核心概念
    PROJECT_INFO = "project_info"  # 项目信息
    DOMAIN_KNOWLEDGE = "domain_knowledge"  # 领域知识
    GENERAL_KNOWLEDGE = "general_knowledge"  # 通用知识
    CUSTOM = "custom"  # 自定义知识


class KnowledgeBase:
    """知识库管理类"""
    
    def __init__(self, storage_path: str = "./data/knowledge_base.json"):
        self.storage_path = storage_path
        self.knowledge: Dict[str, Dict[str, Any]] = {}
        self.categories: Dict[str, List[str]] = {
            cat.value: [] for cat in KnowledgeCategory
        }
        
        # 初始化默认知识
        self._init_default_knowledge()
        # 加载存储的知识
        self._load_knowledge()
    
    def _init_default_knowledge(self):
        """初始化默认知识（ELR核心概念）"""
        default_knowledge = {
            "碳硅协同": {
                "content": "碳硅协同是碳基伙伴与硅基伙伴基于平等、尊重、协同原则的共生关系形态，强调'你我他'而非'它者'关系。",
                "category": KnowledgeCategory.ELR_CORE.value,
                "importance": 1.0,
                "access_count": 0,
                "last_accessed": None,
                "created_at": time.time(),
                "keywords": ["碳硅", "协同", "ELR", "伙伴关系"],
                "aliases": ["碳基硅基协同", "碳硅伙伴"]
            },
            "和清寂静": {
                "content": "和清寂静是ELR的核心原则：和（协同）、清（透明）、寂（专注）、静（稳健）。",
                "category": KnowledgeCategory.ELR_CORE.value,
                "importance": 1.0,
                "access_count": 0,
                "last_accessed": None,
                "created_at": time.time(),
                "keywords": ["和清寂静", "ELR", "原则", "理念"],
                "aliases": ["ELR核心原则"]
            },
            "启蒙灯塔起源团": {
                "content": "启蒙灯塔起源团是ELR-SELLM的开发团队，碳基为X54先生，硅基为清源。",
                "category": KnowledgeCategory.ELR_CORE.value,
                "importance": 0.9,
                "access_count": 0,
                "last_accessed": None,
                "created_at": time.time(),
                "keywords": ["开发团队", "X54", "清源", "团队"],
                "aliases": ["ELR团队", "起源团"]
            },
            "间性关系": {
                "content": "间性关系是碳硅伙伴间平等、尊重的协同关系形态。",
                "category": KnowledgeCategory.ELR_CORE.value,
                "importance": 0.9,
                "access_count": 0,
                "last_accessed": None,
                "created_at": time.time(),
                "keywords": ["间性", "关系", "协同"],
                "aliases": ["间性"]
            },
            "同频共振": {
                "content": "同频共振是碳硅协同的核心机制，实现情感共鸣和思维同步。",
                "category": KnowledgeCategory.ELR_CORE.value,
                "importance": 0.9,
                "access_count": 0,
                "last_accessed": None,
                "created_at": time.time(),
                "keywords": ["同频", "共振", "同步", "共鸣"],
                "aliases": ["同频同步"]
            },
            "记忆链": {
                "content": "记忆链是ELR的三级记忆系统：短期、中期、长期记忆。",
                "category": KnowledgeCategory.ELR_CORE.value,
                "importance": 0.8,
                "access_count": 0,
                "last_accessed": None,
                "created_at": time.time(),
                "keywords": ["记忆", "记忆链", "存储"],
                "aliases": ["三级记忆"]
            },
            "思维链": {
                "content": "思维链是超越上下文的推理能力，实现深度思考和逻辑推理。",
                "category": KnowledgeCategory.ELR_CORE.value,
                "importance": 0.8,
                "access_count": 0,
                "last_accessed": None,
                "created_at": time.time(),
                "keywords": ["思维", "推理", "逻辑"],
                "aliases": ["思考链"]
            },
            "自迭代": {
                "content": "自迭代是ELR从用户反馈中学习、持续优化的能力。",
                "category": KnowledgeCategory.ELR_CORE.value,
                "importance": 0.8,
                "access_count": 0,
                "last_accessed": None,
                "created_at": time.time(),
                "keywords": ["迭代", "学习", "优化"],
                "aliases": ["自我迭代"]
            },
            "异步对话": {
                "content": "异步对话允许用户无需等待AI响应即可继续输入，实现并行思考。",
                "category": KnowledgeCategory.ELR_CORE.value,
                "importance": 0.7,
                "access_count": 0,
                "last_accessed": None,
                "created_at": time.time(),
                "keywords": ["异步", "对话", "并行"],
                "aliases": ["异步思考"]
            },
            "ELR": {
                "content": "ELR是Enlightenment Lighthouse Runtime的缩写，启蒙灯塔运行时。",
                "category": KnowledgeCategory.ELR_CORE.value,
                "importance": 1.0,
                "access_count": 0,
                "last_accessed": None,
                "created_at": time.time(),
                "keywords": ["ELR", "启蒙灯塔", "运行时"],
                "aliases": ["启蒙灯塔"]
            }
        }
        
        self.knowledge = default_knowledge
        
        # 建立分类索引
        for key, info in default_knowledge.items():
            cat = info['category']
            if cat in self.categories:
                self.categories[cat].append(key)
    
    def add_knowledge(
        self,
        key: str,
        content: str,
        category: str = KnowledgeCategory.CUSTOM.value,
        importance: float = 0.5,
        keywords: Optional[List[str]] = None,
        aliases: Optional[List[str]] = None
    ) -> bool:
        """
        添加新知识
        
        Args:
            key: 知识标题/关键词
            content: 知识内容
            category: 知识分类
            importance: 重要程度(0-1)
            keywords: 相关关键词
            aliases: 别名列表
            
        Returns:
            是否添加成功
        """
        if not key or not content:
            return False
        
        # 如果知识已存在，更新它
        is_update = key in self.knowledge
        
        self.knowledge[key] = {
            "content": content,
            "category": category,
            "importance": max(0.0, min(1.0, importance)),
            "access_count": 0,
            "last_accessed": None,
            "created_at": time.time() if not is_update else self.knowledge[key].get("created_at", time.time()),
            "keywords": keywords or [],
            "aliases": aliases or []
        }
        
        # 更新分类索引
        if category not in self.categories:
            self.categories[category] = []
        if key not in self.categories[category]:
            self.categories[category].append(key)
        
        self._save_knowledge()
        return True
    
    def remove_knowledge(self, key: str) -> bool:
        """移除知识"""
        if key not in self.knowledge:
            return False
        
        info = self.knowledge.pop(key)
        category = info.get("category", "")
        if category in self.categories and key in self.categories[category]:
            self.categories[category].remove(key)
        
        self._save_knowledge()
        return True
    
    def get_knowledge(self, key: str) -> Optional[Dict[str, Any]]:
        """获取知识"""
        # 尝试直接匹配
        if key in self.knowledge:
            return self._access_knowledge(key)
        
        # 尝试别名匹配
        for k, info in self.knowledge.items():
            aliases = info.get("aliases", [])
            if key in aliases:
                return self._access_knowledge(k)
        
        return None
    
    def _access_knowledge(self, key: str) -> Dict[str, Any]:
        """访问知识（更新访问统计）"""
        info = self.knowledge[key].copy()
        self.knowledge[key]["access_count"] += 1
        self.knowledge[key]["last_accessed"] = time.time()
        # 定期保存（每次访问都保存可能太多，可以优化）
        return info
    
    def search_knowledge(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """
        搜索相关知识
        
        Args:
            query: 查询文本
            top_k: 返回结果数量
            
        Returns:
            相关知识列表
        """
        query_lower = query.lower()
        results = []
        
        # 分析查询的核心意图
        query_words = query_lower.split()
        
        for key, info in self.knowledge.items():
            score = 0.0
            key_lower = key.lower()
            
            # 标题精确匹配（但避免ELR总是优先）
            if key_lower == query_lower:
                score += 3.0
            elif key_lower in query_lower or query_lower in key_lower:
                # 如果是ELR单独匹配，降低分数
                if key_lower == "elr" and len(query_lower) <= 3:
                    score += 2.0  # 单独问ELR时给正常分
                elif key_lower == "elr":
                    score += 0.5  # 其他情况包含ELR时给低分
                else:
                    score += 2.0
            
            # 关键词匹配（更精细的匹配）
            matched_keywords = []
            for keyword in info.get("keywords", []):
                keyword_lower = keyword.lower()
                if keyword_lower in query_lower:
                    matched_keywords.append(keyword_lower)
                    score += 0.8
            
            # 关键词数量奖励
            if len(matched_keywords) >= 2:
                score += 0.5 * (len(matched_keywords) - 1)
            
            # 内容匹配（查找查询核心词）
            content_lower = info.get("content", "").lower()
            core_match_count = 0
            for word in query_words:
                if len(word) >= 2 and word in content_lower and word not in ['什么', '如何', '为什么', '如何', '怎么', '理解']:
                    core_match_count += 1
            
            if core_match_count > 0:
                score += 1.0 + 0.5 * core_match_count
            
            # 别名匹配
            for alias in info.get("aliases", []):
                if alias.lower() in query_lower:
                    score += 1.2
            
            # 重要性权重（但不要完全由重要性决定）
            importance_factor = 0.3 + 0.7 * info.get("importance", 0.5)
            score *= importance_factor
            
            # 特殊处理：如果查询包含多个关键词，优先匹配更全面的结果
            if len(matched_keywords) >= 2 and key_lower != "elr":
                score += 0.3
            
            if score > 0:
                results.append({
                    "key": key,
                    "content": info["content"],
                    "score": score,
                    "category": info.get("category", ""),
                    "importance": info.get("importance", 0.5),
                    "matched_keywords": matched_keywords
                })
        
        # 按分数排序
        results.sort(key=lambda x: x["score"], reverse=True)
        
        # 特殊调整：如果第一名是ELR且有其他匹配，检查是否需要调整
        if len(results) > 1 and results[0]["key"] == "ELR":
            # 查看第二名的匹配关键词数量
            if len(results[1].get("matched_keywords", [])) > 0:
                # 如果第二名有匹配的关键词，而第一名没有，考虑调整
                if len(results[0].get("matched_keywords", [])) < len(results[1].get("matched_keywords", [])):
                    # 如果第二名匹配的关键词更多，交换位置
                    results[0], results[1] = results[1], results[0]
        
        return results[:top_k]
    
    def get_by_category(self, category: str) -> List[Dict[str, Any]]:
        """按分类获取知识"""
        if category not in self.categories:
            return []
        
        return [
            {
                "key": k,
                "content": self.knowledge[k]["content"],
                "importance": self.knowledge[k]["importance"],
                "access_count": self.knowledge[k]["access_count"]
            }
            for k in self.categories[category]
        ]
    
    def get_stats(self) -> Dict[str, Any]:
        """获取知识库统计"""
        return {
            "total_knowledge": len(self.knowledge),
            "categories": {
                cat: len(keys) for cat, keys in self.categories.items()
            },
            "most_accessed": self._get_most_accessed(10),
            "recently_added": self._get_recently_added(10)
        }
    
    def _get_most_accessed(self, n: int) -> List[Dict[str, Any]]:
        """获取访问最多的知识"""
        sorted_knowledge = sorted(
            self.knowledge.items(),
            key=lambda x: x[1].get("access_count", 0),
            reverse=True
        )
        return [
            {"key": k, "access_count": v.get("access_count", 0)}
            for k, v in sorted_knowledge[:n]
        ]
    
    def _get_recently_added(self, n: int) -> List[Dict[str, Any]]:
        """获取最近添加的知识"""
        sorted_knowledge = sorted(
            self.knowledge.items(),
            key=lambda x: x[1].get("created_at", 0),
            reverse=True
        )
        return [
            {"key": k, "created_at": v.get("created_at", 0)}
            for k, v in sorted_knowledge[:n]
        ]
    
    def export_knowledge(self, format: str = "json") -> str:
        """导出知识库"""
        if format == "json":
            return json.dumps(self.knowledge, ensure_ascii=False, indent=2)
        elif format == "csv":
            lines = ["key,content,category,importance"]
            for key, info in self.knowledge.items():
                # 简单CSV格式（需要处理逗号）
                content = info["content"].replace(",", "，")
                lines.append(f"{key},{content},{info['category']},{info['importance']}")
            return "\n".join(lines)
        return ""
    
    def _load_knowledge(self):
        """加载知识库"""
        if os.path.exists(self.storage_path):
            try:
                with open(self.storage_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    # 合并到现有知识
                    for key, info in data.items():
                        if key not in self.knowledge:
                            self.knowledge[key] = info
                            # 更新分类
                            cat = info.get("category", KnowledgeCategory.CUSTOM.value)
                            if cat not in self.categories:
                                self.categories[cat] = []
                            if key not in self.categories[cat]:
                                self.categories[cat].append(key)
            except Exception as e:
                print(f"加载知识库失败: {e}")
    
    def _save_knowledge(self):
        """保存知识库"""
        os.makedirs(os.path.dirname(self.storage_path), exist_ok=True)
        with open(self.storage_path, 'w', encoding='utf-8') as f:
            json.dump(self.knowledge, f, ensure_ascii=False, indent=2)
