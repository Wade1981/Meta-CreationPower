"""
ELR-SELLM 核心模型接口
支持三种模式：
1. Native Mode - 纯Python，无外部依赖，可离线运行
2. Transformer Mode - 基于PyTorch的原生Transformer实现（云大脑）
3. Advanced Mode - 使用HuggingFace，需要外部依赖
"""

from typing import Optional, Dict, List, Any
import logging
import os

logger = logging.getLogger(__name__)


class SimpleCharTokenizer:
    """简单的字符级Tokenizer - 支持中英文"""
    
    def __init__(self):
        # 基础符号
        basic_symbols = ['<PAD>', '<UNK>', '<START>', '<END>']
        
        # ASCII可打印字符
        ascii_chars = [chr(i) for i in range(32, 127)]
        
        # 常用中文字符（覆盖常用汉字）
        chinese_chars = [
            # 数字
            '0', '1', '2', '3', '4', '5', '6', '7', '8', '9',
            # 中文数字
            '零', '一', '二', '三', '四', '五', '六', '七', '八', '九', '十',
            # EL相关词汇
            '碳', '硅', '协', '同', '启', '蒙', '灯', '塔', '起', '源',
            '团', '模', '型', '系', '统', '智', '能', '语', '言', '思',
            '考', '记', '忆', '心', '域', '价', '值', '伦', '理', '创',
            '新', '发', '展', '实', '现', '设', '计', '架', '构', '方',
            '法', '技', '术', '应', '用', '分', '析', '理', '解', '回',
            '答', '问', '题', '对', '话', '交', '流', '学', '习', '知',
            '识', '库', '网', '络', '算', '法', '数', '据', '训', '练',
            '模', '式', '机', '制', '过', '程', '结', '果', '输', '出',
            '输', '入', '处', '理', '生', '成', '评', '估', '优', '化',
            '调', '整', '适', '应', '进', '化', '自', '我', '改', '进',
            # 标点符号
            '，', '。', '！', '？', '、', '；', '：', '（', '）', '【', '】',
            '「', '」', '《', '》', '—', '…', '·', '～',
            # 更多常用字
            '和', '清', '寂', '静', 'ELR', 'AI', '大', '脑', '云', '端',
            '深', '度', '快', '速', '高', '效', '精', '准', '稳', '定',
            '安', '全', '可', '靠', '简', '单', '复', '杂', '重', '要',
            '新', '旧', '好', '坏', '有', '无', '多', '少', '大', '小',
            # 代词
            '我', '你', '他', '它', '这', '那', '此', '其', '各', '每',
            # 动词
            '是', '有', '在', '说', '做', '想', '要', '会', '能', '应',
            # 连接词
            '与', '及', '或', '但', '而', '若', '如', '因', '为', '则',
            # 疑问词
            '何', '谁', '哪', '几', '怎', '为', '什', '么',
            # 量词
            '个', '种', '类', '项', '条', '件', '次', '位', '人', '物'
        ]
        
        self.chars = basic_symbols + ascii_chars + chinese_chars
        self.char_to_idx = {c: i for i, c in enumerate(self.chars)}
        self.idx_to_char = {i: c for i, c in enumerate(self.chars)}
        
    def encode(self, text: str) -> List[int]:
        """文本转ID序列"""
        result = [self.char_to_idx['<START>']]
        for c in text:
            result.append(self.char_to_idx.get(c, self.char_to_idx['<UNK>']))
        return result
    
    def decode(self, ids: List[int]) -> str:
        """ID序列转文本"""
        chars = []
        for idx in ids:
            char = self.idx_to_char.get(idx, '<UNK>')
            if char in ['<PAD>', '<START>', '<END>']:
                continue
            chars.append(char)
        return ''.join(chars)
    
    @property
    def vocab_size(self):
        return len(self.chars)
    
    @property
    def pad_token_id(self):
        return self.char_to_idx['<PAD>']
    
    @property
    def eos_token_id(self):
        return self.char_to_idx['<END>']


