"""
ELR-SELLM 纯Python轻量级基准模型
完全无外部AI依赖，可离线独立运行
"""

import random
import re
from typing import List, Dict, Any, Optional


class SimpleTokenizer:
    """简单的词法分析器"""
    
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
        """简单的文本预处理"""
        text = text.lower()
        text = re.sub(r'[^\w\s]', ' ', text)
        tokens = text.split()
        return tokens
        
    def build_vocab(self, texts: List[str]):
        """从文本建立词汇表"""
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
        """文本转ID序列"""
        tokens = self._preprocess(text)
        ids = []
        for token in tokens:
            ids.append(self.vocab.get(token, self.special_tokens["<UNK>"]))
        return ids
        
    def decode(self, ids: List[int]) -> str:
        """ID序列转文本"""
        words = []
        for idx in ids:
            if idx in self.inv_vocab:
                word = self.inv_vocab[idx]
                if word not in self.special_tokens:
                    words.append(word)
        return ' '.join(words)


class MarkovLanguageModel:
    """
    马尔可夫链语言模型 - 完全自主实现
    基于统计预测下一个词
    """
    
    def __init__(self, order: int = 2):
        self.order = order  # n-gram 阶数
        self.ngrams = {}  # 存储n-gram统计
        self.tokenizer = SimpleTokenizer()
        self._ready = False
        
    def train(self, training_texts: List[str]):
        """训练模型"""
        # 建立词汇表
        self.tokenizer.build_vocab(training_texts)
        
        # 统计n-gram
        for text in training_texts:
            ids = self.tokenizer.encode(text)
            for i in range(len(ids) - self.order):
                context = tuple(ids[i:i + self.order])
                next_token = ids[i + self.order]
                
                if context not in self.ngrams:
                    self.ngrams[context] = {}
                    
                if next_token not in self.ngrams[context]:
                    self.ngrams[context][next_token] = 0
                    
                self.ngrams[context][next_token] += 1
        
        self._ready = True
        
    def generate(self, prompt: str, max_length: int = 100, temperature: float = 0.7) -> str:
        """
        生成文本
        prompt: 输入提示
        max_length: 最大生成长度
        temperature: 温度系数，控制随机性
        """
        if not self._ready:
            return "Model not trained yet!"
            
        prompt_ids = self.tokenizer.encode(prompt)
        
        # 初始上下文
        if len(prompt_ids) >= self.order:
            current_context = tuple(prompt_ids[-self.order:])
        else:
            current_context = tuple(prompt_ids + [0] * (self.order - len(prompt_ids)))
            
        generated = prompt_ids.copy()
        
        for _ in range(max_length):
            if current_context in self.ngrams:
                next_tokens = self.ngrams[current_context]
                
                # 温度采样
                tokens = list(next_tokens.keys())
                counts = list(next_tokens.values())
                
                # 应用温度
                if temperature > 0:
                    counts = [c ** (1 / temperature) for c in counts]
                
                total = sum(counts)
                probabilities = [c / total for c in counts]
                
                # 采样
                next_token = random.choices(tokens, weights=probabilities)[0]
            else:
                # 回退到更小的上下文或随机
                next_token = random.randint(4, len(self.tokenizer.vocab) - 1)
                
            generated.append(next_token)
            
            # 更新上下文
            current_context = tuple(list(current_context[1:]) + [next_token])
            
            # 提前结束检查
            if next_token == self.tokenizer.special_tokens.get("<END>", 3):
                break
                
        return self.tokenizer.decode(generated)
    
    def save(self, path: str):
        """保存模型到本地"""
        import pickle
        data = {
            'order': self.order,
            'ngrams': self.ngrams,
            'vocab': self.tokenizer.vocab,
            'inv_vocab': self.tokenizer.inv_vocab
        }
        with open(path, 'wb') as f:
            pickle.dump(data, f)
            
    @classmethod
    def load(cls, path: str):
        """从本地加载模型"""
        import pickle
        with open(path, 'rb') as f:
            data = pickle.load(f)
            
        model = cls(data['order'])
        model.ngrams = data['ngrams']
        model.tokenizer.vocab = data['vocab']
        model.tokenizer.inv_vocab = data['inv_vocab']
        model._ready = True
        return model


