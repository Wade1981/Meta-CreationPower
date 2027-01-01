"""
ELR-SELLM 核心AI Token系统 - 完全集成到核心引擎
支持中文处理、ELR知识体系、深度思考的逐Token生成
统一 Token 上下文管理，供 left_brain.py 和 right_brain.py 共同使用
"""
# Token系统可用性标志
TOKEN_SYSTEM_AVAILABLE = True

import random
import re
import json
from typing import List, Dict, Any, Optional, Tuple
from collections import defaultdict
import time


class ELR_Tokenizer:
    """
    ELR 标准 Tokenizer
    统一的 Token 编码/解码，支持 <SOS>/<EOS>/<PAD>/<UNK> 特殊 Token
    """
    
    def __init__(self):
        self.special_tokens = {
            "<PAD>": 0,
            "<SOS>": 1,
            "<EOS>": 2,
            "<UNK>": 3
        }
        self.vocab = self.special_tokens.copy()
        self.rev_vocab = {v: k for k, v in self.vocab.items()}
    
    def _preprocess(self, text: str) -> List[str]:
        """中英文混合文本预处理"""
        text = text.lower()
        text = re.sub(r'[^\w\s\u4e00-\u9fff，。！？、]', ' ', text)
        tokens = []
        i = 0
        while i < len(text):
            char = text[i]
            if '\u4e00' <= char <= '\u9fff':
                tokens.append(char)
                i += 1
            elif char.isalnum():
                j = i
                while j < len(text) and text[j].isalnum():
                    j += 1
                tokens.append(text[i:j])
                i = j
            elif char.isspace():
                i += 1
            else:
                tokens.append(char)
                i += 1
        return tokens
    
    def fit_on_texts(self, texts: List[str]):
        """从文本建立词汇表"""
        words = set()
        for text in texts:
            words.update(self._preprocess(text))
        
        idx = len(self.vocab)
        for word in sorted(words):
            if word not in self.vocab:
                self.vocab[word] = idx
                self.rev_vocab[idx] = word
                idx += 1
    
    def encode(self, text: str, max_len: Optional[int] = None) -> List[int]:
        """文本→ID序列，加入<SOS>和<EOS>"""
        tokens = self._preprocess(text)
        ids = [self.vocab.get(token, self.special_tokens["<UNK>"]) for token in tokens]
        ids = [self.special_tokens["<SOS>"]] + ids + [self.special_tokens["<EOS>"]]
        
        if max_len:
            if len(ids) > max_len:
                ids = ids[:max_len]
            else:
                ids += [self.special_tokens["<PAD>"]] * (max_len - len(ids))
        return ids
    
    def decode(self, ids: List[int]) -> str:
        """ID序列→文本"""
        words = []
        for idx in ids:
            if idx in self.rev_vocab:
                word = self.rev_vocab[idx]
                if word not in self.special_tokens:
                    words.append(word)
        return self._intelligent_join(words)
    
    def _intelligent_join(self, tokens: List[str]) -> str:
        """智能Token组合成句子"""
        result = []
        i = 0
        while i < len(tokens):
            token = tokens[i]
            if '\u4e00' <= token <= '\u9fff':
                j = i
                while j < len(tokens) and '\u4e00' <= tokens[j] <= '\u9fff':
                    j += 1
                result.append(''.join(tokens[i:j]))
                i = j
            else:
                result.append(token)
                i += 1
        return ' '.join(result)
    
    @property
    def vocab_size(self) -> int:
        return len(self.vocab)


