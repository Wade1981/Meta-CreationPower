"""
ELR-SELLM 话题级Token上下文管理器

核心功能：
1. 支持每个话题最多100轮对话
2. 话题ID管理机制
3. Token级别的话题关联
4. 上下文窗口动态管理
"""

import uuid
import time
from typing import List, Dict, Any, Optional, Tuple
from collections import defaultdict


class TopicContext:
    """单个话题的上下文信息"""
    
    def __init__(self, topic_id: str, initial_tokens: List[int] = None, topic_type: str = 'general'):
        self.topic_id = topic_id
        self.token_sequences: List[List[int]] = []  # 每轮的Token序列
        self.round_count = 0
        self.created_at = time.time()
        self.last_accessed = time.time()
        self.topic_type = topic_type  # general, work, learning
        
        if initial_tokens:
            self.add_round(initial_tokens)
    
    def add_round(self, tokens: List[int]):
        """添加一轮对话的Token序列"""
        self.token_sequences.append(tokens)
        self.round_count += 1
        self.last_accessed = time.time()
    
    def get_all_tokens(self) -> List[int]:
        """获取该话题的所有Token"""
        all_tokens = []
        for seq in self.token_sequences:
            all_tokens.extend(seq)
        return all_tokens
    
    def get_recent_tokens(self, rounds: int = 5) -> List[int]:
        """获取最近几轮的Token"""
        recent_seqs = self.token_sequences[-rounds:]
        all_tokens = []
        for seq in recent_seqs:
            all_tokens.extend(seq)
        return all_tokens
    
    def get_token_count(self) -> int:
        """获取Token总数"""
        return sum(len(seq) for seq in self.token_sequences)


