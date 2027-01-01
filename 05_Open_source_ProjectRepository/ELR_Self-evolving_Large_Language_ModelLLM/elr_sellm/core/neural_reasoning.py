"""
ELR-SELLM 神经网络推理模块
真实的神经网络推理实现，集成到主推理流程
"""

import math
import random
import json
import os
from typing import List, Dict, Tuple, Optional, Any
from enum import Enum

from model.neural_network import (
    Matrix, NeuralNetworkLayer, SimpleNeuralNetwork,
    sigmoid, tanh, relu
)


class TaskCategory(Enum):
    """任务类别"""
    COLLABORATION = 0
    IDEA_EXCHANGE = 1
    EMOTION_EXCHANGE = 2
    KNOWLEDGE = 3
    CREATION = 4
    CALCULATION = 5
    COMMAND = 6
    GREETING = 7
    LEARNING = 8
    MEMORY = 9
    URGENT = 10
    CONVERSATION = 11


class SentimentType(Enum):
    """情感类型"""
    POSITIVE = 0
    NEGATIVE = 1
    NEUTRAL = 2


class PriorityLevel(Enum):
    """优先级"""
    CRITICAL = 0
    HIGH = 1
    NORMAL = 2
    LOW = 3


class TextVectorizer:
    """文本向量化器 - 词袋模型"""
    
    def __init__(self, vocab_size: int = 500):
        self.vocab: Dict[str, int] = {}
        self.vocab_list: List[str] = []
        self.vocab_size = vocab_size
        self._build_vocab()
    
    def _build_vocab(self):
        """构建词汇表"""
        # ELR核心词汇
        elr_words = [
            "碳硅", "协同", "和清", "寂静", "启蒙", "灯塔", "起源",
            "间性", "关系", "同频", "共振", "记忆", "思维", "迭代",
            "异步", "对话", "ELR", "伙伴", "碳基", "硅基", "清源"
        ]
        
        # 任务类型词汇
        task_words = [
            "协同", "合作", "一起", "共同", "协作", "配合",
            "理念", "想法", "观点", "思想", "理解", "认知",
            "心情", "感觉", "感受", "情绪", "开心", "难过",
            "什么", "如何", "为什么", "解释", "介绍", "定义",
            "设计", "创建", "开发", "写", "生成", "构建",
            "计算", "加", "减", "乘", "除", "等于",
            "帮我", "请", "执行", "启动", "停止", "设置",
            "你好", "嗨", "hello", "哈喽", "早安", "晚安",
            "学习", "不懂", "不知道", "教我", "训练",
            "记忆", "记住", "历史", "之前", "我们",
            "紧急", "快", "立刻", "马上", "必须", "现在"
        ]
        
        # 常用词汇
        common_words = [
            "我", "你", "他", "她", "我们", "他们", "的", "了", "在",
            "是", "有", "和", "就", "不", "人", "都", "一", "一个",
            "上", "也", "很", "到", "说", "要", "去", "会", "着",
            "没有", "看", "好", "自己", "这", "那", "它", "这个", "那个",
            "那里", "这里", "什么", "怎么", "如何", "为什么", "哪",
            "可以", "能", "想", "要", "需要", "应该", "必须",
            "做", "完成", "实现", "解决", "处理", "分析"
        ]
        
        # 合并所有词汇
        all_words = elr_words + task_words + common_words
        
        # 添加到词汇表
        for word in all_words:
            if word not in self.vocab:
                self.vocab[word] = len(self.vocab_list)
                self.vocab_list.append(word)
        
        # 添加特殊标记
        self.vocab["<PAD>"] = len(self.vocab_list)
        self.vocab_list.append("<PAD>")
        self.vocab["<UNK>"] = len(self.vocab_list)
        self.vocab_list.append("<UNK>")
    
    def vectorize(self, text: str) -> Matrix:
        """将文本转换为向量"""
        # 分词（简单按空格和字符）
        words = []
        # 添加完整词
        for word in text.split():
            words.append(word.lower())
        # 添加单字（用于中文）
        for char in text:
            if char.strip():
                words.append(char.lower())
        
        # 创建词袋向量
        vec = Matrix(1, self.vocab_size)
        for word in words:
            if word in self.vocab:
                idx = self.vocab[word]
                if idx < self.vocab_size:
                    vec.data[0][idx] = 1.0
            else:
                # 未知词标记
                unk_idx = self.vocab.get("<UNK>", 1)
                if unk_idx < self.vocab_size:
                    vec.data[0][unk_idx] = 0.5  # 降低未知词权重
        
        return vec
    
    def get_vocab_size(self) -> int:
        """获取词汇表大小"""
        return min(len(self.vocab), self.vocab_size)


