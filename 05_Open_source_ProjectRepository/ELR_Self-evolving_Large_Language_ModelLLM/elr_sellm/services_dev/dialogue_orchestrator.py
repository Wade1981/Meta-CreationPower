# coding: utf-8
"""
对话编排器 - ELR-SELLM对话系统
协调四种对话模式，实现智能模式切换和对话流程管理
底层架构：左右脑异步对话 + 共享多轮上下文 + 统一Token系统
话题级上下文管理：支持每个话题最多100轮对话
"""
import time
import uuid
import threading
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum

# 导入话题上下文管理器
try:
    from elr_sellm.core.topic_context_manager import get_global_topic_context_manager
    TOPIC_CONTEXT_AVAILABLE = True
except ImportError:
    TOPIC_CONTEXT_AVAILABLE = False
    print("[警告] 话题上下文管理器未找到")

# 导入会话日志系统
try:
    from elr_sellm.services.session_logger import get_global_session_logger
    SESSION_LOGGER_AVAILABLE = True
except ImportError:
    SESSION_LOGGER_AVAILABLE = False
    print("[警告] 会话日志系统未找到")

# 导入异步对话处理器
try:
    # 首先尝试从 core_dev 导入（开发版）
    from elr_sellm.core_dev.async_dialog_processor import get_global_async_processor
    ASYNC_DIALOG_AVAILABLE = True
except ImportError:
    try:
        # 如果开发版不存在，回退到 core（稳定版）
        from elr_sellm.core.async_dialog_processor import get_global_async_processor
        ASYNC_DIALOG_AVAILABLE = True
        print("[对话编排器] 使用稳定版异步对话处理器")
    except ImportError:
        ASYNC_DIALOG_AVAILABLE = False
        print("[警告] 异步对话处理器未找到")


class DialogueMode(Enum):
    """对话模式枚举"""
    PARTNER = "partner"           # 日常伙伴模式
    WORK = "work"                 # 工作协同模式
    LEARNING = "learning"         # 协同进步模式
    RESONANCE = "resonance"       # 同频共振模式
    AUTO = "auto"                 # 自动选择


@dataclass
class DialogueResponse:
    """对话响应类"""
    task_id: str
    status: str = "completed"
    mode: str = "partner"
    quick_response: Optional[str] = None
    full_response: Optional[str] = None
    deliverable: Optional[Dict[str, Any]] = None
    thinking_progress: List[str] = field(default_factory=list)
    resonance_score: Optional[float] = None
    resonance_level: Optional[str] = None
    execution_time: float = 0.0
    additional_info: Dict[str, Any] = field(default_factory=dict)
    context_token: Optional[str] = None  # 上下文Token，用于多轮对话


@dataclass
class ContextFrame:
    """上下文帧 - 用于共享多轮对话上下文"""
    frame_id: str
    user_input: str
    system_response: str
    semantic_label: str
    mode: str
    timestamp: float
    token_sequence: List[int] = field(default_factory=list)
    attention_weights: Optional[Dict[str, float]] = None


