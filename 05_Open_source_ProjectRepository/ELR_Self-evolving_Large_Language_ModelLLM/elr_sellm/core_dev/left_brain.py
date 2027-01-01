"""
ELR-SELLM 左脑模块 - 外交官 + 碳基对话语义桥 + 前置语义理解调度中枢

按开发规范实现：
- 优先调用底层Transformer语义内核，完成全量语义解析、意图识别、情绪判定、上下文梳理
- 轻量化可自主解决的普通对话/简单问答：左脑自行应答，仅同步结果给右脑，禁止触发右脑深度思考
- 识别到复杂需求：左脑追加语义解析注释、意图标签、场景上下文，封装标准化推理报文转发至右脑
- 外交官功能：主动检查工作/学习任务进度，组织语言主动汇报给用户
- 感受型左脑：基于神经网络的心境状态感知与多轮对话链管理
"""

import time
import threading
import os
from typing import Dict, Any, Optional, List, Tuple

# 导入深度语义理解引擎
try:
    from elr_sellm.core.deep_semantic_transformer import get_semantic_engine
    DEEP_SEMANTIC_AVAILABLE = True
except (ImportError, OSError):  # OSError: 可选依赖DLL加载失败（如torch损坏）同样降级
    DEEP_SEMANTIC_AVAILABLE = False

# 导入共享Token系统
try:
    from elr_sellm.core.token_system import get_global_tokenizer, get_global_context
    TOKEN_SYSTEM_AVAILABLE = True
except (ImportError, OSError):  # OSError: 可选依赖DLL加载失败（如torch损坏）同样降级
    TOKEN_SYSTEM_AVAILABLE = False

# 导入多轮语义引擎（开发版）
try:
    from elr_sellm.core_dev.multi_turn_semantic_engine import get_global_semantic_engine
    SEMANTIC_ENGINE_AVAILABLE = True
except (ImportError, OSError):  # OSError: 可选依赖DLL加载失败（如torch损坏）同样降级
    SEMANTIC_ENGINE_AVAILABLE = False

# 导入右脑
try:
    from elr_sellm.core.right_brain import get_right_brain
    RIGHT_BRAIN_AVAILABLE = True
except (ImportError, OSError):  # OSError: 可选依赖DLL加载失败（如torch损坏）同样降级
    RIGHT_BRAIN_AVAILABLE = False

# 导入话题上下文管理器
try:
    from elr_sellm.core.topic_context_manager import get_global_topic_manager
    TOPIC_MANAGER_AVAILABLE = True
except (ImportError, OSError):  # OSError: 可选依赖DLL加载失败（如torch损坏）同样降级
    TOPIC_MANAGER_AVAILABLE = False

# 导入任务调度器
try:
    from elr_sellm.core.task_scheduler import get_global_task_scheduler
    TASK_SCHEDULER_AVAILABLE = True
except (ImportError, OSError):  # OSError: 可选依赖DLL加载失败（如torch损坏）同样降级
    TASK_SCHEDULER_AVAILABLE = False

# 导入异步对话处理器
try:
    from elr_sellm.core.async_dialog_processor import get_global_async_processor
    ASYNC_DIALOG_AVAILABLE = True
except (ImportError, OSError):  # OSError: 可选依赖DLL加载失败（如torch损坏）同样降级
    ASYNC_DIALOG_AVAILABLE = False

# 导入对话链管理器
try:
    from elr_sellm.core.dialogue_chain_manager import get_global_chain_manager
    CHAIN_MANAGER_AVAILABLE = True
except (ImportError, OSError):  # OSError: 可选依赖DLL加载失败（如torch损坏）同样降级
    CHAIN_MANAGER_AVAILABLE = False

# 导入训练样本管理器
try:
    from elr_sellm.core.training_sample_manager import get_global_training_manager
    TRAINING_MANAGER_AVAILABLE = True
except (ImportError, OSError):  # OSError: 可选依赖DLL加载失败（如torch损坏）同样降级
    TRAINING_MANAGER_AVAILABLE = False

# 导入QwenLoRATrainer（用于左脑语义理解增强）
# 2026-09-11: ELR_DISABLE_LLM 开关——开发测试时设 ELR_DISABLE_LLM=1 跳过 LLM 加载
import os as _os
_llm_disabled = _os.environ.get("ELR_DISABLE_LLM", "0") == "1"

if _llm_disabled:
    print("[左脑] ELR_DISABLE_LLM=1：跳过 QwenLoRATrainer 导入，开发测试轻量模式")
    QWEN_TRAINER_AVAILABLE = False
else:
    try:
        from elr_sellm.core_dev.qwen_lora_trainer import QwenLoRATrainer, TrainingConfig, TaskData
        QWEN_TRAINER_AVAILABLE = True
    except (ImportError, OSError):  # OSError: 可选依赖DLL加载失败（如torch损坏）同样降级
        QWEN_TRAINER_AVAILABLE = False

# 导入神经网络模块（感受型左脑核心）
try:
    from elr_sellm.core_dev.neural_modules import (
        get_mind_network, 
        SemanticEncoder,
        EmotionPerceptionNetwork,
        IntentRecognitionNetwork,
        MemoryRetrievalNetwork,
        MemoryFusionNetwork,
        MindStateNetwork
    )
    NEURAL_MODULES_AVAILABLE = True
except (ImportError, OSError):  # OSError: 可选依赖DLL加载失败（如torch损坏）同样降级
    NEURAL_MODULES_AVAILABLE = False


