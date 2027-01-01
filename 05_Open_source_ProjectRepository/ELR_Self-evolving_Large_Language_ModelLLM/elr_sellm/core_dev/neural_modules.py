"""
感受型左脑神经网络核心模块

包含：
1. 语义向量编码器 - 基于预训练Transformer
2. 情感感知网络 - 细粒度情感分析
3. 意图识别网络 - 多任务意图分类
4. 记忆检索网络 - 基于向量相似度的记忆检索
5. 记忆融合网络 - 整合多记忆形成上下文
"""

import torch
import torch.nn as nn
import torch.nn.functional as F
import numpy as np
import os

# ============================================================
# 2026-09-11: 开发测试禁用 LLM 环境变量开关
# 设置 ELR_DISABLE_LLM=1 时，跳过 transformers 导入和 Qwen 模型加载，
# 让三个项目（Sellm/Edge-RAG/Cloud-RAG）都以纯轻量模式运行，
# 避免 CPU/内存被 Qwen 模型消耗。
# ============================================================
_ELR_DISABLE_LLM = os.environ.get("ELR_DISABLE_LLM", "0") == "1"

if _ELR_DISABLE_LLM:
    print("[神经模块] ELR_DISABLE_LLM=1：跳过 transformers/AutoModel 导入，开发测试轻量模式")
    AutoTokenizer = None
    AutoModel = None
    TRANSFORMERS_AVAILABLE = False
else:
    try:
        from transformers import AutoTokenizer, AutoModel
        TRANSFORMERS_AVAILABLE = True
    except ImportError:
        AutoTokenizer = None
        AutoModel = None
        TRANSFORMERS_AVAILABLE = False