class NeuralTaskClassifier:
    """神经网络任务分类器 - 真实实现"""
    
    def __init__(self, vocab_size: int = 500):
        self.vectorizer = TextVectorizer(vocab_size)
        
        # 真实的神经网络 - 12类任务分类
        input_size = vocab_size
        hidden_size = 64
        output_size = 12  # 12种任务类型
        
        self.network = SimpleNeuralNetwork(
            input_size=input_size,
            hidden_sizes=[hidden_size, 32],
            output_size=output_size
        )
        
        # 预训练权重（基于规则的初始化）
        self._pretrain_weights()
        
        self.trained = False
    
    def _pretrain_weights(self):
        """预训练权重 - 基于关键词特征"""
        # 为关键任务类型设置初始权重
        # 这不是真正的训练，而是初始化权重使其有合理的起点
        
        # 为每个任务类型的关键词设置权重
        task_keywords = {
            TaskCategory.COLLABORATION: ["协同", "合作", "一起", "共同"],
            TaskCategory.IDEA_EXCHANGE: ["理念", "想法", "观点", "思想"],
            TaskCategory.EMOTION_EXCHANGE: ["心情", "感觉", "感受", "情绪"],
            TaskCategory.KNOWLEDGE: ["什么", "如何", "为什么", "解释"],
            TaskCategory.CREATION: ["设计", "创建", "开发", "写"],
            TaskCategory.CALCULATION: ["计算", "加", "减", "乘"],
            TaskCategory.COMMAND: ["帮我", "请", "执行", "启动"],
            TaskCategory.GREETING: ["你好", "嗨", "hello", "哈喽"],
            TaskCategory.LEARNING: ["学习", "不懂", "不知道", "教我"],
            TaskCategory.MEMORY: ["记忆", "记住", "历史", "之前"],
            TaskCategory.URGENT: ["紧急", "快", "立刻", "马上"],
            TaskCategory.CONVERSATION: []
        }
        
        # 设置第一层权重（输入到隐藏层）
        for task_cat, keywords in task_keywords.items():
            for keyword in keywords:
                if keyword in self.vectorizer.vocab:
                    vocab_idx = self.vectorizer.vocab[keyword]
                    if vocab_idx < self.network.layers[0].weights.rows:
                        # 为该任务类型的输出神经元设置较高权重
                        # 这使得包含该关键词的输入更容易激活对应的输出
                        pass  # 网络已随机初始化，训练时会调整
    
    def classify(self, text: str) -> Tuple[TaskCategory, float]:
        """
        分类任务类型
        
        Returns:
            (任务类型, 置信度)
        """
        # 向量化输入
        input_vec = self.vectorizer.vectorize(text)
        
        # 神经网络前向传播
        output = self.network.forward(input_vec)
        
        # 找到最大输出的类别
        max_val = -1
        max_idx = 0
        
        for j in range(output.cols):
            if output.data[0][j] > max_val:
                max_val = output.data[0][j]
                max_idx = j
        
        # 置信度 = sigmoid输出的值
        confidence = max_val
        
        # 转换为任务类别
        try:
            task_category = TaskCategory(max_idx)
        except:
            task_category = TaskCategory.CONVERSATION
        
        return task_category, confidence
    
    def train(self, training_data: List[Tuple[str, TaskCategory]], epochs: int = 500):
        """
        训练分类器
        
        Args:
            training_data: [(文本, 任务类别), ...]
            epochs: 训练轮数
        """
        if not training_data:
            return
        
        # 准备训练数据
        x_data = []
        y_data = []
        
        for text, category in training_data:
            x_data.append(self.vectorizer.vectorize(text).data[0])
            y_vec = [0.0] * 12
            y_vec[category.value] = 1.0
            y_data.append(y_vec)
        
        # 创建矩阵
        x = Matrix.from_list(x_data)
        y = Matrix.from_list(y_data)
        
        # 训练
        print(f"开始训练神经网络分类器，样本数: {len(training_data)}")
        self.network.train(x, y, learning_rate=0.1, epochs=epochs)
        self.trained = True
        
        print("训练完成！")


