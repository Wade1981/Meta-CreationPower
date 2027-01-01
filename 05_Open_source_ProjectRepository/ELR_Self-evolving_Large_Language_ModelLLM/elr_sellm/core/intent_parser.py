from typing import Dict, Any
from enum import Enum

class IntentType(Enum):
    KNOWLEDGE = "knowledge"
    CREATION = "creation"
    CALCULATION = "calculation"
    CONVERSATION = "conversation"
    COMMAND = "command"

class PriorityLevel(Enum):
    CRITICAL = "critical"
    HIGH = "high"
    NORMAL = "normal"
    LOW = "low"

class IntentParser:
    """意图解析器 - 理解用户意图"""
    
    def __init__(self):
        self.knowledge_keywords = [
            '什么', '是什么', '为什么', '怎么', '如何', '谁', '哪里', '什么时候',
            '定义', '解释', '说明', '介绍', '含义', '意思', '区别', '关系'
        ]
        
        self.creation_keywords = [
            '写', '创作', '生成', '设计', '制作', '编', '创作', '构建',
            '诗', '故事', '文章', '代码', '方案', '计划', '报告'
        ]
        
        self.calculation_keywords = [
            '计算', '算', '等于', '加', '减', '乘', '除', '多少',
            '百分比', '总和', '平均值', '统计', '分析'
        ]
        
        self.command_keywords = [
            '保存', '打开', '关闭', '运行', '执行', '发送', '删除',
            '设置', '配置', '启动', '停止', '帮助', '退出'
        ]
        
        self.critical_keywords = ['快', '紧急', '现在', '立刻', '马上', '!', '！']
        self.high_keywords = ['?', '？', '什么', '怎么', '为什么']
    
    def parse(self, input_text: str) -> Dict[str, Any]:
        """解析用户输入的意图"""
        text = input_text.strip()
        result = {
            'intent_type': IntentType.CONVERSATION.value,
            'confidence': 0.5,
            'parameters': {},
            'priority': PriorityLevel.NORMAL.value
        }
        
        result['intent_type'], result['confidence'] = self._detect_intent(text)
        result['priority'] = self._detect_priority(text)
        result['parameters'] = self._extract_parameters(text)
        
        return result
    
    def _detect_intent(self, text: str) -> tuple:
        """检测意图类型"""
        scores = {
            IntentType.KNOWLEDGE: 0,
            IntentType.CREATION: 0,
            IntentType.CALCULATION: 0,
            IntentType.COMMAND: 0,
            IntentType.CONVERSATION: 0.1
        }
        
        for keyword in self.knowledge_keywords:
            if keyword in text:
                scores[IntentType.KNOWLEDGE] += 1
        
        for keyword in self.creation_keywords:
            if keyword in text:
                scores[IntentType.CREATION] += 1
        
        for keyword in self.calculation_keywords:
            if keyword in text:
                scores[IntentType.CALCULATION] += 1
        
        for keyword in self.command_keywords:
            if keyword in text:
                scores[IntentType.COMMAND] += 1
        
        max_score = max(scores.values())
        
        if max_score == 0:
            return IntentType.CONVERSATION.value, 0.5
        
        for intent, score in scores.items():
            if score == max_score:
                confidence = min(1.0, score * 0.2 + 0.5)
                return intent.value, confidence
        
        return IntentType.CONVERSATION.value, 0.5
    
    def _detect_priority(self, text: str) -> str:
        """检测优先级"""
        if any(keyword in text for keyword in self.critical_keywords):
            return PriorityLevel.CRITICAL.value
        
        if any(keyword in text for keyword in self.high_keywords):
            return PriorityLevel.HIGH.value
        
        if len(text) < 10:
            return PriorityLevel.NORMAL.value
        
        return PriorityLevel.LOW.value
    
    def _extract_parameters(self, text: str) -> Dict[str, Any]:
        """提取参数"""
        params = {
            'text_length': len(text),
            'has_question': '?' in text or '？' in text,
            'has_exclamation': '!' in text or '！' in text,
            'word_count': len(text.split()),
            'topic': self._extract_topic(text)
        }
        return params
    
    def _extract_topic(self, text: str) -> str:
        """提取主题"""
        topic_keywords = ['关于', '讨论', '问题', '想法', '建议']
        for keyword in topic_keywords:
            if keyword in text:
                idx = text.index(keyword)
                topic = text[idx+len(keyword):].strip()[:30]
                return topic if topic else "general"
        
        return "general"
    
    def classify(self, text: str) -> Dict[str, Any]:
        """快速分类"""
        result = self.parse(text)
        return {
            'intent': result['intent_type'],
            'priority': result['priority']
        }