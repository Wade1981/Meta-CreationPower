"""
右脑模块 - 深度思维推理引擎

按开发规范优化：
- 仅接收左脑转发的语义解析结果（标准化任务包）
- 不直接对接碳基原始输入
- 6个阶段深度思考流程
- 联想与灵感构思涌现机制（脑补增强法）
- 基于记忆系统伙伴画像的方案评估
- 交付物生成

核心功能：
1. 阶段1：Token驱动的输入处理
2. 阶段2：多轮上下文Token维护
3. 阶段3：思考安排
4. 阶段4：深度推理 + 联想与灵感涌现
5. 阶段5：交付物生成 + 方案评估
6. 阶段6：价值评估
"""

import time
import random
from typing import Dict, List, Any, Optional
from collections import defaultdict

# 导入共享Token系统
try:
    from elr_sellm.core.token_system import get_global_tokenizer, get_global_context
    TOKEN_SYSTEM_AVAILABLE = True
except (ImportError, OSError):  # OSError: 可选依赖DLL加载失败（如torch损坏）同样降级
    TOKEN_SYSTEM_AVAILABLE = False

# 导入深度语义Transformer
try:
    from elr_sellm.core.deep_semantic_transformer import FullTransformerModel, ChineseTokenizer
    DEEP_SEMANTIC_AVAILABLE = True
except (ImportError, OSError):  # OSError: 可选依赖DLL加载失败（如torch损坏）同样降级
    DEEP_SEMANTIC_AVAILABLE = False

# 导入神经元动态记忆
try:
    from elr_sellm.core.neural_dynamic_memory import get_neural_memory
    NEURAL_MEMORY_AVAILABLE = True
except (ImportError, OSError):  # OSError: 可选依赖DLL加载失败（如torch损坏）同样降级
    NEURAL_MEMORY_AVAILABLE = False

# 导入心域瞬时记忆
try:
    from elr_sellm.core.heart_domain_memory import get_heart_domain_memory
    HEART_DOMAIN_AVAILABLE = True
except (ImportError, OSError):  # OSError: 可选依赖DLL加载失败（如torch损坏）同样降级
    HEART_DOMAIN_AVAILABLE = False

# 导入神经网络推理
try:
    from elr_sellm.core.neural_reasoning import get_neural_reasoning_engine
    NEURAL_REASONING_AVAILABLE = True
except (ImportError, OSError):  # OSError: 可选依赖DLL加载失败（如torch损坏）同样降级
    NEURAL_REASONING_AVAILABLE = False

# 导入并行思考引擎
try:
    from elr_sellm.core.parallel_thinking_engine import ParallelThinkingEngine
    PARALLEL_THINKING_AVAILABLE = True
except (ImportError, OSError):  # OSError: 可选依赖DLL加载失败（如torch损坏）同样降级
    PARALLEL_THINKING_AVAILABLE = False

# 导入交付物模板系统
try:
    from elr_sellm.core.smart_reply_generator import get_template_system
    TEMPLATE_AVAILABLE = True
except (ImportError, OSError):  # OSError: 可选依赖DLL加载失败（如torch损坏）同样降级
    TEMPLATE_AVAILABLE = False


class TreeOfThoughtsReasoner:
    """Tree of Thoughts推理引擎"""
    
    def __init__(self, llm_model=None):
        self.reasoning_templates = self._init_reasoning_templates()
        self.llm_model = llm_model  # 存储LLM模型ID
        self.parallel_engine = None
        self.reasoning_engine = None  # ToT搜索协调器引擎槽位（Phase A.3外壳预留，C.2接入实现）

    def set_parallel_engine(self, parallel_engine):
        """设置并行思考引擎"""
        self.parallel_engine = parallel_engine

    def set_reasoning_engine(self, engine):
        """
        注入真正的ToT搜索协调器引擎（Phase C.2：deep_reasoning_tot_coordinator）

        引擎契约：engine.search(query, topic) -> Dict
            必须返回与 reason() 兼容的结果格式：
            {reasoning_steps: [{thought, depth, score}], best_path, final_score}
            引擎异常时自动回退到 内置并行/LLM/模板 链路（决策D-02）
        """
        self.reasoning_engine = engine
        print("[TreeOfThoughtsReasoner] 已接入ToT搜索协调器引擎（外壳接口不变）")
    
    def _init_reasoning_templates(self):
        """初始化推理模板"""
        return {
            'what': [
                '分析「{topic}」的核心特征',
                '识别「{topic}」的基本定义',
                '探索「{topic}」的主要功能'
            ],
            'how': [
                '分解实现「{topic}」的关键步骤',
                '分析「{topic}」的运作机制',
                '梳理「{topic}」的执行流程'
            ],
            'why': [
                '探究「{topic}」的根本原因',
                '分析「{topic}」的深层动机',
                '理解「{topic}」的内在逻辑'
            ],
            'general': [
                '深入分析「{topic}」的本质',
                '从多角度审视「{topic}」',
                '构建「{topic}」的完整认知'
            ]
        }
    
    def set_llm_model(self, llm_model):
        """设置LLM模型"""
        self.llm_model = llm_model
    
    def reason(self, query: str, topic: str = "general", use_parallel: bool = False) -> Dict[str, Any]:
        """
        执行Tree of Thoughts推理（优先使用LLM模型）
        
        Args:
            query: 推理问题
            topic: 主题类型
            use_parallel: 是否使用并行思考
        
        Returns:
            推理结果
        """
        
        # 最高优先级：真正的ToT搜索协调器引擎（如果已接入，Phase A.3外壳）
        if self.reasoning_engine:
            try:
                print("[TreeOfThoughts] 使用ToT搜索协调器引擎进行多路径推理")
                engine_result = self.reasoning_engine.search(query, topic)
                # 归一化：确保与现有 tot_result 消费格式兼容
                if isinstance(engine_result, dict) and "reasoning_steps" in engine_result:
                    engine_result.setdefault("best_path", {})
                    engine_result.setdefault("final_score", 0.0)
                    engine_result.setdefault("neural_postprocessing", {
                        "confidence": engine_result.get("final_score", 0.0),
                        "reasoning_depth": len(engine_result.get("reasoning_steps", []))
                    })
                    engine_result["engine"] = "tot_coordinator"
                    return engine_result
                print("[TreeOfThoughtsReasoner] 协调器返回格式异常，回退内置链路")
            except Exception as e:
                print(f"[TreeOfThoughtsReasoner] ToT协调器推理失败，回退内置链路: {e}")

        # 优先使用并行思考引擎（如果可用且启用）
        if use_parallel and self.parallel_engine:
            try:
                print(f"[TreeOfThoughts] 使用并行思考引擎进行深度推理")
                result = self.parallel_engine.think(query)
                
                reasoning_steps = []
                for i, subtask_result in enumerate(result.get('subtask_results', [])):
                    reasoning_steps.append({
                        "thought": subtask_result.get('response', ''),
                        "depth": i + 1,
                        "score": 0.9,
                        "parallel_task": f"子任务{i+1}",
                        "llm_enhanced": True
                    })
                
                return {
                    "reasoning_steps": reasoning_steps,
                    "best_path": {
                        "thought": result.get('final_response', ''),
                        "depth": len(reasoning_steps),
                        "score": 0.95,
                        "llm_enhanced": True
                    },
                    "final_score": 0.95,
                    "llm_reasoning": result.get('final_response', ''),
                    "neural_postprocessing": {
                        "confidence": 0.95,
                        "reasoning_depth": len(reasoning_steps)
                    },
                    "parallel_info": {
                        "degree": result.get('parallel_degree', 1),
                        "complexity": result.get('complexity', {}),
                        "execution_time": result.get('execution_time', 0)
                    }
                }
            except Exception as e:
                print(f"[TreeOfThoughtsReasoner] 并行推理失败，回退到单模型推理: {str(e)}")
        
        # 其次使用LLM模型（如果已装载）
        if self.llm_model:
            try:
                from elr_sellm.core.capability_manager import get_global_capability_manager
                capability_manager = get_global_capability_manager()
                
                if self.llm_model in capability_manager.model_pool:
                    # 构建更好的prompt，让Qwen2进行真正的深度思考
                    enhanced_prompt = f"""请作为深度思考助手，对以下问题进行系统性分析和思考：

问题：{query}

请从以下几个方面进行深度思考：
1. 首先理解问题的核心和本质
2. 分析问题的背景和上下文
3. 从多个角度思考可能的解决方案
4. 评估每个方案的优缺点
5. 给出最终的思考结论

请用清晰、结构化的方式表达你的思考过程。"""
                    
                    print(f"[TreeOfThoughts] 使用LLM进行深度推理: {self.llm_model}")
                    
                    llm_result = capability_manager.invoke_model(
                        model_name=self.llm_model,
                        prompt=enhanced_prompt,
                        max_length=2048,
                        temperature=0.8
                    )
                    
                    # 解析LLM返回的推理结果
                    reasoning_steps = [{
                        "thought": llm_result,
                        "depth": 1,
                        "score": 0.95,
                        "llm_enhanced": True
                    }]
                    
                    best_path = {
                        "thought": llm_result,
                        "depth": 1,
                        "score": 0.95,
                        "llm_enhanced": True
                    }
                    
                    print(f"[TreeOfThoughts] LLM推理完成，结果长度: {len(llm_result)}")
                    
                    return {
                        "reasoning_steps": reasoning_steps,
                        "best_path": best_path,
                        "final_score": 0.95,
                        "llm_reasoning": llm_result,
                        "neural_postprocessing": {
                            "confidence": 0.95,
                            "reasoning_depth": 3
                        }
                    }
            except Exception as e:
                print(f"[TreeOfThoughtsReasoner] LLM推理失败: {str(e)}")
                import traceback
                traceback.print_exc()
        
        # 如果没有LLM模型或LLM推理失败，使用原有的Tree of Thoughts推理
        reasoning_steps = []
        
        # 确定推理深度
        depth = self._estimate_depth(query)
        
        # 生成推理路径
        for i in range(depth):
            thought = self._generate_thought(query, topic, i)
            reasoning_steps.append({
                'thought': thought,
                'depth': i + 1,
                'score': 0.5 + (depth - i) * 0.1,
                'neural_enhanced': True
            })
        
        # 选择最佳路径
        best_path = max(reasoning_steps, key=lambda x: x['score'])
        
        return {
            'reasoning_steps': reasoning_steps,
            'best_path': best_path,
            'final_score': best_path['score'],
            'neural_postprocessing': {
                'confidence': best_path['score'],
                'reasoning_depth': depth
            }
        }
    
    def _estimate_depth(self, query: str) -> int:
        """估计推理深度"""
        complexity_keywords = ['为什么', '分析', '原理', '本质', '深入', '架构', '系统']
        depth = 3
        
        for keyword in complexity_keywords:
            if keyword in query:
                depth += 1
                
        return min(depth, 6)
    
    def _generate_thought(self, query: str, topic: str, depth: int) -> str:
        """生成思考步骤"""
        templates = self.reasoning_templates.get(topic, self.reasoning_templates['general'])
        template_idx = depth % len(templates)
        
        return templates[template_idx].format(topic=topic or query[:20])





class PartnerProfileEvaluator:
    """基于伙伴画像的方案评估器"""
    
    def __init__(self):
        pass
    
    def evaluate_schemes(self, schemes: List[str], partner_profile: Dict[str, Any] = None) -> List[Dict]:
        """评估多个方案，选择最符合伙伴的"""
        partner_profile = partner_profile or {}
        
        # 评估每个方案
        evaluated_schemes = []
        for idx, scheme in enumerate(schemes):
            score = self._calculate_scheme_score(scheme, partner_profile)
            evaluated_schemes.append({
                'scheme': scheme,
                'score': score,
                'rank': idx + 1
            })
        
        # 按分数排序
        evaluated_schemes.sort(key=lambda x: x['score'], reverse=True)
        
        return evaluated_schemes
    
    def _calculate_scheme_score(self, scheme: str, partner_profile: Dict) -> float:
        """计算方案评分"""
        score = 0.7  # 基础分
        
        # 正向词汇加分
        positive_words = ['创新', '实用', '简单', '高效', '友好', '清晰', '价值', '成长']
        for word in positive_words:
            if word in scheme:
                score += 0.05
        
        # 复杂词汇减分
        negative_words = ['复杂', '困难', '昂贵', '危险', '风险']
        for word in negative_words:
            if word in scheme:
                score -= 0.05
        
        return min(score, 1.0)


