"""
ELR-SELLM 语义锚点生成器（SemanticAnchorGenerator）
Layer 1 语义孵化层核心组件

职责：
1. 将外部模型（深度语义引擎/ERNIE）的输出转化为结构化语义种子
2. 提取三类锚点：词-操作映射、句式模板、实体关系
3. 为每个锚点添加可审计标记（source/confidence/verification_count）
4. 扩展RL动作空间：外部锚点→REGISTER_NEW_WORD动作

设计原则：
- 锚点不是"复制"外部模型能力，而是提取可内源化的结构化知识
- 所有锚点带 source="external_engine" 标记
- 置信度阈值：词0.8、句式0.7、关系0.6
"""

import time
import uuid
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from collections import defaultdict

from .semantic_rl_space import SemanticAction, SemanticEnvironment


@dataclass
class SemanticAnchor:
    """语义锚点 - 可内源化的结构化语义种子"""
    anchor_id: str
    trigger: str                  # 触发词/模式
    type: str                     # "word_operation" / "sentence_template" / "entity_relation"
    operation: str = ""           # 对应的操作（如 "add", "compare"）
    operation_sequence: list = field(default_factory=list)  # 句式模板的操作序列
    slot_positions: list = field(default_factory=list)      # 句式模板的槽位
    context_pattern: str = ""     # 上下文模式
    confidence: float = 0.0       # 外部引擎置信度
    source: str = "external_engine"  # 来源标记
    verification_count: int = 0   # 验证次数
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "anchor_id": self.anchor_id,
            "trigger": self.trigger,
            "type": self.type,
            "operation": self.operation,
            "operation_sequence": self.operation_sequence,
            "slot_positions": self.slot_positions,
            "context_pattern": self.context_pattern,
            "confidence": round(self.confidence, 4),
            "source": self.source,
            "verification_count": self.verification_count
        }