class SharedTokenContext:
    """
    共享 Token 上下文 - 真正的Token级别多轮上下文记忆系统
    
    核心功能：
    1. Token级别的话题关联性检测
    2. 跨话题的记忆关联
    3. 支持任意话题的多轮对话
    4. 基于Token的相似度匹配
    """
    
    def __init__(self, tokenizer: ELR_Tokenizer):
        self.tokenizer = tokenizer
        
        # 对话历史（完整记录）
        self.conversation_history = []  # 所有交互记录
        
        # 话题级别上下文（Token级别）
        self.topics = {}  # {topic_id: {'tokens': set, 'interactions': [], 'created_at': float}}
        
        # 当前话题状态
        self.current_topic_id = None
        self.current_round = 0
        
        # 记忆参数
        self.max_history = 100  # 最大对话历史记录数
        self.max_topics = 50  # 最大话题数
        self.max_rounds_per_topic = 100  # 每话题最大轮数
        self.similarity_threshold = 0.25  # 话题相似度阈值
        
        # Token级别记忆（用于快速相似度计算）
        self.global_token_set = set()  # 全局Token集合
        self.token_to_topics = defaultdict(set)  # Token -> 话题ID映射
    
    def _generate_topic_id(self, text: str) -> str:
        """生成话题ID"""
        tokens = self.tokenizer._preprocess(text)
        # 使用前几个Token的hash作为话题ID
        token_str = ''.join(tokens[:5]) if tokens else 'empty'
        return f"topic_{hash(token_str) % 1000000:06d}"
    
    def _calculate_token_similarity(self, tokens1: List[str], tokens2: List[str]) -> float:
        """
        计算两个Token序列的相似度（Jaccard相似度）
        
        Args:
            tokens1: 第一个Token序列
            tokens2: 第二个Token序列
        
        Returns:
            相似度分数（0-1）
        """
        set1 = set(tokens1)
        set2 = set(tokens2)
        
        if not set1 or not set2:
            return 0.0
        
        intersection = set1 & set2
        union = set1 | set2
        
        return len(intersection) / len(union) if union else 0.0
    
    def _find_most_similar_topic(self, text: str) -> Optional[Tuple[str, float]]:
        """
        查找与当前输入最相似的话题
        
        Args:
            text: 用户输入文本
        
        Returns:
            (话题ID, 相似度) 或 None
        """
        if not self.topics:
            return None
        
        input_tokens = self.tokenizer._preprocess(text)
        best_topic = None
        best_similarity = 0.0
        
        for topic_id, topic_data in self.topics.items():
            topic_tokens = topic_data['tokens']
            similarity = self._calculate_token_similarity(input_tokens, list(topic_tokens))
            
            # 额外检查：是否有共同的重要Token
            input_set = set(input_tokens)
            common_tokens = input_set & topic_tokens
            
            # 如果有至少2个共同Token，提升相似度
            if len(common_tokens) >= 2:
                similarity = max(similarity, 0.3 + len(common_tokens) * 0.1)
            
            if similarity > best_similarity:
                best_similarity = similarity
                best_topic = topic_id
        
        if best_similarity >= self.similarity_threshold:
            return (best_topic, best_similarity)
        
        return None
    
    def add_interaction(self, user_input: str, response: str, topic: str = None):
        """
        添加交互记录（Token级别上下文更新）
        
        Args:
            user_input: 用户输入文本
            response: 系统响应文本
            topic: 话题名称（可选，自动检测时为None）
        """
        # Token化输入和响应
        user_tokens = self.tokenizer._preprocess(user_input)
        response_tokens = self.tokenizer._preprocess(response)
        all_tokens = user_tokens + response_tokens
        
        # 查找或创建话题
        if topic is None:
            similar_topic = self._find_most_similar_topic(user_input)
            if similar_topic:
                topic_id, similarity = similar_topic
                print(f"[Token上下文] 检测到话题延续: {topic_id} (相似度: {similarity:.2f})")
            else:
                topic_id = self._generate_topic_id(user_input)
                print(f"[Token上下文] 创建新话题: {topic_id}")
        else:
            topic_id = topic
        
        # 更新话题上下文
        if topic_id not in self.topics:
            self.topics[topic_id] = {
                'tokens': set(),
                'interactions': [],
                'created_at': time.time(),
                'topic_name': topic if topic else user_input[:20]
            }
        
        # 更新话题Token集合
        self.topics[topic_id]['tokens'].update(all_tokens)
        
        # 更新全局Token集合和Token-话题映射
        for token in all_tokens:
            self.global_token_set.add(token)
            self.token_to_topics[token].add(topic_id)
        
        # 创建交互记录
        interaction = {
            'user_input': user_input,
            'response': response,
            'topic_id': topic_id,
            'timestamp': time.time(),
            'user_tokens': user_tokens,
            'response_tokens': response_tokens,
            'round': len(self.topics[topic_id]['interactions']) + 1
        }
        
        # 添加到对话历史和话题交互
        self.conversation_history.append(interaction)
        self.topics[topic_id]['interactions'].append(interaction)
        
        # 更新当前话题状态
        self.current_topic_id = topic_id
        self.current_round = interaction['round']
        
        # 清理过期数据
        self._cleanup_history()
    
    def _cleanup_history(self):
        """清理过期历史数据"""
        # 限制对话历史
        if len(self.conversation_history) > self.max_history:
            self.conversation_history = self.conversation_history[-self.max_history:]
        
        # 限制话题数
        if len(self.topics) > self.max_topics:
            # 删除最旧的话题
            sorted_topics = sorted(self.topics.items(), key=lambda x: x[1]['created_at'])
            topics_to_remove = sorted_topics[:len(self.topics) - self.max_topics]
            for topic_id, _ in topics_to_remove:
                del self.topics[topic_id]
        
        # 限制每话题的交互数
        for topic_id in list(self.topics.keys()):
            if len(self.topics[topic_id]['interactions']) > self.max_rounds_per_topic:
                self.topics[topic_id]['interactions'] = self.topics[topic_id]['interactions'][-self.max_rounds_per_topic:]
    
    def get_conversation_history(self, max_rounds: int = 25) -> List[Dict]:
        """获取对话历史"""
        return self.conversation_history[-max_rounds:]
    
    def get_topic_context(self, topic_id: str = None, limit: int = 10) -> List[Dict]:
        """
        获取话题上下文
        
        Args:
            topic_id: 话题ID，默认为当前话题
            limit: 返回的交互数量
        
        Returns:
            话题相关的交互记录
        """
        if topic_id is None:
            topic_id = self.current_topic_id
        
        if topic_id not in self.topics:
            return []
        
        return self.topics[topic_id]['interactions'][-limit:]
    
    def get_token_context_window(self, window_size: int = 10) -> List[str]:
        """
        获取Token上下文窗口（用于上下文感知生成）
        
        Args:
            window_size: 上下文窗口大小（交互数）
        
        Returns:
            Token序列（合并的用户输入和响应）
        """
        context_tokens = []
        for interaction in self.conversation_history[-window_size:]:
            context_tokens.extend(interaction['user_tokens'])
            context_tokens.extend(interaction['response_tokens'])
        return context_tokens
    
    def find_similar_interactions(self, text: str, top_k: int = 3) -> List[Dict]:
        """
        基于Token相似度查找相似交互
        
        Args:
            text: 输入文本
            top_k: 返回前k个相似交互
        
        Returns:
            相似交互列表（按相似度排序）
        """
        if not text:
            return []
        
        text_tokens = set(self.tokenizer._preprocess(text))
        results = []
        
        for interaction in self.conversation_history[-50:]:
            ctx_tokens = set(interaction['user_tokens'])
            common_tokens = text_tokens & ctx_tokens
            
            if common_tokens:
                similarity = len(common_tokens) / max(len(text_tokens), len(ctx_tokens))
                # 有多个共同Token时提升相似度
                if len(common_tokens) >= 2:
                    similarity = min(similarity + 0.2, 1.0)
                results.append((similarity, interaction))
        
        results.sort(reverse=True, key=lambda x: x[0])
        return [interaction for _, interaction in results[:top_k]]
    
    def get_current_topic_info(self) -> Dict[str, Any]:
        """获取当前话题信息"""
        if not self.current_topic_id or self.current_topic_id not in self.topics:
            return {
                'topic_id': None,
                'round': 0,
                'total_interactions': 0,
                'token_count': 0,
                'is_new_topic': True
            }
        
        topic_data = self.topics[self.current_topic_id]
        return {
            'topic_id': self.current_topic_id,
            'round': self.current_round,
            'total_interactions': len(topic_data['interactions']),
            'token_count': len(topic_data['tokens']),
            'topic_name': topic_data.get('topic_name', 'unknown'),
            'is_new_topic': len(topic_data['interactions']) <= 1
        }
    
    def switch_topic(self, topic_id: str):
        """切换到指定话题"""
        if topic_id in self.topics:
            self.current_topic_id = topic_id
            self.current_round = len(self.topics[topic_id]['interactions'])
            print(f"[Token上下文] 切换话题: {topic_id}")
    
    def get_all_topics(self) -> List[Dict[str, Any]]:
        """获取所有话题列表"""
        topics = []
        for topic_id, topic_data in self.topics.items():
            topics.append({
                'topic_id': topic_id,
                'topic_name': topic_data.get('topic_name', 'unknown'),
                'created_at': topic_data['created_at'],
                'interaction_count': len(topic_data['interactions']),
                'token_count': len(topic_data['tokens']),
                'is_current': topic_id == self.current_topic_id
            })
        return sorted(topics, key=lambda x: x['created_at'], reverse=True)


