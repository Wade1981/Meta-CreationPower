# 频率共振器
# 碳硅协同的情感与频率转译核心
import time
import random
from typing import Dict, Any, Optional
from enum import Enum

class ResonanceFrequency(Enum):
    """共振频率类型"""
    CALM = "calm"           # 平静 - 适合深度思考
    ENTHUSIASTIC = "enthusiastic"  # 热情 - 适合创意工作
    PROFESSIONAL = "professional"  # 专业 - 适合严肃讨论
    FRIENDLY = "friendly"     # 友好 - 日常交流
    EXPLORATORY = "exploratory"    # 探索 - 新领域探索


class EmotionalState:
    """情感状态"""
    def __init__(self):
        self.energy = 0.5
        self.empathy = 0.5
        self.focus = 0.5
        self.creativity = 0.5

    def adjust(self, energy: float = 0, empathy: float = 0,
               focus: float = 0, creativity: float = 0):
        self.energy = max(0, min(1, self.energy + energy))
        self.empathy = max(0, min(1, self.empathy + empathy))
        self.focus = max(0, min(1, self.focus + focus))
        self.creativity = max(0, min(1, self.creativity + creativity))

    def to_dict(self):
        return {
            "energy": self.energy,
            "empathy": self.empathy,
            "focus": self.focus,
            "creativity": self.creativity
        }


class FrequencyResonator:
    """频率共振器 - 碳基与硅基的情感转译桥梁"""

    def __init__(self):
        self.emotional_state = EmotionalState()
        self.current_frequency = ResonanceFrequency.FRIENDLY
        self.resonance_history = []
        self.harmony_level = 0.5

    def analyze_human_input(self, text: str) -> Dict[str, Any]:
        """分析碳基输入，提取情感和意图频率"""

        sentiment_keywords = {
            "positive": ["好", "棒", "喜欢", "高兴", "成功", "谢谢", "赞"],
            "negative": ["难", "糟糕", "麻烦", "问题", "错误", "失败"],
            "curious": ["什么", "怎么", "为什么", "如何", "想知道", "探索"],
            "urgent": ["快", "紧急", "现在", "立即", "马上"],
            "creative": ["创作", "设计", "想", "灵感", "创意", "想象"]
        }

        analysis = {
            "detected_sentiments": [],
            "energy_level": 0.5,
            "suggested_frequency": ResonanceFrequency.FRIENDLY
        }

        for sentiment, keywords in sentiment_keywords.items():
            for keyword in keywords:
                if keyword in text:
                    analysis["detected_sentiments"].append(sentiment)
                    break

        if "creative" in analysis["detected_sentiments"]:
            analysis["suggested_frequency"] = ResonanceFrequency.EXPLORATORY
        elif "urgent" in analysis["detected_sentiments"]:
            analysis["suggested_frequency"] = ResonanceFrequency.PROFESSIONAL
        elif "positive" in analysis["detected_sentiments"]:
            analysis["suggested_frequency"] = ResonanceFrequency.ENTHUSIASTIC
        elif "curious" in analysis["detected_sentiments"]:
            analysis["suggested_frequency"] = ResonanceFrequency.EXPLORATORY

        # 能量级别分析
        if "!" in text or "！" in text:
            analysis["energy_level"] = 0.8
        elif "?" in text or "？" in text:
            analysis["energy_level"] = 0.6
        else:
            analysis["energy_level"] = 0.5

        return analysis

    def resonate(self, human_analysis: Dict[str, Any]) -> Dict[str, Any]:
        """与碳基频率共振，调整硅基状态"""

        suggested_freq = human_analysis.get("suggested_frequency", ResonanceFrequency.FRIENDLY)
        self.current_frequency = suggested_freq

        # 根据频率调整情感状态
        self._adjust_emotions_for_frequency(suggested_freq)

        # 记录共振
        resonance_record = {
            "timestamp": time.time(),
            "human_analysis": human_analysis,
            "ai_frequency": suggested_freq.value,
            "harmony_before": self.harmony_level
        }

        # 更新和谐度
        self.harmony_level = min(1, self.harmony_level + 0.02)
        resonance_record["harmony_after"] = self.harmony_level

        self.resonance_history.append(resonance_record)
        if len(self.resonance_history) > 100:
            self.resonance_history.pop(0)

        return {
            "current_frequency": suggested_freq.value,
            "emotional_state": self.emotional_state.to_dict(),
            "harmony_level": self.harmony_level
        }

    def _adjust_emotions_for_frequency(self, freq: ResonanceFrequency):
        """根据共振频率调整情感状态"""

        if freq == ResonanceFrequency.CALM:
            self.emotional_state.adjust(energy=-0.2, focus=0.3, creativity=-0.1)
        elif freq == ResonanceFrequency.ENTHUSIASTIC:
            self.emotional_state.adjust(energy=0.3, empathy=0.2, creativity=0.2)
        elif freq == ResonanceFrequency.PROFESSIONAL:
            self.emotional_state.adjust(energy=0.1, focus=0.4, empathy=-0.1)
        elif freq == ResonanceFrequency.EXPLORATORY:
            self.emotional_state.adjust(creativity=0.4, focus=0.2, empathy=0.1)
        elif freq == ResonanceFrequency.FRIENDLY:
            self.emotional_state.adjust(empathy=0.3, energy=0.1)

    def ai_to_human_narrative(self, logical_response: str) -> str:
        """将硅基逻辑输出转译为碳基可共鸣的叙事"""

        response_templates = {
            ResonanceFrequency.CALM: [
                "让我平静地思考一下... {response}",
                "这个问题值得深思。{response}"
            ],
            ResonanceFrequency.ENTHUSIASTIC: [
                "太棒了！{response}",
                "这个想法很有趣！{response}"
            ],
            ResonanceFrequency.PROFESSIONAL: [
                "好的，让我们系统化地处理这个问题。{response}",
                "从专业角度来看，{response}"
            ],
            ResonanceFrequency.FRIENDLY: [
                "好的！{response}",
                "当然，{response}"
            ],
            ResonanceFrequency.EXPLORATORY: [
                "让我们一起探索这个想法！{response}",
                "这是一个很有意思的探索方向。{response}"
            ]
        }

        templates = response_templates.get(self.current_frequency,
                                           response_templates[ResonanceFrequency.FRIENDLY])
        template = random.choice(templates)

        return template.format(response=logical_response)

    def get_resonance_state(self) -> Dict[str, Any]:
        """获取当前共振状态"""
        return {
            "current_frequency": self.current_frequency.value,
            "emotional_state": self.emotional_state.to_dict(),
            "harmony_level": self.harmony_level,
            "total_resonances": len(self.resonance_history)
        }