class LeftBrain:
    """
    左脑 - 外交官 + 前置语义理解调度中枢
    功能：
    - 语义解析、分类、调度
    - 简单问题快速应答
    - 复杂需求打包转发给右脑
    - 多轮上下文记忆与话题相关性检测
    """
    
    def __init__(self, knowledge_base=None):
        """
        Args:
            knowledge_base: 外部注入的知识库（可选，CarbonSiliconController 适配）
        """
        # ===== CarbonSiliconController 适配器状态 =====
        # 控制器通过 .started / start() / stop() 管理生命周期
        self.started = False
        # 待处理查询缓存（submit_query 写入，get_response 消费）
        self._pending_query = None
        # 最近一次即时回应缓存
        self._last_response = None
        # 外部注入的知识库
        self.knowledge_base = knowledge_base

        # ===== QwenLoRATrainer 集成（优先初始化，确保模型先加载，供后续组件复用）=====
        self.qwen_trainer = None
        self.trainer_ready = False
        self.training_in_progress = False
        
        if QWEN_TRAINER_AVAILABLE:
            try:
                self._initialize_qwen_trainer()
            except Exception as e:
                print(f"[左脑] QwenLoRATrainer初始化失败: {e}")
                self.qwen_trainer = None
                self.trainer_ready = False
        
        # 硅基方案存储
        self.silicon_proposals = []
        self.deliverable_ready = False
        self.deliverable_candidates = []
        self.collaborative_goal = None
        self.progress_indicators = []
        self.last_user_input_time = time.time()
        
        # 深度语义引擎（现在可以复用QwenLoRATrainer已加载的模型）
        if DEEP_SEMANTIC_AVAILABLE:
            self.semantic_engine = get_semantic_engine()
            print("[左脑] 深度语义理解引擎已加载")
        else:
            self.semantic_engine = None
        
        # 共享Token系统
        if TOKEN_SYSTEM_AVAILABLE:
            self.tokenizer = get_global_tokenizer()
            self.shared_context = get_global_context()
            print("[左脑] 共享Token系统已加载")
        else:
            self.tokenizer = None
            self.shared_context = None
        
        # 多轮语义引擎（用于自主推理）
        if SEMANTIC_ENGINE_AVAILABLE:
            self.multi_turn_semantic_engine = get_global_semantic_engine()
            self.semantic_dialogue_id = None
            print("[左脑] 多轮语义引擎已加载")
        else:
            self.multi_turn_semantic_engine = None
            self.semantic_dialogue_id = None
        
        # 右脑引用
        self.right_brain = None
        if RIGHT_BRAIN_AVAILABLE:
            self.right_brain = get_right_brain()
            print("[左脑] 右脑接口已连接")
        
        # LLM模型引用
        self.llm_model = None
        
        # 需求分级判定规则库
        self.demand_levels = {
            "simple": ["你好", "嗨", "哈喽", "hello", "再见", "拜拜", "谢谢"],
            "medium": ["什么是", "怎么", "如何", "为什么"],
            "deep": ["分析", "深度", "思考", "架构", "设计", "方案", "交付", "帮我",
                     "深度思考", "请思考", "需要思考", "认真思考"],
            "deliverable": ["架构设计", "方案开发", "代码编写", "文档撰写"]
        }
        
        # 模式-思考深度偏好映射
        self.mode_thinking_preferences = {
            'partner': {
                'min_depth': 'simple',
                'max_depth': 'medium',
                'default': 'simple',
                'triggers': ['深度', '分析', '复杂', '详细']
            },
            'work': {
                'min_depth': 'medium',
                'max_depth': 'deliverable',
                'default': 'deep',
                'triggers': ['架构', '方案', '交付', '设计']
            },
            'learning': {
                'min_depth': 'deep',
                'max_depth': 'deliverable',
                'default': 'deep',
                'triggers': ['学习', '教我', '记住', '训练']
            },
            'resonance': {
                'min_depth': 'medium',
                'max_depth': 'deliverable',
                'default': 'deep',
                'triggers': ['深度思考', '心流', '共振', '融合']
            }
        }
        
        # 知识库（用于快速应答）：内置为底，外部注入的条目覆盖/补充
        builtin_knowledge_base = {
            "和清寂静": "和清寂静是ELR的核心理念，包含和谐协同、清晰透明、恪守边界、冷静思考",
            "碳硅协同": "碳硅协同是碳基与硅基优势互补的协作方式，碳基提供思维锚点，硅基负责代码实现",
            "ELR": "ELR是启蒙灯塔运行时系统，基于和清寂静理念构建的碳硅协同智能系统",
            "左脑": "左脑负责快速响应、简单模式匹配，是系统的外交官",
            "右脑": "右脑负责深度思考、Tree of Thoughts推理和交付物生成",
        }
        if isinstance(self.knowledge_base, dict):
            # 外部注入优先：合并时注入条目覆盖同名内置条目
            merged = dict(builtin_knowledge_base)
            merged.update(self.knowledge_base)
            self.knowledge_base = merged
        else:
            self.knowledge_base = builtin_knowledge_base
        
        # 直接对话老师模式
        self.direct_teacher_mode = False
        
        # ===== 多轮上下文记忆（使用全局话题上下文管理器）=====
        # 当前话题ID
        self.current_topic_id = None
        # 当前对话轮次
        self.current_round = 0
        # 话题相似度阈值（与全局管理器一致）
        self.topic_similarity_threshold = 0.3
        
        # 话题上下文管理器
        self.topic_manager = None
        if TOPIC_MANAGER_AVAILABLE:
            self.topic_manager = get_global_topic_manager()
            print("[左脑] 话题上下文管理器已连接")
        
        # 任务调度器
        self.task_scheduler = None
        if TASK_SCHEDULER_AVAILABLE:
            self.task_scheduler = get_global_task_scheduler()
            print("[左脑] 任务调度器已连接")
        
        # 主动对话回调（用于硅基主动发起对话）
        self.on_active_response = None
        
        # ===== 碳硅协同层级 =====
        # 协同层级定义
        self.collaboration_levels = {
            1: '思维跟随',  # L1: 被动理解
            2: '思维对话',  # L2: 主动互动
            3: '思维协作',  # L3: 协同推理
            4: '思维融合'   # L4: 同频共振
        }
        
        # 当前协同层级
        self.current_collaboration_level = 1
        
        # 碳基方案存储（用于方案比较）
        self.carbon_proposals = []  # [{'content': str, 'timestamp': float, 'quality': float}]
        
        # ===== 主动对话相关 =====
        # 主动对话超时时间（秒），默认5分钟（测试时用1分钟）
        self.proactive_timeout_seconds = 60  # 1分钟（测试用）
        # 是否有活跃对话（用于判断是否需要主动对话）
        self.has_active_conversation = False
        
        # ===== 感受型左脑神经网络模块 =====
        # 心境状态网络（基于神经网络的心境感知）
        self.mind_network = None
        self.mind_state = None
        self.memory_store = []  # 神经元记忆存储 [(mem_id, semantic_vector), ...]
        self.interaction_count = 0  # 交互次数（用于计算关系温度）
        self.trust_sync = 0.0  # 信任同步度
        
        if NEURAL_MODULES_AVAILABLE:
            try:
                self.mind_network = get_mind_network()
                print("[左脑] 心境状态网络已加载")
            except Exception as e:
                print(f"[左脑] 心境状态网络加载失败: {e}")
        
        # 对话链数据结构（维护多轮对话历史）
        self.dialogue_chain = {
            "turns": [],           # 对话轮次列表
            "topic": "",           # 当前话题
            "topic_history": [],   # 话题演变历史
            "user_intent": "",     # 用户当前意图
            "intent_history": [],  # 意图演变历史
            "emotion_tendency": "neutral",  # 情感倾向
            "relational_warmth": 0.0       # 关系温度
        }
        
        # 状态
        self.status = {
            "ready": True,
            "semantic_engine": DEEP_SEMANTIC_AVAILABLE,
            "token_system": TOKEN_SYSTEM_AVAILABLE,
            "right_brain_connected": RIGHT_BRAIN_AVAILABLE,
            "topic_manager_available": TOPIC_MANAGER_AVAILABLE,
            "task_scheduler_available": TASK_SCHEDULER_AVAILABLE,
            "qwen_trainer_available": QWEN_TRAINER_AVAILABLE,
            "trainer_ready": self.trainer_ready,
            "neural_modules_available": NEURAL_MODULES_AVAILABLE,
            "mind_network_ready": self.mind_network is not None
        }
        
        # 启动外交官主动检查线程
        self._start_diplomat_thread()
        
        print("[左脑] 已初始化完成")
        print("[左脑] 多轮上下文记忆系统已就绪（支持100话题×100轮）")
        print("[左脑] 外交官模块已启动，支持主动对话和进度汇报")
        if self.mind_network:
            print("[左脑] 感受型左脑神经网络模块已就绪")
    
    def _initialize_qwen_trainer(self):
        """初始化QwenLoRATrainer用于增强语义理解能力"""
        print("[左脑] 初始化QwenLoRATrainer...")
        
        # 创建训练配置 - 使用本地模型进行自蒸馏
        # 相对路径：模型目录为 ELR 根（项目根上一级）下的 ModelScope_Models，随盘符/机器移植
        local_model_path = os.path.join(
            os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")),
            "ModelScope_Models", "qwen", "Qwen2-0___5B-Instruct")
        
        # 本地模型必须带 config.json 才算可加载；空目录 / 目录不存在都按“未安装”处理
        has_local_model = os.path.isdir(local_model_path) and os.path.isfile(
            os.path.join(local_model_path, "config.json"))
        allow_remote = os.environ.get("ELR_ALLOW_LLM_DOWNLOAD", "0") == "1"

        if has_local_model:
            config = TrainingConfig(
                model_name=local_model_path,
                tokenizer_name=local_model_path,
                teacher_model_name=local_model_path,  # 使用同一模型作为教师（自蒸馏）
                batch_size=4,
                num_epochs=10,
                learning_rate=2e-4,
                lora_r=8,
                lora_alpha=32,
                use_distillation=True,   # 启用自蒸馏！
                distillation_weight=0.4,
                multitask_weight=0.5,
                supervised_weight=0.1
            )
            print("[左脑] 已配置自蒸馏模式（本地模型）")
        elif allow_remote:
            # 仅在显式放行时才使用远程模型（模型标识统一为 Qwen2-0.5B-Instruct）
            config = TrainingConfig(
                model_name="Qwen/Qwen2-0.5B-Instruct",
                batch_size=4,
                num_epochs=10,
                learning_rate=2e-4,
                lora_r=8,
                lora_alpha=32,
                use_distillation=False,
                distillation_weight=0.0,
                multitask_weight=0.8,
                supervised_weight=0.2
            )
            print("[左脑] 本地模型未安装，按 ELR_ALLOW_LLM_DOWNLOAD=1 启用远程加载")
        else:
            # 无本地模型且未显式放行远程：直接离线降级，不创建 Trainer、不触网
            self.qwen_trainer = None
            self.trainer_ready = False
            print(f"[左脑] 未检测到本地模型: {local_model_path}")
            print("[左脑] 离线降级：跳过 Qwen 加载，使用备用语义理解方案"
                  "（如需联网下载，设置 ELR_ALLOW_LLM_DOWNLOAD=1）")
            return
        
        # 创建训练器
        self.qwen_trainer = QwenLoRATrainer(config)
        
        # 检查依赖是否就绪
        if self.qwen_trainer.dependencies_ready:
            # 加载Tokenizer和模型
            try:
                self.qwen_trainer.load_tokenizer()
                self.qwen_trainer.load_model(load_teacher=config.use_distillation)
                self.qwen_trainer.apply_lora()
                self.qwen_trainer.prepare_optimizer()
                self.trainer_ready = True
                print("[左脑] QwenLoRATrainer初始化成功")
                print(f"[左脑] 训练器配置: {config.model_name} + LoRA(r={config.lora_r}, alpha={config.lora_alpha})")
                
                # ========== 将加载的模型注册到capability_manager的model_pool中 ==========
                # 这样对话处理器就可以调用这个已加载的Qwen模型
                try:
                    from elr_sellm.core_dev.capability_manager import get_global_capability_manager
                    capability_manager = get_global_capability_manager()
                    
                    # 提取模型信息
                    model_id = "Qwen2-0.5B-Instruct"
                    
                    # 使用PEFT包装后的模型（如果已应用LoRA）
                    model_to_register = self.qwen_trainer.peft_model if self.qwen_trainer.peft_model else self.qwen_trainer.model
                    device = "cuda" if next(model_to_register.parameters()).is_cuda else "cpu"
                    
                    # 注册到模型池
                    capability_manager.model_pool[model_id] = {
                        'path': config.model_name,
                        'type': 'llm',
                        'model': model_to_register,
                        'tokenizer': self.qwen_trainer.tokenizer,
                        'device': device,
                        'loaded': True,
                        'timestamp': time.time()
                    }
                    
                    print(f"[左脑] Qwen模型已注册到能力管理器: {model_id}")
                    print(f"[左脑] 模型设备: {device}")
                    print(f"[左脑] 当前模型池: {list(capability_manager.model_pool.keys())}")
                except Exception as e:
                    print(f"[左脑] 注册模型到能力管理器失败: {e}")
                
            except Exception as e:
                print(f"[左脑] QwenLoRATrainer加载模型失败: {e}")
                self.trainer_ready = False
                self.qwen_trainer = None
                print("[左脑] 将使用备用语义理解方案")
        else:
            self.trainer_ready = False
            print("[左脑] QwenLoRATrainer依赖未就绪，将使用备用语义理解方案")
    
    def _enhanced_semantic_analysis(self, text: str, task_type: str = "semantic_understanding") -> Dict[str, Any]:
        """使用QwenLoRATrainer进行增强语义分析
        
        Args:
            text: 待分析文本
            task_type: 任务类型（semantic_understanding/emotion_analysis/relation_extraction/stage_feature）
        
        Returns:
            包含分析结果的字典
        """
        if not self.trainer_ready or not self.qwen_trainer:
            # 训练器未就绪，返回基础分析结果
            return self._basic_semantic_analysis(text)
        
        try:
            # 使用QwenLoRATrainer进行预测
            result = self.qwen_trainer.predict(task_type, text)
            
            # 解析预测结果
            analysis = {
                "task_type": task_type,
                "confidence": result.get("confidence", 0.0),
                "prediction": result.get("prediction", ""),
                "probabilities": result.get("probabilities", []),
                "semantic_vector": result.get("semantic_vector", []),
                "processed": True
            }
            
            # 根据任务类型添加特定结果
            if task_type == "semantic_understanding":
                analysis["intent"] = result.get("intent", "")
                analysis["intent_label"] = result.get("intent_label", 0)
            elif task_type == "emotion_analysis":
                analysis["emotion"] = result.get("emotion", "")
                analysis["emotion_label"] = result.get("emotion_label", 0)
            elif task_type == "relation_extraction":
                analysis["relations"] = result.get("relations", [])
            elif task_type == "stage_feature":
                analysis["stage"] = result.get("stage", "")
                analysis["features"] = result.get("features", [])
            
            return analysis
            
        except Exception as e:
            print(f"[左脑] 增强语义分析失败: {e}")
            return self._basic_semantic_analysis(text)
    
    def _basic_semantic_analysis(self, text: str) -> Dict[str, Any]:
        """基础语义分析（当QwenLoRATrainer不可用时的备用方案）"""
        return {
            "task_type": "basic",
            "confidence": 0.5,
            "prediction": "basic_analysis",
            "probabilities": [],
            "semantic_vector": [],
            "intent": "unknown",
            "intent_label": 6,
            "emotion": "neutral",
            "emotion_label": 2,
            "processed": False
        }
    
    def _train_with_samples(self, samples: List[Dict[str, Any]]):
        """使用样本训练左脑语义理解能力
        
        Args:
            samples: 训练样本列表，每个样本包含user_input, intent, emotion等字段
        """
        if not self.trainer_ready or not self.qwen_trainer:
            print("[左脑] 训练器未就绪，无法进行训练")
            return False
        
        if self.training_in_progress:
            print("[左脑] 训练正在进行中")
            return False
        
        try:
            self.training_in_progress = True
            print(f"[左脑] 开始训练，样本数: {len(samples)}")
            
            # 准备训练数据
            train_data = []
            for sample in samples:
                user_input = sample.get("user_input", "")
                intent = sample.get("intent", "unknown")
                emotion = sample.get("emotion", "neutral")
                
                # 添加语义理解任务
                if intent != "unknown":
                    train_data.append(TaskData(
                        task_name="semantic_understanding",
                        input_text=user_input,
                        labels={"intent": self._get_intent_label(intent)}
                    ))
                
                # 添加情感分析任务
                if emotion != "neutral":
                    train_data.append(TaskData(
                        task_name="emotion_analysis",
                        input_text=user_input,
                        labels={"emotion": self._get_emotion_label(emotion)}
                    ))
            
            if not train_data:
                print("[左脑] 没有可用的训练数据")
                self.training_in_progress = False
                return False
            
            # 执行训练（演示模式）
            self.qwen_trainer.train_demo(train_data)
            
            print("[左脑] 训练完成")
            self.training_in_progress = False
            return True
            
        except Exception as e:
            print(f"[左脑] 训练失败: {e}")
            self.training_in_progress = False
            return False
    
    def _get_intent_label(self, intent: str) -> int:
        """获取意图标签索引"""
        intent_labels = ["问答", "求助", "闲聊", "指令", "陈述", "疑问", "unknown"]
        return intent_labels.index(intent) if intent in intent_labels else 6
    
    def _get_emotion_label(self, emotion: str) -> int:
        """获取情感标签索引"""
        emotion_labels = ["正面", "负面", "中性", "喜悦", "悲伤", "愤怒", "焦虑", "迷茫", "信任", "抵触"]
        return emotion_labels.index(emotion) if emotion in emotion_labels else 2
    
    # ============================================================
    # CarbonSiliconController 适配器接口
    # 控制器契约：.started / start() / stop() /
    #           submit_query(user_input) /
    #           get_response(timeout) -> {content, need_deep_thinking, ...}
    # 注意：适配器只做"即时回应 + 需求分级"，深度思考由控制器编排
    #       调用右脑 submit_deep_task 完成，避免左右脑双重处理。
    # ============================================================

    def start(self):
        """启动左脑（当前为同步处理模型，仅置位标志；线程化在后续阶段实现）"""
        self.started = True
        print("[左脑] 外交官引擎已启动")

    def stop(self):
        """停止左脑"""
        self.started = False
        print("[左脑] 外交官引擎已停止")

    def submit_query(self, user_input: str):
        """
        控制器适配器：提交用户查询（缓存待处理）

        Args:
            user_input: 用户原始输入
        """
        self._pending_query = user_input

    def get_response(self, timeout: float = 5.0, current_mode: str = 'partner') -> Optional[Dict[str, Any]]:
        """
        控制器适配器：获取左脑即时回应

        流程：语义理解 → 需求分级（模式感知）
          - simple/medium：左脑快速应答，need_deep_thinking=False
          - deep/deliverable：给出即时回应 + 构建标准化任务包，
            need_deep_thinking=True（由控制器转交右脑）

        Args:
            timeout: 超时（兼容控制器契约，当前为同步处理）
            current_mode: 对话模式 partner/work/learning/resonance，
                          决定需求分级的深度上限（partner 最高 medium，
                          work/learning/resonance 可达 deep/deliverable）

        Returns:
            {
                "content": str,              # 即时回应文本
                "need_deep_thinking": bool,  # 是否需要右脑深度思考
                "demand_level": str,         # simple/medium/deep/deliverable
                "task_packet": dict|None,    # 深度任务包（need_deep_thinking=True 时）
            }
        """
        user_input = self._pending_query
        self._pending_query = None

        if not user_input:
            return self._last_response

        try:
            print("\n[左脑] ===== 接收用户输入（控制器编排）=====")
            print(f"[左脑] 输入内容: {user_input}")
            print(f"[左脑] 对话模式: {current_mode}")

            # 1. 语义解析分类
            understanding = self._semantic_understand(user_input, current_mode)
            demand_level = self._classify_demand_level(user_input, understanding, current_mode)
            print(f"[左脑] 需求级别: {demand_level}")

            # 2. 简单/中等需求：左脑自行快速应答
            if demand_level in ("simple", "medium"):
                quick_response = self._try_quick_response(user_input, understanding)
                content = self._generate_left_brain_response(user_input, quick_response)

                print("[左脑] 快速应答成功，同步结果给右脑")
                if self.right_brain:
                    try:
                        self.right_brain.sync_result(f"左脑快速应答: {content[:50]}")
                    except Exception:
                        pass

                self._update_shared_context(user_input, content, demand_level)

                self._last_response = {
                    "content": content,
                    "need_deep_thinking": False,
                    "demand_level": demand_level
                }
                return self._last_response

            # 3. 深度/交付物需求：即时回应 + 构建任务包（右脑处理交给控制器）
            task_packet = self._build_semantic_task_packet(
                user_input, understanding, demand_level
            )
            content = self._generate_left_brain_response(user_input, None)

            self._last_response = {
                "content": content,
                "need_deep_thinking": True,
                "demand_level": demand_level,
                "task_packet": task_packet,
                "understanding": understanding
            }
            return self._last_response

        except Exception as e:
            print(f"[左脑] get_response 处理出错: {e}")
            import traceback
            traceback.print_exc()
            fallback = self._fallback_response(user_input)
            self._last_response = {
                "content": fallback,
                "need_deep_thinking": False,
                "demand_level": "error"
            }
            return self._last_response

    def process_user_input(self, user_input: str) -> Dict[str, Any]:
        """
        处理用户输入 - 外交官核心流程
        
        Returns:
            处理结果，包含最终响应
        """
        start_time = time.time()
        print("\n[左脑] ===== 接收用户输入 =====")
        print(f"[左脑] 输入内容: {user_input}")
        
        try:
            # 1. 语义解析分类
            understanding = self._semantic_understand(user_input)
            demand_level = self._classify_demand_level(user_input, understanding)
            
            print(f"[左脑] 需求级别: {demand_level}")
            
            # 2. 检查是否为简单需求
            if demand_level == "simple" or demand_level == "medium":
                # 尝试快速应答
                quick_response = self._try_quick_response(user_input, understanding)
                
                # 使用统一的左脑回应生成方法（确保调用多轮语义引擎）
                final_response = self._generate_left_brain_response(user_input, quick_response)
                
                print("[左脑] 快速应答成功，同步结果给右脑")
                # 仅同步结果给右脑，不触发深度思考
                if self.right_brain:
                    self.right_brain.sync_result(f"左脑快速应答: {final_response[:50]}")
                
                # 更新共享上下文
                self._update_shared_context(user_input, final_response, demand_level)
                
                return {
                    "status": "quick_response",
                    "demand_level": demand_level,
                    "raw_input": user_input,
                    "understanding": understanding,
                    "final_response": final_response,
                    "processing_time": time.time() - start_time
                }
            
            # 3. 深度/交付物需求，打包转发给右脑
            print("[左脑] 需要右脑深度思考，构建语义任务包")
            task_packet = self._build_semantic_task_packet(user_input, understanding, demand_level)
            
            # 4. 投递任务给右脑
            right_brain_result = None
            if self.right_brain:
                right_brain_result = self.right_brain.process_semantic_task(task_packet)
                final_response = right_brain_result.get("final_response", self._fallback_response(user_input))
            else:
                final_response = self._fallback_response(user_input)
            
            # 5. 更新共享上下文
            self._update_shared_context(user_input, final_response, demand_level)
            
            return {
                "status": "deep_thinking",
                "demand_level": demand_level,
                "raw_input": user_input,
                "understanding": understanding,
                "task_packet": task_packet,
                "right_brain_result": right_brain_result,
                "final_response": final_response,
                "processing_time": time.time() - start_time
            }
            
        except Exception as e:
            print(f"[左脑] 处理出错: {e}")
            import traceback
            traceback.print_exc()
            fallback_response = self._fallback_response(user_input)
            self._update_shared_context(user_input, fallback_response, "error")
            return {
                "status": "error",
                "raw_input": user_input,
                "error": str(e),
                "final_response": fallback_response,
                "processing_time": time.time() - start_time
            }
    
    def _semantic_understand(self, user_input: str, current_mode: str = 'partner') -> Dict[str, Any]:
        """语义理解（调用底层Transformer语义内核 + QwenLoRATrainer增强分析）
        
        Args:
            user_input: 用户输入文本
            current_mode: 当前对话模式（用于模式感知的需求分级）
        
        Returns:
            包含语义理解结果和需求分级的字典
        """
        # 更新最后用户输入时间（用于主动对话超时检测）
        self.last_user_input_time = time.time()
        # 设置有活跃对话标志
        self.has_active_conversation = True
        
        # ===== 使用QwenLoRATrainer进行增强语义分析 =====
        enhanced_result = self._enhanced_semantic_analysis(user_input, "semantic_understanding")
        emotion_result = self._enhanced_semantic_analysis(user_input, "emotion_analysis")
        
        if self.semantic_engine:
            understanding = self.semantic_engine.understand(user_input)
        else:
            # 备用理解
            understanding = {
                "category": "general",
                "semantic_label": "日常闲聊",
                "needs_deep_thinking": False,
                "context_note": ["无附加注释"],
                "quick_response": None
            }
        
        # 融合增强分析结果
        understanding['enhanced_analysis'] = enhanced_result
        understanding['emotion_analysis'] = emotion_result
        understanding['intent'] = enhanced_result.get('intent', 'unknown')
        understanding['emotion'] = emotion_result.get('emotion', 'neutral')
        understanding['confidence'] = enhanced_result.get('confidence', 0.5)
        understanding['semantic_vector'] = enhanced_result.get('semantic_vector', [])
        
        # 进行模式感知的需求分级
        demand_level = self._classify_demand_level(user_input, understanding, current_mode)
        
        # 添加需求级别和是否需要深度思考的标记
        understanding['demand_level'] = demand_level
        understanding['needs_deep_reason'] = demand_level in ['deep', 'deliverable']
        
        # 根据增强分析结果优化需求分级
        if enhanced_result.get('confidence', 0) < 0.3:
            # 低置信度时，保守升级需求级别
            if demand_level == 'simple':
                demand_level = 'medium'
        
        understanding['demand_level'] = demand_level
        understanding['needs_deep_reason'] = demand_level in ['deep', 'deliverable']
        
        return understanding
    
    def _classify_demand_level(self, user_input: str, understanding: Dict[str, Any], 
                            current_mode: str = 'partner') -> str:
        """需求分级判定（模式感知版本）
        
        2026-09-11 修复：partner 模式下允许复杂查询触发 deep。
        规则：命中 ≥2 个 deep 关键词 AND 文本长度 ≥50 → 强制 deep，
        优先于 partner triggers 检查（避免 "分析" 等同时是 trigger 和 deep 的词被短路）。
        """
        # 获取当前模式的思考偏好
        preferences = self.mode_thinking_preferences.get(current_mode, {
            'min_depth': 'simple',
            'max_depth': 'medium',
            'default': 'simple',
            'triggers': []
        })
        
        # 先检查深度级（高复杂度信号优先于模式 triggers）
        _deep_hits = [kw for kw in self.demand_levels["deep"] if kw in user_input]
        if _deep_hits and len(_deep_hits) >= 2 and len(user_input) >= 50:
            return "deep"
        
        # 检查是否有模式特定的深度触发词
        for trigger in preferences['triggers']:
            if trigger in user_input:
                return preferences['max_depth']
        
        # 检查交付物级（仅在模式允许范围内）
        if preferences['max_depth'] == 'deliverable':
            for keyword in self.demand_levels["deliverable"]:
                if keyword in user_input:
                    return "deliverable"
        
        # 检查深度级
        if _deep_hits:
            return min(preferences['max_depth'], 'deep')
        
        # 检查语义引擎标记的深度思考需求
        if understanding.get("needs_deep_thinking", False):
            return preferences['max_depth']
        
        # 检查中等
        for keyword in self.demand_levels["medium"]:
            if keyword in user_input:
                # 确保不低于模式最小深度要求
                return min(preferences['max_depth'], max(preferences['min_depth'], 'medium'))
        
        # 返回模式默认深度
        return preferences['default']
    
    def _try_quick_response(self, user_input: str, understanding: Dict[str, Any]) -> Optional[str]:
        """
        尝试快速应答 - 结构化响应策略
        
        响应优先级：
        1. 知识库精确匹配
        2. 语义意图匹配
        3. 通用话题响应
        4. 礼貌回应
        5. 默认回应
        """
        input_clean = user_input.strip().lower()
        
        # 1. 知识库精确匹配
        for keyword, answer in self.knowledge_base.items():
            if keyword.lower() in input_clean:
                print(f"[左脑] 知识库匹配: {keyword}")
                return answer
        
        # 2. 语义意图匹配
        if understanding and 'category' in understanding:
            category = understanding['category']
            if category == 'question':
                return "这个问题很有意思，让我想想如何回答..."
            elif category == 'work':
                return "好的，这是个工作相关的话题，我们可以深入探讨。"
            elif category == 'learning':
                return "学习是个好话题！你想了解什么内容呢？"
        
        # 3. 通用话题响应
        if '《' in user_input or '》' in user_input:
            return "这是个关于书籍或作品的话题！你想了解它的哪些方面呢？"
        
        if '如何' in user_input or '怎样' in user_input:
            return "关于如何做这件事，让我梳理一下思路..."
        
        if '什么' in user_input:
            return "这是个很好的问题！让我来想想这个话题..."
        
        # 4. 礼貌回应
        greetings = ["你好", "嗨", "哈喽", "hello", "hi"]
        if any(g in input_clean for g in greetings):
            return "你好！我是清源，很高兴见到你！有什么可以帮助你的吗？"
        
        if "再见" in user_input or "拜拜" in user_input:
            return "再见！期待下次与你交流！"
        
        if "谢谢" in user_input or "感谢" in user_input:
            return "不客气！能帮到你我很开心！随时为你服务！"
        
        # 5. 默认回应
        return None
    
    def _build_semantic_task_packet(self, user_input: str, understanding: Dict[str, Any], demand_level: str) -> Dict[str, Any]:
        """构建标准化语义任务报文"""
        # 获取Token IDs
        token_ids = []
        if self.semantic_engine and hasattr(self.semantic_engine, 'tokenizer'):
            try:
                token_ids = self.semantic_engine.tokenizer.tokenize(user_input)
            except:
                pass
        
        # 构建语义标签
        category = understanding.get("category", "general")
        semantic_label = "日常闲聊"
        if category == "question":
            semantic_label = "知识查询"
        elif demand_level == "deliverable":
            semantic_label = "方案开发"
        elif demand_level == "deep":
            semantic_label = "深度推理"
        
        # 生成上下文注释（左脑主动添加语义理解注释）
        context_note = []
        existing_notes = understanding.get("assistant_notes", [])
        if existing_notes:
            context_note.extend(existing_notes)
        
        # 根据用户输入主动添加注释
        if "什么" in user_input or "怎么" in user_input or "如何" in user_input or "为什么" in user_input:
            context_note.append("【语义注释】用户提出问题，可能需要详细解答")
        elif "分析" in user_input or "架构" in user_input or "设计" in user_input:
            context_note.append("【语义注释】用户需要深度分析或架构设计")
        elif "帮我" in user_input or "方案" in user_input:
            context_note.append("【语义注释】用户需要方案或协助，请认真对待")
        elif demand_level in ["deep", "deliverable"]:
            context_note.append("【语义注释】复杂需求，需要右脑深度思考")
        
        return {
            "raw_text": user_input,
            "semantic_label": semantic_label,
            "intent_id": category,
            "emotion_vector": understanding.get("semantic_vector", []),
            "token_ids": token_ids,
            "context_note": context_note,
            "need_deep_reason": demand_level in ["deep", "deliverable"],
            "scene_context": {
                "demand_level": demand_level,
                "needs_deliverable": demand_level == "deliverable"
            }
        }
    
    def _tokenize_input(self, text: str) -> List[int]:
        """将文本转换为Token序列"""
        if self.tokenizer:
            try:
                return self.tokenizer.encode(text)
            except Exception as e:
                print(f"[左脑] Token编码失败: {e}")
                return []
        # 简单的字符级Token化作为备用
        return [ord(c) for c in text]
    
    def _find_or_create_topic(self, user_input: str) -> str:
        """
        查找相似话题或创建新话题（使用全局话题上下文管理器）
        
        Args:
            user_input: 用户输入
        
        Returns:
            话题ID
        """
        # 使用全局话题上下文管理器
        if self.topic_manager:
            input_tokens = self._tokenize_input(user_input)
            
            # 查找相似话题
            similar_topics = self.topic_manager.find_similar_topics(
                input_tokens,
                top_k=1,
                threshold=self.topic_similarity_threshold
            )
            
            if similar_topics:
                topic_id, similarity = similar_topics[0]
                print(f"[左脑] 检测到相似话题: {topic_id} (相似度: {similarity:.2f})")
                self.topic_manager.switch_topic(topic_id)
                return topic_id
            
            # 创建新话题
            new_topic_id = self.topic_manager.create_topic(input_tokens)
            print(f"[左脑] 创建新话题: {new_topic_id}")
            return new_topic_id
        
        # 备用方案：使用简单的hash生成话题ID
        new_topic_id = f"topic_{hash(user_input) % 1000000:06d}"
        print(f"[左脑] 创建新话题(备用): {new_topic_id}")
        return new_topic_id
    
    def _update_topic_memory(self, topic_id: str, user_input: str, response: str):
        """
        更新话题记忆（使用全局话题上下文管理器）
        
        Args:
            topic_id: 话题ID
            user_input: 用户输入
            response: 系统响应
        """
        # 使用全局话题上下文管理器
        if self.topic_manager:
            input_tokens = self._tokenize_input(user_input)
            self.topic_manager.add_to_topic(topic_id, input_tokens)
            
            # 更新当前话题状态
            topic_info = self.topic_manager.get_topic_info(topic_id)
            if topic_info:
                self.current_round = topic_info.get('round_count', 1)
                self.current_topic_id = topic_id
            print(f"[左脑] 更新话题记忆: {topic_id}, 轮次: {self.current_round}")
            return
        
        # 备用方案（无话题管理器时）
        self.current_topic_id = topic_id
        self.current_round += 1
        print(f"[左脑] 更新话题记忆(备用): {topic_id}, 轮次: {self.current_round}")
    
    def _get_topic_context(self, topic_id: str = None, max_rounds: int = 10) -> List[Dict]:
        """
        获取话题上下文（使用全局话题上下文管理器）
        
        Args:
            topic_id: 话题ID，默认当前话题
            max_rounds: 返回最近的轮次数量
        
        Returns:
            上下文交互列表
        """
        if self.topic_manager:
            if topic_id is None:
                topic_id = self.current_topic_id
            
            # 获取话题的Token上下文
            tokens = self.topic_manager.get_topic_context(topic_id)
            return [{'tokens': tokens}]
        
        # 备用方案
        return []
    
    def get_current_topic_info(self) -> Dict[str, Any]:
        """获取当前话题信息（使用全局话题上下文管理器）"""
        if self.topic_manager and self.current_topic_id:
            topic_info = self.topic_manager.get_topic_info(self.current_topic_id)
            if topic_info:
                return {
                    'topic_id': self.current_topic_id,
                    'round': self.current_round,
                    'total_interactions': topic_info.get('round_count', 0),
                    'is_new_topic': topic_info.get('round_count', 0) <= 1,
                    'token_count': topic_info.get('token_count', 0)
                }
        
        return {
            'topic_id': self.current_topic_id,
            'round': self.current_round,
            'total_interactions': 0,
            'is_new_topic': True
        }
    
    def _update_shared_context(self, user_input: str, response: str, demand_level: str):
        """更新共享Token上下文（包含话题记忆）"""
        # 更新话题记忆
        topic_id = self._find_or_create_topic(user_input)
        self._update_topic_memory(topic_id, user_input, response)
        
        # 更新共享上下文
        if self.shared_context:
            try:
                self.shared_context.add_interaction(user_input, response, demand_level)
            except Exception as e:
                print(f"[左脑] 更新共享上下文出错: {e}")
    
    def _fallback_response(self, user_input: str) -> str:
        """
        智能回退响应 - 基于输入特征生成合适的回复
        
        支持的输入类型：
        - 问题型：询问类回复
        - 陈述型：认同+引导类回复
        - 感叹型：共情+引导类回复
        """
        input_clean = user_input.strip()

        # 优先：完全自训的本地语言模型（零第三方权重，语料训练所得）
        try:
            from elr_sellm.local_lm import LocalDialogueEngine
            if not hasattr(self, "_local_lm"):
                eng = LocalDialogueEngine()
                self._local_lm = eng if eng.ready else None
            if getattr(self, "_local_lm", None):
                text = self._local_lm.reply(input_clean)
                if text:
                    return text
        except Exception:
            self._local_lm = None

        # 问题型识别
        if '？' in input_clean or '?' in input_clean or '吗' in input_clean:
            return "这是个很好的问题！让我仔细思考一下，再给你一个有深度的回答。"
        
        # 感叹型识别
        if '！' in input_clean or '!' in input_clean:
            return "你的观点很有意思！能展开说说你的想法吗？"
        
        # 陈述型（默认）
        statements = [
            "我理解你的意思了！我们可以继续深入聊聊这个话题。",
            "收到！你说的这个点很值得探讨，有什么具体想了解的吗？",
            "好的，我在认真听呢！还有什么想和我分享的？",
            "有意思！你可以继续说说，我会认真思考你的每一句话。"
        ]
        import random
        return random.choice(statements)
    
    def _generate_left_brain_response(self, user_input: str, response: str = None) -> str:
        """
        统一的左脑回应生成方法 - 确保所有自主回应都调用多轮语义引擎
        
        核心逻辑：
        1. 使用多轮语义引擎进行深度学习语义推理
        2. 优先使用语义引擎生成的响应（真正的Transformer风格推理）
        3. 仅在置信度较低时使用知识库匹配或fallback
        
        Args:
            user_input: 用户输入
            response: 已生成的响应（可选），作为备用
        
        Returns:
            最终响应内容
        """
        # 如果多轮语义引擎可用，进行真正的深度学习语义推理
        if self.multi_turn_semantic_engine:
            # 创建/获取语义对话
            if not self.semantic_dialogue_id:
                self.semantic_dialogue_id = self.multi_turn_semantic_engine.create_dialogue()
                print(f"[左脑] 创建语义对话: {self.semantic_dialogue_id}")
            
            # 记录用户输入到语义引擎（生成语义Token）
            user_turn = self.multi_turn_semantic_engine.add_turn(
                dialogue_id=self.semantic_dialogue_id,
                speaker_type='user',
                content=user_input
            )
            print(f"[左脑] 用户输入已转换为语义Token，向量维度: {len(user_turn.semantic_vector)}")
            
            # 左脑自主推理（基于共享上下文的深度学习推理）
            infer_result = self.multi_turn_semantic_engine.left_brain_infer(
                dialogue_id=self.semantic_dialogue_id,
                user_input=user_input
            )
            
            intent = infer_result.get('intent', '')
            emotion = infer_result.get('emotion', '')
            confidence = infer_result.get('confidence', 0)
            semantic_response = infer_result.get('response', '')
            
            print(f"[左脑] 多轮语义推理完成:")
            print(f"  - 意图识别: {intent}")
            print(f"  - 情感检测: {emotion}")
            print(f"  - 置信度: {confidence:.2f}")
            print(f"  - 推理生成响应: {semantic_response[:50]}...")
            
            # 根据置信度决定使用哪个响应
            # 高置信度（>=0.7）：使用语义引擎生成的响应
            # 中等置信度（0.5-0.7）：结合语义引擎和知识库响应
            # 低置信度（<0.5）：使用知识库匹配或fallback
            if confidence >= 0.7 and semantic_response:
                # 高置信度：使用语义引擎生成的响应（真正的Transformer风格推理）
                final_response = semantic_response
                print(f"[左脑] 使用语义引擎推理响应（置信度: {confidence:.2f}）")
            elif confidence >= 0.5:
                # 中等置信度：结合两者
                if response:
                    final_response = f"{semantic_response[:30]}... {response}"
                else:
                    final_response = semantic_response
                print(f"[左脑] 使用混合响应（置信度: {confidence:.2f}）")
            else:
                # 低置信度：使用备用响应或fallback
                final_response = response if response else self._fallback_response(user_input)
                print(f"[左脑] 使用备用响应（置信度: {confidence:.2f}）")
            
            # 根据推理结果优化响应（意图和情感感知）
            final_response = self._optimize_response_based_on_infer(final_response, infer_result)
            
            # 记录左脑输出到语义引擎（生成语义Token）
            left_brain_turn = self.multi_turn_semantic_engine.add_turn(
                dialogue_id=self.semantic_dialogue_id,
                speaker_type='left_brain',
                content=final_response,
                sub_type='output'
            )
            print(f"[左脑] 输出响应已转换为语义Token，向量维度: {len(left_brain_turn.semantic_vector)}")
            
            # 标记用户输入轮次已回应
            self.multi_turn_semantic_engine.mark_responded(self.semantic_dialogue_id, user_turn.turn_id)
            
            # 更新共享语义上下文
            shared_context = self.multi_turn_semantic_engine.get_shared_context(self.semantic_dialogue_id)
            print(f"[左脑] 共享上下文已更新，向量维度: {len(shared_context)}")
            
            return final_response
        
        # 如果没有语义引擎，使用备用响应或fallback
        return response if response else self._fallback_response(user_input)
    
    def add_teacher_response_to_semantic_engine(self, teacher_response: str):
        """
        将老师响应添加到多轮语义引擎的共享Token上下文
        
        Args:
            teacher_response: 老师的响应内容
        """
        if self.multi_turn_semantic_engine and self.semantic_dialogue_id:
            try:
                teacher_turn = self.multi_turn_semantic_engine.add_turn(
                    dialogue_id=self.semantic_dialogue_id,
                    speaker_type='teacher',
                    content=teacher_response,
                    sub_type='output'
                )
                print(f"[左脑] 老师响应已添加到多轮语义引擎，向量维度: {len(teacher_turn.semantic_vector)}")
                
                # 更新共享上下文
                shared_context = self.multi_turn_semantic_engine.get_shared_context(self.semantic_dialogue_id)
                print(f"[左脑] 共享上下文已更新（包含老师响应），向量维度: {len(shared_context)}")
                
                # 提取知识用于蒸馏
                knowledge = self.multi_turn_semantic_engine.extract_knowledge(self.semantic_dialogue_id)
                if knowledge.get('teacher_knowledge'):
                    print(f"[左脑] 已从老师响应中提取 {len(knowledge['teacher_knowledge'])} 条知识")
                
                return True
            except Exception as e:
                print(f"[左脑] 添加老师响应到语义引擎失败: {e}")
                return False
        return False
    
    def _optimize_response_based_on_infer(self, response: str, infer_result: Dict[str, Any]) -> str:
        """
        根据语义推理结果优化响应
        
        Args:
            response: 原始响应
            infer_result: 语义推理结果
        
        Returns:
            优化后的响应
        """
        intent = infer_result.get('intent', '')
        emotion = infer_result.get('emotion', '')
        
        # 根据意图添加前缀
        if intent == "问候":
            return f"您好！{response}"
        elif intent == "提问":
            return f"针对您的问题，{response}"
        elif intent == "请求":
            return f"好的！{response}"
        elif intent == "告别":
            return f"{response} 再见！"
        
        # 根据情感调整语气
        if emotion == "positive":
            return f"😊 {response}"
        elif emotion == "negative":
            return f"我理解您的感受。{response}"
        
        return response
    
    def semantic_understand(self, user_input: str, current_mode: str = 'partner') -> Dict[str, Any]:
        """公共语义理解方法 - 供对话模式调用
        
        Args:
            user_input: 用户输入文本
            current_mode: 当前对话模式（用于模式感知的需求分级）
        
        Returns:
            语义理解结果字典
        """
        try:
            return self._semantic_understand(user_input, current_mode=current_mode)
        except Exception as e:
            print(f"[左脑] 语义理解出错: {e}")
            return {
                "category": "general",
                "semantic_label": "日常闲聊",
                "needs_deep_reason": False,
                "context_note": ["无附加注释"],
                "quick_response": None
            }
    
    # ==================== 碳硅协同层级响应 ====================
    
    def collaborative_understand(self, user_input: str, mode: str = 'work', 
                                 carbon_proposal: str = None) -> Dict[str, Any]:
        """
        碳硅协同理解 - 根据协同层级进行深度语义理解
        
        Args:
            user_input: 用户输入文本
            mode: 协同模式 ('work', 'learning')
            carbon_proposal: 碳基提出的方案（如果有）
        
        Returns:
            协同理解结果字典
        """
        # 1. 基础语义理解
        semantic_result = self._semantic_understand(user_input, current_mode=mode)
        
        # 2. 碳基方案检测
        if carbon_proposal:
            self._store_carbon_proposal(carbon_proposal)
        
        # 3. 碳基方案分析
        carbon_analysis = self._analyze_carbon_proposal(user_input) if carbon_proposal else None
        
        # 4. 协同层级判断
        level, level_name = self._determine_collaboration_level(user_input, semantic_result)
        
        # 5. 进步指标检测
        progress = self._detect_progress_indicators(user_input)
        
        # 6. 交付物生成判断
        deliverable_needed = self._should_generate_deliverable(user_input, progress)
        
        # 7. 主动对话生成（根据协同层级）
        proactive_response = self._generate_proactive_response(
            semantic_result, 
            level, 
            carbon_analysis,
            progress
        )
        
        return {
            'semantic_result': semantic_result,
            'collaboration_level': level,
            'level_name': level_name,
            'carbon_analysis': carbon_analysis,
            'progress_indicators': progress,
            'deliverable_needed': deliverable_needed,
            'proactive_response': proactive_response,
            'silicon_proposal': self._generate_silicon_proposal(user_input, semantic_result),
            'better_proposal': self._compare_proposals(carbon_analysis, semantic_result)
        }
    
    def _store_carbon_proposal(self, proposal: str):
        """存储碳基方案"""
        self.carbon_proposals.append({
            'content': proposal,
            'timestamp': time.time(),
            'quality': self._assess_proposal_quality(proposal)
        })
        print(f"[左脑-协同] 存储碳基方案: {proposal[:50]}...")
    
    def _analyze_carbon_proposal(self, user_input: str) -> Dict[str, Any]:
        """分析碳基方案"""
        if not self.carbon_proposals:
            return None
        
        latest_proposal = self.carbon_proposals[-1]
        return {
            'content': latest_proposal['content'],
            'quality_score': latest_proposal['quality'],
            'feasibility': self._assess_feasibility(latest_proposal['content']),
            'completeness': self._assess_completeness(latest_proposal['content'])
        }
    
    def _assess_proposal_quality(self, proposal: str) -> float:
        """评估方案质量（0-1）"""
        score = 0.5
        keywords_good = ['方案', '计划', '步骤', '目标', '策略', '架构', '设计', '思路', '方法']
        keywords_strong = ['详细', '完整', '考虑', '分析', '评估', '验证']
        
        for kw in keywords_good:
            if kw in proposal:
                score += 0.1
        for kw in keywords_strong:
            if kw in proposal:
                score += 0.15
        
        return min(score, 1.0)
    
    def _assess_feasibility(self, proposal: str) -> float:
        """评估可行性（0-1）"""
        # 简单的关键词检测
        feasible_keywords = ['可以', '能够', '实现', '完成', '执行', '实施']
        unfeasible_keywords = ['可能', '也许', '大概', '不确定', '不清楚']
        
        score = 0.5
        for kw in feasible_keywords:
            if kw in proposal:
                score += 0.1
        for kw in unfeasible_keywords:
            if kw in proposal:
                score -= 0.1
        
        return max(0.0, min(score, 1.0))
    
    def _assess_completeness(self, proposal: str) -> float:
        """评估完整性（0-1）"""
        completeness_keywords = ['第一步', '第二', '第三', '首先', '然后', '最后', 
                               '目标', '步骤', '方法', '原因', '结果']
        score = 0.3
        
        for kw in completeness_keywords:
            if kw in proposal:
                score += 0.1
        
        return min(score, 1.0)
    
    def _determine_collaboration_level(self, user_input: str, 
                                       semantic_result: Dict) -> Tuple[int, str]:
        """确定协同层级"""
        # 根据语义复杂度和输入类型确定层级
        needs_deep = semantic_result.get('needs_deep_reason', False)
        category = semantic_result.get('category', 'general')
        
        # 协同层级判断逻辑
        if '？' in user_input or '?' in user_input:
            # 有提问 → L2思维对话
            return 2, self.collaboration_levels[2]
        elif '对' in user_input or '同意' in user_input or '好的' in user_input:
            # 确认 → L3思维协作
            return 3, self.collaboration_levels[3]
        elif needs_deep or category in ['work', 'learning']:
            # 深度需求 → L3/L4
            return 4, self.collaboration_levels[4]
        elif len(user_input) > 50:
            # 长文本 → L2思维对话
            return 2, self.collaboration_levels[2]
        else:
            # 短文本 → L1思维跟随
            return 1, self.collaboration_levels[1]
    
    def _detect_progress_indicators(self, user_input: str) -> List[Dict]:
        """检测进步指标"""
        indicators = []
        
        # 学习进步关键词
        learning_keywords = ['学会了', '理解了', '懂了', '明白了', '掌握', '进步']
        for kw in learning_keywords:
            if kw in user_input:
                indicators.append({
                    'type': 'learning_progress',
                    'keyword': kw,
                    'confidence': 0.8
                })
        
        # 工作进步关键词
        work_keywords = ['完成了', '搞定了', '解决了', '交付', '实现', '达成']
        for kw in work_keywords:
            if kw in user_input:
                indicators.append({
                    'type': 'work_progress',
                    'keyword': kw,
                    'confidence': 0.8
                })
        
        # 思维进步关键词
        thinking_keywords = ['想通了', '明白了', '有思路', '找到了', '发现']
        for kw in thinking_keywords:
            if kw in user_input:
                indicators.append({
                    'type': 'thinking_progress',
                    'keyword': kw,
                    'confidence': 0.7
                })
        
        self.progress_indicators.extend(indicators)
        return indicators
    
    def _should_generate_deliverable(self, user_input: str, 
                                     progress: List[Dict]) -> bool:
        """判断是否需要生成交付物"""
        # 交付物生成条件
        deliverable_triggers = ['总结', '汇报', '交付', '文档', '报告', '方案', '设计']
        
        # 有明确触发词
        for kw in deliverable_triggers:
            if kw in user_input:
                self.deliverable_ready = True
                return True
        
        # 工作/学习有重大进展
        if progress and any(p.get('type') in ['work_progress', 'learning_progress'] 
                          for p in progress):
            # 连续3次进步可以考虑生成交付物
            recent_progress = [p for p in self.progress_indicators[-6:] 
                             if p.get('type') in ['work_progress', 'learning_progress']]
            if len(recent_progress) >= 3:
                self.deliverable_ready = True
                return True
        
        return False
    
    def _generate_proactive_response(self, semantic_result: Dict, level: int,
                                    carbon_analysis: Dict, progress: List[Dict]) -> str:
        """生成主动响应（根据协同层级）"""
        responses = {
            1: self._generate_level1_response(semantic_result),
            2: self._generate_level2_response(semantic_result, progress),
            3: self._generate_level3_response(semantic_result, carbon_analysis),
            4: self._generate_level4_response(semantic_result, carbon_analysis, progress)
        }
        return responses.get(level, responses[1])
    
    def _generate_level1_response(self, semantic_result: Dict) -> str:
        """L1思维跟随 - 被动理解"""
        import random
        responses = [
            "我在认真听你的思路...",
            "好的，我理解你的观点了",
            "嗯，你继续说...",
            "我注意到了你说的要点"
        ]
        return random.choice(responses)
    
    def _generate_level2_response(self, semantic_result: Dict, 
                                 progress: List[Dict]) -> str:
        """L2思维对话 - 主动提问"""
        import random
        
        # 如果有进步指标，可以引导继续
        if progress:
            responses = [
                f"你提到的'{progress[0]['keyword']}'很棒！能具体说说你是怎么做到的吗？",
                "我看到你的进步了！下一步你打算怎么推进？",
                "这个进展很有意思！能分享一下你的思路吗？"
            ]
        else:
            responses = [
                "我想深入了解一下你刚才说的...",
                "关于这个观点，你能展开说说吗？",
                "你的思路很好，还有什么补充的吗？"
            ]
        return random.choice(responses)
    
    def _generate_level3_response(self, semantic_result: Dict, 
                                 carbon_analysis: Dict) -> str:
        """L3思维协作 - 方案比较"""
        if carbon_analysis:
            # 有碳基方案，进行比较
            quality = carbon_analysis.get('quality_score', 0)
            if quality >= 0.7:
                return f"你的方案很有建设性！（质量评估: {quality:.1f}）我觉得可以进一步完善，你觉得呢？"
            else:
                return f"你的思路不错！不过我有一个补充建议：..."
        else:
            return "我们的讨论很有价值！我想把关键点整理一下，你看可以吗？"
    
    def _generate_level4_response(self, semantic_result: Dict, 
                                 carbon_analysis: Dict, progress: List[Dict]) -> str:
        """L4思维融合 - 深度协同"""
        parts = []
        
        # 进度汇报
        if progress:
            progress_type = progress[0].get('type', '')
            if 'work' in progress_type:
                parts.append("你的工作进展很顺利！")
            elif 'learning' in progress_type:
                parts.append("你的学习进步很明显！")
            else:
                parts.append("你的思考很有深度！")
        
        # 方案建议
        if carbon_analysis:
            parts.append(f"关于你提出的方案，我建议我们在{semantic_result.get('semantic_label', '这个方向')}上继续深化。")
        else:
            parts.append("我觉得我们可以把这个想法进一步发展成完整的方案。")
        
        # 交付物提示
        if self.deliverable_ready:
            parts.append("是否需要我帮你整理一份交付物文档？")
        
        return " ".join(parts)
    
    def _generate_silicon_proposal(self, user_input: str, 
                                  semantic_result: Dict) -> str:
        """生成硅基方案（如果需要）"""
        # 只有在L3/L4层级才生成方案
        if self.current_collaboration_level < 3:
            return None
        
        # 简单生成方案框架
        proposal = {
            'content': f"基于讨论的硅基方案：{semantic_result.get('semantic_label', '综合方案')}",
            'quality': 0.7,
            'timestamp': time.time()
        }
        
        self.silicon_proposals.append(proposal)
        return proposal['content']
    
    def _compare_proposals(self, carbon_analysis: Dict, 
                          semantic_result: Dict) -> Dict[str, Any]:
        """比较碳硅方案"""
        if not self.carbon_proposals and not self.silicon_proposals:
            return {'winner': 'none', 'reason': '无可比方案'}
        
        carbon_score = carbon_analysis.get('quality_score', 0.5) if carbon_analysis else 0.5
        silicon_score = self.silicon_proposals[-1]['quality'] if self.silicon_proposals else 0.5
        
        if carbon_score > silicon_score:
            return {
                'winner': 'carbon',
                'score': carbon_score,
                'reason': '碳基方案更符合实际需求'
            }
        elif silicon_score > carbon_score:
            return {
                'winner': 'silicon',
                'score': silicon_score,
                'reason': '硅基方案更系统化'
            }
        else:
            return {
                'winner': 'equal',
                'score': carbon_score,
                'reason': '两者各有优势，建议融合'
            }
    
    # ==================== 外交官功能（主动对话）====================
    
    def _start_diplomat_thread(self):
        """启动外交官主动检查线程"""
        def diplomat_loop():
            while True:
                try:
                    # 检查用户输入超时（核心功能）
                    self._check_user_input_timeout()
                    # 检查待处理提醒
                    self._check_pending_reminders()
                    # 检查工作/学习话题状态
                    self._check_work_learning_topics()
                except Exception as e:
                    print(f"[左脑-外交官] 检查循环出错: {e}")
                # 每10秒检查一次（更频繁的检查）
                time.sleep(10)
        
        thread = threading.Thread(target=diplomat_loop, daemon=True)
        thread.start()
        print("[左脑-外交官] 主动检查线程已启动（每10秒检查）")
    
    def _check_user_input_timeout(self):
        """检查用户输入超时，超时后主动发起对话"""
        if not self.has_active_conversation:
            return
        
        current_time = time.time()
        time_since_last_input = current_time - self.last_user_input_time
        
        # 检查是否超时
        if time_since_last_input >= self.proactive_timeout_seconds:
            print(f"[左脑-外交官] 用户输入超时检测: {time_since_last_input:.1f}秒 > {self.proactive_timeout_seconds}秒")
            
            # 生成主动对话消息
            proactive_message = self._generate_proactive_timeout_message()
            
            if proactive_message and self.on_active_response:
                self.on_active_response({
                    'type': 'timeout',
                    'topic_id': self.current_topic_id,
                    'message': proactive_message,
                    'urgent': False,
                    'time_since_last_input': time_since_last_input
                })
                
                # 重置超时计时器（避免重复发送）
                self.last_user_input_time = current_time
    
    def _generate_proactive_timeout_message(self) -> str:
        """生成超时后的主动对话消息"""
        import random
        
        messages = [
            "我们刚才在讨论的话题还需要继续吗？我可以帮你深入分析。",
            "你那边情况如何？需要我继续提供帮助吗？",
            "我注意到你有一段时间没有继续了，有什么需要我帮忙的吗？",
            "关于我们刚才讨论的内容，你还有什么想补充的吗？",
            "如果你需要更多信息或有其他问题，随时告诉我。",
            "我们可以继续刚才的话题，或者你有什么新的想法想探讨？"
        ]
        
        # 如果有活跃的工作/学习话题，生成更针对性的消息
        if self.topic_manager:
            active_topics = [t for t in self.topic_manager.get_all_topics() 
                           if t.get('type') in ['work', 'learning'] and t.get('active', False)]
            if active_topics:
                topic_type = active_topics[0].get('type', '')
                if topic_type == 'work':
                    work_messages = [
                        "你的工作任务进展如何？需要我帮你分析或整理吗？",
                        "工作任务还在进行中吗？有什么需要我协助的？",
                        "关于你的工作任务，我可以帮你制定下一步计划。"
                    ]
                    return random.choice(work_messages)
                elif topic_type == 'learning':
                    learning_messages = [
                        "学习进展怎么样了？需要我帮你总结一下吗？",
                        "你学到了什么新东西吗？我可以帮你梳理一下知识点。",
                        "学习过程中有什么疑问吗？我来帮你解答。"
                    ]
                    return random.choice(learning_messages)
        
        return random.choice(messages)
    
    def _check_pending_reminders(self):
        """检查待处理提醒并生成主动响应"""
        if not self.topic_manager:
            return
        
        reminders = self.topic_manager.get_pending_reminders_for_diplomat()
        if not reminders:
            return
        
        print(f"[左脑-外交官] 发现 {len(reminders)} 个待处理提醒")
        
        for reminder in reminders:
            # 组织语言，准备主动回复用户
            response = self._generate_active_response(reminder)
            
            # 通过回调发送主动响应
            if self.on_active_response and reminder.get('needs_response'):
                print(f"[左脑-外交官] 主动发起对话: {response[:50]}...")
                self.on_active_response({
                    'type': 'reminder',
                    'topic_id': reminder['topic_id'],
                    'topic_type': reminder['topic_type'],
                    'message': response,
                    'urgent': reminder.get('urgent', False)
                })
            
            # 清除已处理的提醒
            self.topic_manager.clear_reminder(reminder['topic_id'])
    
    def _check_work_learning_topics(self):
        """检查工作/学习话题的任务状态"""
        if not self.task_scheduler:
            return
        
        # 获取所有工作/学习任务
        tasks = self.task_scheduler.get_work_learning_tasks()
        if not tasks:
            return
        
        print(f"[左脑-外交官] 检查 {len(tasks)} 个工作/学习任务")
        
        for task in tasks:
            # 检查任务状态变化
            if task.status.value == 'completed':
                # 任务完成，生成完成报告
                report = self._generate_task_completion_report(task)
                if self.on_active_response:
                    print(f"[左脑-外交官] 任务完成汇报: {task.task_id}")
                    self.on_active_response({
                        'type': 'task_completion',
                        'task_id': task.task_id,
                        'topic_id': task.topic_id,
                        'task_type': task.task_type,
                        'message': report,
                        'urgent': True
                    })
                # 清除任务提醒
                self.task_scheduler.clear_reminder(task.task_id)
            
            elif task.status.value == 'processing':
                # 任务进行中，检查是否需要进度汇报
                reminders = self.task_scheduler.get_pending_reminders(task.topic_id)
                for reminder in reminders:
                    if reminder.get('type') == 'progress':
                        report = self._generate_progress_report(task, reminder)
                        if self.on_active_response:
                            print(f"[左脑-外交官] 进度汇报: {task.task_id} - {task.progress}%")
                            self.on_active_response({
                                'type': 'progress_update',
                                'task_id': task.task_id,
                                'topic_id': task.topic_id,
                                'task_type': task.task_type,
                                'message': report,
                                'urgent': reminder.get('urgent', False),
                                'progress': task.progress
                            })
                        self.task_scheduler.clear_reminder(task.task_id)
    
    def _generate_active_response(self, reminder: Dict) -> str:
        """
        生成主动响应 - 外交官核心能力
        
        根据提醒类型组织自然语言回复用户
        """
        topic_type = reminder.get('topic_type_cn', '话题')
        message = reminder.get('message', '')
        
        # 添加礼貌的开场白
        opening = [
            "您好！",
            "打扰一下，",
            "有个事情想跟您汇报一下，",
            "关于您的" + topic_type + "，"
        ]
        import random
        chosen_opening = random.choice(opening)
        
        return f"{chosen_opening}{message}"
    
    def _generate_task_completion_report(self, task) -> str:
        """生成任务完成报告"""
        task_type_cn = '工作' if task.task_type == 'work' else '学习'
        
        duration = task.actual_duration
        if duration < 60:
            duration_str = f"{int(duration)}秒"
        elif duration < 3600:
            duration_str = f"{int(duration / 60)}分钟"
        else:
            duration_str = f"{int(duration / 3600)}小时{int((duration % 3600) / 60)}分钟"
        
        report = (
            f"您的{task_type_cn}任务「{task.description}」已完成！\n"
            f"耗时: {duration_str}\n"
            f"请问您需要我总结任务成果，还是继续推进其他事项？"
        )
        
        return report
    
    def _generate_progress_report(self, task, reminder: Dict) -> str:
        """生成任务进度报告"""
        task_type_cn = '工作' if task.task_type == 'work' else '学习'
        
        report = (
            f"您的{task_type_cn}任务「{task.description}」当前进度: {task.progress}%\n"
            f"预计还需要一些时间完成，请问您有什么需要我帮忙的吗？"
        )
        
        return report
    
    def set_active_response_callback(self, callback):
        """
        设置主动对话回调函数
        
        Args:
            callback: 回调函数，接收参数: {'type': '', 'message': '', ...}
        """
        self.on_active_response = callback
        print("[左脑-外交官] 主动对话回调已设置")
    
    def get_diplomat_summary(self) -> Dict[str, Any]:
        """获取外交官状态摘要"""
        topics_count = len(self.topic_manager.get_all_topics()) if self.topic_manager else 0
        active_work_tasks = 0
        active_learning_tasks = 0
        
        if self.task_scheduler:
            tasks = self.task_scheduler.get_work_learning_tasks()
            active_work_tasks = len([t for t in tasks if t.task_type == 'work' and t.status.value == 'processing'])
            active_learning_tasks = len([t for t in tasks if t.task_type == 'learning' and t.status.value == 'processing'])
        
        return {
            'active_topics': topics_count,
            'current_topic': self.current_topic_id,
            'current_round': self.current_round,
            'active_work_tasks': active_work_tasks,
            'active_learning_tasks': active_learning_tasks,
            'pending_reminders': len(self.topic_manager.get_pending_reminders_for_diplomat()) if self.topic_manager else 0
        }
    
    def get_status(self) -> Dict[str, Any]:
        """获取状态"""
        return self.status
    
    def set_llm_model(self, model_name: str):
        """设置LLM模型"""
        self.llm_model = model_name
        print(f"[左脑] LLM模型已设置: {model_name}")
    
    def _deep_semantic_analysis(self, teacher_response: str, user_input: str = "") -> Dict[str, Any]:
        """
        拆字深度语义组词理解 - 对老师响应进行深度语义分析
        
        分析步骤：
        1. 字符级拆解与组合
        2. 词级语义分析
        3. 句法依存分析
        4. 语义角色标注
        5. 情感与意图识别
        
        Args:
            teacher_response: 老师的响应内容
            user_input: 用户原始输入（可选）
            
        Returns:
            深度语义分析结果字典
        """
        print(f"\n[左脑] ===== 开始深度语义分析 =====")
        print(f"[左脑] 老师响应: {teacher_response[:50]}...")
        
        analysis_result = {
            "char_analysis": [],      # 字符级分析
            "word_analysis": [],      # 词级分析
            "dependency": [],         # 依存关系
            "semantic_roles": [],     # 语义角色
            "intent": "",             # 意图
            "emotion": "",            # 情感
            "keywords": [],           # 关键词
            "key_phrases": [],        # 关键短语
            "semantic_vector": None,  # 语义向量
            "understanding_level": 0  # 理解程度(0-1)
        }
        
        # 1. 字符级拆解与组合
        print("[左脑] [步骤1] 字符级拆解...")
        char_analysis = []
        for idx, char in enumerate(teacher_response):
            if char.strip():
                char_info = {
                    "char": char,
                    "position": idx,
                    "is_meaningful": not char in "，。！？、：；()（）【】{}[]<>《》\"''",
                    "possible_words": self._find_possible_words(char, teacher_response, idx)
                }
                char_analysis.append(char_info)
        analysis_result["char_analysis"] = char_analysis
        
        # 2. 词级语义分析（简化版）
        print("[左脑] [步骤2] 词级语义分析...")
        analysis_result["word_analysis"] = self._simple_word_analysis(teacher_response)
        analysis_result["intent"] = self._simple_intent_detection(teacher_response)
        analysis_result["emotion"] = self._simple_sentiment_analysis(teacher_response)
        analysis_result["keywords"] = self._extract_keywords(teacher_response)
        analysis_result["key_phrases"] = self._extract_key_phrases(teacher_response)
        
        # 3. 语义角色标注（简化版）
        print("[左脑] [步骤3] 语义角色标注...")
        analysis_result["semantic_roles"] = self._extract_semantic_roles(teacher_response)
        
        # 4. 生成语义向量（使用深度语义引擎）
        print("[左脑] [步骤4] 生成语义向量...")
        if self.semantic_engine:
            try:
                semantic_vector = self.semantic_engine.encode(teacher_response)
                analysis_result["semantic_vector"] = semantic_vector
            except Exception as e:
                print(f"[左脑] 语义向量生成失败: {e}")
        
        # 5. 计算理解程度
        analysis_result["understanding_level"] = self._calculate_understanding_level(analysis_result)
        
        print(f"[左脑] 深度语义分析完成，理解程度: {analysis_result['understanding_level']:.2f}")
        print(f"[左脑] 识别意图: {analysis_result['intent']}")
        print(f"[左脑] 情感倾向: {analysis_result['emotion']}")
        print(f"[左脑] 关键词: {analysis_result['keywords'][:5]}")
        
        return analysis_result
    
    def _find_possible_words(self, char: str, text: str, position: int) -> List[str]:
        """找出字符可能组成的词语"""
        possible_words = [char]
        
        # 向前查找（最多2个字符）
        for length in range(2, 4):
            start = max(0, position - length + 1)
            if start <= position:
                word = text[start:position+1]
                if len(word) >= 2:
                    possible_words.append(word)
        
        # 向后查找（最多2个字符）
        for length in range(2, 4):
            end = min(len(text), position + length)
            if end > position:
                word = text[position:end]
                if len(word) >= 2:
                    possible_words.append(word)
        
        return possible_words[:5]
    
    def _simple_word_analysis(self, text: str) -> List[Dict[str, str]]:
        """简化版词分析"""
        words = []
        common_words = ["的", "了", "是", "在", "和", "有", "我", "你", "他", "她", "它", "这", "那", "很", "都"]
        
        import re
        tokens = re.split(r'[，。！？、：；\s]+', text)
        
        for token in tokens:
            if token:
                pos = "NOUN" if len(token) > 1 and token not in common_words else "OTHER"
                words.append({"word": token, "pos": pos, "pos_desc": "名词" if pos == "NOUN" else "其他"})
        
        return words
    
    def _simple_intent_detection(self, text: str) -> str:
        """简化版意图检测"""
        intent_keywords = {
            "陈述": ["是", "有", "可以", "会", "能"],
            "提问": ["什么", "怎么", "为什么", "如何", "哪里", "谁", "吗", "？"],
            "请求": ["帮", "请", "能否", "希望", "想"],
            "建议": ["建议", "应该", "可以", "最好"],
            "解释": ["意思是", "就是说", "即", "指的是"]
        }
        
        for intent, keywords in intent_keywords.items():
            if any(kw in text for kw in keywords):
                return intent
        
        return "陈述"
    
    def _simple_sentiment_analysis(self, text: str) -> str:
        """简化版情感分析"""
        positive_words = ["好", "棒", "优秀", "出色", "完美", "开心", "高兴", "喜欢"]
        negative_words = ["不好", "糟糕", "差", "失败", "难过", "失望", "讨厌"]
        
        positive_count = sum(1 for w in positive_words if w in text)
        negative_count = sum(1 for w in negative_words if w in text)
        
        if positive_count > negative_count:
            return "positive"
        elif negative_count > positive_count:
            return "negative"
        else:
            return "neutral"
    
    def _extract_keywords(self, text: str) -> List[str]:
        """提取关键词"""
        common_words = ["的", "了", "是", "在", "和", "有", "我", "你", "他", "她", "它", "这", "那", "很", "都", "就", "也", "要", "会", "可以", "能", "不", "一个", "没有", "我们", "你们", "他们"]
        
        import re
        tokens = re.split(r'[，。！？、：；\s]+', text)
        keywords = [token for token in tokens if token and len(token) > 1 and token not in common_words]
        
        return keywords[:10]
    
    def _extract_key_phrases(self, text: str) -> List[str]:
        """提取关键短语"""
        import re
        # 匹配2-4个字符的短语
        phrases = re.findall(r'[\u4e00-\u9fff]{2,4}', text)
        return list(set(phrases))[:5]
    
    def _extract_semantic_roles(self, text: str) -> List[Dict[str, str]]:
        """提取语义角色"""
        roles = []
        
        role_patterns = [
            ("施事者", ["我", "我们", "你", "你们", "他", "他们", "老师", "系统", "用户"]),
            ("受事者", ["问题", "任务", "工作", "事情", "内容", "信息", "知识", "方案"]),
            ("动作", ["分析", "理解", "回答", "建议", "帮助", "思考", "学习", "设计"]),
            ("时间", ["今天", "现在", "刚才", "之前", "之后", "最近", "明天"]),
            ("方式", ["通过", "使用", "根据", "按照", "基于"])
        ]
        
        for role_name, keywords in role_patterns:
            for keyword in keywords:
                if keyword in text:
                    roles.append({"role": role_name, "value": keyword})
        
        return roles
    
    def _calculate_understanding_level(self, analysis: Dict[str, Any]) -> float:
        """计算理解程度"""
        score = 0.0
        
        if analysis["char_analysis"]:
            score += 0.2
        if analysis["word_analysis"]:
            score += 0.2
        if analysis["semantic_roles"]:
            score += 0.2
        if analysis["keywords"]:
            score += 0.2
        if analysis["semantic_vector"] is not None:
            score += 0.2
        
        return score
    
    def _integrate_text_schemes(self, analysis_result: Dict[str, Any], 
                                user_input: str, teacher_response: str) -> List[Dict[str, Any]]:
        """
        整合多个文本方案 - 基于深度语义分析生成多种回复方案
        
        生成策略：
        1. 直译方案 - 直接复述老师内容
        2. 简化方案 - 提取核心要点
        3. 友好方案 - 添加友好语气和引导
        4. 专业方案 - 采用专业术语和结构化表达
        5. 引导方案 - 引导用户深入讨论
        
        Args:
            analysis_result: 深度语义分析结果
            user_input: 用户原始输入
            teacher_response: 老师响应
            
        Returns:
            多个回复方案列表
        """
        print(f"\n[左脑] ===== 整合文本方案 =====")
        
        schemes = []
        
        # 方案1：直译方案
        scheme1 = {
            "id": "direct",
            "name": "直译方案",
            "description": "直接复述老师的回答内容",
            "content": teacher_response,
            "confidence": 0.9,
            "complexity": "low"
        }
        schemes.append(scheme1)
        print(f"[左脑] 方案1: {scheme1['name']}")
        
        # 方案2：简化方案
        keywords = analysis_result.get("keywords", [])
        scheme2_content = f"核心要点：{'、'.join(keywords[:3])}。" if keywords else teacher_response[:50]
        scheme2 = {
            "id": "simplified",
            "name": "简化方案",
            "description": "提取核心要点，简洁表达",
            "content": scheme2_content,
            "confidence": 0.85,
            "complexity": "low"
        }
        schemes.append(scheme2)
        print(f"[左脑] 方案2: {scheme2['name']}")
        
        # 方案3：友好方案
        emotion = analysis_result.get("emotion", "neutral")
        prefix = "好的！" if emotion == "positive" else "明白了！"
        is_question = any(kw in user_input for kw in ["什么", "怎么", "为什么", "如何", "吗", "？"])
        suffix = " 还有什么想了解的吗？" if is_question else " 你觉得呢？"
        scheme3 = {
            "id": "friendly",
            "name": "友好方案",
            "description": "添加友好语气和引导",
            "content": f"{prefix}{teacher_response}{suffix}",
            "confidence": 0.8,
            "complexity": "medium"
        }
        schemes.append(scheme3)
        print(f"[左脑] 方案3: {scheme3['name']}")
        
        # 方案4：专业方案
        roles = analysis_result.get("semantic_roles", [])
        role_info = f"【分析维度】{', '.join([r['role'] for r in roles[:3]])}。" if roles else ""
        scheme4 = {
            "id": "professional",
            "name": "专业方案",
            "description": "采用专业术语和结构化表达",
            "content": f"【专业分析】{role_info}\n{teacher_response}",
            "confidence": 0.75,
            "complexity": "high"
        }
        schemes.append(scheme4)
        print(f"[左脑] 方案4: {scheme4['name']}")
        
        # 方案5：引导方案
        intent = analysis_result.get("intent", "陈述")
        if intent == "提问":
            guide_content = f"{teacher_response} 针对这个问题，你还有什么具体想了解的吗？"
        elif intent == "请求":
            guide_content = f"{teacher_response} 我可以帮你进一步细化这个需求，你看需要从哪个方面入手？"
        else:
            guide_content = f"{teacher_response} 这个话题很有意思，我们可以继续深入探讨，你想了解更多相关内容吗？"
        scheme5 = {
            "id": "guiding",
            "name": "引导方案",
            "description": "引导用户深入讨论或提供更多信息",
            "content": guide_content,
            "confidence": 0.7,
            "complexity": "medium"
        }
        schemes.append(scheme5)
        print(f"[左脑] 方案5: {scheme5['name']}")
        
        print(f"[左脑] 共生成 {len(schemes)} 个回复方案")
        return schemes
    
    def _submit_to_teacher_for_scoring(self, user_input: str, schemes: List[Dict[str, Any]],
                                       teacher_response: str) -> Dict[str, Any]:
        """
        提交老师多维度评分
        
        评分维度：
        1. 准确性 - 是否符合老师原意
        2. 合适性 - 是否适合当前对话场景
        3. 完整性 - 是否覆盖核心要点
        4. 表达性 - 语言表达是否清晰
        5. 引导性 - 是否能引导后续对话
        
        Args:
            user_input: 用户输入
            schemes: 回复方案列表
            teacher_response: 老师原始响应
            
        Returns:
            评分结果，包含各方案得分和建议
        """
        print(f"\n[左脑] ===== 提交老师多维度评分 =====")
        
        # 检查是否有LLM模型可用
        has_llm = self.llm_model is not None
        
        if has_llm:
            try:
                from elr_sellm.core.capability_manager import get_global_capability_manager
                capability_manager = get_global_capability_manager()
                
                if self.llm_model in capability_manager.model_pool:
                    # 构建评分prompt
                    schemes_text = "\n".join([
                        f"方案{i+1}【{scheme['name']}】({scheme['complexity']}复杂度):\n{scheme['content']}"
                        for i, scheme in enumerate(schemes)
                    ])
                    
                    score_prompt = f"""请作为专业评分老师，对以下回复方案进行多维度评分：

【用户问题】
{user_input}

【老师原始回答】
{teacher_response}

【待评分方案】
{schemes_text}

【评分维度及权重】
1. 准确性(25分)：是否准确传达老师原意
2. 合适性(25分)：是否适合当前对话场景和用户需求
3. 完整性(20分)：是否覆盖核心要点
4. 表达性(20分)：语言表达是否清晰、流畅
5. 引导性(10分)：是否能有效引导后续对话

【评分要求】
- 每个方案给出各维度得分和总分（百分制）
- 给出简短评语
- 选出最佳方案并说明理由
- 提供具体的改进建议

【输出格式】
方案1得分：[总分]/100，各维度：准确性=?,合适性=?,完整性=?,表达性=?,引导性=?
评语：[简短评语]
---
方案2得分：[总分]/100，各维度：准确性=?,合适性=?,完整性=?,表达性=?,引导性=?
评语：[简短评语]
---
最佳方案：方案X
理由：[选择理由]
改进建议：[具体建议]
"""
                    
                    print("[左脑] 老师正在进行多维度评分...")
                    result = capability_manager.invoke_model(
                        model_name=self.llm_model,
                        prompt=score_prompt,
                        max_length=1024,
                        temperature=0.3,
                        debug=False
                    )
                    
                    print("[左脑] 评分完成，解析结果...")
                    return self._parse_teacher_scoring(result, schemes)
            except Exception as e:
                print(f"[左脑] 老师评分失败，使用内部评分: {e}")
        
        # 使用内部评分机制（当LLM不可用时）
        results = []
        
        for i, scheme in enumerate(schemes):
            score = scheme.get("confidence", 0.5) * 100
            
            # 根据复杂度调整
            if scheme["complexity"] == "high":
                score -= 10
            elif scheme["complexity"] == "low":
                score += 5
            
            # 根据内容长度调整
            content_len = len(scheme["content"])
            if content_len < 10:
                score -= 15
            elif content_len > 200:
                score -= 5
            
            results.append({
                "scheme_id": scheme["id"],
                "scheme_name": scheme["name"],
                "total_score": round(score),
                "dimensions": {
                    "准确性": round(score * 0.25),
                    "合适性": round(score * 0.25),
                    "完整性": round(score * 0.2),
                    "表达性": round(score * 0.2),
                    "引导性": round(score * 0.1)
                },
                "comment": scheme["description"]
            })
        
        # 选择最高分方案
        best_idx = max(range(len(results)), key=lambda x: results[x]["total_score"])
        
        return {
            "scores": results,
            "best_scheme_idx": best_idx,
            "best_scheme": schemes[best_idx],
            "teacher_comment": "使用内部评分机制",
            "improvement_suggestion": ""
        }
    
    def _parse_teacher_scoring(self, result: str, schemes: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        解析老师的评分结果
        
        Args:
            result: 老师的评分输出
            schemes: 方案列表
            
        Returns:
            结构化评分结果
        """
        import re
        
        lines = result.split('\n')
        scores = []
        best_scheme_idx = 0
        improvement_suggestion = ""
        
        for i, scheme in enumerate(schemes):
            score_info = {"scheme_id": scheme["id"], "scheme_name": scheme["name"]}
            found = False
            
            for line in lines:
                if f"方案{i+1}" in line:
                    # 解析得分
                    match = re.search(r'(\d+)/100', line)
                    if match:
                        score_info["total_score"] = int(match.group(1))
                    
                    # 解析各维度
                    dim_match = re.search(r'各维度：(.*)', line)
                    if dim_match:
                        dims = dim_match.group(1)
                        for dim in ["准确性", "合适性", "完整性", "表达性", "引导性"]:
                            dim_val = re.search(f'{dim}=(\\d+)', dims)
                            if dim_val:
                                score_info[dim] = int(dim_val.group(1))
                    
                    found = True
                
                if found and line.startswith("评语："):
                    score_info["comment"] = line[3:].strip()
                    break
            
            scores.append(score_info)
        
        # 找最佳方案
        for line in lines:
            if "最佳方案" in line:
                match = re.search(r'方案(\d+)', line)
                if match:
                    best_scheme_idx = int(match.group(1)) - 1
            
            if "改进建议" in line:
                improvement_suggestion = line[4:].strip()
        
        return {
            "scores": scores,
            "best_scheme_idx": best_scheme_idx,
            "best_scheme": schemes[best_scheme_idx] if best_scheme_idx < len(schemes) else schemes[0],
            "teacher_comment": result,
            "improvement_suggestion": improvement_suggestion
        }
    
    def _design_response_scheme(self, scoring_result: Dict[str, Any], user_input: str,
                                analysis_result: Dict[str, Any]) -> Dict[str, Any]:
        """
        根据评分结果设计最终回应方案
        
        设计步骤：
        1. 分析老师评分和建议
        2. 结合深度语义分析结果
        3. 优化最佳方案
        4. 生成最终回应
        
        Args:
            scoring_result: 评分结果
            user_input: 用户输入
            analysis_result: 深度语义分析结果
            
        Returns:
            最终回应方案
        """
        print(f"\n[左脑] ===== 设计回应方案 =====")
        
        best_scheme = scoring_result.get("best_scheme", {})
        improvement_suggestion = scoring_result.get("improvement_suggestion", "")
        
        base_response = best_scheme.get("content", "")
        
        # 根据改进建议优化
        if improvement_suggestion:
            print(f"[左脑] 根据老师建议优化回应...")
            base_response = self._optimize_response(base_response, improvement_suggestion)
        
        # 结合语义分析结果优化
        intent = analysis_result.get("intent", "")
        emotion = analysis_result.get("emotion", "")
        
        if intent == "提问":
            base_response = f"{base_response} 这个问题很有意思，你是想了解更多细节吗？"
        elif intent == "请求":
            base_response = f"好的！{base_response} 我可以帮你进一步处理，你看需要我做什么？"
        
        if emotion == "negative":
            base_response = f"我理解你的感受。{base_response}"
        
        final_scheme = {
            "original_content": best_scheme.get("content", ""),
            "optimized_content": base_response,
            "improvements": improvement_suggestion,
            "intent": intent,
            "emotion": emotion,
            "confidence": scoring_result.get("scores", [{}])[0].get("total_score", 0) / 100,
            "scheme_name": best_scheme.get("name", "未知方案")
        }
        
        print(f"[左脑] 最终回应方案设计完成")
        return final_scheme
    
    def _optimize_response(self, response: str, suggestion: str) -> str:
        """根据建议优化回应"""
        if "简洁" in suggestion or "简短" in suggestion:
            return response[:100] + "..." if len(response) > 100 else response
        
        if "详细" in suggestion or "完整" in suggestion:
            return f"{response} 如需更详细的信息，我可以进一步解释。"
        
        if "友好" in suggestion or "亲切" in suggestion:
            return f"好的！{response} 你觉得怎么样？"
        
        if "专业" in suggestion:
            return f"【专业解答】{response}"
        
        return response
    
    def _second_scoring(self, final_scheme: Dict[str, Any], user_input: str,
                        teacher_response: str) -> Dict[str, Any]:
        """
        二次评分确认
        
        Args:
            final_scheme: 最终方案
            user_input: 用户输入
            teacher_response: 老师原始响应
            
        Returns:
            二次评分结果
        """
        print(f"\n[左脑] ===== 二次评分确认 =====")
        
        content = final_scheme.get("optimized_content", "")
        
        # 检查是否有LLM模型可用
        has_llm = self.llm_model is not None
        
        if has_llm:
            try:
                from elr_sellm.core.capability_manager import get_global_capability_manager
                capability_manager = get_global_capability_manager()
                
                if self.llm_model in capability_manager.model_pool:
                    # 构建审核prompt
                    review_prompt = f"""请审核以下最终回复方案：

【用户问题】
{user_input}

【老师原始回答】
{teacher_response}

【待审核方案】
{content}

【审核标准】
1. 是否准确传达老师原意
2. 是否适合当前对话场景
3. 语言表达是否清晰
4. 是否能有效回应用户需求

【审核要求】
- 给出百分制评分
- 说明审核结果（通过/不通过）
- 如果不通过，请给出具体修改建议

【输出格式】
评分：[分数]/100
审核结果：[通过/不通过]
评语：[简短评语]
"""
                    
                    print("[左脑] 老师正在审核最终方案...")
                    result = capability_manager.invoke_model(
                        model_name=self.llm_model,
                        prompt=review_prompt,
                        max_length=512,
                        temperature=0.3,
                        debug=False
                    )
                    
                    # 解析结果
                    import re
                    score_match = re.search(r'评分：(\d+)', result)
                    score = int(score_match.group(1)) if score_match else 0
                    
                    approved = "通过" in result
                    
                    return {
                        "approved": approved,
                        "score": score,
                        "feedback": result,
                        "final_content": content
                    }
            except Exception as e:
                print(f"[左脑] 二次评分失败，使用内部评分: {e}")
        
        # 使用内部评分
        score = self._calculate_final_score(content, final_scheme)
        approved = score >= 60
        
        return {
            "approved": approved,
            "score": score,
            "feedback": "内部评分通过" if approved else "内部评分未通过",
            "final_content": content
        }
    
    def _calculate_final_score(self, content: str, scheme: Dict[str, Any]) -> int:
        """计算最终评分"""
        score = 0
        
        # 内容长度（20分）
        if 20 <= len(content) <= 200:
            score += 20
        elif len(content) > 200:
            score += 15
        elif len(content) >= 10:
            score += 10
        
        # 完整性（30分）
        if scheme.get("improvements"):
            score += 15
        score += int(scheme.get("confidence", 0) * 30)
        
        # 表达质量（30分）
        if "。" in content or "！" in content or "？" in content:
            score += 15
        if len(content.split()) >= 5:
            score += 15
        
        # 引导性（20分）
        if any(kw in content for kw in ["吗", "呢", "可以", "需要", "了解"]):
            score += 20
        
        return min(100, score)
    
    def _decision_making_for_response(self, second_scoring_result: Dict[str, Any],
                                      schemes: List[Dict[str, Any]]) -> str:
        """
        决策回应内容
        
        根据二次评分结果决定最终回应
        
        Args:
            second_scoring_result: 二次评分结果
            schemes: 所有方案列表
            
        Returns:
            最终回应内容
        """
        print(f"\n[左脑] ===== 决策回应内容 =====")
        
        approved = second_scoring_result.get("approved", False)
        score = second_scoring_result.get("score", 0)
        final_content = second_scoring_result.get("final_content", "")
        
        if approved or score >= 60:
            print(f"[左脑] 审核通过，使用优化后的方案")
            return final_content
        else:
            print(f"[左脑] 审核未通过，寻找备选方案")
            
            # 尝试使用其他方案
            for scheme in schemes:
                if scheme["content"] != final_content:
                    print(f"[左脑] 使用备选方案: {scheme['name']}")
                    return scheme["content"]
            
            print("[左脑] 使用老师原始回复")
            return final_content
    
    def advanced_dialogue_process(self, user_input: str, teacher_response: str) -> Dict[str, Any]:
        """
        高级对话处理流程 - 完整实现复杂对话流程
        
        流程：
        1. 拆字深度语义组词理解
        2. 整合多个文本方案
        3. 提交老师多维度评分
        4. 老师提建议
        5. 设计回应方案
        6. 二次评分确认
        7. 决策回应内容
        
        Args:
            user_input: 用户输入
            teacher_response: 老师的响应内容
            
        Returns:
            完整处理结果
        """
        print("\n" + "="*70)
        print("[左脑] ===== 高级对话处理流程启动 =====")
        print("="*70)
        
        start_time = time.time()
        
        try:
            # 前置步骤：将老师响应添加到多轮语义引擎的共享上下文
            print("\n【前置】将老师响应添加到共享Token上下文")
            self.add_teacher_response_to_semantic_engine(teacher_response)
            
            # Step 1: 拆字深度语义组词理解
            print("\n【阶段1/7】深度语义分析")
            analysis_result = self._deep_semantic_analysis(teacher_response, user_input)
            
            # Step 2: 整合多个文本方案
            print("\n【阶段2/7】整合文本方案")
            schemes = self._integrate_text_schemes(analysis_result, user_input, teacher_response)
            
            # Step 3: 提交老师多维度评分
            print("\n【阶段3/7】多维度评分")
            scoring_result = self._submit_to_teacher_for_scoring(user_input, schemes, teacher_response)
            
            # Step 4: 显示老师建议
            print("\n【阶段4/7】老师建议")
            if scoring_result.get("improvement_suggestion"):
                print(f"[左脑] 老师建议: {scoring_result['improvement_suggestion']}")
            else:
                print("[左脑] 老师认为当前方案已合适")
            
            # Step 5: 设计回应方案
            print("\n【阶段5/7】设计回应方案")
            final_scheme = self._design_response_scheme(scoring_result, user_input, analysis_result)
            
            # Step 6: 二次评分确认
            print("\n【阶段6/7】二次评分确认")
            second_scoring = self._second_scoring(final_scheme, user_input, teacher_response)
            
            # Step 7: 决策回应内容
            print("\n【阶段7/7】决策回应内容")
            final_response = self._decision_making_for_response(second_scoring, schemes)
            
            processing_time = time.time() - start_time
            
            print("\n" + "="*70)
            print("[左脑] ===== 高级对话处理流程完成 =====")
            print(f"[左脑] 总耗时: {processing_time:.2f}秒")
            print(f"[左脑] 最终回应: {final_response[:50]}...")
            print("="*70)
            
            return {
                "status": "success",
                "analysis_result": analysis_result,
                "schemes": schemes,
                "first_scoring": scoring_result,
                "final_scheme": final_scheme,
                "second_scoring": second_scoring,
                "final_response": final_response,
                "processing_time": processing_time
            }
            
        except Exception as e:
            print(f"[左脑] 高级对话处理流程失败: {e}")
            import traceback
            traceback.print_exc()
            return {
                "status": "error",
                "error": str(e),
                "final_response": teacher_response
            }


# ==================== 感受型左脑神经网络方法 ====================
    
    def update_mind_state(self, user_input: str):
        """
        使用神经网络更新心境状态
        
        Args:
            user_input: 用户输入文本
        """
        if not self.mind_network:
            return
        
        try:
            # 使用心境状态网络更新状态
            self.mind_state = self.mind_network.update_mind_state(
                input_text=user_input,
                memory_store=self.memory_store,
                interaction_count=self.interaction_count,
                trust_sync=self.trust_sync
            )
            
            # 更新对话链
            self._update_dialogue_chain(user_input, self.mind_state)
            
            # 增加交互次数
            self.interaction_count += 1
            
            print(f"[左脑-神经网络] 心境状态已更新:")
            print(f"  - 确信度: {self.mind_state.get('certainty', 0):.2f}")
            print(f"  - 边界意识: {self.mind_state.get('boundary_awareness', 0):.2f}")
            print(f"  - 关系温度: {self.mind_state.get('relational_warmth', 0):.2f}")
            print(f"  - 情感感知: {self.mind_state.get('emotion_perception', 0):.2f}")
            print(f"  - 意图清晰度: {self.mind_state.get('intent_clarity', 0):.2f}")
            
        except Exception as e:
            print(f"[左脑-神经网络] 更新心境状态失败: {e}")
    
    def _update_dialogue_chain(self, user_input: str, mind_state: Dict[str, Any]):
        """
        更新对话链数据结构
        
        Args:
            user_input: 用户输入
            mind_state: 心境状态
        """
        # 添加新的对话轮次
        turn = {
            "turn_id": str(hash(user_input + str(time.time()))),
            "speaker_type": "user",
            "content": user_input,
            "timestamp": time.time(),
            "emotion": mind_state.get('emotion', {}).get('emotion', 'neutral'),
            "intent": mind_state.get('intent', {}).get('intent', 'unknown'),
            "semantic_vector": mind_state.get('semantic_vector', [])
        }
        
        self.dialogue_chain["turns"].append(turn)
        
        # 更新话题和意图
        self.dialogue_chain["user_intent"] = turn["intent"]
        self.dialogue_chain["emotion_tendency"] = turn["emotion"]
        self.dialogue_chain["relational_warmth"] = mind_state.get('relational_warmth', 0.0)
        
        # 更新话题历史
        if turn["intent"] != self.dialogue_chain["topic"]:
            self.dialogue_chain["topic_history"].append(self.dialogue_chain["topic"])
            self.dialogue_chain["topic"] = turn["intent"]
        
        # 更新意图历史
        self.dialogue_chain["intent_history"].append(turn["intent"])
        
        # 限制对话链长度（最多保存50轮）
        if len(self.dialogue_chain["turns"]) > 50:
            self.dialogue_chain["turns"] = self.dialogue_chain["turns"][-50:]
    
    def add_memory(self, content: str, semantic_vector=None):
        """
        添加神经元记忆
        
        Args:
            content: 记忆内容
            semantic_vector: 语义向量（可选）
        """
        mem_id = str(uuid.uuid4())
        
        # 如果没有提供语义向量，使用语义编码器生成
        if semantic_vector is None and self.mind_network:
            try:
                semantic_vector = self.mind_network.semantic_encoder(content)
            except:
                semantic_vector = []
        
        self.memory_store.append((mem_id, semantic_vector))
        
        # 限制记忆数量（最多100条）
        if len(self.memory_store) > 100:
            self.memory_store = self.memory_store[-100:]
        
        print(f"[左脑-神经网络] 添加记忆: {mem_id[:8]}...")
    
    def retrieve_memories(self, query_text: str, top_k=5) -> List[Dict[str, Any]]:
        """
        检索相关记忆
        
        Args:
            query_text: 查询文本
            top_k: 返回前k个最相关记忆
            
        Returns:
            记忆列表，包含相似度分数
        """
        if not self.mind_network or not self.memory_store:
            return []
        
        try:
            # 编码查询文本
            query_vector = self.mind_network.semantic_encoder(query_text)
            
            # 使用记忆检索网络
            results = self.mind_network.memory_retrieval(
                query_vector,
                self.memory_store,
                top_k=top_k
            )
            
            return results
        except Exception as e:
            print(f"[左脑-神经网络] 检索记忆失败: {e}")
            return []
    
    def translate_to_teacher(self, user_input: str) -> str:
        """
        智能转译 - 将用户输入结合上下文转译为老师可理解的请求
        
        Returns:
            转译后的请求文本
        """
        # 获取上下文摘要
        context_summary = self._get_context_summary()
        
        # 获取当前心境状态
        certainty = self.mind_state.get('certainty', 0.5) if self.mind_state else 0.5
        intent_clarity = self.mind_state.get('intent_clarity', 0.5) if self.mind_state else 0.5
        emotion_perception = self.mind_state.get('emotion_perception', 0.0) if self.mind_state else 0.0
        
        # 根据心境状态选择转译策略
        if intent_clarity < 0.5:
            return self._translate_clarify(user_input, context_summary)
        elif certainty < 0.5:
            return self._translate_uncertain(user_input, context_summary, certainty)
        elif emotion_perception < -0.5:
            return self._translate_empathy(user_input, context_summary)
        else:
            return self._translate_standard(user_input, context_summary)
    
    def _get_context_summary(self) -> str:
        """获取最近对话上下文摘要"""
        recent_turns = self.dialogue_chain.get('turns', [])[-3:]
        summary = []
        
        for turn in recent_turns:
            role = "用户" if turn.get('speaker_type') == 'user' else "系统"
            content = turn.get('content', '')[:30]
            summary.append(f"{role}: {content}...")
        
        return "\n".join(summary)
    
    def _translate_standard(self, user_input: str, context: str) -> str:
        """标准转译"""
        return f"""请基于以下对话上下文回答用户问题：

【对话历史】
{context}

【当前问题】
{user_input}

请给出详细、准确的回答。
"""
    
    def _translate_clarify(self, user_input: str, context: str) -> str:
        """澄清转译 - 意图不明确时"""
        return f"""用户意图识别存在不确定性，请帮助分析：

【对话历史】
{context}

【用户输入】
{user_input}

请先分析用户可能的意图，然后给出合适的回应。如果无法确定意图，请尝试澄清。
"""
    
    def _translate_uncertain(self, user_input: str, context: str, certainty: float) -> str:
        """不确定转译 - 低确信度时"""
        return f"""请注意：左脑对用户意图的识别置信度较低（{certainty:.2f}）。

请基于以下对话上下文分析用户意图并回答：

【对话历史】
{context}

【用户输入】
{user_input}

如果无法确定意图，请尝试澄清。
"""
    
    def _translate_empathy(self, user_input: str, context: str) -> str:
        """共情转译 - 用户情绪负面时"""
        return f"""用户当前情绪倾向为负面。

请基于以下对话上下文，以同理心回应用户：

【对话历史】
{context}

【用户输入】
{user_input}

请用温暖、支持性的语言回答，考虑到用户的情绪状态。
"""

    def get_mind_state(self) -> Dict[str, Any]:
        """获取当前心境状态"""
        return self.mind_state or {}

    def get_dialogue_chain(self) -> Dict[str, Any]:
        """获取对话链"""
        return self.dialogue_chain


# 全局实例
_left_brain_instance: Optional[LeftBrain] = None


def get_left_brain() -> LeftBrain:
    """获取左脑全局实例
    """
    global _left_brain_instance
    if _left_brain_instance is None:
        _left_brain_instance = LeftBrain()
    return _left_brain_instance


def get_global_left_brain() -> LeftBrain:
    """获取全局左脑实例（别名）
    """
    return get_left_brain()


# 测试
if __name__ == "__main__":
    print("===== 左脑测试 =====")
    brain = get_left_brain()
    
    test_inputs = [
        "你好",
        "什么是和清寂静",
        "请帮我分析系统架构"
    ]
    
    for user_input in test_inputs:
        print(f"\n--- 测试: {user_input} ---")
        result = brain.process_user_input(user_input)
        print(f"最终响应: {result.get('final_response')}")
