"""
ELR-SELLM 交付物模板生成器
仅负责生成结构化交付物（知识卡片、分析框架等）
不包含知识库或联想思维
"""

from typing import List, Dict, Any, Optional


class DeliverableTemplateSystem:
    """
    交付物模板系统
    生成各种结构化交付物
    """
    
    def __init__(self):
        pass
    
    def knowledge_card(self, concept_name: str, core_points: List[str], 
                      related_concepts: List[str], extra_thoughts: str = "") -> str:
        """
        生成知识卡片（Knowledge Card）
        """
        core_str = "\n".join([f"  * {point}" for point in core_points])
        related_str = "\n".join([f"  * {concept}" for concept in related_concepts])
        
        return f"""
======================================================================
【深度思考交付物 - 知识卡片】
======================================================================
【概念名称】
  {concept_name}

【核心要点】
{core_str}

【相关知识】
{related_str}

【思考补充】
  {extra_thoughts}
======================================================================
"""
    
    def analysis_framework(self, topic: str, dimensions: Dict[str, str], 
                          conclusions: List[str], further_thought: str = "") -> str:
        """
        生成分析框架（Analysis Framework）
        """
        dim_str = ""
        for i, (dim_name, content) in enumerate(dimensions.items()):
            dim_str += f"\n  {i+1}. {dim_name}\n    {content}"
        
        concl_str = "\n".join([f"  * {conclusion}" for conclusion in conclusions])
        
        return f"""
======================================================================
【深度思考交付物 - 分析框架】
======================================================================
【分析主题】
  {topic}

【分析维度】{dim_str}

【核心结论】
{concl_str}

【进一步思考】
  {further_thought}
======================================================================
"""
    
    def conversation_summary(self, turn_range: tuple, key_conversations: List[tuple], 
                           issues_found: List[str], improvement_suggestions: List[str]) -> str:
        """
        生成对话摘要（Conversation Summary）
        """
        conv_str = ""
        for turn, (user, ai) in key_conversations:
            conv_str += f"\n  第{turn}轮:\n    用户: {user[:40]}...\n    AI: {ai[:40]}...\n"
        
        issue_str = "\n".join([f"  * {issue}" for issue in issues_found])
        sug_str = "\n".join([f"  * {suggestion}" for suggestion in improvement_suggestions])
        
        return f"""
======================================================================
【深度思考交付物 - 对话摘要】
======================================================================
【摘要范围】
  第{turn_range[0]}轮 ~ 第{turn_range[1]}轮

【关键对话回顾】{conv_str}

【发现的问题】
{issue_str}

【改进建议】
{sug_str}
======================================================================
"""


# 全局单例
_template_system: Optional[DeliverableTemplateSystem] = None


def get_template_system() -> DeliverableTemplateSystem:
    """获取交付物模板系统"""
    global _template_system
    if _template_system is None:
        _template_system = DeliverableTemplateSystem()
    return _template_system