class SemanticAnchorGenerator:
    """
    语义锚点生成器
    
    将外部引擎的输出转化为可内源化的结构化语义种子。
    这些种子后续可以被规律抽取管线消化吸收。
    
    集成方式：
    - external_engine: 现有的深度语义引擎（deep_semantic_engine 或 QwenLoRATrainer）
    - environment: 语义强化学习环境（用于注册新词）
    """
    
    # 置信度阈值
    WORD_CONFIDENCE_THRESHOLD = 0.8
    TEMPLATE_CONFIDENCE_THRESHOLD = 0.7
    RELATION_CONFIDENCE_THRESHOLD = 0.6
    
    # 操作映射表（将外部引擎的分析结果映射到内部操作）
    OPERATION_MAP = {
        "加": "add", "加上": "add", "加上去": "add", "相加": "add", "求和": "add",
        "减": "subtract", "减去": "subtract", "相减": "subtract", "差": "subtract",
        "乘": "multiply", "相乘": "multiply", "乘以": "multiply",
        "除": "divide", "除以": "divide", "相除": "divide",
        "等于": "equal", "是": "assign", "设为": "set", "定义": "define",
        "大于": "greater_than", "小于": "less_than", "不等于": "not_equal",
        "如果": "if", "那么": "then", "否则": "else",
        "并且": "and", "或者": "or", "不是": "not",
        "所有": "forall", "存在": "exists", "每个": "each", "有些": "some",
        "请": "request", "帮": "help", "算": "calculate", "求": "solve",
        "比较": "compare", "属于": "belong", "包含": "contain", "位于": "locate",
    }
    
    # 句式模板库（从外部引擎提取的结构）
    SENTENCE_TEMPLATES = {
        "如果...那么...": {"operations": ["if", "then"], "slots": [0, 2]},
        "如果...那么...否则...": {"operations": ["if", "then", "else"], "slots": [0, 2, 4]},
        "请帮我...": {"operations": ["request", "help"], "slots": [2]},
        "帮我算...": {"operations": ["help", "calculate"], "slots": [2]},
        "比较...和...": {"operations": ["compare"], "slots": [1, 3]},
        "...等于...": {"operations": ["equal"], "slots": [0, 2]},
        "...大于...": {"operations": ["greater_than"], "slots": [0, 2]},
        "...小于...": {"operations": ["less_than"], "slots": [0, 2]},
    }
    
    def __init__(self, external_engine=None, environment: SemanticEnvironment = None):
        """
        Args:
            external_engine: 外部深度语义引擎实例
                - 优先使用 QwenLoRATrainer 已加载的模型
                - 降级使用 deep_semantic_engine
            environment: 语义强化学习环境
        """
        self.engine = external_engine
        self.env = environment or SemanticEnvironment()
        self.anchor_db: Dict[str, SemanticAnchor] = {}  # 锚点数据库
        self._anchor_counter = 0
    
    def _gen_anchor_id(self) -> str:
        """生成锚点ID"""
        self._anchor_counter += 1
        return f"anchor_{self._anchor_counter:04d}"
    
    def generate_anchors(self, utterance: str, context: dict = None) -> List[SemanticAnchor]:
        """
        从用户输入生成语义锚点
        
        输入：用户话语 + 上下文
        输出：结构化语义锚点列表
        
        流程：
        1. 尝试调用外部引擎进行深度语义理解
        2. 如果外部引擎不可用，使用内置规则提取
        3. 提取词-操作映射（置信度 > 0.8）
        4. 提取句式模板（置信度 > 0.7）
        5. 提取实体关系（置信度 > 0.6）
        6. 去重并存入数据库
        """
        anchors = []
        
        # 尝试外部引擎
        if self.engine is not None:
            try:
                external_result = self._call_external_engine(utterance, context)
                anchors = self._extract_anchors_from_external(external_result, utterance)
            except Exception as e:
                # 外部引擎失败，降级到规则提取
                anchors = self._extract_anchors_by_rules(utterance)
        else:
            # 无外部引擎，使用规则提取
            anchors = self._extract_anchors_by_rules(utterance)
        
        # 去重并存入数据库
        for anchor in anchors:
            self._store_anchor(anchor)
        
        return anchors
    
    def _call_external_engine(self, utterance: str, context: dict) -> dict:
        """
        调用外部引擎进行深度语义理解
        
        返回结构化结果，包含：
        - token_analysis: 词级分析
        - sentence_structures: 句式结构
        - entity_relations: 实体关系
        - confidence: 整体置信度
        """
        # 如果引擎有 deep_understand 方法
        if hasattr(self.engine, 'deep_understand'):
            return self.engine.deep_understand(utterance, context or {})
        
        # 如果引擎是 ERNIEEncoder 或类似结构
        if hasattr(self.engine, 'encode'):
            # 使用编码器获取语义表示
            encoded = self.engine.encode(utterance)
            return {
                "token_analysis": self._analyze_tokens_from_encoded(utterance, encoded),
                "sentence_structures": [],
                "entity_relations": [],
                "confidence": 0.8
            }
        
        # 降级：返回空结果
        return {"token_analysis": [], "sentence_structures": [], "entity_relations": [], "confidence": 0.0}
    
    def _analyze_tokens_from_encoded(self, utterance: str, encoded) -> list:
        """从编码结果分析词级信息"""
        from .token_system import ELR_Tokenizer
        tokenizer = ELR_Tokenizer()
        tokens = tokenizer._preprocess(utterance)
        
        results = []
        for token in tokens:
            operation = self.OPERATION_MAP.get(token, "")
            if operation:
                results.append({
                    "text": token,
                    "inferred_operation": operation,
                    "confidence": 0.85,
                    "surrounding_pattern": ""
                })
        return results
    
    def _extract_anchors_from_external(self, external_result: dict, 
                                        utterance: str) -> List[SemanticAnchor]:
        """从外部引擎结果提取锚点"""
        anchors = []
        
        # 提取词-操作映射
        for token_info in external_result.get("token_analysis", []):
            confidence = token_info.get("confidence", 0)
            if confidence > self.WORD_CONFIDENCE_THRESHOLD:
                anchor = self._create_word_anchor(token_info)
                if anchor:
                    anchors.append(anchor)
        
        # 提取句式模板
        for structure in external_result.get("sentence_structures", []):
            confidence = structure.get("confidence", 0)
            if confidence > self.TEMPLATE_CONFIDENCE_THRESHOLD:
                anchor = self._create_template_anchor(structure)
                if anchor:
                    anchors.append(anchor)
        
        # 提取实体关系
        for relation in external_result.get("entity_relations", []):
            confidence = relation.get("confidence", 0)
            if confidence > self.RELATION_CONFIDENCE_THRESHOLD:
                anchor = self._create_relation_anchor(relation)
                if anchor:
                    anchors.append(anchor)
        
        return anchors
    
    def _extract_anchors_by_rules(self, utterance: str) -> List[SemanticAnchor]:
        """
        规则提取锚点（无外部引擎时的降级策略）
        
        使用内置的操作映射表和句式模板库
        """
        from .token_system import ELR_Tokenizer
        tokenizer = ELR_Tokenizer()
        tokens = tokenizer._preprocess(utterance)
        
        anchors = []
        
        # 词-操作映射
        for token in tokens:
            if token in self.OPERATION_MAP:
                operation = self.OPERATION_MAP[token]
                anchor = SemanticAnchor(
                    anchor_id=self._gen_anchor_id(),
                    trigger=token,
                    type="word_operation",
                    operation=operation,
                    confidence=0.85,  # 规则提取的默认置信度
                    source="rule_based"
                )
                anchors.append(anchor)
        
        # 句式模板匹配
        for pattern, template_info in self.SENTENCE_TEMPLATES.items():
            # 简化的模式匹配
            pattern_parts = pattern.split("...")
            if len(pattern_parts) >= 2:
                # 检查utterance是否匹配此模式
                if all(part in utterance for part in pattern_parts if part.strip()):
                    anchor = SemanticAnchor(
                        anchor_id=self._gen_anchor_id(),
                        trigger=pattern,
                        type="sentence_template",
                        operation_sequence=template_info["operations"],
                        slot_positions=template_info["slots"],
                        confidence=0.75,
                        source="rule_based"
                    )
                    anchors.append(anchor)
        
        # 实体关系提取（简化版）
        relations = self._extract_relations(tokens)
        for rel in relations:
            anchor = SemanticAnchor(
                anchor_id=self._gen_anchor_id(),
                trigger=f"{rel['subject']}-{rel['relation']}-{rel['object']}",
                type="entity_relation",
                operation=rel["relation"],
                confidence=0.65,
                source="rule_based"
            )
            anchors.append(anchor)
        
        return anchors
    
    def _extract_relations(self, tokens: list) -> list:
        """从token序列中提取简化的实体关系"""
        relations = []
        for i, token in enumerate(tokens):
            if token in ("属于", "包含", "位于"):
                if i > 0 and i < len(tokens) - 1:
                    relations.append({
                        "subject": tokens[i-1],
                        "relation": self.OPERATION_MAP.get(token, token),
                        "object": tokens[i+1]
                    })
        return relations
    
    def _create_word_anchor(self, token_info: dict) -> Optional[SemanticAnchor]:
        """创建词-操作映射锚点"""
        text = token_info.get("text", "")
        operation = token_info.get("inferred_operation", "")
        
        if not text or not operation:
            return None
        
        return SemanticAnchor(
            anchor_id=self._gen_anchor_id(),
            trigger=text,
            type="word_operation",
            operation=operation,
            context_pattern=token_info.get("surrounding_pattern", ""),
            confidence=token_info.get("confidence", 0.8),
            source="external_engine"
        )
    
    def _create_template_anchor(self, structure: dict) -> Optional[SemanticAnchor]:
        """创建句式模板锚点"""
        pattern = structure.get("pattern", "")
        if not pattern:
            return None
        
        return SemanticAnchor(
            anchor_id=self._gen_anchor_id(),
            trigger=pattern,
            type="sentence_template",
            operation_sequence=structure.get("operations", []),
            slot_positions=structure.get("slots", []),
            confidence=structure.get("confidence", 0.7),
            source="external_engine"
        )
    
    def _create_relation_anchor(self, relation: dict) -> Optional[SemanticAnchor]:
        """创建实体关系锚点"""
        subject = relation.get("subject", "")
        rel = relation.get("relation", "")
        obj = relation.get("object", "")
        
        if not subject or not rel:
            return None
        
        return SemanticAnchor(
            anchor_id=self._gen_anchor_id(),
            trigger=f"{subject}-{rel}-{obj}",
            type="entity_relation",
            operation=rel,
            confidence=relation.get("confidence", 0.6),
            source="external_engine"
        )
    
    def _store_anchor(self, anchor: SemanticAnchor):
        """存储锚点到数据库（去重）"""
        if anchor.trigger not in self.anchor_db:
            self.anchor_db[anchor.trigger] = anchor
        else:
            # 已存在，更新置信度（取较高值）
            existing = self.anchor_db[anchor.trigger]
            if anchor.confidence > existing.confidence:
                existing.confidence = anchor.confidence
                existing.operation = anchor.operation
    
    def get_anchor(self, trigger: str) -> Optional[SemanticAnchor]:
        """获取已存储的锚点"""
        return self.anchor_db.get(trigger)
    
    def export_anchors(self) -> List[dict]:
        """导出所有锚点（供规律抽取管线使用）"""
        return [anchor.to_dict() for anchor in self.anchor_db.values()]
    
    def export_for_registration(self) -> List[dict]:
        """
        导出锚点供语义建构引擎注册
        
        只导出词-操作映射类型，且置信度>0.6的锚点
        """
        result = []
        for anchor in self.anchor_db.values():
            if anchor.type == "word_operation" and anchor.confidence > 0.6:
                result.append({
                    "word": anchor.trigger,
                    "operation": anchor.operation,
                    "confidence": anchor.confidence,
                    "source": anchor.source
                })
        return result
    
    def get_stats(self) -> dict:
        """获取锚点数据库统计"""
        type_counts = defaultdict(int)
        for anchor in self.anchor_db.values():
            type_counts[anchor.type] += 1
        
        return {
            "total_anchors": len(self.anchor_db),
            "by_type": dict(type_counts),
            "avg_confidence": sum(a.confidence for a in self.anchor_db.values()) / max(len(self.anchor_db), 1)
        }
