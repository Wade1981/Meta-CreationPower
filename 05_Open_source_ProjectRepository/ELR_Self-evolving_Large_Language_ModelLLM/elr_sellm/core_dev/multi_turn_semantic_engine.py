"""
多轮对话深度学习语义引擎

功能：
1. 管理多轮对话的共享Token上下文
2. 将对话者输入、老师输出、左脑方案、左脑输出转化为语义向量Token
3. 支持知识蒸馏（从老师输出中提取知识）
4. 基于深度学习进行语义推理
5. 左脑可以独立进行语义理解和回应生成

核心设计：
- 为每个角色（对话者、老师、左脑）创建独立的Token流
- 维护对话历史的语义向量表示
- 支持多轮对话的上下文感知
- 实现左脑自主的语义理解和回应生成
- 整合神经网络模块实现真正的语义理解
- 使用深度语义引擎实现：词级理解→句级理解→文章级理解→推理→生成的完整流程

基于三个核心文档原理实现：
1. 纯神经网络语义理解→推理→组词→组句→组文章完整原理
2. 大语言模型语义-推理-生成机制核心分析
3. 神经网络语义理解与生成系统Prompt体系设计
"""

from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
import time
import uuid
import hashlib
import numpy as np

try:
    from elr_sellm.core_dev.neural_modules import MindStateNetwork, ResponseGenerationNetwork, get_mind_network, get_response_generator
    from elr_sellm.core_dev.deep_semantic_engine import IntegratedSemanticEngine, get_integrated_engine
    NEURAL_AVAILABLE = True
    DEEP_ENGINE_AVAILABLE = True
    print("[多轮语义引擎] 深度语义引擎可用 - 将使用真正的深度学习生成")
except ImportError as e:
    print(f"[多轮语义引擎] 导入失败: {e}")
    NEURAL_AVAILABLE = False
    DEEP_ENGINE_AVAILABLE = False


@dataclass
class TokenContext:
    turn_id: str
    speaker_type: str
    content: str
    tokens: List[str]
    semantic_vector: List[float]
    timestamp: float
    is_responded: bool = False
    references: List[str] = field(default_factory=list)
    sub_type: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "turn_id": self.turn_id,
            "speaker_type": self.speaker_type,
            "content": self.content,
            "tokens": self.tokens,
            "semantic_vector": self.semantic_vector,
            "timestamp": self.timestamp,
            "is_responded": self.is_responded,
            "references": self.references
        }


@dataclass
class DialogueSemanticState:
    dialogue_id: str
    turns: List[TokenContext] = field(default_factory=list)
    shared_context: List[float] = field(default_factory=list)
    topic_keywords: List[str] = field(default_factory=list)
    user_intent: str = ""
    emotion_tendency: str = "neutral"
    created_at: float = field(default_factory=time.time)
    last_updated: float = field(default_factory=time.time)
    
    @property
    def latest_turn(self) -> Optional[TokenContext]:
        return self.turns[-1] if self.turns else None
    
    @property
    def turn_count(self) -> int:
        return len(self.turns)