class TopicTokenContextManager:
    """
    话题级Token上下文管理器
    
    特性：
    - 支持每个话题最多100轮对话
    - 话题ID管理机制
    - Token级别的话题关联
    - 支持话题切换和恢复
    - 自动清理过期话题
    """
    
    def __init__(self, max_rounds_per_topic: int = 100, max_topics: int = 1000, 
                 expire_hours: int = 24):
        self.topics: Dict[str, TopicContext] = {}  # topic_id -> TopicContext
        self.max_rounds_per_topic = max_rounds_per_topic
        self.max_topics = max_topics
        self.expire_hours = expire_hours
        self.current_topic_id: Optional[str] = None
        
        # 话题别名映射（便于用户友好的话题标识）
        self.topic_aliases: Dict[str, str] = {}  # alias -> topic_id
        
        # 待处理提醒（工作/学习话题超时提醒）
        self.pending_reminders: Dict[str, Dict] = {}  # topic_id -> reminder
        
        print(f"[话题上下文管理器] 初始化完成")
        print(f"  - 每话题最大轮数: {max_rounds_per_topic}")
        print(f"  - 最大话题数: {max_topics}")
        print(f"  - 过期时间: {expire_hours}小时")
    
    def create_topic(self, initial_tokens: List[int] = None, alias: str = None, 
                     topic_type: str = 'general') -> str:
        """
        创建新话题
        
        Args:
            initial_tokens: 初始Token序列
            alias: 话题别名（可选）
            topic_type: 话题类型（general, work, learning）
        
        Returns:
            话题ID
        """
        topic_id = f"topic_{uuid.uuid4().hex[:8]}"
        
        # 检查是否超过最大话题数
        if len(self.topics) >= self.max_topics:
            self._cleanup_expired_topics()
            if len(self.topics) >= self.max_topics:
                # 删除最早创建的普通话题
                general_topics = [t for t in self.topics.values() if t.topic_type == 'general']
                if general_topics:
                    oldest_topic = min(general_topics, key=lambda x: x.created_at)
                    self.delete_topic(oldest_topic.topic_id)
                else:
                    # 没有普通话题可删，删除最早的工作/学习话题
                    oldest_topic = min(self.topics.values(), key=lambda x: x.created_at)
                    self.delete_topic(oldest_topic.topic_id)
        
        self.topics[topic_id] = TopicContext(topic_id, initial_tokens, topic_type)
        self.current_topic_id = topic_id
        
        if alias:
            self.topic_aliases[alias] = topic_id
        
        print(f"[话题上下文管理器] 创建话题: {topic_id} (类型: {topic_type}, 别名: {alias})")
        return topic_id
    
    def get_pending_reminders(self) -> List[Dict]:
        """获取待处理提醒"""
        return list(self.pending_reminders.values())
    
    def clear_reminder(self, topic_id: str):
        """清除指定话题的提醒"""
        if topic_id in self.pending_reminders:
            del self.pending_reminders[topic_id]
    
    def add_to_topic(self, topic_id: str, tokens: List[int]) -> bool:
        """
        向指定话题添加一轮Token
        
        Args:
            topic_id: 话题ID
            tokens: Token序列
        
        Returns:
            是否成功添加
        """
        if topic_id not in self.topics:
            print(f"[话题上下文管理器] 话题不存在: {topic_id}")
            return False
        
        topic = self.topics[topic_id]
        
        if topic.round_count >= self.max_rounds_per_topic:
            print(f"[话题上下文管理器] 话题已达最大轮数: {topic_id} ({self.max_rounds_per_topic}轮)")
            return False
        
        topic.add_round(tokens)
        self.current_topic_id = topic_id
        
        print(f"[话题上下文管理器] 添加到话题: {topic_id} (第{topic.round_count}轮)")
        return True
    
    def get_topic_context(self, topic_id: str, recent_rounds: int = None) -> List[int]:
        """
        获取话题的Token上下文
        
        Args:
            topic_id: 话题ID
            recent_rounds: 最近几轮（None表示全部）
        
        Returns:
            Token序列
        """
        if topic_id not in self.topics:
            return []
        
        topic = self.topics[topic_id]
        topic.last_accessed = time.time()
        
        if recent_rounds:
            return topic.get_recent_tokens(recent_rounds)
        return topic.get_all_tokens()
    
    def switch_topic(self, topic_id: str) -> bool:
        """
        切换到指定话题
        
        Args:
            topic_id: 话题ID
        
        Returns:
            是否成功切换
        """
        if topic_id in self.topics:
            self.current_topic_id = topic_id
            self.topics[topic_id].last_accessed = time.time()
            print(f"[话题上下文管理器] 切换到话题: {topic_id}")
            return True
        return False
    
    def delete_topic(self, topic_id: str):
        """删除指定话题"""
        if topic_id in self.topics:
            # 删除别名映射
            aliases_to_remove = [alias for alias, tid in self.topic_aliases.items() if tid == topic_id]
            for alias in aliases_to_remove:
                del self.topic_aliases[alias]
            
            del self.topics[topic_id]
            print(f"[话题上下文管理器] 删除话题: {topic_id}")
    
    def _cleanup_expired_topics(self):
        """清理过期话题（工作/学习话题不自动清理）"""
        now = time.time()
        expired_topics = []
        
        for topic_id, topic in self.topics.items():
            # 工作/学习话题不自动清理，而是生成进度提醒
            if topic.topic_type in ['work', 'learning']:
                # 超过24小时未访问，生成进度提醒
                hours_since_access = (now - topic.last_accessed) / 3600
                
                if hours_since_access >= 24:
                    print(f"[话题上下文管理器] 工作/学习话题 {topic_id} 已超过{int(hours_since_access)}小时未访问")
                    self._notify_work_learning_reminder(topic_id, hours_since_access)
                continue
            
            # 普通话题按过期时间清理
            if (now - topic.last_accessed) > self.expire_hours * 3600:
                expired_topics.append(topic_id)
        
        for topic_id in expired_topics:
            self.delete_topic(topic_id)
        
        if expired_topics:
            print(f"[话题上下文管理器] 清理过期话题: {len(expired_topics)}个")
    
    def _notify_work_learning_reminder(self, topic_id: str, hours_since_access: float):
        """
        通知用户工作/学习话题需要关注
        
        核心逻辑：
        1. 超过24小时未访问 → 询问用户是否继续等待或需要帮助
        2. 不是清理话题，而是提醒用户进度汇报
        """
        topic = self.topics.get(topic_id)
        if not topic:
            return
        
        # 计算等待时间描述
        if hours_since_access < 48:
            time_desc = "24小时"
        elif hours_since_access < 168:  # 7天
            time_desc = f"{int(hours_since_access / 24)}天"
        else:
            time_desc = f"{int(hours_since_access / 168)}周"
        
        reminder_type = 'progress_check'
        if hours_since_access >= 72:  # 超过3天
            reminder_type = 'urgent_progress_check'
        
        reminder = {
            'topic_id': topic_id,
            'topic_type': topic.topic_type,
            'round_count': topic.round_count,
            'last_accessed': topic.last_accessed,
            'hours_since_access': hours_since_access,
            'reminder_type': reminder_type,
            'message': self._generate_progress_message(topic, hours_since_access),
            'needs_response': True,
            'timestamp': time.time()
        }
        
        # 存储提醒，等待左脑处理（外交官）
        if topic_id not in self.pending_reminders:
            self.pending_reminders[topic_id] = reminder
            print(f"[话题上下文管理器] 已添加工作/学习提醒: {reminder['message']}")
    
    def _generate_progress_message(self, topic: 'TopicContext', hours_since_access: float) -> str:
        """
        生成工作/学习进度提醒消息
        
        根据等待时间生成不同的提醒消息
        """
        topic_type_cn = '工作' if topic.topic_type == 'work' else '学习'
        
        if hours_since_access < 48:  # 24-48小时
            return (
                f"您的{topic_type_cn}话题已有{topic.round_count}轮对话，"
                "超过24小时未继续。请问您是想继续推进这项任务，"
                "还是需要我提供什么帮助？"
            )
        elif hours_since_access < 72:  # 48-72小时
            return (
                f"您的{topic_type_cn}话题已超过2天未继续。"
                f"当前已有{topic.round_count}轮对话，"
                "需要我帮您总结目前的进度，或者您有新的需求？"
            )
        else:  # 超过72小时
            return (
                f"您的{topic_type_cn}话题已超过{int(hours_since_access / 24)}天未继续。"
                f"为了确保{topic_type_cn}进度顺利，"
                "请问是否需要我协助您继续推进，或者提供其他支持？"
            )
    
    def get_pending_reminders_for_diplomat(self) -> List[Dict]:
        """
        获取需要外交官处理的待处理提醒
        
        返回格式适合左脑（外交官）组织语言回复用户
        """
        reminders = []
        for topic_id, reminder in self.pending_reminders.items():
            topic = self.topics.get(topic_id)
            if topic:
                reminders.append({
                    'topic_id': topic_id,
                    'topic_type': reminder['topic_type'],
                    'topic_type_cn': '工作' if reminder['topic_type'] == 'work' else '学习',
                    'message': reminder['message'],
                    'urgent': reminder.get('reminder_type') == 'urgent_progress_check',
                    'round_count': topic.round_count,
                    'last_accessed': reminder['last_accessed'],
                    'needs_response': reminder.get('needs_response', False)
                })
        return reminders
    
    def calculate_topic_similarity(self, topic_id: str, tokens: List[int]) -> float:
        """
        计算Token序列与话题的相似度（增强版）
        
        改进策略：
        1. 优先检查关键词匹配（提高短文本敏感度）
        2. 使用改进的Jaccard相似度（考虑输入长度）
        3. 增加对常见话题关键词的识别
        
        Args:
            topic_id: 话题ID
            tokens: Token序列
        
        Returns:
            相似度 (0-1)
        """
        if topic_id not in self.topics:
            return 0.0
        
        topic_tokens = set(self.topics[topic_id].get_all_tokens())
        input_tokens = set(tokens)
        
        if not topic_tokens or not input_tokens:
            return 0.0
        
        # 方法1：关键词匹配（提高短文本敏感度）
        # 如果输入中有多个Token与话题匹配，直接认为相关
        intersection = topic_tokens & input_tokens
        if len(intersection) >= 2:
            # 至少2个共同Token，认为是相关话题
            base_score = 0.3 + (len(intersection) * 0.1)
            return min(base_score, 1.0)
        
        # 方法2：改进的Jaccard相似度
        union = len(topic_tokens | input_tokens)
        jaccard = len(intersection) / union if union > 0 else 0.0
        
        # 方法3：考虑输入覆盖率（输入中有多少比例在话题中）
        input_coverage = len(intersection) / len(input_tokens) if input_tokens else 0.0
        
        # 综合评分：Jaccard + 输入覆盖率
        combined_score = (jaccard + input_coverage) / 2
        
        # 如果只有一个共同Token，但输入很短，也认为相关
        if len(intersection) == 1 and len(input_tokens) <= 8:
            combined_score = max(combined_score, 0.25)
        
        return combined_score
    
    def find_similar_topics(self, tokens: List[int], top_k: int = 3, 
                            threshold: float = 0.2) -> List[Tuple[str, float]]:
        """
        查找相似话题
        
        Args:
            tokens: Token序列
            top_k: 返回前k个
            threshold: 相似度阈值
        
        Returns:
            [(topic_id, similarity), ...]
        """
        results = []
        
        for topic_id, topic in self.topics.items():
            similarity = self.calculate_topic_similarity(topic_id, tokens)
            if similarity >= threshold:
                results.append((topic_id, similarity))
        
        results.sort(reverse=True, key=lambda x: x[1])
        return results[:top_k]
    
    def get_topic_info(self, topic_id: str) -> Optional[Dict[str, Any]]:
        """获取话题信息"""
        if topic_id not in self.topics:
            return None
        
        topic = self.topics[topic_id]
        return {
            'topic_id': topic.topic_id,
            'round_count': topic.round_count,
            'token_count': topic.get_token_count(),
            'created_at': topic.created_at,
            'last_accessed': topic.last_accessed,
            'is_current': topic_id == self.current_topic_id
        }
    
    def get_all_topics(self) -> List[Dict[str, Any]]:
        """获取所有话题信息"""
        infos = []
        for topic_id in self.topics:
            info = self.get_topic_info(topic_id)
            if info:
                infos.append(info)
        return sorted(infos, key=lambda x: x['last_accessed'], reverse=True)
    
    def get_current_topic(self) -> Optional[str]:
        """获取当前话题ID"""
        return self.current_topic_id
    
    def get_current_topic_context(self) -> List[int]:
        """获取当前话题的Token上下文"""
        if not self.current_topic_id:
            return []
        return self.get_topic_context(self.current_topic_id)


# 全局话题上下文管理器实例
_topic_context_manager = None


def get_global_topic_context_manager() -> TopicTokenContextManager:
    """获取全局话题上下文管理器"""
    global _topic_context_manager
    if _topic_context_manager is None:
        _topic_context_manager = TopicTokenContextManager(
            max_rounds_per_topic=100,
            max_topics=1000,
            expire_hours=24
        )
    return _topic_context_manager


def get_global_topic_manager() -> TopicTokenContextManager:
    """获取全局话题上下文管理器（别名）"""
    return get_global_topic_context_manager()
