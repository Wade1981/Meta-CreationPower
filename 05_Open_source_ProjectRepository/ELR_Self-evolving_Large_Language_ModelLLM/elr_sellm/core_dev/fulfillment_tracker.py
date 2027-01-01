"""
ELR-SELLM 兑现反馈追踪器（FulfillmentTracker）
集成语义强化学习空间的奖励追踪组件

职责：
1. 记录每次推理的成功/失败
2. 计算RL奖励信号
3. 更新语义置信度（成功+0.1，失败-0.05）
4. 驱动Q-learning经验存储与学习
5. 提供统计信息供断奶监视器消费

与语义强化学习空间的集成：
- RewardFunction → 计算奖励
- SemanticQLearningAgent → 存储经验、触发学习
- SemanticEnvironment → 更新置信度
"""

import time
import uuid
from collections import deque, defaultdict
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional

from .semantic_rl_space import (
    RewardFunction, SemanticQLearningAgent, SemanticEnvironment,
    SemanticAction, SemanticState, Experience
)


@dataclass
class FulfillmentRecord:
    """单次兑现记录"""
    record_id: str
    source: str               # "internal" / "external" / "merged"
    utterance: str            # 用户原始输入
    success: bool             # 是否成功兑现
    timestamp: float
    error_info: str = None    # 失败原因
    derived_facts: list = None  # 推导出的事实
    confidence_delta: float = 0.0  # 本次置信度变化量
    reward: float = 0.0       # RL奖励值
    action: str = ""           # 执行的RL动作
    words_affected: list = None  # 受影响的词列表


