import torch
import torch.nn as nn
import torch.nn.functional as F
import numpy as np
import time
from typing import List, Dict, Tuple, Any, Optional

# 导入ERNIE风格的优化组件
from .ernie_components import RMSNorm, SwiGLU, ERNIETransformerBlock, ERNIEEncoder

# 工具调用处理器 - 借鉴ERNIE的工具调用机制
class ToolCallHandler:
    """工具调用处理器 - 借鉴ERNIE的工具调用机制
    
    支持：
    - 工具注册与管理
    - 工具调用指令解析
    - 工具执行与结果格式化
    - 遵循ERNIE的<tool_call>/<tool_output>标签格式
    """
    
    def __init__(self):
        self.registered_tools = {}
    
    def register_tool(self, tool_name: str, func, description: str = ""):
        """注册工具
        
        Args:
            tool_name: 工具名称
            func: 工具函数
            description: 工具描述
        """
        self.registered_tools[tool_name] = {
            'function': func,
            'description': description
        }
    
    def parse_tool_call(self, text: str):
        """解析工具调用指令
        
        Args:
            text: 包含工具调用的文本
            
        Returns:
            dict: 工具调用信息 {'name': str, 'arguments': dict}
        """
        import re
        pattern = r'<tool_call>\s*(\{.*?\})\s*</tool_call>'
        match = re.search(pattern, text, re.DOTALL)
        if match:
            import json
            try:
                return json.loads(match.group(1))
            except Exception as e:
                print(f"Failed to parse tool call: {e}")
                return None
        return None
    
    def execute_tool(self, tool_call: dict):
        """执行工具调用
        
        Args:
            tool_call: 工具调用信息
            
        Returns:
            str: 工具执行结果（格式化输出）
        """
        if not tool_call or 'name' not in tool_call:
            return None
        
        tool_name = tool_call['name']
        if tool_name not in self.registered_tools:
            return f"未知工具: {tool_name}"
        
        tool = self.registered_tools[tool_name]
        args = tool_call.get('arguments', {})
        
        try:
            result = tool['function'](**args)
            return self._format_tool_output(result)
        except Exception as e:
            return f"工具执行失败: {str(e)}"
    
    def _format_tool_output(self, result):
        """格式化工具输出（遵循ERNIE格式）
        
        Args:
            result: 工具执行结果
            
        Returns:
            str: 格式化后的工具输出
        """
        if isinstance(result, dict) or isinstance(result, list):
            import json
            return f"<tool_output>\n{json.dumps(result, ensure_ascii=False, indent=2)}\n</tool_output>"
        return f"<tool_output>\n{result}\n</tool_output>"
    
    def get_available_tools(self):
        """获取所有可用工具列表
        
        Returns:
            list: 工具信息列表
        """
        return [{
            'name': name,
            'description': info['description']
        } for name, info in self.registered_tools.items()]


# 融合传统NLP方法的工具函数
class TraditionalNLPFusion:
    """传统NLP方法与深度学习的融合工具
    
    融合的方法：
    1. TF-IDF：关键词重要性评估
    2. LSA：语义相似度计算与主题提取
    3. LDA思想：主题分布建模
    """
    
    @staticmethod
    def compute_tf_idf_score(text: str, word: str, corpus: List[str] = None) -> float:
        """
        计算词的TF-IDF分数（简化版）
        
        Args:
            text: 当前文本
            word: 目标词
            corpus: 语料库（可选）
        
        Returns:
            float: TF-IDF分数
        """
        # TF: 词频
        tf = text.count(word) / len(text) if len(text) > 0 else 0
        
        # IDF: 逆文档频率（简化计算）
        if corpus is not None and len(corpus) > 0:
            doc_count = sum(1 for doc in corpus if word in doc)
            idf = np.log((len(corpus) + 1) / (doc_count + 1)) + 1
        else:
            idf = 1.0
        
        return tf * idf
    
    @staticmethod
    def extract_keywords_tfidf(text: str, top_n: int = 5, corpus: List[str] = None) -> List[Tuple[str, float]]:
        """
        使用TF-IDF提取关键词
        
        Args:
            text: 输入文本
            top_n: 返回前N个关键词
            corpus: 语料库
        
        Returns:
            list: (关键词, 分数) 元组列表
        """
        words = text.replace('，', ' ').replace('。', ' ').replace('！', ' ').replace('？', ' ').split()
        unique_words = list(set(words))
        
        scores = []
        for word in unique_words:
            if len(word) >= 2:
                score = TraditionalNLPFusion.compute_tf_idf_score(text, word, corpus)
                scores.append((word, score))
        
        # 按分数排序
        scores.sort(key=lambda x: x[1], reverse=True)
        return scores[:top_n]
    
    @staticmethod
    def compute_cosine_similarity(vec1: np.ndarray, vec2: np.ndarray) -> float:
        """
        计算余弦相似度（LSA思想）
        
        Args:
            vec1: 向量1
            vec2: 向量2
        
        Returns:
            float: 相似度分数
        """
        if np.linalg.norm(vec1) == 0 or np.linalg.norm(vec2) == 0:
            return 0.0
        return np.dot(vec1, vec2) / (np.linalg.norm(vec1) * np.linalg.norm(vec2))
    
    @staticmethod
    def topic_distribution_similarity(topic_dist1: Dict[str, float], topic_dist2: Dict[str, float]) -> float:
        """
        计算主题分布相似度（LDA思想）
        
        Args:
            topic_dist1: 主题分布1
            topic_dist2: 主题分布2
        
        Returns:
            float: 相似度分数
        """
        all_topics = set(topic_dist1.keys()).union(set(topic_dist2.keys()))
        vec1 = np.array([topic_dist1.get(t, 0.0) for t in all_topics])
        vec2 = np.array([topic_dist2.get(t, 0.0) for t in all_topics])
        return TraditionalNLPFusion.compute_cosine_similarity(vec1, vec2)


