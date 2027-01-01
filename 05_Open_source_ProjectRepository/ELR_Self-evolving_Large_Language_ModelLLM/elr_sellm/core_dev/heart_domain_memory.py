"""
ELR-SELLM 心域瞬时记忆 - 价值评估系统

功能：
1. 对推理过程和结果进行价值评估
2. 存储瞬时的价值判断
3. 支持价值优先级排序
4. 为决策提供价值导向

核心维度：
- 熵值评估：信息价值密度
- 情感价值：人类情感共鸣度
- 创新价值：新颖性和原创性
- 实用价值：解决问题的实际效用
- 协同价值：碳硅协同的契合度

评估结果影响：
- 高价值结果：优先保留，用于训练左脑
- 低价值结果：标记并可能被遗忘
"""

import time
from typing import List, Dict, Any


class HeartDomainMemory:
    """
    心域瞬时记忆 - 价值评估系统
    """

    def __init__(self):
        self.value_evaluations = []  # 价值评估历史
        self.value_cache = {}  # 价值缓存（避免重复评估）
        self.ranking = []  # 价值排序
        
        # 评估权重（可配置）
        self.weights = {
            'entropy': 0.2,      # 信息熵
            'emotion': 0.2,      # 情感价值
            'innovation': 0.25,  # 创新价值
            'utility': 0.2,      # 实用价值
            'synergy': 0.15      # 协同价值
        }
        
        # 评估词典
        self._positive_words = ['好', '优秀', '出色', '成功', '创新', '协同', '和谐', '智慧', '深度', '洞察']
        self._negative_words = ['问题', '错误', '失败', '风险', '警告', '缺陷', '不足']
        self._tech_terms = ['架构', '系统', '算法', '模型', 'Token', '推理', '记忆', '协同', '智能']
        self._innovative_terms = ['新', '创新', '突破', '原创', '独特', '首次', '革命性', '颠覆性']
        self._utility_terms = ['解决', '方法', '方案', '建议', '步骤', '流程', '实现', '应用']
        self._synergy_terms = ['碳硅', '协同', '对位', '和清寂静', 'ELR', '共生', '融合']
        
        print("[心域瞬时记忆] 已初始化")

    def evaluate(self, content: str, context: str, reasoning_steps: List = None) -> Dict[str, Any]:
        """
        对内容进行价值评估
        
        Args:
            content: 要评估的内容
            context: 上下文
            reasoning_steps: 推理步骤列表
            
        Returns:
            包含各维度评分的评估结果
        """
        if reasoning_steps is None:
            reasoning_steps = []
            
        # 检查缓存
        cache_key = f"{content[:50]}_{context[:30]}"
        if cache_key in self.value_cache:
            return self.value_cache[cache_key]
        
        # 计算各维度评分
        entropy_score = self._calculate_entropy(content)
        emotion_score = self._calculate_emotion(content, context)
        innovation_score = self._calculate_innovation(content, reasoning_steps)
        utility_score = self._calculate_utility(content, context)
        synergy_score = self._calculate_synergy(content)
        
        # 综合评分
        total_score = (
            entropy_score * self.weights['entropy'] +
            emotion_score * self.weights['emotion'] +
            innovation_score * self.weights['innovation'] +
            utility_score * self.weights['utility'] +
            synergy_score * self.weights['synergy']
        )
        
        # 确定价值类别
        category = self._determine_category(total_score)
        
        evaluation = {
            'content': content[:50],
            'context': context[:30],
            'entropy': round(entropy_score, 3),
            'emotion': round(emotion_score, 3),
            'innovation': round(innovation_score, 3),
            'utility': round(utility_score, 3),
            'synergy': round(synergy_score, 3),
            'total_score': round(total_score, 3),
            'category': category,
            'timestamp': time.time(),
            'reasoning_depth': len(reasoning_steps)
        }
        
        # 保存评估
        self.value_evaluations.append(evaluation)
        
        # 更新缓存
        self.value_cache[cache_key] = evaluation
        
        # 更新排序
        self._update_ranking(evaluation)
        
        return evaluation

    def _calculate_entropy(self, content: str) -> float:
        """计算信息熵（内容复杂度和信息量）"""
        if not content:
            return 0.0
        
        # 基于字符多样性计算
        unique_chars = len(set(content))
        length = len(content)
        
        # 专业术语加分
        tech_count = sum(1 for term in self._tech_terms if term in content)
        
        entropy = (unique_chars / max(length, 1)) * 0.7 + (tech_count / len(self._tech_terms)) * 0.3
        return min(entropy, 1.0)

    def _calculate_emotion(self, content: str, context: str) -> float:
        """计算情感价值（人类情感共鸣度）"""
        positive_count = sum(1 for word in self._positive_words if word in content)
        negative_count = sum(1 for word in self._negative_words if word in content)
        
        emotion = (positive_count - negative_count) / max(len(self._positive_words), 1)
        return max(0.0, min(emotion + 0.5, 1.0))  # 归一化到0-1

    def _calculate_innovation(self, content: str, reasoning_steps: List) -> float:
        """计算创新价值（新颖性和原创性）"""
        innovative_count = sum(1 for term in self._innovative_terms if term in content)
        
        # 推理步骤越多，创新可能性越大
        depth_score = min(len(reasoning_steps) / 10, 0.5)
        
        innovation = (innovative_count / len(self._innovative_terms)) * 0.5 + depth_score
        return min(innovation, 1.0)

    def _calculate_utility(self, content: str, context: str) -> float:
        """计算实用价值（解决问题的实际效用）"""
        utility_count = sum(1 for term in self._utility_terms if term in content)
        
        # 内容长度也反映实用性
        length_score = min(len(content) / 100, 0.5)
        
        utility = (utility_count / len(self._utility_terms)) * 0.5 + length_score
        return min(utility, 1.0)

    def _calculate_synergy(self, content: str) -> float:
        """计算协同价值（碳硅协同的契合度）"""
        synergy_count = sum(1 for term in self._synergy_terms if term in content)
        
        return min(synergy_count / len(self._synergy_terms), 1.0)

    def _determine_category(self, score: float) -> str:
        """根据综合评分确定价值类别"""
        if score >= 0.8:
            return "high_value"      # 高价值
        elif score >= 0.6:
            return "medium_high"    # 中高价值
        elif score >= 0.4:
            return "medium"         # 中等价值
        elif score >= 0.2:
            return "medium_low"     # 中低价值
        else:
            return "low_value"      # 低价值

    def _update_ranking(self, evaluation: Dict):
        """更新价值排序"""
        self.ranking.append(evaluation)
        self.ranking.sort(key=lambda x: x['total_score'], reverse=True)
        
        # 只保留前20个最高价值的评估
        if len(self.ranking) > 20:
            self.ranking = self.ranking[:20]

    def get_high_value_results(self, threshold=0.7) -> List[Dict]:
        """获取高价值评估结果（用于训练左脑）"""
        return [e for e in self.value_evaluations if e['total_score'] >= threshold]

    def get_top_ranked(self, top_n=5) -> List[Dict]:
        """获取价值排名前列的评估"""
        return self.ranking[:top_n]

    def get_value_summary(self) -> Dict[str, Any]:
        """获取价值评估摘要"""
        if not self.value_evaluations:
            return {
                'total_evaluations': 0,
                'avg_score': 0.0,
                'high_value_count': 0,
                'top_ranked': []
            }
        
        avg_score = sum(e['total_score'] for e in self.value_evaluations) / len(self.value_evaluations)
        high_value_count = sum(1 for e in self.value_evaluations if e['total_score'] >= 0.7)
        
        return {
            'total_evaluations': len(self.value_evaluations),
            'avg_score': round(avg_score, 3),
            'high_value_count': high_value_count,
            'top_ranked': self.get_top_ranked(3)
        }

    def set_weights(self, weights: Dict[str, float]):
        """设置评估权重"""
        for key, value in weights.items():
            if key in self.weights:
                self.weights[key] = max(0.0, min(1.0, value))
        # 归一化权重
        total = sum(self.weights.values())
        if total > 0:
            for key in self.weights:
                self.weights[key] /= total
        print(f"[心域瞬时记忆] 评估权重已更新: {self.weights}")

    def clear_memory(self):
        """清空所有记忆"""
        self.value_evaluations = []
        self.value_cache = {}
        self.ranking = []
        print("[心域瞬时记忆] 已清空")


HeartDomainTemporalMemory = HeartDomainMemory


_heart_domain_memory_instance = None


def get_heart_domain_memory() -> HeartDomainMemory:
    """
    获取心域瞬时记忆的全局实例
    
    Returns:
        HeartDomainMemory实例
    """
    global _heart_domain_memory_instance
    if _heart_domain_memory_instance is None:
        _heart_domain_memory_instance = HeartDomainMemory()
    return _heart_domain_memory_instance