class SimpleTokenizer:
    """
    兼容旧版的 SimpleTokenizer
    新代码请使用 ELR_Tokenizer
    """
    
    def __init__(self):
        self.vocab = {}
        self.inv_vocab = {}
        self.special_tokens = {
            "<PAD>": 0,
            "<START>": 1,
            "<END>": 2,
            "<UNK>": 3
        }
    
    def _preprocess(self, text: str) -> List[str]:
        text = text.lower()
        text = re.sub(r'[^\w\s\u4e00-\u9fff，。！？、]', ' ', text)
        tokens = []
        i = 0
        while i < len(text):
            char = text[i]
            if '\u4e00' <= char <= '\u9fff':
                tokens.append(char)
                i += 1
            elif char.isalnum():
                j = i
                while j < len(text) and text[j].isalnum():
                    j += 1
                tokens.append(text[i:j])
                i = j
            elif char.isspace():
                i += 1
            else:
                tokens.append(char)
                i += 1
        return tokens
    
    def build_vocab(self, texts: List[str]):
        words = set()
        for text in texts:
            words.update(self._preprocess(text))
        
        vocab = dict(self.special_tokens)
        idx = len(vocab)
        for word in sorted(words):
            vocab[word] = idx
            idx += 1
        
        self.vocab = vocab
        self.inv_vocab = {v: k for k, v in vocab.items()}
    
    def encode(self, text: str) -> List[int]:
        tokens = self._preprocess(text)
        ids = []
        for token in tokens:
            ids.append(self.vocab.get(token, self.special_tokens["<UNK>"]))
        return ids
    
    def decode(self, ids: List[int]) -> str:
        words = []
        for idx in ids:
            if idx in self.inv_vocab:
                word = self.inv_vocab[idx]
                if word not in self.special_tokens:
                    words.append(word)
        return self._intelligent_join(words)
    
    def _intelligent_join(self, tokens: List[str]) -> str:
        result = []
        i = 0
        while i < len(tokens):
            token = tokens[i]
            if '\u4e00' <= token <= '\u9fff':
                j = i
                while j < len(tokens) and '\u4e00' <= tokens[j] <= '\u9fff':
                    j += 1
                result.append(''.join(tokens[i:j]))
                i = j
            else:
                result.append(token)
                i += 1
        return ' '.join(result)


