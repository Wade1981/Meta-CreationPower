# 记忆校准器
# 负责碳基与硅基记忆的整合与校准
import time
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from datetime import datetime

@dataclass
class MemoryItem:
    """记忆条目"""
    id: str
    content: str
    memory_type: str  # "human" 或 "ai"
    timestamp: datetime
    importance: float = 0.5
    context: Optional[str] = None


class MemoryCalibrator:
    """记忆校准器 - 碳硅协同记忆管理"""

    def __init__(self):
        self.human_memory: List[MemoryItem] = []  # 碳基记忆
        self.ai_memory: List[MemoryItem] = []     # 硅基记忆
        self.short_term_memory: List[MemoryItem] = []  # 短期工作记忆
        self.conversation_history: List[Dict] = []
        self.max_short_term = 50

    def add_memory(self, content: str, memory_type: str,
                   importance: float = 0.5, context: Optional[str] = None) -> str:
        """添加一条记忆"""
        memory_id = f"mem_{int(time.time() * 1000)}"
        item = MemoryItem(
            id=memory_id,
            content=content,
            memory_type=memory_type,
            timestamp=datetime.now(),
            importance=importance,
            context=context
        )

        if memory_type == "human":
            self.human_memory.append(item)
        else:
            self.ai_memory.append(item)

        # 同时加入短期记忆
        self._add_to_short_term(item)

        return memory_id

    def _add_to_short_term(self, item: MemoryItem):
        """添加到短期记忆"""
        self.short_term_memory.append(item)
        if len(self.short_term_memory) > self.max_short_term:
            self.short_term_memory.pop(0)

    def record_interaction(self, user_input: str, ai_response: str):
        """记录一次完整交互"""
        # 记录用户输入（碳基）
        self.add_memory(user_input, "human", importance=0.6, context="conversation")
        # 记录AI输出（硅基）
        self.add_memory(ai_response, "ai", importance=0.6, context="conversation")

        # 记录对话历史
        self.conversation_history.append({
            "timestamp": datetime.now().isoformat(),
            "user": user_input,
            "ai": ai_response
        })

    def calibrate(self) -> Dict[str, Any]:
        """校准碳硅记忆差异，建立共通理解"""

        calibration = {
            "recent_topic": self._get_recent_topic(),
            "user_preferences": self._extract_user_preferences(),
            "conversation_flow": self._analyze_conversation_flow(),
            "harmony_score": self._calculate_harmony_score()
        }

        return calibration

    def _get_recent_topic(self) -> Optional[str]:
        """获取近期对话主题"""
        if not self.short_term_memory:
            return None

        recent_text = " ".join([m.content for m in self.short_term_memory[-10:]])
        return recent_text[:100] if recent_text else None

    def _extract_user_preferences(self) -> List[str]:
        """从记忆中提取用户偏好"""
        preferences = []
        for mem in self.human_memory:
            if "喜欢" in mem.content or "更" in mem.content or "偏好" in mem.content:
                preferences.append(mem.content)
        return preferences[:5]

    def _analyze_conversation_flow(self) -> Dict[str, Any]:
        """分析对话流状态"""
        if len(self.conversation_history) < 2:
            return {"status": "starting", "turns": len(self.conversation_history)}

        return {
            "status": "active",
            "turns": len(self.conversation_history),
            "last_topic": self._get_recent_topic()
        }

    def _calculate_harmony_score(self) -> float:
        """计算碳硅协同和谐度（简单模拟）"""
        if len(self.conversation_history) < 3:
            return 0.5

        # 基于交互频率和记忆质量的简单评分
        recent_success = min(len(self.conversation_history) / 10, 1.0)
        recent_importance = sum(m.importance for m in self.short_term_memory) / max(len(self.short_term_memory), 1)

        harmony = (recent_success + recent_importance) / 2
        return min(max(harmony, 0), 1)

    def get_context_for_response(self) -> Dict[str, Any]:
        """为AI响应获取校准后的上下文"""
        return {
            "short_term": [m.content for m in self.short_term_memory[-5:]],
            "calibration": self.calibrate()
        }

    def get_memory_stats(self) -> Dict[str, Any]:
        """获取记忆统计"""
        return {
            "human_memory_count": len(self.human_memory),
            "ai_memory_count": len(self.ai_memory),
            "short_term_count": len(self.short_term_memory),
            "conversation_turns": len(self.conversation_history),
            "harmony_score": self._calculate_harmony_score()
        }
