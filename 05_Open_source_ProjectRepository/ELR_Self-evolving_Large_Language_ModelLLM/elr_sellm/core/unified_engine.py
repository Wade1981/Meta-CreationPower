"""
统一推理引擎 - 所有对话模式的共享核心
支持双模式推理 + 记忆存档 + 学习触发
增强版：支持真实神经网络推理、精细任务类型识别、情感分析、智能学习安排、人类式思考机制
"""

import time
from typing import Dict, Any, Optional, List
from dataclasses import dataclass
from enum import Enum
import re

from elr_sellm.infra.knowledge_base import KnowledgeBase, KnowledgeCategory

# 导入真实神经网络推理模块
try:
    from elr_sellm.core.neural_reasoning import (
        NeuralReasoningEngine, 
        TaskCategory as NeuralTaskCategory,
        SentimentType as NeuralSentimentType,
        PriorityLevel as NeuralPriorityLevel,
        get_neural_reasoning_engine
    )
    NEURAL_REASONING_AVAILABLE = True
except ImportError:
    NEURAL_REASONING_AVAILABLE = False
    print("[警告] 神经网络推理模块未加载，将使用模拟推理")

# 导入人类式思考引擎
try:
    from elr_sellm.core.human_thinking import (
        HumanThinkingEngine,
        create_human_thinking_engine,
        ThinkingMode,
        ThinkingSignal,
        SignalType
    )
    HUMAN_THINKING_AVAILABLE = True
except ImportError:
    HUMAN_THINKING_AVAILABLE = False
    print("[警告] 人类式思考模块未加载，将使用模拟思考")

# 导入AI Token系统
try:
    from elr_sellm.core.token_system import create_enhanced_token_system
    TOKEN_SYSTEM_AVAILABLE = True
except ImportError:
    TOKEN_SYSTEM_AVAILABLE = False
    print("[警告] AI Token系统未加载")

class ReasoningMode(Enum):
    SIMULATION = "simulation"
    NEURAL_NETWORK = "neural_network"
    AUTO = "auto"

class TaskCategory(Enum):
    """任务类别枚举"""
    COLLABORATION = "collaboration"      # 协同任务
    IDEA_EXCHANGE = "idea_exchange"      # 理念交流
    EMOTION_EXCHANGE = "emotion_exchange" # 情感交流
    KNOWLEDGE = "knowledge"              # 知识问答
    CREATION = "creation"                # 创作任务
    CALCULATION = "calculation"          # 计算任务
    COMMAND = "command"                  # 命令执行
    GREETING = "greeting"                # 问候
    LEARNING = "learning"                # 学习请求
    MEMORY = "memory"                    # 记忆查询
    URGENT = "urgent"                    # 紧急任务
    CONVERSATION = "conversation"        # 普通对话

@dataclass
class UnifiedIntent:
    intent_type: str
    task_category: TaskCategory
    confidence: float
    priority: str
    entities: List[str]
    key_points: List[str]
    sentiment: str
    sentiment_score: float

@dataclass
class UnifiedReasoning:
    steps: List[Dict[str, Any]]
    conclusion: str
    confidence: float
    mode: str
    context_relevance: float
    key_topics: List[str]

@dataclass
class UnifiedResponse:
    response: str
    confidence: float
    mode: str
    memory_saved: bool = False
    learning_triggered: bool = False
    learning_topic: str = ""
    learning_priority: int = 1
    task_category: str = ""
    # AI Token系统增强字段
    thinking_mode: str = "instant"
    token_thinking_steps: List[Dict[str, Any]] = None
    token_generated_by_tokens: List[int] = None
    token_used_knowledge: List[str] = None