class TokenDrivenThinking:
    """
    Token驱动的深度思考引擎
    - 逐Token分析思考
    - 多步推理追踪
    - 思考过程记录
    """
    
    def __init__(self, tokenizer: SimpleTokenizer):
        self.tokenizer = tokenizer
        self.thinking_steps = []
        self.thought_tokens = []
    
    def deep_thinking_analyze(self, user_input: str) -> Dict[str, Any]:
        input_tokens = self.tokenizer.encode(user_input)
        
        analysis = {
            'input_tokens': input_tokens,
            'input_length': len(input_tokens),
            'complexity': self._calculate_complexity(input_tokens),
            'thinking_steps': [],
            'final_answer_tokens': []
        }
        
        step1 = self._step1_understand_intent(user_input, input_tokens)
        analysis['thinking_steps'].append(step1)
        
        step2 = self._step2_knowledge_retrieval(user_input, input_tokens)
        analysis['thinking_steps'].append(step2)
        
        step3 = self._step3_reasoning(user_input, input_tokens)
        analysis['thinking_steps'].append(step3)
        
        return analysis
    
    def _calculate_complexity(self, tokens: List[int]) -> float:
        base = min(len(tokens) / 20.0, 1.0)
        unknown = sum(1 for t in tokens if t == self.tokenizer.special_tokens.get("<UNK>", 3))
        unknown_ratio = unknown / len(tokens) if tokens else 0
        return base * 0.7 + unknown_ratio * 0.3
    
    def _step1_understand_intent(self, text: str, tokens: List[int]) -> Dict[str, Any]:
        intent = 'unknown'
        intent_patterns = {
            'question': ['什么', '怎么', '如何', '为什么', '？', '?'],
            'command': ['做', '开始', '停止', '执行'],
            'statement': ['我', '觉得', '认为', '是']
        }
        
        for intent_type, patterns in intent_patterns.items():
            if any(p in text for p in patterns):
                intent = intent_type
                break
        
        return {
            'step': 1,
            'name': '理解意图',
            'intent': intent,
            'tokens_analyzed': len(tokens)
        }
    
    def _step2_knowledge_retrieval(self, text: str, tokens: List[int]) -> Dict[str, Any]:
        keywords = self._extract_keywords(text)
        return {
            'step': 2,
            'name': '知识检索',
            'keywords_found': keywords,
            'knowledge_available': len(keywords) > 0
        }
    
    def _step3_reasoning(self, text: str, tokens: List[int]) -> Dict[str, Any]:
        return {
            'step': 3,
            'name': '推理与综合',
            'reasoning_path': ['分析输入', '检索知识', '推理结论'],
            'confidence': 0.7
        }
    
    def _extract_keywords(self, text: str) -> List[str]:
        stop_words = {'的', '了', '在', '是', '我', '有', '和', '就', '不', '人', '都', '一', '一个', '上', '也', '很', '到', '说', '要', '去', '你', '会', '着', '没有', '看', '好', '自己', '这'}
        words = self._preprocess(text)
        return [w for w in words if w not in stop_words and len(w) > 1]
    
    def _preprocess(self, text: str) -> List[str]:
        return self.tokenizer._preprocess(text)


