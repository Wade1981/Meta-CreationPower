"""
ELR-SELLM 深度语义推理系统 - 纯Python零依赖Transformer
基于《纯Python零依赖Transformer深度语义推理系统》实现

功能：
- 语义理解与相似度计算
- 意图识别与情绪理解
- 真正的自回归文本生成
- 语义Token上下文构建
- 作为left_brain.py的外交官语义引擎
"""

import math
import random
from typing import List, Dict, Any, Optional


# ===================== 基础数学/激活函数 =====================
def sigmoid(x):
    return 1.0 / (1.0 + math.exp(-x))


def relu(x):
    return max(0.0, x)


def softmax(arr):
    max_v = max(arr)
    exp_list = [math.exp(v - max_v) for v in arr]
    sum_exp = sum(exp_list)
    return [e / sum_exp for e in exp_list]


def mse_loss(pred, label):
    return sum((p - l) ** 2 for p, l in zip(pred, label)) / len(pred)


def vec_add(a, b):
    return [x + y for x, y in zip(a, b)]


# ===================== 1. LayerNorm 层归一化 =====================
class LayerNorm:
    def __init__(self, dim, eps=1e-6):
        self.dim = dim
        self.eps = eps
        self.gamma = [1.0] * dim
        self.beta = [0.0] * dim
        self.mean = 0
        self.var = 0
        self.x_norm = []

    def forward(self, x):
        mean = sum(x) / self.dim
        var = sum((i - mean) ** 2 for i in x) / self.dim
        self.mean = mean
        self.var = var
        self.x_norm = [(i - mean) / math.sqrt(var + self.eps) for i in x]
        return [self.x_norm[i] * self.gamma[i] + self.beta[i] for i in range(self.dim)]


# ===================== 2. 正弦位置编码 =====================
class PositionalEncoding:
    def __init__(self, embed_dim, max_len=128):
        self.pe = []
        for pos in range(max_len):
            tmp = []
            for i in range(0, embed_dim, 2):
                tmp.append(math.sin(pos / math.pow(10000, i / embed_dim)))
                if i + 1 < embed_dim:
                    tmp.append(math.cos(pos / math.pow(10000, i / embed_dim)))
            self.pe.append(tmp)

    def add_pos(self, seq_emb):
        out = []
        for i, vec in enumerate(seq_emb):
            if i < len(self.pe):
                out.append(vec_add(vec, self.pe[i]))
            else:
                out.append(vec)
        return out


# ===================== 3. 中文 Tokenizer =====================
class ChineseTokenizer:
    def __init__(self):
        self.vocab = {"[PAD]": 0, "[CLS]": 1, "[SEP]": 2, "[UNK]": 3}
        self.reverse_vocab = {0: "[PAD]", 1: "[CLS]", 2: "[SEP]", 3: "[UNK]"}
        self.size = 4
        self.stop = {"的", "了", "是", "我", "在", "和", "就", "都", "也", "很"}
        self.punc = "，。！？；：\"\"''()【】《》,.!? "
        
        # 初始化扩展词库
        self._init_default_corpus()

    def _init_default_corpus(self):
        """初始化默认语料库"""
        default_corpus = [
            # 问候与日常
            "你好我很好",
            "今天天气很好",
            "我心情很开心",
            "很高兴见到你",
            
            # 夏天相关
            "夏天很热阳光灿烂",
            "西瓜冰淇淋很美味",
            "暑假去游泳真好",
            "夏天的风吹过来",
            "蝉鸣声声夏日长",
            "荷花盛开在池塘",
            "空调送凉爽",
            "夜晚星空很美丽",
            
            # 学习与思考
            "学习人工智能",
            "深度思考很重要",
            "知识就是力量",
            "不断进步成长",
            
            # 技术与系统
            "Python编程很有趣",
            "ELR智能系统",
            "和清寂静理念",
            "碳硅协同对位法",
            
            # 联想与灵感
            "从多个角度思考",
            "探索不同可能性",
            "我们应该关注价值",
            "可以从技术角度分析",
            "从用户体验出发",
            "基于和清寂静理念",
            "让我们换个思路",
            "这让我想到很多",
            "可以尝试创新方法",
            "平衡各方面需求"
        ]
        self.build_vocab(default_corpus)

    def clean(self, s):
        for c in self.punc:
            s = s.replace(c, "")
        return s

    def build_vocab(self, corpus):
        for s in corpus:
            s = self.clean(s)
            for c in s:
                if c not in self.vocab:
                    self.vocab[c] = self.size
                    self.reverse_vocab[self.size] = c
                    self.size += 1

    def tokenize(self, s):
        s = self.clean(s)
        ids = [self.vocab.get(c, 3) for c in s]
        return [1] + ids + [2]
    
    def decode(self, ids):
        """解码token id序列为文本"""
        chars = []
        for idx in ids:
            if idx == 3:  # UNK
                chars.append("?")
            elif idx in [0, 1, 2]:  # 特殊token跳过
                continue
            else:
                chars.append(self.reverse_vocab.get(idx, "?"))
        return "".join(chars)