class FulfillmentTracker:
    """
    兑现反馈追踪器
    
    作为语义强化学习空间的奖励追踪组件，负责：
    - 将交互结果转化为RL奖励信号
    - 驱动Q-learning智能体的经验存储与学习
    - 维护语义置信度的动态调整
    - 提供覆盖率/成功率等统计指标
    """
    
    # 置信度调整常量
    SUCCESS_DELTA = 0.1     # 成功兑现：置信度+0.1
    FAILURE_DELTA = -0.05   # 兑现失败：置信度-0.05
    SILENCE_DELTA = -0.02    # 用户沉默：置信度轻微下降
    MAX_RECORDS = 10000      # 记录上限
    
    def __init__(self, agent: SemanticQLearningAgent = None,
                 environment: SemanticEnvironment = None):
        """
        Args:
            agent: Q-learning智能体（如果为None则内部创建）
            environment: 语义环境（如果为None则内部创建）
        """
        self.reward_fn = RewardFunction()
        self.agent = agent or SemanticQLearningAgent()
        self.env = environment or SemanticEnvironment(self.reward_fn)
        
        # 兑现记录
        self.records: deque = deque(maxlen=self.MAX_RECORDS)
        
        # 词级置信度缓存（与环境同步）
        self.word_confidence: Dict[str, float] = {}
        self._sync_word_confidence()
        
        # 统计计数器
        self.total_success = 0
        self.total_failure = 0
        self.total_silence = 0
        self.total_new_words = 0
    
    def _sync_word_confidence(self):
        """从环境同步词级置信度"""
        self.word_confidence = {
            word: entry.confidence 
            for word, entry in self.env.semantic_map.items()
        }
    
    def _extract_keywords(self, utterance: str) -> List[str]:
        """从用户输入中提取关键词（使用ELR分词器）"""
        from .token_system import ELR_Tokenizer
        tokenizer = ELR_Tokenizer()
        tokens = tokenizer._preprocess(utterance)
        # 过滤掉过短的token
        return [t for t in tokens if len(t) >= 1]
    
    def record_success(self, source: str, utterance: str,
                       derived_facts: list = None,
                       action: str = "",
                       state_hash: str = "",
                       is_new_word: bool = False) -> dict:
        """
        记录成功兑现
        
        Args:
            source: "internal" / "external" / "merged"
            utterance: 用户原始输入
            derived_facts: 推导出的事实
            action: 执行的RL动作
            state_hash: 当前状态哈希
            is_new_word: 是否涉及新词验证
        
        Returns:
            dict: 包含reward, confidence_delta, words_affected
        """
        keywords = self._extract_keywords(utterance)
        words_affected = []
        total_delta = 0.0
        
        # 更新词置信度
        for word in keywords:
            if word in self.word_confidence:
                old_conf = self.word_confidence[word]
                new_conf = min(1.0, old_conf + self.SUCCESS_DELTA)
                delta = new_conf - old_conf
                total_delta += delta
                
                self.env.update_confidence(word, self.SUCCESS_DELTA)
                self.env.increment_verification(word)
                self.word_confidence[word] = new_conf
                words_affected.append({
                    "word": word,
                    "old_confidence": round(old_conf, 4),
                    "new_confidence": round(new_conf, 4),
                    "delta": round(delta, 4)
                })
        
        # 计算RL奖励
        reward = self.reward_fn.compute_reward(
            action=action,
            success=True,
            is_new_word=is_new_word,
            weaning_transition=False,
            user_silent=False
        )
        
        # 存储经验
        if state_hash:
            next_state = self.env.observe_state()
            next_hash = next_state.to_hash()
            self.agent.store_experience(
                state_hash=state_hash,
                action=action,
                reward=reward,
                next_state_hash=next_hash,
                done=False,
                utterance=utterance,
                word=",".join(keywords[:3]),
                detail=f"success via {source}"
            )
        
        # 记录交互结果
        self.env.record_result(True)
        
        # 创建记录
        record = FulfillmentRecord(
            record_id=str(uuid.uuid4())[:8],
            source=source,
            utterance=utterance,
            success=True,
            timestamp=time.time(),
            derived_facts=derived_facts,
            confidence_delta=round(total_delta, 4),
            reward=reward,
            action=action,
            words_affected=words_affected
        )
        self.records.append(record)
        self.total_success += 1
        if is_new_word:
            self.total_new_words += 1
        
        return {
            "reward": reward,
            "confidence_delta": round(total_delta, 4),
            "words_affected": words_affected,
            "record_id": record.record_id
        }
    
    def record_failure(self, source: str, utterance: str,
                       error_info: str = None,
                       action: str = "",
                       state_hash: str = "") -> dict:
        """
        记录失败兑现
        
        失败时：
        - 词置信度 -0.05
        - RL奖励为负
        - 存储经验供智能体学习避免类似错误
        """
        keywords = self._extract_keywords(utterance)
        words_affected = []
        total_delta = 0.0
        
        for word in keywords:
            if word in self.word_confidence:
                old_conf = self.word_confidence[word]
                new_conf = max(0.0, old_conf + self.FAILURE_DELTA)
                delta = new_conf - old_conf
                total_delta += delta
                
                self.env.update_confidence(word, self.FAILURE_DELTA)
                self.word_confidence[word] = new_conf
                words_affected.append({
                    "word": word,
                    "old_confidence": round(old_conf, 4),
                    "new_confidence": round(new_conf, 4),
                    "delta": round(delta, 4)
                })
        
        # 计算RL奖励
        reward = self.reward_fn.compute_reward(
            action=action,
            success=False,
            is_new_word=False,
            weaning_transition=False,
            user_silent=False
        )
        
        # 存储经验
        if state_hash:
            next_state = self.env.observe_state()
            next_hash = next_state.to_hash()
            self.agent.store_experience(
                state_hash=state_hash,
                action=action,
                reward=reward,
                next_state_hash=next_hash,
                done=False,
                utterance=utterance,
                word=",".join(keywords[:3]),
                detail=f"failure: {error_info or 'unknown'}"
            )
        
        # 记录交互结果
        self.env.record_result(False)
        
        record = FulfillmentRecord(
            record_id=str(uuid.uuid4())[:8],
            source=source,
            utterance=utterance,
            success=False,
            timestamp=time.time(),
            error_info=error_info,
            confidence_delta=round(total_delta, 4),
            reward=reward,
            action=action,
            words_affected=words_affected
        )
        self.records.append(record)
        self.total_failure += 1
        
        return {
            "reward": reward,
            "confidence_delta": round(total_delta, 4),
            "words_affected": words_affected,
            "record_id": record.record_id
        }
    
    def record_silence(self, source: str, utterance: str,
                       action: str = "",
                       state_hash: str = "") -> dict:
        """
        记录用户沉默（未给出明确反馈）
        
        沉默时：
        - 词置信度轻微下降（-0.02）
        - 促使系统在未来尝试其他操作模式
        """
        keywords = self._extract_keywords(utterance)
        words_affected = []
        total_delta = 0.0
        
        for word in keywords:
            if word in self.word_confidence:
                old_conf = self.word_confidence[word]
                new_conf = max(0.0, old_conf + self.SILENCE_DELTA)
                delta = new_conf - old_conf
                total_delta += delta
                
                self.env.update_confidence(word, self.SILENCE_DELTA)
                self.word_confidence[word] = new_conf
                words_affected.append({
                    "word": word,
                    "old_confidence": round(old_conf, 4),
                    "new_confidence": round(new_conf, 4),
                    "delta": round(delta, 4)
                })
        
        reward = self.reward_fn.compute_reward(
            action=action,
            success=False,
            user_silent=True
        )
        
        if state_hash:
            next_state = self.env.observe_state()
            next_hash = next_state.to_hash()
            self.agent.store_experience(
                state_hash=state_hash,
                action=action,
                reward=reward,
                next_state_hash=next_hash,
                done=False,
                utterance=utterance,
                detail="user_silent"
            )
        
        self.env.record_result(False)
        self.total_silence += 1
        
        return {
            "reward": reward,
            "confidence_delta": round(total_delta, 4),
            "words_affected": words_affected
        }
    
    def record_gap(self, internal_result, external_anchors) -> dict:
        """
        记录内源与外源的理解差距
        
        当内源置信度不足，回退到外部引擎时调用
        分析内源未覆盖的锚点，用于后续学习
        """
        internal_words = set()
        if hasattr(internal_result, 'operations'):
            internal_words = {op.get('word', '') for op in internal_result.operations if op.get('word')}
        
        external_words = set()
        for anchor in external_anchors:
            if hasattr(anchor, 'trigger'):
                external_words.add(anchor.trigger)
            elif isinstance(anchor, dict):
                external_words.add(anchor.get('trigger', ''))
        
        gap_words = external_words - internal_words
        gap_count = len(gap_words)
        total_external = max(len(external_words), 1)
        gap_ratio = gap_count / total_external
        
        return {
            "gap_count": gap_count,
            "gap_ratio": round(gap_ratio, 4),
            "gap_words": list(gap_words),
            "internal_coverage": round(1 - gap_ratio, 4)
        }
    
    def trigger_learning(self, batch_size: int = None):
        """触发Q-learning批量学习"""
        self.agent.learn(batch_size)
        # 同时进行单步学习（从最近的记录）
        if self.records:
            recent = self.records[-1]
            # 单步学习已经在record_xxx中通过store_experience完成
            pass
    
    def get_statistics(self) -> dict:
        """获取统计信息（供断奶监视器消费）"""
        total = self.total_success + self.total_failure + self.total_silence
        internal_records = [r for r in self.records if r.source == "internal"]
        total_internal = len(internal_records)
        success_internal = sum(1 for r in internal_records if r.success)
        
        return {
            "total_interactions": total,
            "total_success": self.total_success,
            "total_failure": self.total_failure,
            "total_silence": self.total_silence,
            "total_new_words": self.total_new_words,
            "internal_coverage": total_internal / max(total, 1),
            "internal_success_rate": success_internal / max(total_internal, 1),
            "external_dependency": 1.0 - (total_internal / max(total, 1)),
            "agent_stats": self.agent.get_stats(),
            "env_snapshot": self.env.export_state_snapshot()
        }
    
    def get_word_confidence(self, word: str) -> float:
        """获取某个词的当前置信度"""
        return self.word_confidence.get(word, 0.0)
    
    def get_all_confidence(self) -> Dict[str, float]:
        """获取所有词的置信度"""
        return self.word_confidence.copy()
    
    def get_recent_records(self, n: int = 10) -> List[dict]:
        """获取最近N条记录"""
        recent = list(self.records)[-n:]
        return [
            {
                "record_id": r.record_id,
                "source": r.source,
                "utterance": r.utterance[:50],
                "success": r.success,
                "reward": r.reward,
                "action": r.action,
                "confidence_delta": r.confidence_delta,
                "timestamp": r.timestamp
            }
            for r in recent
        ]
    
    def prune_old_records(self):
        """清理旧记录（deque自动处理，但可手动触发统计重置）"""
        # deque有maxlen，自动丢弃旧记录
        # 这里仅重置计数器（如果记录已满）
        if len(self.records) >= self.MAX_RECORDS * 0.9:
            # 重新统计
            self.total_success = sum(1 for r in self.records if r.success)
            self.total_failure = sum(1 for r in self.records if not r.success and r.error_info)
            self.total_silence = len(self.records) - self.total_success - self.total_failure