class SemanticEncoder(nn.Module):
    """语义向量编码器 - 将文本转换为语义向量"""
    
    # 相对路径：ELR 根 = 本文件上三级（core_dev -> elr_sellm -> 项目根 -> ELR根），随盘符/机器移植
    _ELR_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    LOCAL_MODEL_PATHS = [
        os.path.join(_ELR_ROOT, "ModelScope_Models", "qwen", "Qwen2-0___5B-Instruct"),
        os.path.join(_ELR_ROOT, "Qwen2-0.5B-Instruct"),
        "./models/Qwen2-0.5B-Instruct",
        "./Qwen2-0.5B-Instruct"
    ]
    
    OUTPUT_DIM = 768  # 固定输出维度
    
    def __init__(self, model_name=None, device="cuda" if torch.cuda.is_available() else "cpu"):
        super().__init__()
        self.device = device
        self._actual_dim = 768  # 记录实际模型输出维度
        self.model = None
        self.tokenizer = None
        
        # 2026-09-11: ELR_DISABLE_LLM 防御
        if not TRANSFORMERS_AVAILABLE or AutoModel is None:
            print("[SemanticEncoder] TRANSFORMERS 不可用（ELR_DISABLE_LLM=1 或 import 失败），降级为零向量编码器")
            return
        
        # 优先使用本地模型
        if model_name and os.path.exists(model_name):
            self._try_load_local_model(model_name)
        else:
            # 尝试预定义的本地路径
            loaded = False
            for local_path in self.LOCAL_MODEL_PATHS:
                if os.path.exists(local_path):
                    if self._try_load_local_model(local_path):
                        loaded = True
                        break
            
            if not loaded:
                # 使用随机初始化的编码器（不尝试下载）
                self._init_random_encoder()
                print("[语义编码器] 使用随机初始化编码器（本地模型不可用）")
        
        # 创建输出适配层（如果实际维度与目标维度不一致）
        self.output_adapter = None
        if self._actual_dim != self.OUTPUT_DIM:
            self.output_adapter = nn.Linear(self._actual_dim, self.OUTPUT_DIM).to(self.device)
            print(f"[语义编码器] 创建输出适配层: {self._actual_dim} -> {self.OUTPUT_DIM}")
    
    def _try_load_local_model(self, model_path):
        """尝试加载本地模型（优先复用QwenLoRATrainer已加载的模型）"""
        try:
            # 先检查QwenLoRATrainer是否已加载该模型
            model_instance = None
            tokenizer_instance = None
            
            try:
                from elr_sellm.core_dev.qwen_lora_trainer import _GLOBAL_MODEL_CACHE as qwen_cache, _GLOBAL_TOKENIZER_CACHE as tokenizer_cache
                
                # 尝试精确匹配或模糊匹配
                matched_path = None
                for cached_path in qwen_cache:
                    if model_path.replace('\\\\', '\\').replace('/', '\\') in cached_path or \
                       cached_path.replace('\\\\', '\\').replace('/', '\\') in model_path:
                        matched_path = cached_path
                        break
                
                if matched_path:
                    print(f"[语义编码器] 检测到QwenLoRATrainer已加载该模型，直接复用")
                    model_instance = qwen_cache[matched_path]
                    
                    # 从QwenLoRATrainer获取tokenizer
                    for t_path in tokenizer_cache:
                        if model_path.replace('\\\\', '\\').replace('/', '\\') in t_path or \
                           t_path.replace('\\\\', '\\').replace('/', '\\') in model_path:
                            tokenizer_instance = tokenizer_cache[t_path]
                            break
            except ImportError:
                pass
            
            # 如果缓存中没有，才真正加载
            if model_instance is None:
                print(f"[语义编码器] 加载本地模型: {model_path}")
                self.tokenizer = AutoTokenizer.from_pretrained(model_path, local_files_only=True)
                self.model = AutoModel.from_pretrained(model_path, local_files_only=True).to(self.device)
            else:
                # 使用缓存中的模型
                self.tokenizer = tokenizer_instance
                # 从AutoModelForCausalLM中提取基础模型用于特征提取
                if hasattr(model_instance, 'base_model'):
                    self.model = model_instance.base_model.model.to(self.device)
                elif hasattr(model_instance, 'model'):
                    self.model = model_instance.model.to(self.device)
                else:
                    self.model = model_instance.to(self.device)
            
            self.model.eval()
            # 获取模型的隐藏层维度
            self._actual_dim = self.model.config.hidden_size
            print(f"[语义编码器] 成功加载本地模型: {model_path}, 隐藏层维度: {self._actual_dim}")
            return True
        except Exception as e:
            print(f"[语义编码器] 加载本地模型失败 {model_path}: {e}")
            return False
        
    def _init_random_encoder(self):
        """随机初始化编码器作为fallback"""
        self.tokenizer = None
        self.embedding = nn.Embedding(50000, 768)
        self.transformer = nn.TransformerEncoder(
            nn.TransformerEncoderLayer(d_model=768, nhead=12, dim_feedforward=3072),
            num_layers=6
        )
    
    def forward(self, text):
        """将文本编码为语义向量"""
        if self.tokenizer:
            with torch.no_grad():
                inputs = self.tokenizer(
                    text, 
                    return_tensors="pt", 
                    padding=True, 
                    truncation=True,
                    max_length=512
                ).to(self.device)
                outputs = self.model(**inputs)
                # 使用[CLS] token的输出作为语义向量
                semantic_vector = outputs.last_hidden_state[:, 0, :].squeeze()
        else:
            # 简化编码
            tokens = torch.randint(0, 50000, (1, 64)).to(self.device)
            embed = self.embedding(tokens)
            semantic_vector = self.transformer(embed).mean(dim=1).squeeze()
        
        # 应用输出适配层（如果存在）
        if self.output_adapter is not None:
            semantic_vector = self.output_adapter(semantic_vector)
        
        return semantic_vector.cpu().detach().numpy() if semantic_vector.dim() > 0 else semantic_vector.cpu().detach().numpy()