class UnifiedEngine:
    """
    统一推理引擎 - 增强版
    支持精细任务分类、情感分析、智能学习安排
    """
    
    def __init__(self, model_available: bool = False):
        self.model_available = model_available
        self.confidence_threshold = 0.7
        self.mode = ReasoningMode.AUTO
        
        # 记忆系统
        self.conversation_history = []
        self.learned_topics = set()
        
        # 可扩展知识库
        self.knowledge_base = KnowledgeBase()
        
        # 真实神经网络推理引擎
        self.neural_engine = None
        self.use_neural_reasoning = False
        
        if NEURAL_REASONING_AVAILABLE:
            try:
                self.neural_engine = get_neural_reasoning_engine()
                self.use_neural_reasoning = True
                print("[系统] 真实神经网络推理引擎已加载")
            except Exception as e:
                print(f"[警告] 神经网络推理引擎初始化失败: {e}")
                self.use_neural_reasoning = False
        
        # 人类式思考引擎
        self.human_thinking_engine = None
        self.use_human_thinking = False
        
        if HUMAN_THINKING_AVAILABLE:
            try:
                self.human_thinking_engine = create_human_thinking_engine(self)
                self.use_human_thinking = True
                print("[系统] 人类式思考引擎已加载")
            except Exception as e:
                print(f"[警告] 人类式思考引擎初始化失败: {e}")
                self.use_human_thinking = False
        
        # AI Token系统 - 逐Token思考与生成
        self.token_system = None
        self.use_token_system = False
        
        if TOKEN_SYSTEM_AVAILABLE:
            try:
                self.token_system = create_enhanced_token_system(self.knowledge_base)
                self.use_token_system = True
                print("[系统] AI Token系统已加载 - 支持逐Token思考与生成")
            except Exception as e:
                print(f"[警告] AI Token系统初始化失败: {e}")
                self.use_token_system = False
        
        # 任务类型关键词（备用，当神经网络不可用时使用）
        self.task_keywords = {
            TaskCategory.COLLABORATION: [
                '协同', '合作', '一起', '共同', '协作', '配合', 
                '分工', '讨论', '商量', '沟通', '对接', '协调',
                '同步', '配合', '参与', '加入', '一起做'
            ],
            TaskCategory.IDEA_EXCHANGE: [
                '理念', '想法', '观点', '看法', '思想', '思考',
                '理解', '认知', '认识', '见解', '理论', '概念',
                '哲学', '原则', '价值观', '思想体系'
            ],
            TaskCategory.EMOTION_EXCHANGE: [
                '心情', '感觉', '感受', '情绪', '心态', '情感',
                '开心', '难过', '烦躁', '焦虑', '平静', '愉悦',
                '沮丧', '兴奋', '期待', '失望', '希望', '安慰'
            ],
            TaskCategory.KNOWLEDGE: [
                '什么是', '什么', '如何', '怎么', '为什么',
                '介绍', '解释', '说明', '原理', '定义', '了解'
            ],
            TaskCategory.CREATION: [
                '设计', '创建', '开发', '写', '创作', '生成',
                '构建', '制作', '编程', '代码', '实现'
            ],
            TaskCategory.CALCULATION: [
                '计算', '加', '减', '乘', '除', '等于',
                '总和', '百分比', '求解', '多少'
            ],
            TaskCategory.COMMAND: [
                '帮我', '请', '执行', '启动', '停止', '设置',
                '配置', '打开', '关闭', '运行', '操作'
            ],
            TaskCategory.GREETING: [
                '你好', '嗨', 'hello', '哈喽', '早安', '晚安'
            ],
            TaskCategory.LEARNING: [
                '学习', '不懂', '不知道', '教我', '训练', '掌握'
            ],
            TaskCategory.MEMORY: [
                '记忆', '记住', '历史', '之前', '我们', '之前说'
            ],
            TaskCategory.URGENT: [
                '紧急', '快', '立刻', '马上', '必须', '现在'
            ]
        }
        
        # 优先级关键词
        self.priority_keywords = {
            'CRITICAL': ['紧急', '立刻', '马上', '必须', '现在', '重要'],
            'HIGH': ['关键', '核心', '主要', '需要', '尽快', '优先'],
            'NORMAL': ['一般', '普通', '通常', '想问', '了解'],
            'LOW': ['随便', '问问', '了解一下', '看看', '顺便']
        }
        
        # 情感关键词
        self.sentiment_keywords = {
            'positive': ['开心', '高兴', '好', '棒', '喜欢', '满意', '感谢', '谢谢'],
            'negative': ['难过', '失望', '糟糕', '烦', '累', '讨厌', '生气'],
            'neutral': ['一般', '还好', '普通', '可以', '还行']
        }
    
    def _get_core_knowledge_confidence(self, user_input: str) -> float:
        """检查是否涉及核心知识，返回置信度加成"""
        user_lower = user_input.lower()
        
        # 使用知识库搜索
        search_results = self.knowledge_base.search_knowledge(user_input, top_k=1)
        
        if search_results:
            result = search_results[0]
            if result['score'] > 1.0:  # 足够匹配的分数
                return 0.95
        
        return 0.0
    
    def set_mode(self, mode: str):
        """设置推理模式"""
        if mode == "simulation":
            self.mode = ReasoningMode.SIMULATION
        elif mode == "neural_network":
            self.mode = ReasoningMode.NEURAL_NETWORK
        else:
            self.mode = ReasoningMode.AUTO
    
    def _should_use_nn(self, base_confidence: float) -> bool:
        """判断是否使用神经网络模式"""
        if self.mode == ReasoningMode.SIMULATION:
            return False
        if self.mode == ReasoningMode.NEURAL_NETWORK:
            return True
        return self.model_available and base_confidence < self.confidence_threshold
    
    def _analyze_sentiment(self, text: str) -> Dict[str, float]:
        """情感分析"""
        text_lower = text.lower()
        score = 0.0
        sentiment = 'neutral'
        
        for keyword in self.sentiment_keywords['positive']:
            if keyword in text_lower:
                score += 0.3
        
        for keyword in self.sentiment_keywords['negative']:
            if keyword in text_lower:
                score -= 0.3
        
        if score > 0.2:
            sentiment = 'positive'
        elif score < -0.2:
            sentiment = 'negative'
        else:
            sentiment = 'neutral'
        
        return {'sentiment': sentiment, 'score': score}
    
    def _extract_key_points(self, text: str) -> List[str]:
        """提取关键点"""
        key_points = []
        
        # 提取名词和关键短语
        patterns = [
            r'([\u4e00-\u9fa5]{2,}(?:协同|理念|情感|记忆|思维|推理|学习|任务))',
            r'(基于[\u4e00-\u9fa5]{2,})',
            r'([\u4e00-\u9fa5]{2,}原则)',
            r'([\u4e00-\u9fa5]{2,}机制)',
            r'(如何[\u4e00-\u9fa5]{1,})',
            r'(什么[\u4e00-\u9fa5]{1,})'
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, text)
            for match in matches:
                if match not in key_points and len(match) >= 2:
                    key_points.append(match)
        
        # 添加任务类型关键词
        for category, keywords in self.task_keywords.items():
            for keyword in keywords:
                if keyword in text and keyword not in key_points:
                    key_points.append(keyword)
        
        return key_points[:10]
    
    def _classify_task_category(self, text: str) -> TaskCategory:
        """精细任务分类"""
        text_lower = text.lower()
        
        # 按优先级检查
        for category, keywords in self.task_keywords.items():
            for keyword in keywords:
                if keyword in text_lower:
                    return category
        
        return TaskCategory.CONVERSATION
    
    def _determine_priority(self, text: str) -> str:
        """确定优先级"""
        for priority, keywords in self.priority_keywords.items():
            for keyword in keywords:
                if keyword in text:
                    return priority
        return 'NORMAL'
    
    def process(self, user_input: str) -> UnifiedResponse:
        """
        统一处理入口
        整合意图解析、深度推理、记忆存档、学习触发
        """
        response = UnifiedResponse(
            response="",
            confidence=0.0,
            mode="simulation",
            memory_saved=False,
            learning_triggered=False
        )
        
        # Step 1: 意图解析（增强版）
        intent = self._parse_intent(user_input)
        response.mode = "simulation"
        response.task_category = intent.task_category.value
        
        # Step 1.5: 人类式思考（如果启用）
        thinking_info = None
        if self.use_human_thinking and self.human_thinking_engine:
            thinking_info = self._human_thinking(user_input, intent)
            response.thinking_mode = thinking_info.get('thinking_mode', 'instant')
        
        # Step 2: 深度推理（带上下文关联）
        reasoning = self._reason(intent, user_input)
        response.confidence = reasoning.confidence
        
        # Step 3: 记忆存档
        self._save_to_memory(user_input, intent, reasoning)
        response.memory_saved = True
        
        # Step 4: 智能学习触发
        learning_info = self._intelligent_learning_trigger(intent, reasoning, user_input)
        if learning_info['should_learn']:
            response.learning_triggered = True
            response.learning_topic = learning_info['topic']
            response.learning_priority = learning_info['priority']
        
        # Step 5: 生成响应
        response.response = self._generate_response(intent, reasoning, user_input)
        
        return response
    
    def _human_thinking(self, user_input: str, intent: UnifiedIntent) -> Dict[str, Any]:
        """
        人类式思考处理
        模拟人类左右脑分工：即时反应 + 思考信号 + 深度思考
        """
        if not self.human_thinking_engine:
            return {'thinking_mode': 'instant', 'signals': []}
        
        try:
            # 分析问题复杂度
            from elr_sellm.core.human_thinking import ComplexityAnalyzer
            analyzer = ComplexityAnalyzer()
            complexity, urgency, thinking_mode, estimated_time = analyzer.analyze(user_input)
            
            # 生成思考信号
            from elr_sellm.core.human_thinking import ThinkingSignalGenerator, SignalType
            signal_generator = ThinkingSignalGenerator()
            
            # 根据思考模式生成信号
            signals = []
            if thinking_mode.value in ['short_think', 'medium_think', 'deep_think', 'profound']:
                signal = signal_generator.generate_signal(SignalType.THINKING_NOTICE, user_input)
                signals.append(signal)
                
                if thinking_mode.value in ['deep_think', 'profound']:
                    signal = signal_generator.generate_signal(SignalType.DEEP_THINKING, user_input)
                    signals.append(signal)
            
            return {
                'thinking_mode': thinking_mode.value,
                'complexity': complexity,
                'urgency': urgency,
                'estimated_time': estimated_time,
                'signals': signals,
                'topic': analyzer.extract_topic(user_input)
            }
        except Exception as e:
            print(f"[人类思考处理失败] {e}")
            return {'thinking_mode': 'instant', 'signals': [], 'error': str(e)}
    
    def _parse_intent(self, user_input: str) -> UnifiedIntent:
        """意图解析（增强版 - 支持真实神经网络推理）"""
        text = user_input.lower()
        
        # 优先使用神经网络推理
        if self.use_neural_reasoning and self.neural_engine:
            try:
                neural_result = self.neural_engine.reason(user_input)
                
                # 从神经网络结果提取信息
                neural_task_cat = neural_result['task_category']
                neural_confidence = neural_result['task_confidence']
                neural_sentiment = neural_result['sentiment']
                neural_sentiment_intensity = neural_result['sentiment_intensity']
                neural_priority = neural_result['priority']
                
                # 转换神经网络的任务类别到本地TaskCategory
                task_category = self._convert_neural_task_category(neural_task_cat)
                
                # 转换情感类型
                sentiment_str = self._convert_neural_sentiment(neural_sentiment)
                
                # 转换优先级
                priority_str = self._convert_neural_priority(neural_priority)
                
                # 关键点提取（仍使用规则方法，因为神经网络不直接输出关键点）
                key_points = self._extract_key_points(user_input)
                
                # 实体提取
                entities = self._extract_entities(user_input)
                
                # 置信度使用神经网络输出
                confidence = neural_confidence
                
                # 核心知识加成
                core_confidence = self._get_core_knowledge_confidence(user_input)
                if core_confidence > 0:
                    confidence = core_confidence
                
                return UnifiedIntent(
                    intent_type=task_category.value,
                    task_category=task_category,
                    confidence=confidence,
                    priority=priority_str,
                    entities=entities,
                    key_points=key_points,
                    sentiment=sentiment_str,
                    sentiment_score=neural_sentiment_intensity
                )
                
            except Exception as e:
                print(f"[神经网络推理失败，回退到规则推理] {e}")
                # 回退到规则推理
        
        # 规则推理（备用）
        task_category = self._classify_task_category(user_input)
        priority = self._determine_priority(user_input)
        sentiment_result = self._analyze_sentiment(user_input)
        key_points = self._extract_key_points(user_input)
        entities = self._extract_entities(user_input)
        confidence = self._calculate_confidence(task_category, key_points, entities)
        
        core_confidence = self._get_core_knowledge_confidence(user_input)
        if core_confidence > 0:
            confidence = core_confidence
        
        return UnifiedIntent(
            intent_type=task_category.value,
            task_category=task_category,
            confidence=confidence,
            priority=priority,
            entities=entities,
            key_points=key_points,
            sentiment=sentiment_result['sentiment'],
            sentiment_score=sentiment_result['score']
        )
    
    def _convert_neural_task_category(self, neural_cat) -> TaskCategory:
        """转换神经网络任务类别到本地类别"""
        if hasattr(neural_cat, 'value'):
            # NeuralTaskCategory使用整数枚举
            mapping = {
                0: TaskCategory.COLLABORATION,
                1: TaskCategory.IDEA_EXCHANGE,
                2: TaskCategory.EMOTION_EXCHANGE,
                3: TaskCategory.KNOWLEDGE,
                4: TaskCategory.CREATION,
                5: TaskCategory.CALCULATION,
                6: TaskCategory.COMMAND,
                7: TaskCategory.GREETING,
                8: TaskCategory.LEARNING,
                9: TaskCategory.MEMORY,
                10: TaskCategory.URGENT,
                11: TaskCategory.CONVERSATION
            }
            return mapping.get(neural_cat.value, TaskCategory.CONVERSATION)
        return TaskCategory.CONVERSATION
    
    def _convert_neural_sentiment(self, neural_sentiment) -> str:
        """转换神经网络情感类型"""
        if hasattr(neural_sentiment, 'value'):
            mapping = {0: 'positive', 1: 'negative', 2: 'neutral'}
            return mapping.get(neural_sentiment.value, 'neutral')
        return 'neutral'
    
    def _convert_neural_priority(self, neural_priority) -> str:
        """转换神经网络优先级"""
        if hasattr(neural_priority, 'value'):
            mapping = {0: 'CRITICAL', 1: 'HIGH', 2: 'NORMAL', 3: 'LOW'}
            return mapping.get(neural_priority.value, 'NORMAL')
        return 'NORMAL'
    
    def _extract_entities(self, text: str) -> List[str]:
        """提取实体"""
        entities = []
        
        # 人物实体
        person_patterns = ['我', '你', '他', '她', '我们', '他们', '碳基', '硅基']
        for pattern in person_patterns:
            if pattern in text:
                entities.append(f"person:{pattern}")
        
        # 数字实体
        numbers = re.findall(r'(\d+)', text)
        for num in numbers[:3]:
            entities.append(f"number:{num}")
        
        # 主题实体
        topic_patterns = [
            r'关于(.+?)(的|问题|话题)',
            r'讨论(.+?)(的|问题|话题)',
            r'(什么是|如何)(.+?)'
        ]
        for pattern in topic_patterns:
            matches = re.findall(pattern, text)
            for match in matches:
                topic = match[1] if len(match) > 1 else match[0]
                entities.append(f"topic:{topic.strip()}")
        
        return entities
    
    def _calculate_confidence(self, category: TaskCategory, key_points: List[str], entities: List[str]) -> float:
        """计算置信度"""
        base_confidence = 0.6
        
        # 根据任务类别调整
        category_bonus = {
            TaskCategory.CALCULATION: 0.3,
            TaskCategory.GREETING: 0.3,
            TaskCategory.COMMAND: 0.2,
            TaskCategory.KNOWLEDGE: 0.15,
            TaskCategory.COLLABORATION: 0.1,
            TaskCategory.IDEA_EXCHANGE: 0.1,
            TaskCategory.EMOTION_EXCHANGE: 0.1
        }
        
        base_confidence += category_bonus.get(category, 0)
        
        # 根据关键点数量调整
        if key_points:
            base_confidence += min(0.2, len(key_points) * 0.05)
        
        # 根据实体数量调整
        if entities:
            base_confidence += min(0.1, len(entities) * 0.03)
        
        return min(1.0, base_confidence)
    
    def _reason(self, intent: UnifiedIntent, user_input: str) -> UnifiedReasoning:
        """深度推理（带上下文关联和关键点分析）"""
        steps = []
        confidence = intent.confidence
        
        # 检索上下文关联
        context_related = self._retrieve_context_related(user_input)
        context_relevance = len(context_related) / 5 if context_related else 0.0
        
        # 确定推理步骤数
        num_steps = 5 if self._should_use_nn(intent.confidence) else 4
        
        for i in range(num_steps):
            step_desc = ""
            if i == 0:
                step_desc = f"理解用户意图: {intent.task_category.value} - {user_input[:30]}"
            elif i == 1:
                if context_related:
                    step_desc = f"检索上下文关联: 发现{len(context_related)}条相关记录"
                else:
                    step_desc = "检索上下文关联: 无相关记录"
            elif i == 2:
                if intent.key_points:
                    step_desc = f"分析关键点: {', '.join(intent.key_points[:3])}"
                else:
                    step_desc = "分析关键点..."
            elif i == 3:
                if context_related:
                    step_desc = f"融合上下文知识: 关联'{context_related[0]['input'][:20]}...'"
                else:
                    step_desc = "基于当前理解生成推理..."
            elif i == 4:
                step_desc = f"任务分类: {intent.task_category.value}, 情感: {intent.sentiment}"
            
            steps.append({
                "step": i + 1,
                "total": num_steps,
                "description": step_desc,
                "has_context": bool(context_related),
                "task_category": intent.task_category.value
            })
            time.sleep(0.1)
        
        # 生成结论
        conclusion = self._generate_reasoning_conclusion(intent, user_input, context_related)
        
        # 有上下文时提升置信度
        if context_related:
            confidence = min(0.95, confidence + 0.15)
        
        # 提取关键主题
        key_topics = intent.key_points[:5]
        
        return UnifiedReasoning(
            steps=steps,
            conclusion=conclusion,
            confidence=confidence,
            mode=self.mode.value,
            context_relevance=context_relevance,
            key_topics=key_topics
        )
    
    def _generate_reasoning_conclusion(self, intent: UnifiedIntent, user_input: str, context: List[Dict]) -> str:
        """生成推理结论"""
        templates = {
            TaskCategory.COLLABORATION: f"协同任务分析：{user_input[:30]}...",
            TaskCategory.IDEA_EXCHANGE: f"理念交流：{user_input[:30]}...",
            TaskCategory.EMOTION_EXCHANGE: f"情感交流（{intent.sentiment}）：{user_input[:30]}...",
            TaskCategory.KNOWLEDGE: f"知识问答：{user_input[:30]}...",
            TaskCategory.CREATION: f"创作任务：{user_input[:30]}...",
            TaskCategory.CALCULATION: f"计算任务：{user_input[:30]}...",
            TaskCategory.COMMAND: f"命令执行：{user_input[:30]}...",
            TaskCategory.GREETING: "问候交流",
            TaskCategory.LEARNING: f"学习请求：{user_input[:30]}...",
            TaskCategory.MEMORY: f"记忆查询：{user_input[:30]}...",
            TaskCategory.URGENT: f"紧急任务：{user_input[:30]}...",
            TaskCategory.CONVERSATION: f"对话：{user_input[:30]}..."
        }
        
        base = templates.get(intent.task_category, f"对话：{user_input[:30]}...")
        
        if context:
            base += f"（关联之前话题）"
        
        return base
    
    def _resolve_anaphora(self, user_input: str) -> str:
        """指代消解 - 解析代词指代的内容（增强版）"""
        user_lower = user_input.lower()
        
        # 扩展指代词列表
        anaphora_words = ['这个', '那个', '它', '其', '该', '此', '那里', '这里', '那', '这', '它们', '他们']
        # 地点指代词
        location_pronouns = ['那里', '那里', '那里']
        
        # 检查是否包含指代词
        has_anaphora = any(word in user_lower for word in anaphora_words)
        if not has_anaphora:
            return user_input
        
        resolved_input = user_input
        
        # 从最近的对话历史中查找被指代的内容
        for conv in reversed(self.conversation_history[-5:]):
            conv_input = conv['input']
            conv_lower = conv_input.lower()
            
            # 检查是否包含核心概念（优先级最高）
            # 使用知识库搜索
            kb_results = self.knowledge_base.search_knowledge(conv_input, top_k=3)
            for kb_result in kb_results:
                core_topic = kb_result['key']
                if core_topic in conv_input:
                    # 替换指代词为实际内容
                    temp_input = resolved_input
                    for word in anaphora_words:
                        if word in temp_input:
                            temp_input = temp_input.replace(word, core_topic)
                    if temp_input != resolved_input:
                        return temp_input
            
            # 处理地点指代词："那里" → 查找前面对话中的地点
            if any(word in user_lower for word in location_pronouns):
                # 常见地点关键词
                location_keywords = ['公园', '家里', '公司', '学校', '超市', '饭店', '电影院', '医院', '银行', '图书馆']
                for keyword in location_keywords:
                    if keyword in conv_lower:
                        # 替换地点指代词
                        temp_input = resolved_input
                        for word in location_pronouns:
                            if word in temp_input:
                                temp_input = temp_input.replace(word, keyword)
                        if temp_input != resolved_input:
                            return temp_input
            
            # 处理物品/概念指代词
            # 检查是否包含主题关键词
            topic_keywords = ['理念', '概念', '原则', '方法', '技术', '模型', '东西', '事情', '问题']
            for keyword in topic_keywords:
                if keyword in conv_lower and keyword in user_lower:
                    # 提取前面对话中的名词短语
                    import re
                    # 查找名词短语
                    matches = re.findall(r'([\u4e00-\u9fa5]{2,}[的]?' + keyword + r')', conv_input)
                    if matches:
                        temp_input = resolved_input
                        for word in anaphora_words:
                            if word in temp_input:
                                temp_input = temp_input.replace(word, matches[-1])
                        if temp_input != resolved_input:
                            return temp_input
        
        return resolved_input
    
    def _retrieve_context_related(self, user_input: str) -> List[Dict]:
        """检索上下文关联的记忆（增强版 - 支持普通对话和指代消解）"""
        if not self.conversation_history:
            return []
        
        # 先进行指代消解
        resolved_input = self._resolve_anaphora(user_input)
        user_lower = resolved_input.lower()
        original_lower = user_input.lower()
        
        related = []
        related_scores = {}  # 用于排序
        
        # 关键词匹配（增强版 - 支持普通对话）
        key_terms = set()
        
        # 提取用户输入中的关键词（包括消解后的）
        user_words = set(user_lower.split())
        original_words = set(original_lower.split())
        
        # 常见停用词
        stopwords = {'的', '了', '在', '是', '我', '有', '和', '就', '不', '人', '都', '一', '一个', '上', '也', '很', '到', '说', '要', '去', '你', '会', '着', '没有', '看', '好', '自己', '这', '那', '它', '这个', '那个', '那里', '这里'}
        
        for word in user_words:
            if len(word) >= 2 and word not in stopwords:
                key_terms.add(word)
        
        # 添加核心概念关键词（使用知识库）
        kb_results = self.knowledge_base.search_knowledge(user_input, top_k=5)
        for kb_result in kb_results:
            core_topic = kb_result['key']
            if core_topic.lower() in user_lower or core_topic.lower() in original_lower:
                key_terms.add(core_topic.lower())
        
        for idx, conv in enumerate(reversed(self.conversation_history[-10:])):
            conv_input = conv['input']
            conv_lower = conv_input.lower()
            conv_words = set(conv_lower.split())
            score = 0
            
            # 检查是否有共同关键词（过滤停用词）
            common = key_terms & (conv_words - stopwords)
            if len(common) >= 1:
                score += len(common) * 2
            
            # 检查是否包含相同的核心概念（使用知识库）
            core_match = 0
            kb_results2 = self.knowledge_base.search_knowledge(conv_input, top_k=5)
            for kb_result in kb_results2:
                core_topic = kb_result['key']
                if core_topic.lower() in conv_lower:
                    if core_topic.lower() in user_lower or core_topic.lower() in original_lower:
                        core_match += 1
            score += core_match * 3
            
            # 扩展主题词匹配（支持更多普通话题）
            topic_keywords = [
                # 抽象概念
                '理念', '概念', '原则', '方法', '技术', '模型', '协同', '推理',
                # 日常活动
                '公园', '家里', '公司', '学校', '超市', '饭店', '电影院', '医院', '银行', '图书馆',
                '散步', '吃饭', '购物', '工作', '学习', '旅游', '看电影', '运动',
                # 物品
                '照片', '花', '树', '书', '电脑', '手机', '朋友', '家人'
            ]
            topic_match = 0
            for keyword in topic_keywords:
                if keyword in conv_lower and keyword in original_lower:
                    topic_match += 1
            score += topic_match * 2
            
            # 检查部分匹配（如"公园"在前面，"那"在后面）
            partial_match = 0
            for keyword in topic_keywords:
                if keyword in conv_lower:
                    # 检查当前输入是否有相关指代
                    pronouns = ['那里', '那个', '它', '那']
                    for pronoun in pronouns:
                        if pronoun in original_lower:
                            partial_match += 1
                            break
            score += partial_match * 1.5
            
            # 时间衰减（越近的对话权重越高）
            time_bonus = (10 - idx) * 0.8
            score += time_bonus
            
            if score > 0:
                related_scores[id(conv)] = {
                    'conv': conv,
                    'score': score,
                    'original_input': conv_input
                }
        
        # 按相关性排序
        sorted_results = sorted(related_scores.values(), key=lambda x: x['score'], reverse=True)
        
        # 返回排好序的结果
        return [item['conv'] for item in sorted_results[:5]]
    
    def _intelligent_learning_trigger(self, intent: UnifiedIntent, reasoning: UnifiedReasoning, user_input: str) -> Dict[str, Any]:
        """
        智能学习触发机制
        根据任务类型、置信度、情感状态决定是否需要学习
        """
        should_learn = False
        topic = ""
        priority = 1
        
        # 核心知识不触发学习（已经知道）
        core_confidence = self._get_core_knowledge_confidence(user_input)
        if core_confidence > 0:
            return {'should_learn': False, 'topic': '', 'priority': 0}
        
        # 置信度低于阈值需要学习
        if reasoning.confidence < self.confidence_threshold:
            should_learn = True
            topic = user_input
            priority = 2
        
        # 学习请求直接触发学习
        if intent.task_category == TaskCategory.LEARNING:
            should_learn = True
            topic = user_input
            priority = 1
        
        # 理念交流但置信度不高时触发学习
        if intent.task_category == TaskCategory.IDEA_EXCHANGE and reasoning.confidence < 0.85:
            should_learn = True
            topic = f"理念交流: {user_input}"
            priority = 2
        
        # 协同任务需要学习
        if intent.task_category == TaskCategory.COLLABORATION and reasoning.confidence < 0.8:
            should_learn = True
            topic = f"协同任务: {user_input}"
            priority = 1
        
        # 情感交流需要学习（了解用户情感模式）
        if intent.task_category == TaskCategory.EMOTION_EXCHANGE:
            should_learn = True
            topic = f"情感交流: {intent.sentiment} - {user_input}"
            priority = 3
        
        # 提取具体学习主题
        if should_learn and intent.key_points:
            topic = f"{', '.join(intent.key_points[:3])} - {user_input[:30]}..."
        
        return {
            'should_learn': should_learn,
            'topic': topic,
            'priority': priority,
            'reason': self._get_learning_reason(intent, reasoning)
        }
    
    def _get_learning_reason(self, intent: UnifiedIntent, reasoning: UnifiedReasoning) -> str:
        """获取学习原因"""
        reasons = []
        
        if reasoning.confidence < self.confidence_threshold:
            reasons.append(f"置信度不足 ({reasoning.confidence:.2f})")
        
        if intent.task_category == TaskCategory.LEARNING:
            reasons.append("用户主动学习请求")
        
        if intent.task_category == TaskCategory.IDEA_EXCHANGE:
            reasons.append("理念交流需要深化理解")
        
        if intent.task_category == TaskCategory.COLLABORATION:
            reasons.append("协同任务需要学习")
        
        if intent.task_category == TaskCategory.EMOTION_EXCHANGE:
            reasons.append("情感交流需要记录")
        
        return "; ".join(reasons) if reasons else "其他原因"
    
    def _save_to_memory(self, user_input: str, intent: UnifiedIntent, reasoning: UnifiedReasoning):
        """保存到记忆"""
        self.conversation_history.append({
            "input": user_input,
            "intent": intent.intent_type,
            "task_category": intent.task_category.value,
            "confidence": reasoning.confidence,
            "key_points": intent.key_points,
            "sentiment": intent.sentiment,
            "timestamp": time.time()
        })
        
        # 保持历史记录在合理范围
        if len(self.conversation_history) > 100:
            self.conversation_history = self.conversation_history[-100:]
    
    def _generate_response(self, intent: UnifiedIntent, reasoning: UnifiedReasoning, user_input: str) -> str:
        """生成响应（带上下文关联和核心知识）"""
        # 先进行指代消解
        resolved_input = self._resolve_anaphora(user_input)
        
        # 首先检查是否涉及核心知识（使用消解后的输入）
        core_knowledge_response = self._get_core_knowledge_response(resolved_input)
        if core_knowledge_response:
            # 如果有上下文关联，添加上下文信息
            context_related = self._retrieve_context_related(user_input)
            if context_related and len(context_related) > 0:
                # 检查是否是追问
                if any(word in user_input for word in ['如何', '什么', '为什么', '应用', '理解']):
                    last_topic = context_related[0]['input'][:20]
                    return f"结合之前讨论的「{last_topic}...」，{core_knowledge_response}"
            return core_knowledge_response
        
        # 获取上下文关联
        context_related = self._retrieve_context_related(user_input)
        
        # 检查是否已经进行了指代消解，生成基于消解后的响应
        if resolved_input != user_input and context_related:
            # 已经成功指代消解，生成更好的响应
            last_conv = context_related[0]['input']
            
            # 针对消解后的输入生成特定响应
            if "公园" in resolved_input:
                if "花" in resolved_input:
                    return f"结合之前你在公园的经历，那里的花应该很漂亮！"
                return f"结合之前你在公园的经历，{resolved_input}"
            
            # 如果是其他消解，直接使用消解后的内容
            return f"结合之前的讨论，{resolved_input}"
        
        # 根据任务类别生成响应（传入上下文信息）
        responses = {
            TaskCategory.COLLABORATION: self._generate_collaboration_response(intent, user_input, context_related),
            TaskCategory.IDEA_EXCHANGE: self._generate_idea_response(intent, user_input, context_related),
            TaskCategory.EMOTION_EXCHANGE: self._generate_emotion_response(intent, user_input, context_related),
            TaskCategory.KNOWLEDGE: self._generate_knowledge_response(intent, user_input, context_related),
            TaskCategory.CREATION: self._generate_creation_response(intent, user_input, context_related),
            TaskCategory.CALCULATION: self._generate_calculation_response(intent, user_input),
            TaskCategory.COMMAND: self._generate_command_response(intent, user_input),
            TaskCategory.GREETING: self._generate_greeting_response(intent, user_input),
            TaskCategory.LEARNING: self._generate_learning_response(intent, user_input),
            TaskCategory.MEMORY: self._generate_memory_response(intent, user_input),
            TaskCategory.URGENT: self._generate_urgent_response(intent, user_input),
            TaskCategory.CONVERSATION: self._generate_conversation_response(intent, user_input, context_related)
        }
        
        base_response = responses.get(intent.task_category, reasoning.conclusion)
        
        # 添加置信度提示
        if reasoning.confidence < self.confidence_threshold:
            base_response += "\n\n（提示：这个问题我了解不深，已加入学习计划。）"
        
        return base_response
    
    def _generate_collaboration_response(self, intent: UnifiedIntent, user_input: str, context_related: List[Dict] = None) -> str:
        """生成协同任务响应"""
        if context_related and len(context_related) > 0:
            last_topic = context_related[0]['input'][:20]
            return f"结合之前讨论的「{last_topic}...」，好的，我来与你协同完成「{user_input[:30]}...」，我们可以一起规划执行步骤。"
        return f"好的，我来与你协同完成「{user_input[:30]}...」，我们可以一起规划执行步骤。"
    
    def _generate_idea_response(self, intent: UnifiedIntent, user_input: str, context_related: List[Dict] = None) -> str:
        """生成理念交流响应（支持上下文关联）"""
        # 检查是否有上下文关联的核心概念（使用知识库）
        related_concept = ""
        if context_related and len(context_related) > 0:
            for conv in context_related:
                kb_results = self.knowledge_base.search_knowledge(conv['input'], top_k=3)
                for kb_result in kb_results:
                    core_topic = kb_result['key']
                    if core_topic in conv['input']:
                        related_concept = core_topic
                        break
                if related_concept:
                    break
        
        if related_concept:
            return f"关于「{related_concept}」的应用，我的理解是：这是一个值得深入探讨的理念，在实践中可以从{related_concept}的核心原则出发，结合具体场景进行应用。"
        
        if context_related and len(context_related) > 0:
            last_topic = context_related[0]['input'][:20]
            return f"结合之前讨论的「{last_topic}...」，关于「{user_input[:30]}...」，我理解你的想法。这是一个值得深入探讨的理念，让我们一起交流。"
        
        return f"关于「{user_input[:30]}...」，我理解你的想法。这是一个值得深入探讨的理念，让我们一起交流。"
    
    def _generate_emotion_response(self, intent: UnifiedIntent, user_input: str, context_related: List[Dict] = None) -> str:
        """生成情感交流响应"""
        sentiment_map = {
            'positive': '很高兴听到你心情不错！',
            'negative': '我理解你的感受，需要聊一聊吗？',
            'neutral': '我在听，你可以继续说。'
        }
        if context_related and len(context_related) > 0:
            last_topic = context_related[0]['input'][:20]
            return f"结合之前讨论的「{last_topic}...」，{sentiment_map.get(intent.sentiment, '我理解你的感受')} 关于「{user_input[:30]}...」"
        return f"{sentiment_map.get(intent.sentiment, '我理解你的感受')} 关于「{user_input[:30]}...」"
    
    def _generate_knowledge_response(self, intent: UnifiedIntent, user_input: str, context_related: List[Dict] = None) -> str:
        """生成知识问答响应（支持上下文关联）"""
        if context_related and len(context_related) > 0:
            last_topic = context_related[0]['input'][:20]
            return f"结合之前讨论的「{last_topic}...」，关于「{user_input}」，我的理解是："
        return f"关于「{user_input}」，我的理解是："
    
    def _generate_creation_response(self, intent: UnifiedIntent, user_input: str, context_related: List[Dict] = None) -> str:
        """生成创作任务响应"""
        if context_related and len(context_related) > 0:
            last_topic = context_related[0]['input'][:20]
            return f"结合之前讨论的「{last_topic}...」，好的，我来帮你完成「{user_input[:30]}...」，让我们开始创作。"
        return f"好的，我来帮你完成「{user_input[:30]}...」，让我们开始创作。"
    
    def _generate_calculation_response(self, intent: UnifiedIntent, user_input: str) -> str:
        """生成计算任务响应"""
        return f"我来帮你计算「{user_input}」，结果如下："
    
    def _generate_command_response(self, intent: UnifiedIntent, user_input: str) -> str:
        """生成命令执行响应"""
        return f"收到命令，正在执行「{user_input[:30]}...」"
    
    def _generate_greeting_response(self, intent: UnifiedIntent, user_input: str) -> str:
        """生成问候响应"""
        return "你好！很高兴与你交流。"
    
    def _generate_learning_response(self, intent: UnifiedIntent, user_input: str) -> str:
        """生成学习请求响应"""
        return f"好的，我来帮你学习「{user_input[:30]}...」，让我们一起探索这个话题。"
    
    def _generate_memory_response(self, intent: UnifiedIntent, user_input: str) -> str:
        """生成记忆查询响应"""
        return "让我检索一下相关的记忆..."
    
    def _generate_urgent_response(self, intent: UnifiedIntent, user_input: str) -> str:
        """生成紧急任务响应"""
        return f"收到紧急请求！立即处理「{user_input[:30]}...」"
    
    def _generate_conversation_response(self, intent: UnifiedIntent, user_input: str, context_related: List[Dict] = None) -> str:
        """生成普通对话响应（支持上下文关联）"""
        if context_related and len(context_related) > 0:
            # 检查是否有上下文关联的核心概念（使用知识库）
            related_concept = ""
            for conv in context_related:
                kb_results = self.knowledge_base.search_knowledge(conv['input'], top_k=3)
                for kb_result in kb_results:
                    core_topic = kb_result['key']
                    if core_topic in conv['input']:
                        related_concept = core_topic
                        break
                if related_concept:
                    break
            
            if related_concept:
                # 如果有相关核心概念，生成更具体的响应
                return f"结合之前讨论的「{related_concept}」，我理解你的意思：{user_input}"
            
            # 提取相关上下文信息
            last_conv = context_related[0]['input']
            
            # 根据上下文生成更自然的响应
            if "公园" in last_conv and "开心" in last_conv:
                return f"结合之前你在公园很开心，{user_input}"
            
            if "照片" in last_conv:
                return f"结合之前的照片，{user_input}"
            
            # 通用上下文关联响应
            last_topic = last_conv[:20]
            return f"结合之前讨论的「{last_topic}...」，我理解你的意思：{user_input}"
        
        return f"我理解你的意思：{user_input}"
    
    def _get_core_knowledge_response(self, user_input: str) -> str:
        """获取核心知识的响应（支持指代消解）"""
        user_lower = user_input.lower()
        
        # 使用知识库搜索
        search_results = self.knowledge_base.search_knowledge(user_input, top_k=1)
        
        if search_results:
            result = search_results[0]
            if result['score'] > 1.0:  # 足够匹配的分数
                return f"【核心知识】{result['content']}"
        
        # 如果没有直接匹配，检查上下文关联
        context_related = self._retrieve_context_related(user_input)
        if context_related:
            for conv in context_related:
                conv_input = conv['input']
                # 在上下文中搜索相关知识
                context_results = self.knowledge_base.search_knowledge(conv_input, top_k=1)
                if context_results:
                    result = context_results[0]
                    if result['score'] > 1.0:
                        # 检查是否是关于核心概念的问题
                        if any(word in user_lower for word in ['什么', '如何', '为什么', '核心', '原则', '应用', '实践']):
                            return f"【核心知识】{result['content']}"
        
        return None
    
    def get_memory_stats(self) -> Dict[str, Any]:
        """获取记忆统计"""
        return {
            "conversation_count": len(self.conversation_history),
            "learned_topics": len(self.learned_topics),
            "recent_topics": [c["input"][:30] for c in self.conversation_history[-5:]],
            "recent_categories": [c["task_category"] for c in self.conversation_history[-5:]]
        }
    
    def get_reasoning_steps(self, user_input: str) -> List[Dict[str, Any]]:
        """获取推理步骤（用于可视化）"""
        intent = self._parse_intent(user_input)
        reasoning = self._reason(intent, user_input)
        return reasoning.steps
    
    def get_task_analysis(self, user_input: str) -> Dict[str, Any]:
        """获取任务分析结果"""
        intent = self._parse_intent(user_input)
        reasoning = self._reason(intent, user_input)
        learning_info = self._intelligent_learning_trigger(intent, reasoning, user_input)
        
        return {
            'input': user_input,
            'task_category': intent.task_category.value,
            'intent_type': intent.intent_type,
            'priority': intent.priority,
            'sentiment': intent.sentiment,
            'sentiment_score': intent.sentiment_score,
            'key_points': intent.key_points,
            'confidence': reasoning.confidence,
            'context_relevance': reasoning.context_relevance,
            'should_learn': learning_info['should_learn'],
            'learning_topic': learning_info['topic'],
            'learning_priority': learning_info['priority'],
            'learning_reason': learning_info.get('reason', '')
        }
    
    def add_knowledge(self, key: str, content: str, **kwargs) -> bool:
        """添加新知识到知识库"""
        return self.knowledge_base.add_knowledge(key, content, **kwargs)
    
    def search_knowledge(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """搜索知识库"""
        return self.knowledge_base.search_knowledge(query, top_k)
    
    def get_knowledge_stats(self) -> Dict[str, Any]:
        """获取知识库统计"""
        return self.knowledge_base.get_stats()
    
    def get_memory_stats(self) -> Dict[str, Any]:
        """获取记忆统计信息"""
        recent_topics = set()
        recent_categories = set()
        
        for conv in self.conversation_history[-10:]:
            if conv.get('key_points'):
                recent_topics.update(conv['key_points'])
            if conv.get('task_category'):
                recent_categories.add(conv['task_category'])
        
        return {
            'conversation_count': len(self.conversation_history),
            'recent_topics': list(recent_topics),
            'recent_categories': list(recent_categories),
            'learned_topics': list(self.learned_topics)
        }
    
    # =============== Token驱动的深度思考与生成 ===============
    
    def token_driven_deep_thinking(self, user_input: str) -> Dict[str, Any]:
        """
        Token驱动的深度思考
        - 逐Token分析
        - 多步推理
        - 思考过程记录
        """
        result = {
            'has_token_system': self.use_token_system and self.token_system,
            'thinking_steps': [],
            'input_tokens': [],
            'complexity': 0.5,
            'used_knowledge': []
        }
        
        if not self.use_token_system or not self.token_system:
            return result
        
        try:
            # Token化分析
            thinking_engine = self.token_system['thinking_engine']
            analysis = thinking_engine.deep_thinking_analyze(user_input)
            
            result['input_tokens'] = analysis['input_tokens']
            result['complexity'] = analysis['complexity']
            result['thinking_steps'] = analysis['thinking_steps']
            
            return result
        except Exception as e:
            print(f"[Token系统] 深度思考时出错: {e}")
            return result
    
    def token_driven_generate_response(self, user_input: str,
                                     context_related: List[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Token驱动的回应生成
        - 逐Token生成
        - 集成ELR知识
        - 上下文理解
        """
        result = {
            'has_token_system': self.use_token_system and self.token_system,
            'generated_text': '',
            'token_sequence': [],
            'thinking_progress': [],
            'used_knowledge': []
        }
        
        if not self.use_token_system or not self.token_system:
            return result
        
        try:
            markov_model = self.token_system['markov_model']
            
            # 优先检查知识库
            generation_result = markov_model.generate(
                user_input,
                max_length=150,
                temperature=0.8,
                knowledge_base=self.knowledge_base,
                use_elr_knowledge=True
            )
            
            result['generated_text'] = generation_result.get('generated_text', '')
            result['token_sequence'] = generation_result.get('token_sequence', [])
            result['thinking_progress'] = generation_result.get('thinking_progress', [])
            result['used_knowledge'] = generation_result.get('used_knowledge', [])
            
            return result
        except Exception as e:
            print(f"[Token系统] 生成回应时出错: {e}")
            return result
    
    def process_with_token_system(self, user_input: str) -> UnifiedResponse:
        """
        使用Token系统的完整处理流程
        1. Token驱动的深度思考
        2. 上下文关联理解
        3. Token驱动的生成
        4. 综合回应交付
        """
        response = UnifiedResponse(
            response="",
            confidence=0.0,
            mode="token_driven" if self.use_token_system else "simulation"
        )
        
        # Step 1: 常规处理
        basic_response = self.process(user_input)
        
        # Step 2: Token驱动增强
        if self.use_token_system and self.token_system:
            # Token深度思考
            thinking_result = self.token_driven_deep_thinking(user_input)
            response.token_thinking_steps = thinking_result.get('thinking_steps', [])
            
            # Token驱动生成
            generation_result = self.token_driven_generate_response(user_input)
            response.token_generated_by_tokens = generation_result.get('token_sequence', [])
            response.token_used_knowledge = generation_result.get('used_knowledge', [])
            
            # 如果Token生成了更好的回应，优先使用
            token_text = generation_result.get('generated_text', '')
            if len(token_text) > 20:  # 至少有一定长度的有效内容
                # 检查是否是知识库回应
                if '【核心知识】' in token_text:
                    response.response = token_text
                    response.confidence = 0.95
                elif basic_response.confidence < 0.7:
                    response.response = token_text
                    response.confidence = 0.8
                else:
                    # 混合使用
                    response.response = basic_response.response
            else:
                response.response = basic_response.response
                response.confidence = basic_response.confidence
        else:
            response.response = basic_response.response
            response.confidence = basic_response.confidence
        
        # 保持其他属性
        response.memory_saved = basic_response.memory_saved
        response.learning_triggered = basic_response.learning_triggered
        response.learning_topic = basic_response.learning_topic
        response.learning_priority = basic_response.learning_priority
        response.task_category = basic_response.task_category
        
        return response