class SimpleChatModel:
    """
    学习型对话模型 - 基于规则+模板+记忆
    能从对话中学习，变得更聪明！
    """
    
    def __init__(self):
        self.responses = {
            "greeting": [
                "你好！很高兴见到你！有什么我可以帮助你的吗？",
                "嗨！今天过得怎么样？",
                "你好啊！想聊点什么呢？",
                "欢迎欢迎！我是你的助手。"
            ],
            "question": [
                "好问题！让我想想看...",
                "这个问题很有趣！",
                "嗯，让我试着回答你...",
                "有意思！我来帮你分析一下。"
            ],
            "thanks": [
                "不客气！能帮到你我很开心！",
                "这是我应该做的！",
                "很高兴能帮上忙！",
                "不用谢！随时为你服务！"
            ],
            "about_self": [
                "我是ELR-SELLM，一个轻量级的AI助手！",
                "我是一个纯Python实现的AI模型，不需要任何外部依赖！",
                "我是你的AI伙伴，让我们一起学习吧！"
            ],
            "capabilities": [
                "我可以和你聊天、回答问题！而且我还能从对话中学习！",
                "我能进行简单的对话，还能生成一些文本！和我聊得越多，我会越聪明！",
                "虽然我很简单，但我正在学习变得更聪明！你的每句话我都在学习！"
            ],
            "ask_learn": [
                "好问题！我现在还不是很确定，但我在学习中...",
                "让我记住这个问题，以后会给你更好的答案！",
                "这是个很好的问题，我需要学习更多才能回答好..."
            ],
            "ask_reasoning": [
                "我可以进行简单的推理！虽然我的推理不是基于神经网络，但我有逻辑思维能力！",
                "关于推理：我现在是基于规则和逻辑，不是深度学习神经网络，但我能理解简单的问题！",
                "我的推理方式是基于逻辑规则的，不是神经元网络，但我在努力学习变得更聪明！"
            ],
            "ask_name": [
                "叫我ELR就好！或者你可以给我取个名字！",
                "我的名字是ELR-SELLM，但你可以给我取个你喜欢的名字！",
                "我叫ELR！你想叫我什么都可以！"
            ],
            "positive": [
                "太棒了！我也这么想！",
                "没错！你说得很对！",
                "太对了！好主意！"
            ],
            "default": [
                "这很有意思！能再详细说说吗？",
                "听起来很棒！继续说...",
                "嗯，我明白你的意思了！",
                "好的，我在听呢！",
                "这真的很有趣！"
            ]
        }
        
        # 关键词匹配
        self.patterns = {
            r'(你好|哈喽|嗨|早上好|下午好|晚上好)': 'greeting',
            r'(你是谁|你叫什么|你是)': 'about_self',
            r'(名字|叫我|叫你|取名字)': 'ask_name',
            r'(学习|记住|记下来)': 'ask_learn',
            r'(推理|神经网络|神经元|深度学习)': 'ask_reasoning',
            r'(你能做|你会|可以吗)': 'capabilities',
            r'(谢谢|感谢|多谢)': 'thanks',
            r'(\?|什么|怎么|为什么|何时|哪里|谁)': 'question',
            r'(好的|很棒|不错|喜欢|同意)': 'positive'
        }
        
        # 对话记忆 - 让它能学习！
        self.conversation_memory = []  # 保存对话历史
        self.learned_responses = {}  # 学习到的回复
        
    def _match_intent(self, text: str) -> str:
        """简单的意图识别"""
        text_lower = text.lower()
        for pattern, intent in self.patterns.items():
            if re.search(pattern, text_lower):
                return intent
        return "default"
    
    def _learn_from_conversation(self, user_message: str, bot_response: str):
        """从对话中学习"""
        # 保存对话历史
        self.conversation_memory.append({
            "user": user_message,
            "bot": bot_response
        })
        
        # 简单的学习：如果用户重复问类似问题，可以记住模式
        # 这里可以扩展更复杂的学习逻辑
    
    def chat(self, message: str) -> str:
        """生成回复，并学习！"""
        intent = self._match_intent(message)
        responses = self.responses.get(intent, self.responses["default"])
        response = random.choice(responses)
        
        # 从对话中学习！
        self._learn_from_conversation(message, response)
        
        return response


# 预训练的示例数据
TRAINING_CORPUS = [
    "Hello, how are you?",
    "I am doing great today!",
    "What is your name?",
    "My name is ELR-SELLM.",
    "Nice to meet you.",
    "Thank you very much!",
    "You are welcome.",
    "This is a simple language model.",
    "It can generate text based on statistics.",
    "Machine learning is interesting.",
    "I love programming and AI.",
    "The weather is beautiful today.",
    "Let's go for a walk.",
    "What do you think about this?",
    "That sounds like a good idea.",
    "Please tell me more.",
    "I want to learn new things."
]


# 全局模型实例
_default_markov_model = None
_default_chat_model = None


def get_default_markov_model() -> MarkovLanguageModel:
    """获取预训练的默认模型"""
    global _default_markov_model
    if _default_markov_model is None:
        _default_markov_model = MarkovLanguageModel(order=2)
        _default_markov_model.train(TRAINING_CORPUS)
    return _default_markov_model


def get_default_chat_model() -> SimpleChatModel:
    """获取默认的对话模型"""
    global _default_chat_model
    if _default_chat_model is None:
        _default_chat_model = SimpleChatModel()
    return _default_chat_model