class EmotionPerceptionNetwork(nn.Module):
    """情感感知网络 - 细粒度情感分析"""
    
    EMOTION_LABELS = ["joy", "sadness", "anger", "fear", "surprise", "disgust", "neutral"]
    
    def __init__(self, input_dim=768, hidden_dim=256):
        super().__init__()
        
        self.fc1 = nn.Linear(input_dim, hidden_dim)
        self.fc2 = nn.Linear(hidden_dim, hidden_dim)
        self.fc3 = nn.Linear(hidden_dim, len(self.EMOTION_LABELS))
        
        self.dropout = nn.Dropout(0.3)
        self.relu = nn.ReLU()
    
    def forward(self, semantic_vector):
        """输入语义向量，输出情感分布和强度"""
        x = torch.tensor(semantic_vector, dtype=torch.float32).unsqueeze(0)
        
        x = self.relu(self.fc1(x))
        x = self.dropout(x)
        x = self.relu(self.fc2(x))
        x = self.dropout(x)
        
        logits = self.fc3(x)
        probabilities = F.softmax(logits, dim=-1)
        
        # 获取主要情感和置信度
        max_prob, max_idx = torch.max(probabilities, dim=1)
        main_emotion = self.EMOTION_LABELS[max_idx.item()]
        emotion_strength = max_prob.item()
        
        # 计算情感极性 (-1到1)
        positive_emotions = ["joy", "surprise"]
        negative_emotions = ["sadness", "anger", "fear", "disgust"]
        
        polarity = 0.0
        for i, emotion in enumerate(self.EMOTION_LABELS):
            if emotion in positive_emotions:
                polarity += probabilities[0, i].item() * 0.5
            elif emotion in negative_emotions:
                polarity -= probabilities[0, i].item() * 0.5
        
        return {
            "emotion": main_emotion,
            "confidence": emotion_strength,
            "polarity": polarity,
            "distribution": probabilities[0].detach().numpy()
        }


class IntentRecognitionNetwork(nn.Module):
    """意图识别网络 - 多任务意图分类"""
    
    INTENT_LABELS = ["question", "statement", "request", "command", "greeting", "goodbye", "unknown"]
    
    def __init__(self, input_dim=768, hidden_dim=256):
        super().__init__()
        
        self.fc1 = nn.Linear(input_dim, hidden_dim)
        self.fc2 = nn.Linear(hidden_dim, hidden_dim)
        self.fc3 = nn.Linear(hidden_dim, len(self.INTENT_LABELS))
        
        self.dropout = nn.Dropout(0.3)
        self.relu = nn.ReLU()
    
    def forward(self, semantic_vector):
        """输入语义向量，输出意图类别和置信度"""
        x = torch.tensor(semantic_vector, dtype=torch.float32).unsqueeze(0)
        
        x = self.relu(self.fc1(x))
        x = self.dropout(x)
        x = self.relu(self.fc2(x))
        x = self.dropout(x)
        
        logits = self.fc3(x)
        probabilities = F.softmax(logits, dim=-1)
        
        max_prob, max_idx = torch.max(probabilities, dim=1)
        intent = self.INTENT_LABELS[max_idx.item()]
        confidence = max_prob.item()
        
        return {
            "intent": intent,
            "confidence": confidence,
            "distribution": probabilities[0].detach().numpy()
        }


