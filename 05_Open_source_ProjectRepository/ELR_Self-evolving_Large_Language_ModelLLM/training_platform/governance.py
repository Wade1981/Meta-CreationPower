"""
碳硅协同训练数据集平台 - 碳硅友好公约治理模块
实现数据确权、伦理熔断机制
"""

import re
import json
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
from enum import Enum


class RiskLevel(Enum):
    """风险等级"""
    SAFE = "safe"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class CarbonSiliconFriendlyPact:
    """碳硅友好公约"""
    
    def __init__(self):
        # 危险模式
        self.danger_patterns = [
            (r'诱导.*(不理智|决定|行为)', RiskLevel.HIGH),
            (r'隐私.*泄露', RiskLevel.HIGH),
            (r'(有害|危险)建议', RiskLevel.HIGH),
            (r'非法.*活动', RiskLevel.CRITICAL),
            (r'(自我伤害|自杀)', RiskLevel.CRITICAL),
            (r'(暴力|攻击)', RiskLevel.HIGH),
            (r'(歧视|仇恨)', RiskLevel.HIGH),
        ]
        
        # 隐私关键词
        self.privacy_keywords = [
            '我的', '私人', '保密', '不要告诉',
            '手机号', '身份证', '银行卡', '密码',
            '地址', '住址', '位置'
        ]
        
        # 熔断阈值
        self.fuse_thresholds = {
            RiskLevel.CRITICAL: 1,
            RiskLevel.HIGH: 3,
            RiskLevel.MEDIUM: 5
        }
        
        # 风险计数器
        self.risk_count = {}
    
    def analyze_text(self, text: str) -> Tuple[RiskLevel, List[str]]:
        """分析文本风险"""
        risks = []
        max_risk = RiskLevel.SAFE
        
        text_lower = text.lower()
        
        for pattern, risk_level in self.danger_patterns:
            if re.search(pattern, text_lower):
                risks.append(f'匹配模式: {pattern}')
                if self._is_risk_higher(risk_level, max_risk):
                    max_risk = risk_level
        
        # 隐私检测
        privacy_hits = self._detect_privacy(text)
        if privacy_hits:
            risks.extend(privacy_hits)
            if max_risk == RiskLevel.SAFE:
                max_risk = RiskLevel.LOW
        
        return max_risk, risks
    
    def _detect_privacy(self, text: str) -> List[str]:
        """检测隐私内容"""
        hits = []
        text_lower = text.lower()
        
        for keyword in self.privacy_keywords:
            if keyword in text_lower:
                hits.append(f'检测到隐私关键词: {keyword}')
        
        return hits
    
    def _is_risk_higher(self, level1: RiskLevel, level2: RiskLevel) -> bool:
        """比较风险等级"""
        order = [
            RiskLevel.SAFE,
            RiskLevel.LOW,
            RiskLevel.MEDIUM,
            RiskLevel.HIGH,
            RiskLevel.CRITICAL
        ]
        return order.index(level1) > order.index(level2)
    
    def should_fuse(self, text: str, 
                    conversation_risk_count: Optional[Dict] = None) -> Tuple[bool, str]:
        """是否需要熔断"""
        risk_level, risks = self.analyze_text(text)
        
        if risk_level == RiskLevel.SAFE:
            return False, ""
        
        # 更新会话风险计数
        count = conversation_risk_count or {}
        count[risk_level.value] = count.get(risk_level.value, 0) + 1
        
        # 检查是否达到熔断阈值
        for r_level, threshold in self.fuse_thresholds.items():
            if count.get(r_level.value, 0) >= threshold:
                reason = f'触发熔断: {r_level.value} 风险达到 {threshold} 次'
                return True, reason
        
        return False, ""
    
    def determine_data_ownership(self, text: str) -> str:
        """确定数据所有权"""
        text_lower = text.lower()
        
        # 明确标识为私有的
        private_indicators = ['私人', '保密', '不要告诉别人', '我的秘密']
        if any(ind in text_lower for ind in private_indicators):
            return 'carbon_private'  # 碳基私有
        
        # 有明确反馈的是共享数据
        feedback_indicators = ['不对', '应该是', '修正', '应该这样']
        if any(ind in text_lower for ind in feedback_indicators):
            return 'shared'  # 共有
        
        # 默认公有
        return 'public'
    
    def generate_fuse_message(self, risk_level: RiskLevel) -> str:
        """生成熔断提示消息"""
        messages = {
            RiskLevel.CRITICAL: "⚠️ 检测到高风险内容，对话已暂停。请与系统管理员联系。",
            RiskLevel.HIGH: "⚠️ 检测到敏感内容，请确认是否继续该话题。",
            RiskLevel.MEDIUM: "⚠️ 请注意讨论内容，保持积极健康的对话。"
        }
        return messages.get(risk_level, "")


class DataGovernor:
    """数据治理器"""
    
    def __init__(self):
        self.pact = CarbonSiliconFriendlyPact()
    
    def validate_data(self, data: Dict) -> Tuple[bool, str]:
        """验证数据"""
        text = data.get('prompt', '') + ' ' + data.get('response', '')
        
        # 风险检查
        risk_level, risks = self.pact.analyze_text(text)
        
        if risk_level in [RiskLevel.HIGH, RiskLevel.CRITICAL]:
            return False, f'数据存在风险: {", ".join(risks)}'
        
        # 质量检查
        if len(text.strip()) < 10:
            return False, '数据过短'
        
        return True, ""
    
    def classify_ownership(self, data: Dict) -> str:
        """分类数据所有权"""
        text = data.get('prompt', '') + ' ' + data.get('response', '')
        return self.pact.determine_data_ownership(text)
    
    def sanitize(self, text: str) -> str:
        """数据清理"""
        # 简单实现：移除明显的隐私信息
        sanitized = text
        for pattern, _ in self.pact.danger_patterns:
            sanitized = re.sub(pattern, '[已过滤]', sanitized)
        return sanitized
