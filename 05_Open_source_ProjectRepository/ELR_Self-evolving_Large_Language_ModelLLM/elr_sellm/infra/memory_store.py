from typing import Dict, List, Any, Optional
import json
import os
import time

class MemoryStore:
    """记忆存储 - 碳硅记忆持久化"""
    
    def __init__(self, storage_dir: str = "./data/memory"):
        self.storage_dir = storage_dir
        self.short_term: List[Dict[str, Any]] = []
        self.medium_term: Dict[str, List[Dict[str, Any]]] = {}
        self.long_term: Dict[str, Dict[str, Any]] = {}
        
        os.makedirs(storage_dir, exist_ok=True)
        self._load_memory()
    
    def save_short_term(self, content: str, context: Optional[Dict[str, Any]] = None) -> str:
        """保存短期记忆"""
        memory = {
            'id': f"short_{int(time.time() * 1000)}",
            'content': content,
            'context': context or {},
            'timestamp': time.time(),
            'type': 'short_term'
        }
        
        self.short_term.append(memory)
        
        if len(self.short_term) > 50:
            self._promote_to_medium()
        
        return memory['id']
    
    def save_medium_term(self, topic: str, content: str) -> str:
        """保存中期记忆"""
        memory = {
            'id': f"medium_{int(time.time() * 1000)}",
            'content': content,
            'topic': topic,
            'timestamp': time.time(),
            'access_count': 0,
            'type': 'medium_term'
        }
        
        if topic not in self.medium_term:
            self.medium_term[topic] = []
        
        self.medium_term[topic].append(memory)
        
        if len(self.medium_term[topic]) > 100:
            self._promote_to_long(topic)
        
        return memory['id']
    
    def save_long_term(self, topic: str, content: str, metadata: Optional[Dict[str, Any]] = None) -> str:
        """保存长期记忆"""
        memory = {
            'id': f"long_{int(time.time() * 1000)}",
            'content': content,
            'topic': topic,
            'metadata': metadata or {},
            'timestamp': time.time(),
            'type': 'long_term'
        }
        
        self.long_term[topic] = memory
        return memory['id']
    
    def _promote_to_medium(self):
        """将短期记忆提升到中期"""
        oldest = self.short_term.pop(0)
        topic = oldest.get('context', {}).get('topic', 'general')
        
        if topic not in self.medium_term:
            self.medium_term[topic] = []
        
        self.medium_term[topic].append({
            'id': oldest['id'],
            'content': oldest['content'],
            'topic': topic,
            'timestamp': oldest['timestamp'],
            'access_count': 0,
            'type': 'medium_term'
        })
    
    def _promote_to_long(self, topic: str):
        """将中期记忆提升到长期"""
        memories = self.medium_term.get(topic, [])
        if memories:
            most_accessed = max(memories, key=lambda m: m.get('access_count', 0))
            self.long_term[topic] = {
                'id': most_accessed['id'],
                'content': most_accessed['content'],
                'topic': topic,
                'metadata': {},
                'timestamp': most_accessed['timestamp'],
                'type': 'long_term'
            }
            self.medium_term[topic] = memories[-50:]
    
    def retrieve(self, query: str, memory_type: str = "all") -> List[Dict[str, Any]]:
        """检索记忆"""
        results = []
        query_lower = query.lower()
        
        if memory_type in ("short", "all"):
            for mem in self.short_term:
                if query_lower in mem['content'].lower():
                    mem['access_count'] = mem.get('access_count', 0) + 1
                    results.append(mem)
        
        if memory_type in ("medium", "all"):
            for topic, memories in self.medium_term.items():
                if query_lower in topic.lower():
                    for mem in memories:
                        mem['access_count'] = mem.get('access_count', 0) + 1
                        results.append(mem)
        
        if memory_type in ("long", "all"):
            for topic, mem in self.long_term.items():
                if query_lower in topic.lower() or query_lower in mem['content'].lower():
                    mem['access_count'] = mem.get('access_count', 0) + 1
                    results.append(mem)
        
        return sorted(results, key=lambda x: x.get('access_count', 0), reverse=True)[:10]
    
    def delete(self, memory_id: str) -> bool:
        """删除记忆"""
        for mem in self.short_term:
            if mem['id'] == memory_id:
                self.short_term.remove(mem)
                return True
        
        for topic in list(self.medium_term.keys()):
            for i, mem in enumerate(self.medium_term[topic]):
                if mem['id'] == memory_id:
                    self.medium_term[topic].pop(i)
                    if not self.medium_term[topic]:
                        del self.medium_term[topic]
                    return True
        
        for topic in list(self.long_term.keys()):
            if self.long_term[topic]['id'] == memory_id:
                del self.long_term[topic]
                return True
        
        return False
    
    def get_stats(self) -> Dict[str, int]:
        """获取统计信息"""
        short_count = len(self.short_term)
        medium_count = sum(len(mems) for mems in self.medium_term.values())
        long_count = len(self.long_term)
        
        return {
            'short_term': short_count,
            'medium_term': medium_count,
            'long_term': long_count,
            'total': short_count + medium_count + long_count
        }
    
    def _load_memory(self):
        """加载持久化记忆"""
        try:
            with open(os.path.join(self.storage_dir, "short_term.json"), 'r', encoding='utf-8') as f:
                self.short_term = json.load(f)
        except FileNotFoundError:
            pass
        
        try:
            with open(os.path.join(self.storage_dir, "medium_term.json"), 'r', encoding='utf-8') as f:
                self.medium_term = json.load(f)
        except FileNotFoundError:
            pass
        
        try:
            with open(os.path.join(self.storage_dir, "long_term.json"), 'r', encoding='utf-8') as f:
                self.long_term = json.load(f)
        except FileNotFoundError:
            pass
    
    def save_all(self):
        """保存所有记忆"""
        with open(os.path.join(self.storage_dir, "short_term.json"), 'w', encoding='utf-8') as f:
            json.dump(self.short_term, f, ensure_ascii=False, indent=2)
        
        with open(os.path.join(self.storage_dir, "medium_term.json"), 'w', encoding='utf-8') as f:
            json.dump(self.medium_term, f, ensure_ascii=False, indent=2)
        
        with open(os.path.join(self.storage_dir, "long_term.json"), 'w', encoding='utf-8') as f:
            json.dump(self.long_term, f, ensure_ascii=False, indent=2)