class MultiTurnSemanticEngine:
    def __init__(self, vector_dim: int = 768):
        self.vector_dim = vector_dim
        self.dialogue_states: Dict[str, DialogueSemanticState] = {}
        self.current_dialogue_id: Optional[str] = None
        
        self.SPEAKER_TYPES = {
            'user': '对话者',
            'teacher': '老师',
            'left_brain': '左脑'
        }
        
        self.mind_state_network = None
        self._init_neural_network()
        
        self.memory_store = []
        
        print("[多轮语义引擎] 初始化完成，向量维度: {}".format(vector_dim))
    
    def _init_neural_network(self):
        if NEURAL_AVAILABLE:
            try:
                self.mind_state_network = get_mind_network()
                print("[多轮语义引擎] 心境状态网络初始化成功")
                
                self.response_generator = get_response_generator()
                print("[多轮语义引擎] 响应生成网络初始化成功")
                
                if DEEP_ENGINE_AVAILABLE:
                    self.deep_engine = get_integrated_engine()
                    print("[多轮语义引擎] 深度语义引擎初始化成功")
                else:
                    self.deep_engine = None
                
                self._init_vocabulary()
                print("[多轮语义引擎] 词汇表初始化成功")
                
            except Exception as e:
                print(f"[多轮语义引擎] 神经网络初始化失败: {e}")
                self.mind_state_network = None
                self.response_generator = None
                self.deep_engine = None
    
    def _init_vocabulary(self):
        self.vocabulary = {
            0: '',
            1: '<sos>',
            2: '<eos>',
            3: '我', 4: '你', 5: '他', 6: '她', 7: '它',
            8: '是', 9: '有', 10: '在', 11: '不', 12: '了',
            13: '和', 14: '的', 15: '人', 16: '都', 17: '一',
            18: '一个', 19: '上', 20: '也', 21: '很', 22: '到',
            23: '说', 24: '要', 25: '去', 26: '会', 27: '着',
            28: '没有', 29: '看', 30: '好', 31: '自己', 32: '这',
            33: '那个', 34: '我们', 35: '你们', 36: '他们', 37: '什么',
            38: '怎么', 39: '为什么', 40: '因为', 41: '所以', 42: '但是',
            43: '如果', 44: '可以', 45: '能', 46: '想', 47: '觉得',
            48: '知道', 49: '了解', 50: '理解', 51: '认为', 52: '希望',
            53: '需要', 54: '应该', 55: '必须', 56: '可能', 57: '应该',
            58: '问题', 59: '答案', 60: '想法', 61: '观点', 62: '建议',
            63: '帮助', 64: '支持', 65: '感谢', 66: '欢迎', 67: '再见',
            68: '您好', 69: '请问', 70: '关于', 71: '对于', 72: '根据',
            73: '分析', 74: '讨论', 75: '探讨', 76: '交流', 77: '分享',
            78: '深入', 79: '详细', 80: '简单', 81: '重要', 82: '有趣',
            83: '话题', 84: '方面', 85: '角度', 86: '例子', 87: '方法',
            88: '步骤', 89: '过程', 90: '结果', 91: '总结', 92: '结论',
            93: '很好', 94: '太棒了', 95: '不错', 96: '精彩', 97: '深入',
            98: '继续', 99: '补充', 100: '完整'
        }
        self.reverse_vocab = {v: k for k, v in self.vocabulary.items()}
    
    def create_dialogue(self) -> str:
        dialogue_id = f"dialogue_{int(time.time() * 1000)}_{uuid.uuid4().hex[:8]}"
        self.dialogue_states[dialogue_id] = DialogueSemanticState(dialogue_id=dialogue_id)
        self.current_dialogue_id = dialogue_id
        
        print(f"[多轮语义引擎] 创建新对话: {dialogue_id}")
        return dialogue_id
    
    def _tokenize_content(self, content: str) -> List[str]:
        import re
        tokens = re.findall(r'[\u4e00-\u9fff]+|[a-zA-Z]+|\d+', content)
        return [t for t in tokens if len(t) > 0]
    
    def _generate_semantic_vector(self, content: str, speaker_type: str) -> List[float]:
        content_hash = hashlib.md5(content.encode('utf-8')).digest()
        
        vector = []
        for i in range(self.vector_dim):
            byte_val = content_hash[i % len(content_hash)]
            type_offset = {'user': 0.1, 'teacher': 0.2, 'left_brain': 0.3}[speaker_type]
            vector.append((byte_val / 255.0 + type_offset) % 1.0)
        
        return vector
    
    def add_turn(self, dialogue_id: str, speaker_type: str, content: str, 
                 references: List[str] = None, sub_type: str = "") -> TokenContext:
        if dialogue_id not in self.dialogue_states:
            raise ValueError(f"对话不存在: {dialogue_id}")
        
        if speaker_type not in self.SPEAKER_TYPES:
            raise ValueError(f"无效的角色类型: {speaker_type}")
        
        state = self.dialogue_states[dialogue_id]
        
        tokens = self._tokenize_content(content)
        semantic_vector = self._generate_semantic_vector(content, speaker_type)
        
        turn = TokenContext(
            turn_id=f"turn_{len(state.turns) + 1}",
            speaker_type=speaker_type,
            content=content,
            tokens=tokens,
            semantic_vector=semantic_vector,
            timestamp=time.time(),
            is_responded=False,
            references=references or [],
            sub_type=sub_type
        )
        
        state.turns.append(turn)
        state.last_updated = time.time()
        
        self._update_shared_context(dialogue_id)
        self._update_topic_keywords(dialogue_id)
        
        print(f"[多轮语义引擎] 添加轮次: {dialogue_id} - {self.SPEAKER_TYPES[speaker_type]}")
        return turn
    
    def _update_shared_context(self, dialogue_id: str):
        state = self.dialogue_states[dialogue_id]
        
        if not state.turns:
            return
        
        vectors = [t.semantic_vector for t in state.turns]
        weights = [i + 1 for i in range(len(vectors))]
        
        total_weight = sum(weights)
        shared_vector = [0.0] * self.vector_dim
        
        for i, vec in enumerate(vectors):
            weight = weights[i] / total_weight
            for j in range(self.vector_dim):
                shared_vector[j] += vec[j] * weight
        
        state.shared_context = shared_vector
    
    def _update_topic_keywords(self, dialogue_id: str):
        state = self.dialogue_states[dialogue_id]
        
        all_tokens = []
        for turn in state.turns:
            all_tokens.extend(turn.tokens)
        
        token_counts = {}
        for token in all_tokens:
            if len(token) > 1:
                token_counts[token] = token_counts.get(token, 0) + 1
        
        sorted_tokens = sorted(token_counts.items(), key=lambda x: x[1], reverse=True)
        state.topic_keywords = [t[0] for t in sorted_tokens[:10]]
    
    def get_shared_context(self, dialogue_id: str) -> List[float]:
        if dialogue_id not in self.dialogue_states:
            return []
        return self.dialogue_states[dialogue_id].shared_context
    
    def get_dialogue_history(self, dialogue_id: str, limit: int = 5) -> List[TokenContext]:
        if dialogue_id not in self.dialogue_states:
            return []
        state = self.dialogue_states[dialogue_id]
        return state.turns[-limit:] if state.turns else []
    
    def extract_knowledge(self, dialogue_id: str) -> Dict[str, Any]:
        if dialogue_id not in self.dialogue_states:
            return {}
        
        state = self.dialogue_states[dialogue_id]
        
        teacher_outputs = [t for t in state.turns if t.speaker_type == 'teacher']
        left_brain_outputs = [t for t in state.turns if t.speaker_type == 'left_brain']
        
        left_brain_schemes = [t.content for t in left_brain_outputs if t.sub_type == 'scheme']
        left_brain_responses = [t.content for t in left_brain_outputs if t.sub_type == 'output']
        
        return {
            "topic_keywords": state.topic_keywords,
            "user_intent": state.user_intent,
            "emotion_tendency": state.emotion_tendency,
            "teacher_knowledge": [t.content for t in teacher_outputs],
            "left_brain_schemes": left_brain_schemes,
            "left_brain_responses": left_brain_responses,
            "shared_context": state.shared_context
        }
    
    def left_brain_infer(self, dialogue_id: str, user_input: str) -> Dict[str, Any]:
        """
        左脑自主语义推理 - 不依靠老师，基于共享上下文进行推理
        
        核心流程（基于深度语义引擎）：
        1. 语义理解：词级→句级→文章级的完整理解
        2. 记忆检索：从分层记忆中检索相关信息
        3. 深度推理：基于感受的推理能力
        4. 响应生成：组词→组句→组文章的深度学习生成
        5. 自我评估：评估语义理解度、推理能力、回应质量、学识度
        """
        if dialogue_id not in self.dialogue_states:
            return self._default_infer(user_input)
        
        state = self.dialogue_states[dialogue_id]
        
        # ===== 优先使用深度语义引擎进行真正的深度学习推理 =====
        if self.deep_engine:
            try:
                print("[多轮语义引擎] 使用深度语义引擎进行深度学习推理...")
                
                engine_result = self.deep_engine(user_input)
                
                response_text = engine_result.get('response_text', '')
                self_assessment = engine_result.get('self_assessment', {})
                generation_weights = engine_result.get('generation_weights', {})
                
                confidence = self_assessment.get('overall_knowledge_level', 0.5)
                
                inference_type = engine_result.get('inference', {}).get('inference_type', ['unknown'])
                intent = self._map_inference_to_intent(inference_type[0])
                
                keywords = self._extract_keywords(user_input)
                emotion = 'neutral'
                
                # 打印Token分析结果
                token_analysis = engine_result.get('token_analysis', {})
                if token_analysis:
                    tokens = token_analysis.get('tokens', [])
                    phrases = token_analysis.get('phrases', [])
                    print(f"[多轮语义引擎] Token拆分结果: {tokens}")
                    print(f"[多轮语义引擎] 词组组合: {phrases}")
                
                print(f"[多轮语义引擎] 深度学习推理完成")
                print(f"  - 推理类型: {inference_type[0]}")
                print(f"  - 生成权重: 组词={generation_weights.get('word_formation', 0):.3f}, 组句={generation_weights.get('sentence_formation', 0):.3f}, 组文章={generation_weights.get('article_formation', 0):.3f}")
                print(f"  - 综合学识度: {confidence:.3f}")
                print(f"  - 语义理解度: {self_assessment.get('comprehension', {}).get('average', 0):.3f}")
                print(f"  - 推理能力: {self_assessment.get('inference', {}).get('average', 0):.3f}")
                print(f"  - 回应质量: {self_assessment.get('response_quality', {}).get('average', 0):.3f}")
                
                if response_text and len(response_text) > 2:
                    result = {
                        "intent": intent,
                        "emotion": emotion,
                        "keywords": keywords,
                        "response": response_text,
                        "confidence": confidence,
                        "similarity_score": 0.0,
                        "tokens": self._tokenize_content(user_input),
                        "semantic_vector": engine_result.get('semantic_vector', []),
                        "self_assessment": self_assessment,
                        "generation_weights": generation_weights,
                        "dialogue_state": engine_result.get('dialogue_state', {}),
                        "is_deep_learning": engine_result.get('is_deep_learning', True)
                    }
                    print(f"[多轮语义引擎] 左脑推理完成 - 使用深度语义引擎生成")
                    return result
                    
            except Exception as e:
                print(f"[多轮语义引擎] 深度语义引擎推理失败: {e}")
        
        # ===== 回退到传统方法 =====
        print("[多轮语义引擎] 使用传统神经网络推理")
        
        neural_result = None
        if self.mind_state_network:
            try:
                result = self.mind_state_network.update_mind_state(
                    input_text=user_input,
                    memory_store=self.memory_store,
                    interaction_count=state.turn_count,
                    trust_sync=0.5
                )
                
                if isinstance(result, dict):
                    neural_result = result
                else:
                    print(f"[多轮语义引擎] 神经网络返回非字典类型: {type(result)}")
                    
            except Exception as e:
                print(f"[多轮语义引擎] 神经网络推理失败: {e}")
        
        tokens = self._tokenize_content(user_input)
        semantic_vector = self._generate_semantic_vector(user_input, 'user')
        
        similarity_score = self._calculate_context_similarity(semantic_vector, state.shared_context)
        
        if neural_result and 'intent' in neural_result:
            intent = neural_result['intent'].get('intent', self._detect_intent(user_input))
        else:
            intent = self._detect_intent(user_input)
        
        if neural_result and 'emotion' in neural_result:
            emotion_polarity = neural_result['emotion'].get('polarity', 0)
            if emotion_polarity > 0.2:
                emotion = 'positive'
            elif emotion_polarity < -0.2:
                emotion = 'negative'
            else:
                emotion = 'neutral'
        else:
            emotion = self._detect_emotion(user_input)
        
        keywords = self._extract_keywords(user_input)
        
        if neural_result:
            confidence = (neural_result.get('certainty', 0.5) + neural_result.get('intent_clarity', 0.5)) / 2
        else:
            confidence = min(0.95, 0.6 + similarity_score * 0.3)
        
        response = self._generate_response_with_context(dialogue_id, user_input, intent, emotion, neural_result, state)
        
        if neural_result and 'semantic_vector' in neural_result:
            self.memory_store.append({
                'vector': neural_result['semantic_vector'],
                'text': user_input,
                'timestamp': time.time()
            })
            if len(self.memory_store) > 100:
                self.memory_store = self.memory_store[-100:]
        
        print(f"[多轮语义引擎] 左脑推理完成 - 意图: {intent}, 情感: {emotion}, 置信度: {confidence:.2f}")
        
        return {
            "intent": intent,
            "emotion": emotion,
            "keywords": keywords,
            "response": response,
            "confidence": confidence,
            "similarity_score": similarity_score,
            "tokens": tokens,
            "semantic_vector": semantic_vector,
            "is_deep_learning": False
        }
    
    def _map_inference_to_intent(self, inference_type: str) -> str:
        inference_intent_map = {
            'causal': '提问',
            'conditional': '提问',
            'analogical': '提问',
            'inductive': '陈述',
            'deductive': '陈述',
            'comparative': '提问',
            'unknown': '陈述'
        }
        return inference_intent_map.get(inference_type, '陈述')
    
    def _calculate_context_similarity(self, vector1: List[float], vector2: List[float]) -> float:
        if not vector1 or not vector2:
            return 0.0
        
        dot_product = sum(a * b for a, b in zip(vector1, vector2))
        norm1 = (sum(a ** 2 for a in vector1)) ** 0.5
        norm2 = (sum(b ** 2 for b in vector2)) ** 0.5
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        return dot_product / (norm1 * norm2)
    
    def _detect_intent(self, user_input: str) -> str:
        intent_keywords = {
            "提问": ["什么", "怎么", "为什么", "如何", "哪里", "谁", "吗", "？", "呢"],
            "请求": ["帮", "请", "能否", "希望", "想", "需要"],
            "陈述": ["是", "有", "可以", "会", "能", "已经", "正在"],
            "建议": ["建议", "应该", "最好"],
            "问候": ["你好", "您好", "嗨", "哈喽", "下午好", "早上好"],
            "告别": ["再见", "拜拜", "走了", "下次聊"]
        }
        
        for intent, keywords in intent_keywords.items():
            if any(kw in user_input for kw in keywords):
                return intent
        
        return "陈述"
    
    def _detect_emotion(self, user_input: str) -> str:
        positive_words = ["好", "棒", "优秀", "开心", "高兴", "喜欢", "感谢", "谢谢", "漂亮"]
        negative_words = ["不好", "糟糕", "差", "难过", "失望", "讨厌", "热", "冷"]
        
        positive_count = sum(1 for w in positive_words if w in user_input)
        negative_count = sum(1 for w in negative_words if w in user_input)
        
        if positive_count > negative_count:
            return "positive"
        elif negative_count > positive_count:
            return "negative"
        else:
            return "neutral"
    
    def _extract_keywords(self, text: str) -> List[str]:
        common_words = ["的", "了", "是", "在", "和", "有", "我", "你", "他", "她", "它", 
                       "这", "那", "很", "都", "就", "也", "要", "会", "可以", "能", "不"]
        tokens = text.split()
        keywords = [t for t in tokens if len(t) > 1 and t not in common_words]
        return keywords[:5]
    
    def _generate_response(self, dialogue_id: str, user_input: str, intent: str, emotion: str) -> str:
        state = self.dialogue_states[dialogue_id]
        import random
        
        responses = {
            "问候": [
                "您好！很高兴与您交流，请问今天有什么想探讨的吗？",
                "你好呀！欢迎随时与我分享您的想法。",
                "您好！很高兴为您服务，请问有什么可以帮助您的？",
                "嗨！很高兴见到您，我们可以开始交流了。"
            ],
            "提问": [
                f"您提出了一个很棒的问题！关于{'、'.join(state.topic_keywords[:3])}，我可以从多个角度为您分析。您更关注哪个方面呢？" if state.topic_keywords else "这是一个很有深度的问题，让我为您梳理一下思路...",
                f"关于{'、'.join(state.topic_keywords[:3])}这个话题，确实有很多值得探讨的地方。您是想了解基本概念，还是深入分析某个具体点？" if state.topic_keywords else "这个问题很有意思，我来为您详细解答。",
                f"好问题！{'、'.join(state.topic_keywords[:3])}是一个值得深入探讨的话题。让我们一步步来分析。" if state.topic_keywords else "感谢您的提问，这让我有机会深入思考这个问题。"
            ],
            "请求": [
                "好的！我会尽力帮助您处理这个需求。请给我一点时间来整理思路。",
                "收到！我来帮您处理这个需求，请稍等片刻...",
                "没问题！我会认真对待您的请求。让我来分析一下如何最好地满足您的需求。"
            ],
            "建议": [
                "您的建议非常有价值！我会认真考虑并应用到后续的交流中。",
                "感谢您的建议！这对我很有启发，我会记住并改进。",
                "好的建议！我会把它记录下来，作为未来优化的参考。"
            ],
            "告别": [
                "再见！感谢您的交流，期待下次再见！",
                "拜拜！祝您有美好的一天，我们下次再聊！",
                "再见！希望我们的交流对您有帮助。"
            ],
            "陈述": [
                f"我理解您的观点。关于{'、'.join(state.topic_keywords[:3])}，我们可以从不同角度继续探讨。您还有什么想补充的吗？" if state.topic_keywords else "我理解您的意思。这个话题很有意思，我们可以继续深入讨论。",
                f"您提到的{'、'.join(state.topic_keywords[:3])}确实是一个值得关注的点。您希望从哪个方面深入交流呢？" if state.topic_keywords else "收到您的分享！这让我对这个话题有了新的认识。",
                f"您说得很有道理。关于{'、'.join(state.topic_keywords[:3])}，我也有一些想法可以分享。" if state.topic_keywords else "感谢您的分享，我认真听取了您的观点。"
            ]
        }
        
        emotion_modifiers = {
            "positive": [
                "😊 很高兴听到您这么说！",
                "太棒了！",
                "太好了！",
                "我也很开心！"
            ],
            "negative": [
                "我理解您的困扰。",
                "很抱歉听到这个消息。",
                "我明白您的感受。",
                "别担心，我们可以一起解决。"
            ],
            "neutral": [
                "",
                "",
                "",
                ""
            ]
        }
        
        intent_responses = responses.get(intent, responses["陈述"])
        base_response = random.choice(intent_responses)
        
        emotion_modifier = random.choice(emotion_modifiers.get(emotion, [""]))
        if emotion_modifier and not base_response.startswith(emotion_modifier.split()[0] if emotion_modifier else ""):
            response = f"{emotion_modifier} {base_response}"
        else:
            response = base_response
        
        return response.strip()
    
    def _generate_response_with_context(self, dialogue_id: str, user_input: str, intent: str, emotion: str, 
                                       neural_result: Dict = None, state = None) -> str:
        import random
        
        if state is None:
            state = self.dialogue_states[dialogue_id]
        
        certainty = neural_result.get('certainty', 0.5) if neural_result else 0.5
        boundary_awareness = neural_result.get('boundary_awareness', 0.5) if neural_result else 0.5
        relational_warmth = neural_result.get('relational_warmth', 0.5) if neural_result else 0.5
        intent_clarity = neural_result.get('intent_clarity', 0.5) if neural_result else 0.5
        emotion_perception = neural_result.get('emotion_perception', 0.0) if neural_result else 0.0
        
        mind_state_dict = {
            'certainty': certainty,
            'boundary_awareness': boundary_awareness,
            'relational_warmth': relational_warmth,
            'emotion_perception': emotion_perception,
            'intent_clarity': intent_clarity
        }
        
        if self.response_generator and neural_result and 'semantic_vector' in neural_result:
            try:
                response, weights_info = self.response_generator.generate_response(
                    mind_state_dict=mind_state_dict,
                    context_vector=neural_result['semantic_vector'],
                    vocabulary=self.vocabulary,
                    max_len=30
                )
                
                print(f"[多轮语义引擎] 神经网络生成响应成功")
                print(f"[多轮语义引擎] 组词权重: {weights_info['word_formation']:.3f}")
                print(f"[多轮语义引擎] 组句权重: {weights_info['sentence_formation']:.3f}")
                print(f"[多轮语义引擎] 组文章权重: {weights_info['article_formation']:.3f}")
                
                if response and len(response) > 2:
                    return response
            except Exception as e:
                print(f"[多轮语义引擎] 神经网络生成响应失败: {e}")
        
        print("[多轮语义引擎] 使用规则模板生成响应")
        
        vocab = {
            "greeting": ["您好", "你好", "嗨", "哈喽", "欢迎", "很高兴", "见到你", "交流"],
            "positive": ["太棒了", "很好", "不错", "优秀", "精彩", "有意思", "有价值", "深入"],
            "question": ["问题", "探讨", "分析", "理解", "解答", "思考", "角度", "方面"],
            "request": ["帮助", "处理", "需求", "整理", "分析", "满足", "尽力"],
            "statement": ["理解", "观点", "分享", "探讨", "认识", "思考", "角度"],
            "connect": ["关于", "至于", "说到", "提到", "聊到", "讨论", "交流"],
            "continue": ["继续", "深入", "进一步", "更多", "补充", "探讨"]
        }
        
        sentence_templates = {
            "greeting": [
                "{}！{}与您{}，请问今天有什么想{}的吗？",
                "{}呀！欢迎随时与我{}您的想法。",
                "{}！{}为您服务，请问有什么可以{}您的？"
            ],
            "question": [
                "您提出了一个{}的{}！{}，我可以从多个{}为您分析。您更关注哪个{}呢？",
                "{}这个{}，确实有很多值得{}的地方。您是想了解基本{}，还是{}分析某个具体点？",
                "好{}！{}是一个值得{}探讨的{}。让我们一步步来{}。"
            ],
            "statement": [
                "我{}您的观点。{}，我们可以从不同{}继续{}。您还有什么想{}的吗？",
                "您{}的{}确实是一个值得关注的点。您希望从哪个{}深入{}呢？",
                "您说得很有{}。{}，我也有一些{}可以{}。"
            ],
            "connect": [
                "{}之前{}的{}，现在您又{}了这个点，让我们{}深入{}吧！",
                "{}，我觉得这个{}很有{}，您怎么看？",
                "关于{}，我也有一些{}想和您{}..."
            ]
        }
        
        current_keywords = self._extract_keywords(user_input)
        
        if intent_clarity < 0.4:
            keywords = current_keywords[:2] if current_keywords else ["这个问题"]
            response = f"我想确认一下，您是想问关于{'、'.join(keywords)}方面的问题吗？"
        elif certainty < 0.5:
            keywords = current_keywords[:3] if current_keywords else ["这个话题"]
            response = f"关于{'、'.join(keywords)}这个话题，我目前的理解是这样的...不过可能需要进一步探讨。您有什么补充吗？"
        elif emotion == 'negative':
            keywords = current_keywords[:2] if current_keywords else ["这件事"]
            response = f"我理解您的感受，关于{'、'.join(keywords)}，我们可以慢慢来，找到合适的解决方式。您愿意多分享一些吗？"
        elif relational_warmth > 0.7:
            keywords = current_keywords[:3] if current_keywords else ["这个话题"]
            template = random.choice(sentence_templates["connect"])
            response = self._compose_sentence(template=template, vocab=vocab, intent=intent, keywords=keywords)
        else:
            response = self._generate_intent_response(
                intent=intent,
                keywords=current_keywords,
                vocab=vocab,
                sentence_templates=sentence_templates,
                emotion=emotion
            )
        
        return response.strip()
    
    def _compose_response(self, template: str, vocab: Dict, context: str, emotion: str, empathetic: bool = False) -> str:
        import random
        
        emotion_words = {
            "positive": ["😊", "太棒了", "很好", "开心", "高兴"],
            "negative": ["我理解", "别担心", "慢慢来", "一起"],
            "neutral": ["好的", "收到", "明白"]
        }
        
        if empathetic:
            emotion_word = random.choice(emotion_words.get(emotion, emotion_words["neutral"]))
            response = f"{emotion_word}，{template}"
        else:
            response = template
        
        return response
    
    def _compose_sentence(self, template: str, vocab: Dict, intent: str, keywords: List[str]) -> str:
        import random
        
        intent_vocab = vocab.get(intent, vocab.get("statement", []))
        
        params = []
        for _ in range(template.count("{}")):
            if keywords:
                params.append(random.choice(keywords))
            else:
                params.append(random.choice(intent_vocab))
        
        return template.format(*params)
    
    def _generate_intent_response(self, intent: str, keywords: List[str], vocab: Dict, 
                                sentence_templates: Dict, emotion: str) -> str:
        import random
        
        intent_map = {
            "问候": "greeting",
            "提问": "question",
            "请求": "request",
            "建议": "statement",
            "告别": "statement",
            "陈述": "statement"
        }
        
        template_key = intent_map.get(intent, "statement")
        templates = sentence_templates.get(template_key, sentence_templates["statement"])
        
        if keywords:
            if intent == "问候":
                response = random.choice([
                    "您好！很高兴与您交流，请问今天有什么想探讨的吗？",
                    "你好呀！欢迎随时与我分享您的想法。",
                    "您好！很高兴为您服务，请问有什么可以帮助您的？"
                ])
            elif intent == "提问":
                response = random.choice([
                    f"您提出了一个很棒的问题！关于{'、'.join(keywords[:3])}，我可以从多个角度为您分析。您更关注哪个方面呢？",
                    f"关于{'、'.join(keywords[:3])}这个话题，确实有很多值得探讨的地方。您是想了解基本概念，还是深入分析某个具体点？",
                    f"好问题！{'、'.join(keywords[:3])}是一个值得深入探讨的话题。让我们一步步来分析。"
                ])
            elif intent == "请求":
                response = random.choice([
                    "好的！我会尽力帮助您处理这个需求。请给我一点时间来整理思路。",
                    "收到！我来帮您处理这个需求，请稍等片刻...",
                    "没问题！我会认真考虑您的请求。让我来分析一下如何最好地满足您的需求。"
                ])
            else:
                response = random.choice([
                    f"我理解您的观点。关于{'、'.join(keywords[:3])}，我们可以从不同角度继续探讨。您还有什么想补充的吗？",
                    f"您提到的{'、'.join(keywords[:3])}确实是一个值得关注的点。您希望从哪个方面深入交流呢？",
                    f"您说得很有道理。关于{'、'.join(keywords[:3])}，我也有一些想法可以分享。"
                ])
        else:
            template = random.choice(templates)
            response = self._compose_sentence(template, vocab, intent, keywords)
        
        if emotion == 'positive':
            prefixes = ["😊 ", "太好了！", "很棒！", ""]
            response = f"{random.choice(prefixes)}{response}"
        
        return response
    
    def _default_infer(self, user_input: str) -> Dict[str, Any]:
        return {
            "intent": self._detect_intent(user_input),
            "emotion": self._detect_emotion(user_input),
            "keywords": self._extract_keywords(user_input),
            "response": "收到！您说的这个点很值得探讨，有什么具体想了解的吗？",
            "confidence": 0.7,
            "similarity_score": 0.0,
            "tokens": self._tokenize_content(user_input),
            "semantic_vector": self._generate_semantic_vector(user_input, 'user')
        }
    
    def mark_responded(self, dialogue_id: str, turn_id: str):
        if dialogue_id not in self.dialogue_states:
            return
        
        state = self.dialogue_states[dialogue_id]
        for turn in state.turns:
            if turn.turn_id == turn_id:
                turn.is_responded = True
                break
    
    def get_dialogue_state(self, dialogue_id: str) -> Optional[DialogueSemanticState]:
        return self.dialogue_states.get(dialogue_id)
    
    def delete_dialogue(self, dialogue_id: str):
        if dialogue_id in self.dialogue_states:
            del self.dialogue_states[dialogue_id]
            if self.current_dialogue_id == dialogue_id:
                self.current_dialogue_id = None