class MarkovLanguageModel:
    """简单的马尔可夫语言模型"""
    
    def __init__(self, order: int = 2):
        self.order = order
        self.ngrams = defaultdict(list)
    
    def train(self, texts: List[str]):
        for text in texts:
            tokens = text.split()
            for i in range(len(tokens) - self.order):
                ngram = tuple(tokens[i:i+self.order])
                next_token = tokens[i+self.order]
                self.ngrams[ngram].append(next_token)
    
    def generate(self, seed: str, length: int = 20) -> str:
        tokens = seed.split()
        if len(tokens) < self.order:
            return seed
        
        result = tokens.copy()
        for _ in range(length):
            ngram = tuple(result[-self.order:])
            if ngram in self.ngrams:
                next_token = random.choice(self.ngrams[ngram])
                result.append(next_token)
            else:
                break
        return ' '.join(result)


# 训练语料
ELR_SELLM_TRAINING_CORPUS = [
    "和清寂静是 ELR 的核心理念",
    "碳硅协同是我们的协作方式",
    "左脑负责快速响应，右脑负责深度思考",
    "神经元动态记忆用于灵感涌现",
    "心域瞬时记忆用于价值评估",
    "Token 上下文是多轮对话的基础",
    "Tree of Thoughts 是树状推理方法",
    "启蒙灯塔是我们的项目名称"
]

DIALOG_TRAINING_CORPUS = [
    "你好，我是清源",
    "有什么可以帮助你的？",
    "让我思考一下这个问题",
    "这是一个很好的想法",
    "我会继续学习的"
]


def create_enhanced_token_system() -> Tuple[ELR_Tokenizer, SharedTokenContext]:
    """
    创建增强的 Token 系统
    返回统一的 Tokenizer 和共享上下文
    """
    tokenizer = ELR_Tokenizer()
    tokenizer.fit_on_texts(ELR_SELLM_TRAINING_CORPUS + DIALOG_TRAINING_CORPUS)
    
    shared_context = SharedTokenContext(tokenizer)
    
    return tokenizer, shared_context


# 全局单例
_global_tokenizer: Optional[ELR_Tokenizer] = None
_global_context: Optional[SharedTokenContext] = None


def get_global_tokenizer() -> ELR_Tokenizer:
    """获取全局 Tokenizer"""
    global _global_tokenizer
    if _global_tokenizer is None:
        _global_tokenizer, _ = create_enhanced_token_system()
    return _global_tokenizer


def get_global_context() -> SharedTokenContext:
    """获取全局共享上下文"""
    global _global_context
    if _global_context is None:
        _, _global_context = create_enhanced_token_system()
    return _global_context

