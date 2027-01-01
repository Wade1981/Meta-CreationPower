from typing import Dict, List, Any, Optional
import json
import time
import os

class MemoryChainSystem:
    """记忆链系统 - 持续的关系记忆"""
    
    def __init__(self, storage_path: str = "./memory"):
        self.storage_path = storage_path
        self.short_term_memory: List[Dict[str, Any]] = []
        self.medium_term_memory: Dict[str, List[Dict[str, Any]]] = {}
        self.long_term_memory: Dict[str, Dict[str, Any]] = {}
        self.max_short_term = 50
        self.max_medium_term = 1000
        
        os.makedirs(storage_path, exist_ok=True)
        self._load_memory()
    
    def encode_memory(self, content: str, memory_type: str = "short") -> str:
        """编码记忆内容"""
        memory_id = f"mem_{int(time.time() * 1000)}"
        memory = {
            'id': memory_id,
            'content': content,
            'timestamp': time.time(),
            'type': memory_type,
            'access_count': 0,
            'importance': 0.5
        }
        
        if memory_type == "short":
            self.short_term_memory.append(memory)
            if len(self.short_term_memory) > self.max_short_term:
                self._consolidate_short_to_medium()
        elif memory_type == "medium":
            topic = self._extract_topic(content)
            if topic not in self.medium_term_memory:
                self.medium_term_memory[topic] = []
            self.medium_term_memory[topic].append(memory)
            if len(self.medium_term_memory[topic]) > self.max_medium_term:
                self._consolidate_medium_to_long(topic)
        elif memory_type == "long":
            topic = self._extract_topic(content)
            self.long_term_memory[topic] = memory
        
        return memory_id
    
    def _extract_topic(self, content: str) -> str:
        """从内容中提取主题"""
        keywords = ['关于', '讨论', '问题', '想法', '建议', '计划']
        for keyword in keywords:
            if keyword in content:
                idx = content.index(keyword)
                topic = content[idx+len(keyword):].strip()[:20]
                return topic if topic else "general"
        return "general"
    
    def _consolidate_short_to_medium(self):
        """将短期记忆转移到中期记忆"""
        while len(self.short_term_memory) > self.max_short_term:
            oldest = self.short_term_memory.pop(0)
            topic = self._extract_topic(oldest['content'])
            if topic not in self.medium_term_memory:
                self.medium_term_memory[topic] = []
            self.medium_term_memory[topic].append(oldest)
    
    def _consolidate_medium_to_long(self, topic: str):
        """将中期记忆转移到长期记忆"""
        if topic in self.medium_term_memory:
            memories = self.medium_term_memory[topic]
            if len(memories) > self.max_medium_term:
                most_important = max(memories, key=lambda m: m['importance'])
                self.long_term_memory[topic] = most_important
                self.medium_term_memory[topic] = memories[-self.max_medium_term//2:]
    
    def recall(self, topic: str, memory_type: str = "all") -> List[Dict[str, Any]]:
        """从记忆链中检索相关记忆"""
        results = []
        
        if memory_type in ("short", "all"):
            for mem in self.short_term_memory:
                if topic.lower() in mem['content'].lower():
                    mem['access_count'] += 1
                    results.append(mem)
        
        if memory_type in ("medium", "all"):
            for t, memories in self.medium_term_memory.items():
                if topic.lower() in t.lower():
                    for mem in memories:
                        if topic.lower() in mem['content'].lower():
                            mem['access_count'] += 1
                            results.append(mem)
        
        if memory_type in ("long", "all"):
            for t, mem in self.long_term_memory.items():
                if topic.lower() in t.lower() or topic.lower() in mem['content'].lower():
                    mem['access_count'] += 1
                    results.append(mem)
        
        results.sort(key=lambda x: (-x['importance'], -x['access_count'], -x['timestamp']))
        return results[:10]
    
    def consolidate(self):
        """记忆巩固 - 将短期记忆转移到长期记忆"""
        self._consolidate_short_to_medium()
        for topic in list(self.medium_term_memory.keys()):
            self._consolidate_medium_to_long(topic)
    
    def prune(self, threshold: float = 0.1):
        """记忆修剪 - 移除低活跃度记忆"""
        self.short_term_memory = [
            m for m in self.short_term_memory 
            if m['access_count'] > 0 or m['importance'] > threshold
        ]
        
        for topic in list(self.medium_term_memory.keys()):
            self.medium_term_memory[topic] = [
                m for m in self.medium_term_memory[topic]
                if m['access_count'] > 0 or m['importance'] > threshold
            ]
            if not self.medium_term_memory[topic]:
                del self.medium_term_memory[topic]
    
    def update_importance(self, memory_id: str, importance: float):
        """更新记忆重要性"""
        for mem in self.short_term_memory:
            if mem['id'] == memory_id:
                mem['importance'] = importance
                return
        
        for memories in self.medium_term_memory.values():
            for mem in memories:
                if mem['id'] == memory_id:
                    mem['importance'] = importance
                    return
        
        for mem in self.long_term_memory.values():
            if mem['id'] == memory_id:
                mem['importance'] = importance
                return
    
    def _load_memory(self):
        """加载持久化记忆"""
        try:
            with open(os.path.join(self.storage_path, "long_term.json"), 'r', encoding='utf-8') as f:
                self.long_term_memory = json.load(f)
        except FileNotFoundError:
            pass
        
        try:
            with open(os.path.join(self.storage_path, "medium_term.json"), 'r', encoding='utf-8') as f:
                self.medium_term_memory = json.load(f)
        except FileNotFoundError:
            pass
    
    def save_memory(self):
        """保存持久化记忆"""
        with open(os.path.join(self.storage_path, "long_term.json"), 'w', encoding='utf-8') as f:
            json.dump(self.long_term_memory, f, ensure_ascii=False, indent=2)
        
        with open(os.path.join(self.storage_path, "medium_term.json"), 'w', encoding='utf-8') as f:
            json.dump(self.medium_term_memory, f, ensure_ascii=False, indent=2)
    
    def get_memory_stats(self) -> Dict[str, int]:
        """获取记忆统计信息"""
        short_count = len(self.short_term_memory)
        medium_count = sum(len(memories) for memories in self.medium_term_memory.values())
        long_count = len(self.long_term_memory)
        
        return {
            'short_term': short_count,
            'medium_term': medium_count,
            'long_term': long_count,
            'total': short_count + medium_count + long_count
        }