class MemoryRetrievalNetwork(nn.Module):
    """记忆检索网络 - 基于向量相似度的记忆检索"""
    
    def __init__(self, vector_dim=768):
        super().__init__()
        self.vector_dim = vector_dim
    
    def forward(self, query_vector, memory_vectors, top_k=5):
        """
        检索与查询向量最相关的记忆
        
        Args:
            query_vector: 查询向量 (vector_dim,)
            memory_vectors: 记忆向量列表，支持两种格式：
                           - 元组格式: [(id, vector), ...]
                           - 字典格式: [{'vector': ..., 'text': ..., 'timestamp': ...}, ...]
            top_k: 返回前k个最相关的记忆
        
        Returns:
            排序后的记忆列表，包含相关性分数
        """
        if not memory_vectors:
            return []
        
        query_tensor = torch.tensor(query_vector, dtype=torch.float32)
        
        # 计算相似度
        results = []
        for idx, mem in enumerate(memory_vectors):
            # 支持元组格式和字典格式
            if isinstance(mem, tuple):
                mem_id, mem_vector = mem
            elif isinstance(mem, dict):
                mem_id = mem.get('id', idx)
                mem_vector = mem.get('vector', mem.get('semantic_vector', []))
            else:
                continue
            
            # 确保向量有效（处理数组/tensor情况）
            if isinstance(mem_vector, (list, tuple)):
                if not mem_vector:
                    continue
            elif hasattr(mem_vector, '__len__'):
                if len(mem_vector) == 0:
                    continue
            else:
                # 如果是单个值，检查是否为None或0
                if mem_vector is None or (isinstance(mem_vector, (int, float)) and mem_vector == 0):
                    continue
                
            mem_tensor = torch.tensor(mem_vector, dtype=torch.float32)
            
            # 余弦相似度
            similarity = F.cosine_similarity(query_tensor, mem_tensor, dim=0).item()
            results.append({
                "memory_id": mem_id,
                "similarity": similarity,
                "vector": mem_vector
            })
        
        # 按相似度排序
        results.sort(key=lambda x: x["similarity"], reverse=True)
        
        return results[:top_k]


class MemoryFusionNetwork(nn.Module):
    """记忆融合网络 - 整合多记忆形成上下文"""
    
    def __init__(self, input_dim=768, hidden_dim=512):
        super().__init__()
        
        self.attention = nn.MultiheadAttention(input_dim, num_heads=8, batch_first=True)
        self.fc = nn.Linear(input_dim, input_dim)
        self.norm = nn.LayerNorm(input_dim)
    
    def forward(self, input_vector, retrieved_memories):
        """
        融合输入向量与检索到的记忆
        
        Args:
            input_vector: 当前输入的语义向量 (vector_dim,)
            retrieved_memories: 检索到的记忆列表，包含similarity字段
        
        Returns:
            融合后的上下文向量
        """
        if not retrieved_memories:
            return input_vector
        
        # 获取记忆向量和相似度权重
        memory_vectors = [mem["vector"] for mem in retrieved_memories]
        similarities = [mem["similarity"] for mem in retrieved_memories]
        
        # 转换为tensor
        input_tensor = torch.tensor(input_vector, dtype=torch.float32).unsqueeze(0).unsqueeze(0)
        memory_tensor = torch.tensor(np.array(memory_vectors), dtype=torch.float32).unsqueeze(0)
        
        # 注意力融合
        attended, _ = self.attention(input_tensor, memory_tensor, memory_tensor)
        attended = attended.squeeze(0)
        
        # 加权融合
        weights = torch.tensor(similarities, dtype=torch.float32)
        weights = weights / weights.sum()
        
        fused_memory = torch.zeros_like(input_tensor.squeeze(0))
        for i, mem_vec in enumerate(memory_tensor.squeeze(0)):
            fused_memory = fused_memory + weights[i] * mem_vec
        
        # 融合输入和记忆
        fused_vector = 0.7 * input_tensor.squeeze(0) + 0.3 * fused_memory
        fused_vector = self.norm(self.fc(fused_vector))
        
        return fused_vector.detach().numpy()