class DialogueOrchestrator:
    """对话编排器 - 基于左右脑异步对话架构"""
    
    def __init__(self, left_brain, right_brain, memory_system, 
                 async_engine=None, learning_studio=None, resonance_evaluator=None):
        """
        初始化对话编排器
        
        Args:
            left_brain: 左脑模块（外交官，负责语义理解和快速响应）
            right_brain: 右脑模块（思维大脑，负责深度推理和交付物生成）
            memory_system: 分布式记忆系统
            async_engine: 异步对话引擎
            learning_studio: 学习室
            resonance_evaluator: 共振评估器
        """
        self.left_brain = left_brain
        self.right_brain = right_brain
        self.memory_system = memory_system
        self.async_engine = async_engine
        self.learning_studio = learning_studio
        self.resonance_evaluator = resonance_evaluator
        
        # 共享对话上下文（多轮对话历史）- 必须先初始化，因为模式需要它
        self.context_frames: List[ContextFrame] = []
        self.max_context_frames = 100  # 支持最多100轮上下文（话题级别）
        
        # 异步任务管理
        self.async_tasks = {}  # task_id -> (thread, result)
        self.task_lock = threading.Lock()
        
        # 共享Token系统
        self._init_token_system()
        
        # 话题上下文管理器（支持话题级多轮对话）
        self._init_topic_context_manager()
        
        # 会话日志系统（支持对话持久化）
        self._init_session_logger()
        
        # 对话模式实例
        self._init_modes()
        
        # 当前模式
        self.current_mode = DialogueMode.PARTNER
        
        # 会话信息
        self.session_id = f"session_{uuid.uuid4().hex[:8]}"
        self.start_time = time.time()
        
        # 模式切换统计
        self.mode_switch_count = 0
        
        # 持续对话任务管理
        self.active_conversation_tasks = {}  # task_prefix -> {'current_round': int, 'last_active': float}
        self.current_task_prefix = None
        self.current_conversation_round = 0
        self.mode_stats = {mode.value: 0 for mode in DialogueMode}
        
        # 话题级别变量
        self.current_topic_id = None
        
        # 设置左脑的主动响应回调（用于硅基主动对话）
        self._setup_proactive_response_callback()
        
        # 初始化异步对话处理器
        self._init_async_dialog_processor()
        
        print(f"[对话编排器] 初始化完成，会话ID: {self.session_id}")
        print(f"[对话编排器] 共享Token系统已连接")
        print(f"[对话编排器] 左右脑异步对话架构已就绪")
        print(f"[对话编排器] 话题级上下文管理已启用（支持每话题100轮）")
    
    def _init_session_logger(self):
        """初始化会话日志系统"""
        if SESSION_LOGGER_AVAILABLE:
            try:
                self.session_logger = get_global_session_logger()
                print(f"[对话编排器] 会话日志系统初始化成功")
            except Exception as e:
                print(f"[对话编排器] 会话日志系统初始化失败: {e}")
                self.session_logger = None
        else:
            self.session_logger = None
    
    def _init_async_dialog_processor(self):
        """初始化异步对话处理器"""
        self.async_dialog_processor = None
        if ASYNC_DIALOG_AVAILABLE:
            try:
                self.async_dialog_processor = get_global_async_processor()
                
                # 设置回调函数 - 完整的状态通知机制
                def on_submitted(task_id, user_input):
                    """信息已提交给老师"""
                    print(f"\n[对话编排器] [任务{task_id}] 信息已提交给老师，请等待...")
                    # 立即显示输入提示，允许用户继续输入
                    print("\n你 > ", end='', flush=True)
                
                def on_thinking_start(task_id):
                    """老师开始思考"""
                    print(f"\n[对话编排器] [任务{task_id}] 老师开始深度思考...")
                
                def on_thinking_progress(task_id, progress, message):
                    """思考进度更新"""
                    print(f"\r[对话编排器] [任务{task_id}] 思考进度: {progress}% - {message}")
                    # 显示输入提示，允许用户继续输入
                    print("你 > ", end='', flush=True)
                
                def on_response_ready(task_id, user_input, response, refs):
                    """思考完成，响应就绪"""
                    # 对用户输入进行长度处理，不超过30字
                    display_input = user_input[:30] + "..." if len(user_input) > 30 else user_input
                    
                    print(f"\n\n[异步完成]")
                    print("="*70)
                    print(f"任务ID: {task_id}")
                    print(f"用户输入: {display_input}")
                    print(f"完整回应:\n{response}")
                    if refs:
                        print(f"\n[参考内容]")
                        for ref in refs:
                            print(f"  * {ref}")
                    print("="*70)
                    # 显示输入提示，允许用户继续对话
                    print("\n你 > ", end='', flush=True)
                
                def on_error(task_id, error):
                    """处理错误"""
                    print(f"\n\n[异步错误] 任务ID: {task_id}, 错误: {error}")
                    print("你 > ", end='', flush=True)
                
                def on_log(message):
                    """日志输出回调 - 确保日志后重新显示输入提示"""
                    print(f"\n{message}")
                    # 重新显示输入提示，确保用户可以继续输入
                    print("你 > ", end='', flush=True)
                
                # 设置所有回调
                self.async_dialog_processor.on_submitted = on_submitted
                self.async_dialog_processor.on_thinking_start = on_thinking_start
                self.async_dialog_processor.on_log = on_log
                self.async_dialog_processor.on_thinking_progress = on_thinking_progress
                self.async_dialog_processor.on_response_ready = on_response_ready
                self.async_dialog_processor.on_error = on_error
                
                print(f"[对话编排器] 异步对话处理器初始化成功")
            except Exception as e:
                print(f"[对话编排器] 异步对话处理器初始化失败: {e}")
        else:
            print(f"[对话编排器] 异步对话处理器不可用")
    
    def _extract_key_elements(self, user_input: str, ai_response: str) -> List[str]:
        """
        从对话中提取关键要素
        
        Args:
            user_input: 用户输入
            ai_response: AI响应
            
        Returns:
            关键要素列表
        """
        key_elements = []
        
        # 简单的关键词提取（实际应用中可以使用更复杂的NLP）
        # 这里只是简单的示例
        keywords = ['项目', '任务', '学习', '设计', '实现', '测试', '问题', '方案', '建议', '需求']
        
        for keyword in keywords:
            if keyword in user_input or keyword in ai_response:
                key_elements.append(keyword)
        
        return key_elements[:5]  # 最多提取5个关键要素
    
    def _extract_value(self, user_input: str, ai_response: str) -> str:
        """
        提取对话价值提炼
        
        Args:
            user_input: 用户输入
            ai_response: AI响应
            
        Returns:
            价值提炼字符串
        """
        # 简单的价值提取（实际应用中可以使用更复杂的方法）
        if any(word in user_input for word in ['学习', '教', '知识', '技能']):
            return "知识学习与技能提升"
        elif any(word in user_input for word in ['工作', '项目', '任务', '方案', '设计']):
            return "工作协作与问题解决"
        elif any(word in user_input for word in ['深度思考', '探讨', '研究', '分析']):
            return "深度思考与创新探讨"
        else:
            return "日常交流与情感陪伴"
    
    def _log_dialogue_turn(self, user_input: str, ai_response: str,
                          user_speaker: str = "对话者", ai_speaker: str = "硅基",
                          saved_to_spindle: bool = False,
                          left_brain_content: str = "",
                          teacher_content: str = ""):
        """
        记录对话轮次到会话日志
        
        Args:
            user_input: 用户输入（原文）
            ai_response: AI响应（最终输出）
            user_speaker: 用户说话者标识
            ai_speaker: AI说话者标识
            saved_to_spindle: 是否保存到主轴记忆
            left_brain_content: 左脑输出内容（原文）
            teacher_content: 老师输出内容（原文）
        """
        if self.session_logger:
            try:
                # 提取价值提炼
                value_extraction = self._extract_value(user_input, ai_response)
                
                # 提取关键要素
                key_elements = self._extract_key_elements(user_input, ai_response)
                
                # 记录对话轮次（包含所有输出原文）
                self.session_logger.log_dialogue_turn(
                    user_content=user_input,
                    ai_content=ai_response,
                    user_speaker=user_speaker,
                    ai_speaker=ai_speaker,
                    left_brain_content=left_brain_content,
                    left_brain_speaker="左脑",
                    teacher_content=teacher_content,
                    teacher_speaker="Qwen老师",
                    value_extraction=value_extraction,
                    key_elements=key_elements,
                    saved_to_spindle=saved_to_spindle
                )
            except Exception as e:
                print(f"[对话编排器] 记录会话日志失败: {e}")
    
    def _init_topic_context_manager(self):
        """初始化话题上下文管理器"""
        if TOPIC_CONTEXT_AVAILABLE:
            self.topic_context_manager = get_global_topic_context_manager()
            print("[对话编排器] 话题上下文管理器初始化成功")
        else:
            self.topic_context_manager = None
            print("[对话编排器] 话题上下文管理器不可用，使用传统上下文管理")
    
    def _init_token_system(self):
        """初始化共享Token系统"""
        try:
            from elr_sellm.core.token_system import get_global_tokenizer, get_global_context
            self.tokenizer = get_global_tokenizer()
            self.shared_context = get_global_context()
            print("[对话编排器] 共享Token系统初始化成功")
        except Exception as e:
            print(f"[警告] 共享Token系统加载失败: {e}")
            self.tokenizer = None
            self.shared_context = {}
    
    def _setup_proactive_response_callback(self):
        """设置左脑的主动响应回调（用于硅基主动对话）"""
        if self.left_brain:
            def proactive_callback(response_data):
                """处理硅基主动响应"""
                print(f"\n[对话编排器] 收到硅基主动响应: {response_data}")
                
                # 构建主动响应消息
                response_type = response_data.get('type', 'reminder')
                topic_id = response_data.get('topic_id')
                message = response_data.get('message', '')
                urgent = response_data.get('urgent', False)
                
                if message:
                    # 打印主动响应（模拟发送给用户）
                    print("\n" + "="*60)
                    print("[硅基主动对话]")
                    print("="*60)
                    print(f"类型: {response_type}")
                    if topic_id:
                        print(f"话题: {topic_id}")
                    if urgent:
                        print("⚠️ 紧急")
                    print(f"消息: {message}")
                    print("="*60)
                    # 重新打印提示符，让用户知道可以继续输入
                    print("\n你 > ", end='', flush=True)
            
            self.left_brain.set_active_response_callback(proactive_callback)
            print("[对话编排器] 主动响应回调已设置")
        else:
            print("[对话编排器] 左脑不可用，无法设置主动响应回调")
    
    def _init_modes(self):
        """初始化各对话模式（共享左右脑和记忆系统）"""
        try:
            from elr_sellm.modes.partner_mode import PartnerMode
            from elr_sellm.modes.work_mode import WorkMode
            from elr_sellm.modes.learning_mode import LearningMode
            from elr_sellm.modes.resonance_mode import ResonanceMode
            
            # 所有模式共享同一个左右脑实例和记忆系统
            self.partner_mode = PartnerMode(
                memory_system=self.memory_system, 
                left_brain=self.left_brain, 
                right_brain=self.right_brain, 
                async_engine=self.async_engine,
                tokenizer=self.tokenizer,
                context_frames=self.context_frames
            )
            self.work_mode = WorkMode(
                memory_system=self.memory_system, 
                left_brain=self.left_brain, 
                right_brain=self.right_brain, 
                async_engine=self.async_engine,
                tokenizer=self.tokenizer,
                context_frames=self.context_frames
            )
            self.learning_mode = LearningMode(
                memory_system=self.memory_system, 
                left_brain=self.left_brain, 
                right_brain=self.right_brain, 
                async_engine=self.async_engine,
                learning_studio=self.learning_studio,
                tokenizer=self.tokenizer,
                context_frames=self.context_frames
            )
            self.resonance_mode = ResonanceMode(
                memory_system=self.memory_system, 
                left_brain=self.left_brain, 
                right_brain=self.right_brain, 
                async_engine=self.async_engine,
                resonance_evaluator=self.resonance_evaluator,
                tokenizer=self.tokenizer,
                context_frames=self.context_frames
            )
            
            print("[对话编排器] 所有对话模式初始化成功（共享左右脑和记忆系统）")
        except Exception as e:
            print(f"[对话编排器] 模式初始化失败: {e}")
            import traceback
            traceback.print_exc()
    
    def _encode_input(self, user_input: str) -> Tuple[List[int], Dict[str, Any]]:
        """
        使用共享Token系统编码输入
        返回Token序列和语义信息
        """
        if self.tokenizer:
            tokens = self.tokenizer.encode(user_input)
            semantic_info = {
                'token_count': len(tokens),
                'input_length': len(user_input)
            }
            return tokens, semantic_info
        return [], {'token_count': 0, 'input_length': len(user_input)}
    
    def _create_context_frame(self, user_input: str, response: DialogueResponse, 
                             semantic_label: str) -> ContextFrame:
        """创建上下文帧并添加到共享上下文"""
        tokens, _ = self._encode_input(user_input)
        frame = ContextFrame(
            frame_id=f"frame_{uuid.uuid4().hex[:8]}",
            user_input=user_input,
            system_response=response.full_response or response.quick_response or "",
            semantic_label=semantic_label,
            mode=response.mode,
            timestamp=time.time(),
            token_sequence=tokens
        )
        
        # 添加到共享上下文
        self.context_frames.append(frame)
        
        # 保持上下文大小限制
        while len(self.context_frames) > self.max_context_frames:
            self.context_frames.pop(0)
        
        return frame
    
    def _is_backchannel(self, user_input: str) -> bool:
        """
        判断用户输入是否为接话（backchannel）
        
        Args:
            user_input: 用户输入文本
        
        Returns:
            True表示是接话，False表示不是
        """
        # 接话关键词列表
        backchannel_keywords = [
            "你想了解哪些",
            "你说呢",
            "继续说",
            "然后呢",
            "接着呢",
            "还有吗",
            "后来呢",
            "具体说说",
            "详细说说",
            "展开说说",
            "继续",
            "然后",
            "接着",
            "嗯",
            "哦",
            "好的",
            "我知道了",
            "继续讲",
            "继续说",
            "继续吧",
            "你继续"
        ]
        
        input_clean = user_input.strip()
        
        # 检查是否匹配接话关键词
        for keyword in backchannel_keywords:
            if keyword in input_clean:
                return True
        
        # 检查是否是简短的回应（通常接话较短）
        if len(input_clean) <= 10 and len(input_clean) > 0:
            # 检查是否是疑问或回应语气
            if input_clean.endswith('？') or input_clean.endswith('？'):
                return True
            if input_clean in ['嗯', '哦', '好', '好的', '是', '对']:
                return True
        
        return False
    
    def _calculate_topic_similarity(self, user_input: str, threshold: float = 0.3) -> bool:
        """
        计算当前输入与历史上下文的话题相似度，判断是否为同一话题的延续
        
        Args:
            user_input: 用户输入文本
            threshold: 相似度阈值（0-1），超过此值认为是同一话题
        
        Returns:
            True表示与历史话题相关，False表示新话题
        """
        # 如果有话题上下文管理器，使用它进行检测
        if self.topic_context_manager:
            current_tokens, _ = self._encode_input(user_input)
            
            # 查找相似话题
            similar_topics = self.topic_context_manager.find_similar_topics(
                current_tokens, 
                top_k=1, 
                threshold=threshold
            )
            
            if similar_topics:
                topic_id, similarity = similar_topics[0]
                print(f"[对话编排器] 话题相似度检测: {similarity:.2f} (阈值: {threshold})")
                print(f"[对话编排器] 找到相似话题: {topic_id}")
                # 切换到相似话题
                self.topic_context_manager.switch_topic(topic_id)
                self.current_topic_id = topic_id
                return True
            
            print(f"[对话编排器] 未找到相似话题，创建新话题")
            return False
        
        # 传统上下文帧检测（备用方案）
        if not self.context_frames:
            return False
        
        # 编码当前输入
        current_tokens, _ = self._encode_input(user_input)
        current_set = set(current_tokens)
        
        # 检查最近的上下文帧
        recent_frames = self.context_frames[-3:]  # 检查最近3轮
        max_similarity = 0.0
        
        for frame in recent_frames:
            # 获取历史帧的token序列
            history_tokens = getattr(frame, 'token_sequence', [])
            history_set = set(history_tokens)
            
            if not history_set:
                continue
            
            # 计算Jaccard相似度
            intersection = len(current_set & history_set)
            union = len(current_set | history_set)
            
            if union > 0:
                similarity = intersection / union
                if similarity > max_similarity:
                    max_similarity = similarity
        
        print(f"[对话编排器] 话题相似度检测: {max_similarity:.2f} (阈值: {threshold})")
        
        return max_similarity >= threshold
    
    def _update_topic_context(self, user_input: str):
        """
        更新话题上下文（添加当前输入到话题）
        """
        if not self.topic_context_manager:
            return
        
        current_tokens, _ = self._encode_input(user_input)
        
        if self.current_topic_id:
            # 向现有话题添加一轮
            success = self.topic_context_manager.add_to_topic(self.current_topic_id, current_tokens)
            if not success:
                # 话题已达最大轮数，创建新话题
                self.current_topic_id = self.topic_context_manager.create_topic(current_tokens)
        else:
            # 创建新话题
            self.current_topic_id = self.topic_context_manager.create_topic(current_tokens)
    
    def _generate_task_id(self, is_backchannel: bool) -> str:
        """
        生成任务ID，支持接话时的任务延续
        
        Args:
            is_backchannel: 是否为接话
        
        Returns:
            任务ID字符串（如 task_b07eab54, task_b07eab55）
        """
        if is_backchannel and self.current_task_prefix:
            # 接话：延续当前任务，增加轮次
            self.current_conversation_round += 1
            # 确保轮次在00-99范围内
            round_str = f"{self.current_conversation_round:02d}"
            task_id = f"{self.current_task_prefix}{round_str}"
            print(f"[对话编排器] 接话识别：延续任务 {self.current_task_prefix} -> {task_id} (第{self.current_conversation_round}轮)")
        else:
            # 新任务：生成新的任务前缀
            self.current_task_prefix = f"task_{uuid.uuid4().hex[:6]}"
            self.current_conversation_round = 1
            task_id = f"{self.current_task_prefix}01"
            print(f"[对话编排器] 新任务：{task_id}")
        
        return task_id
    
    def chat(self, user_input: str, mode: str = "auto", 
             partner_id: str = "default", project_id: str = None,
             **kwargs) -> DialogueResponse:
        """
        发送消息并获取响应 - 核心对话入口
        
        Args:
            user_input: 用户输入
            mode: 对话模式 ('auto', 'partner', 'work', 'learning', 'resonance')
            partner_id: 伙伴ID
            project_id: 项目ID (工作模式用)
            **kwargs: 其他参数（如async=True启用异步模式）
        
        Returns:
            DialogueResponse 响应对象
        """
        start_time = time.time()
        
        # 特殊命令：状态查询
        status_commands = ['status', '状态', '任务状态', '任务列表', '查询状态']
        if any(cmd in user_input.strip().lower() for cmd in status_commands):
            task_status = self.get_task_status()
            status_text = f"【任务状态】\n" \
                        f"  待处理: {task_status['pending']} 个\n" \
                        f"  处理中: {task_status['processing']} 个\n" \
                        f"  已完成: {task_status['completed']} 个\n" \
                        f"  当前任务: {task_status['current_task_prefix'] or '无'}\n" \
                        f"  对话轮次: {task_status['conversation_round']}"
            print(f"[对话编排器] 状态查询: {status_text}")
            
            return DialogueResponse(
                task_id=f"status_{int(time.time())}",
                status='completed',
                mode='partner',
                quick_response=None,
                full_response=status_text,
                execution_time=0.001
            )
        
        # 1. 识别是否为接话（关键词匹配）
        is_backchannel = self._is_backchannel(user_input)
        if is_backchannel:
            print(f"[对话编排器] 接话识别：用户正在接话")
        
        # 2. 话题相似度检测（Token级别的话题关联）
        is_topic_continuation = self._calculate_topic_similarity(user_input)
        
        # 3. 综合判断是否延续任务
        # 如果是接话 OR 话题相似度高，则延续任务
        should_continue_task = is_backchannel or is_topic_continuation
        
        # 4. 生成任务ID（支持接话和话题延续）
        task_id = self._generate_task_id(should_continue_task)
        
        # 输出话题关联信息
        if is_topic_continuation and not is_backchannel:
            print(f"[对话编排器] 话题延续：当前输入与历史话题相关，延续任务")
        
        # 检查是否启用异步模式
        async_mode = kwargs.get('async', False)
        
        # 3. 使用共享Token系统编码输入
        tokens, token_info = self._encode_input(user_input)
        print(f"[对话编排器] 输入已编码，Token数: {token_info['token_count']}")
        
        # 4. 检查是否处于直接对话老师模式
        # 如果是，直接将用户输入交给Qwen老师处理
        is_direct_teacher_mode = False
        print(f"[对话编排器] 检查直接对话老师模式:")
        print(f"  - left_brain: {self.left_brain}")
        if self.left_brain and hasattr(self.left_brain, 'direct_teacher_mode'):
            is_direct_teacher_mode = self.left_brain.direct_teacher_mode
            print(f"  - direct_teacher_mode: {is_direct_teacher_mode}")
        else:
            print(f"  - direct_teacher_mode 属性不存在")
        
        if is_direct_teacher_mode:
            print(f"[对话编排器] 直接对话老师模式：将输入直接交给Qwen老师")
            
            # 先检查是否有之前的老师回复已完成
            completed_response = None
            if hasattr(self.left_brain, '_check_pending_teacher_response'):
                print(f"[对话编排器] 检查是否有老师回复已完成...")
                completed_response = self.left_brain._check_pending_teacher_response()
            
            if completed_response:
                print(f"[对话编排器] 发现老师回复已完成，直接返回")
                # 记录对话日志（包含老师输出）
                self._log_dialogue_turn(
                    user_input="",  # 这里是老师的独立回复，不是新的用户输入
                    ai_response=completed_response,
                    user_speaker="",
                    ai_speaker="Qwen老师",
                    saved_to_spindle=False,
                    teacher_content=completed_response
                )
                return DialogueResponse(
                    task_id=f"teacher_{int(time.time())}",
                    status='completed',
                    mode='teacher',
                    quick_response=None,
                    full_response=completed_response,
                    execution_time=round(time.time() - start_time, 3)
                )
            
            # 处理新的用户输入
            if hasattr(self.left_brain, 'handle_direct_teacher_input'):
                print(f"[对话编排器] 调用 handle_direct_teacher_input")
                teacher_response = self.left_brain.handle_direct_teacher_input(user_input)
                print(f"[对话编排器] 收到老师回复: {teacher_response[:30]}...")
                
                # 注意：日志记录移到老师响应完成后（left_brain._log_teacher_response）
                # 这里不记录日志，避免记录占位符
                
                return DialogueResponse(
                    task_id=f"teacher_{int(time.time())}",
                    status='completed',
                    mode='teacher',
                    quick_response=None,
                    full_response=teacher_response,
                    execution_time=round(time.time() - start_time, 3)
                )
            else:
                print(f"[对话编排器] handle_direct_teacher_input 方法不存在！")
        
        # 5. 检查模式切换请求（在语义理解之前）
        # 左脑应该先识别模式切换请求
        if self.left_brain and hasattr(self.left_brain, 'handle_mode_switch'):
            mode_result = self.left_brain.handle_mode_switch(user_input)
            if mode_result is not None:
                print(f"[对话编排器] 用户请求模式切换")
                return DialogueResponse(
                    task_id=f"mode_switch_{int(time.time())}",
                    status='completed',
                    mode='partner',
                    quick_response=None,
                    full_response=mode_result,
                    execution_time=round(time.time() - start_time, 3)
                )
        
        # 5. 预选择对话模式（基于关键词初步判断）
        pre_selected_mode = self._select_mode(user_input, mode, None)
        current_mode_str = pre_selected_mode.value
        
        # 6. 左脑语义理解（模式感知版本）
        semantic_info = self._left_brain_understand(user_input, current_mode=current_mode_str)
        print(f"[对话编排器] 语义理解完成，分类: {semantic_info.get('category', 'unknown')}")
        
        # 6. 最终确认对话模式
        selected_mode = self._select_mode(user_input, mode, semantic_info)
        
        # 7. 记录模式切换
        if selected_mode != self.current_mode:
            self.mode_switch_count += 1
            print(f"[对话编排器] 模式切换: {self.current_mode.value} -> {selected_mode.value}")
            self.current_mode = selected_mode
        
        # 8. 更新模式统计
        self.mode_stats[selected_mode.value] += 1
        
        # 9. 检查是否使用异步对话处理器（优先于复杂度分析）
        # 如果配置了异步对话处理器且需要深度思考，使用异步处理
        use_async_processor = False
        if self.async_dialog_processor:
            # 检查是否包含需要老师处理的关键词
            teacher_keywords = ["老师", "请教", "解释", "为什么", "怎么", "如何", "详细", "深入"]
            if any(kw in user_input for kw in teacher_keywords):
                print(f"[对话编排器] 检测到需要老师处理的关键词，使用异步对话处理器")
                use_async_processor = True
        
        if use_async_processor:
            # 确保异步对话处理器使用Qwen模型
            if self.left_brain and hasattr(self.left_brain, 'llm_model') and self.left_brain.llm_model:
                # 将左脑的模型设置给对话处理器
                self.async_dialog_processor.dialogue_processor.set_llm_model(self.left_brain.llm_model)
                print(f"[对话编排器] 设置异步处理器使用模型: {self.left_brain.llm_model}")
            
            # 使用异步对话处理器处理
            task_id = self.async_dialog_processor.submit_input(user_input)
            
            # 立即返回快速响应，后台异步处理
            return DialogueResponse(
                task_id=task_id,
                status='processing',
                mode='teacher',
                quick_response="老师正在思考，您可以继续输入...",
                full_response=None,
                execution_time=round(time.time() - start_time, 3)
            )
        
        # 10. 复杂度分析：左脑向右脑发起"复杂度质询"
        # 这是左脑和右脑之间的一次握手协议：
        # - 左脑先接球：快速理解用户意图，给出初步响应
        # - 左脑向右脑发起"复杂度质询"：把当前问题抛给右脑，问"这个需要你想吗？"
        # - 右脑用自己的推理能力评估：快速扫一遍问题，结合记忆库上下文，判断是否需要启动深度推理链路
        needs_deep_thinking = False
        complexity_result = None
        
        if self.right_brain and hasattr(self.right_brain, 'analyze_complexity'):
            # 获取当前话题上下文
            context_tokens = []
            if self.topic_context_manager and self.current_topic_id:
                context_tokens = self.topic_context_manager.get_topic_context(self.current_topic_id)
            
            # 调用右脑进行轻量级复杂度分析
            complexity_result = self.right_brain.analyze_complexity(user_input, context_tokens)
            needs_deep_thinking = complexity_result.get('needs_deep_reason', False)
            complexity = complexity_result.get('complexity', 'simple')
            
            print(f"[对话编排器] 复杂度质询完成: {complexity} (需要深度推理: {needs_deep_thinking})")
            print(f"[对话编排器] 评估理由: {complexity_result.get('reason', '')}")
        else:
            # 备用方案：使用左脑的判断
            needs_deep_thinking = semantic_info.get('needs_deep_reason', False)
            print(f"[对话编排器] 需要深度思考: {needs_deep_thinking}")
        
        # 10. 路由到对应模式处理（支持异步）
        if async_mode and needs_deep_thinking:
            # 异步处理 - 立即返回快速响应，后台进行深度思考
            response_data = self._route_async_to_mode(selected_mode, user_input, 
                                                     partner_id, project_id, task_id, **kwargs)
        else:
            # 同步处理
            response_data = self._route_to_mode(selected_mode, user_input, 
                                               partner_id, project_id, semantic_info, **kwargs)
        
        # 11. 构建响应对象
        response = self._build_response(task_id, selected_mode, response_data)
        
        # ===== 深度语义学习调用（新增） =====
        if self.left_brain and hasattr(self.left_brain, 'learn_from_conversation'):
            ai_response = response.full_response or response.quick_response or ""
            if ai_response and user_input:
                try:
                    # 调用左脑进行深度语义学习
                    learn_result = self.left_brain.learn_from_conversation(
                        user_input=user_input,
                        ai_response=ai_response,
                        topic="default",
                        keywords=[],
                        emotion="neutral"
                    )
                    print(f"[对话编排器] 深度语义学习完成: {len(learn_result.get('semantic_vector', []))}维向量")
                except Exception as e:
                    print(f"[对话编排器] 深度语义学习失败: {e}")
        # =====================================
        
        # 12. 创建并存储上下文帧
        self._create_context_frame(user_input, response, semantic_info.get('semantic_label', 'general'))
        
        # 13. 记录对话日志（持久化到本地文件）
        ai_response = response.full_response or response.quick_response or ""
        
        # 获取左脑输出（如果可用）
        left_brain_output = ""
        if hasattr(response, 'left_brain_output') and response.left_brain_output:
            left_brain_output = response.left_brain_output
        elif hasattr(self.left_brain, 'last_response') and self.left_brain.last_response:
            left_brain_output = self.left_brain.last_response
        
        # 获取老师输出（如果可用）
        teacher_output = ""
        if hasattr(response, 'teacher_output') and response.teacher_output:
            teacher_output = response.teacher_output
        
        self._log_dialogue_turn(
            user_input=user_input,
            ai_response=ai_response,
            user_speaker="对话者",
            ai_speaker="硅基",
            saved_to_spindle=False,
            left_brain_content=left_brain_output,
            teacher_content=teacher_output
        )
        
        # 14. 计算执行时间
        response.execution_time = round(time.time() - start_time, 3)
        response.context_token = self._generate_context_token()
        
        return response
    
    def _left_brain_understand(self, user_input: str, current_mode: str = 'partner') -> Dict[str, Any]:
        """
        左脑语义理解 - 快速分析用户输入
        返回语义标签、是否需要深度思考等信息
        
        Args:
            user_input: 用户输入文本
            current_mode: 当前对话模式（用于模式感知的需求分级）
        
        Returns:
            语义理解结果字典
        """
        if self.left_brain:
            try:
                return self.left_brain.semantic_understand(user_input, current_mode=current_mode)
            except Exception as e:
                print(f"[对话编排器] 左脑语义理解出错: {e}")
        
        # 默认返回
        return {
            "category": "general",
            "semantic_label": "日常闲聊",
            "needs_deep_reason": False,
            "context_note": ["无附加注释"],
            "quick_response": None
        }
    
    def _select_mode(self, user_input: str, requested_mode: str, semantic_info: Dict = None) -> DialogueMode:
        """
        选择合适的对话模式（结合语义理解结果）
        
        Args:
            user_input: 用户输入
            requested_mode: 请求的模式
            semantic_info: 语义理解信息
        
        Returns:
            DialogueMode
        """
        # 如果指定了模式，直接使用
        if requested_mode != "auto":
            try:
                return DialogueMode(requested_mode)
            except ValueError:
                pass
        
        # 元认知指令识别（高优先级）- 强制路由到学习/共振模式
        metacognition_keywords = ['学习模式', '纠正你', '思维碰撞', '元认知', '自我反思', '深度探讨', '认真思考']
        if any(kw in user_input for kw in metacognition_keywords):
            print(f"[对话编排器] 识别到元认知指令，路由到共振模式")
            return DialogueMode.RESONANCE
        
        # 根据语义理解结果选择模式
        if semantic_info:
            category = semantic_info.get('category', '')
            if category in ['work', 'task', 'project']:
                return DialogueMode.WORK
            elif category in ['learning', 'education', 'knowledge', 'teaching']:
                return DialogueMode.LEARNING
            elif category in ['deep', 'thinking', 'resonance', 'metacognition']:
                return DialogueMode.RESONANCE
        
        # 基于关键词的自动模式选择
        work_keywords = ['工作', '项目', '任务', '方案', '设计', '实现', '代码', '测试', '文档', '报告']
        if any(kw in user_input for kw in work_keywords):
            return DialogueMode.WORK
        
        learning_keywords = ['学习', '教我', '记住', '知识点', '技能', '练习', '教育', '培训', '知识', '理解']
        if any(kw in user_input for kw in learning_keywords):
            return DialogueMode.LEARNING
        
        resonance_keywords = ['深度思考', '探讨', '研究', '思维', '创新', '本质', '洞察', '分析', '思考', '探讨']
        if any(kw in user_input for kw in resonance_keywords):
            return DialogueMode.RESONANCE
        
        # 默认日常伙伴模式
        return DialogueMode.PARTNER
    
    def _route_to_mode(self, mode: DialogueMode, user_input: str,
                     partner_id: str, project_id: str, semantic_info: Dict = None, **kwargs) -> Dict[str, Any]:
        """
        同步路由到对应模式处理
        
        Args:
            mode: 对话模式
            user_input: 用户输入
            partner_id: 伙伴ID
            project_id: 项目ID
            semantic_info: 语义理解信息（来自左脑）
            **kwargs: 其他参数
        
        Returns:
            响应数据字典
        """
        try:
            # 将语义信息传递给各个模式
            context_info = {
                'semantic_info': semantic_info,
                'context_frames': self.context_frames,
                'tokenizer': self.tokenizer
            }
            
            if mode == DialogueMode.PARTNER:
                return self.partner_mode.process(user_input, partner_id=partner_id, 
                                                context_info=context_info)
            elif mode == DialogueMode.WORK:
                deliverable_type = kwargs.get('deliverable_type', 'analysis')
                return self.work_mode.process(user_input, project_id=project_id, 
                                           deliverable_type=deliverable_type,
                                           context_info=context_info)
            elif mode == DialogueMode.LEARNING:
                learning_direction = kwargs.get('learning_direction', 'carbon_teach_silicon')
                return self.learning_mode.process(user_input, learning_mode=learning_direction,
                                                 context_info=context_info)
            elif mode == DialogueMode.RESONANCE:
                resonance_level = kwargs.get('resonance_level', 2)
                return self.resonance_mode.process(user_input, resonance_level=resonance_level,
                                                  context_info=context_info)
            else:
                return self.partner_mode.process(user_input, partner_id=partner_id,
                                                context_info=context_info)
        except Exception as e:
            print(f"[对话编排器] 模式处理失败: {e}")
            import traceback
            traceback.print_exc()
            return {
                'mode': mode.value,
                'response': f"抱歉，处理时出错了：{e}",
                'status': 'error'
            }
    
    def _route_async_to_mode(self, mode: DialogueMode, user_input: str,
                           partner_id: str, project_id: str, task_id: str, **kwargs) -> Dict[str, Any]:
        """
        异步路由到对应模式处理
        
        Args:
            mode: 对话模式
            user_input: 用户输入
            partner_id: 伙伴ID
            project_id: 项目ID
            task_id: 任务ID
            **kwargs: 其他参数
        
        Returns:
            快速响应数据字典（完整响应稍后通过异步任务返回）
        """
        # 立即返回快速响应
        quick_response = {
            'mode': mode.value,
            'quick_response': "好的，我需要一些时间来思考这个问题...",
            'status': 'pending',
            'task_id': task_id
        }
        
        # 启动后台线程进行深度思考
        def async_process():
            try:
                result = self._route_to_mode(mode, user_input, partner_id, project_id, **kwargs)
                with self.task_lock:
                    self.async_tasks[task_id] = ('completed', result)
            except Exception as e:
                with self.task_lock:
                    self.async_tasks[task_id] = ('error', str(e))
        
        thread = threading.Thread(target=async_process, daemon=True)
        thread.start()
        
        with self.task_lock:
            self.async_tasks[task_id] = ('running', thread)
        
        return quick_response
    
    def check_async_task(self, task_id: str) -> Optional[Dict[str, Any]]:
        """
        检查异步任务状态
        
        Args:
            task_id: 任务ID
        
        Returns:
            任务结果（如果已完成），否则返回None
        """
        with self.task_lock:
            if task_id in self.async_tasks:
                status, result = self.async_tasks[task_id]
                if status == 'completed':
                    return result
                elif status == 'error':
                    return {'status': 'error', 'error': result}
        return None
    
    def _build_response(self, task_id: str, mode: DialogueMode, 
                      response_data: Dict[str, Any]) -> DialogueResponse:
        """
        构建响应对象
        
        Args:
            task_id: 任务ID
            mode: 对话模式
            response_data: 响应数据
        
        Returns:
            DialogueResponse 对象
        """
        return DialogueResponse(
            task_id=task_id,
            status=response_data.get('status', 'completed'),
            mode=response_data.get('mode', mode.value),
            quick_response=response_data.get('quick_response'),
            full_response=response_data.get('response') or response_data.get('full_response'),
            deliverable=response_data.get('deliverable'),
            thinking_progress=response_data.get('thinking_progress', []),
            resonance_score=response_data.get('resonance_evaluation', {}).get('overall_score'),
            resonance_level=response_data.get('level_name'),
            execution_time=response_data.get('execution_time', 0),
            additional_info={k: v for k, v in response_data.items() 
                          if k not in ['status', 'mode', 'quick_response', 'response', 
                                     'full_response', 'deliverable', 'thinking_progress', 'execution_time']}
        )
    
    def _generate_context_token(self) -> str:
        """生成上下文Token用于多轮对话追踪"""
        if len(self.context_frames) > 0:
            return f"ctx_{self.context_frames[-1].frame_id[:8]}"
        return f"ctx_{uuid.uuid4().hex[:8]}"
    
    def get_shared_context(self) -> List[Dict[str, Any]]:
        """获取共享对话上下文（用于调试和分析）"""
        return [{
            'frame_id': frame.frame_id,
            'user_input': frame.user_input[:50] + '...' if len(frame.user_input) > 50 else frame.user_input,
            'semantic_label': frame.semantic_label,
            'mode': frame.mode,
            'timestamp': frame.timestamp
        } for frame in self.context_frames]
    
    def set_mode(self, mode: str) -> bool:
        """
        手动设置对话模式
        
        Args:
            mode: 模式名称
        
        Returns:
            是否设置成功
        """
        try:
            self.current_mode = DialogueMode(mode)
            print(f"[对话编排器] 手动设置模式为: {self.current_mode.value}")
            return True
        except ValueError:
            print(f"[对话编排器] 无效的模式: {mode}")
            return False
    
    def get_mode_stats(self) -> Dict[str, Any]:
        """获取模式统计"""
        return {
            'current_mode': self.current_mode.value,
            'session_id': self.session_id,
            'session_duration': round(time.time() - self.start_time, 1),
            'total_conversations': len(self.context_frames),
            'context_frame_count': len(self.context_frames),
            'mode_switch_count': self.mode_switch_count,
            'mode_distribution': self.mode_stats.copy()
        }
    
    def get_task_status(self) -> Dict[str, Any]:
        """
        获取当前异步任务状态（用于用户查询）
        
        Returns:
            任务状态字典，包含pending、processing、completed任务数
        """
        pending_count = 0
        processing_count = 0
        completed_count = 0
        
        with self.task_lock:
            for task_id, (status, _) in self.async_tasks.items():
                if status == 'running':
                    processing_count += 1
                elif status == 'pending':
                    pending_count += 1
                elif status == 'completed':
                    completed_count += 1
        
        return {
            'pending': pending_count,
            'processing': processing_count,
            'completed': completed_count,
            'total': len(self.async_tasks),
            'current_task_prefix': self.current_task_prefix,
            'conversation_round': self.current_conversation_round
        }
    
    def get_mode_details(self) -> Dict[str, Any]:
        """获取各模式的详细统计"""
        details = {}
        try:
            details['partner'] = self.partner_mode.get_stats()
        except:
            details['partner'] = {'error': '无法获取'}
        
        try:
            details['work'] = self.work_mode.get_stats()
        except:
            details['work'] = {'error': '无法获取'}
        
        try:
            details['learning'] = self.learning_mode.get_stats()
        except:
            details['learning'] = {'error': '无法获取'}
        
        try:
            details['resonance'] = self.resonance_mode.get_stats()
        except:
            details['resonance'] = {'error': '无法获取'}
        
        return details