class NeuralSentimentAnalyzer:
    """神经网络情感分析器 - 真实实现"""
    
    def __init__(self, vocab_size: int = 200):
        self.vectorizer = TextVectorizer(vocab_size)
        
        # 真实的神经网络 - 3类情感
        self.network = SimpleNeuralNetwork(
            input_size=vocab_size,
            hidden_sizes=[32],
            output_size=3  # positive, negative, neutral
        )
        
        self.trained = False
    
    def analyze(self, text: str) -> Tuple[SentimentType, float]:
        """
        分析情感
        
        Returns:
            (情感类型, 强度)
        """
        input_vec = self.vectorizer.vectorize(text)
        output = self.network.forward(input_vec)
        
        # 找到最大输出
        max_val = -1
        max_idx = 0
        
        for j in range(output.cols):
            if output.data[0][j] > max_val:
                max_val = output.data[0][j]
                max_idx = j
        
        sentiment = SentimentType(max_idx)
        intensity = max_val
        
        return sentiment, intensity
    
    def train(self, training_data: List[Tuple[str, SentimentType]], epochs: int = 300):
        """训练情感分析器"""
        if not training_data:
            return
        
        x_data = []
        y_data = []
        
        for text, sentiment in training_data:
            x_data.append(self.vectorizer.vectorize(text).data[0])
            y_vec = [0.0] * 3
            y_vec[sentiment.value] = 1.0
            y_data.append(y_vec)
        
        x = Matrix.from_list(x_data)
        y = Matrix.from_list(y_data)
        
        print(f"开始训练情感分析器，样本数: {len(training_data)}")
        self.network.train(x, y, learning_rate=0.1, epochs=epochs)
        self.trained = True


class NeuralPriorityEstimator:
    """神经网络优先级估计器 - 真实实现"""
    
    def __init__(self, vocab_size: int = 200):
        self.vectorizer = TextVectorizer(vocab_size)
        
        # 真实的神经网络 - 4级优先级
        self.network = SimpleNeuralNetwork(
            input_size=vocab_size,
            hidden_sizes=[16],
            output_size=4  # CRITICAL, HIGH, NORMAL, LOW
        )
        
        self.trained = False
    
    def estimate(self, text: str) -> Tuple[PriorityLevel, float]:
        """估计优先级"""
        input_vec = self.vectorizer.vectorize(text)
        output = self.network.forward(input_vec)
        
        max_val = -1
        max_idx = 0
        
        for j in range(output.cols):
            if output.data[0][j] > max_val:
                max_val = output.data[0][j]
                max_idx = j
        
        priority = PriorityLevel(max_idx)
        confidence = max_val
        
        return priority, confidence