_semantic_engine_instance: Optional[MultiTurnSemanticEngine] = None


def get_global_semantic_engine() -> MultiTurnSemanticEngine:
    global _semantic_engine_instance
    if _semantic_engine_instance is None:
        _semantic_engine_instance = MultiTurnSemanticEngine()
    return _semantic_engine_instance


if __name__ == "__main__":
    print("===== 多轮对话语义引擎测试 =====")
    
    engine = MultiTurnSemanticEngine()
    
    dialogue_id = engine.create_dialogue()
    
    engine.add_turn(dialogue_id, 'user', "老师泉州天气很热，风景很漂亮")
    engine.add_turn(dialogue_id, 'teacher', "泉州位于亚热带地区，夏季炎热多雨，建议做好防晒防暑措施。")
    engine.add_turn(dialogue_id, 'left_brain', "生成友好型回复方案，结合用户提到的天气和风景两点进行回应", sub_type='scheme')
    engine.add_turn(dialogue_id, 'left_brain', "您好！泉州确实是个美丽的地方，夏天天气比较炎热，建议您注意防暑降温哦！", sub_type='output')
    
    knowledge = engine.extract_knowledge(dialogue_id)
    print("\n===== 知识蒸馏结果 =====")
    print(f"话题关键词: {knowledge['topic_keywords']}")
    print(f"老师知识: {knowledge['teacher_knowledge']}")
    print(f"左脑方案: {knowledge['left_brain_schemes']}")
    
    infer_result = engine.left_brain_infer(dialogue_id, "泉州还有什么好玩的地方吗？")
    print("\n===== 左脑推理结果 =====")
    print(f"意图: {infer_result['intent']}")
    print(f"情感: {infer_result['emotion']}")
    print(f"关键词: {infer_result['keywords']}")
    print(f"置信度: {infer_result['confidence']:.2f}")
    print(f"生成回应: {infer_result['response']}")
    print(f"是否深度学习: {infer_result.get('is_deep_learning', False)}")
    
    print("\n===== 测试完成 =====")