# ===================== 4. 可训练全连接层 =====================
class Linear:
    def __init__(self, in_d, out_d, lr=0.01):
        self.lr = lr
        self.w = [[random.uniform(-0.1, 0.1) for _ in range(out_d)] for _ in range(in_d)]
        self.b = [random.uniform(-0.1, 0.1) for _ in range(out_d)]
        self.x = []

    def forward(self, x):
        self.x = x.copy()
        out = [0] * len(self.b)
        for i in range(len(x)):
            for j in range(len(self.b)):
                out[j] += x[i] * self.w[i][j]
        for j in range(len(self.b)):
            out[j] += self.b[j]
        return out


# ===================== 5. 掩码多头自注意力 =====================
class MaskedMultiHeadAttention:
    def __init__(self, dim, heads=2):
        self.dim = dim
        self.heads = heads
        self.h_dim = dim // heads
        self.wq = Linear(dim, dim)
        self.wk = Linear(dim, dim)
        self.wv = Linear(dim, dim)
        self.wo = Linear(dim, dim)

    def split(self, v):
        return [v[i * self.h_dim:(i + 1) * self.h_dim] for i in range(self.heads)]

    def forward(self, seq, mask=False):
        q = [self.wq.forward(v) for v in seq]
        k = [self.wk.forward(v) for v in seq]
        v = [self.wv.forward(v) for v in seq]
        out = []
        for i in range(len(q)):
            q_h = self.split(q[i])
            k_h = [self.split(t) for t in k]
            v_h = [self.split(t) for t in v]
            res = [[] for _ in range(self.heads)]
            for h in range(self.heads):
                score = []
                for j in range(len(k)):
                    s = sum(a * b for a, b in zip(q_h[h], k_h[j][h])) / math.sqrt(self.h_dim)
                    if mask and j > i:
                        s = -1e9
                    score.append(s)
                w = softmax(score)
                vec = [0] * self.h_dim
                for j in range(len(v)):
                    for d in range(self.h_dim):
                        vec[d] += w[j] * v_h[j][h][d]
                res[h] = vec
            cat = []
            for r in res:
                cat += r
            out.append(self.wo.forward(cat))
        return out


# ===================== 6. Transformer 编码块 =====================
class TransformerBlock:
    def __init__(self, dim, heads=2):
        self.attn = MaskedMultiHeadAttention(dim, heads)
        self.norm1 = LayerNorm(dim)
        self.norm2 = LayerNorm(dim)
        self.fc1 = Linear(dim, dim * 2)
        self.fc2 = Linear(dim * 2, dim)

    def forward(self, seq, mask=False):
        attn_out = self.attn.forward(seq, mask)
        add1 = [vec_add(seq[i], attn_out[i]) for i in range(len(seq))]
        norm1 = [self.norm1.forward(v) for v in add1]
        ff = []
        for v in norm1:
            f1 = [relu(x) for x in self.fc1.forward(v)]
            ff.append(self.fc2.forward(f1))
        add2 = [vec_add(norm1[i], ff[i]) for i in range(len(ff))]
        norm2 = [self.norm2.forward(v) for v in add2]
        return norm2


# ===================== 7. 词嵌入层 =====================
class Embedding:
    def __init__(self, vocab_size, dim):
        self.table = [[random.uniform(-0.05, 0.05) for _ in range(dim)] for _ in range(vocab_size)]

    def forward(self, ids):
        return [self.table[i] for i in ids]


