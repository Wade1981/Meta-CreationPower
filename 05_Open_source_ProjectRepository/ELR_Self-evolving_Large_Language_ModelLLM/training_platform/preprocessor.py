"""
碳硅协同训练数据集平台 - 数据预处理与智能标注系统
实现数据清洗、脱敏、智能标注功能
"""

import re
import json
from typing import List, Dict, Any, Tuple, Optional
from datetime import datetime
from .database import (
    RawConversation, 
    ProcessedData, 
    FeedbackType, 
    PrivacyLevel
)


class DataCleaner:
    """数据清洗器"""
    
    def __init__(self):
        # 无意义语气词（会被清洗）
        self.filler_words = [
            '那个', '就是', '其实', '然后', '对吧',
            '啊', '呀', '呢', '吧', '哦',
            '嗯', '呃', '那个那个', '然后然后'
        ]
        
        # 敏感词模式
        self.sensitive_patterns = [
            r'\b(?:手机|电话|邮箱|地址|身份证|银行卡)\s*[：:]\s*\S+',
            r'\b\d{11}\b',  # 手机号
            r'\b\d{6}\b',  # 简单密码模式
        ]
    
    def clean_text(self, text: str) -> str:
        """清洗文本"""
        if not text:
            return ""
        
        # 移除多余空格
        cleaned = re.sub(r'\s+', ' ', text.strip())
        
        # 移除无意义的重复词
        for filler in self.filler_words:
            cleaned = re.sub(f'{filler}{{2,}}', '', cleaned)
        
        # 移除句首句尾的语气词
        cleaned = re.sub(r'^[啊呀呢吧哦嗯呃]+', '', cleaned)
        cleaned = re.sub(r'[啊呀呢吧哦嗯呃]+$', '', cleaned)
        
        return cleaned.strip()
    
    def desensitize(self, text: str) -> Tuple[str, List[str]]:
        """脱敏处理"""
        masked_text = text
        removed_items = []
        
        for pattern in self.sensitive_patterns:
            matches = re.findall(pattern, masked_text)
            if matches:
                removed_items.extend(matches)
                masked_text = re.sub(pattern, '[已脱敏]', masked_text)
        
        return masked_text, removed_items


class SmartTagger:
    """智能标注器"""
    
    def __init__(self):
        # 主题标签
        self.topic_patterns = {
            '技术': ['代码', '编程', '算法', '模型', 'API', '系统'],
            'ELR': ['ELR', '碳硅', '协同', '和清', '寂静', '起源'],
            '哲学': ['思考', '存在', '意义', '价值', '智慧'],
            '生活': ['吃饭', '睡觉', '玩', '工作', '学习'],
            '问题': ['为什么', '怎么', '如何', '什么'],
        }
        
        # 情感标签
        self.sentiment_patterns = {
            '正面': ['好', '棒', '优秀', '喜欢', '感谢'],
            '负面': ['不好', '糟糕', '讨厌', '生气', '失望'],
            '中性': [],
        }
    
    def analyze_complexity(self, text: str) -> float:
        """分析复杂度"""
        if not text:
            return 0.0
        
        score = 0.0
        
        # 文本长度
        if len(text) > 50:
            score += 0.2
        if len(text) > 100:
            score += 0.2
        if len(text) > 200:
            score += 0.1
        
        # 问号数量
        question_count = text.count('?') + text.count('？')
        if question_count > 2:
            score += 0.15
        if question_count > 5:
            score += 0.15
        
        # 专业术语
        for topic, keywords in self.topic_patterns.items():
            if any(k in text for k in keywords):
                score += 0.1
        
        return min(1.0, score)
    
    def tag(self, text: str, feedback: Optional[str] = None, 
            feedback_type: str = FeedbackType.NEUTRAL.value) -> List[str]:
        """生成智能标签"""
        tags = []
        
        # 主题标签
        for topic, keywords in self.topic_patterns.items():
            if any(k in text for k in keywords):
                tags.append(f'topic:{topic}')
        
        # 反馈标签
        if feedback_type == FeedbackType.LIKE.value:
            tags.append('feedback:high-quality')
        elif feedback_type == FeedbackType.CORRECT.value:
            tags.append('feedback:correction')
            tags.append('human-correction:high-weight')
        elif feedback_type == FeedbackType.OPPOSE.value:
            tags.append('feedback:controversial')
        
        # 复杂度标签
        complexity = self.analyze_complexity(text)
        if complexity > 0.7:
            tags.append('complexity:high')
        elif complexity > 0.4:
            tags.append('complexity:medium')
        else:
            tags.append('complexity:low')
        
        return tags
    
    def calculate_quality_score(self, raw_conv: RawConversation, 
                                cleaned_text: str) -> float:
        """计算质量分数"""
        score = 0.5  # 基础分数
        
        # 有明确反馈
        if raw_conv.feedback:
            if raw_conv.feedback_type == FeedbackType.LIKE.value:
                score += 0.3
            elif raw_conv.feedback_type == FeedbackType.CORRECT.value:
                score += 0.4  # 修正数据质量高
        
        # 文本长度适中
        if 20 <= len(cleaned_text) <= 500:
            score += 0.1
        
        # 有明确的输入输出
        if raw_conv.user_input and raw_conv.ai_response:
            score += 0.1
        
        return min(1.0, score)


