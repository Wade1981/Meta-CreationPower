"""
ELR-SELLM 神经元动态记忆 - 灵感涌现系统

功能：
1. 捕捉深度思考过程中的突发灵感和创新想法
2. 存储神经元层面的动态激活模式
3. 支持灵感的触发、关联和复现
4. 在推理过程中随机触发灵感，产生创新思路

核心机制：
- 灵感池：存储所有捕捉到的灵感
- 激活阈值：当思考深度达到一定程度时触发灵感
- 关联网络：灵感之间的语义关联
- 涌现机制：随机激活产生新的组合
"""

import time
import random
from typing import List, Dict, Any, Optional


class NeuronalDynamicMemory:
    """
    神经元动态记忆 - 灵感涌现系统
    """

    def __init__(self, max_inspirations=50):
        self.max_inspirations = max_inspirations
        self.inspiration_pool = []  # 灵感池
        self.inspiration_links = {}  # 灵感关联网络
        self.activation_history = []  # 激活历史
        self.inspiration_id_counter = 0
        
        # 灵感触发参数
        self.activation_threshold = 0.7  # 激活阈值
        self.emergence_probability = 0.3  # 涌现概率
        
        print("[神经元动态记忆] 已初始化")

    def capture_inspiration(self, thought: str, context: str, confidence: float = 0.5):
        """
        捕捉灵感
        
        Args:
            thought: 灵感内容
            context: 产生灵感的上下文
            confidence: 灵感置信度
        
        Returns:
            灵感条目
        """
        inspiration = {
            'id': f"INS-{self.inspiration_id_counter}",
            'thought': thought,
            'context': context,
            'confidence': confidence,
            'timestamp': time.time(),
            'activated': False,
            'activation_count': 0
        }
        
        self.inspiration_pool.append(inspiration)
        self.inspiration_id_counter += 1
        
        # 限制灵感池大小
        if len(self.inspiration_pool) > self.max_inspirations:
            self.inspiration_pool = self.inspiration_pool[-self.max_inspirations:]
        
        # 建立关联
        self._link_inspiration(inspiration)
        
        return inspiration

    def _link_inspiration(self, inspiration):
        """建立灵感之间的关联"""
        thought_tokens = inspiration['thought'][:30]
        
        for existing in self.inspiration_pool[:-1]:
            if thought_tokens in existing['thought'] or existing['thought'][:30] in inspiration['thought']:
                if inspiration['id'] not in self.inspiration_links:
                    self.inspiration_links[inspiration['id']] = []
                if existing['id'] not in self.inspiration_links[inspiration['id']]:
                    self.inspiration_links[inspiration['id']].append(existing['id'])

    def trigger_emergence(self, current_context: str, force=False) -> Optional[Dict]:
        """
        触发灵感涌现
        
        Args:
            current_context: 当前思考上下文
            force: 是否强制触发
            
        Returns:
            涌现的灵感（可能是组合灵感）
        """
        # 检查是否达到激活条件
        if not force and random.random() > self.emergence_probability:
            return None
        
        if not self.inspiration_pool:
            return None
        
        # 随机选择一个或多个灵感进行组合
        pool_size = len(self.inspiration_pool)
        num_to_combine = min(random.randint(1, 3), pool_size)
        
        selected_inspirations = random.sample(self.inspiration_pool, num_to_combine)
        
        # 组合灵感
        combined_thought = " + ".join([ins['thought'][:20] for ins in selected_inspirations])
        combined_confidence = sum(ins['confidence'] for ins in selected_inspirations) / num_to_combine
        
        emergence = {
            'type': 'emergence',
            'thought': f"[灵感涌现] {combined_thought} -> {current_context[:30]}",
            'confidence': combined_confidence,
            'sources': [ins['id'] for ins in selected_inspirations],
            'timestamp': time.time()
        }
        
        # 更新激活历史
        self.activation_history.append(emergence)
        
        return emergence

    def get_inspiration_by_context(self, context: str, top_k=3) -> List[Dict]:
        """根据上下文检索相关灵感"""
        results = []
        
        for insp in self.inspiration_pool:
            if context in insp['context'] or insp['context'] in context:
                results.append(insp)
        
        results.sort(key=lambda x: x['confidence'], reverse=True)
        return results[:top_k]

    def get_inspiration_summary(self) -> Dict[str, Any]:
        """获取灵感记忆摘要"""
        return {
            'total_inspirations': len(self.inspiration_pool),
            'total_links': sum(len(links) for links in self.inspiration_links.values()),
            'total_activations': len(self.activation_history),
            'recent_inspirations': self.inspiration_pool[-3:] if self.inspiration_pool else []
        }

    def clear_memory(self):
        """清空所有记忆"""
        self.inspiration_pool = []
        self.inspiration_links = {}
        self.activation_history = []
        self.inspiration_id_counter = 0
        print("[神经元动态记忆] 已清空")

    def set_emergence_probability(self, probability: float):
        """设置灵感涌现概率"""
        self.emergence_probability = max(0.0, min(1.0, probability))
        print(f"[神经元动态记忆] 涌现概率已设置为: {self.emergence_probability}")


_neural_memory_instance = None


def get_neural_memory() -> NeuronalDynamicMemory:
    """
    获取神经元动态记忆的全局实例
    
    Returns:
        NeuronalDynamicMemory实例
    """
    global _neural_memory_instance
    if _neural_memory_instance is None:
        _neural_memory_instance = NeuronalDynamicMemory()
    return _neural_memory_instance