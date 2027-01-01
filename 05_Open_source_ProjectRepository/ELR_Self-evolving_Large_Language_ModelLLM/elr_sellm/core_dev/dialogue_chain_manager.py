"""
对话链管理器 - 管理完整的对话历史和上下文

功能：
1. 维护对话链（Dialogue Chain）
2. 提取参考内容列表（用于下一轮回应方案设计）
3. 支持Transformer语义推理
4. 生成对话引导建议
"""

from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
import time
import uuid
from collections import deque


@dataclass
class DialogueTurn:
    """对话轮次"""
    turn_id: str
    user_input: str
    qwen_response: str
    left_brain_response: str
    timestamp: float
    topic_keywords: List[str]
    extracted_refs: List[str]  # 提炼的参考内容
    confidence: float = 0.0
    emotion: str = "neutral"
    intent: str = "unknown"


@dataclass
class DialogueChain:
    """对话链"""
    chain_id: str
    topic: str
    turns: List[DialogueTurn] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    last_updated: float = field(default_factory=time.time)
    status: str = "active"  # active, paused, completed
    
    @property
    def length(self) -> int:
        return len(self.turns)
    
    @property
    def latest_turn(self) -> Optional[DialogueTurn]:
        return self.turns[-1] if self.turns else None


class DialogueChainManager:
    """对话链管理器"""
    
    def __init__(self, max_chains: int = 10, max_turns_per_chain: int = 50):
        self.chains: Dict[str, DialogueChain] = {}
        self.max_chains = max_chains
        self.max_turns_per_chain = max_turns_per_chain
        self.current_chain_id: Optional[str] = None
        self.global_refs: List[str] = []  # 全局参考内容列表
    
    def create_chain(self, initial_topic: str = "默认话题") -> str:
        """创建新对话链"""
        chain_id = f"chain_{int(time.time() * 1000)}_{uuid.uuid4().hex[:8]}"
        
        # 限制链数量
        if len(self.chains) >= self.max_chains:
            # 删除最早的链
            oldest_id = min(self.chains.keys(), key=lambda k: self.chains[k].created_at)
            del self.chains[oldest_id]
        
        self.chains[chain_id] = DialogueChain(chain_id=chain_id, topic=initial_topic)
        self.current_chain_id = chain_id
        
        print(f"[对话链管理器] 创建新对话链: {chain_id}, 主题: {initial_topic}")
        return chain_id
    
    def add_turn(self, chain_id: str, user_input: str, qwen_response: str, 
                 left_brain_response: str, topic_keywords: List[str]) -> DialogueTurn:
        """添加对话轮次"""
        if chain_id not in self.chains:
            raise ValueError(f"对话链不存在: {chain_id}")
        
        chain = self.chains[chain_id]
        
        # 限制轮次数量
        if len(chain.turns) >= self.max_turns_per_chain:
            chain.turns = chain.turns[-self.max_turns_per_chain + 1:]
        
        # 提炼参考内容
        extracted_refs = self._extract_reference_content(user_input, qwen_response)
        
        turn = DialogueTurn(
            turn_id=f"turn_{len(chain.turns) + 1}",
            user_input=user_input,
            qwen_response=qwen_response,
            left_brain_response=left_brain_response,
            timestamp=time.time(),
            topic_keywords=topic_keywords,
            extracted_refs=extracted_refs,
            confidence=self._calculate_confidence(qwen_response),
            emotion=self._detect_emotion(user_input, qwen_response),
            intent=self._detect_intent(user_input)
        )
        
        chain.turns.append(turn)
        chain.last_updated = time.time()
        
        # 更新全局参考
        self._update_global_refs(extracted_refs)
        
        print(f"[对话链管理器] 添加对话轮次: {chain_id} - 第{len(chain.turns)}轮")
        return turn
    
    def _extract_reference_content(self, user_input: str, qwen_response: str) -> List[str]:
        """提炼参考内容（用于下一轮回应方案设计）"""
        refs = []
        
        # 提取关键信息
        lines = qwen_response.split('。')
        for line in lines[:3]:  # 最多提取3条
            line = line.strip()
            if len(line) > 5:
                refs.append(line)
        
        # 从用户输入提取
        user_keywords = self._extract_keywords(user_input)
        if user_keywords:
            refs.append(f"用户关注: {'、'.join(user_keywords)}")
        
        return refs[:5]  # 最多5条参考
    
    def _extract_keywords(self, text: str) -> List[str]:
        """提取关键词"""
        common_words = ["的", "了", "是", "在", "和", "有", "我", "你", "他", "她", "它", 
                       "这", "那", "很", "都", "就", "也", "要", "会", "可以", "能", "不"]
        tokens = text.split()
        keywords = [t for t in tokens if len(t) > 1 and t not in common_words]
        return keywords[:5]
    
    def _calculate_confidence(self, response: str) -> float:
        """计算置信度"""
        if len(response) < 10:
            return 0.3
        elif len(response) < 50:
            return 0.5
        elif len(response) < 150:
            return 0.7
        else:
            return 0.9
    
    def _detect_emotion(self, user_input: str, response: str) -> str:
        """检测情感"""
        positive_words = ["好", "棒", "优秀", "出色", "开心", "高兴", "喜欢", "感谢", "谢谢"]
        negative_words = ["不好", "糟糕", "差", "失败", "难过", "失望", "讨厌", "问题", "错误"]
        
        user_pos = sum(1 for w in positive_words if w in user_input)
        user_neg = sum(1 for w in negative_words if w in user_input)
        resp_pos = sum(1 for w in positive_words if w in response)
        resp_neg = sum(1 for w in negative_words if w in response)
        
        total_pos = user_pos + resp_pos
        total_neg = user_neg + resp_neg
        
        if total_pos > total_neg:
            return "positive"
        elif total_neg > total_pos:
            return "negative"
        else:
            return "neutral"
    
    def _detect_intent(self, user_input: str) -> str:
        """检测意图"""
        intent_keywords = {
            "提问": ["什么", "怎么", "为什么", "如何", "哪里", "谁", "吗", "？", "呢"],
            "请求": ["帮", "请", "能否", "希望", "想", "需要"],
            "陈述": ["是", "有", "可以", "会", "能", "已经", "正在"],
            "建议": ["建议", "应该", "最好", "可以考虑"],
            "讨论": ["讨论", "谈谈", "说说", "聊聊"]
        }
        
        for intent, keywords in intent_keywords.items():
            if any(kw in user_input for kw in keywords):
                return intent
        
        return "陈述"
    
    def _update_global_refs(self, refs: List[str]):
        """更新全局参考列表"""
        for ref in refs:
            if ref not in self.global_refs:
                self.global_refs.append(ref)
                if len(self.global_refs) > 20:  # 最多20条全局参考
                    self.global_refs = self.global_refs[-20:]
    
    def get_chain_context(self, chain_id: str, recent_turns: int = 3) -> Dict[str, Any]:
        """获取对话链上下文"""
        if chain_id not in self.chains:
            return {}
        
        chain = self.chains[chain_id]
        recent = chain.turns[-recent_turns:] if chain.turns else []
        
        return {
            "chain_id": chain_id,
            "topic": chain.topic,
            "turn_count": chain.length,
            "recent_turns": [{
                "user_input": t.user_input,
                "qwen_response": t.qwen_response,
                "left_brain_response": t.left_brain_response,
                "ref_content": t.extracted_refs,
                "emotion": t.emotion,
                "intent": t.intent
            } for t in recent],
            "global_refs": self.global_refs[-10:]  # 最近10条全局参考
        }
    
    def get_guidance_suggestion(self, chain_id: str) -> str:
        """生成对话引导建议"""
        if chain_id not in self.chains:
            return "继续对话..."
        
        chain = self.chains[chain_id]
        
        if chain.length == 0:
            return "开始新话题..."
        elif chain.length < 3:
            return "了解用户更多需求..."
        else:
            # 基于历史对话生成引导
            recent_intents = [t.intent for t in chain.turns[-3:]]
            
            if "提问" in recent_intents:
                return "继续深入解答..."
            elif "请求" in recent_intents:
                return "确认用户具体需求..."
            else:
                return "引导用户展开讨论..."
    
    def summarize_chain(self, chain_id: str) -> str:
        """总结对话链"""
        if chain_id not in self.chains:
            return ""
        
        chain = self.chains[chain_id]
        if not chain.turns:
            return "暂无对话内容"
        
        topics = set()
        for turn in chain.turns:
            topics.update(turn.topic_keywords)
        
        return f"对话主题: {chain.topic}\n对话轮数: {chain.length}\n关键词: {'、'.join(list(topics)[:5])}"
    
    def get_chain_ids(self) -> List[str]:
        """获取所有对话链ID"""
        return list(self.chains.keys())
    
    def delete_chain(self, chain_id: str):
        """删除对话链"""
        if chain_id in self.chains:
            del self.chains[chain_id]
            if self.current_chain_id == chain_id:
                self.current_chain_id = None


# 全局实例
_chain_manager_instance: Optional[DialogueChainManager] = None


def get_global_chain_manager() -> DialogueChainManager:
    """获取对话链管理器全局实例"""
    global _chain_manager_instance
    if _chain_manager_instance is None:
        _chain_manager_instance = DialogueChainManager()
    return _chain_manager_instance