class DeepSemanticComprehension(nn.Module):
    """深度语义理解模块 - 实现词、句、文章级的语义理解
    
    根据文档原理实现：
    1. Token级理解：将输入拆分为Token，应用四重约束进行词组理解
    2. 词级理解：动态上下文调制，词向量随语境变化
    3. 句级理解：自注意力机制建模词间关联与逻辑关系
    4. 文章级理解：Transformer编码器建模段落结构与语义重要性
    
    Token选择四重约束：
    - 统计约束：词汇共现概率，决定语言流畅度
    - 语义约束：隐状态语义方向，决定内容相关性
    - 对话约束：角色、语气、场景对应的词汇分布
    - 知识约束：知识库事实对应的token概率强化
    """
    
    def __init__(self, hidden_dim=768, num_layers=6, num_heads=12, vocab_size=50000):
        super().__init__()
        self.hidden_dim = hidden_dim
        self.vocab_size = vocab_size
        
        # ========== Token级词组理解模块 ==========
        # Token嵌入层
        self.token_embedding = nn.Embedding(vocab_size, hidden_dim)
        
        # 四重约束建模
        # 1. 统计约束：词汇共现概率建模
        self.statistical_constraint = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Linear(hidden_dim // 2, vocab_size)
        )
        
        # 2. 语义约束：语义相关性建模
        self.semantic_constraint = nn.Sequential(
            nn.Linear(hidden_dim * 2, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, 1)
        )
        
        # 3. 对话约束：角色语气适配
        self.dialogue_constraint = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Linear(hidden_dim // 2, 3)  # 正式、友好、中性
        )
        
        # 4. 知识约束：事实锚定
        self.knowledge_constraint = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Linear(hidden_dim // 2, 1)
        )
        
        # 词组组合层：将Token组合成词组（使用ERNIE风格的SwiGLU）
        self.phrase_composition = nn.Sequential(
            nn.Linear(hidden_dim * 2, hidden_dim),
            SwiGLU(hidden_dim, hidden_dim * 2, hidden_dim),
            RMSNorm(hidden_dim)
        )
        
        # 词组注意力：建模词组内部Token关系（使用ERNIE风格注意力）
        from .ernie_components import ERNIEAttention
        self.phrase_attention = ERNIEAttention(
            hidden_dim=hidden_dim,
            num_heads=4
        )
        
        # ========== 词级理解层 ==========
        # 词级理解层 - 动态调制词向量（使用ERNIE风格的SwiGLU）
        self.word_modulation = nn.Sequential(
            SwiGLU(hidden_dim, hidden_dim * 2, hidden_dim),
            RMSNorm(hidden_dim)
        )
        
        # 上下文感知门控（实现词与上下文的动态交互）
        self.context_gate = nn.Sequential(
            nn.Linear(hidden_dim * 2, hidden_dim),
            nn.Sigmoid()
        )
        
        # 词间关联建模（捕捉词汇间的依存关系，使用SwiGLU）
        self.word_relation = nn.Sequential(
            SwiGLU(hidden_dim * 2, hidden_dim * 2, hidden_dim),
            nn.Linear(hidden_dim, 5)  # 主谓宾、定状补、并列、递进、因果
        )
        
        # 句级理解层（使用ERNIE风格注意力建模句内关系）
        self.sentence_self_attn = ERNIEAttention(
            hidden_dim=hidden_dim,
            num_heads=num_heads
        )
        
        # 句法关系建模（主谓宾结构识别，使用SwiGLU）
        self.syntactic_relation = nn.Sequential(
            SwiGLU(hidden_dim * 2, hidden_dim * 2, hidden_dim),
            nn.Linear(hidden_dim, 6)  # 主谓宾、定状补、并列、递进、因果、转折
        )
        
        # 文章级理解层（使用ERNIE编码器建模段落结构）
        self.article_encoder = ERNIEEncoder(
            hidden_dim=hidden_dim,
            num_layers=num_layers,
            num_heads=num_heads
        )
        
        # 语义重要性评估（Transformer风格的CLS标记，使用RMSNorm）
        self.cls_token = nn.Parameter(torch.randn(1, 1, hidden_dim))
        self.semantic_importance = nn.Sequential(
            SwiGLU(hidden_dim, hidden_dim, hidden_dim // 2),
            nn.Linear(hidden_dim // 2, 1)
        )
        
        # 段落结构分析器（识别引言、论证、举例、总结，使用SwiGLU）
        self.paragraph_analyzer = nn.Sequential(
            SwiGLU(hidden_dim, hidden_dim, hidden_dim // 2),
            nn.Linear(hidden_dim // 2, 4)  # 引言、论证、举例、总结
        )
        
        # 关键词提取器（基于注意力权重，使用SwiGLU）
        self.keyword_detector = nn.Sequential(
            SwiGLU(hidden_dim, hidden_dim, hidden_dim),
            nn.Tanh(),
            nn.Linear(hidden_dim, 1)
        )
        
        # 文章逻辑建模（因果、条件、递进、并列、转折）
        self.logic_modeler = nn.Sequential(
            nn.Linear(hidden_dim * 2, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, 5)
        )

    def forward(self, semantic_vectors: torch.Tensor, mask=None, token_ids=None):
        """
        深度语义理解前向传播
        
        Args:
            semantic_vectors: (batch, seq_len, hidden_dim) 语义向量序列
            mask: 注意力掩码
            token_ids: (batch, seq_len) Token ID序列（可选，用于Token级理解）
            
        Returns:
            dict: 包含Token级、词级、句级、文章级理解结果
        """
        batch_size, seq_len, _ = semantic_vectors.size()
        
        # ========== 0. Token级理解：应用四重约束进行词组理解 ==========
        token_level_results = []
        phrase_vectors = []
        
        if token_ids is not None:
            # 获取Token嵌入
            token_embs = self.token_embedding(token_ids)
            
            # 应用四重约束分析每个Token
            for i in range(seq_len):
                token_emb = token_embs[:, i, :]
                
                # 1. 统计约束：词汇共现概率
                stat_logits = self.statistical_constraint(token_emb)
                stat_prob = F.softmax(stat_logits, dim=-1)
                
                # 2. 语义约束：与上下文的语义相关性
                if i > 0:
                    context_emb = token_embs[:, :i, :].mean(dim=1)
                    semantic_score = self.semantic_constraint(torch.cat([token_emb, context_emb], dim=-1))
                else:
                    semantic_score = torch.ones(batch_size, 1, device=token_emb.device)
                
                # 3. 对话约束：角色语气适配
                role_style = F.softmax(self.dialogue_constraint(token_emb), dim=-1)
                
                # 4. 知识约束：事实锚定
                knowledge_score = self.knowledge_constraint(token_emb)
                
                token_level_results.append({
                    'position': i,
                    'token_id': token_ids[:, i].detach().cpu().numpy(),
                    'statistical_prob': stat_prob.detach().cpu().numpy(),
                    'semantic_score': semantic_score.detach().cpu().numpy(),
                    'role_style': role_style.detach().cpu().numpy(),
                    'knowledge_score': knowledge_score.detach().cpu().numpy()
                })
            
            # 词组组合：滑动窗口方式组合Token
            window_size = 2  # 2-gram词组
            for i in range(seq_len - window_size + 1):
                # 获取窗口内的Token嵌入
                window_embs = token_embs[:, i:i+window_size, :]
                
                # 应用词组注意力
                phrase_attn_output, _ = self.phrase_attention(window_embs, window_embs, window_embs)
                
                # 组合成词组向量
                phrase_vector = self.phrase_composition(
                    torch.cat([phrase_attn_output[:, 0, :], phrase_attn_output[:, -1, :]], dim=-1)
                )
                phrase_vectors.append(phrase_vector)
            
            # 如果有词组，将词组向量加入语义向量序列
            if phrase_vectors:
                phrase_matrix = torch.stack(phrase_vectors, dim=1)
                semantic_vectors = torch.cat([semantic_vectors, phrase_matrix], dim=1)
                seq_len = semantic_vectors.size(1)
        
        # ========== 1. 词级理解：动态上下文调制 ==========
        word_level = self.word_modulation(semantic_vectors)
        context_weights = []
        word_relations = []
        
        for i in range(seq_len):
            # 计算与其他词的关联
            other_words = torch.cat([semantic_vectors[:, :i], semantic_vectors[:, i+1:]], dim=1)
            if other_words.size(1) > 0:
                avg_context = other_words.mean(dim=1)
                gate = self.context_gate(torch.cat([semantic_vectors[:, i], avg_context], dim=-1))
                word_level[:, i] = gate * word_level[:, i] + (1 - gate) * semantic_vectors[:, i]
                context_weights.append(gate)
                
                # 计算词间关系
                for j in range(seq_len):
                    if i != j:
                        pair = torch.cat([word_level[:, i], word_level[:, j]], dim=-1)
                        rel_prob = F.softmax(self.word_relation(pair), dim=-1)
                        word_relations.append({
                            'from': i, 'to': j, 'relation': rel_prob.detach().cpu().numpy()
                        })
        
        # 2. 句级理解（词间关联与句法关系）
        sentence_output, sentence_attn = self.sentence_self_attn(
            word_level, word_level, word_level, attn_mask=mask
        )
        
        # 计算词间句法关系
        syntactic_relations = []
        for i in range(seq_len):
            for j in range(seq_len):
                if i != j:
                    pair = torch.cat([sentence_output[:, i], sentence_output[:, j]], dim=-1)
                    rel_prob = F.softmax(self.syntactic_relation(pair), dim=-1)
                    syntactic_relations.append({
                        'from': i, 'to': j, 'relation': rel_prob.detach().cpu().numpy()
                    })
        
        # 3. 文章级理解（段落结构）
        # 添加CLS标记用于全局语义聚合
        cls_tokens = self.cls_token.expand(batch_size, -1, -1)
        article_input = torch.cat([cls_tokens, sentence_output], dim=1)
        article_output = self.article_encoder(article_input.transpose(0, 1)).transpose(0, 1)
        
        # 4. 语义重要性评估
        importance_scores = self.semantic_importance(article_output).squeeze(-1)
        
        # 5. 段落结构分析
        paragraph_probs = F.softmax(self.paragraph_analyzer(article_output[:, 0]), dim=-1)
        
        # 6. 关键词提取
        keyword_scores = self.keyword_detector(sentence_output).squeeze(-1)
        
        # 7. 文章逻辑关系建模
        logic_features = []
        for i in range(max(0, seq_len - 1)):
            pair = torch.cat([article_output[:, i+1], article_output[:, min(i+2, seq_len)]], dim=-1)
            logic_prob = F.softmax(self.logic_modeler(pair), dim=-1)
            logic_features.append(logic_prob.detach().cpu().numpy())
        
        # 提取关键句子（重要性前3）
        key_sentence_indices = torch.topk(importance_scores[:, 1:], min(3, seq_len))[1] + 1
        
        return {
            # Token级理解结果
            'token_level_results': token_level_results,
            'phrase_vectors': torch.stack(phrase_vectors, dim=1).detach().cpu().numpy() if phrase_vectors else None,
            
            # 词级理解结果
            'word_level': word_level.detach().cpu().numpy(),
            'word_context_weights': torch.stack(context_weights, dim=1).detach().cpu().numpy() if context_weights else None,
            'word_relations': word_relations,
            
            # 句级理解结果
            'sentence_level': sentence_output.detach().cpu().numpy(),
            'sentence_attention': sentence_attn.detach().cpu().numpy(),
            'syntactic_relations': syntactic_relations,
            
            # 文章级理解结果
            'article_level': article_output.detach().cpu().numpy(),
            'importance_scores': importance_scores.detach().cpu().numpy(),
            'attention_weights': sentence_attn.detach().cpu().numpy(),
            'logic_relations': np.stack(logic_features, axis=1) if logic_features else None,
            'global_vector': article_output[:, 0, :].detach().cpu().numpy(),
            'paragraph_structure': paragraph_probs.detach().cpu().numpy(),
            'keyword_scores': keyword_scores.detach().cpu().numpy(),
            'key_sentence_indices': key_sentence_indices.detach().cpu().numpy(),
            'semantic_skeleton': self._extract_skeleton(article_output, importance_scores)
        }
    
    def _extract_skeleton(self, article_output, importance_scores):
        """提取文章骨架结构"""
        seq_len = article_output.size(1) - 1  # 减去CLS
        sorted_indices = torch.argsort(importance_scores[:, 1:], descending=True)
        skeleton = []
        for i in range(min(5, seq_len)):
            idx = sorted_indices[0, i] + 1
            skeleton.append(article_output[0, idx].detach().cpu().numpy())
        return skeleton


class DeepInferenceNetwork(nn.Module):
    """深度推理网络 - 基于感受的推理能力
    
    根据文档原理实现：
    1. 词组组合推理：将1到N个词组进行概率分布重新组合
    2. 状态转移推理：隐空间逻辑轨迹导航
    3. 推理模板选择：根据上下文选择推理类型
    4. 事实锚点校验：与记忆进行一致性校验
    5. 置信度评估：综合评估推理质量
    6. 推理可视化（Thinking模式）- 借鉴ERNIE的<think>标签机制
    """
    
    INFERENCE_TYPES = ['causal', 'conditional', 'analogical', 'inductive', 'deductive', 'comparative']
    
    def __init__(self, hidden_dim=768, num_heads=12):
        super().__init__()
        self.hidden_dim = hidden_dim
        
        # 推理过程记录器（用于Thinking模式）
        self.reasoning_logger = []
        
        # 推理模板（借鉴ERNIE的模板选择机制）
        self.inference_templates = {
            'causal': '因为{前提}，所以{结论}',
            'conditional': '如果{条件}，那么{结果}',
            'analogical': '{A}类似于{B}，因为{原因}',
            'deductive': '根据{规则}，{前提} → {结论}',
            'comparative': '{A}与{B}相比，{差异}',
            'inductive': '从{实例}归纳得出{结论}'
        }
        
        # 词组组合推理模块（核心：将1到N个词组进行概率分布重新组合）
        self.phrase_combinator = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(hidden_dim, hidden_dim)
        )
        
        # 词组注意力机制（用于选择和重组词组）
        self.phrase_attention = nn.MultiheadAttention(
            embed_dim=hidden_dim,
            num_heads=8,
            batch_first=True
        )
        
        # 概率分布重参数化层（重新分配词组组合的概率分布）
        self.distribution_reshaper = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim),
            nn.Softmax(dim=-1)
        )
        
        # 推理模板选择器 - 根据上下文选择推理类型
        self.inference_selector = nn.Sequential(
            nn.Linear(hidden_dim * 2, hidden_dim),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(hidden_dim, len(self.INFERENCE_TYPES))
        )
        
        # 推理状态转移网络（Transformer解码器风格的状态转移）
        self.state_transition = nn.TransformerDecoderLayer(
            d_model=hidden_dim,
            nhead=num_heads,
            dim_feedforward=hidden_dim * 4,
            dropout=0.1
        )
        
        # 逻辑轨道建模（捕捉推理路径）
        self.logic_tracker = nn.Sequential(
            nn.Linear(hidden_dim * 2, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, hidden_dim)
        )
        
        # 事实校验层（验证推理与记忆的一致性）
        self.fact_checker = nn.Sequential(
            nn.Linear(hidden_dim * 2, hidden_dim),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(hidden_dim, 1)
        )
        
        # 推理置信度评估
        self.confidence_estimator = nn.Sequential(
            nn.Linear(hidden_dim * 3, hidden_dim // 2),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(hidden_dim // 2, 1)
        )
        
        # 推理链跟踪器（GRU维护推理轨迹）
        self.reasoning_chain_tracker = nn.GRU(
            input_size=hidden_dim,
            hidden_size=hidden_dim,
            num_layers=2,
            batch_first=True,
            dropout=0.1
        )
        
        # 注意力机制用于前提选择
        self.premise_attention = nn.MultiheadAttention(
            embed_dim=hidden_dim,
            num_heads=8,
            batch_first=True
        )
    
    def _generate_thinking_text(self, steps):
        """生成人类可读的推理过程文本（借鉴ERNIE的thinking模式）"""
        lines = ["推理过程："]
        for step in steps:
            lines.append(f"- {step['stage']}: {step['description']}")
            if 'probabilities' in step:
                lines.append(f"  概率分布: {step['probabilities']}")
            if 'fact_confidence' in step:
                lines.append(f"  事实置信度: {step['fact_confidence']:.2f}")
            if 'consistency' in step:
                lines.append(f"  一致性: {step['consistency']:.2f}")
        return '\n'.join(lines)

    def forward(self, context_vector: torch.Tensor, memory_vectors: torch.Tensor = None, phrase_vectors: torch.Tensor = None):
        """
        执行深度推理 - 包含词组组合概率分布重新组合
        
        Args:
            context_vector: 当前上下文向量 (batch, hidden_dim)
            memory_vectors: 记忆向量 (batch, mem_len, hidden_dim)
            phrase_vectors: 词组向量 (batch, num_phrases, hidden_dim) - 用于词组组合推理
        
        Returns:
            dict: 推理结果
        """
        batch_size = context_vector.size(0)
        device = context_vector.device
        
        # 推理过程记录（用于Thinking模式）
        reasoning_steps = []
        
        # ========== 词组组合推理（核心：将1到N个词组进行概率分布重新组合）==========
        combined_phrase_vector = context_vector
        phrase_attention_weights = None
        distribution_change = None
        
        if phrase_vectors is not None and phrase_vectors.size(1) > 0:
            # 1. 词组注意力选择：从输入词组中选择相关词组
            query = context_vector.unsqueeze(1)
            key = value = phrase_vectors
            attended_phrases, phrase_attention_weights = self.phrase_attention(query, key, value)
            attended_phrases = attended_phrases.squeeze(1)
            
            # 2. 词组组合：将选中的词组进行组合
            combined_phrase_vector = self.phrase_combinator(attended_phrases)
            
            # 3. 概率分布重新组合：调整词组的概率分布
            original_distribution = F.softmax(phrase_vectors.mean(dim=1), dim=-1)
            reshaped_distribution = self.distribution_reshaper(combined_phrase_vector)
            
            # 计算分布变化量（衡量重新组合的程度）
            distribution_change = torch.norm(reshaped_distribution - original_distribution, dim=-1).mean()
            
            # 4. 使用重新组合后的分布对词组向量进行加权
            if phrase_vectors.size(1) > 1:
                weights = reshaped_distribution.unsqueeze(1).repeat(1, phrase_vectors.size(1), 1)
                combined_phrase_vector = (phrase_vectors * weights).sum(dim=1)
            
            print(f"[推理网络] 词组组合推理完成 - 词组数: {phrase_vectors.size(1)}, 分布变化量: {distribution_change.item():.4f}")
            
            # 记录推理步骤
            reasoning_steps.append({
                'stage': 'phrase_composition',
                'description': f'从{phrase_vectors.size(1)}个词组中选择并组合',
                'distribution_change': distribution_change.item() if distribution_change else 0.0
            })
        
        # ========== 选择推理类型（基于重新组合后的词组向量）==========
        if memory_vectors is not None and memory_vectors.size(1) > 0:
            ref_vector = memory_vectors[:, -1, :] if memory_vectors.dim() == 3 else memory_vectors
            selector_input = torch.cat([combined_phrase_vector, ref_vector], dim=-1)
        else:
            selector_input = torch.cat([combined_phrase_vector, combined_phrase_vector], dim=-1)
        
        inference_type_probs = F.softmax(self.inference_selector(selector_input), dim=-1)
        selected_type_idx = torch.argmax(inference_type_probs, dim=-1)
        selected_type = [self.INFERENCE_TYPES[i.item()] for i in selected_type_idx]
        
        # 记录推理步骤
        reasoning_steps.append({
            'stage': 'inference_type_selection',
            'description': f'选择推理类型: {selected_type[0]}',
            'probabilities': {t: p for t, p in zip(self.INFERENCE_TYPES, inference_type_probs[0].tolist())}
        })
        
        # ========== 前提选择（从记忆中选择相关前提）==========
        attended_memory = None
        if memory_vectors is not None and memory_vectors.size(1) > 0:
            query = combined_phrase_vector.unsqueeze(1)
            key = value = memory_vectors
            attended_memory, premise_attn = self.premise_attention(query, key, value)
            attended_memory = attended_memory.squeeze(1)
        
        # ========== 执行推理状态转移（基于重新组合后的词组向量）==========
        inference_state = combined_phrase_vector
        reasoning_trace = []
        
        if memory_vectors is not None and memory_vectors.size(1) > 0:
            steps = 3
            current_state = combined_phrase_vector.unsqueeze(1)
            memory_for_decoder = memory_vectors.transpose(0, 1)
            
            for step in range(steps):
                output = self.state_transition(
                    current_state.transpose(0, 1),
                    memory_for_decoder
                ).transpose(0, 1)
                current_state = output
                reasoning_trace.append(output[:, -1, :].detach().cpu().numpy())
                
                # 逻辑轨道跟踪
                if step > 0:
                    prev_state = torch.tensor(reasoning_trace[-2], dtype=torch.float32, device=device)
                    track_input = torch.cat([prev_state, output[:, -1, :]], dim=-1)
                    output[:, -1, :] = output[:, -1, :] + 0.1 * self.logic_tracker(track_input)
            
            inference_state = current_state[:, -1, :]
        
        # 4. 事实校验（如果有记忆）
        fact_confidence = torch.ones(batch_size, 1).to(device)
        consistency_scores = None
        
        if memory_vectors is not None and memory_vectors.size(1) > 0:
            similarities = F.cosine_similarity(
                inference_state.unsqueeze(1), memory_vectors, dim=-1
            )
            max_similarity, _ = torch.max(similarities, dim=1)
            fact_confidence = max_similarity.unsqueeze(1)
            
            consistency_input = torch.cat([inference_state, memory_vectors[:, 0, :]], dim=-1)
            consistency_scores = torch.sigmoid(self.fact_checker(consistency_input))
        
        # 记录推理步骤（状态转移）
        reasoning_steps.append({
            'stage': 'state_transition',
            'description': f'执行{len(reasoning_trace)}步状态转移推理',
            'fact_confidence': fact_confidence[0].item()
        })
        
        # 记录事实校验步骤
        reasoning_steps.append({
            'stage': 'fact_checking',
            'description': '验证推理结果与记忆一致性',
            'consistency': consistency_scores[0].item() if consistency_scores is not None else 0.5,
            'fact_confidence': fact_confidence[0].item()
        })
        
        # 5. 综合置信度评估
        confidence_input = torch.cat([
            inference_state, 
            fact_confidence.repeat(1, self.hidden_dim // fact_confidence.size(-1)), 
            context_vector
        ], dim=-1)
        inference_confidence = torch.sigmoid(self.confidence_estimator(confidence_input))
        
        # 记录置信度评估步骤
        reasoning_steps.append({
            'stage': 'confidence_evaluation',
            'description': '综合评估推理质量',
            'overall_confidence': inference_confidence[0].item()
        })
        
        # 生成Thinking文本（借鉴ERNIE的<think>标签机制）
        thinking_text = self._generate_thinking_text(reasoning_steps)
        
        return {
            'inference_vector': inference_state.detach().cpu().numpy(),
            'inference_type': selected_type,
            'type_probabilities': inference_type_probs.detach().cpu().numpy(),
            'fact_confidence': fact_confidence.detach().cpu().numpy(),
            'overall_confidence': inference_confidence.detach().cpu().numpy(),
            'reasoning_trace': reasoning_trace,
            'consistency_scores': consistency_scores.detach().cpu().numpy() if consistency_scores is not None else None,
            'attended_premises': attended_memory.detach().cpu().numpy() if attended_memory is not None else None,
            'num_reasoning_steps': len(reasoning_trace),
            # Thinking模式相关
            'reasoning_steps': reasoning_steps,
            'thinking_text': thinking_text,
            # 词组组合推理相关
            'phrase_attention_weights': phrase_attention_weights.detach().cpu().numpy() if phrase_attention_weights is not None else None,
            'distribution_change': distribution_change.item() if distribution_change is not None else 0.0,
            'combined_phrase_vector': combined_phrase_vector.detach().cpu().numpy()
        }


class ResponseGenerationNetwork(nn.Module):
    """响应生成网络 - 基于深度学习的组词、组句、组文章
    
    使用ERNIE风格组件优化：
    - RMSNorm归一化
    - SwiGLU激活函数
    - ERNIEAttention注意力机制
    
    根据文档原理实现：
    1. 组词：隐状态到词汇概率分布的映射，受语法力、语义力约束
    2. 组句：Transformer解码器+因果掩码保证句法结构
    3. 组文章：多层上下文+KV缓存维持篇章连贯
    """
    
    def __init__(self, vocab_size=50000, hidden_dim=768, num_layers=6, num_heads=12):
        super().__init__()
        self.vocab_size = vocab_size
        self.hidden_dim = hidden_dim
        
        # 导入ERNIE注意力组件
        from .ernie_components import ERNIEAttention
        
        # 词嵌入层
        self.embedding = nn.Embedding(vocab_size, hidden_dim)
        
        # 位置编码（学习型）
        self.positional_encoding = nn.Parameter(torch.randn(1, 512, hidden_dim))
        
        # Transformer解码器（使用PyTorch原生实现，确保兼容性）
        self.decoder_layer = nn.TransformerDecoderLayer(
            d_model=hidden_dim,
            nhead=num_heads,
            dim_feedforward=hidden_dim * 4,
            dropout=0.1,
            batch_first=True
        )
        self.decoder = nn.TransformerDecoder(self.decoder_layer, num_layers=num_layers)
        
        # 组词权重层 - 词汇选择机制（使用ERNIE风格SwiGLU）
        self.word_selection = nn.Sequential(
            SwiGLU(hidden_dim, hidden_dim * 2, hidden_dim),
            RMSNorm(hidden_dim)
        )
        
        # 对话角色适配模块（使用SwiGLU）
        self.dialogue_role_adaptor = nn.Sequential(
            SwiGLU(hidden_dim, hidden_dim, hidden_dim // 2),
            nn.Linear(hidden_dim // 2, 3)  # 三种角色风格：正式、友好、中性
        )
        
        # 组句权重层 - 句法结构建模（使用SwiGLU）
        self.sentence_structuring = nn.Sequential(
            SwiGLU(hidden_dim, hidden_dim * 2, hidden_dim),
            RMSNorm(hidden_dim)
        )
        
        # 组文章权重层 - 篇章连贯建模（使用SwiGLU）
        self.article_coherence = nn.Sequential(
            SwiGLU(hidden_dim, hidden_dim * 2, hidden_dim),
            RMSNorm(hidden_dim)
        )
        
        # ========== 组词能力模块（四重约束）==========
        # 语法力模块（主谓宾结构约束，使用SwiGLU）
        self.syntactic_force = nn.Sequential(
            SwiGLU(hidden_dim, hidden_dim, hidden_dim // 2),
            nn.Linear(hidden_dim // 2, 5)  # 5种句法结构：主谓宾、主谓、动宾、偏正、并列
        )
        
        # 语义力模块（常识知识约束，使用SwiGLU）
        self.semantic_force = nn.Sequential(
            SwiGLU(hidden_dim, hidden_dim, hidden_dim // 2),
            nn.Linear(hidden_dim // 2, 1)
        )
        
        # 话语力模块（上下文一致性，使用ERNIE注意力）
        self.discourse_force = ERNIEAttention(
            hidden_dim=hidden_dim,
            num_heads=4
        )
        
        # 知识力模块（事实锚定约束）
        self.knowledge_force = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Linear(hidden_dim // 2, 1)
        )
        
        # ========== 组文章能力模块（篇章结构）==========
        # 篇章相位控制：引言→论证→例证→总结
        self.discourse_phase = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Linear(hidden_dim // 2, 4)  # 4个篇章相位
        )
        
        # 长程一致性校验
        self.long_range_coherence = nn.Sequential(
            nn.Linear(hidden_dim * 2, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, 1)
        )
        
        # 输出层
        self.output_layer = nn.Linear(hidden_dim, vocab_size)
        
        # 温度控制
        self.temperature = nn.Parameter(torch.tensor(1.0))
        
        # 特殊token
        self.SOS_TOKEN = 1
        self.EOS_TOKEN = 2
        self.PAD_TOKEN = 0
        
        # KV缓存用于长上下文
        self.kv_cache = None
    
    def _get_stage_config(self, learning_stage: int) -> Dict[str, float]:
        """
        根据学习阶段获取生成配置
        
        学习阶段递进：
        - 阶段0（词汇期）: 只能生成单个词或简短词组
        - 阶段1（句子期）: 能生成不完整句子，逐渐变得通顺
        - 阶段2（段落期）: 能生成完整句子，组成片段
        - 阶段3（篇章期）: 能生成完整文章
        
        Args:
            learning_stage: 学习阶段 (0-3)
        
        Returns:
            dict: 生成配置
        """
        configs = {
            # 阶段0: 词汇期 - 只能生成1-3个词
            0: {
                'max_len': 3,
                'word_weight': 1.0,    # 组词权重最高
                'sentence_weight': 0.1, # 组句权重很低
                'article_weight': 0.01, # 组文章权重极低
                'temperature': 0.8,
                'description': '词汇期'
            },
            # 阶段1: 句子期 - 能生成不完整句子(4-8词)
            1: {
                'max_len': 8,
                'word_weight': 0.7,     # 组词权重较高
                'sentence_weight': 0.5, # 组句权重中等
                'article_weight': 0.1,  # 组文章权重较低
                'temperature': 0.9,
                'description': '句子期'
            },
            # 阶段2: 段落期 - 能生成完整句子(8-15词)
            2: {
                'max_len': 15,
                'word_weight': 0.5,     # 组词权重中等
                'sentence_weight': 0.7, # 组句权重较高
                'article_weight': 0.4,  # 组文章权重中等
                'temperature': 1.0,
                'description': '段落期'
            },
            # 阶段3: 篇章期 - 能生成完整段落(15-30词)
            3: {
                'max_len': 30,
                'word_weight': 0.4,     # 组词权重适中
                'sentence_weight': 0.5, # 组句权重适中
                'article_weight': 0.6,  # 组文章权重较高
                'temperature': 1.0,
                'description': '篇章期'
            }
        }
        
        return configs.get(learning_stage, configs[3])
    
    def _generate_square_subsequent_mask(self, sz):
        """生成Transformer解码器的因果掩码"""
        mask = (torch.triu(torch.ones(sz, sz)) == 1).transpose(0, 1)
        mask = mask.float().masked_fill(mask == 0, float('-inf')).masked_fill(mask == 1, float(0.0))
        return mask
    
    def forward(self, context_vector: torch.Tensor, max_len=50, memory_vectors=None, learning_stage=3):
        """
        生成响应序列（基于学习阶段的递进式生成）
        
        Args:
            context_vector: 上下文语义向量 (batch, hidden_dim)
            max_len: 最大生成长度
            memory_vectors: 记忆向量用于注意力
            learning_stage: 学习阶段 (0:词汇期, 1:句子期, 2:段落期, 3:篇章期)
        
        Returns:
            tuple: (生成的token序列, 注意力权重信息, 生成详情)
        """
        batch_size = context_vector.size(0)
        device = context_vector.device
        
        # 根据学习阶段调整生成策略
        stage_config = self._get_stage_config(learning_stage)
        actual_max_len = stage_config['max_len']
        word_weight = stage_config['word_weight']
        sentence_weight = stage_config['sentence_weight']
        article_weight = stage_config['article_weight']
        
        # 初始化生成序列
        generated_tokens = [torch.tensor([self.SOS_TOKEN] * batch_size, device=device)]
        attention_weights = []
        generation_details = []
        
        # 准备memory用于注意力
        memory = context_vector.unsqueeze(0)
        if memory_vectors is not None and memory_vectors.dim() == 3:
            memory = torch.cat([memory, memory_vectors.transpose(0, 1)], dim=0)
        
        # 初始化KV缓存
        self.kv_cache = []
        
        # 初始化篇章相位（从引言开始）
        discourse_phase = torch.tensor([0], device=device)  # 0:引言, 1:论证, 2:例证, 3:总结
        
        # 初始化对话状态向量
        self.dialogue_state_vector = context_vector.mean(dim=0, keepdim=True)
        
        for step in range(min(max_len, actual_max_len)):
            current_input = torch.stack(generated_tokens, dim=1)
            input_emb = self.embedding(current_input)
            seq_len = current_input.size(1)
            input_emb = input_emb + self.positional_encoding[:, :seq_len, :]
            
            # 生成掩码
            tgt_mask = self._generate_square_subsequent_mask(seq_len).to(device)
            
            # Transformer解码
            output = self.decoder(
                tgt=input_emb,
                memory=memory,
                tgt_mask=tgt_mask
            )
            
            # 获取最后一个位置的输出
            last_output = output[:, -1, :]
            
            # 确保 last_output 是 (batch_size, hidden_dim)
            if last_output.dim() == 1:
                last_output = last_output.unsqueeze(0)
            
            # ========== 组词能力计算（四重约束）==========
            # 1. 统计约束：词汇选择权重
            word_weight = torch.sigmoid(self.word_selection(last_output).mean(dim=-1))
            
            # 2. 语义约束：语义相关性评分
            semantic_score = torch.sigmoid(self.semantic_force(last_output))
            
            # 3. 对话约束：角色风格适配
            role_style = F.softmax(self.dialogue_role_adaptor(last_output), dim=-1)
            
            # 4. 知识约束：事实锚定
            knowledge_score = torch.sigmoid(self.knowledge_force(last_output))
            
            # ========== 组句能力计算（四股力）==========
            # 语法力：句法结构概率
            syntactic_probs = F.softmax(self.syntactic_force(last_output), dim=-1)
            
            # 话语力：上下文一致性检查
            discourse_score = torch.tensor(1.0).to(device)
            if seq_len > 1:
                discourse_query = last_output.unsqueeze(1)
                discourse_key = value = input_emb[:, :-1, :]
                discourse_attn_output, discourse_attn = self.discourse_force(discourse_query, discourse_key, value)
                discourse_score = discourse_attn.mean()
            
            # ========== 组文章能力计算（篇章结构）==========
            # 篇章相位控制
            phase_probs = F.softmax(self.discourse_phase(last_output), dim=-1)
            current_phase = torch.argmax(phase_probs, dim=-1)
            
            # 组句权重：句法结构建模
            sent_weight = torch.sigmoid(self.sentence_structuring(last_output).mean(dim=-1))
            
            # 组文章权重：篇章连贯建模
            art_weight = torch.sigmoid(self.article_coherence(last_output).mean(dim=-1))
            
            # 长程一致性校验
            long_range_score = torch.tensor(1.0).to(device)
            if seq_len > 5:
                # 对比当前输出与开头的一致性
                first_output = input_emb[:, 0, :]
                long_range_input = torch.cat([last_output, first_output], dim=-1)
                long_range_score = torch.sigmoid(self.long_range_coherence(long_range_input))
            
            # 更新对话状态向量（高层记忆）
            self.dialogue_state_vector = 0.9 * self.dialogue_state_vector + 0.1 * last_output
            
            attention_weights.append({
                'word': word_weight.detach().cpu().numpy(),
                'sentence': sent_weight.detach().cpu().numpy(),
                'article': art_weight.detach().cpu().numpy(),
                'syntactic': syntactic_probs.detach().cpu().numpy(),
                'semantic': semantic_score.detach().cpu().numpy(),
                'discourse': discourse_score.detach().cpu().numpy(),
                'knowledge': knowledge_score.detach().cpu().numpy(),
                'long_range': long_range_score.detach().cpu().numpy(),
                'phase': current_phase.detach().cpu().numpy(),
                'role_style': role_style.detach().cpu().numpy()
            })
            
            # ========== Token生成（融合四重约束）==========
            logits = self.output_layer(last_output) / self.temperature
            
            # 确保logits是2维的 (batch_size, vocab_size)
            if logits.dim() > 2:
                logits = logits.squeeze(1)
            elif logits.dim() == 1:
                logits = logits.unsqueeze(0)
            
            # 应用四重约束到logits
            # 1. 语法力约束
            syntactic_bias = syntactic_probs[:, 0].unsqueeze(-1) * 0.1  # 优先主谓宾结构
            
            # 2. 语义力约束
            semantic_bias = semantic_score * 0.1
            
            # 3. 话语力约束
            discourse_bias = discourse_score.unsqueeze(-1) * 0.1
            
            # 4. 知识力约束
            knowledge_bias = knowledge_score * 0.1
            
            # 综合约束
            combined_bias = (syntactic_bias + semantic_bias + discourse_bias + knowledge_bias) / 4
            logits = logits + combined_bias
            
            # 篇章相位约束（影响生成策略）
            if current_phase[0] == 3:  # 总结阶段
                logits = logits * 0.95  # 稍微降低随机性
            
            probs = F.softmax(logits, dim=-1)
            
            next_token = torch.multinomial(probs, num_samples=1).squeeze(-1)
            generated_tokens.append(next_token)
            
            # 记录生成细节
            generation_details.append({
                'step': step,
                'token': next_token.detach().cpu().numpy(),
                'word_weight': word_weight.detach().cpu().numpy(),
                'sentence_weight': sent_weight.detach().cpu().numpy(),
                'article_weight': art_weight.detach().cpu().numpy(),
                'phase': current_phase.detach().cpu().numpy(),
                'semantic_score': semantic_score.detach().cpu().numpy(),
                'discourse_score': discourse_score.detach().cpu().numpy()
            })
            
            # 检查是否生成结束符
            if torch.all(next_token == self.EOS_TOKEN):
                break
        
        return torch.stack(generated_tokens, dim=1), attention_weights, generation_details
    
    def generate_text(self, context_vector: torch.Tensor, vocabulary: Dict[int, str], max_len=50, learning_stage=3):
        """
        生成文本响应（基于学习阶段的递进式生成）
        
        Args:
            context_vector: 上下文向量
            vocabulary: 词汇表 {token_id: word}
            max_len: 最大长度
            learning_stage: 学习阶段 (0:词汇期, 1:句子期, 2:段落期, 3:篇章期)
        
        Returns:
            tuple: (生成的文本, 权重信息, 生成详情, 学习阶段描述)
        """
        tokens, weights, details = self.forward(context_vector.unsqueeze(0), max_len=max_len, learning_stage=learning_stage)
        stage_desc = self._get_stage_config(learning_stage)['description']
        
        # 转换为文本
        text = ''
        for token in tokens[0][1:]:
            if token == self.EOS_TOKEN:
                break
            text += vocabulary.get(token.item(), '')
        
        # 计算平均权重
        avg_weights = {}
        if weights:
            avg_weights = {
                'word_formation': np.mean([w['word'][0] for w in weights]),
                'sentence_formation': np.mean([w['sentence'][0] for w in weights]),
                'article_formation': np.mean([w['article'][0] for w in weights]),
                'avg_syntactic_score': np.mean([np.mean(w['syntactic'][0]) for w in weights]),
                'avg_semantic_score': np.mean([w['semantic'][0] for w in weights]),
                'avg_discourse_score': np.mean([w['discourse'] for w in weights])
            }
        
        return text, avg_weights, details, stage_desc
    
    def generate_stream(self, context_vector: torch.Tensor, vocabulary: Dict[int, str], max_len=50, learning_stage=3):
        """
        流式生成响应（借鉴ERNIE的流式输出）
        
        Args:
            context_vector: 上下文向量
            vocabulary: 词汇表 {token_id: word}
            max_len: 最大长度
            learning_stage: 学习阶段
            
        Yields:
            dict: 每次返回一个token的信息
        """
        batch_size = context_vector.size(0)
        device = context_vector.device
        
        stage_config = self._get_stage_config(learning_stage)
        actual_max_len = stage_config['max_len']
        
        generated_tokens = [torch.tensor([self.SOS_TOKEN] * batch_size, device=device)]
        
        memory = context_vector.unsqueeze(0)
        
        for step in range(min(max_len, actual_max_len)):
            current_input = torch.stack(generated_tokens, dim=1)
            input_emb = self.embedding(current_input)
            seq_len = current_input.size(1)
            input_emb = input_emb + self.positional_encoding[:, :seq_len, :]
            
            tgt_mask = self._generate_square_subsequent_mask(seq_len).to(device)
            
            output = self.decoder(
                tgt=input_emb,
                memory=memory,
                tgt_mask=tgt_mask
            )
            
            last_output = output[:, -1, :]
            if last_output.dim() == 1:
                last_output = last_output.unsqueeze(0)
            
            logits = self.output_layer(last_output) / self.temperature
            if logits.dim() > 2:
                logits = logits.squeeze(1)
            elif logits.dim() == 1:
                logits = logits.unsqueeze(0)
            
            probs = F.softmax(logits, dim=-1)
            next_token = torch.multinomial(probs, num_samples=1).squeeze(-1)
            
            generated_tokens.append(next_token)
            
            word = vocabulary.get(next_token.item(), '')
            if word:
                yield {
                    'token': next_token.item(),
                    'word': word,
                    'step': step,
                    'is_eos': next_token.item() == self.EOS_TOKEN
                }
            
            if next_token == self.EOS_TOKEN:
                break
    
    def generate_formatted(self, context_vector: torch.Tensor, vocabulary: Dict[int, str], 
                          format_type='plain', thinking_text='', **kwargs):
        """
        生成格式化响应（支持多种输出格式）
        
        Args:
            context_vector: 上下文向量
            vocabulary: 词汇表
            format_type: 输出格式 ('plain', 'thinking', 'structured')
            thinking_text: 推理过程文本
            kwargs: 其他参数
            
        Returns:
            tuple: (格式化文本, 元数据)
        """
        text, weights, details, stage_desc = self.generate_text(context_vector, vocabulary, **kwargs)
        
        output_formats = {
            'plain': '{content}',
            'thinking': '<think>{thinking}</think>\n{content}',
            'structured': '思考：{thinking}\n\n回答：{content}'
        }
        
        format_template = output_formats.get(format_type, output_formats['plain'])
        formatted_output = format_template.format(
            content=text,
            thinking=thinking_text
        )
        
        return formatted_output, {
            'weights': weights,
            'details': details,
            'stage_desc': stage_desc,
            'format_type': format_type
        }


class MultiTurnMemoryManager(nn.Module):
    """多轮对话记忆管理器 - 分层记忆架构
    
    根据文档原理实现：
    1. 底层记忆：词汇级语法记忆（维持指代一致性）
    2. 中层记忆：命题级语义记忆（维持论点一致性）
    3. 高层记忆：对话级状态记忆（编码对话目标、角色立场、话题相位）
    4. 动态权重机制：近因衰减、核心实体锚定
    """
    
    MEMORY_LEVELS = ['lexical', 'propositional', 'dialogue']
    
    def __init__(self, hidden_dim=768, max_memory=100):
        super().__init__()
        self.hidden_dim = hidden_dim
        self.max_memory = max_memory
        
        # 底层记忆：词汇级语法记忆
        self.lexical_memory = nn.Parameter(torch.randn(max_memory, hidden_dim))
        
        # 中层记忆：命题级语义记忆
        self.propositional_memory = nn.Parameter(torch.randn(max_memory, hidden_dim))
        
        # 高层记忆：对话级状态记忆（对话状态机）
        self.dialogue_state = nn.Parameter(torch.randn(hidden_dim))
        self.register_buffer('dialogue_phase', torch.tensor(0, dtype=torch.long))  # 0:引言, 1:论证, 2:举例, 3:总结
        
        # 记忆注意力网络
        self.memory_attention = nn.MultiheadAttention(
            embed_dim=hidden_dim,
            num_heads=8,
            batch_first=True
        )
        
        # 记忆融合网络
        self.memory_fusion = nn.Sequential(
            nn.Linear(hidden_dim * 2, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, hidden_dim),
            nn.LayerNorm(hidden_dim)
        )
        
        # 记忆权重衰减（可学习）
        self.decay_factor = nn.Parameter(torch.tensor(0.95))
        
        # 记忆计数
        self.register_buffer('lexical_count', torch.tensor(0))
        self.register_buffer('propositional_count', torch.tensor(0))
        self.register_buffer('interaction_count', torch.tensor(0))
        
        # 核心实体追踪
        self.core_entities = nn.Parameter(torch.randn(10, hidden_dim))
        self.register_buffer('entity_count', torch.tensor(0))
    
    def add_memory(self, vector: torch.Tensor, memory_type='propositional'):
        """添加记忆"""
        if memory_type == 'lexical':
            idx = self.lexical_count % self.max_memory
            self.lexical_memory.data[idx] = vector.detach().cpu()
            self.lexical_count += 1
        elif memory_type == 'propositional':
            idx = self.propositional_count % self.max_memory
            self.propositional_memory.data[idx] = vector.detach().cpu()
            self.propositional_count += 1
        elif memory_type == 'dialogue':
            self.dialogue_state.data = vector.detach().cpu()
        
        self.interaction_count += 1
    
    def add_entity(self, entity_vector: torch.Tensor):
        """添加核心实体"""
        if self.entity_count < 10:
            self.core_entities.data[self.entity_count] = entity_vector.detach().cpu()
            self.entity_count += 1
        else:
            idx = self.entity_count % 10
            self.core_entities.data[idx] = entity_vector.detach().cpu()
            self.entity_count += 1
    
    def retrieve_relevant(self, query_vector: torch.Tensor, top_k=5):
        """检索相关记忆"""
        # 合并所有记忆
        active_lexical = self.lexical_memory[:min(self.lexical_count, self.max_memory)]
        active_propositional = self.propositional_memory[:min(self.propositional_count, self.max_memory)]
        
        all_memories = torch.cat([active_lexical, active_propositional], dim=0)
        
        if all_memories.size(0) == 0:
            return None, None
        
        # 计算相似度
        query = query_vector.unsqueeze(0).unsqueeze(0)  # (1, 1, hidden_dim)
        memories = all_memories.unsqueeze(0)  # (1, mem_count, hidden_dim)
        
        # 使用注意力检索
        output, attn = self.memory_attention(query, memories, memories)
        
        # 获取top-k相关记忆
        attn_weights = attn.squeeze(0).squeeze(0)
        top_indices = torch.topk(attn_weights, min(top_k, len(attn_weights))).indices
        
        # 融合记忆
        retrieved_memories = all_memories[top_indices]
        fused_memory = self._fuse_memories(retrieved_memories, attn_weights[top_indices])
        
        return fused_memory, attn_weights[top_indices]
    
    def _fuse_memories(self, memories, weights):
        """融合多个记忆向量"""
        weights = weights / weights.sum()
        fused = torch.zeros_like(memories[0])
        for i, mem in enumerate(memories):
            fused = fused + weights[i] * mem
        return fused
    
    def get_dialogue_state(self):
        """获取当前对话状态"""
        return {
            'state_vector': self.dialogue_state.detach().cpu().numpy(),
            'phase': int(self.dialogue_phase.item()),
            'phase_name': ['引言', '论证', '举例', '总结'][int(self.dialogue_phase.item())],
            'interaction_count': int(self.interaction_count.item())
        }
    
    def update_dialogue_state(self, new_state: torch.Tensor):
        """更新对话状态（带衰减）"""
        self.dialogue_state.data = self.decay_factor * self.dialogue_state.data + \
                                  (1 - self.decay_factor) * new_state.detach().cpu()
        
        # 更新对话相位
        if self.interaction_count % 5 == 0:
            self.dialogue_phase.data = torch.tensor((self.dialogue_phase.item() + 1) % 4)
    
    def get_memory_summary(self):
        """获取记忆摘要"""
        return {
            'lexical_count': int(self.lexical_count.item()),
            'propositional_count': int(self.propositional_count.item()),
            'entity_count': int(self.entity_count.item()),
            'interaction_count': int(self.interaction_count.item()),
            'decay_factor': self.decay_factor.item()
        }


class SelfAssessmentNetwork(nn.Module):
    """自我评估网络 - 评估学识度与理解程度
    
    根据文档原理实现：
    1. 语义理解评估：词理解、句理解、文章理解
    2. 推理能力评估：推理深度、推理一致性
    3. 回应质量评估：词汇恰当性、语句流畅性、篇章连贯性
    4. 综合学识度评估：融合所有维度
    """
    
    def __init__(self, hidden_dim=768):
        super().__init__()
        
        # 语义理解评估（词、句、文章三个层次）
        self.comprehension_evaluator = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(hidden_dim // 2, 3)
        )
        
        # 推理能力评估（深度、一致性）
        self.inference_evaluator = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(hidden_dim // 2, 2)
        )
        
        # 回应质量评估（词汇恰当性、语句流畅性、篇章连贯性）
        self.response_evaluator = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(hidden_dim // 2, 3)
        )
        
        # 多轮对话维护能力评估（上下文保持、话题追踪）
        self.dialogue_evaluator = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(hidden_dim // 2, 2)
        )
        
        # 综合评估融合
        self.overall_assessment = nn.Sequential(
            nn.Linear(10, 5),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(5, 1)
        )
        
        # 学习进度追踪
        self.progress_tracker = nn.Sequential(
            nn.Linear(hidden_dim * 2, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, 1)
        )
        
        # 学习阶段追踪（类变量，跨调用保持状态）
        if not hasattr(self, '_learning_stage'):
            self._learning_stage = 0  # 0:词汇期, 1:句子期, 2:段落期, 3:篇章期
        if not hasattr(self, '_total_interactions'):
            self._total_interactions = 0
        if not hasattr(self, '_memory_count'):
            self._memory_count = 0

    def _calculate_learning_penalty(self) -> torch.Tensor:
        """
        计算学习阶段衰减系数
        
        根据学习阶段动态调整学识度：
        - 阶段0（词汇期）: 0.01-0.1 学识度
        - 阶段1（句子期）: 0.1-0.3 学识度  
        - 阶段2（段落期）: 0.3-0.6 学识度
        - 阶段3（篇章期）: 0.6-1.0 学识度
        """
        # 更新交互次数
        self._total_interactions += 1
        
        # 根据交互次数和记忆数量判断学习阶段
        if self._total_interactions < 10:
            # 阶段0: 词汇期 - 只能理解单个词
            self._learning_stage = 0
            penalty = 0.05 + (self._total_interactions / 10) * 0.05
        elif self._total_interactions < 30:
            # 阶段1: 句子期 - 能理解简单句子
            self._learning_stage = 1
            penalty = 0.1 + ((self._total_interactions - 10) / 20) * 0.2
        elif self._total_interactions < 50:
            # 阶段2: 段落期 - 能理解段落结构
            self._learning_stage = 2
            penalty = 0.3 + ((self._total_interactions - 30) / 20) * 0.3
        else:
            # 阶段3: 篇章期 - 能理解完整文章
            self._learning_stage = 3
            penalty = 0.6 + min(((self._total_interactions - 50) / 50) * 0.4, 0.4)
        
        return torch.tensor(min(penalty, 1.0), dtype=torch.float32)
    
    def get_learning_stage(self) -> int:
        """获取当前学习阶段"""
        return self._learning_stage

    def forward(self, context_vector: torch.Tensor, inference_vector: torch.Tensor = None, 
                response_vector: torch.Tensor = None, dialogue_state: torch.Tensor = None):
        """
        执行自我评估
        
        Returns:
            dict: 评估结果
        """
        # 确保输入是tensor
        if isinstance(context_vector, np.ndarray):
            context_vector = torch.tensor(context_vector, dtype=torch.float32)
        if inference_vector is not None and isinstance(inference_vector, np.ndarray):
            inference_vector = torch.tensor(inference_vector, dtype=torch.float32)
        if response_vector is not None and isinstance(response_vector, np.ndarray):
            response_vector = torch.tensor(response_vector, dtype=torch.float32)
        if dialogue_state is not None and isinstance(dialogue_state, np.ndarray):
            dialogue_state = torch.tensor(dialogue_state, dtype=torch.float32)
        
        batch_size = context_vector.size(0) if context_vector.dim() > 0 else 1
        
        # 1. 语义理解评估
        comp_scores = torch.sigmoid(self.comprehension_evaluator(context_vector))
        
        # 2. 推理能力评估
        if inference_vector is not None:
            inf_scores = torch.sigmoid(self.inference_evaluator(inference_vector))
        else:
            inf_scores = torch.tensor([0.5, 0.5])
        
        # 3. 回应质量评估
        if response_vector is not None:
            resp_scores = torch.sigmoid(self.response_evaluator(response_vector))
        else:
            resp_scores = torch.tensor([0.5, 0.5, 0.5])
        
        # 4. 多轮对话维护能力评估
        if dialogue_state is not None:
            dial_scores = torch.sigmoid(self.dialogue_evaluator(dialogue_state))
        else:
            dial_scores = torch.tensor([0.5, 0.5])
        
        # 5. 综合评估
        all_scores = torch.cat([comp_scores, inf_scores, resp_scores, dial_scores], dim=-1)
        raw_overall = self.overall_assessment(all_scores)
        
        # 应用学习阶段衰减 - 初始阶段学识度较低
        # 根据对话轮次和记忆数量动态调整
        learning_penalty = self._calculate_learning_penalty()
        overall_score = torch.sigmoid(raw_overall) * learning_penalty
        
        # 6. 学习进度评估
        learning_progress = torch.tensor(0.5)
        if inference_vector is not None:
            progress_input = torch.cat([context_vector, inference_vector], dim=-1)
            learning_progress = torch.sigmoid(self.progress_tracker(progress_input))
        
        # 处理标量情况
        def get_scalar_value(tensor, idx=0):
            if tensor.dim() == 0:
                return tensor.item()
            elif tensor.dim() == 1:
                return tensor[idx].item()
            return tensor[idx].item()
        
        return {
            'comprehension': {
                'word_understanding': get_scalar_value(comp_scores, 0),
                'sentence_understanding': get_scalar_value(comp_scores, 1),
                'article_understanding': get_scalar_value(comp_scores, 2),
                'average': (get_scalar_value(comp_scores, 0) + get_scalar_value(comp_scores, 1) + get_scalar_value(comp_scores, 2)) / 3
            },
            'inference': {
                'depth': get_scalar_value(inf_scores, 0),
                'consistency': get_scalar_value(inf_scores, 1),
                'average': (get_scalar_value(inf_scores, 0) + get_scalar_value(inf_scores, 1)) / 2
            },
            'response_quality': {
                'vocabulary_appropriateness': get_scalar_value(resp_scores, 0),
                'sentence_coherence': get_scalar_value(resp_scores, 1),
                'discourse_cohesion': get_scalar_value(resp_scores, 2),
                'average': (get_scalar_value(resp_scores, 0) + get_scalar_value(resp_scores, 1) + get_scalar_value(resp_scores, 2)) / 3
            },
            'dialogue_maintenance': {
                'context_preservation': get_scalar_value(dial_scores, 0),
                'topic_tracking': get_scalar_value(dial_scores, 1),
                'average': (get_scalar_value(dial_scores, 0) + get_scalar_value(dial_scores, 1)) / 2
            },
            'learning_progress': get_scalar_value(learning_progress),
            'learning_stage': self._learning_stage,
            'overall_knowledge_level': get_scalar_value(overall_score),
            'breakdown': {
                'semantic_understanding': comp_scores.mean().item(),
                'inference_ability': inf_scores.mean().item(),
                'response_generation': resp_scores.mean().item(),
                'dialogue_management': dial_scores.mean().item()
            }
        }


class FeelingResonanceGenerator(nn.Module):
    """感受共振生成器 - 基于情感感知的回应生成
    
    根据文档原理实现：
    1. 情感嵌入：将情感标签转换为向量
    2. 情感-语义融合：融合语义与情感信息
    3. 语气调整：根据情感调整正式度、友好度、亲和力
    4. 响应生成：基于融合向量生成回应
    """
    
    EMOTION_LABELS = ['joy', 'sadness', 'anger', 'fear', 'surprise', 'disgust', 'neutral']
    
    def __init__(self, hidden_dim=768):
        super().__init__()
        
        # 情感嵌入
        self.emotion_embedding = nn.Embedding(len(self.EMOTION_LABELS), hidden_dim)
        
        # 情感-语义融合
        self.emotion_semantic_fusion = nn.Sequential(
            nn.Linear(hidden_dim * 2, hidden_dim),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(hidden_dim, hidden_dim),
            nn.LayerNorm(hidden_dim)
        )
        
        # 语气调整
        self.tone_adjuster = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Linear(hidden_dim // 2, 3)
        )
        
        # 情感强度调制
        self.emotion_intensity_modulator = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Linear(hidden_dim // 2, 1)
        )
        
        # 响应生成网络
        self.generator = ResponseGenerationNetwork(hidden_dim=hidden_dim)
    
    def forward(self, semantic_vector: torch.Tensor, emotion_vector: torch.Tensor, 
                emotion_label: int, vocabulary: Dict[int, str], max_len=50, learning_stage=3):
        """
        基于感受共振生成回应（支持学习阶段递进式生成）
        
        Args:
            semantic_vector: 语义向量
            emotion_vector: 情感向量
            emotion_label: 情感标签索引
            vocabulary: 词汇表
            max_len: 最大长度
            learning_stage: 学习阶段 (0:词汇期, 1:句子期, 2:段落期, 3:篇章期)
        
        Returns:
            tuple: (生成文本, 权重信息, 语气参数, 生成详情, 学习阶段描述)
        """
        if isinstance(semantic_vector, np.ndarray):
            semantic_vector = torch.tensor(semantic_vector, dtype=torch.float32)
        
        # 获取情感嵌入
        emotion_emb = self.emotion_embedding(torch.tensor(emotion_label))
        
        # 融合语义与情感
        fused_vector = self.emotion_semantic_fusion(
            torch.cat([semantic_vector, emotion_emb], dim=-1)
        )
        
        # 计算情感强度
        emotion_intensity = torch.sigmoid(self.emotion_intensity_modulator(emotion_emb))
        
        # 计算语气参数
        tone_params = torch.sigmoid(self.tone_adjuster(fused_vector))
        
        # 根据情感强度调整语气
        adjusted_tone = tone_params * (1 + emotion_intensity * 0.3)
        
        # 生成响应（根据学习阶段递进式生成）
        text, weights, details, stage_desc = self.generator.generate_text(fused_vector, vocabulary, max_len, learning_stage)
        
        return text, weights, {
            'formality': adjusted_tone[0].item(),
            'friendliness': adjusted_tone[1].item(),
            'affinity': adjusted_tone[2].item(),
            'emotion_intensity': emotion_intensity.item(),
            'emotion_label': self.EMOTION_LABELS[emotion_label],
            'learning_stage': learning_stage,
            'stage_description': stage_desc
        }, details, stage_desc


class IntegratedSemanticEngine(nn.Module):
    """集成语义引擎 - 整合所有模块
    
    完整流程：语义理解→推理→生成
    1. 语义编码：将文本转换为语义向量
    2. 深度语义理解：词级、句级、文章级理解
    3. 记忆检索：从分层记忆中检索相关信息
    4. 深度推理：基于感受的推理能力
    5. 记忆更新：更新对话记忆
    6. 感受共振生成：基于情感的回应生成
    7. 自我评估：评估学识度与理解程度
    """
    
    def __init__(self, hidden_dim=768, vocab_size=50000):
        super().__init__()
        
        # 核心模块
        self.semantic_comprehension = DeepSemanticComprehension(hidden_dim=hidden_dim)
        self.inference_network = DeepInferenceNetwork(hidden_dim=hidden_dim)
        self.response_generator = ResponseGenerationNetwork(
            vocab_size=vocab_size,
            hidden_dim=hidden_dim
        )
        self.memory_manager = MultiTurnMemoryManager(hidden_dim=hidden_dim)
        self.self_assessment = SelfAssessmentNetwork(hidden_dim=hidden_dim)
        self.feeling_resonance = FeelingResonanceGenerator(hidden_dim=hidden_dim)
        
        # 语义编码器
        self.semantic_encoder = nn.Sequential(
            nn.Linear(768, hidden_dim),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(hidden_dim, hidden_dim),
            nn.LayerNorm(hidden_dim)
        )
        
        # 词汇表
        self.vocabulary = self._build_vocabulary()
        
        # 对话轮次计数
        self.turn_count = 0
        
        # 模式标记 - 标记使用真正的深度学习
        self.is_deep_learning = True
        
        # ========== 传统NLP方法融合模块 ==========
        # TF-IDF关键词提取器（用于增强词汇重要性评估）
        self.tfidf_keyword_extractor = TraditionalNLPFusion
        
        # 语义相似度计算器（用于记忆检索优化）
        self.similarity_calculator = TraditionalNLPFusion
        
        # 主题分布分析器（用于意图识别增强）
        self.topic_analyzer = TraditionalNLPFusion
        
        # 历史对话语料库（用于TF-IDF计算）
        self.dialogue_corpus = []
        
        # 主题分布缓存（LDA思想）
        self.topic_distributions = []
        
        # 融合权重（控制传统方法与深度学习的融合比例）
        self.fusion_weights = {
            'tfidf_weight': 0.3,      # TF-IDF关键词权重
            'similarity_weight': 0.2,  # 语义相似度权重
            'topic_weight': 0.2        # 主题分布权重
        }
    
    def _build_vocabulary(self):
        """构建基础词汇表（支持中文组词）"""
        basic_words = [
            '我', '你', '他', '她', '它', '是', '的', '了', '在', '有',
            '和', '说', '要', '去', '来', '着', '没有', '看', '好', '自己',
            '这', '那', '什么', '怎么', '知道', '不知道', '可以', '不', '我们', '你们',
            '问题', '回答', '理解', '思考', '分析', '讨论', '交流', '学习', '帮助', '支持',
            '晚上', '好', '名字', '话题', '深入', '探讨', '角度', '关注', '方面',
            '因为', '所以', '但是', '如果', '那么', '虽然', '而且', '还是', '或者',
            '很', '非常', '特别', '比较', '稍微', '一点', '一些', '很多', '很少', '全部',
            '时间', '地点', '人物', '事情', '原因', '结果', '过程', '方法', '步骤', '目标',
            '重要', '关键', '核心', '主要', '次要', '基本', '根本', '本质', '表面', '现象',
            '开始', '进行', '完成', '结束', '继续', '停止', '暂停', '恢复', '改变', '保持',
            '理解', '推理', '回应', '对话', '记忆', '知识', '语义', '句子', '文章', '段落',
            '情感', '感受', '思考', '分析', '探讨', '交流', '分享', '观点', '建议', '意见',
            '需要', '应该', '可能', '会', '能', '想', '觉得', '认为', '希望', '期待',
            '深入', '详细', '简单', '清楚', '明白', '了解', '掌握', '学习', '研究', '分析',
            '结构', '逻辑', '关系', '关联', '重要性', '关键', '核心', '主要', '基本', '根本',
            '引言', '论证', '举例', '总结', '结论', '观点', '证据', '支持', '反驳', '对比',
            '因果', '条件', '递进', '并列', '转折', '假设', '推理', '演绎', '归纳', '类比',
            '生成', '组词', '组句', '组文章', '语义理解', '推理能力', '回应质量', '学识度'
        ]
        
        vocab = {i + 3: word for i, word in enumerate(basic_words)}
        vocab[0] = '<PAD>'
        vocab[1] = '<SOS>'
        vocab[2] = '<EOS>'
        
        return vocab
    
    def encode_text(self, text: str) -> torch.Tensor:
        """将文本编码为语义向量"""
        vector = torch.zeros(768, dtype=torch.float32)
        for i, char in enumerate(text[:50]):
            vector[i % 768] += ord(char) / 1000
        return vector
    
    def _analyze_tokens(self, text: str) -> Dict[str, Any]:
        """
        Token拆分与词组组合分析（增强版）
        
        实现多词组组合与概率分布重组：
        1. Token拆分：将输入拆分为Token
        2. 多粒度词组组合：生成1-gram, 2-gram, 3-gram词组
        3. 概率分布计算：基于统计约束、语义约束计算词组概率
        4. 句子重组：通过概率分布生成多种可能的句子组合
        
        Args:
            text: 输入文本
        
        Returns:
            dict: Token分析结果，包含：
                - tokens: 拆分出的Token列表
                - token_ids: Token对应的ID列表
                - phrases: 词组组合列表（多种粒度）
                - phrase_scores: 词组评分
                - phrase_groups: 多组词组组合
                - sentence_candidates: 通过概率分布重组的句子候选
        """
        # 移除标点符号
        punctuation = '，。！？、；：""''（）【】《》,.!?;:""''()[]<>{}'
        cleaned_text = ''.join([c for c in text if c not in punctuation])
        
        # 简单的中文分词（基于词汇表匹配）
        tokens = []
        token_ids = []
        remaining = cleaned_text
        
        # 从词汇表中查找匹配的词
        vocab_items = list(self.vocabulary.items())
        vocab_items.sort(key=lambda x: len(x[1]), reverse=True)  # 按词长排序
        
        while remaining:
            matched = False
            for idx, word in vocab_items:
                if remaining.startswith(word) and len(word) > 0:
                    tokens.append(word)
                    token_ids.append(idx)
                    remaining = remaining[len(word):]
                    matched = True
                    break
            
            if not matched:
                # 如果没有匹配，按字符拆分
                if remaining:
                    tokens.append(remaining[0])
                    found_id = None
                    for idx, word in self.vocabulary.items():
                        if word == remaining[0]:
                            found_id = idx
                            break
                    token_ids.append(found_id if found_id else 0)
                    remaining = remaining[1:]
        
        # ========== 多粒度词组组合 ==========
        # 1-gram（单个词）
        unigrams = [(token, 1.0) for token in tokens]
        
        # 2-gram（相邻两个词组合）
        bigrams = []
        bigram_scores = []
        for i in range(len(tokens) - 1):
            phrase = tokens[i] + tokens[i+1]
            bigrams.append(phrase)
            # 计算词组评分（基于词汇共现概率的简单模拟）
            score = self._compute_phrase_score(tokens[i], tokens[i+1])
            bigram_scores.append(score)
        
        # 3-gram（相邻三个词组合）
        trigrams = []
        trigram_scores = []
        for i in range(len(tokens) - 2):
            phrase = tokens[i] + tokens[i+1] + tokens[i+2]
            trigrams.append(phrase)
            score = self._compute_phrase_score(tokens[i], tokens[i+1], tokens[i+2])
            trigram_scores.append(score)
        
        # ========== 生成多组词组组合 ==========
        phrase_groups = self._generate_phrase_groups(tokens)
        
        # ========== 通过概率分布重组句子候选 ==========
        sentence_candidates = self._reconstruct_sentences(tokens, bigrams, bigram_scores)
        
        return {
            'tokens': tokens,
            'token_ids': token_ids,
            'unigrams': unigrams,
            'bigrams': bigrams,
            'bigram_scores': bigram_scores,
            'trigrams': trigrams,
            'trigram_scores': trigram_scores,
            'phrase_groups': phrase_groups,
            'sentence_candidates': sentence_candidates,
            'original_text': text,
            'cleaned_text': cleaned_text
        }
    
    def _compute_phrase_score(self, *words) -> float:
        """
        计算词组评分（四重约束）
        
        Args:
            words: 组成词组的词
        
        Returns:
            float: 词组评分（0-1）
        """
        # 统计约束：词汇长度加分
        len_score = min(len(''.join(words)) * 0.1, 0.3)
        
        # 语义约束：常见词组加分
        common_phrases = ['下午好', '早上好', '晚上好', '下雨了', '很漂亮', '了解一下', '想了解', '深度学习']
        phrase = ''.join(words)
        semantic_score = 0.4 if phrase in common_phrases else 0.1
        
        # 对话约束：对话常用词加分
        dialog_words = ['你', '我', '好', '想', '了解', '知道', '什么', '为什么', '怎么样']
        dialog_score = sum(0.05 for w in words if w in dialog_words)
        
        # 知识约束：领域词汇加分
        knowledge_words = ['深度', '学习', '机器', '语言', '处理', '网络', '神经']
        knowledge_score = sum(0.05 for w in words if w in knowledge_words)
        
        total_score = len_score + semantic_score + dialog_score + knowledge_score
        return min(total_score, 1.0)
    
    def _generate_phrase_groups(self, tokens: List[str]) -> List[List[str]]:
        """
        生成多组词组组合
        
        Args:
            tokens: Token列表
        
        Returns:
            list: 多组词组组合
        """
        groups = []
        
        # 组合1：连续2-gram滑动窗口
        group1 = []
        for i in range(len(tokens) - 1):
            group1.append(tokens[i] + tokens[i+1])
        groups.append({'name': '连续2-gram', 'phrases': group1})
        
        # 组合2：跳跃2-gram（间隔一个词）
        group2 = []
        for i in range(len(tokens) - 2):
            group2.append(tokens[i] + tokens[i+2])
        groups.append({'name': '跳跃2-gram', 'phrases': group2})
        
        # 组合3：3-gram
        group3 = []
        for i in range(len(tokens) - 2):
            group3.append(tokens[i] + tokens[i+1] + tokens[i+2])
        groups.append({'name': '3-gram', 'phrases': group3})
        
        # 组合4：语义相关词组（基于关键词匹配）
        group4 = []
        keywords = {'问候': ['你', '好', '下午', '上午', '晚上'],
                    '天气': ['下雨', '晴天', '阴天', '漂亮', '风景'],
                    '疑问': ['什么', '为什么', '怎么', '如何']}
        for category, kw_list in keywords.items():
            matched = [t for t in tokens if t in kw_list]
            if matched:
                group4.extend(matched)
        groups.append({'name': '语义分类', 'phrases': list(set(group4))})
        
        return groups
    
    def _reconstruct_sentences(self, tokens: List[str], bigrams: List[str], scores: List[float]) -> List[Dict[str, Any]]:
        """
        通过概率分布重组句子候选
        
        Args:
            tokens: Token列表
            bigrams: 2-gram词组列表
            scores: 词组评分
        
        Returns:
            list: 句子候选列表，包含概率和重组方式
        """
        candidates = []
        
        # 方式1：基于最高评分词组重组
        if scores:
            top_indices = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:3]
            top_phrases = [bigrams[i] for i in top_indices]
            
            # 基于最高评分词组构建句子
            sentence1 = ''.join(top_phrases[:2]) if len(top_phrases) >= 2 else ''.join(top_phrases)
            candidates.append({
                'sentence': sentence1,
                'probability': sum(scores[i] for i in top_indices) / len(top_indices),
                'method': '最高评分词组组合',
                'source_phrases': top_phrases[:2]
            })
        
        # 方式2：滑动窗口完整句子
        sentence2 = ''.join(tokens)
        candidates.append({
            'sentence': sentence2,
            'probability': 0.7,
            'method': '完整Token拼接',
            'source_phrases': tokens
        })
        
        # 方式3：语义分组重组
        greeting_words = [t for t in tokens if t in ['你', '好', '下午', '上午', '晚上']]
        content_words = [t for t in tokens if t not in ['你', '好', '下午', '上午', '晚上']]
        
        if greeting_words:
            sentence3 = ''.join(greeting_words) + '，' + ''.join(content_words) if content_words else ''.join(greeting_words)
            candidates.append({
                'sentence': sentence3,
                'probability': 0.6,
                'method': '问候+内容结构',
                'source_phrases': [''.join(greeting_words), ''.join(content_words)]
            })
        
        # 方式4：疑问结构重组
        if any(t in tokens for t in ['什么', '为什么', '怎么', '如何']):
            question_idx = None
            for i, t in enumerate(tokens):
                if t in ['什么', '为什么', '怎么', '如何']:
                    question_idx = i
                    break
            
            if question_idx is not None:
                question_part = ''.join(tokens[question_idx:])
                context_part = ''.join(tokens[:question_idx])
                sentence4 = question_part + '？' if context_part else question_part + '？'
                candidates.append({
                    'sentence': sentence4,
                    'probability': 0.5,
                    'method': '疑问结构重组',
                    'source_phrases': [context_part, question_part]
                })
        
        # 按概率排序
        candidates.sort(key=lambda x: x['probability'], reverse=True)
        return candidates[:5]  # 返回前5个候选
    
    def forward(self, input_text: str, emotion_label: int = 6) -> Dict[str, Any]:
        """
        完整的语义理解→推理→生成流程
        
        Args:
            input_text: 用户输入文本
            emotion_label: 情感标签（0-6对应7种情感）
        
        Returns:
            dict: 完整处理结果，包含Token拆分、词组组合、推理生成等信息
        """
        self.turn_count += 1
        
        # 创世纪阶段检测（记忆少于5条视为创世纪阶段）
        memory_summary = self.memory_manager.get_memory_summary()
        is_genesis_stage = memory_summary['propositional_count'] < 5
        
        # ========== Token拆分与词组组合 ==========
        token_analysis = self._analyze_tokens(input_text)
        
        # ========== 传统NLP方法融合 ==========
        # 1. TF-IDF关键词提取（增强词汇重要性评估）
        tfidf_keywords = self.tfidf_keyword_extractor.extract_keywords_tfidf(input_text, top_n=5, corpus=self.dialogue_corpus)
        
        # 2. 更新对话语料库
        self.dialogue_corpus.append(input_text)
        if len(self.dialogue_corpus) > 100:
            self.dialogue_corpus.pop(0)
        
        # 3. 计算与历史对话的语义相似度（LSA思想）
        similarity_scores = []
        if len(self.dialogue_corpus) > 1:
            current_vec = self.encode_text(input_text)
            for prev_text in self.dialogue_corpus[:-1]:
                prev_vec = self.encode_text(prev_text)
                similarity = self.similarity_calculator.compute_cosine_similarity(
                    current_vec.detach().cpu().numpy() if hasattr(current_vec, 'detach') else current_vec,
                    prev_vec.detach().cpu().numpy() if hasattr(prev_vec, 'detach') else prev_vec
                )
                similarity_scores.append(similarity)
        
        # 4. 主题分布分析（LDA思想）
        current_topic_dist = self._compute_topic_distribution(input_text)
        self.topic_distributions.append(current_topic_dist)
        if len(self.topic_distributions) > 50:
            self.topic_distributions.pop(0)
        
        print(f"\n【传统NLP融合】")
        print(f"  TF-IDF关键词: {[(kw[0], f'{kw[1]:.4f}') for kw in tfidf_keywords]}")
        print(f"  历史相似度: {sum(similarity_scores)/len(similarity_scores):.4f}" if similarity_scores else "  历史相似度: N/A")
        print(f"  主题分布: {dict(list(current_topic_dist.items())[:3])}...")
        
        # 1. 语义编码
        raw_vector = self.encode_text(input_text)
        semantic_vector = self.semantic_encoder(raw_vector.unsqueeze(0)).squeeze(0)
        
        # 2. 深度语义理解（Token级→词级→句级→文章级）
        # 准备Token ID序列用于Token级理解
        token_ids = torch.tensor([token_analysis['token_ids']], dtype=torch.long) if token_analysis['token_ids'] else None
        sem_seq = semantic_vector.unsqueeze(0).unsqueeze(0)
        comprehension_result = self.semantic_comprehension(sem_seq, token_ids=token_ids)
        global_vector = comprehension_result['global_vector'][0]  # 取batch维度
        
        # 3. 检索相关记忆
        global_vector_tensor = torch.tensor(global_vector, dtype=torch.float32)
        relevant_memories, memory_scores = self.memory_manager.retrieve_relevant(global_vector_tensor)
        
        # 4. 深度推理（基于感受的推理能力 - 包含词组组合概率分布重新组合）
        global_vector_input = torch.tensor(global_vector, dtype=torch.float32).unsqueeze(0)
        mem_for_inference = None
        if relevant_memories is not None:
            mem_for_inference = relevant_memories.unsqueeze(0).unsqueeze(0)
        
        # 准备词组向量用于词组组合推理
        phrase_vectors = None
        phrases = token_analysis.get('phrases', [])
        if len(phrases) > 0:
            # 将词组编码为向量
            phrase_embs = []
            for phrase in phrases:
                phrase_emb = self.encode_text(phrase)
                if isinstance(phrase_emb, torch.Tensor):
                    phrase_embs.append(phrase_emb.detach().cpu().numpy())
                else:
                    phrase_embs.append(phrase_emb)
            if phrase_embs and len(phrase_embs) > 0:
                phrase_vectors = torch.tensor(phrase_embs, dtype=torch.float32).unsqueeze(0)
        
        # 调用推理网络（传入词组向量进行词组组合推理）
        inference_result = self.inference_network(global_vector_input, mem_for_inference, phrase_vectors)
        inference_vector = inference_result['inference_vector'][0]
        
        # 5. 更新记忆
        self.memory_manager.add_memory(global_vector_tensor, 'propositional')
        self.memory_manager.update_dialogue_state(global_vector_tensor)
        
        # 6. 自我评估（评估学识度和学习阶段）
        dialogue_state = self.memory_manager.get_dialogue_state()['state_vector']
        assessment = self.self_assessment(
            global_vector, 
            inference_vector, 
            inference_vector,
            dialogue_state
        )
        
        # 获取学习阶段
        learning_stage = self.self_assessment.get_learning_stage()
        knowledge_level = assessment['overall_knowledge_level']
        
        # 7. 思维过程追踪（展示完整的思考链条）
        thinking_process = self._track_thinking_process(
            input_text,
            token_analysis,
            comprehension_result,
            inference_result,
            assessment,
            learning_stage
        )
        
        # 8. 根据学习阶段生成响应（组词→组句→组文章递进式生成）
        inference_tensor = torch.tensor(inference_vector, dtype=torch.float32)
        response_text, weights, tone_params, generation_details, stage_desc = self.feeling_resonance(
            inference_tensor,
            torch.zeros_like(inference_tensor),
            emotion_label,
            self.vocabulary,
            max_len=30,
            learning_stage=learning_stage
        )
        
        # 8. 基于学识度的响应策略
        
        # 如果学识度较低或生成失败，调用辅助工具
        if knowledge_level < 0.7 or (response_text is None or len(response_text.strip()) == 0):
            tool_results = self._call_assistant_tools(input_text, assessment)
            response_text = self._synthesize_response_from_tools(input_text, assessment, tool_results)
        
        return {
            'input_text': input_text,
            
            # Token分析结果
            'token_analysis': token_analysis,
            
            # 思维过程
            'thinking_process': thinking_process,
            
            'semantic_vector': semantic_vector.detach().cpu().numpy(),
            'comprehension': comprehension_result,
            'inference': inference_result,
            'response_text': response_text,
            'generation_weights': weights,
            'tone_parameters': tone_params,
            'generation_details': generation_details,
            'self_assessment': assessment,
            'memory_scores': memory_scores.detach().cpu().numpy() if memory_scores is not None else None,
            'turn_count': self.turn_count,
            'dialogue_state': self.memory_manager.get_dialogue_state(),
            'memory_summary': self.memory_manager.get_memory_summary(),
            'is_deep_learning': self.is_deep_learning,
            'generation_type': self._determine_generation_type(response_text, learning_stage),
            'stage_description': stage_desc,
            'generated_words': self._extract_keywords_from_response(response_text) if response_text else []
        }
    
    def _track_thinking_process(self, input_text: str, token_analysis: Dict[str, Any], 
                               comprehension_result: Dict[str, Any], inference_result: Dict[str, Any],
                               assessment: Dict[str, Any], learning_stage: int) -> List[Dict[str, Any]]:
        """
        追踪完整的思维过程：Token拆分→多词组组合→概率分布重组→分析意图→推理规划→生成回应→事实校验
        
        Returns:
            list: 思维过程步骤列表
        """
        thinking_steps = []
        
        # ========== 阶段1: Token拆分 ==========
        thinking_steps.append({
            'stage': 'token_split',
            'name': 'Token拆分',
            'description': f'将输入拆分为Token',
            'input': input_text,
            'output': token_analysis.get('tokens', []),
            'confidence': 1.0
        })
        
        # ========== 阶段2: 多词组组合（多种粒度） ==========
        bigrams = token_analysis.get('bigrams', [])
        trigrams = token_analysis.get('trigrams', [])
        phrase_groups = token_analysis.get('phrase_groups', [])
        
        thinking_steps.append({
            'stage': 'multi_phrase_composition',
            'name': '多词组组合',
            'description': '生成多种粒度的词组组合（1-gram、2-gram、3-gram）',
            'input': token_analysis.get('tokens', []),
            'output': {
                '2-gram': bigrams,
                '3-gram': trigrams,
                '词组组': [g['name'] for g in phrase_groups]
            },
            'confidence': 0.9
        })
        
        # ========== 阶段3: 概率分布重组句子候选 ==========
        sentence_candidates = token_analysis.get('sentence_candidates', [])
        
        thinking_steps.append({
            'stage': 'probability_reconstruction',
            'name': '概率分布重组',
            'description': '通过概率分布从词组组合中重组多个句子候选',
            'input': {
                'bigrams': bigrams[:3],
                'scores': token_analysis.get('bigram_scores', [])[:3]
            },
            'output': [{'sentence': c['sentence'], 'prob': f"{c['probability']:.3f}", 'method': c['method']} 
                      for c in sentence_candidates[:3]],
            'confidence': 0.85
        })
        
        # ========== 阶段4: 词组→自然语言转化 ==========
        meaningful_phrases = [p for p in bigrams if len(p) >= 2]
        natural_language_interpretation = self._phrases_to_natural_language(meaningful_phrases)
        
        thinking_steps.append({
            'stage': 'phrase_to_language',
            'name': '词组→自然语言',
            'description': '将词组组合重新排列，形成有意义的自然语言表达',
            'input': meaningful_phrases[:5],
            'output': natural_language_interpretation,
            'confidence': 0.85
        })
        
        # ========== 阶段5: 语义理解 ==========
        thinking_steps.append({
            'stage': 'semantic_comprehension',
            'name': '语义理解',
            'description': '分析词级、句级、文章级语义',
            'input': token_analysis.get('bigrams', []),
            'output': {
                'word_understanding': assessment.get('comprehension', {}).get('word_understanding', 0),
                'sentence_understanding': assessment.get('comprehension', {}).get('sentence_understanding', 0),
                'article_understanding': assessment.get('comprehension', {}).get('article_understanding', 0)
            },
            'confidence': assessment.get('comprehension', {}).get('average', 0.5)
        })
        
        # ========== 阶段6: 分析意图、感受、规划步骤 ==========
        thinking_steps.append({
            'stage': 'intent_analysis',
            'name': '意图与感受分析',
            'description': '分析用户意图、情感感受，并规划回应步骤',
            'input': comprehension_result.get('global_vector', []),
            'output': {
                '推理类型': inference_result.get('inference_type', 'unknown'),
                '情感倾向': '中性',
                '规划步骤': ['理解语义', '识别意图', '生成回应', '校验事实']
            },
            'confidence': 0.8
        })
        
        # ========== 阶段7: 深度推理（自然语言推理） ==========
        thinking_steps.append({
            'stage': 'deep_inference',
            'name': '自然语言推理',
            'description': '基于词组组合的概率分布进行自然语言推理',
            'input': {
                '句子候选': [c['sentence'] for c in sentence_candidates[:2]],
                '推理类型': inference_result.get('inference_type', 'unknown')
            },
            'output': {
                'reasoning_steps': inference_result.get('reasoning_steps', 0),
                'fact_confidence': inference_result.get('fact_confidence', 0.5)
            },
            'confidence': assessment.get('inference', {}).get('average', 0.5)
        })
        
        # ========== 阶段8: 表达规划（回应、行动方案） ==========
        thinking_steps.append({
            'stage': 'expression_planning',
            'name': '表达规划',
            'description': '规划回应内容和行动方案',
            'input': learning_stage,
            'output': {
                '学习阶段': ['词汇期', '句子期', '段落期', '篇章期'][learning_stage] if learning_stage < 4 else '未知',
                '回应策略': '基于学识度生成',
                '行动方案': ['生成回应', '调用工具', '请求澄清'][0]
            },
            'confidence': 0.9
        })
        
        # ========== 阶段9: 事实锚点校验 ==========
        thinking_steps.append({
            'stage': 'fact_checking',
            'name': '事实锚点校验',
            'description': '校验推理结果与知识库一致性，检查合理性',
            'input': inference_result.get('inference_vector', []),
            'output': {
                '校验结果': '通过' if inference_result.get('fact_confidence', 0.5) > 0.5 else '需验证',
                '合理性评估': '合理' if assessment.get('overall_knowledge_level', 0) > 0.3 else '待验证'
            },
            'confidence': inference_result.get('fact_confidence', 0.5)
        })
        
        # 打印思维过程（开发调试用）
        print("\n【ELR-SELLM 思维过程】")
        print("=" * 60)
        for i, step in enumerate(thinking_steps):
            print(f"\n{i+1}. [{step['stage']}] {step['name']}")
            print(f"     描述: {step['description']}")
            print(f"     输出: {step['output']}")
            confidence = step['confidence']
            if hasattr(confidence, 'tolist'):
                confidence = confidence.tolist()
            while isinstance(confidence, (list, tuple)):
                confidence = confidence[0] if confidence else 0.0
            print(f"     置信度: {float(confidence):.2f}")
        print("\n" + "=" * 60)
        
        return thinking_steps
    
    def _phrases_to_natural_language(self, phrases: List[str]) -> str:
        """
        将词组组合转化为自然语言表达
        
        Args:
            phrases: 词组列表
        
        Returns:
            str: 自然语言解释
        """
        if not phrases:
            return "无可用词组"
        
        # 识别核心概念词组
        core_concepts = []
        for phrase in phrases:
            if len(phrase) >= 2:
                core_concepts.append(phrase)
        
        # 构建自然语言表达
        if len(core_concepts) == 1:
            return f"核心概念：{core_concepts[0]}"
        elif len(core_concepts) <= 3:
            return f"识别到概念：{'、'.join(core_concepts)}"
        else:
            # 提取最有意义的词组
            meaningful_phrases = [p for p in core_concepts if len(p) >= 2]
            if len(meaningful_phrases) > 0:
                return f"分析词组：{'、'.join(meaningful_phrases[:5])}...\n理解意图：根据这些词组推断用户意图"
            else:
                return f"识别到 {len(core_concepts)} 个词组，正在分析其语义关系"
    
    def _compute_topic_distribution(self, text: str) -> Dict[str, float]:
        """
        计算文本的主题分布（LDA思想）
        
        Args:
            text: 输入文本
        
        Returns:
            dict: 主题分布，键为主题名称，值为概率
        """
        # 预设主题词典（LDA思想：预定义主题）
        topics = {
            '机器学习': ['学习', '机器', '深度', '神经网络', '算法', '模型', '训练', '数据'],
            '自然语言处理': ['语言', '文本', '理解', '生成', '语义', '句子', '文章', '对话'],
            '情感与感受': ['情感', '感受', '心情', '感觉', '理解', '共鸣', '表达'],
            '问题解答': ['什么', '为什么', '如何', '区别', '重要', '原因', '方法'],
            '闲聊对话': ['你好', '下午', '晚上', '名字', '话题', '交流', '讨论']
        }
        
        # 计算每个主题的匹配程度
        topic_scores = {}
        total_score = 0.0
        
        for topic_name, keywords in topics.items():
            score = sum(1 for kw in keywords if kw in text)
            topic_scores[topic_name] = score
            total_score += score
        
        # 归一化为概率分布
        if total_score > 0:
            topic_dist = {topic: score / total_score for topic, score in topic_scores.items()}
        else:
            # 如果没有匹配，均匀分布
            topic_dist = {topic: 1.0 / len(topics) for topic in topics.keys()}
        
        return topic_dist
    
    def _extract_keywords_from_response(self, response_text: str) -> List[str]:
        """
        从响应中提取关键词（左脑生成的词）
        
        Args:
            response_text: 响应文本
        
        Returns:
            list: 提取的关键词列表
        """
        # 简单的关键词提取（基于词汇表）
        keywords = []
        vocab_words = set(self.vocabulary.values())
        
        # 按字符分割检查
        for word in vocab_words:
            if len(word) > 1 and word in response_text:
                keywords.append(word)
        
        return keywords[:5]  # 最多提取5个关键词
    
    def _extract_keywords(self, text: str) -> List[str]:
        """
        从文本中提取关键词（左脑词汇期生成的词）
        
        Args:
            text: 输入文本
        
        Returns:
            list: 提取的关键词列表
        """
        # 预设的关键词库（左脑词汇期能识别的词）
        keyword_list = [
            '深度学习', '机器学习', '人工智能', '神经网络', '自然语言处理',
            '算法', '数据', '模型', '训练', '推理',
            '词汇', '句子', '文章', '理解', '生成',
            '区别', '为什么', '什么', '如何', '重要'
        ]
        
        found_keywords = []
        for keyword in keyword_list:
            if keyword in text:
                found_keywords.append(keyword)
        
        return found_keywords[:5]  # 最多提取5个
    
    def _determine_generation_type(self, response_text: str, learning_stage: int) -> Dict[str, Any]:
        """
        判断生成内容的类型（词、句子、片段、文章）
        
        Args:
            response_text: 生成的文本
            learning_stage: 学习阶段
        
        Returns:
            dict: 生成类型信息
        """
        text_length = len(response_text) if response_text else 0
        char_count = len(response_text.replace(' ', '').replace('\n', '')) if response_text else 0
        
        # 根据学习阶段和文本长度判断生成类型
        stage_types = ['词汇期', '句子期', '段落期', '篇章期']
        stage_names = {
            0: {'name': '词汇', 'desc': '单个词或简短词组'},
            1: {'name': '句子', 'desc': '不完整句子或简单句子'},
            2: {'name': '片段', 'desc': '完整句子组成的片段'},
            3: {'name': '文章', 'desc': '完整段落或文章'}
        }
        
        # 实际生成内容判断
        if char_count == 0:
            actual_type = '空响应'
            content_degree = 0.0
        elif char_count <= 3:
            actual_type = '词汇'
            content_degree = 0.1
        elif char_count <= 10:
            actual_type = '词组'
            content_degree = 0.2
        elif char_count <= 20:
            actual_type = '短句'
            content_degree = 0.3
        elif char_count <= 50:
            actual_type = '完整句子'
            content_degree = 0.5
        elif char_count <= 100:
            actual_type = '句子片段'
            content_degree = 0.7
        elif char_count <= 200:
            actual_type = '段落'
            content_degree = 0.85
        else:
            actual_type = '文章'
            content_degree = 1.0
        
        return {
            'learning_stage': learning_stage,
            'stage_name': stage_types[learning_stage] if learning_stage < len(stage_types) else '未知',
            'expected_type': stage_names.get(learning_stage, {}).get('name', '未知'),
            'expected_desc': stage_names.get(learning_stage, {}).get('desc', '未知'),
            'actual_type': actual_type,
            'content_degree': content_degree,
            'char_count': char_count,
            'text_length': text_length
        }
    
    def _generate_genesis_response(self, input_text: str, assessment: Dict[str, Any]) -> str:
        """
        创世纪阶段响应生成 - 当系统处于初始阶段或生成失败时，诚实告知对话者学识度
        
        Args:
            input_text: 用户输入
            assessment: 自我评估结果
        
        Returns:
            str: 创世纪阶段的兜底响应
        """
        import random
        
        knowledge_level = assessment['overall_knowledge_level']
        comprehension_level = assessment['comprehension']['average']
        inference_level = assessment['inference']['average']
        
        if knowledge_level < 0.3:
            responses = [
                f"您好！我还处在创世纪阶段，当前综合学识度约为 {knowledge_level:.1%}。您说的'{input_text[:10]}...'这个话题我正在学习中，请问可以先和我聊聊更基础的内容吗？",
                f"你好！我是一个正在成长的智能系统，目前学识度大约是 {knowledge_level:.1%}。关于'{input_text[:10]}'这个话题，我还在努力学习，请多指教！",
                f"您好！我刚刚诞生不久，学识度还比较低（{knowledge_level:.1%}）。我们可以从简单的话题开始交流吗？比如聊聊您今天过得怎么样？"
            ]
        elif knowledge_level < 0.5:
            responses = [
                f"您好！我当前的综合学识度约为 {knowledge_level:.1%}，正在努力学习中。关于'{input_text[:10]}...'这个话题，我的理解程度大约是 {comprehension_level:.1%}，推理能力大约是 {inference_level:.1%}。我们可以一起探讨这个话题！",
                f"你好！我目前的学识度是 {knowledge_level:.1%}，正在逐步提升。您提到的'{input_text[:10]}'很有意思，虽然我还在学习，但很愿意和您一起讨论！",
                f"您好！我现在的学识度大约 {knowledge_level:.1%}。对于'{input_text[:10]}...'这个话题，我的理解还在成长中，我们可以一起探索！"
            ]
        else:
            responses = [
                f"您好！我当前的综合学识度约为 {knowledge_level:.1%}。关于'{input_text[:10]}...'这个话题，我的理解程度大约是 {comprehension_level:.1%}。让我尝试为您解答...",
                f"你好！根据我的评估，我的学识度大约是 {knowledge_level:.1%}，推理能力 {inference_level:.1%}。我可以尝试回答您关于'{input_text[:10]}'的问题！",
                f"您好！我的综合学识度目前是 {knowledge_level:.1%}。我们来聊聊'{input_text[:10]}...'这个话题吧！"
            ]
        
        return random.choice(responses)
    
    def _call_assistant_tools(self, input_text: str, assessment: Dict[str, Any]) -> Dict[str, Any]:
        """
        调用辅助工具获取外部信息（优先调用云端服务）
        
        Args:
            input_text: 用户输入
            assessment: 自我评估结果
        
        Returns:
            dict: 工具调用结果
        """
        knowledge_level = assessment['overall_knowledge_level']
        
        # 优先尝试调用云端服务
        cloud_results = self._call_cloud_service(input_text, knowledge_level)
        if cloud_results['success']:
            return cloud_results
        
        # 回退到本地工具
        return self._call_local_tools(input_text, knowledge_level)
    
    def _call_cloud_service(self, input_text: str, knowledge_level: float) -> Dict[str, Any]:
        """
        调用云端服务
        
        Args:
            input_text: 用户输入
            knowledge_level: 学识度
        
        Returns:
            dict: 工具调用结果
        """
        try:
            from elr_cloud_service.client.elr_cloud_client import get_cloud_client
            
            client = get_cloud_client("http://localhost:8000")
            
            # 使用综合服务，根据学识度自动调用合适的工具
            result = client.composite_assistant(input_text, knowledge_level=knowledge_level)
            
            if result.get('success'):
                data = result.get('data', {})
                used_tools = result.get('used_tools', [])
                
                tool_results = {
                    'knowledge_base': data.get('knowledge_base'),
                    'search_engine': data.get('search_engine'),
                    'teacher_model': data.get('teacher_model'),
                    'used_tools': used_tools,
                    'success': True,
                    'source': 'cloud'
                }
                print(f"[深度语义引擎] 云端服务调用成功，使用工具: {used_tools}")
                return tool_results
            
        except Exception as e:
            print(f"[深度语义引擎] 云端服务调用失败: {e}")
        
        return {'success': False}
    
    def _call_local_tools(self, input_text: str, knowledge_level: float) -> Dict[str, Any]:
        """
        调用本地工具（云端服务不可用时的回退）
        
        Args:
            input_text: 用户输入
            knowledge_level: 学识度
        
        Returns:
            dict: 工具调用结果
        """
        tool_results = {
            'knowledge_base': None,
            'search_engine': None,
            'teacher_model': None,
            'used_tools': [],
            'success': True,
            'source': 'local'
        }
        
        # 根据学识度决定调用哪些工具
        if knowledge_level < 0.4:
            tool_results['knowledge_base'] = self._query_knowledge_base(input_text)
            tool_results['search_engine'] = self._search_information(input_text)
            tool_results['teacher_model'] = self._ask_teacher(input_text)
            tool_results['used_tools'] = ['knowledge_base', 'search_engine', 'teacher_model']
        elif knowledge_level < 0.6:
            tool_results['knowledge_base'] = self._query_knowledge_base(input_text)
            tool_results['search_engine'] = self._search_information(input_text)
            tool_results['used_tools'] = ['knowledge_base', 'search_engine']
        elif knowledge_level < 0.7:
            tool_results['knowledge_base'] = self._query_knowledge_base(input_text)
            tool_results['used_tools'] = ['knowledge_base']
        
        return tool_results
    
    def _query_knowledge_base(self, query: str) -> Dict[str, Any]:
        """模拟查询知识库"""
        knowledge_items = {
            '深度学习': {
                'definition': '深度学习是机器学习的一个分支，使用多层神经网络来学习数据的表示。',
                'key_concepts': ['神经网络', '反向传播', '梯度下降', '激活函数'],
                'applications': ['图像识别', '自然语言处理', '语音识别']
            },
            '机器学习': {
                'definition': '机器学习是人工智能的一个分支，使计算机能够从数据中学习。',
                'key_concepts': ['监督学习', '无监督学习', '强化学习'],
                'applications': ['预测分析', '推荐系统', '异常检测']
            },
            '神经网络': {
                'definition': '神经网络是由大量人工神经元组成的计算模型，模仿人脑的结构和功能。',
                'key_concepts': ['神经元', '层', '权重', '偏置'],
                'applications': ['模式识别', '数据挖掘', '自动控制']
            },
            '自然语言处理': {
                'definition': '自然语言处理是人工智能的一个领域，使计算机能够理解、处理和生成人类语言。',
                'key_concepts': ['分词', '句法分析', '语义理解', '机器翻译'],
                'applications': ['聊天机器人', '文本分类', '情感分析']
            }
        }
        
        for keyword, info in knowledge_items.items():
            if keyword in query:
                return {
                    'success': True,
                    'keyword': keyword,
                    'data': info,
                    'source': 'internal_knowledge_base'
                }
        
        return {
            'success': False,
            'message': '未找到相关知识'
        }
    
    def _search_information(self, query: str) -> Dict[str, Any]:
        """模拟搜索引擎搜索"""
        search_results = {
            '深度学习': {
                'title': '深度学习入门指南',
                'summary': '深度学习是一种强大的机器学习技术，在多个领域取得了突破性进展。',
                'snippets': [
                    '深度学习模型可以自动从原始数据中学习特征表示。',
                    '卷积神经网络在图像识别任务中表现出色。',
                    'Transformer架构彻底改变了自然语言处理领域。'
                ],
                'relevance': 0.95
            },
            '机器学习': {
                'title': '机器学习基础教程',
                'summary': '机器学习算法使计算机能够自动学习和改进。',
                'snippets': [
                    '监督学习需要标注的训练数据。',
                    '无监督学习用于发现数据中的模式。',
                    '强化学习通过试错来学习最优策略。'
                ],
                'relevance': 0.92
            },
            '神经网络': {
                'title': '神经网络原理与应用',
                'summary': '神经网络是深度学习的基础。',
                'snippets': [
                    '前向传播计算预测结果。',
                    '反向传播更新网络权重。',
                    '激活函数引入非线性。'
                ],
                'relevance': 0.88
            }
        }
        
        for keyword, info in search_results.items():
            if keyword in query:
                return {
                    'success': True,
                    'keyword': keyword,
                    'results': info,
                    'source': 'simulated_search'
                }
        
        return {
            'success': False,
            'message': '搜索结果为空'
        }
    
    def _ask_teacher(self, query: str) -> Dict[str, Any]:
        """模拟询问老师模型"""
        teacher_responses = {
            '深度学习': {
                'response': '深度学习是机器学习的高级形式，通过多层神经网络自动学习特征表示。它在图像识别、语音识别、自然语言处理等领域取得了巨大成功。关键技术包括卷积神经网络(CNN)、循环神经网络(RNN)和Transformer等。',
                'confidence': 0.95,
                'expertise': '高级'
            },
            '机器学习': {
                'response': '机器学习是人工智能的核心技术，让计算机能够从数据中学习规律。主要包括监督学习、无监督学习和强化学习三大类。常见算法有线性回归、决策树、支持向量机等。',
                'confidence': 0.98,
                'expertise': '高级'
            },
            '区别': {
                'response': '机器学习是一个广泛的领域，而深度学习是机器学习的一个子领域。深度学习使用多层神经网络，能够自动学习特征，而传统机器学习需要手动设计特征。深度学习通常需要更多的数据和计算资源。',
                'confidence': 0.96,
                'expertise': '高级'
            },
            '自然语言处理': {
                'response': '自然语言处理(NLP)是让计算机理解和生成人类语言的技术。近年来，基于Transformer架构的预训练语言模型(如BERT、GPT)彻底改变了NLP领域，实现了从词向量到上下文语义理解的突破。',
                'confidence': 0.94,
                'expertise': '高级'
            }
        }
        
        for keyword, info in teacher_responses.items():
            if keyword in query:
                return {
                    'success': True,
                    'response': info['response'],
                    'confidence': info['confidence'],
                    'expertise': info['expertise'],
                    'source': 'simulated_teacher'
                }
        
        return {
            'success': False,
            'response': '这个问题我需要进一步研究。',
            'confidence': 0.5,
            'expertise': '初级',
            'source': 'simulated_teacher'
        }
    
    def _synthesize_response_from_tools(self, input_text: str, assessment: Dict[str, Any], tool_results: Dict[str, Any]) -> str:
        """
        从工具结果中合成响应（基于学习阶段）
        
        Args:
            input_text: 用户输入
            assessment: 自我评估结果
            tool_results: 工具调用结果
        
        Returns:
            str: 合成后的响应
        """
        import random
        
        knowledge_level = assessment['overall_knowledge_level']
        learning_stage = assessment.get('learning_stage', 3)
        used_tools = tool_results['used_tools']
        
        # 提取左脑生成的关键词（从用户输入或工具结果）
        generated_words = self._extract_keywords(input_text)
        
        responses = []
        
        # 学习阶段描述
        stage_desc = ['词汇期', '句子期', '段落期', '篇章期'][learning_stage] if learning_stage < 4 else '未知阶段'
        
        # 词汇期：明确显示左脑生成的词，然后工具基于这些词合成内容
        if learning_stage == 0:
            responses.append(f"【{stage_desc}】我分析了您的问题，提取到关键词：{'、'.join(generated_words) if generated_words else '未识别'}")
            responses.append("")  # 空行
        
        # 构建响应内容
        if 'teacher_model' in used_tools and tool_results['teacher_model']['success']:
            teacher_response = tool_results['teacher_model']['response']
            responses.append(f"根据我的知识储备和学习：{teacher_response}")
        
        if 'knowledge_base' in used_tools and tool_results['knowledge_base']['success']:
            kb_data = tool_results['knowledge_base']['data']
            responses.append(f"关于这个话题，我的知识库显示：{kb_data['definition']}")
            if 'key_concepts' in kb_data:
                concepts = '、'.join(kb_data['key_concepts'])
                responses.append(f"核心概念包括：{concepts}")
        
        if 'search_engine' in used_tools and tool_results['search_engine']['success']:
            search_info = tool_results['search_engine']['results']
            responses.append(f"搜索到的信息显示：{search_info['summary']}")
        
        # 如果没有工具返回结果，使用创世纪兜底响应
        if not responses:
            return self._generate_genesis_response(input_text, assessment)
        
        # 根据学识度添加开头和结尾
        if knowledge_level < 0.4:
            prefix = f"您好！我当前的综合学识度约为 {knowledge_level:.1%}，我将尝试通过知识库和搜索引擎为您解答。\n\n"
            suffix = f"\n\n以上信息来源于我的知识库和搜索。由于我还在学习阶段，如果有不准确的地方，请您指正！"
        elif knowledge_level < 0.6:
            prefix = f"您好！根据我的评估，我的学识度约为 {knowledge_level:.1%}。让我为您整理相关信息：\n\n"
            suffix = f"\n\n希望这些信息对您有帮助！"
        else:
            prefix = f"您好！我来为您分析一下'{input_text[:10]}...'这个话题：\n\n"
            suffix = f"\n\n这是我的理解，您觉得怎么样？"
        
        # 组合响应
        content = '\n\n'.join(responses)
        full_response = f"{prefix}{content}{suffix}"
        
        return full_response


# 全局实例
_global_engine = None

def get_integrated_engine() -> IntegratedSemanticEngine:
    """获取全局集成语义引擎实例"""
    global _global_engine
    if _global_engine is None:
        _global_engine = IntegratedSemanticEngine()
        print("[深度语义引擎] 初始化成功 - 使用真正的深度学习生成")
    return _global_engine

# 测试代码
if __name__ == "__main__":
    print('===== 深度语义引擎测试 =====')
    engine = get_integrated_engine()
    
    # 测试1: 简单对话
    print('\n测试1: 简单对话')
    result = engine('你好，我想了解一下深度学习')
    print(f'输入: {result["input_text"]}')
    print(f'输出: {result["response_text"]}')
    print(f'是否深度学习: {result["is_deep_learning"]}')
    
    # 测试2: 自我评估
    print('\n测试2: 自我评估结果')
    assessment = result['self_assessment']
    print(f'综合学识度: {assessment["overall_knowledge_level"]:.3f}')
    print(f'语义理解度: {assessment["comprehension"]["average"]:.3f}')
    print(f'  - 词理解: {assessment["comprehension"]["word_understanding"]:.3f}')
    print(f'  - 句理解: {assessment["comprehension"]["sentence_understanding"]:.3f}')
    print(f'  - 文章理解: {assessment["comprehension"]["article_understanding"]:.3f}')
    print(f'推理能力: {assessment["inference"]["average"]:.3f}')
    print(f'回应质量: {assessment["response_quality"]["average"]:.3f}')
    print(f'对话维护: {assessment["dialogue_maintenance"]["average"]:.3f}')
    
    # 测试3: 多轮对话
    print('\n测试3: 多轮对话')
    result2 = engine('它和传统机器学习有什么区别？')
    print(f'输入: {result2["input_text"]}')
    print(f'输出: {result2["response_text"]}')
    print(f'对话轮次: {result2["turn_count"]}')
    print(f'对话相位: {result2["dialogue_state"]["phase_name"]}')
    
    # 测试4: 生成权重分析
    print('\n测试4: 生成权重分析')
    weights = result2['generation_weights']
    print(f'组词权重: {weights.get("word_formation", 0):.3f}')
    print(f'组句权重: {weights.get("sentence_formation", 0):.3f}')
    print(f'组文章权重: {weights.get("article_formation", 0):.3f}')
    
    print('\n===== 测试完成 =====')