class MindStateNetwork(nn.Module):
    """心境状态网络 - 整合所有感知形成心境状态"""
    
    def __init__(self):
        super().__init__()
        
        # 子网络
        self.semantic_encoder = SemanticEncoder()
        # 动态获取语义编码器的输出维度
        self.vector_dim = self._get_vector_dim()
        
        # 根据实际向量维度初始化其他网络
        self.emotion_net = EmotionPerceptionNetwork(input_dim=self.vector_dim)
        self.intent_net = IntentRecognitionNetwork(input_dim=self.vector_dim)
        self.memory_retrieval = MemoryRetrievalNetwork(vector_dim=self.vector_dim)
        self.memory_fusion = MemoryFusionNetwork(input_dim=self.vector_dim)
        
        # 心境状态更新网络
        self.mind_update = nn.Sequential(
            nn.Linear(self.vector_dim + len(EmotionPerceptionNetwork.EMOTION_LABELS) + len(IntentRecognitionNetwork.INTENT_LABELS), 256),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(256, 5)  # 输出：certainty, boundary, warmth, emotion, clarity
        )
    
    def _get_vector_dim(self):
        """动态获取语义编码器的输出维度"""
        try:
            test_output = self.semantic_encoder("测试")
            if hasattr(test_output, 'shape'):
                return test_output.shape[-1] if test_output.ndim > 0 else len(test_output)
            elif isinstance(test_output, list):
                return len(test_output)
            else:
                return 768
        except Exception:
            return 768
    
    def update_mind_state(self, input_text, memory_store, interaction_count=0, trust_sync=0.0):
        """
        更新心境状态
        
        Args:
            input_text: 用户输入文本
            memory_store: 记忆存储 [(id, vector), ...]
            interaction_count: 交互次数
            trust_sync: 信任同步度
        
        Returns:
            心境状态字典
        """
        # 1. 编码输入
        semantic_vector = self.semantic_encoder(input_text)
        
        # 2. 情感感知
        emotion_result = self.emotion_net(semantic_vector)
        
        # 3. 意图识别
        intent_result = self.intent_net(semantic_vector)
        
        # 4. 记忆检索
        retrieved_memories = self.memory_retrieval(semantic_vector, memory_store)
        
        # 5. 记忆融合
        fused_vector = self.memory_fusion(semantic_vector, retrieved_memories)
        
        # 6. 计算心境状态
        certainty = self._calc_certainty(intent_result["confidence"], len(retrieved_memories))
        boundary_awareness = self._calc_boundary(len(retrieved_memories), memory_store)
        relational_warmth = self._calc_warmth(interaction_count, trust_sync)
        emotion_perception = emotion_result["polarity"]
        intent_clarity = intent_result["confidence"]
        
        return {
            "certainty": certainty,
            "boundary_awareness": boundary_awareness,
            "relational_warmth": relational_warmth,
            "emotion_perception": emotion_perception,
            "intent_clarity": intent_clarity,
            "semantic_vector": fused_vector,
            "emotion": emotion_result,
            "intent": intent_result,
            "retrieved_memories": retrieved_memories
        }
    
    def _calc_certainty(self, intent_confidence, memory_count):
        """计算确信度"""
        memory_factor = min(memory_count / 5, 1.0)
        return intent_confidence * 0.7 + memory_factor * 0.3
    
    def _calc_boundary(self, retrieved_count, memory_store):
        """计算边界意识"""
        if retrieved_count == 0:
            return 0.8
        coverage = min(retrieved_count / len(memory_store) if memory_store else 0, 1.0)
        return 0.3 * (1 - coverage)
    
    def _calc_warmth(self, interaction_count, trust_sync):
        """计算关系温度"""
        warmth = min(0.9, 0.1 + 0.005 * interaction_count + 0.3 * trust_sync)
        return warmth