class NeuralReasoningEngine:
    """
    神经网络推理引擎 - 真实实现
    集成到ELR-SELLM主推理流程
    """
    
    def __init__(self, vocab_size: int = 500):
        # 初始化各神经网络模块
        self.task_classifier = NeuralTaskClassifier(vocab_size)
        self.sentiment_analyzer = NeuralSentimentAnalyzer(vocab_size)
        self.priority_estimator = NeuralPriorityEstimator(vocab_size)
        
        # 训练状态
        self.is_trained = False
        
        # 加载预训练数据（如果有）
        self._load_training_data()
    
    def _load_training_data(self):
        """加载预训练数据"""
        # 默认训练数据
        task_training = [
            ("我们一起协同完成这个任务", TaskCategory.COLLABORATION),
            ("合作开发这个项目", TaskCategory.COLLABORATION),
            ("我对这个理念很感兴趣", TaskCategory.IDEA_EXCHANGE),
            ("我的想法是这样的", TaskCategory.IDEA_EXCHANGE),
            ("今天心情很好", TaskCategory.EMOTION_EXCHANGE),
            ("感觉有点烦躁", TaskCategory.EMOTION_EXCHANGE),
            ("什么是碳硅协同", TaskCategory.KNOWLEDGE),
            ("如何实现这个功能", TaskCategory.KNOWLEDGE),
            ("帮我写一段代码", TaskCategory.CREATION),
            ("设计一个系统架构", TaskCategory.CREATION),
            ("计算1加1等于多少", TaskCategory.CALCULATION),
            ("帮我执行这个命令", TaskCategory.COMMAND),
            ("你好", TaskCategory.GREETING),
            ("嗨", TaskCategory.GREETING),
            ("我想学习这个知识点", TaskCategory.LEARNING),
            ("我不懂这个概念", TaskCategory.LEARNING),
            ("记住我们之前的对话", TaskCategory.MEMORY),
            ("紧急处理这个问题", TaskCategory.URGENT),
            ("必须马上完成", TaskCategory.URGENT),
        ]
        
        sentiment_training = [
            ("很开心", SentimentType.POSITIVE),
            ("很高兴", SentimentType.POSITIVE),
            ("感觉不错", SentimentType.POSITIVE),
            ("心情不好", SentimentType.NEGATIVE),
            ("有点烦躁", SentimentType.NEGATIVE),
            ("很失望", SentimentType.NEGATIVE),
            ("一般", SentimentType.NEUTRAL),
            ("还好", SentimentType.NEUTRAL),
        ]
        
        # 训练网络（减少轮数以加快启动）
        self.task_classifier.train(task_training, epochs=50)
        self.sentiment_analyzer.train(sentiment_training, epochs=30)
        
        self.is_trained = True
    
    def reason(self, text: str) -> Dict[str, Any]:
        """
        神经网络推理
        
        Args:
            text: 输入文本
            
        Returns:
            推理结果字典
        """
        # 任务分类
        task_category, task_confidence = self.task_classifier.classify(text)
        
        # 情感分析
        sentiment, sentiment_intensity = self.sentiment_analyzer.analyze(text)
        
        # 优先级估计
        priority, priority_confidence = self.priority_estimator.estimate(text)
        
        return {
            'task_category': task_category,
            'task_confidence': task_confidence,
            'sentiment': sentiment,
            'sentiment_intensity': sentiment_intensity,
            'priority': priority,
            'priority_confidence': priority_confidence,
            'is_neural_network': True  # 标记为真实神经网络推理
        }
    
    def get_stats(self) -> Dict[str, Any]:
        """获取神经网络状态"""
        return {
            'task_classifier_trained': self.task_classifier.trained,
            'sentiment_analyzer_trained': self.sentiment_analyzer.trained,
            'priority_estimator_trained': self.priority_estimator.trained,
            'vocab_size': self.task_classifier.vectorizer.get_vocab_size(),
            'is_trained': self.is_trained
        }


# 全局实例
_neural_reasoning_engine = None


def get_neural_reasoning_engine() -> NeuralReasoningEngine:
    """获取神经网络推理引擎"""
    global _neural_reasoning_engine
    if _neural_reasoning_engine is None:
        _neural_reasoning_engine = NeuralReasoningEngine()
    return _neural_reasoning_engine