class DataPreprocessor:
    """数据预处理器"""
    
    def __init__(self):
        self.cleaner = DataCleaner()
        self.tagger = SmartTagger()
    
    def process(self, raw_conv: RawConversation) -> ProcessedData:
        """处理原始对话数据"""
        processed = ProcessedData(
            raw_id=raw_conv.id or 0,
            timestamp=datetime.now().isoformat()
        )
        
        # 1. 数据清洗
        processed.cleaned_input = self.cleaner.clean_text(raw_conv.user_input)
        processed.cleaned_response = self.cleaner.clean_text(raw_conv.ai_response)
        
        # 2. 脱敏处理
        processed.cleaned_input, _ = self.cleaner.desensitize(processed.cleaned_input)
        processed.cleaned_response, _ = self.cleaner.desensitize(processed.cleaned_response)
        
        # 3. 智能标注
        processed.tags = self.tagger.tag(
            raw_conv.user_input + ' ' + (raw_conv.feedback or ''),
            raw_conv.feedback,
            raw_conv.feedback_type
        )
        
        # 4. 质量评估
        processed.quality_score = self.tagger.calculate_quality_score(
            raw_conv, 
            processed.cleaned_input + ' ' + processed.cleaned_response
        )
        
        # 5. 隐私级别判定
        processed.privacy_level = self._determine_privacy(raw_conv)
        
        # 6. 分析记录
        processed.analysis_notes = self._generate_analysis_notes(raw_conv, processed)
        
        return processed
    
    def _determine_privacy(self, raw_conv: RawConversation) -> str:
        """确定隐私级别"""
        # 包含敏感信息的标记为私有
        sensitive_indicators = ['我的', '私人', '保密', '不要告诉别人']
        
        input_text = raw_conv.user_input.lower()
        if any(ind in input_text for ind in sensitive_indicators):
            return PrivacyLevel.PRIVATE.value
        
        # 修正数据通常是有价值的共享数据
        if raw_conv.feedback_type == FeedbackType.CORRECT.value:
            return PrivacyLevel.SHARED.value
        
        # 默认共有
        return PrivacyLevel.SHARED.value
    
    def _generate_analysis_notes(self, raw_conv: RawConversation, 
                                  processed: ProcessedData) -> str:
        """生成分析记录"""
        notes = []
        
        notes.append(f"原始长度: 输入={len(raw_conv.user_input)}, 响应={len(raw_conv.ai_response)}")
        notes.append(f"清洗后长度: 输入={len(processed.cleaned_input)}, 响应={len(processed.cleaned_response)}")
        notes.append(f"质量分数: {processed.quality_score:.2f}")
        notes.append(f"标签数量: {len(processed.tags)}")
        
        if raw_conv.feedback:
            notes.append(f"有反馈: {raw_conv.feedback_type}")
        
        return "; ".join(notes)
    
    def batch_process(self, raw_convs: List[RawConversation]) -> List[ProcessedData]:
        """批量处理"""
        return [self.process(conv) for conv in raw_convs]