class ResponseGenerationNetwork(nn.Module):
    """响应生成网络 - 基于Transformer解码器的文本生成（组词→组句→组文章）
    
    根据BERT的双向Transformer思想，结合心境状态和上下文生成自然语言响应。
    """
    
    def __init__(self, vocab_size=50000, d_model=768, nhead=8, num_layers=3, 
                 dim_feedforward=2048, max_seq_len=512):
        super().__init__()
        self.d_model = d_model
        self.max_seq_len = max_seq_len
        
        # 词嵌入层
        self.embedding = nn.Embedding(vocab_size, d_model)
        
        # 位置编码（学习型）
        self.pos_embedding = nn.Embedding(max_seq_len, d_model)
        
        # 心境状态嵌入
        self.mind_state_proj = nn.Linear(5, d_model)
        
        # 输入向量维度适配层（处理不同维度的语义向量）
        self.input_adapter = None  # 动态创建
        
        # Transformer解码器（使用较小的配置以适应不同维度）
        self.decoder_layer = nn.TransformerDecoderLayer(
            d_model=d_model,
            nhead=nhead,
            dim_feedforward=dim_feedforward,
            batch_first=True
        )
        self.decoder = nn.TransformerDecoder(self.decoder_layer, num_layers=num_layers)
        
        # 输出层
        self.output_proj = nn.Linear(d_model, vocab_size)
        
        # 组词权重层 - 用于选择合适的词汇
        self.word_selection = nn.Linear(d_model, d_model)
        
        # 组句权重层 - 用于句子结构建模
        self.sentence_structuring = nn.Linear(d_model, d_model)
        
        # 组文章权重层 - 用于篇章连贯建模
        self.article_coherence = nn.Linear(d_model, d_model)
        
        # 激活函数
        self.relu = nn.ReLU()
        self.dropout = nn.Dropout(0.3)
        
        # 初始化权重
        self._init_weights()
    
    def _init_weights(self):
        """初始化网络权重"""
        for p in self.parameters():
            if p.dim() > 1:
                nn.init.xavier_uniform_(p)
    
    def _generate_square_subsequent_mask(self, sz):
        """生成Transformer解码器的因果掩码"""
        mask = (torch.triu(torch.ones(sz, sz)) == 1).transpose(0, 1)
        mask = mask.float().masked_fill(mask == 0, float('-inf')).masked_fill(mask == 1, float(0.0))
        return mask
    
    def forward(self, mind_state, context_vector, max_len=50, temperature=1.0):
        """
        生成响应文本（组词→组句→组文章）
        
        Args:
            mind_state: 心境状态向量 [certainty, boundary_awareness, relational_warmth, emotion_perception, intent_clarity]
            context_vector: 上下文语义向量 (d_model,)
            max_len: 最大生成长度
            temperature: 温度系数，控制生成多样性
        
        Returns:
            generated_tokens: 生成的token序列
            attention_weights: 注意力权重（用于分析组词/组句/组文章的权重）
        """
        batch_size = 1
        
        # 编码心境状态
        mind_embedding = self.mind_state_proj(mind_state.unsqueeze(0))  # (1, d_model)
        
        # 应用输入适配层（如果存在）
        if self.input_adapter is not None:
            context_vector = self.input_adapter(context_vector)
        
        # 组合上下文和心境
        decoder_input = (context_vector.unsqueeze(0) + mind_embedding) / 2  # (1, d_model)
        
        # 初始化生成序列（以<sos> token开始）
        generated_tokens = [1]  # 假设1是<sos> token
        attention_weights = []
        
        for _ in range(max_len):
            # 准备输入
            input_seq = torch.tensor([generated_tokens], dtype=torch.long)  # (1, seq_len)
            seq_len = input_seq.size(1)
            
            # 添加位置编码
            positions = torch.arange(seq_len, dtype=torch.long).unsqueeze(0)  # (1, seq_len)
            input_emb = self.embedding(input_seq) + self.pos_embedding(positions)  # (1, seq_len, d_model)
            
            # 添加心境状态影响
            input_emb = input_emb + mind_embedding.unsqueeze(1)  # (1, seq_len, d_model)
            
            # 生成掩码
            tgt_mask = self._generate_square_subsequent_mask(seq_len).to(input_emb.device)
            
            # Transformer解码
            # 确保memory是3-D的 (batch, seq_len, d_model)
            memory = decoder_input.unsqueeze(1) if decoder_input.dim() == 2 else decoder_input
            if memory.dim() == 4:
                memory = memory.squeeze(1)  # 如果是4-D，去掉多余的维度
            
            output = self.decoder(
                tgt=input_emb,
                memory=memory,
                tgt_mask=tgt_mask
            )  # (1, seq_len, d_model)
            
            # 获取最后一个token的输出
            last_hidden = output[:, -1, :]  # (1, d_model)
            
            # 应用组词、组句、组文章的权重调整
            word_weight = self.relu(self.word_selection(last_hidden))  # 组词权重
            sent_weight = self.relu(self.sentence_structuring(last_hidden))  # 组句权重
            art_weight = self.relu(self.article_coherence(last_hidden))  # 组文章权重
            
            # 融合权重
            fused_output = (word_weight * 0.4 + sent_weight * 0.3 + art_weight * 0.3)
            
            # 预测下一个token
            logits = self.output_proj(self.dropout(fused_output)) / temperature  # (1, vocab_size)
            probs = F.softmax(logits, dim=-1)  # (1, vocab_size)
            
            # 采样
            next_token = torch.multinomial(probs, num_samples=1).item()
            
            # 记录注意力权重
            attention_weights.append({
                'word': word_weight.mean().item(),
                'sentence': sent_weight.mean().item(),
                'article': art_weight.mean().item()
            })
            
            # 检查是否到达结束符
            if next_token == 2:  # 假设2是<eos> token
                break
            
            generated_tokens.append(next_token)
        
        return generated_tokens, attention_weights
    
    def generate_response(self, mind_state_dict, context_vector, vocabulary, max_len=50):
        """
        生成自然语言响应
        
        Args:
            mind_state_dict: 心境状态字典
            context_vector: 上下文向量
            vocabulary: 词汇表 {token_id: word}
            max_len: 最大生成长度
        
        Returns:
            response_text: 生成的响应文本
            weights_info: 组词/组句/组文章的权重信息
        """
        # 将心境状态转换为tensor
        mind_state = torch.tensor([
            mind_state_dict.get('certainty', 0.5),
            mind_state_dict.get('boundary_awareness', 0.5),
            mind_state_dict.get('relational_warmth', 0.5),
            mind_state_dict.get('emotion_perception', 0.0),
            mind_state_dict.get('intent_clarity', 0.5)
        ], dtype=torch.float32)
        
        # 将上下文向量转换为tensor
        context_tensor = torch.tensor(context_vector, dtype=torch.float32)
        
        # 处理向量维度不匹配问题
        input_dim = context_tensor.size(-1) if context_tensor.dim() > 0 else len(context_vector)
        if input_dim != self.d_model:
            # 动态创建输入适配层
            if self.input_adapter is None or self.input_adapter.in_features != input_dim:
                self.input_adapter = nn.Linear(input_dim, self.d_model).to(context_tensor.device)
                nn.init.xavier_uniform_(self.input_adapter.weight)
            
            # 转换向量维度
            context_tensor = self.input_adapter(context_tensor)
        
        # 生成token序列
        generated_tokens, attention_weights = self.forward(
            mind_state, context_tensor, max_len=max_len
        )
        
        # 将token转换为文本
        response_text = ''.join([vocabulary.get(tok, '') for tok in generated_tokens if tok > 2])
        
        # 分析权重信息
        if attention_weights:
            avg_weights = {
                'word_formation': sum(w['word'] for w in attention_weights) / len(attention_weights),
                'sentence_formation': sum(w['sentence'] for w in attention_weights) / len(attention_weights),
                'article_formation': sum(w['article'] for w in attention_weights) / len(attention_weights)
            }
        else:
            avg_weights = {'word_formation': 0.5, 'sentence_formation': 0.3, 'article_formation': 0.2}
        
        return response_text, avg_weights


# 全局实例
_global_mind_network = None
_global_response_generator = None

def get_mind_network():
    """获取全局心境状态网络实例"""
    global _global_mind_network
    if _global_mind_network is None:
        _global_mind_network = MindStateNetwork()
    return _global_mind_network

def get_response_generator():
    """获取全局响应生成网络实例"""
    global _global_response_generator
    if _global_response_generator is None:
        _global_response_generator = ResponseGenerationNetwork()
    return _global_response_generator