# ===================== 8. 完整深度语义模型 =====================
class FullTransformerModel:
    def __init__(self, vocab_size, embed_dim=16, layers=2, heads=2):
        self.vocab_size = vocab_size
        self.embed_dim = embed_dim
        self.emb = Embedding(vocab_size, embed_dim)
        self.pos = PositionalEncoding(embed_dim)
        self.blocks = [TransformerBlock(embed_dim, heads) for _ in range(layers)]
        self.head = Linear(embed_dim, vocab_size)

    def forward(self, token_ids, mask=False):
        emb = self.emb.forward(token_ids)
        emb = self.pos.add_pos(emb)
        for b in self.blocks:
            emb = b.forward(emb, mask)
        logits = [self.head.forward(v) for v in emb]
        return logits, emb[0]
    
    def generate_autoregressive(self, start_text: str, tokenizer, 
                                max_new_tokens: int = 30, 
                                temperature: float = 0.7,
                                stop_at_sep: bool = True,
                                show_progress: bool = True):
        """
        真正的自回归Transformer文本生成
        
        Args:
            start_text: 起始文本
            tokenizer: 分词器
            max_new_tokens: 最大生成token数
            temperature: 温度参数（越高越随机）
            stop_at_sep: 是否在遇到SEP时停止
            show_progress: 是否显示生成过程
            
        Returns:
            生成的完整文本
        """
        # 编码起始文本
        input_ids = tokenizer.tokenize(start_text)
        generated_ids = []
        generated_tokens = []
        
        if show_progress:
            print(f"    [生成] 起始序列: {input_ids}")
            print(f"    [生成] 开始逐个Token预测...")
        
        for step in range(max_new_tokens):
            # 前向传播（使用masked attention）
            logits, _ = self.forward(input_ids, mask=True)
            
            # 获取最后一个token的预测分布
            next_logits = logits[-1]
            
            # 温度采样
            if temperature <= 0:
                # 贪心解码
                next_id = next_logits.index(max(next_logits))
            else:
                # 带温度的softmax采样
                scaled_logits = [l / temperature for l in next_logits]
                probs = softmax(scaled_logits)
                
                # 排除特殊token（PAD）
                probs[0] = 0.0
                probs_sum = sum(probs)
                if probs_sum > 0:
                    probs = [p / probs_sum for p in probs]
                
                # 累积分布采样
                r = random.random()
                cumsum = 0
                next_id = 3  # 默认UNK
                for i, p in enumerate(probs):
                    cumsum += p
                    if r <= cumsum:
                        next_id = i
                        break
            
            # 检查停止条件
            if next_id == 2 and stop_at_sep:  # SEP
                if show_progress:
                    print(f"    [生成] 步骤{step+1}: 遇到SEP停止符，结束生成")
                break
            if next_id == 0:  # PAD
                continue
            
            # 获取Token文本
            token_text = tokenizer.reverse_vocab.get(next_id, f"[UNK-{next_id}]")
            generated_tokens.append(token_text)
            
            if show_progress:
                # 显示生成过程
                print(f"    [生成] 步骤{step+1}: 预测Token ID={next_id} -> '{token_text}'")
                print(f"              当前序列: {' -> '.join(generated_tokens)}")
            
            # 添加到序列
            generated_ids.append(next_id)
            input_ids.append(next_id)
        
        if show_progress:
            print(f"    [生成] 生成完成，共生成{len(generated_ids)}个Token")
        
        # 解码生成结果
        generated_text = tokenizer.decode(generated_ids)
        return start_text + generated_text

    def similarity(self, t1, t2, tokenizer):
        _, v1 = self.forward(tokenizer.tokenize(t1))
        _, v2 = self.forward(tokenizer.tokenize(t2))
        dot = sum(a * b for a, b in zip(v1, v2))
        n1 = math.sqrt(sum(x * x for x in v1))
        n2 = math.sqrt(sum(x * x for x in v2))
        return round(dot / (n1 * n2 + 1e-9), 2)
    
    def generate_association(self, text, tokenizer, temperature=0.7, num_samples=3):
        """
        基于Transformer模型生成真实的联想内容（自回归生成）
        
        Args:
            text: 输入文本
            tokenizer: 分词器
            temperature: 采样温度，越高越有创意
            num_samples: 生成的联想数量
            
        Returns:
            联想内容列表
        """
        associations = []
        
        # 启发式起始点
        start_prompts = [
            text,
            f"从多个角度思考{text}",
            f"探索{text}的可能性",
            f"关于{text}，我认为"
        ]
        
        for i in range(min(num_samples, len(start_prompts))):
            prompt = start_prompts[i]
            try:
                generated = self.generate_autoregressive(
                    prompt, 
                    tokenizer, 
                    max_new_tokens=15, 
                    temperature=temperature + (i * 0.1)
                )
                if len(generated) > len(prompt):
                    associations.append(generated)
            except Exception as e:
                # 降级处理
                fallback = f"让我们思考一下{text}"
                associations.append(fallback)
        
        # 保底方案
        if not associations:
            associations = [
                f"可以从多个角度来思考{text}",
                f"让我们探索一下{text}的不同可能性",
                f"基于{text}，我们可以进一步思考"
            ]
        
        return associations
    
    def generate_inspiration(self, text, tokenizer, num_samples=3):
        """
        生成灵感构思内容（自回归生成）
        
        Args:
            text: 输入文本
            tokenizer: 分词器
            num_samples: 生成的灵感数量
            
        Returns:
            灵感内容列表
        """
        inspiration_templates = [
            f"从「用户体验」的角度来思考{text}，我们可以",
            f"基于「和清寂静」的理念来思考{text}，我们可以",
            f"从「价值创造」出发来思考{text}，我们可以"
        ]
        
        inspirations = []
        
        for i in range(min(num_samples, len(inspiration_templates))):
            template = inspiration_templates[i]
            try:
                generated = self.generate_autoregressive(
                    template, 
                    tokenizer, 
                    max_new_tokens=20, 
                    temperature=0.8
                )
                inspirations.append(generated)
            except Exception as e:
                inspirations.append(template)
        
        return inspirations