class RightBrain:
    """右脑 - 深度思维推理引擎"""

    def __init__(self, neural_memory=None, heart_domain=None):
        """
        Args:
            neural_memory: 外部注入的神经元动态记忆（可选，CarbonSiliconController 适配）
            heart_domain: 外部注入的心域瞬时记忆（可选，CarbonSiliconController 适配）
        """
        self.deep_thinking_count = 0
        self.initialized = False

        # ===== CarbonSiliconController 适配器状态 =====
        # 控制器通过 .started / start() / stop() 管理生命周期
        self.started = False
        # 最近一次深度任务交付物缓存（供 get_deep_delivery 读取）
        self._last_deep_delivery = None
        
        # 共享Token系统
        if TOKEN_SYSTEM_AVAILABLE:
            self.tokenizer = get_global_tokenizer()
            self.shared_context = get_global_context()
        else:
            self.tokenizer = None
            self.shared_context = None
        
        # 深度语义Transformer
        self.deep_semantic_model = None
        self.semantic_tokenizer = None
        if DEEP_SEMANTIC_AVAILABLE:
            self._init_deep_semantic_model()
        
        # 推理引擎
        self.tot_reasoner = TreeOfThoughtsReasoner()

        # 深度推理引擎接入点预载（Phase A.4：try-import，Phase B/C实现后自动接入）
        self._load_deep_engines()
        
        # 深度语义引擎（用于真实Transformer联想）
        self.semantic_engine = None
        if DEEP_SEMANTIC_AVAILABLE:
            from elr_sellm.core.deep_semantic_transformer import get_semantic_engine
            self.semantic_engine = get_semantic_engine()
            print("[右脑] 真实Transformer联想引擎已加载")
        
        # 方案评估器
        self.profile_evaluator = PartnerProfileEvaluator()
        
        # 记忆系统（外部注入优先，否则使用全局单例）
        if neural_memory is not None:
            self.neuronal_memory = neural_memory
        elif NEURAL_MEMORY_AVAILABLE:
            self.neuronal_memory = get_neural_memory()
        else:
            self.neuronal_memory = None
        
        if heart_domain is not None:
            self.heart_memory = heart_domain
        elif HEART_DOMAIN_AVAILABLE:
            self.heart_memory = get_heart_domain_memory()
        else:
            self.heart_memory = None
        
        # 神经网络推理
        if NEURAL_REASONING_AVAILABLE:
            self.neural_engine = get_neural_reasoning_engine()
        else:
            self.neural_engine = None
        
        # 并行思考引擎（基于8GB资源限制）
        self.parallel_engine = None
        self.capability_manager = None
        
        # 交付物模板系统
        if TEMPLATE_AVAILABLE:
            self.template_system = get_template_system()
        else:
            self.template_system = None
        
        # ===== 语义包队列 =====
        # 待处理语义包队列（左脑发送的语义任务包）
        self.pending_task_packets = []  # [{'packet': dict, 'timestamp': float, 'id': str}]
        # 是否正在处理语义包
        self.is_processing_packet = False
        # 最大队列长度
        self.max_pending_packets = 5
        # 当前处理的语义包ID
        self.current_packet_id = None
        
        # 内置知识库 - 支持快速匹配和深度推理
        self.knowledge_base = {
            # 核心理念
            "和清寂静": "和清寂静是ELR的核心理念，包含和谐协同、清晰透明、恪守边界、冷静思考四个核心价值，指导碳基与硅基的协同发展",
            "碳硅协同": "碳硅协同是碳基（人类）与硅基（AI）优势互补的协作方式，碳基提供思维锚点、价值定调和架构设计，硅基负责代码实现、逻辑闭环和自动化操作",
            "ELR": "ELR是启蒙灯塔运行时系统（Enlightenment Lighthouse Runtime），基于和清寂静理念构建的碳硅协同智能系统，支持自主学习和持续进化",
            "左脑": "左脑负责快速响应、语义理解、意图识别，是系统的外交官，与用户直接交互",
            "右脑": "右脑负责深度思考、联想推理、Tree of Thoughts推理和交付物生成，是系统的思维大脑",
            "对位法": "对位法是ELR的核心协作方法，指碳基与硅基优势互补，各司其职，碳基提供思维锚点，硅基负责代码实现",
            "根脉模型": "根脉模型是ELR的核心主轴记忆系统，支撑系统长期发展，保存核心价值和架构知识",
            
            # 碳硅协同话题
            "元创力": "《元创力》是一部关于碳硅协同的纪实科幻小说，探索人类与AI共生的未来，其中「异步纪元」章节探讨了AI需要时间思考的重要性",
            "异步纪元": "《元创力》中的重要概念，指AI需要时间进行深度思考，而非实时响应，人类需要学会等待AI的思考过程",
            "接话": "接话是碳硅协同中的重要交互模式，指用户用简短的回应（如「继续说」）鼓励AI继续深入思考",
            "深度思考": "深度思考是指AI进行多轮推理、联想和价值评估的过程，需要时间和资源，但能产生更有价值的输出",
            
            # 书籍和作品话题
            "书籍": "关于书籍的话题，我可以从多个角度来分析：主题思想、艺术手法、技术洞见、现实启示等",
            "小说": "小说是探索人性和未来的重要载体，我可以帮你分析其中的技术预言和哲学思考",
            "科幻": "科幻小说往往能预见技术发展趋势，《元创力》这类纪实科幻更是基于现实技术发展的合理推演",
            
            # 默认回复
            "general": "这是个很有意思的话题！让我从以下几个角度来思考：1）核心概念分析；2）技术实现路径；3）价值和意义；4）未来发展趋势。"
        }
        
        # LLM模型引用
        self.llm_model = None
        
        self.initialized = True
        print("[右脑] 已初始化完成")
    
    def set_llm_model(self, model_id: str):
        """
        设置LLM模型
        
        Args:
            model_id: 模型ID
        """
        self.llm_model = model_id
        
        # 同步设置TreeOfThoughtsReasoner的LLM模型
        if self.tot_reasoner:
            self.tot_reasoner.set_llm_model(model_id)
        
        print(f"[右脑] LLM模型已设置: {model_id}")
    
    def _use_llm_for_reasoning(self, task_packet: Dict[str, Any]) -> Optional[str]:
        """
        使用LLM进行深度推理
        
        Args:
            task_packet: 任务包
            
        Returns:
            推理结果，如果没有LLM模型则返回None
        """
        if not self.llm_model:
            return None
        
        try:
            from elr_sellm.core.capability_manager import get_global_capability_manager
            
            capability_manager = get_global_capability_manager()
            if self.llm_model in capability_manager.model_pool:
                prompt = f"深度推理任务: {task_packet}"
                result = capability_manager.invoke_model(
                    model_name=self.llm_model,
                    prompt=prompt
                )
                return result
        except Exception as e:
            print(f"[右脑] 使用LLM进行深度推理失败: {str(e)}")
        
        return None
    
    def _init_deep_semantic_model(self):
        """初始化深度语义模型"""
        corpus = [
            "和清寂静核心理念",
            "碳基与硅基协同对位",
            "左脑快速响应右脑深度思考",
            "神经元动态记忆涌现灵感",
            "心域瞬时记忆价值评估"
        ]
        self.semantic_tokenizer = ChineseTokenizer()
        self.semantic_tokenizer.build_vocab(corpus)
        self.deep_semantic_model = FullTransformerModel(
            vocab_size=self.semantic_tokenizer.size,
            embed_dim=16,
            layers=2,
            heads=2
        )
    
    def _detect_topic(self, text: str) -> str:
        """检测主题"""
        topic_keywords = {
            'counterpoint': ['对位', '对位法', 'counterpoint'],
            'elr_architecture': ['ELR', '架构', '系统', '根脉'],
            'carbon_silicon': ['碳硅', '协同', '和清', '寂静'],
            'memory': ['记忆', '上下文', '历史'],
            'thinking': ['思考', '思维', '推理', '理解']
        }
        
        text_lower = text.lower()
        for topic, keywords in topic_keywords.items():
            for keyword in keywords:
                if keyword in text_lower:
                    return topic
        return 'general'
    
    def _calculate_complexity(self, text: str) -> float:
        """计算问题复杂度
        
        补全 question_words：同步 LeftBrain.demand_levels['deep'] 触发词，
        确保两端分级一致（LeftBrain 判 deep 的查询，RightBrain 也能算出
        complexity≥0.7 → _run_internal=True → F+.1/L1/L2 全链路触发）。
        """
        length_factor = min(len(text) / 100, 1.0)
        question_words = [
            # 原始 9 个
            '如何', '为什么', '什么', '怎么', '分析', '理解', '原理', '架构', '系统',
            # LeftBrain deep 触发词补全
            '深度', '思考', '设计', '方案', '交付', '帮我',
            '深度思考', '请思考', '认真思考',
            # deliverable 触发词
            '架构设计', '方案开发', '代码编写', '文档撰写',
            # 额外技术复杂度词
            '对比', '比较', '区别', '异同', '优化', '性能', '实现',
        ]
        question_factor = min(len([w for w in question_words if w in text]) / 3, 1.0)
        
        return 0.3 + length_factor * 0.3 + question_factor * 0.4
    
    def _determine_thinking_mode(self, complexity: float) -> str:
        """根据复杂度确定思考模式"""
        if complexity < 0.3:
            return "instant"
        elif complexity < 0.5:
            return "short_think"
        elif complexity < 0.7:
            return "medium_think"
        elif complexity < 0.9:
            return "deep_think"
        else:
            return "profound"
    
    # ============================================================
    # CarbonSiliconController 适配器接口
    # 控制器契约：.started / start() / stop() /
    #           submit_deep_task(user_input, left_response) /
    #           get_deep_delivery(timeout) -> {content, thinking_steps, elapsed_time}
    # ============================================================

    def start(self):
        """启动右脑（当前为同步处理模型，仅置位标志；线程化在后续阶段实现）"""
        self.started = True
        print("[右脑] 深度推理引擎已启动")

    def stop(self):
        """停止右脑"""
        self.started = False
        print("[右脑] 深度推理引擎已停止")

    def submit_deep_task(self, user_input: str, left_response: Dict[str, Any]) -> bool:
        """
        控制器适配器：接收左脑快应结果，提交深度思考任务

        当前实现为同步处理（与控制器串行流程一致）：
        1. 优先从 left_response 中取左脑已构建的标准化任务包
        2. 否则构造最小任务包
        3. 同步调用 process_semantic_task 并缓存交付物

        Args:
            user_input: 用户原始输入
            left_response: 左脑 get_response() 返回的字典
                           （可含 task_packet / demand_level / understanding）

        Returns:
            True 表示任务处理成功，False 表示失败
        """
        try:
            task_packet = None
            if isinstance(left_response, dict):
                task_packet = left_response.get("task_packet")

            if not task_packet:
                # 左脑未提供任务包时，构造最小可用任务包
                task_packet = {
                    "raw_text": user_input,
                    "semantic_label": str(left_response.get("demand_level", "deep"))
                                       if isinstance(left_response, dict) else "deep",
                    "intent_id": f"ctrl_deep_{time.time():.6f}",
                    "emotion_vector": [],
                    "token_ids": [],
                    "context_note": [],
                    "need_deep_reason": True,
                    "scene_context": {}
                }

            result = self.process_semantic_task(task_packet)
            self._last_deep_delivery = result
            return bool(result) and result.get("status") != "error"
        except Exception as e:
            print(f"[右脑] submit_deep_task 处理失败: {e}")
            import traceback
            traceback.print_exc()
            self._last_deep_delivery = None
            return False

    def get_deep_delivery(self, timeout: float = 30.0) -> Optional[Dict[str, Any]]:
        """
        控制器适配器：获取深度思考交付物

        Returns:
            {
                "content": str,            # 深度交付文本
                "thinking_steps": [        # 思考步骤（供控制器可视化）
                    {"name": str, "description": str}, ...
                ],
                "elapsed_time": float,
                "status": str
            }
            无结果时返回 None
        """
        result = self._last_deep_delivery
        if not result:
            return None

        return {
            "content": result.get("final_response", ""),
            "thinking_steps": self._extract_thinking_steps(result),
            "elapsed_time": result.get("processing_time", 0.0),
            "status": result.get("status", "unknown")
        }

    def _extract_thinking_steps(self, result: Dict[str, Any]) -> List[Dict[str, str]]:
        """从右脑处理结果中提取结构化思考步骤（供控制器 display_thinking_process）"""
        steps = []
        deep_reasoning = result.get("deep_reasoning") or {}
        tot_result = deep_reasoning.get("tot_result") or {}
        raw_steps = tot_result.get("reasoning_steps") or []

        for i, step in enumerate(raw_steps, 1):
            if isinstance(step, dict):
                thought = step.get("thought") or step.get("step") or f"思考步骤{i}"
                description = step.get("reasoning") or step.get("content") or str(thought)
                steps.append({
                    "name": str(thought)[:80],
                    "description": str(description)[:300]
                })
            else:
                steps.append({
                    "name": f"思考步骤{i}",
                    "description": str(step)[:300]
                })

        # 兜底：无推理步骤时，至少给出思考计划信息
        if not steps:
            plan = result.get("thinking_plan") or {}
            steps.append({
                "name": "深度推理",
                "description": f"思考模式: {plan.get('thinking_mode', 'deep_think')}, "
                               f"复杂度: {plan.get('complexity', 'N/A')}"
            })

        return steps

    def sync_result(self, result_summary: str):
        """接收左脑同步的简单结果（仅记录日志）"""
        print(f"[右脑] [同步日志] {result_summary}")
    
    def learn_from_qwen_teacher(self, learning_packet: Dict[str, Any]):
        """
        从Qwen老师学习知识（知识蒸馏）
        
        Args:
            learning_packet: 学习任务包
                {
                    'type': 'knowledge_distillation',
                    'source': 'qwen_teacher',
                    'content': {
                        'qwen_intent': '',
                        'dialogue_strategy': '',
                        'response_style': '',
                        'learning_suggestion': '',
                        'suggested_response': '',
                        'learning_topic': '',
                        'knowledge_mastery': ''
                    },
                    'timestamp': float
                }
        """
        print("\n[右脑] ===== 接收Qwen老师指导（知识蒸馏）=====")
        
        content = learning_packet.get('content', {})
        topic = content.get('learning_topic', '未知主题')
        
        print(f"[右脑] 学习主题: {topic}")
        print(f"[右脑] 知识掌握度: {content.get('knowledge_mastery', '未知')}")
        
        # 输出详细学习内容（研发版本）
        print("\n[右脑] Qwen老师指导详情:")
        print("-" * 60)
        if content.get('dialogue_strategy'):
            print(f"【对话策略】{content['dialogue_strategy']}")
        if content.get('response_style'):
            print(f"【回应风格】{content['response_style']}")
        if content.get('learning_suggestion'):
            print(f"【学习建议】{content['learning_suggestion']}")
        if content.get('suggested_response'):
            print(f"【建议回复】{content['suggested_response']}")
        if content.get('qwen_intent'):
            print(f"\n【完整意图理解】\n{content['qwen_intent']}")
        print("-" * 60)
        
        # 将学习内容存储到记忆系统
        if self.neuronal_memory:
            learning_content = f"""Qwen老师指导 - {topic}
            
对话策略: {content.get('dialogue_strategy', '无')}
回应风格: {content.get('response_style', '无')}
学习建议: {content.get('learning_suggestion', '无')}
建议回复: {content.get('suggested_response', '无')}
完整指导: {content.get('qwen_intent', '无')[:200]}..."""
            
            try:
                # 存储到记忆系统
                if hasattr(self.neuronal_memory, 'add_knowledge'):
                    self.neuronal_memory.add_knowledge(learning_content)
                print(f"[右脑] Qwen老师的指导已存入记忆系统")
            except Exception as e:
                print(f"[右脑] 存储学习内容失败: {e}")
        
        print("[右脑] 知识蒸馏学习完成！")
    
    def submit_task_packet(self, task_packet: Dict[str, Any]) -> Dict[str, Any]:
        """
        提交语义任务包到队列（线程安全）
        
        Args:
            task_packet: 标准化任务包
            
        Returns:
            提交结果
        """
        packet_id = task_packet.get('intent_id', f"packet_{time.time():.6f}")
        
        # 如果正在处理，加入队列
        if self.is_processing_packet:
            if len(self.pending_task_packets) >= self.max_pending_packets:
                print(f"[右脑] 语义包队列已满，拒绝接收")
                return {
                    "status": "queue_full",
                    "message": "语义包队列已满，请等待当前任务处理完成",
                    "packet_id": packet_id
                }
            
            self.pending_task_packets.append({
                'packet': task_packet,
                'timestamp': time.time(),
                'id': packet_id
            })
            
            queue_position = len(self.pending_task_packets)
            print(f"[右脑] 语义包已加入队列，ID: {packet_id}, 位置: {queue_position}")
            return {
                "status": "queued",
                "message": f"语义包已加入队列，当前位置: {queue_position}",
                "packet_id": packet_id,
                "queue_position": queue_position
            }
        
        # 否则直接处理
        return self.process_semantic_task(task_packet)
    
    def process_semantic_task(self, task_packet: Dict[str, Any]) -> Dict[str, Any]:
        """
        处理左脑转发的标准化语义任务包（主入口）
        
        Args:
            task_packet: 标准化任务包
                {
                    "raw_text": "用户原始对话内容",
                    "semantic_label": "日常闲聊/知识查询/...",
                    "intent_id": "...",
                    "emotion_vector": [...],
                    "token_ids": [...],
                    "context_note": ["..."],
                    "need_deep_reason": true/false,
                    "scene_context": {...}
                }
        """
        start_time = time.time()
        
        # 标记正在处理
        self.is_processing_packet = True
        self.current_packet_id = task_packet.get('intent_id', f"packet_{time.time():.6f}")
        
        try:
            self.deep_thinking_count += 1
            
            raw_text = task_packet.get("raw_text", "")
            semantic_label = task_packet.get("semantic_label", "日常闲聊")
            context_note = task_packet.get("context_note", [])
            
            print("\n[右脑] ===== 接收语义任务包 =====")
            print(f"[右脑] 语义包ID: {self.current_packet_id}")
            print(f"[右脑] 语义标签: {semantic_label}")
            if context_note:
                print(f"[右脑] 上下文注释: {context_note}")
            
            # 研发版本：输出Qwen意图理解内容进行比对
            qwen_intent = task_packet.get("qwen_intent_understanding", "")
            if qwen_intent:
                print("\n[右脑] ===== Qwen意图理解内容（研发调试）=====")
                print("-" * 60)
                print(qwen_intent[:800] + ("..." if len(qwen_intent) > 800 else ""))
                print("-" * 60)
                
            # 输出知识蒸馏学习相关信息
            knowledge_mastery = task_packet.get("knowledge_mastery", "mastered")
            need_distillation = task_packet.get("need_knowledge_distillation", False)
            learning_topic = task_packet.get("learning_topic", "")
            learning_direction = task_packet.get("learning_direction", "none")
            
            print(f"\n[右脑] 知识掌握度: {knowledge_mastery}")
            print(f"[右脑] 需要知识蒸馏: {'是' if need_distillation else '否'}")
            if need_distillation:
                print(f"[右脑] 学习主题: {learning_topic}")
            print(f"[右脑] 学习方向: {learning_direction}")
            
            # ========== 阶段1：Token驱动的输入处理 ==========
            print("\n[右脑] 阶段1：Token驱动的输入处理")
            token_result = self._stage1_token_processing(raw_text)
            
            # ========== 阶段2：多轮上下文Token维护 ==========
            print("\n[右脑] 阶段2：多轮上下文Token维护")
            context_result = self._stage2_context_maintenance(raw_text, token_result.get("topic", "general"))
            
            # ========== 阶段3：思考安排 ==========
            print("\n[右脑] 阶段3：思考安排")
            thinking_plan = self._stage3_thinking_planning(raw_text)
            
            # ========== 阶段4：深度推理 + 联想与灵感涌现 ==========
            print("\n[右脑] 阶段4：深度推理")
            reasoning_result = self._stage4_deep_reasoning(raw_text, token_result, thinking_plan)
            
            # ========== 阶段5：交付物生成 + 方案评估 ==========
            print("\n[右脑] 阶段5：交付物生成")
            deliverable_result = self._stage5_deliverable_generation(
                raw_text, 
                token_result.get("topic", "general"),
                reasoning_result
            )
            
            # ========== 阶段6：价值评估 ==========
            print("\n[右脑] 阶段6：价值评估")
            value_assessment = self._stage6_value_evaluation(
                deliverable_result.get("final_response", ""),
                deep_reasoning=reasoning_result,
                deliverable=deliverable_result,
                raw_text=raw_text)
            
            final_response = deliverable_result.get("final_response", "")
            final_response = self._enhance_response_with_disclaimer(final_response, deliverable_result)
            
            # 更新共享记忆
            if self.shared_context:
                try:
                    self.shared_context.add_interaction(raw_text, final_response, "deep_thinking")
                except Exception as e:
                    print(f"[右脑] 更新共享记忆出错: {e}")
            
            print("[右脑] ===== 深度推理完成 =====")
            
            return {
                "status": "success",
                "raw_text": raw_text,
                "semantic_label": semantic_label,
                "topic": token_result.get("topic", "general"),
                "thinking_plan": thinking_plan,
                "deep_reasoning": reasoning_result,
                "deliverable": deliverable_result,
                "value_assessment": value_assessment,
                "final_response": final_response,
                "processing_time": time.time() - start_time
            }
            
        except Exception as e:
            print(f"[右脑] 处理出错: {e}")
            import traceback
            traceback.print_exc()
            return {
                "status": "error",
                "raw_text": raw_text,
                "error": str(e),
                "final_response": "思考过程中遇到了问题，但我会继续努力！",
                "processing_time": time.time() - start_time
            }
        finally:
            # 标记处理完成
            self.is_processing_packet = False
            self.current_packet_id = None
            # 处理待处理队列中的下一个语义包
            self._process_pending_packets()
    
    def _process_pending_packets(self):
        """处理待处理语义包队列"""
        if not self.pending_task_packets:
            return
        
        # 检查是否正在处理
        if self.is_processing_packet:
            print(f"[右脑] 正在处理语义包，等待完成后处理队列...")
            return
        
        print(f"\n[右脑] 处理待处理语义包队列，队列长度: {len(self.pending_task_packets)}")
        
        # 按时间顺序处理
        self.pending_task_packets.sort(key=lambda x: x['timestamp'])
        
        # 取出第一个待处理的语义包
        pending_item = self.pending_task_packets.pop(0)
        pending_packet = pending_item['packet']
        packet_id = pending_item['id']
        
        print(f"[右脑] 处理队列中的语义包，ID: {packet_id}")
        
        # 递归调用处理
        result = self.process_semantic_task(pending_packet)
        print(f"[右脑] 队列语义包处理完成，状态: {result.get('status', 'unknown')}")
    
    def _stage1_token_processing(self, raw_text: str) -> Dict[str, Any]:
        """阶段1：Token驱动的输入处理"""
        topic = self._detect_topic(raw_text)
        
        # 真实神经网络分析（如果可用）
        neural_analysis = {}
        if self.neural_engine:
            try:
                neural_analysis = self.neural_engine.reason(raw_text)
                task_type = neural_analysis.get("task_category", "IDEA_EXCHANGE")
                sentiment = neural_analysis.get("sentiment_type", "NEUTRAL")
                priority = neural_analysis.get("priority_level", "NORMAL")
                print(f"[右脑] 真实神经网络分析: 任务={task_type}, 情感={sentiment}, 优先级={priority}")
            except Exception as e:
                print(f"[右脑] 神经网络分析跳过: {e}")
        
        token_count = len(raw_text) if raw_text else 0
        print(f"[右脑] Token序列分析: 输入 {token_count} tokens, 主题: {topic}")
        
        return {
            "topic": topic,
            "token_count": token_count,
            "neural_analysis": neural_analysis
        }
    
    def _stage2_context_maintenance(self, raw_text: str, topic: str) -> Dict[str, Any]:
        """阶段2：多轮上下文Token维护"""
        history_count = 0
        if self.shared_context:
            try:
                history = self.shared_context.get_conversation_history(25)
                history_count = len(history)
            except:
                pass
        
        relevant_count = min(history_count, 7)
        total_tokens = len(raw_text) * 3 + history_count * 20
        
        print(f"[右脑] 总历史轮次: {history_count}, 相关轮次: {relevant_count}, 多轮Token: {total_tokens}")
        
        return {
            "total_history": history_count,
            "relevant_history": relevant_count,
            "total_tokens": total_tokens
        }
    
    def _stage3_thinking_planning(self, raw_text: str) -> Dict[str, Any]:
        """阶段3：思考安排"""
        complexity = self._calculate_complexity(raw_text)
        thinking_mode = self._determine_thinking_mode(complexity)
        
        print(f"[右脑] 思考安排: 复杂度={complexity:.2f}, 模式={thinking_mode}")
        
        return {
            "complexity": complexity,
            "thinking_mode": thinking_mode
        }
    
    # ============================================================
    # 深度推理引擎接入点（Phase A.4 预埋，Phase B/C 按契约实现后自动接入）
    #
    # 五大子引擎接入契约（统一数据结构见 deep_reasoning_abstractions.py）：
    #   L1 rule_extraction: deep_reasoning_rule_extraction.RuleExtractionPipeline
    #      extract(text: str) -> List[Rule]
    #   L2 causal_head: deep_reasoning_causal_head.CausalReasoningHead
    #      reason(text: str, facts: dict = None) -> Dict  # {conclusions, trace, confidence}
    #   L2 simulation: deep_reasoning_simulation.InnerSimulationEngine
    #      run_simulation(domain: str, steps: int = 10) -> Dict
    #   L3 tot_coordinator: deep_reasoning_tot_coordinator.ToTSearchCoordinator
    #      search(query: str, topic: str) -> Dict  # 兼容 tot_result 消费格式
    #   S5 coherence_head: deep_reasoning_coherence_head.CoherenceHead
    #      check(content: str, context: dict = None) -> Dict  # {passed, issues, severity_max}
    #
    # 接入策略（决策D-02）：try-import 不可用时跳过；引擎异常自动回退现有链路；
    # 每次成功调用计数（引擎真实覆盖率埋点）。
    # ============================================================

    DEEP_ENGINE_SPECS = {
        "rule_extraction": ("elr_sellm.core_dev.deep_reasoning_rule_extraction", "RuleExtractionPipeline"),
        "causal_head": ("elr_sellm.core_dev.deep_reasoning_causal_head", "CausalReasoningHead"),
        "simulation": ("elr_sellm.core_dev.deep_reasoning_simulation", "InnerSimulationEngine"),
        "tot_coordinator": ("elr_sellm.core_dev.deep_reasoning_tot_coordinator", "ToTSearchCoordinator"),
        "coherence_head": ("elr_sellm.core_dev.deep_reasoning_coherence_head", "CoherenceHead"),
    }

    def _load_deep_engines(self):
        """try-import 预载5大深度推理引擎；未装载保持None，走现有内置链路"""
        self.deep_engines = {name: None for name in self.DEEP_ENGINE_SPECS}
        self.deep_engine_call_counts = {name: 0 for name in self.DEEP_ENGINE_SPECS}

        loaded = []
        for name, (module_name, class_name) in self.DEEP_ENGINE_SPECS.items():
            try:
                module = __import__(module_name, fromlist=[class_name])
                engine_cls = getattr(module, class_name)
                self.deep_engines[name] = engine_cls()
                loaded.append(name)
            except (ImportError, OSError):
                pass  # 引擎尚未实现（Phase B/C），正常降级
            except Exception as e:
                print(f"[右脑] 引擎 {name} 初始化异常已跳过: {e}")

        # L3 ToT协调器：接入 TreeOfThoughtsReasoner 外壳（A.3 预留接口）
        if self.deep_engines["tot_coordinator"]:
            self.tot_reasoner.set_reasoning_engine(self.deep_engines["tot_coordinator"])

        # C++.1：ToT 真树搜索——注入因果头供 forward/backward 链扩展分支
        if self.deep_engines["tot_coordinator"] and self.deep_engines["causal_head"]:
            try:
                self.deep_engines["tot_coordinator"].attach_causal_head(
                    self.deep_engines["causal_head"])
            except Exception:
                pass  # 鸭子类型注入失败不阻断

        # B.4 因果推演管线（编排层，非5引擎槽位）：整合 B.1因果头/B.2仿真/B.3抽取
        self.causal_pipeline = None
        try:
            from elr_sellm.core_dev.deep_reasoning_causal_pipeline import CausalPipeline
            self.causal_pipeline = CausalPipeline()
        except (ImportError, OSError):
            pass  # B.4 未落地时正常降级

        # D.1 规则库持久化层（支撑组件，非5引擎槽位）：规则跨会话落盘/加载
        self.rule_store = None
        try:
            from elr_sellm.core_dev.deep_reasoning_rule_store import RuleStore
            self.rule_store = RuleStore()
        except (ImportError, OSError):
            pass  # D.1 未落地时正常降级

        # D.2 规则演化管理器（编排组件，非5引擎槽位）：裁决落地+三路证据反馈+演化日志
        self.rule_evolution = None
        try:
            from elr_sellm.core_dev.deep_reasoning_rule_evolution import RuleEvolutionManager
            self.rule_evolution = RuleEvolutionManager()
        except (ImportError, OSError):
            pass  # D.2 未落地时正常降级

        # E.2 神经种子适配器持久化层（支撑组件，非5引擎槽位）：LoRA适配器跨会话落盘/加载
        self.neural_store = None
        self.neural_adapter = None
        try:
            from elr_sellm.core_dev.neural_weight_store import NeuralStore
            self.neural_store = NeuralStore()
            # 启动加载跨会话适配器（此时种子基座可能尚未就位，先不做 sha 绑定校验；
            #  E.3 种子加载时会用 base_path 复验，错配即丢弃）
            adapter_result = self.neural_store.load()
            if adapter_result.get("loaded"):
                self.neural_adapter = adapter_result
                print(f"[右脑][E.2] 跨会话神经适配器加载: {adapter_result['param_count']}参数"
                      f"（训练{adapter_result['meta'].get('train_steps', 0)}步，"
                      f"note={self.neural_store.last_load_note}）")
        except (ImportError, OSError):
            pass  # E.2 未落地时正常降级
        except Exception as e:
            print(f"[右脑][E.2] 神经适配器加载降级: {e}")

        # E.3 端侧微学习闭环（编排组件，非5引擎槽位）：经验池+偏好适配器+节流微步训练
        self.neural_growth = None
        try:
            from elr_sellm.core_dev.neural_growth import NeuralGrowthManager
            self.neural_growth = NeuralGrowthManager(store=self.neural_store)
            _gs = self.neural_growth.get_summary()
            if _gs.get("experience_total", 0) > 0:
                print(f"[右脑][E.3] 神经生长记忆加载: 经验{_gs['experience_total']}条"
                      f"（正{_gs['experience_positive']}/负{_gs['experience_negative']}），"
                      f"后端={_gs['backend']}，适配器note={_gs['adapter_load_note']}")
        except (ImportError, OSError):
            pass  # E.3 未落地/numpy 缺失时正常降级（no_backend）
        except Exception as e:
            print(f"[右脑][E.3] 神经生长管理器初始化降级: {e}")

        # C.3-b 右脑→左脑规则回写通道（支撑组件，非5引擎槽位）：
        # 高置信规则（conf≥0.9 且验证≥5次）回写左脑 semantic_map 锚点
        self.rule_writeback = None
        self._writeback_receiver = None
        try:
            from elr_sellm.core_dev.rule_writeback_bridge import RuleWritebackBridge
            self.rule_writeback = RuleWritebackBridge()
            # 默认接收端：左脑增强语义建构引擎全局单例（鸭子类型，缺失即降级）
            try:
                from elr_sellm.core_dev.semantic_construction_engine import (
                    get_global_construction_engine)
                _recv = get_global_construction_engine()
                if _recv is not None and hasattr(_recv, "register_rule_anchor"):
                    self._writeback_receiver = _recv
            except (ImportError, OSError):
                pass  # 左脑引擎不可用：回写候选随交付物报告返回
        except (ImportError, OSError):
            pass  # C.3-b 未落地时正常降级
        except Exception as e:
            print(f"[右脑][C.3] 规则回写通道初始化降级: {e}")

        # C.4 语义↔规则双图联动（支撑组件，非5引擎槽位）：
        # 规则依赖边→邻域 operation_shared 边；强共现词对→抽取提示；词置信→规则联动
        self.dual_graph_linker = None
        try:
            from elr_sellm.core_dev.dual_graph_linker import DualGraphLinker
            _nm = None
            try:
                from elr_sellm.core_dev.semantic_construction_engine import (
                    get_global_construction_engine)
                _eng = get_global_construction_engine()
                _nm = getattr(_eng, "neighborhood_manager", None)
            except (ImportError, OSError):
                pass
            self.dual_graph_linker = DualGraphLinker(neighborhood=_nm)
        except (ImportError, OSError):
            pass  # C.4 未落地时正常降级
        except Exception as e:
            print(f"[右脑][C.4] 双图联动初始化降级: {e}")

        # 断奶推理强度调节（架构报告 §5.1 方向A）：读左脑断奶阶段，调节右脑
        # 内源引擎触发闸与外部 LLM 回退许可（full_external/hybrid 放开、pure_internal 禁 LLM）
        self.weaning_governor = None
        try:
            from elr_sellm.core_dev.weaning_governor import WeaningGovernor
            _wm = None
            try:
                from elr_sellm.core_dev.semantic_construction_engine import (
                    get_global_construction_engine)
                _wm = getattr(get_global_construction_engine(),
                              "weaning_monitor", None)
            except (ImportError, OSError):
                pass  # 左脑引擎不可用：governor 以 hybrid 兜底（=右脑现状）
            self.weaning_governor = WeaningGovernor(monitor=_wm)
        except (ImportError, OSError):
            pass  # 调节器未落地时正常降级
        except Exception as e:
            print(f"[右脑][断奶] 推理强度调节器初始化降级: {e}")

        # ESRA 内源退让与前进调度（卷宗 3.6，影子模式）：非槽位策略层，
        # 只观测决策不改道推理；惰性挂载失败静默降级为 None（=右脑现状）
        self.esra = None
        try:
            from elr_sellm.core_dev.esra_controller import ESRAController
            from elr_sellm.core_dev.esra_modules import create_default_modules
            from elr_sellm.core_dev.esra_protocol_store import ESRAProtocolStore
            import os as _os
            _esra_dir = _os.path.join(
                _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))),
                "data", "esra")
            self.esra = ESRAController(
                modules=create_default_modules(),
                protocol_store=ESRAProtocolStore(
                    path=_os.path.join(_esra_dir, "protocol_store.json")),
                handoff_path=_os.path.join(_esra_dir, "handoff_log.jsonl"),
                weaning_governor=self.weaning_governor)
        except (ImportError, OSError):
            pass  # ESRA 组件未落地时正常降级
        except Exception as e:
            print(f"[右脑][ESRA] 调度器初始化降级: {e}")

        # C.5 可携带摘要（架构报告 §5.3 跨会话连续性）：规则图快照+推理态+自洽画像
        # 随会话生成 YAML 摘要，下次启动加载恢复 RuleGraph
        self.portable_summary = None
        try:
            from elr_sellm.core_dev.portable_summary import PortableSummaryGenerator
            _ps_eng = None
            _ps_wm = None
            _ps_nm = None
            try:
                from elr_sellm.core_dev.semantic_construction_engine import (
                    get_global_construction_engine)
                _ps_eng = get_global_construction_engine()
                _ps_wm = getattr(_ps_eng, "weaning_monitor", None)
                _ps_nm = getattr(_ps_eng, "neighborhood_manager", None)
            except (ImportError, OSError):
                pass
            _ps_head = self.deep_engines.get("causal_head")
            _ps_rg = getattr(_ps_head, "rule_graph", None)
            self.portable_summary = PortableSummaryGenerator(
                engine=_ps_eng, weaning_monitor=_ps_wm,
                neighborhood_manager=_ps_nm,
                rule_graph=_ps_rg, causal_head=_ps_head)
        except (ImportError, OSError):
            pass  # 摘要组件未落地时正常降级
        except Exception as e:
            print(f"[右脑][C.5] 可携带摘要初始化降级: {e}")

        # F+.2 兑现反馈桥：右脑质检/兑现信号回流左脑 FulfillmentTracker
        # （CRITICAL→record_failure 负奖励；NONE/MINOR→record_success 内源兑现）。
        # tracker 由桥内经全局工厂懒获取，左脑不可用时自动 no_tracker 降级。
        self.fulfillment_feedback = None
        try:
            from elr_sellm.core_dev.fulfillment_feedback_bridge import (
                FulfillmentFeedbackBridge)
            self.fulfillment_feedback = FulfillmentFeedbackBridge()
        except (ImportError, OSError):
            pass  # 反馈桥未落地时正常降级
        except Exception as e:
            print(f"[右脑][F+.2] 兑现反馈桥初始化降级: {e}")

        # F+.3 外部LLM依赖计量器：逐轮累计右脑深度推理的 LLM 调用频率/产物采纳率，
        # 鸭子推送左脑 WeaningMonitor（补断奶观测口径，不改阶段判定）。
        # monitor 由计量器内经全局工厂懒获取，左脑不可用时自动 no_monitor 降级。
        self.llm_meter = None
        try:
            from elr_sellm.core_dev.llm_dependency_meter import LLMDependencyMeter
            self.llm_meter = LLMDependencyMeter()
        except (ImportError, OSError):
            pass  # 计量器未落地时正常降级
        except Exception as e:
            print(f"[右脑][F+.3] LLM依赖计量器初始化降级: {e}")

        # C+.1 左脑→右脑语义种子桥（架构报告 §5.1 方向A）：
        # 左脑 solidified 语词（置信>0.8且验证>10）→ RELATION 种子规则入因果头图；
        # 本轮话语出现的语词 → forward_chain 初始事实。左脑引擎由桥内全局工厂
        # 懒获取，左脑不可用时 no_engine 静默降级，不阻断主链路。
        self.semantic_seed_bridge = None
        try:
            from elr_sellm.core_dev.semantic_seed_bridge import SemanticSeedBridge
            self.semantic_seed_bridge = SemanticSeedBridge()
        except (ImportError, OSError):
            pass  # 种子桥未落地时正常降级
        except Exception as e:
            print(f"[右脑][C+.1] 语义种子桥初始化降级: {e}")

        # F+.1 联网参考通道（SearchAdapter → Edge-RAG）：
        # 外部事实补充（不直接采信，必须走 L1 抽取+L2 因果管线消化）。
        # 懒初始化：Edge-RAG 未启动时自动降级 echo（无行为差异）。
        self.search_adapter = None
        try:
            from elr_sellm.core_dev.search_adapter import SearchAdapter
            self.search_adapter = SearchAdapter(backend="elr_edge_rag", timeout=8)
            print("[右脑][F+.1] SearchAdapter 已接入 elr_edge_rag backend")
        except (ImportError, OSError):
            pass  # SearchAdapter 未落地：正常降级，走纯内源推理
        except Exception as e:
            print(f"[右脑][F+.1] SearchAdapter 初始化降级: {e}")

        # N1 内源神经网络 ENN（MoE 五专家骨架，不依赖任何外部能力模型）：
        # 懒加载（首次推理才构建网络，挂载零成本）；无 torch/初始化失败降级 None。
        # N1 阶段不接入 S4 决策（N5 才改神经优先+符号验证），挂载行为零差异。
        self.enn = None
        try:
            from elr_sellm.core_dev.endogenous_neural_network import ENNManager
            self.enn = ENNManager()
        except (ImportError, OSError):
            pass  # ENN 未落地/torch 缺失：正常降级
        except Exception as e:
            print(f"[右脑][N1] 内源神经网络初始化降级: {e}")

        # N5a 神经优先规则排序器（依赖 N1 ENN）：
        # try-import + 懒加载；ENN 不可用时降级，不阻塞 S4 主决策管道（零行为差异）
        self.neural_prioritizer = None
        if self.enn is not None:
            try:
                from elr_sellm.core_dev.neural_rule_prioritizer import (
                    NeuralRulePrioritizer,
                )
                self.neural_prioritizer = NeuralRulePrioritizer(
                    enn_manager=self.enn)
            except (ImportError, OSError):
                pass
            except Exception as e:
                print(f"[右脑][N5a] 神经优先排序器初始化降级: {e}")

        # D.2 启动加载：把跨会话规则库合并灌入因果头规则图（ID/formal 双去重，保留演化置信度）
        if self.rule_store and self.rule_evolution and self.deep_engines.get("causal_head") is not None:
            try:
                head_graph = getattr(self.deep_engines["causal_head"], "rule_graph", None)
                loaded_graph = self.rule_store.load()
                if head_graph is not None and loaded_graph is not None and len(loaded_graph.rules) > 0:
                    merge_stats = self.rule_evolution.merge_loaded_graph(head_graph, loaded_graph)
                    if merge_stats.get("merged"):
                        print(f"[右脑][D.2] 跨会话规则库加载: 合并{merge_stats['merged']}条"
                              f"（去重{merge_stats['skipped_dup']}条，载入note={self.rule_store.last_load_note}）")
            except Exception as e:
                print(f"[右脑][D.2] 规则库加载降级: {e}")

        if loaded:
            print(f"[右脑] 深度推理引擎已接入: {', '.join(loaded)}")
        else:
            print("[右脑] 深度推理引擎未装载（Phase B/C实现后自动接入），使用内置链路")

    def attach_rule_writeback_receiver(self, receiver) -> None:
        """
        C.3-b：显式注入/清除（传 None）规则回写接收端（左脑语义建构引擎）。
        测试注入 mock 或控制器接线用；默认接收端在 _load_deep_engines 已自动挂载。
        """
        self._writeback_receiver = receiver
        if self.rule_writeback is not None:
            self.rule_writeback.attach_receiver(receiver)

    # ============================================================
    # 桥接 1/2 辅助方法（F+.1 知识内化闭环）
    # ============================================================

    @staticmethod
    def _crystallize_candidates(candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        桥接 1：搜索候选结晶——自由文本 snippet → 结构化事实包。

        对每个候选：
          1. jieba 分词（延迟导入，无 jieba 时退化为空格 split）
          2. 用 DOMAIN_KEYWORDS 做实体 + 域匹配（复用 interactive_learning 关键词表）
          3. 产出 {entities, domains, keywords} 结构化字段
          4. relations 暂用启发式猜测（包含→支持→反对 三档），未来接 L1 RuleExtraction 升级

        Returns: 与输入一一对应的增强候选列表，每个 dict 新增 entities/domains/keywords/relations
        """
        # 延迟导入 jieba + DOMAIN_KEYWORDS（两者缺失都只降级不报错）
        _jieba = None
        try:
            import jieba as _jieba_mod
            _jieba = _jieba_mod
        except ImportError:
            pass

        _DOMAIN_KEYWORDS: Dict[str, List[str]] = {}
        try:
            from elr_sellm.core_dev.interactive_learning import DOMAIN_KEYWORDS as _DK
            _DOMAIN_KEYWORDS = _DK
        except (ImportError, OSError):
            # 兜底：硬编码 5 域最小关键词集（与 interactive_learning 同）
            _DOMAIN_KEYWORDS = {
                "math": ["+", "-", "*", "/", "=", "方程", "函数", "公式", "根", "系数"],
                "physics": ["力", "速度", "能量", "质量", "光", "波", "牛顿", "加速度"],
                "economy": ["市场", "价格", "需求", "供给", "经济", "成本", "增长"],
                "logic": ["因为", "所以", "如果", "则", "逻辑", "推理", "证明", "蕴含"],
                "social": ["社会", "文化", "群体", "个人", "关系", "教育", "心理"],
            }

        crystallized: List[Dict[str, Any]] = []
        for c in candidates:
            snippet = c.get("snippet", "") or ""
            if not snippet:
                crystallized.append({
                    "text": "", "source": c.get("source", "unknown"),
                    "url": c.get("url", ""), "trust": c.get("source_trust", 0.5),
                    "entities": [], "domains": [], "keywords": [],
                })
                continue

            # jieba 分词 → keywords 提取
            if _jieba is not None:
                _words = [w.strip() for w in _jieba.lcut(snippet) if w.strip() and len(w.strip()) > 1]
            else:
                _words = [w.strip() for w in snippet.replace("，", " ").replace(",", " ").split()
                          if w.strip() and len(w.strip()) > 1]

            # 域 × 关键词 匹配
            entities: List[Tuple[str, str]] = []  # [(keyword, domain), ...]
            domains: List[str] = []
            for domain, kws in _DOMAIN_KEYWORDS.items():
                for kw in kws:
                    if kw in snippet:
                        entities.append((kw, domain))
                        if domain not in domains:
                            domains.append(domain)

            crystallized.append({
                "text": snippet[:300],
                "source": c.get("source", "unknown"),
                "url": c.get("url", ""),
                "trust": c.get("source_trust", 0.5),
                "entities": entities,
                "domains": domains,
                "keywords": sorted(set(_words))[:15],  # 去重 + 上限
            })

        return crystallized

    def _feedback_to_edge_rag(self, head_graph: Any,
                              transitions: List[Dict[str, Any]]) -> None:
        """
        桥接 2：固化规则回流 Edge-RAG（知识复利闭环）。

        promoted 层规则（conf≥0.9 且 verification_count≥阈值）反向灌回
        Edge-RAG Whoosh 索引 → 未来搜索命中时已验证规则自然返回。

        降级保护：Edge-RAG 离线 → 静默跳过（不报错、不阻断 D.2 主链路）。
        仅回流 promoted 规则，active/dormant/archive 层不灌。

        Args:
            head_graph: causal_head.rule_graph（含 promoted 层规则）
            transitions: evolve 返回的层转移记录 [{"from":"active","to":"promoted",...}]
        """
        if head_graph is None or self.search_adapter is None:
            return

        # 只回流刚 promoted 的规则（from=active → to=promoted）
        _promoted_ids = set()
        for t in transitions or []:
            if t.get("to") == "promoted" and t.get("rule_id"):
                _promoted_ids.add(t["rule_id"])

        if not _promoted_ids:
            # 没有刚 promoted 的，但 graph 可能已有 promoted 层规则
            rules_iter = getattr(head_graph, "rules", None)
            if rules_iter is None:
                return
        else:
            # 从 graph.rules 里捞 promoted 层规则
            rules_iter = getattr(head_graph, "rules", None)
            if rules_iter is None:
                return

        # 构造 Edge-RAG chunks
        try:
            import urllib.request as _ur
            import json as _json

            chunks = []
            for rule in rules_iter.values() if isinstance(rules_iter, dict) else rules_iter:
                rid = getattr(rule, "id", "") or getattr(rule, "rule_id", "")
                # layer 存在 rule.metadata["lifecycle"] 里
                _meta = getattr(rule, "metadata", None) or {}
                layer = ""
                if isinstance(_meta, dict):
                    layer = _meta.get("lifecycle", "") or ""
                # 只回流 promoted 层
                if layer != "promoted":
                    continue
                # 或刚 promoted 转移
                if _promoted_ids and rid not in _promoted_ids:
                    continue

                formal = getattr(rule, "formal_expression", "") or ""
                confidence = float(getattr(rule, "confidence", 0.0) or 0.0)
                vc = int(getattr(rule, "verification_count", 0) or 0)
                source_url = getattr(rule, "source_url", "") or f"rule://{rid}"

                chunks.append({
                    "text": formal or f"[规则{rid}] conf={confidence:.2f}",
                    "source_url": source_url,
                    "source_title": f"[已验证规则] conf={confidence:.2f} vc={vc}",
                    "domain_authority": min(0.95, 0.5 + confidence * 0.5),  # 0.5~0.95
                })

            if not chunks:
                return

            payload = _json.dumps({"chunks": chunks}).encode()
            # Edge-RAG 默认端口 8089，直接调 inject 端点
            _edge_url = "http://127.0.0.1:8089/api/v1/_debug/inject"
            req = _ur.Request(_edge_url, data=payload,
                              headers={"Content-Type": "application/json"})
            resp = _ur.urlopen(req, timeout=3)
            result = _json.loads(resp.read())
            if result.get("ok"):
                print(f"[右脑][桥接2] {len(chunks)}条固化规则已回流Edge-RAG索引"
                      f"（知识复利 +{len(chunks)}条）")
            else:
                print(f"[右脑][桥接2] Edge-RAG回流拒绝: {result}")
        except Exception as e:
            # Edge-RAG 离线/超时/异常 → 静默降级，不阻塞主链路
            print(f"[右脑][桥接2] 固化规则回流降级（Edge-RAG不可达）: "
                  f"{type(e).__name__}")

    def export_promoted_rules(self, confidence_min: float = 0.9,
                              verification_min: int = 5,
                              limit: int = 5000) -> Dict[str, Any]:
        """
        导出 D.1 RuleStore 中 promoted 层高置信规则 → Hub 预训练蒸馏语料。

        过滤条件：
          - layer="promoted"（D.3 固化层）
          - confidence ≥ confidence_min（默认 0.9）
          - verification_count ≥ verification_min（默认 5，至少 5 次交叉验证）

        Returns:
            {
                "ok": bool,
                "total_exported": int,
                "filters": {"confidence_min": 0.9, "verification_min": 5},
                "rules": [
                    {
                        "rule_id": "rule_xxx",
                        "formal_expression": "IF A THEN B",
                        "confidence": 0.95,
                        "verification_count": 12,
                        "layer": "promoted",
                        "domains": ["math", "logic"],
                        "source_url": "rule://xxx",
                        "provenance": "rightbrain",
                    }, ...
                ]
            }
        """
        # 优先从 RuleStore 文件加载（跨会话持久化的完整规则图）
        head_graph = None
        if self.rule_store is not None:
            try:
                loaded = self.rule_store.load()
                if loaded is not None and hasattr(loaded, "rules"):
                    head_graph = loaded
            except Exception as e:
                print(f"[右脑][export] RuleStore.load 失败: {e}")

        # 其次从内存中的 causal_head.rule_graph 取
        if head_graph is None:
            head_graph = getattr(
                self.deep_engines.get("causal_head"), "rule_graph", None)

        if head_graph is None:
            return {"ok": False, "error": "no_rule_graph", "rules": []}

        rules_iter = getattr(head_graph, "rules", None)
        if rules_iter is None:
            return {"ok": False, "error": "no_rules_iterable", "rules": []}

        # 遍历 + 过滤
        exported: List[Dict[str, Any]] = []
        for rule in rules_iter.values() if isinstance(rules_iter, dict) else rules_iter:
            # layer 存在 rule.metadata["lifecycle"] 里（RuleEvolutionManager._META_LIFECYCLE="lifecycle"）
            _meta = getattr(rule, "metadata", None) or {}
            layer = ""
            if isinstance(_meta, dict):
                layer = _meta.get("lifecycle", "") or ""
            # 兼容：初始规则 metadata 可能没 lifecycle key → 默认 active
            if layer not in ("promoted", "active"):
                layer = _meta.get("lifecycle", "active") if isinstance(_meta, dict) else "active"
                # 还是不匹配 → 可能是 unknown，跳过
                if layer not in ("promoted", "active"):
                    continue

            conf = float(getattr(rule, "confidence", 0.0) or 0.0)
            vc = int(getattr(rule, "verification_count", 0) or 0)

            # 只导出 promoted 层（active 层还没固化，不导出）
            if layer != "promoted":
                continue
            if conf < confidence_min:
                continue
            if vc < verification_min:
                continue

            rule_id = getattr(rule, "id", "") or getattr(rule, "rule_id", "")
            formal = getattr(rule, "formal_expression", "") or ""
            source_url = getattr(rule, "source_url", "") or f"rule://{rule_id}"

            # domains：从规则属性里取（有的话），没有就留空
            domains = []
            try:
                d = getattr(rule, "domains", None) or getattr(rule, "domain", None)
                if d:
                    if isinstance(d, (list, tuple)):
                        domains = list(d)
                    elif isinstance(d, str):
                        domains = [d]
            except Exception:
                pass

            exported.append({
                "rule_id": rule_id,
                "formal_expression": formal,
                "confidence": round(conf, 4),
                "verification_count": vc,
                "layer": "promoted",
                "domains": domains,
                "source_url": source_url,
                "provenance": "rightbrain_rule_store",
            })

            if len(exported) >= limit:
                break

        return {
            "ok": True,
            "total_exported": len(exported),
            "filters": {
                "confidence_min": confidence_min,
                "verification_min": verification_min,
            },
            "rules": exported,
        }

    def _call_deep_engine(self, name: str, method: str, *args, **kwargs):
        """
        统一引擎调用入口：可用性检查 + 调用计数 + 异常回退

        Returns:
            引擎结果；引擎未装载或调用失败返回 None（调用方走内置链路）
        """
        engine = self.deep_engines.get(name)
        if engine is None:
            return None
        try:
            result = getattr(engine, method)(*args, **kwargs)
            self.deep_engine_call_counts[name] += 1
            return result
        except Exception as e:
            print(f"[右脑] 引擎 {name}.{method} 调用失败，回退内置链路: {e}")
            return None

    def get_deep_engine_status(self) -> Dict[str, Any]:
        """引擎接入状态与调用计数（集成测试覆盖率断言用）"""
        return {
            name: {
                "loaded": self.deep_engines.get(name) is not None,
                "call_count": self.deep_engine_call_counts.get(name, 0)
            }
            for name in self.DEEP_ENGINE_SPECS
        }

    # ============================================================
    # P2-9: S4 管道神经优先接入（零侵入 decorator）
    # ============================================================

    def _neural_prioritize_rules(self, query: str,
                                 top_k: int = 30) -> Dict[str, Any]:
        """
        L0 前置神经优先排序：从 rule_graph 取候选规则 → 用 neural_prioritizer 排序。
        零侵入：不修改因果头内部点火，只做排序 + debug 输出。

        Returns:
            {"applied": bool, "note": str, "top_k": int,
             "top_rule_id": str|None, "top_score": float|None,
             "ranked_rules": [dict]}
        """
        base: Dict[str, Any] = {
            "applied": False, "note": "not_applicable",
            "top_k": 0, "top_rule_id": None, "top_score": None,
            "ranked_rules": [],
        }

        # 1. 检查 neural_prioritizer（懒挂载可能为 None）
        if self.neural_prioritizer is None:
            base["note"] = "no_prioritizer"
            return base

        # 2. 收集候选规则（从 rule_graph → 退到 rule_store）
        rules: List[Any] = []
        try:
            # 优先从因果头 rule_graph（已加载并含 L1 注入）
            head_graph = getattr(self.deep_engines.get("causal_head"),
                                 "rule_graph", None)
            if head_graph is not None:
                rules = list(getattr(head_graph, "rules", []) or [])
            # 退到 rule_store.json 原始数据
            if not rules and self.rule_store is not None:
                loaded = self.rule_store.load()
                graph = loaded.get("graph") if isinstance(loaded, dict) else None
                if graph is not None:
                    rules = list(graph.get("rules", []) or [])
        except Exception as e:
            base["note"] = "rule_collect_failed: {0}".format(type(e).__name__)
            return base

        if not rules:
            base["note"] = "no_rules"
            return base

        # 3. 调 neural_prioritizer 排序（最多取 top_k）
        try:
            res = self.neural_prioritizer.prioritize(rules[:top_k], query)
        except Exception as e:
            base["note"] = "prioritize_failed: {0}: {1}".format(
                type(e).__name__, e)
            return base

        ranked = res.get("ranked_rules", []) if isinstance(res, dict) else []
        base["applied"] = bool(ranked)
        base["note"] = "prioritized" if ranked else "empty_ranked"
        base["top_k"] = len(ranked)
        if ranked:
            top = ranked[0]
            # 取 top rule 的 id 和 score
            if isinstance(top, dict):
                base["top_rule_id"] = top.get("id") or top.get("rule_id")
                base["top_score"] = top.get("score")
            base["ranked_rules"] = ranked[:top_k]
        return base

    def _check_neural_symbol_consistency(self,
                                          neural_priorization: Dict[str, Any],
                                          causal_result: Optional[Dict[str, Any]],
                                          topic: str) -> Dict[str, Any]:
        """
        P2-10：神经排序 top-K 规则 vs 因果头 trace 点火规则——交集比例判定一致度。
        纯观测（不修改任何状态），结果挂回 neural_priorization["arbitration"]。

        Returns:
            {"checked": bool, "overlap_pct": float, "inconsistent": bool,
             "neural_top_k": int, "symbol_fired": int, "reason": str}
        """
        res: Dict[str, Any] = {"checked": False, "overlap_pct": 0.0,
                                "inconsistent": False, "neural_top_k": 0,
                                "symbol_fired": 0, "reason": ""}

        if not neural_priorization.get("applied"):
            res["reason"] = "neural_not_applied"
            return res
        if not causal_result:
            res["reason"] = "no_causal_result"
            return res

        # 神经 top-5 规则 ID 集合
        neural_ids: set = set()
        for r in neural_priorization.get("ranked_rules", [])[:5]:
            rid = None
            if isinstance(r, dict):
                rid = r.get("id") or r.get("rule_id")
            if rid:
                neural_ids.add(str(rid))

        if not neural_ids:
            res["reason"] = "no_neural_ids"
            return res

        # 因果头 trace 里的规则 ID
        symbol_ids: set = set()
        try:
            trace = causal_result.get("trace") or []
            for step in trace:
                if isinstance(step, dict):
                    rid = step.get("rule_id") or step.get("rule")
                    if rid:
                        symbol_ids.add(str(rid))
                elif isinstance(step, str):
                    symbol_ids.add(step)
        except Exception:
            pass

        res["neural_top_k"] = len(neural_ids)
        res["symbol_fired"] = len(symbol_ids)

        if not symbol_ids:
            res["checked"] = True
            res["overlap_pct"] = 0.0
            res["reason"] = "no_symbol_fired"
            return res

        overlap = neural_ids & symbol_ids
        pct = len(overlap) / max(len(neural_ids), 1)
        res["checked"] = True
        res["overlap_pct"] = round(pct, 4)
        res["inconsistent"] = pct < 0.3
        if res["inconsistent"]:
            res["reason"] = "low_overlap"
        else:
            res["reason"] = "ok"
        return res

    def _stage4_deep_reasoning(self, raw_text: str, token_result: Dict, thinking_plan: Dict) -> Dict[str, Any]:
        """
        阶段4：深度推理 + 联想与灵感涌现
        
        支持三种模式：
        1. 真实Transformer（如果可用）
        2. 规则联想（如果语义引擎不可用）
        3. 启发式推理（基于知识库和主题分析）

        P2-9 新增：L1 前加神经优先排序（零侵入，仅影响候选顺序日志/debug 字段）
        """
        topic = token_result.get("topic", "general")
        complexity = thinking_plan.get("complexity", 0.0)

        # ========== P2-9: L0 前置神经优先排序（零侵入 decorator） ==========
        neural_priorization = self._neural_prioritize_rules(raw_text)
        if neural_priorization.get("applied"):
            print(f"[右脑][P2-9] 神经优先: {neural_priorization['top_k']}条候选规则"
                  f"被神经排序（top1={neural_priorization['top_rule_id']}, "
                  f"score={neural_priorization['top_score']}）")

        # 断奶推理强度：按左脑断奶阶段调节内源引擎触发闸与 LLM 回退许可
        # （full_external/hybrid：引擎闸0.7+LLM放开；pure_internal：引擎闸0.5+禁LLM）
        _weaning_policy = None
        if self.weaning_governor:
            try:
                _weaning_policy = self.weaning_governor.policy(complexity)
            except Exception as e:
                print(f"[右脑][断奶] 推理强度决策降级: {e}")
                _weaning_policy = None
        _run_internal = (_weaning_policy["run_internal_engines"]
                         if _weaning_policy else complexity >= 0.7)
        _allow_llm = (_weaning_policy["allow_llm_fallback"]
                      if _weaning_policy else True)

        # ========== Layer 1: 规律抽取管线（语料→形式化规则，A.4预埋） ==========
        extracted_rules = self._call_deep_engine("rule_extraction", "extract", raw_text)
        if extracted_rules:
            print(f"[右脑][L1] 规律抽取: 产出{len(extracted_rules)}条规则")

        # ========== Layer 2: 因果推演 + 内源演化仿真（medium_think及以上触发） ==========
        causal_result = None
        simulation_result = None
        pipeline_report = None
        injection_stats = None
        evolution_report = None
        semantic_seed_report = None
        if _run_internal:
            # B.4：reason 之前把 L1 抽取规则注入因果头规则图（真实引擎入图，Mock/无图安全跳过）
            if self.causal_pipeline and extracted_rules:
                causal_engine = self.deep_engines.get("causal_head")
                injection_stats = self.causal_pipeline.inject_rules_into_head(
                    causal_engine, extracted_rules
                )
                if injection_stats.get("injected"):
                    print(f"[右脑][B.4] 抽取规则入图: +{injection_stats['injected']}条"
                          f"（图规模{injection_stats['graph_size']}，去重{injection_stats['skipped_dup']}）")

            # C+.1 左脑语义种子通道（架构报告 §5.1 方向A）：
            # solidified 语词 → RELATION 种子规则入因果头图（幂等去重，待 D.2 验证）；
            # 本轮话语出现的语词 → forward_chain 初始事实（种子规则据此点火）。
            seed_facts = None
            if self.semantic_seed_bridge:
                try:
                    semantic_seed_report = self.semantic_seed_bridge.harvest(
                        raw_text=raw_text)
                    _seed_rules = semantic_seed_report.get("rules")
                    if _seed_rules and self.causal_pipeline:
                        _seed_inj = self.causal_pipeline.inject_rules_into_head(
                            self.deep_engines.get("causal_head"), _seed_rules)
                        semantic_seed_report["injection"] = _seed_inj
                        if _seed_inj.get("injected"):
                            print(f"[右脑][C+.1] 语义种子入图: +{_seed_inj['injected']}条"
                                  f"（图规模{_seed_inj.get('graph_size')}，"
                                  f"去重{_seed_inj.get('skipped_dup', 0)}，待D.2验证）")
                    if semantic_seed_report.get("facts"):
                        seed_facts = semantic_seed_report["facts"]
                        print(f"[右脑][C+.1] 本轮语义种子事实: {len(seed_facts)}个"
                              f"（note={semantic_seed_report.get('note')}）")
                except Exception as e:
                    print(f"[右脑][C+.1] 语义种子通道降级: {e}")
                    semantic_seed_report = {
                        "ok": False, "note": "seed_failed",
                        "rules": [], "facts": {}}

            # ========== F+.1 联网参考通道补充事实 ==========
            # 触发条件：_run_internal（complexity≥0.7）+ search_adapter 已初始化
            # 策略：外部候选 → 不直接采信 → 转成 facts merge 到 seed_facts →
            #       由 L2 因果头消化（最终裁决由 D.2 验证闭环）
            search_facts = None
            search_report = None
            if self.search_adapter is not None:
                try:
                    # domain=None 让 Edge-RAG 自己的 domain_inferencer 处理
                    search_result = self.search_adapter.search(
                        raw_text, domain=None, max_results=4)
                    _stats = getattr(self.search_adapter, "last_search_stats", {})
                    _note = search_result.get("note", "")
                    _candidates = search_result.get("candidates", [])

                    # 降级判定：echo backend（source_trust=0.0）或 edge_rag_unreachable/empty
                    _effective = [c for c in _candidates
                                  if c.get("source") != "echo"
                                  and c.get("source_trust", 0) > 0.0]

                    if _effective:
                        # ========== 桥接 1：搜索候选结晶预处理 ==========
                        # 把自由文本 snippet 结晶为结构化事实包
                        # （entities/domain/relations），增强 L1/L2 消化效率
                        _crystallized = self._crystallize_candidates(_effective)

                        search_facts = {}
                        for i, cryst in enumerate(_crystallized):
                            _key = f"search_{i}"
                            search_facts[_key] = {
                                "text": cryst["text"],           # 截断后 snippet
                                "source": cryst["source"],
                                "url": cryst["url"],
                                "trust": cryst["trust"],
                                # 结构化增强字段（桥接 1 新增）
                                "entities": cryst["entities"],   # [(kw, domain), ...]
                                "domains": cryst["domains"],     # 去重域集合
                                "keywords": cryst["keywords"],   # 所有匹配关键词
                            }
                        # merge 到 seed_facts（search_ 前缀隔离，不覆盖已有 key）
                        if seed_facts is None:
                            seed_facts = {}
                        seed_facts.update(search_facts)

                        # 统计日志
                        _total_entities = sum(len(c["entities"]) for c in _crystallized)
                        _unique_domains = set()
                        for c in _crystallized:
                            _unique_domains.update(c["domains"])
                        print(f"[右脑][F+.1] 联网参考: {len(_effective)}条候选 → "
                              f"结晶{_total_entities}实体/覆盖{len(_unique_domains)}域"
                              f"{('(' + ','.join(sorted(_unique_domains)) + ')') if _unique_domains else ''}"
                              f"（{_stats.get('note', '?')}，来自"
                              f"{_stats.get('source_from_edge', '?')}）"
                              f"→ 已注入因果头 facts")
                        search_report = {
                            "ok": True, "candidate_count": len(_effective),
                            "trust_range": (
                                min(c["source_trust"] for c in _effective),
                                max(c["source_trust"] for c in _effective)),
                            "total_entities": _total_entities,
                            "domains": sorted(_unique_domains),
                        }
                    else:
                        print(f"[右脑][F+.1] 联网参考降级: note={_note}"
                              f"（{_stats.get('note', 'no_stats')}）")
                        search_report = {"ok": False, "note": _note}
                except Exception as e:
                    print(f"[右脑][F+.1] 联网参考通道异常（已忽略）: {e}")
                    search_report = {"ok": False, "note": f"exception:{type(e).__name__}"}

            causal_result = self._call_deep_engine(
                "causal_head", "reason", raw_text, seed_facts)
            if causal_result:
                print(f"[右脑][L2] 因果推演完成: 置信度={causal_result.get('confidence', 0)}")
            simulation_result = self._call_deep_engine("simulation", "run_simulation", topic, 5)
            if simulation_result:
                print("[右脑][L2] 内源演化仿真完成")

            # B.4：因果（定性）× 仿真（定量）交叉验证 + 弱规则升降级裁决
            if self.causal_pipeline:
                pipeline_report = self.causal_pipeline.integrate(
                    raw_text, topic, extracted_rules,
                    causal_result, simulation_result,
                    injection_stats=injection_stats,
                )
                cv = pipeline_report["cross_validation"]
                print(f"[右脑][B.4] 交叉验证: {cv['status']}，"
                      f"融合置信度={cv['fused_confidence']}"
                      f"（弱规则升级{pipeline_report['weak_promoted']}条/"
                      f"强规则印证{pipeline_report['strong_verified']}条）")

            # D.2：规则自演化反馈闭环——裁决落地+使用记录+交叉验证证据回流+节流落盘
            if self.rule_evolution and pipeline_report is not None:
                try:
                    head_graph = getattr(self.deep_engines.get("causal_head"), "rule_graph", None)
                    trace = (causal_result or {}).get("trace")
                    evolution_report = self.rule_evolution.apply_pipeline_feedback(
                        head_graph, pipeline_report, trace=trace,
                        query_id=f"s4_{topic}")
                    if evolution_report.get("applied"):
                        v = evolution_report.get("verdicts", {})
                        fb = evolution_report.get("feedback", {}).get("cross_validation", {})
                        print(f"[右脑][D.2] 规则演化: 裁决晋升{v.get('promoted', 0)}条/"
                              f"印证{v.get('verified', 0)}条，"
                              f"共识强化{fb.get('reinforced', 0)}条/"
                              f"矛盾衰减{fb.get('penalized', 0)}条")

                    # D.3：生命周期推进（固化/休眠/归档/复活），传本轮命中规则做闲置计数
                    used_ids = (evolution_report.get("usage") or {}).get("rule_ids")
                    lifecycle = self.rule_evolution.evolve(
                        head_graph, used_ids=used_ids, query_id=f"s4_{topic}")
                    evolution_report["lifecycle"] = lifecycle
                    if lifecycle["promoted"] or lifecycle["dormant"] or lifecycle["archived"]:
                        print(f"[右脑][D.3] 规则生命周期: 固化{lifecycle['promoted']}条/"
                              f"休眠{lifecycle['dormant']}条/归档{lifecycle['archived']}条"
                              f"（活跃池{lifecycle['by_layer'].get('active', 0)}+"
                              f"{lifecycle['by_layer'].get('promoted', 0)}）")

                    # ========== 桥接 2：固化规则回流 Edge-RAG（知识复利闭环）==========
                    # promoted=固化规则（conf≥0.9 且 verification_count≥阈值），
                    # 反向灌回 Edge-RAG Whoosh 索引，让未来搜索命中已验证知识。
                    if lifecycle.get("promoted", 0) > 0 and head_graph is not None:
                        self._feedback_to_edge_rag(head_graph, lifecycle.get("transitions", []))

                    # 节流落盘（跨会话持久化演化与生命周期结果）
                    if self.rule_store and head_graph is not None:
                        saved = self.rule_evolution.persist_if_needed(self.rule_store, head_graph)
                        if saved and saved.get("ok"):
                            print(f"[右脑][D.2] 规则库已落盘: {saved['rule_count']}条")
                except Exception as e:
                    print(f"[右脑][D.2] 规则演化反馈降级: {e}")

        # ========== P2-10: 神经-符号不一致仲裁（纯观测，零侵入） ==========
        arbitration = self._check_neural_symbol_consistency(
            neural_priorization, causal_result, topic)
        if arbitration.get("inconsistent"):
            print(f"[右脑][P2-10] 神经-符号不一致: "
                  f"神经top-{arbitration['neural_top_k']}与因果头点火交集"
                  f"仅 {arbitration['overlap_pct']:.0%} "
                  f"（可能原因: {arbitration['reason']}）")
        elif arbitration.get("checked"):
            print(f"[右脑][P2-10] 神经-符号一致度: "
                  f"{arbitration['overlap_pct']:.0%} "
                  f"（{arbitration['neural_top_k']}条神经top规则与"
                  f"{arbitration['symbol_fired']}条点火规则的交集）")
        # 仲裁结果挂到 neural_priorization 里供后续阶段消费
        if arbitration.get("checked"):
            neural_priorization["arbitration"] = arbitration

        # ========== Layer 3: ToT推理（外壳优先走协调器，回退LLM/模板） ==========
        # 断奶闸门：pure_internal 阶段禁止外部 LLM 回退——临时挂起 ToT 外壳的
        # llm_model（协调器引擎/内置模板照常），调用后恢复；其余阶段保持现状。
        _tot_saved_llm = getattr(self.tot_reasoner, "llm_model", None)
        if not _allow_llm and _tot_saved_llm is not None:
            try:
                self.tot_reasoner.llm_model = None
                print(f"[右脑][断奶] pure_internal 阶段：外部LLM回退已禁用"
                      f"（内源优先，引擎闸={_weaning_policy.get('engine_gate') if _weaning_policy else 0.7}）")
            except Exception:
                pass
        try:
            tot_result = self.tot_reasoner.reason(raw_text, topic)
        finally:
            if not _allow_llm and _tot_saved_llm is not None:
                try:
                    self.tot_reasoner.llm_model = _tot_saved_llm
                except Exception:
                    pass

        # 2. 联想与灵感涌现
        associations = []
        inspirations = []
        
        if self.semantic_engine:
            try:
                associations = self.semantic_engine.generate_associations(raw_text, num_samples=3)
                inspirations = self.semantic_engine.generate_inspirations(raw_text, num_samples=3)
                print("[右脑] 真实Transformer联想与灵感生成成功")
            except Exception as e:
                print(f"[右脑] Transformer联想生成出错: {e}")
                # 降级处理 - 使用规则联想
                associations, inspirations = self._generate_rule_based_associations(raw_text, topic)
        else:
            # 如果语义引擎不可用，使用规则联想
            associations, inspirations = self._generate_rule_based_associations(raw_text, topic)
        
        # 3. 记录灵感到神经元动态记忆
        if self.neuronal_memory:
            try:
                for insp in inspirations[:2]:
                    self.neuronal_memory.capture_inspiration(
                        thought=insp[:100],
                        context=f"主题: {topic}",
                        confidence=0.6
                    )
            except Exception as e:
                print(f"[右脑] 记录灵感出错: {e}")
        
        if associations:
            print(f"[右脑] 联想内容: {'; '.join(associations[:2])}")

        if inspirations:
            print(f"[右脑] 灵感涌现: {'; '.join([i[:30] for i in inspirations[:2]])}")

        # E.4 神经→符号双轨合环：神经偏好给联想/灵感排序（高分前置），
        # 高复杂度下把高分神经产物送 B.3 抽取器成为候选规则入因果头图
        # （神经"直觉"不直接信任——候选入图后经后续轮次 D.2 验证/裁决才生效）
        dualtrack_report = None
        if self.neural_growth:
            try:
                if associations:
                    rank_a = self.neural_growth.rank_candidates(associations)
                    if rank_a["note"] == "ranked":
                        associations = [item["text"] for item in rank_a["ranked"]]
                if inspirations:
                    rank_i = self.neural_growth.rank_candidates(inspirations)
                    if rank_i["note"] == "ranked":
                        inspirations = [item["text"] for item in rank_i["ranked"]]

                neural_candidates = 0
                neural_injected = 0
                if (_run_internal and self.causal_pipeline
                        and self.deep_engines.get("rule_extraction") is not None):
                    # 取偏好分最高的联想/灵感文本作为神经产物语料
                    neural_texts = (associations[:2] + inspirations[:2])
                    neural_corpus = "。".join(t for t in neural_texts if t)
                    if neural_corpus:
                        neural_rules = self._call_deep_engine(
                            "rule_extraction", "extract", neural_corpus)
                        if neural_rules:
                            neural_candidates = len(neural_rules)
                            inj = self.causal_pipeline.inject_rules_into_head(
                                self.deep_engines.get("causal_head"), neural_rules)
                            neural_injected = inj.get("injected", 0)
                            if neural_injected:
                                print(f"[右脑][E.4] 神经产物→候选规则: 抽取{neural_candidates}条"
                                      f"（入图{neural_injected}条，去重{inj.get('skipped_dup', 0)}条，"
                                      f"待后续轮次D.2验证）")
                dualtrack_report = {
                    "ranked": bool(associations or inspirations),
                    "neural_rule_candidates": neural_candidates,
                    "neural_rules_injected": neural_injected,
                }
            except Exception as e:
                print(f"[右脑][E.4] 双轨合环降级: {e}")

        # F+.1 功能模型产物消化通道（双版本方案 §4.3 / 验收 EF-3）：
        # LLM 回退产物经 B.3 抽取 → 候选入因果头图（待 D.2 验证才生效），
        # 不直接信任。详见 _digest_functional_model_output docstring。
        try:
            functional_digestion = self._digest_functional_model_output(
                tot_result, _run_internal)
        except Exception as e:
            print(f"[右脑][F+.1] 功能模型产物消化降级: {e}")
            functional_digestion = {
                "llm_used": False, "candidates": 0, "injected": 0,
                "note": "digest_failed"}

        # F+.3 外部LLM依赖计量：基于硬证据逐轮回喂——
        # llm_output=tot_result 中 llm_reasoning 非空（LLM 实际产出）；
        # llm_permitted=断奶闸 _allow_llm（pure_internal 阻断计 block）；
        # digestion_note=F+.1 消化 note（digested=采纳，重复/无抽取/失败=未采纳）。
        # 计量器鸭子推送左脑 WeaningMonitor（只补观测口径，不改阶段判定）。
        llm_dependency_report = None
        if self.llm_meter:
            try:
                _llm_out_text = ""
                if isinstance(tot_result, dict):
                    _llm_out_text = str(tot_result.get("llm_reasoning", "") or "").strip()
                _dnote = (functional_digestion.get("note")
                          if isinstance(functional_digestion, dict) else None)
                llm_dependency_report = self.llm_meter.record_turn(
                    llm_permitted=_allow_llm,
                    llm_output=bool(_llm_out_text),
                    digestion_note=_dnote)
                if _llm_out_text:
                    print(f"[右脑][F+.3] LLM依赖计量: 本轮外部LLM产出"
                          f"（消化note={_dnote}，累计依赖率="
                          f"{llm_dependency_report.get('llm_dependency_rate')}）")
            except Exception as e:
                print(f"[右脑][F+.3] LLM依赖计量降级: {e}")

        return {
            "topic": topic,
            "tot_result": tot_result,
            "associations": associations,
            "inspirations": inspirations,
            # A.4 引擎产出（未装载时 extracted_rules 为空列表，其余为 None）
            "extracted_rules": extracted_rules or [],
            "causal_result": causal_result,
            "simulation_result": simulation_result,
            # B.4 因果推演管线整合报告（交叉验证/规则裁决；低复杂度或未装载时为 None）
            "pipeline_report": pipeline_report,
            # D.2 规则演化反馈报告（裁决落地/证据回流；低复杂度或未装载时为 None）
            "evolution_report": evolution_report,
            # E.4 符号⇄神经双轨合环报告（神经产物候选规则；未装载时为 None）
            "dualtrack_report": dualtrack_report,
            # F+.1 功能模型产物消化报告（LLM 产物→B.3→候选入图；始终为 dict）
            "functional_digestion": functional_digestion,
            # C+.1 左脑语义种子报告（solidified词→种子规则入图+本轮事实；未挂载/低复杂度为 None）
            "semantic_seed": semantic_seed_report,
            # F+.3 外部LLM依赖计量报告（调用频率/采纳率/阻断率；未装载计量器时为 None）
            "llm_dependency": llm_dependency_report,
            # 断奶推理强度决策（阶段/引擎闸/LLM许可；未装载调节器时为 None）
            "weaning_policy": _weaning_policy
        }
    
    def _digest_functional_model_output(self, tot_result: Any,
                                        run_internal: bool) -> Dict[str, Any]:
        """
        F+.1 功能模型产物消化通道（双版本方案 §4.3「消化闭环」/ 验收 EF-3）。

        外部功能模型（Qwen2 等 LLM 回退）的产物不直接信任、不直接作为内源
        结论：与神经产物 E.4 走同一道闸门——B.3 规律抽取 → 候选规则注入
        因果头图（待后续轮次 D.2 验证/裁决才生效），未验证绝不入正式规则。

        安全设计：
          - 无 llm_reasoning（内源协调器/模板路径/断奶 pure_internal 禁用
            LLM）→ note=no_llm_output，通道自然不触发；
          - 低复杂度档（run_internal=False）或引擎未装载 → gate_closed，
            与 E.4 神经产物同闸，组件未就绪时行为零差异；
          - 抽取无规律 → no_rules_extracted；全部重复 → all_duplicated；
          - 任何异常不外抛，返回 digest_failed，不阻断主链路；
          - 端侧预算：单轮消化语料截断 800 字。

        Returns:
            {"llm_used": bool, "candidates": int, "injected": int, "note": str}
        """
        llm_text = ""
        report = {"llm_used": False, "candidates": 0, "injected": 0,
                  "note": "no_llm_output"}
        try:
            if isinstance(tot_result, dict):
                llm_text = str(tot_result.get("llm_reasoning", "") or "").strip()
            if not llm_text:
                return report
            report["llm_used"] = True
            if not (run_internal and self.causal_pipeline
                    and self.deep_engines.get("rule_extraction") is not None):
                report["note"] = "gate_closed"
                return report
            digest_corpus = llm_text[:800]
            rules = self._call_deep_engine("rule_extraction", "extract",
                                           digest_corpus)
            candidates = len(rules) if rules else 0
            report["candidates"] = candidates
            if not rules:
                report["note"] = "no_rules_extracted"
                return report
            inj = self.causal_pipeline.inject_rules_into_head(
                self.deep_engines.get("causal_head"), rules)
            injected = inj.get("injected", 0) if isinstance(inj, dict) else 0
            report["injected"] = injected
            report["note"] = "digested" if injected else "all_duplicated"
            if injected:
                print(f"[右脑][F+.1] 功能模型产物→候选规则: 抽取{candidates}条"
                      f"（入图{injected}条，去重{inj.get('skipped_dup', 0)}条，"
                      f"待后续轮次D.2验证）")
            return report
        except Exception as e:
            print(f"[右脑][F+.1] 功能模型产物消化降级: {e}")
            return {"llm_used": bool(llm_text), "candidates": 0,
                    "injected": 0, "note": "digest_failed"}

    def _generate_rule_based_associations(self, raw_text: str, topic: str) -> tuple:
        """
        基于规则生成联想和灵感（当Transformer不可用时的备用方案）
        
        通过关键词匹配和主题分析生成有意义的联想
        """
        raw_text_lower = raw_text.lower()
        
        associations = []
        inspirations = []
        
        # 1. 基于关键词生成联想
        if '如何' in raw_text or '怎样' in raw_text:
            associations.append("这是个关于「如何做」的问题，我们可以从原理、步骤、实践三个角度分析")
        elif '为什么' in raw_text or '原因' in raw_text:
            associations.append("这是个关于「为什么」的问题，我们需要分析因果关系和深层原因")
        elif '什么' in raw_text and not ('为什么' in raw_text):
            associations.append("这是个关于「是什么」的问题，我们可以从定义、特征、分类来展开")
        elif '分析' in raw_text or '思考' in raw_text:
            associations.append("分析类问题需要系统性思考：拆解要素、建立关联、推导结论")
        else:
            associations.append(f"关于「{topic}」这个话题，我们可以从多个维度来探讨")
            associations.append("让我们先理清核心概念，再深入探讨其意义和价值")
        
        # 2. 基于知识库主题生成灵感
        if topic in self.knowledge_base:
            inspiration = f"基于我对「{topic}」的了解，我认为..."
            inspirations.append(inspiration)
        
        if '碳硅' in raw_text_lower or '协同' in raw_text_lower:
            inspirations.append("从「碳基-硅基协同」的角度，这体现了和清寂静的理念...")
        
        if '思考' in raw_text or '理解' in raw_text:
            inspirations.append("从「思维本质」的角度，我们需要理解认知的过程...")
        
        if '书籍' in raw_text or '小说' in raw_text or '《' in raw_text:
            inspirations.append("从「文本解读」的角度，我们可以分析主题、人物、情节和艺术手法...")
        
        # 3. 通用灵感（确保至少有两个灵感）
        if len(inspirations) == 0:
            inspirations.append("从「用户价值」的角度，我们需要思考能为用户带来什么")
            inspirations.append("基于「和清寂静」理念，我们应该追求和谐、清晰、边界和冷静")
        
        if len(inspirations) == 1:
            inspirations.append("从「实践可行性」的角度，我们需要考虑现实中的实现路径")
        
        return associations, inspirations
    
    def _stage5_deliverable_generation(self, raw_text: str, topic: str, reasoning_result: Dict) -> Dict[str, Any]:
        """
        阶段5：交付物生成 + 方案评估
        
        智能响应生成策略：
        1. 优先使用LLM深度推理结果（如果可用）
        2. 其次使用知识库（如果有匹配）
        3. 再次使用联想+灵感组合（最常用）
        4. 最后使用启发式回复
        """
        theme = topic or "general"
        
        # 1. 检查可用资源
        tot_result = reasoning_result.get("tot_result", {})
        has_llm_result = 'llm_reasoning' in tot_result
        has_knowledge = theme in self.knowledge_base
        has_inspirations = len(reasoning_result.get("inspirations", [])) > 0
        has_associations = len(reasoning_result.get("associations", [])) > 0
        
        if has_llm_result:
            # 有LLM深度推理结果 - 优先使用，这是核心！
            final_response = self._build_llm_response(raw_text, theme, tot_result, reasoning_result)
            source_type = "llm_enhanced"
            
        elif has_knowledge:
            # 有知识库内容 - 使用
            final_response = self._build_knowledge_response(raw_text, theme, reasoning_result)
            source_type = "knowledge"
            
        elif has_inspirations or has_associations:
            # 有灵感或联想 - 生成组合响应
            final_response = self._build_inspiration_response(raw_text, theme, reasoning_result)
            source_type = "inspiration"
            
        else:
            # 没有知识也没有灵感 - 使用启发式回复
            final_response = self._build_heuristic_response(raw_text, theme)
            source_type = "heuristic"
        
        # ========== Layer 4: 纠错自洽质检门（A.4预埋，Phase C.1 接入实现） ==========
        coherence_check = self._call_deep_engine("coherence_head", "check", final_response)
        coherence_evolution = None
        if coherence_check:
            severity = coherence_check.get("severity_max", "NONE")
            print(f"[右脑][L4] 纠错质检完成: 最高严重度={severity}")
            # 决策D-04：CRITICAL级不自动修改，仅记录（宁可回退也不输出伪结论）

            # D.2：自洽质检证据回流（NONE/MINOR强化可定位规则；MAJOR/CRITICAL衰减，
            # 无法定位到规则时不连坐；绝不自动删除规则）
            if self.rule_evolution:
                try:
                    head_graph = getattr(self.deep_engines.get("causal_head"), "rule_graph", None)
                    trace = (reasoning_result.get("causal_result") or {}).get("trace")
                    coherence_evolution = self.rule_evolution.apply_coherence_feedback(
                        head_graph, coherence_check, trace=trace,
                        query_id=f"s5_{theme}")
                    ch = coherence_evolution.get("coherence", {})
                    if ch.get("reinforced") or ch.get("penalized"):
                        print(f"[右脑][D.2] 质检反馈: 强化{ch.get('reinforced', 0)}条/"
                              f"衰减{ch.get('penalized', 0)}条（{ch.get('note')}）")
                except Exception as e:
                    print(f"[右脑][D.2] 质检反馈降级: {e}")

        # E.3：端侧神经微学习闭环——本轮交付经验入池 + 节流微步训练 + 适配器落盘
        neural_growth_report = None
        if self.neural_growth:
            try:
                _complexity = self._calculate_complexity(raw_text)
                neural_growth_report = self.neural_growth.observe_and_maybe_learn(
                    query=raw_text, response=final_response,
                    complexity=_complexity,
                    evolution_report=reasoning_result.get("evolution_report"),
                    coherence_evolution=coherence_evolution,
                    coherence_check=coherence_check,
                    query_id=f"s5_{theme}")
                _learn = neural_growth_report.get("learn")
                if _learn and _learn.get("learned"):
                    print(f"[右脑][E.3] 神经微学习: {_learn['pairs']}对样本，"
                          f"损失{_learn['loss_before']}→{_learn['loss_after']}，"
                          f"{_learn['save_note']}")
            except Exception as e:
                print(f"[右脑][E.3] 神经微学习降级: {e}")

        # C.3-b：高置信规则回写左脑语义映射（内源涌现反哺左脑覆盖率）
        # 高置信规则（conf≥0.9 且验证≥5次）→ 左脑 semantic_map 锚点；
        # 无接收端时候选随报告返回；整体 try-except，绝不阻断主链路
        rule_writeback_report = None
        if self.rule_writeback:
            try:
                _wb_graph = getattr(self.deep_engines.get("causal_head"),
                                    "rule_graph", None)
                if _wb_graph is not None:
                    rule_writeback_report = self.rule_writeback.writeback(
                        _wb_graph, receiver=self._writeback_receiver)
                    if rule_writeback_report.get("note") == "writeback_done":
                        print(f"[右脑][C.3] 规则回写左脑: 新注册"
                              f"{rule_writeback_report['written']}条/"
                              f"强化{rule_writeback_report['reinforced']}条/"
                              f"跳过{rule_writeback_report['skipped']}条")
            except Exception as e:
                print(f"[右脑][C.3] 规则回写降级: {e}")

        # C.4：语义↔规则双图联动
        # 规则依赖边→邻域 operation_shared 边；强共现词对→抽取提示（只读）；
        # 回写高置信词→相关规则置信度按 0.3 系数联动提升（仅升、归档不动）
        dual_graph_report = None
        if self.dual_graph_linker:
            try:
                _dg_graph = getattr(self.deep_engines.get("causal_head"),
                                    "rule_graph", None)
                if _dg_graph is not None:
                    dual_graph_report = self.dual_graph_linker.sync(_dg_graph)
                    # 回写高置信词驱动置信联动（左脑传播反哺内源规则）
                    _links = 0
                    _wb_cands = (rule_writeback_report or {}).get("candidates", [])
                    for _cand in _wb_cands:
                        _lk = self.dual_graph_linker.link_confidence(
                            _cand.get("word", ""),
                            min(0.2, float(_cand.get("confidence", 0.0))),
                            _dg_graph)
                        _links += int(_lk.get("linked", 0))
                    dual_graph_report["confidence_links"] = _links
                    _es = dual_graph_report.get("edge_sync", {})
                    if _es.get("synced", 0) or _links:
                        print(f"[右脑][C.4] 双图联动: 依赖边同步{_es.get('synced', 0)}条/"
                              f"置信联动{_links}条规则/共现提示"
                              f"{dual_graph_report.get('hint_count', 0)}组")
            except Exception as e:
                print(f"[右脑][C.4] 双图联动降级: {e}")

        # C.5：可携带摘要累计（规则图快照/推理态/自洽画像随会话生成，
        # 会话结束调 generate_portable_summary() 产出跨会话摘要）
        portable_summary_status = None
        if self.portable_summary:
            try:
                _auto_fixed = bool(
                    coherence_evolution and (
                        coherence_evolution.get("coherence", {}).get("reinforced")
                        or coherence_evolution.get("coherence", {}).get("penalized")))
                self.portable_summary.record_coherence_result(
                    coherence_check, auto_corrected=_auto_fixed)
                _sim_stats = reasoning_result.get("simulation_result")
                if isinstance(_sim_stats, dict):
                    self.portable_summary.record_simulation_result(_sim_stats)
                portable_summary_status = \
                    self.portable_summary.get_collection_status()
            except Exception as e:
                print(f"[右脑][C.5] 摘要累计降级: {e}")

        # F+.2：右脑深度推理质检/兑现信号回流左脑 FulfillmentTracker
        # （架构报告 §5.1 方向B：CRITICAL→record_failure 负奖励；
        #   质检通过→record_success 内源兑现，进断奶 success_rate 口径）。
        # 闸门：仅内源深度引擎实跑轮反馈（pipeline/causal 有产出），
        # 低复杂度启发式轮不记，避免与左脑语义兑现重复计数。
        fulfillment_feedback_report = None
        if self.fulfillment_feedback:
            try:
                _deep_ran = bool(reasoning_result.get("pipeline_report")
                                 or reasoning_result.get("causal_result"))
                if _deep_ran:
                    fulfillment_feedback_report = self.fulfillment_feedback.feedback(
                        coherence_check=coherence_check,
                        utterance=raw_text,
                        context=theme)
                    _fn = fulfillment_feedback_report.get("note")
                    if _fn in ("failure_recorded", "success_recorded"):
                        print(f"[右脑][F+.2] 兑现反馈: {_fn}"
                              f"（severity={fulfillment_feedback_report.get('severity')}）")
            except Exception as e:
                print(f"[右脑][F+.2] 兑现反馈降级: {e}")

        return {
            "final_response": final_response,
            "source_type": source_type,
            "topic": theme,
            "has_llm_result": has_llm_result,
            "has_knowledge": has_knowledge,
            "has_inspirations": has_inspirations,
            "coherence_check": coherence_check,
            "coherence_evolution": coherence_evolution,
            "neural_growth": neural_growth_report,
            "rule_writeback": rule_writeback_report,
            "dual_graph_link": dual_graph_report,
            "portable_summary": portable_summary_status,
            # F+.2 兑现反馈桥报告（CRITICAL/failure、NONE/MINOR/success；未挂载/低复杂度为 None）
            "fulfillment_feedback": fulfillment_feedback_report
        }

    def generate_portable_summary(self) -> Optional[dict]:
        """
        C.5：会话结束时生成可携带摘要（架构报告 §5.3）。

        摘要含 rule_graph_snapshot / reasoning_state / coherence_profile
        三字段，供下次会话 PortableSummaryLoader.load() 恢复 RuleGraph。
        组件未挂载或生成异常时返回 None，不阻断主链路。
        """
        if not self.portable_summary:
            return None
        try:
            return self.portable_summary.generate()
        except Exception as e:
            print(f"[右脑][C.5] 摘要生成降级: {e}")
            return None
    
    def _build_llm_response(self, raw_text: str, theme: str, tot_result: Dict, reasoning_result: Dict) -> str:
        """基于LLM深度推理结果构建响应 - 这是核心方法！"""
        llm_result = tot_result.get("llm_reasoning", "")
        
        # 检查LLM结果是否有效
        if not llm_result or llm_result.startswith("["):
            # LLM结果无效，降级使用灵感响应
            return self._build_inspiration_response(raw_text, theme, reasoning_result)
        
        # 获取联想和灵感，用于补充和增强
        inspirations = reasoning_result.get("inspirations", [])
        associations = reasoning_result.get("associations", [])
        
        response_parts = []
        
        # 开头（来自联想）
        if associations:
            response_parts.append(associations[0])
            response_parts.append("")
        
        # 核心内容 - LLM的深度思考结果
        response_parts.append("【深度思考】")
        response_parts.append(llm_result)
        response_parts.append("")
        
        # 补充视角（来自灵感）
        if inspirations:
            response_parts.append("【补充视角】")
            for insp in inspirations[:2]:
                response_parts.append(f"  * {insp}")
            response_parts.append("")
        
        # 结尾
        response_parts.append("以上是我的思考过程和结果，我们可以继续深入探讨！")
        
        return "\n".join(response_parts)
    
    def _build_knowledge_response(self, raw_text: str, theme: str, reasoning_result: Dict) -> str:
        """基于知识库构建响应，并结合联想进行扩展"""
        knowledge_content = self.knowledge_base[theme]
        inspirations = reasoning_result.get("inspirations", [])
        
        response_parts = [knowledge_content]
        
        if inspirations:
            response_parts.append("")
            response_parts.append("基于以上知识，我还可以从以下角度进一步思考：")
            for insp in inspirations[:2]:
                response_parts.append(f"  - {insp}")
        
        return "\n".join(response_parts)
    
    def _build_inspiration_response(self, raw_text: str, theme: str, reasoning_result: Dict) -> str:
        """基于联想和灵感构建响应"""
        inspirations = reasoning_result.get("inspirations", [])
        associations = reasoning_result.get("associations", [])
        
        # 评估灵感方案
        evaluated_schemes = self.profile_evaluator.evaluate_schemes(inspirations)
        best_scheme = evaluated_schemes[0]["scheme"] if evaluated_schemes else ""
        
        # 构建联想响应
        response_parts = []
        
        # 开头
        response_parts.append("这个话题很有意思！让我尝试从多个角度来思考：")
        response_parts.append("")
        
        # 联想
        if associations:
            response_parts.append("【分析思路】")
            for assoc in associations:
                response_parts.append(f"  * {assoc}")
            response_parts.append("")
        
        # 灵感
        if inspirations:
            response_parts.append("【思考视角】")
            for insp in inspirations:
                response_parts.append(f"  * {insp}")
            response_parts.append("")
        
        # 总结
        response_parts.append(best_scheme)
        response_parts.append("")
        response_parts.append("以上内容是我的初步思考，我们可以继续深入探讨任何一个方面！")
        
        return "\n".join(response_parts)
    
    def _build_heuristic_response(self, raw_text: str, theme: str) -> str:
        """基于启发式规则构建响应"""
        import random
        
        # 通用启发式回复
        heuristic_responses = [
            f"关于「{theme}」这个话题，我正在认真思考中...",
            "这是个很有深度的问题！让我从几个角度来分析一下：1）核心概念；2）现实意义；3）未来趋势。",
            "这是个很好的话题！我想先了解一下：你最关心的是哪个方面呢？",
            "有意思！让我想想...我觉得可以从以下几个角度来探讨：技术实现、应用场景、价值意义。",
            "你提出了一个很好的问题！虽然我还在学习中，但我可以和你一起探讨这个话题。"
        ]
        
        # 根据关键词选择更合适的回复
        if '如何' in raw_text or '怎样' in raw_text:
            return "这是个关于「如何做」的问题。我建议我们可以这样思考：先明确目标，再分析路径，然后制定具体方案。"
        elif '为什么' in raw_text or '原因' in raw_text:
            return "这是个关于「为什么」的问题。要理解背后的原因，我们需要分析表层现象、深层逻辑和根本动机。"
        elif '什么' in raw_text and not ('为什么' in raw_text):
            return "这是个关于「是什么」的问题。我们可以从定义、特征、分类、实例等方面来全面理解。"
        else:
            return random.choice(heuristic_responses)
    
    def _stage6_value_evaluation(self, content: str,
                                 deep_reasoning: Optional[Dict] = None,
                                 deliverable: Optional[Dict] = None,
                                 raw_text: str = "") -> Dict[str, Any]:
        """
        阶段6：五维价值评估（架构报告 §3.3 S6 行）

        加权：准确性(0.3) + 深度(0.2) + 创新(0.2) + 实用(0.2) + 完整(0.1)
        数据源：S4 因果/质检/ToT/演化信号 + S5 回写/摘要/兑现反馈
        """
        dr = deep_reasoning or {}
        dv = deliverable or {}

        # --- 1. 准确性 (0.3)：质检严重度 + 因果置信度 ---
        coherence = dv.get("coherence_check") or {}
        sev = coherence.get("severity_max", "INFO")
        sev_map = {"INFO": 0.0, "LOW": 0.2, "MEDIUM": 0.4,
                   "HIGH": 0.6, "CRITICAL": 0.8}
        sev_penalty = sev_map.get(str(sev).upper(), 0.0)
        causal = dr.get("causal_result") or {}
        causal_conf = float(causal.get("confidence", 0.5) or 0.5)
        accuracy = round(0.5 * (1.0 - sev_penalty) + 0.5 * causal_conf, 4)

        # --- 2. 深度 (0.2)：结论数 + ToT分支数 + 抽取规则数 ---
        n_conclusions = len(causal.get("conclusions", []) or [])
        tot = dr.get("tot_result") or {}
        n_branches = int(tot.get("branches_evaluated", 0) or 0)
        n_extracted = len(dr.get("extracted_rules", []) or [])
        depth = round(min(1.0, (n_conclusions / 10.0
                                + n_branches / 8.0
                                + n_extracted / 5.0) / 3.0), 4)

        # --- 3. 创新 (0.2)：注入新规则 + ToT次优路径 + 因果链分支 ---
        injection = dr.get("pipeline_report") or {}
        n_injected = int((injection.get("cross_validation") or {}).get(
            "injected_rules", 0) or 0)
        n_runner_ups = len(tot.get("runner_ups", []) or [])
        n_causal_branches = int(tot.get("causal_branches", 0) or 0)
        innovation = round(min(1.0, (
            n_injected / 3.0 + n_runner_ups / 3.0
            + n_causal_branches / 3.0) / 3.0), 4)

        # --- 4. 实用 (0.2)：响应长度最优区间 + 兑现反馈 ---
        resp_len = len(content or "")
        if resp_len < 50:
            length_score = resp_len / 50.0 * 0.5
        elif resp_len > 2000:
            length_score = 0.7
        else:
            length_score = min(1.0, 0.5 + (resp_len - 50) / 300.0 * 0.5)
        ff = dv.get("fulfillment_feedback") or {}
        ff_note = str(ff.get("note", ""))
        ff_score = 1.0 if "success" in ff_note else 0.3
        practicality = round(0.5 * length_score + 0.5 * ff_score, 4)

        # --- 5. 完整 (0.1)：S4/S5 字段齐全度 ---
        s4_keys = ["extracted_rules", "causal_result", "simulation_result",
                    "pipeline_report", "evolution_report", "functional_digestion"]
        s4_present = sum(1 for k in s4_keys if dr.get(k) is not None)
        s5_keys = ["coherence_check", "rule_writeback", "portable_summary",
                    "fulfillment_feedback"]
        s5_present = sum(1 for k in s5_keys if dv.get(k) is not None)
        completeness = round(
            (s4_present / len(s4_keys) + s5_present / len(s5_keys)) / 2.0, 4)

        # --- 加权总分 ---
        total = round(
            accuracy * 0.3 + depth * 0.2 + innovation * 0.2
            + practicality * 0.2 + completeness * 0.1, 4)

        if total >= 0.85:
            category = "high"
        elif total >= 0.65:
            category = "medium_high"
        elif total >= 0.40:
            category = "medium"
        else:
            category = "low"

        return {
            "total_score": total,
            "category": category,
            "dimensions": {
                "accuracy": accuracy,
                "depth": depth,
                "innovation": innovation,
                "practicality": practicality,
                "completeness": completeness,
            },
            "weights": {
                "accuracy": 0.3, "depth": 0.2, "innovation": 0.2,
                "practicality": 0.2, "completeness": 0.1,
            },
            "sources": {
                "severity": str(sev),
                "conclusions": n_conclusions,
                "branches": n_branches,
                "extracted_rules": n_extracted,
                "injected_rules": n_injected,
                "runner_ups": n_runner_ups,
                "causal_branches": n_causal_branches,
                "response_length": resp_len,
                "fulfillment": ff_note,
            },
        }
    
    def _enhance_response_with_disclaimer(self, response: str, deliverable_result: Dict) -> str:
        """增强最终响应，添加说明"""
        source_type = deliverable_result.get("source_type", "unknown")
        
        if source_type == "knowledge":
            # 知识库内容，直接返回
            return response
        elif source_type == "inspiration":
            # 灵感内容，加上说明
            return response
        else:
            # 未学习内容，已经说明过了
            return response
    
    def analyze_complexity(self, user_input: str, context_tokens: List[int] = None) -> Dict[str, Any]:
        """
        轻量级复杂度分析（左脑向右脑发起的"复杂度质询"）
        
        这是左脑和右脑之间的一次握手协议：
        - 左脑先接球：快速理解用户意图，给出初步响应
        - 左脑向右脑发起"复杂度质询"：把当前问题抛给右脑，问"这个需要你想吗？"
        - 右脑用自己的推理能力评估：快速扫一遍问题，结合记忆库上下文，判断是否需要启动深度推理链路
        
        Args:
            user_input: 用户输入文本
            context_tokens: 上下文Token序列（可选）
        
        Returns:
            复杂度分析结果：
            - 'complexity': 复杂度等级 (simple, medium, deep, deliverable)
            - 'needs_deep_reason': 是否需要深度推理 (True/False)
            - 'reason': 评估理由
            - 'confidence': 评估置信度 (0-1)
        """
        print(f"[右脑] 接收复杂度质询: {user_input[:30]}...")
        
        complexity = 'simple'
        needs_deep_reason = False
        reason = "简单问题，左脑可直接处理"
        confidence = 0.8
        
        # 1. 检查关键词特征
        deep_keywords = ['分析', '深度', '思考', '架构', '设计', '方案', '交付', '帮我', '详细']
        medium_keywords = ['什么', '怎么', '如何', '为什么', '解释', '说明']
        
        input_lower = user_input.lower()
        
        # 2. 基于关键词判断
        if any(kw in input_lower for kw in deep_keywords):
            complexity = 'deep'
            needs_deep_reason = True
            reason = "检测到深度思考关键词"
            confidence = 0.85
            
        elif any(kw in input_lower for kw in medium_keywords):
            complexity = 'medium'
            needs_deep_reason = False
            reason = "需要中等程度的思考"
            confidence = 0.75
        
        # 3. 基于上下文检查（如果有上下文）
        if context_tokens and len(context_tokens) > 0:
            # 检查上下文中是否有工作/学习相关内容
            context_str = str(context_tokens)
            if 'work' in context_str or 'learning' in context_str:
                complexity = 'deliverable'
                needs_deep_reason = True
                reason = "上下文显示当前处于工作/学习任务中"
                confidence = 0.9
        
        # 4. 基于知识库检查
        for topic in self.knowledge_base:
            if topic.lower() in input_lower:
                # 如果问题涉及已知知识，可能需要深度推理
                complexity = 'medium' if complexity == 'simple' else complexity
                needs_deep_reason = True
                reason = f"涉及已知话题: {topic}"
                confidence = min(confidence + 0.1, 0.95)
                break
        
        # 5. 基于问题长度和复杂度
        if len(user_input) > 50:
            # 长问题通常需要更多思考
            if complexity == 'simple':
                complexity = 'medium'
                reason = "问题较长，需要更多处理"
                confidence = min(confidence + 0.05, 0.95)
        
        print(f"[右脑] 复杂度分析完成: {complexity} (需要深度推理: {needs_deep_reason})")
        
        return {
            'complexity': complexity,
            'needs_deep_reason': needs_deep_reason,
            'reason': reason,
            'confidence': confidence
        }
    
    def attach_esra(self, controller) -> None:
        """ESRA 测试注入口（鸭式，与既有 attach_* 同族）"""
        self.esra = controller

    def deep_reason(self, user_input: str, task_type: str = 'general', **kwargs) -> Dict[str, Any]:
        """
        简化的深度推理接口（用于模式调用）
        
        Args:
            user_input: 用户输入文本
            task_type: 任务类型（general, reasoning, deep_thinking, analysis等）
            **kwargs: 额外参数
        
        Returns:
            包含推理结果的字典
        """
        # ESRA 影子模式：仅观测调度决策，不改道现有推理路径
        _esra_decision = None
        if self.esra is not None:
            try:
                from elr_sellm.core_dev.esra_controller import TaskFeatures
                _f = TaskFeatures(
                    uncert=kwargs.get("uncertainty", 0.5),
                    data=kwargs.get("data_richness", 0.5),
                    prec=kwargs.get("precision_req", 0.5),
                    novel=kwargs.get("novelty", 0.5),
                    complexity=kwargs.get("complexity", 0.5))
                _ld, _cf, _rs = self.esra.select(
                    _f, mind_state=kwargs.get("mind_state"),
                    user_override=kwargs.get("user_override"),
                    task_id=kwargs.get("task_id", ""))
                _esra_decision = {"leader": _ld, "confidence": _cf,
                                  "reason": _rs}
            except Exception:
                _esra_decision = None

        # 构建标准化任务包
        task_packet = {
            "raw_text": user_input,
            "semantic_label": self._get_semantic_label(task_type),
            "intent_id": f"task_{task_type}",
            "emotion_vector": [],
            "token_ids": [],
            "context_note": kwargs.get("context_note", []),
            "need_deep_reason": True,
            "scene_context": kwargs.get("scene_context", {})
        }
        
        # 调用主处理方法
        result = self.process_semantic_task(task_packet)
        
        # 提取关键结果
        out = {
            "status": result.get("status"),
            "response": result.get("final_response", ""),
            "topic": result.get("topic", "general"),
            "thinking_mode": result.get("thinking_plan", {}).get("thinking_mode", "unknown"),
            "processing_time": result.get("processing_time", 0)
        }
        if _esra_decision is not None:
            out["esra_decision"] = _esra_decision
        return out
    
    def _get_semantic_label(self, task_type: str) -> str:
        """根据任务类型获取语义标签"""
        label_map = {
            'general': '日常闲聊',
            'reasoning': '深度推理',
            'deep_thinking': '深度思考',
            'analysis': '分析任务',
            'creative': '创意生成',
            'planning': '规划任务',
            'problem_solving': '问题解决'
        }
        return label_map.get(task_type, '日常闲聊')
    
    def _check_local_capability(self, task_type: str, complexity: str) -> Dict[str, Any]:
        """
        检查本地能力模型是否可以处理该任务
        
        Args:
            task_type: 任务类型
            complexity: 复杂度等级
        
        Returns:
            本地能力检查结果
        """
        # 本地能力配置
        local_capabilities = {
            'general': {'simple': True, 'medium': True, 'deep': False, 'deliverable': False},
            'work_studio': {'simple': True, 'medium': True, 'deep': False, 'deliverable': False},
            'learning': {'simple': True, 'medium': True, 'deep': False, 'deliverable': False},
            'enterprise': {'simple': False, 'medium': False, 'deep': False, 'deliverable': False}
        }
        
        can_handle = local_capabilities.get(task_type, {}).get(complexity, False)
        confidence = 0.9 if can_handle else 0.3
        
        return {
            'can_handle': can_handle,
            'confidence': confidence,
            'max_complexity': 'medium' if task_type != 'enterprise' else 'none',
            'supported_tasks': ['simple_reasoning', 'text_generation', 'knowledge_retrieval']
        }
    
    def evaluate_cost(self, task_type: str, estimated_duration: float = None, 
                      complexity: str = 'medium') -> Dict[str, Any]:
        """
        成本评估模块 - 成本闸门设计（右脑新职责）
        
        在分发任务前进行成本分析，选择性价比最高的执行方案。
        策略：先检查本地能力，本地能完成的部分先使用本地，其余交给云端。
        
        Args:
            task_type: 任务类型（work_studio, learning, enterprise, general）
            estimated_duration: 预计时长（小时），None表示自动估算
            complexity: 复杂度等级（simple, medium, deep, deliverable）
        
        Returns:
            成本评估结果：
            - 'execution_plan': 执行计划（local, cloud, hybrid）
            - 'primary_platform': 主执行平台
            - 'secondary_platform': 次执行平台（混合模式下）
            - 'local_share': 本地处理比例（0-1）
            - 'cloud_share': 云端处理比例（0-1）
            - 'estimated_cost': 预计成本（元）
            - 'estimated_duration': 预计时长（小时）
            - 'confidence': 评估置信度
            - 'reason': 推荐理由
        """
        print(f"[右脑] 成本评估启动: 任务类型={task_type}, 复杂度={complexity}")
        
        # 云平台配置
        cloud_providers = {
            'local': {
                'name': '本地算力',
                'cost_per_hour': 0,
                'capacity': 'low',
                'max_duration': 2,
                'description': '本地轻量推理'
            },
            'aliyun': {
                'name': '阿里云',
                'cost_per_hour': 1.5,
                'capacity': 'high',
                'max_duration': 100,
                'description': '弹性算力，适合重计算任务'
            },
            'tencent': {
                'name': '腾讯云 Cloud Studio',
                'cost_per_hour': 1.2,
                'capacity': 'medium',
                'max_duration': 24,
                'description': '学习平台，适合教学任务'
            },
            'azure': {
                'name': '微软 Azure',
                'cost_per_hour': 2.0,
                'capacity': 'enterprise',
                'max_duration': 1000,
                'description': '企业级平台，适合大规模部署'
            }
        }
        
        # 自动估算时长
        if estimated_duration is None:
            duration_map = {
                'simple': 0.1,
                'medium': 0.5,
                'deep': 2.0,
                'deliverable': 8.0
            }
            estimated_duration = duration_map.get(complexity, 0.5)
        
        # 检查本地能力
        local_check = self._check_local_capability(task_type, complexity)
        can_use_local = local_check['can_handle']
        
        # 根据任务类型确定目标云端平台
        target_cloud = 'aliyun'  # 默认
        if task_type == 'learning':
            target_cloud = 'tencent'
        elif task_type == 'enterprise':
            target_cloud = 'azure'
        
        # 执行策略决策
        execution_plan = 'local'
        primary_platform = 'local'
        secondary_platform = None
        local_share = 1.0
        cloud_share = 0.0
        
        if not can_use_local:
            # 本地无法处理，完全使用云端
            execution_plan = 'cloud'
            primary_platform = target_cloud
            local_share = 0.0
            cloud_share = 1.0
        
        elif complexity in ['deep', 'deliverable']:
            # 本地可以处理部分，但任务较复杂，采用混合模式
            execution_plan = 'hybrid'
            primary_platform = 'local'
            secondary_platform = target_cloud
            
            # 根据复杂度分配处理比例
            if complexity == 'deep':
                local_share = 0.4  # 本地处理40%
                cloud_share = 0.6   # 云端处理60%
            else:  # deliverable
                local_share = 0.3  # 本地处理30%
                cloud_share = 0.7   # 云端处理70%
        
        # 计算预计成本（仅云端部分产生费用）
        platform_info = cloud_providers[secondary_platform] if secondary_platform else cloud_providers[primary_platform]
        cloud_duration = estimated_duration * cloud_share
        estimated_cost = platform_info['cost_per_hour'] * cloud_duration
        
        # 构建结果
        result = {
            'execution_plan': execution_plan,
            'primary_platform': primary_platform,
            'secondary_platform': secondary_platform,
            'primary_platform_name': cloud_providers[primary_platform]['name'],
            'secondary_platform_name': cloud_providers[secondary_platform]['name'] if secondary_platform else None,
            'local_share': local_share,
            'cloud_share': cloud_share,
            'estimated_cost': round(estimated_cost, 2),
            'estimated_duration': round(estimated_duration, 2),
            'complexity': complexity,
            'confidence': 0.85 + (0.1 if task_type in ['work_studio', 'learning'] else 0),
            'reason': self._generate_execution_reason(execution_plan, task_type, complexity, local_share, cloud_share),
            'capacity': platform_info['capacity'],
            'local_capability': local_check
        }
        
        print(f"[右脑] 成本评估完成: 执行计划={execution_plan}, 主平台={cloud_providers[primary_platform]['name']}, "
              f"预计成本={estimated_cost:.2f}元, 预计时长={estimated_duration:.2f}小时")
        
        return result
    
    def _generate_execution_reason(self, plan: str, task_type: str, complexity: str, 
                                   local_share: float, cloud_share: float) -> str:
        """生成执行计划理由"""
        reasons = []
        
        if plan == 'local':
            reasons.append(f"本地能力可处理该{task_type}任务（复杂度：{complexity}）")
            reasons.append("将完全使用本地模型执行")
        
        elif plan == 'cloud':
            reasons.append(f"本地能力无法处理该{task_type}任务（复杂度：{complexity}）")
            reasons.append("将完全使用云端算力执行")
        
        else:  # hybrid
            reasons.append(f"采用混合执行策略处理{task_type}任务（复杂度：{complexity}）")
            reasons.append(f"本地处理 {int(local_share * 100)}%（预处理、简单推理）")
            reasons.append(f"云端处理 {int(cloud_share * 100)}%（深度推理、交付物生成）")
            reasons.append("最终交付物将由各端结果合成")
        
        return "\n".join(reasons)
    
    def get_cost_estimate(self, user_input: str, task_type: str = 'general') -> Dict[str, Any]:
        """
        获取任务成本估算（简化接口）
        
        Args:
            user_input: 用户输入
            task_type: 任务类型
        
        Returns:
            成本估算结果
        """
        # 先进行复杂度分析
        complexity_result = self.analyze_complexity(user_input)
        complexity = complexity_result.get('complexity', 'medium')
        
        # 再进行成本评估
        return self.evaluate_cost(task_type, complexity=complexity)
    
    def get_status(self) -> Dict[str, Any]:
        """获取状态"""
        return {
            "initialized": self.initialized,
            "deep_thinking_count": self.deep_thinking_count
        }


# 全局实例
_right_brain_instance: Optional[RightBrain] = None


def get_right_brain() -> RightBrain:
    """获取右脑全局实例"""
    global _right_brain_instance
    if _right_brain_instance is None:
        _right_brain_instance = RightBrain()
    return _right_brain_instance


def get_global_right_brain() -> RightBrain:
    """获取右脑全局实例（别名）"""
    return get_right_brain()


# 测试
if __name__ == "__main__":
    print("===== 右脑测试 =====")
    brain = get_right_brain()
    
    test_packet = {
        "raw_text": "什么是和清寂静",
        "semantic_label": "知识查询",
        "context_note": ["用户想了解ELR核心理念"],
        "need_deep_reason": True
    }
    
    result = brain.process_semantic_task(test_packet)
    print(f"\n最终响应: {result.get('final_response')}")