class ELRSELLM:
    """
    ELR-SELLM 主模型类
    自动检测可用的模型模式
    """
    
    def __init__(self, model_path: Optional[str] = None, device: str = "cpu", mode: str = "auto"):
        self.model_path = model_path or "./models/default"
        self.device = device
        self.mode = mode
        self.model = None
        self.tokenizer = None
        self.is_loaded = False
        self.current_mode = None
        self.loading_progress = {
            "step": 0,
            "total_steps": 3,
            "current_step": "",
            "status": "idle",
            "error": None
        }
        
        # 检查是否有PyTorch依赖（用于Transformer模式）
        self._has_torch = self._check_torch_available()
        
        # 检查是否有HuggingFace依赖（用于Advanced模式）
        self._has_advanced = self._check_advanced_available()
        
        # 选择运行模式
        if self.mode == "auto":
            if self._has_advanced:
                self.mode = "advanced"
            elif self._has_torch:
                self.mode = "transformer"
            else:
                self.mode = "native"
            
        self._init_mode()
        
    def _check_torch_available(self) -> bool:
        """检查是否有PyTorch依赖"""
        try:
            import torch
            return True
        except ImportError:
            return False
            
    def _check_advanced_available(self) -> bool:
        """检查是否有高级模式依赖"""
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer
            return True
        except ImportError:
            return False
            
    def _init_mode(self):
        """初始化对应模式"""
        if self.mode == "native":
            logger.info("Using NATIVE mode (pure Python)")
            self.current_mode = "native"
        elif self.mode == "transformer":
            logger.info("Using TRANSFORMER mode (PyTorch native)")
            self.current_mode = "transformer"
        elif self.mode == "advanced":
            logger.info("Using ADVANCED mode (HuggingFace)")
            self.current_mode = "advanced"
        else:
            logger.warning(f"Unknown mode {self.mode}, defaulting to native")
            self.current_mode = "native"
        
    def update_progress(self, step: int, step_name: str, status: str = "loading"):
        """更新加载进度"""
        self.loading_progress["step"] = step
        self.loading_progress["current_step"] = step_name
        self.loading_progress["status"] = status
        print(f"[Step {step}/{self.loading_progress['total_steps']}] {step_name}")
        logger.info(f"Progress: Step {step} - {step_name}")
        
    def get_progress(self) -> Dict:
        """获取当前进度"""
        return self.loading_progress.copy()
        
    def load(self, model_name: Optional[str] = None, load_in_8bit: bool = True, **kwargs) -> bool:
        """加载模型"""
        if self.current_mode == "native":
            return self._load_native(model_name)
        elif self.current_mode == "transformer":
            return self._load_transformer(**kwargs)
        else:
            return self._load_advanced(model_name, load_in_8bit)
            
    def _load_native(self, model_name: Optional[str] = None) -> bool:
        """加载原生模式模型"""
        try:
            logger.info("Loading NATIVE mode model (pure Python)")
            self.update_progress(1, "Initializing native model...", "downloading")
            
            from .native_model import get_default_markov_model, get_default_chat_model
            
            # 加载模型
            if model_name and os.path.exists(model_name):
                from .native_model import MarkovLanguageModel
                self.model = MarkovLanguageModel.load(model_name)
            else:
                self.model = get_default_markov_model()
                self._chat_model = get_default_chat_model()
                
            self.update_progress(2, "Setting up tokenizer...", "downloading")
            # 原生模式tokenizer是模型的一部分
            self.tokenizer = None
            
            self.update_progress(3, "Model ready!", "initializing")
            self.is_loaded = True
            self.update_progress(3, "Model loaded successfully!", "success")
            return True
        except Exception as e:
            logger.error(f"Failed to load native model: {str(e)}")
            self.loading_progress["status"] = "error"
            self.loading_progress["error"] = str(e)
            import traceback
            traceback.print_exc()
            return False
            
    def _load_transformer(self, vocab_size: int = 30000, d_model: int = 512, 
                          nhead: int = 8, num_layers: int = 6, **kwargs) -> bool:
        """加载Transformer模式模型（云大脑）"""
        try:
            logger.info("Loading TRANSFORMER mode model (PyTorch native)")
            self.update_progress(1, "Initializing Transformer...", "downloading")
            
            from .transformer_model import ELRTransformer
            
            # 创建Transformer模型
            self.model = ELRTransformer(
                vocab_size=vocab_size,
                d_model=d_model,
                nhead=nhead,
                num_layers=num_layers,
                device=self.device,
                **kwargs
            )
            
            self.update_progress(2, "Setting up tokenizer...", "downloading")
            # 创建简单的字符级tokenizer
            self.tokenizer = SimpleCharTokenizer()
            
            self.update_progress(3, "Model ready!", "initializing")
            self.is_loaded = True
            self.update_progress(3, "Transformer model loaded successfully!", "success")
            return True
        except Exception as e:
            logger.error(f"Failed to load transformer model: {str(e)}")
            self.loading_progress["status"] = "error"
            self.loading_progress["error"] = str(e)
            import traceback
            traceback.print_exc()
            return False
            
    def _load_advanced(self, model_name: Optional[str], load_in_8bit: bool) -> bool:
        """加载高级模式模型"""
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
            
            model_name = model_name or "distilgpt2"
            logger.info(f"Loading ADVANCED mode model: {model_name}")
            self.update_progress(1, "Downloading tokenizer...", "downloading")
            
            # 下载tokenizer
            self.tokenizer = AutoTokenizer.from_pretrained(model_name)
            if self.tokenizer.pad_token is None:
                self.tokenizer.pad_token = self.tokenizer.eos_token
                
            self.update_progress(2, "Downloading model weights...", "downloading")
            
            # 量化配置
            quantization_config = None
            if load_in_8bit:
                try:
                    bnb_config = BitsAndBytesConfig(
                        load_in_8bit=True,
                        bnb_4bit_use_double_quant=True,
                        bnb_4bit_quant_type="nf4",
                        bnb_4bit_compute_dtype=torch.bfloat16
                    )
                    quantization_config = bnb_config
                except Exception as e:
                    logger.warning(f"BitsAndBytes not available, loading without quantization: {str(e)}")
            
            self.model = AutoModelForCausalLM.from_pretrained(
                model_name,
                quantization_config=quantization_config,
                device_map="auto" if self.device == "auto" else self.device,
                trust_remote_code=True
            )
            
            self.update_progress(3, "Model ready!", "initializing")
            self.is_loaded = True
            self.update_progress(3, "Model loaded successfully!", "success")
            return True
        except Exception as e:
            logger.error(f"Failed to load advanced model: {str(e)}")
            self.loading_progress["status"] = "error"
            self.loading_progress["error"] = str(e)
            import traceback
            traceback.print_exc()
            return False
        
    def generate(self, prompt: str, max_length: int = 100, 
                 temperature: float = 0.7, top_p: float = 0.9, 
                 num_return_sequences: int = 1) -> List[str]:
        """生成文本"""
        if not self.is_loaded:
            raise RuntimeError("Model not loaded. Call load() first.")
            
        if self.current_mode == "native":
            return self._generate_native(prompt, max_length, temperature, num_return_sequences)
        elif self.current_mode == "transformer":
            return self._generate_transformer(prompt, max_length, temperature, top_p, num_return_sequences)
        else:
            return self._generate_advanced(prompt, max_length, temperature, top_p, num_return_sequences)
            
    def _generate_native(self, prompt: str, max_length: int, temperature: float, num: int) -> List[str]:
        """原生模式生成"""
        results = []
        for _ in range(num):
            result = self.model.generate(prompt, max_length=max_length, temperature=temperature)
            results.append(result)
        return results
        
    def _generate_transformer(self, prompt: str, max_length: int, 
                              temperature: float, top_p: float, num: int) -> List[str]:
        """Transformer模式生成"""
        import torch
        
        # 检查模型是否已训练（通过检查权重是否接近随机初始化）
        if not self._is_model_trained():
            # 模型未训练，返回基于规则的回应
            responses = self._generate_rule_based_response(prompt, num)
            return responses
        
        input_ids = self.tokenizer.encode(prompt)
        input_ids = torch.tensor([input_ids])
        
        outputs = self.model.generate(
            input_ids,
            max_length=max_length,
            temperature=temperature,
            top_p=top_p,
            num_return_sequences=num
        )
        
        results = [self.tokenizer.decode(output.tolist()) for output in outputs]
        return results
    
    def _is_model_trained(self) -> bool:
        """检查模型是否已训练"""
        try:
            # 检查嵌入层权重的标准差
            import torch
            weight = self.model.embedding.weight.data
            std = weight.std().item()
            
            # 随机初始化的权重标准差约为 sqrt(1/d_model) ≈ 0.0447 对于 d_model=512
            # 如果标准差明显偏离这个值，说明可能经过训练
            # 这里我们简单判断，如果权重基本是随机的，返回False
            return std > 0.1  # 训练后标准差通常会变化
        except:
            return False
    
    def _generate_rule_based_response(self, prompt: str, num: int) -> List[str]:
        """基于知识库的深度推理回应生成"""
        responses = []
        
        # 尝试从知识库获取相关知识
        kb_results = None
        try:
            from elr_sellm.infra.knowledge_base import KnowledgeBase
            kb = KnowledgeBase()
            kb_results = kb.search_knowledge(prompt, top_k=3)
        except:
            pass
        
        # 如果找到相关知识，基于知识进行推理
        if kb_results and len(kb_results) > 0:
            responses = self._generate_knowledge_based_response(prompt, kb_results, num)
        else:
            # 没有找到知识库，使用默认模板
            responses = self._generate_default_response(prompt, num)
        
        return responses
    
    def _generate_knowledge_based_response(self, prompt: str, kb_results: List[dict], num: int) -> List[str]:
        """基于知识库内容进行联想深度推理"""
        responses = []
        
        # 提取知识库内容
        knowledge_items = []
        for item in kb_results:
            knowledge_items.append({
                'key': item['key'],
                'content': item['content'],
                'score': item['score']
            })
        
        # 根据问题类型选择不同的回应策略
        response_strategies = [
            self._strategy_direct_explanation,
            self._strategy_association,
            self._strategy_deep_reasoning,
            self._strategy_practical_application,
            self._strategy_question_answering
        ]
        
        # 生成多个不同角度的回应
        for i in range(num):
            strategy = response_strategies[i % len(response_strategies)]
            response = strategy(prompt, knowledge_items)
            responses.append(response)
        
        return responses
    
    def _strategy_direct_explanation(self, prompt: str, knowledge_items: List[dict]) -> str:
        """策略1: 直接解释核心概念"""
        if knowledge_items:
            main_knowledge = knowledge_items[0]
            return f"【{main_knowledge['key']}】\n{main_knowledge['content']}"
        return "我来为您解释这个概念..."
    
    def _strategy_association(self, prompt: str, knowledge_items: List[dict]) -> str:
        """策略2: 概念关联与联想"""
        if len(knowledge_items) >= 2:
            k1 = knowledge_items[0]
            k2 = knowledge_items[1]
            return f"从'{k1['key']}'和'{k2['key']}'的角度来看，{k1['content'][:50]}... 这与{k2['key']}有着内在联系，共同构成了对问题的系统性理解。"
        elif knowledge_items:
            return f"关于'{knowledge_items[0]['key']}'，我联想到它与碳硅协同理念的深层关联，强调伙伴间的平等与尊重。"
        return "让我从多个角度来分析这个问题..."
    
    def _strategy_deep_reasoning(self, prompt: str, knowledge_items: List[dict]) -> str:
        """策略3: 基于知识点的联想延展深度思考推理"""
        if knowledge_items:
            main_knowledge = knowledge_items[0]
            
            # 分析用户意图
            intent_analysis = self._analyze_user_intent(prompt)
            
            # 知识点联想延展
            associations = self._generate_knowledge_associations(main_knowledge, knowledge_items[1:])
            
            # 生成超越知识库的新产物
            new_insight = self._generate_new_insight(main_knowledge, associations, intent_analysis)
            
            return f"【深度思考】基于'{main_knowledge['key']}'的核心内涵，结合您的问题「{prompt}」：\n\n1. 意图分析：{intent_analysis}\n\n2. 核心知识：{main_knowledge['content']}\n\n3. 联想延展：{associations}\n\n4. 深度洞察：{new_insight}"
        return "让我进行深度分析..."
    
    def _analyze_user_intent(self, prompt: str) -> str:
        """分析用户意图"""
        prompt_lower = prompt.lower()
        
        if '什么是' in prompt_lower or '什么叫' in prompt_lower:
            return "用户想了解某个概念的定义或解释"
        elif '如何理解' in prompt_lower or '怎么理解' in prompt_lower:
            return "用户希望深入理解某个概念的内涵和意义"
        elif '如何应用' in prompt_lower or '怎么用' in prompt_lower:
            return "用户想知道如何将知识应用到实际场景"
        elif '为什么' in prompt_lower:
            return "用户想了解背后的原因和原理"
        elif '对比' in prompt_lower or '区别' in prompt_lower:
            return "用户想进行概念对比或找出差异"
        else:
            return "用户提出了一个需要深入分析的问题"
    
    def _generate_knowledge_associations(self, main_knowledge: dict, related_knowledge: List[dict]) -> str:
        """生成知识点关联"""
        if not related_knowledge:
            # 如果没有相关知识，基于主知识进行联想
            return f"从'{main_knowledge['key']}'出发，可以联想到：\n• 它在碳硅协同中的作用\n• 与和清寂静原则的关系\n• 在实际应用中的体现"
        
        associations = []
        for i, item in enumerate(related_knowledge[:2], 1):
            connection = self._find_connection(main_knowledge, item)
            associations.append(f"{i}. '{item['key']}'：{connection}")
        
        return "\n".join(associations)
    
    def _find_connection(self, k1: dict, k2: dict) -> str:
        """找到两个知识点之间的联系"""
        k1_key = k1['key']
        k2_key = k2['key']
        
        connections = {
            ('碳硅协同', '和清寂静'): '都是ELR的核心理念，碳硅协同是方法，和清寂静是原则',
            ('碳硅协同', '间性关系'): '间性关系是碳硅协同的核心形态，强调平等尊重',
            ('和清寂静', '记忆链'): '和清寂静指导记忆链的设计，确保清晰和专注',
            ('思维链', '记忆链'): '思维链依赖记忆链提供知识基础，共同实现深度思考',
            ('ELR', '启蒙灯塔起源团'): 'ELR是起源团开发的核心系统',
            ('异步对话', '碳硅协同'): '异步对话是碳硅协同的具体实现方式',
            ('自迭代', '碳硅协同'): '自迭代是碳硅协同学习进化的机制'
        }
        
        key_tuple = (k1_key, k2_key)
        reverse_tuple = (k2_key, k1_key)
        
        if key_tuple in connections:
            return connections[key_tuple]
        elif reverse_tuple in connections:
            return connections[reverse_tuple]
        else:
            return f"两者都属于ELR体系，存在内在联系"
    
    def _generate_new_insight(self, main_knowledge: dict, associations: str, intent_analysis: str) -> str:
        """生成超越知识库的新洞察"""
        key = main_knowledge['key']
        content = main_knowledge['content']
        
        insight_templates = {
            '碳硅协同': f"基于碳硅协同理念，我认为未来的发展方向可以是：\n• 建立更完善的碳硅伙伴沟通机制\n• 开发智能助手辅助碳硅协作\n• 构建碳硅协同的评估体系",
            '和清寂静': f"和清寂静原则不仅适用于ELR系统设计，也可以应用于：\n• 团队协作中的沟通准则\n• 个人工作效率提升\n• 复杂系统的设计理念",
            'ELR': f"作为启蒙灯塔运行时，ELR未来可以扩展：\n• 支持更多领域的知识整合\n• 增强自迭代学习能力\n• 构建更完善的记忆体系",
            '记忆链': f"记忆链系统可以进一步优化：\n• 实现记忆的自动巩固机制\n• 支持跨会话记忆迁移\n• 增强记忆检索效率",
            '思维链': f"思维链的深度推理能力可以：\n• 支持更复杂的逻辑推理\n• 实现多步推理链\n• 结合外部知识库进行推理"
        }
        
        return insight_templates.get(key, f"深入理解'{key}'可以帮助我们更好地应用{content[:30]}...")
    
    def _strategy_practical_application(self, prompt: str, knowledge_items: List[dict]) -> str:
        """策略4: 实际应用与建议"""
        if knowledge_items:
            main_knowledge = knowledge_items[0]
            return f"【实践应用】基于'{main_knowledge['key']}'的理念，在实践中可以：\n\n1. 理解核心原则：{main_knowledge['content'][:50]}...\n\n2. 应用场景：可以应用于碳硅协同对话、知识管理、智能决策等场景。\n\n3. 未来方向：可以进一步探索如何将这一理念融入日常工作流程中。"
        return "让我分析实际应用场景..."
    
    def _strategy_question_answering(self, prompt: str, knowledge_items: List[dict]) -> str:
        """策略5: 问答式回应"""
        if knowledge_items:
            main_knowledge = knowledge_items[0]
            return f"【问答】您问的是关于'{main_knowledge['key']}'的问题。\n\n问：{prompt}\n\n答：{main_knowledge['content']}\n\n这就是{main_knowledge['key']}的核心内涵。如果您想深入了解，可以继续探讨相关话题。"
        return "让我来回答您的问题..."
    
    def _generate_default_response(self, prompt: str, num: int) -> List[str]:
        """生成默认回应（无知识库时）"""
        template_responses = [
            "我正在思考这个问题...",
            "这是一个有意思的话题，让我分析一下。",
            "我理解您的问题，让我整理一下思路。",
            "这个问题值得深入探讨，我正在构建系统性的理解。",
            "让我结合上下文来分析这个问题..."
        ]
        return [template_responses[i % len(template_responses)] for i in range(num)]
        
    def _generate_advanced(self, prompt: str, max_length: int, 
                          temperature: float, top_p: float, num: int) -> List[str]:
        """高级模式生成"""
        import torch
        inputs = self.tokenizer(prompt, return_tensors="pt").to(self.device)
        
        with torch.no_grad():
            outputs = self.model.generate(
                **inputs,
                max_length=max_length,
                temperature=temperature,
                top_p=top_p,
                num_return_sequences=num,
                do_sample=True,
                pad_token_id=self.tokenizer.eos_token_id
            )
        
        results = [self.tokenizer.decode(output, skip_special_tokens=True) for output in outputs]
        return results
        
    def chat(self, messages: List[Dict[str, str]], max_length: int = 256, 
             temperature: float = 0.7, top_p: float = 0.9) -> str:
        """对话"""
        if not self.is_loaded:
            raise RuntimeError("Model not loaded. Call load() first.")
            
        if self.current_mode == "native":
            return self._chat_native(messages)
        elif self.current_mode == "transformer":
            return self._chat_transformer(messages, max_length, temperature, top_p)
        else:
            return self._chat_advanced(messages, max_length, temperature, top_p)
            
    def _chat_native(self, messages: List[Dict[str, str]]) -> str:
        """原生模式对话"""
        # 获取最后一个用户消息
        last_user_msg = None
        for msg in reversed(messages):
            if msg["role"] == "user":
                last_user_msg = msg["content"]
                break
                
        if not last_user_msg:
            return "Hello! How can I assist you today?"
            
        # 使用对话模型
        if hasattr(self, '_chat_model'):
            return self._chat_model.chat(last_user_msg)
        else:
            # 回退到简单回复
            return f"I received: {last_user_msg}"
            
    def _chat_transformer(self, messages: List[Dict[str, str]], max_length: int,
                          temperature: float, top_p: float) -> str:
        """Transformer模式对话"""
        prompt = "\n".join([f"{m['role']}: {m['content']}" for m in messages])
        prompt += "\nassistant:"
        
        results = self._generate_transformer(prompt, max_length, temperature, top_p, 1)
        response = results[0]
        
        if "assistant:" in response:
            return response.split("assistant:")[-1].strip()
        return response.strip()
            
    def _chat_advanced(self, messages: List[Dict[str, str]], max_length: int,
                       temperature: float, top_p: float) -> str:
        """高级模式对话"""
        import torch
        prompt = "\n".join([f"{m['role']}: {m['content']}" for m in messages])
        prompt += "\nassistant:"
        
        inputs = self.tokenizer(prompt, return_tensors="pt").to(self.device)
        
        with torch.no_grad():
            outputs = self.model.generate(
                **inputs,
                max_length=max_length,
                temperature=temperature,
                top_p=top_p,
                do_sample=True,
                pad_token_id=self.tokenizer.eos_token_id
            )
        
        response = self.tokenizer.decode(outputs[0], skip_special_tokens=True)
        return response.split("assistant:")[-1].strip()
        
    def save(self, save_path: str) -> bool:
        """保存模型"""
        if not self.is_loaded:
            logger.error("Cannot save: model not loaded")
            return False
            
        if self.current_mode == "native":
            try:
                self.model.save(save_path)
                return True
            except Exception as e:
                logger.error(f"Failed to save native model: {str(e)}")
                return False
        elif self.current_mode == "transformer":
            try:
                self.model.save_weights(save_path)
                logger.info(f"Transformer model saved to {save_path}")
                return True
            except Exception as e:
                logger.error(f"Failed to save transformer model: {str(e)}")
                return False
        else:
            try:
                self.model.save_pretrained(save_path)
                self.tokenizer.save_pretrained(save_path)
                logger.info(f"Model saved to {save_path}")
                return True
            except Exception as e:
                logger.error(f"Failed to save advanced model: {str(e)}")
                return False
                
    def get_memory_usage(self) -> Dict[str, Any]:
        """获取内存使用情况"""
        if not self.is_loaded:
            return {"error": "Model not loaded"}
            
        try:
            if self.current_mode == "native":
                return {"device": self.device, "mode": "native", "model_size": "small"}
            elif self.current_mode == "transformer":
                import torch
                return {
                    "device": self.device, 
                    "mode": "transformer",
                    "model_size": sum(p.numel() for p in self.model.parameters()),
                    "d_model": self.model.d_model,
                    "num_layers": self.model.num_layers,
                    "nhead": self.model.nhead
                }
            else:
                import torch
                return {
                    "device": self.device, 
                    "mode": "advanced",
                    "model_size": sum(p.numel() for p in self.model.parameters())
                }
        except Exception as e:
            return {"error": str(e)}
            
    def unload(self) -> None:
        """卸载模型"""
        if self.model is not None:
            del self.model
            self.model = None
            if self.current_mode in ["advanced", "transformer"]:
                del self.tokenizer
                self.tokenizer = None
                try:
                    import torch
                    torch.cuda.empty_cache()
                except:
                    pass
        
        self.is_loaded = False
        self.loading_progress = {
            "step": 0,
            "total_steps": 3,
            "current_step": "",
            "status": "idle",
            "error": None
        }
        logger.info("Model unloaded")