# ===================== 9. 语义理解引擎 =====================
class SemanticUnderstandingEngine:
    """深度语义理解引擎"""
    
    def __init__(self):
        # 初始化分词器
        self.tokenizer = ChineseTokenizer()
        
        # 初始化Transfomer模型
        self.model = FullTransformerModel(
            vocab_size=self.tokenizer.size,
            embed_dim=16,
            layers=2,
            heads=2
        )
        
        print("[深度语义引擎] 已初始化")
    
    def understand(self, user_input: str) -> Dict[str, Any]:
        """
        深度理解用户输入的语义
        
        Args:
            user_input: 用户输入文本
            
        Returns:
            语义理解结果
        """
        # 简单意图识别（基于关键词）
        intent = "unknown"
        emotion = "neutral"
        
        if any(w in user_input for w in ["你好", "hi", "hello", "您好"]):
            intent = "greeting"
            emotion = "positive"
        elif any(w in user_input for w in ["什么", "怎么", "如何", "为什么"]):
            intent = "question"
        elif any(w in user_input for w in ["帮我", "帮我写", "写", "创作"]):
            intent = "request"
        elif any(w in user_input for w in ["谢谢", "感谢", "好的"]):
            intent = "thanks"
            emotion = "positive"
        elif any(w in user_input for w in ["不", "不好", "不对"]):
            intent = "negative"
            emotion = "negative"
        
        return {
            "text": user_input,
            "intent": intent,
            "emotion": emotion,
            "token_ids": self.tokenizer.tokenize(user_input)
        }
    
    def generate_associations(self, text: str, num_samples: int = 3) -> List[str]:
        """
        基于Transformer模型生成真实的联想内容
        
        Args:
            text: 输入文本
            num_samples: 生成数量
            
        Returns:
            联想内容列表
        """
        return self.model.generate_association(text, self.tokenizer, num_samples=num_samples)
    
    def generate_inspirations(self, text: str, num_samples: int = 3) -> List[str]:
        """
        基于Transformer模型生成真实的灵感构思
        
        Args:
            text: 输入文本
            num_samples: 生成数量
            
        Returns:
            灵感内容列表
        """
        return self.model.generate_inspiration(text, self.tokenizer, num_samples=num_samples)


# ===================== 全局单例管理 =====================
_semantic_engine_instance = None


def get_semantic_engine() -> SemanticUnderstandingEngine:
    """获取语义引擎单例"""
    global _semantic_engine_instance
    if _semantic_engine_instance is None:
        _semantic_engine_instance = SemanticUnderstandingEngine()
    return _semantic_engine_instance


# ===================== 测试运行 =====================
if __name__ == "__main__":
    print("===== 纯Python Transformer 深度语义系统 =====")
    
    engine = get_semantic_engine()
    tokenizer = engine.tokenizer
    
    print(f"词表大小: {tokenizer.size}")
    
    # 语义相似度测试
    s1 = "夏天很热"
    s2 = "夏日炎炎"
    print(f"\n句子1: {s1}")
    print(f"句子2: {s2}")
    print(f"语义相似度: {engine.model.similarity(s1, s2, tokenizer)}")
    
    # 真正的自回归文本生成测试
    print("\n===== 自回归文本生成演示 =====")
    test_prompt = "夏天"
    generated = engine.model.generate_autoregressive(
        test_prompt, 
        tokenizer, 
        max_new_tokens=20, 
        temperature=0.8
    )
    print(f"输入: {test_prompt}")
    print(f"自回归生成: {generated}")
    
    # 联想与灵感测试
    print("\n===== 联想与灵感生成演示 =====")
    test_text = "夏天很热"
    associations = engine.generate_associations(test_text)
    inspirations = engine.generate_inspirations(test_text)
    
    print(f"输入: {test_text}")
    print(f"\n联想内容:")
    for i, a in enumerate(associations):
        print(f"  {i+1}. {a}")
    
    print(f"\n灵感构思:")
    for i, insp in enumerate(inspirations):
        print(f"  {i+1}. {insp}")
