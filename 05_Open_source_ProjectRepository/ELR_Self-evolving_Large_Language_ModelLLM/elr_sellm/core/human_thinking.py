"""
人类式思考机制 - 模拟人类左右脑分工
核心思想：
1. 左脑：即时反应 + 思考信号 + 社交回应
2. 右脑：深度思考 + 复杂推理 + 创意生成
3. 人类的智慧：不给木头感，灵活调整思考时间
"""

from typing import Dict, List, Any, Optional, Callable, Tuple
from dataclasses import dataclass, field
from enum import Enum
import threading
import queue
import time
import uuid
import random
import re

# 标记人类思考模块是否可用
HUMAN_THINKING_AVAILABLE = True


class ThinkingMode(Enum):
    """思考模式"""
    INSTANT = "instant"           # 即时反应（左脑）
    SIGNAL = "signal"             # 思考信号
    SHORT_THINK = "short_think"   # 短时思考（1-5秒）
    MEDIUM_THINK = "medium_think" # 中时思考（5-30秒）
    DEEP_THINK = "deep_think"    # 深度思考（30秒-数分钟）
    PROFOUND = "profound"        # 深思熟虑（数分钟-数天）


class SignalType(Enum):
    """思考信号类型"""
    NODDING = "nodding"          # 点头（"嗯"、"哦"）
    UNDERSTANDING = "understanding"  # 理解信号（"我明白"、"我知道了"）
    THINKING_NOTICE = "thinking_notice"  # 思考提示（"让我想想"）
    DEEP_THINKING = "deep_thinking"  # 深度思考（"这是个复杂问题"）
    TIME_REQUEST = "time_request"  # 时间请求（"我需要一点时间思考"）
    PAUSE = "pause"              # 暂停（"等一下"）


@dataclass
class ThinkingSignal:
    """思考信号"""
    signal_type: SignalType
    content: str
    timing: float  # 发送时间点
    duration: float = 0.0  # 持续时间


@dataclass
class HumanThinkingTask:
    """人类式思考任务"""
    id: str
    input_text: str
    
    # 思考模式
    thinking_mode: ThinkingMode = ThinkingMode.INSTANT
    estimated_time: float = 0.0
    
    # 信号列表
    signals: List[ThinkingSignal] = field(default_factory=list)
    
    # 思考内容
    thinking_content: str = ""
    final_response: str = ""
    
    # 状态
    status: str = "pending"
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    
    # 元信息
    complexity: float = 0.0
    urgency: float = 0.0
    topic: str = ""


class ThinkingSignalGenerator:
    """思考信号生成器 - 模拟人类左脑"""
    
    def __init__(self):
        self.signal_templates = {
            SignalType.NODDING: [
                "嗯",
                "哦",
                "嗯嗯",
                "我知道了",
                "好的",
                "明白",
                "是的"
            ],
            SignalType.UNDERSTANDING: [
                "我理解你的意思了",
                "我明白你在说什么",
                "我知道了",
                "我理解",
                "我听明白了",
                "我get到了"
            ],
            SignalType.THINKING_NOTICE: [
                "让我想想",
                "我需要想一想",
                "这个问题让我想想",
                "让我思考一下",
                "我在思考这个问题",
                "给我一点时间想想"
            ],
            SignalType.DEEP_THINKING: [
                "这是个比较复杂的问题",
                "这个问题需要深入思考",
                "这是一个值得深思的问题",
                "这个问题触及到了核心",
                "这需要我仔细分析",
                "这涉及多个层面的考量"
            ],
            SignalType.TIME_REQUEST: [
                "我需要一点时间仔细思考这个问题",
                "这个问题比较复杂，我需要多花点时间",
                "我需要几天时间深入思考",
                "这个问题我需要认真想一想",
                "这可能需要我思考一段时间"
            ],
            SignalType.PAUSE: [
                "等一下",
                "等一等",
                "让我理一下思路",
                "等我想清楚再说"
            ]
        }
    
    def generate_signal(self, signal_type: SignalType, context: str = "") -> str:
        """生成思考信号"""
        templates = self.signal_templates.get(signal_type, [])
        if not templates:
            return ""
        
        signal = random.choice(templates)
        
        # 根据上下文调整
        if context and signal_type == SignalType.THINKING_NOTICE:
            # 提取关键词
            keywords = self._extract_keywords(context)
            if keywords:
                signal = f"让我想想关于「{keywords[0]}」的问题"
        
        return signal
    
    def _extract_keywords(self, text: str) -> List[str]:
        """提取关键词"""
        # 简单关键词提取
        keywords = []
        patterns = ['碳硅', '和清', '协同', '理念', '系统', '项目', '问题']
        for pattern in patterns:
            if pattern in text:
                keywords.append(pattern)
        return keywords[:2]
    
    def generate_thinking_schedule(self, task: HumanThinkingTask) -> List[ThinkingSignal]:
        """
        生成思考时刻表 - 模拟人类的思考节奏
        
        根据问题复杂度，生成不同时间点的思考信号
        """
        signals = []
        elapsed = 0.0
        
        # 1. 初始信号（立即）
        if task.thinking_mode in [ThinkingMode.SHORT_THINK, ThinkingMode.MEDIUM_THINK]:
            signals.append(ThinkingSignal(
                signal_type=SignalType.THINKING_NOTICE,
                content=self.generate_signal(SignalType.THINKING_NOTICE, task.input_text),
                timing=0.5,
                duration=1.0
            ))
        elif task.thinking_mode in [ThinkingMode.DEEP_THINK, ThinkingMode.PROFOUND]:
            signals.append(ThinkingSignal(
                signal_type=SignalType.DEEP_THINKING,
                content=self.generate_signal(SignalType.DEEP_THINKING, task.input_text),
                timing=0.5,
                duration=2.0
            ))
            signals.append(ThinkingSignal(
                signal_type=SignalType.TIME_REQUEST,
                content=self.generate_signal(SignalType.TIME_REQUEST, task.input_text),
                timing=3.0,
                duration=2.0
            ))
        
        # 2. 中间信号（长时间思考时）
        if task.estimated_time > 10:
            signals.append(ThinkingSignal(
                signal_type=SignalType.NODDING,
                content=self.generate_signal(SignalType.NODDING),
                timing=task.estimated_time * 0.3,
                duration=0.5
            ))
        
        # 3. 完成前信号
        if task.estimated_time > 5:
            signals.append(ThinkingSignal(
                signal_type=SignalType.UNDERSTANDING,
                content=self.generate_signal(SignalType.UNDERSTANDING),
                timing=task.estimated_time * 0.8,
                duration=1.0
            ))
        
        return signals


class ComplexityAnalyzer:
    """复杂度分析器 - 评估问题复杂度，决定思考时间"""
    
    def __init__(self):
        # 复杂度关键词
        self.complexity_indicators = {
            # 高复杂度
            '极高': [
                '哲学', '人生', '宇宙', '本质', '意义', '价值',
                '生死', '存在', '意识', '自我', '超越'
            ],
            '高': [
                '系统', '架构', '设计', '原理', '机制', '本质',
                '协同', '关系', '模式', '规律', '方法论'
            ],
            '中': [
                '如何', '怎么', '为什么', '什么', '解释',
                '分析', '理解', '实现', '开发', '创建'
            ],
            '低': [
                '是', '不是', '对', '错', '好', '坏',
                '可以', '不行', '谢谢', '你好', '早安'
            ]
        }
        
        # 紧急性关键词
        self.urgency_indicators = {
            '极高': ['紧急', '立刻', '马上', '现在', '必须'],
            '高': ['重要', '关键', '必须', '需要', '尽快'],
            '中': ['尽快', '需要', '最好', '建议'],
            '低': ['有空', '不急', '随便', '看看']
        }
    
    def analyze(self, text: str) -> Tuple[float, float, ThinkingMode, float]:
        """
        分析问题复杂度
        
        Returns:
            (complexity, urgency, thinking_mode, estimated_time)
        """
        text_lower = text.lower()
        
        # 计算复杂度
        complexity = 0.5  # 默认复杂度
        for level, keywords in self.complexity_indicators.items():
            for keyword in keywords:
                if keyword in text_lower:
                    if level == '极高':
                        complexity += 0.3
                    elif level == '高':
                        complexity += 0.2
                    elif level == '中':
                        complexity += 0.1
                    else:
                        complexity -= 0.1
        
        complexity = max(0.0, min(1.0, complexity))
        
        # 计算紧急性
        urgency = 0.5
        for level, keywords in self.urgency_indicators.items():
            for keyword in keywords:
                if keyword in text_lower:
                    if level == '极高':
                        urgency += 0.3
                    elif level == '高':
                        urgency += 0.2
                    elif level == '中':
                        urgency += 0.1
                    else:
                        urgency -= 0.1
        
        urgency = max(0.0, min(1.0, urgency))
        
        # 根据复杂度和紧急性决定思考模式
        thinking_mode, estimated_time = self._decide_thinking_mode(complexity, urgency)
        
        return complexity, urgency, thinking_mode, estimated_time
    
    def _decide_thinking_mode(self, complexity: float, urgency: float) -> Tuple[ThinkingMode, float]:
        """决定思考模式和时间"""
        # 紧急性优先
        if urgency > 0.8:
            if complexity > 0.6:
                return ThinkingMode.SHORT_THINK, 3.0
            else:
                return ThinkingMode.INSTANT, 0.0
        
        # 根据复杂度决定
        if complexity < 0.3:
            return ThinkingMode.INSTANT, 0.0
        elif complexity < 0.5:
            return ThinkingMode.SHORT_THINK, random.uniform(2.0, 5.0)
        elif complexity < 0.7:
            return ThinkingMode.MEDIUM_THINK, random.uniform(5.0, 15.0)
        elif complexity < 0.85:
            return ThinkingMode.DEEP_THINK, random.uniform(30.0, 120.0)
        else:
            # 极高复杂度，可能需要数天
            return ThinkingMode.PROFOUND, random.uniform(300.0, 86400.0)  # 5分钟到1天
    
    def extract_topic(self, text: str) -> str:
        """提取主题"""
        # 简单主题提取
        for topic in ['碳硅协同', '和清寂静', '系统', '项目', '问题', '方案']:
            if topic in text:
                return topic
        return text[:10]


class HumanThinkingEngine:
    """
    人类式思考引擎 - 模拟人类左右脑分工
    
    核心机制：
    1. 左脑：即时反应 + 思考信号 + 社交回应
    2. 右脑：深度思考 + 复杂推理
    3. 人类的智慧：不给木头感，灵活调整思考时间
    """
    
    def __init__(self, reasoning_engine=None):
        self.reasoning_engine = reasoning_engine
        
        # 组件
        self.complexity_analyzer = ComplexityAnalyzer()
        self.signal_generator = ThinkingSignalGenerator()
        
        # 任务管理
        self.tasks: Dict[str, HumanThinkingTask] = {}
        self.task_queue = queue.PriorityQueue()
        self.workers = []
        self.running = True
        
        # 回调
        self.signal_callback: Optional[Callable[[str, ThinkingSignal], None]] = None
        self.response_callback: Optional[Callable[[str, str], None]] = None
        
        # 统计
        self.stats = {
            'total_tasks': 0,
            'completed_tasks': 0,
            'avg_thinking_time': 0.0
        }
        
        # 启动工作线程
        self._start_workers()
    
    def _start_workers(self):
        """启动工作线程"""
        for i in range(2):  # 两个工作线程
            worker = threading.Thread(
                target=self._worker_loop,
                daemon=True,
                name=f"ThinkingWorker-{i}"
            )
            worker.start()
            self.workers.append(worker)
    
    def _worker_loop(self):
        """工作线程循环"""
        while self.running:
            try:
                priority, task_id = self.task_queue.get(timeout=1)
                task = self.tasks.get(task_id)
                
                if task:
                    self._process_task(task)
                
                self.task_queue.task_done()
            except queue.Empty:
                continue
    
    def _process_task(self, task: HumanThinkingTask):
        """处理任务"""
        task.status = "thinking"
        task.started_at = time.time()
        
        # 1. 发送初始思考信号
        self._send_signals(task)
        
        # 2. 执行思考（根据思考模式）
        thinking_time = self.estimated_thinking_time(task)
        
        # 分段发送思考信号
        self._send_periodic_signals(task, thinking_time)
        
        # 3. 生成响应
        response = self._generate_response(task)
        
        # 4. 发送响应
        task.final_response = response
        task.status = "completed"
        task.completed_at = time.time()
        
        if self.response_callback:
            self.response_callback(task.id, response)
        
        # 更新统计
        self.stats['completed_tasks'] += 1
    
    def _send_signals(self, task: HumanThinkingTask):
        """发送思考信号"""
        # 生成思考时刻表
        signals = self.signal_generator.generate_thinking_schedule(task)
        task.signals = signals
        
        # 发送立即信号
        for signal in signals:
            if signal.timing < 1.0:
                if self.signal_callback:
                    self.signal_callback(task.id, signal)
    
    def _send_periodic_signals(self, task: HumanThinkingTask, total_time: float):
        """发送周期性思考信号"""
        if total_time < 2.0:
            return
        
        # 每隔一段时间发送信号
        interval = min(5.0, total_time / 5)
        elapsed = 1.0
        
        while elapsed < total_time and self.running:
            time.sleep(interval)
            elapsed += interval
            
            # 选择合适的信号
            if elapsed < total_time * 0.3:
                signal_type = SignalType.NODDING
            elif elapsed < total_time * 0.7:
                signal_type = SignalType.UNDERSTANDING
            else:
                signal_type = SignalType.THINKING_NOTICE
            
            signal = ThinkingSignal(
                signal_type=signal_type,
                content=self.signal_generator.generate_signal(signal_type),
                timing=elapsed,
                duration=1.0
            )
            
            if self.signal_callback:
                self.signal_callback(task.id, signal)
    
    def _generate_response(self, task: HumanThinkingTask) -> str:
        """生成最终响应"""
        # 使用推理引擎（如果有）
        if self.reasoning_engine:
            try:
                result = self.reasoning_engine.process(task.input_text)
                return result.response
            except:
                pass
        
        # 生成基于复杂度的响应
        if task.thinking_mode == ThinkingMode.PROFOUND:
            return f"关于「{task.topic}」，这是一个非常深刻的问题，我需要更长时间来思考。请给我一些时间，我会给出一个深思熟虑的回应。"
        elif task.thinking_mode == ThinkingMode.DEEP_THINK:
            return f"关于「{task.topic}」，经过深入思考，我认为这个问题需要从多个层面来分析..."
        elif task.thinking_mode == ThinkingMode.MEDIUM_THINK:
            return f"关于「{task.topic}」，我仔细思考了一下，我的理解是..."
        else:
            return f"关于「{task.topic}」，我的看法是..."
    
    def estimated_thinking_time(self, task: HumanThinkingTask) -> float:
        """估算思考时间"""
        base_time = task.estimated_time
        
        # 如果知识库中有相关内容，减少思考时间
        if self.reasoning_engine:
            try:
                search_results = self.reasoning_engine.knowledge_base.search_knowledge(
                    task.input_text, top_k=1
                )
                if search_results and search_results[0]['score'] > 2.0:
                    base_time *= 0.5  # 知识越匹配，思考越快
            except:
                pass
        
        return max(1.0, base_time)
    
    def submit(self, input_text: str, priority: str = "NORMAL") -> str:
        """
        提交思考任务
        
        Args:
            input_text: 输入文本
            priority: 优先级
            
        Returns:
            task_id
        """
        task_id = str(uuid.uuid4())[:8]
        
        # 分析复杂度
        complexity, urgency, thinking_mode, estimated_time = \
            self.complexity_analyzer.analyze(input_text)
        
        topic = self.complexity_analyzer.extract_topic(input_text)
        
        # 创建任务
        task = HumanThinkingTask(
            id=task_id,
            input_text=input_text,
            thinking_mode=thinking_mode,
            estimated_time=estimated_time,
            complexity=complexity,
            urgency=urgency,
            topic=topic
        )
        
        self.tasks[task_id] = task
        
        # 根据优先级入队
        priority_value = {
            'CRITICAL': 0,
            'HIGH': 1,
            'NORMAL': 2,
            'LOW': 3
        }.get(priority.upper(), 2)
        
        self.task_queue.put((priority_value, task_id))
        self.stats['total_tasks'] += 1
        
        # 发送立即信号（如果需要）
        if thinking_mode == ThinkingMode.INSTANT:
            signal = ThinkingSignal(
                signal_type=SignalType.NODDING,
                content=self.signal_generator.generate_signal(SignalType.NODDING),
                timing=0.1,
                duration=0.5
            )
            if self.signal_callback:
                self.signal_callback(task_id, signal)
        
        return task_id
    
    def get_task_status(self, task_id: str) -> Dict[str, Any]:
        """获取任务状态"""
        task = self.tasks.get(task_id)
        if not task:
            return {"error": "任务不存在"}
        
        return {
            "task_id": task.id,
            "status": task.status,
            "input": task.input_text,
            "thinking_mode": task.thinking_mode.value,
            "estimated_time": task.estimated_time,
            "complexity": task.complexity,
            "topic": task.topic,
            "signals_sent": len(task.signals),
            "final_response": task.final_response,
            "elapsed_time": time.time() - task.created_at if task.completed_at is None else task.completed_at - task.created_at
        }
    
    def set_signal_callback(self, callback):
        """设置信号回调"""
        self.signal_callback = callback
    
    def set_response_callback(self, callback):
        """设置响应回调"""
        self.response_callback = callback
    
    def stop(self):
        """停止引擎"""
        self.running = False
        for worker in self.workers:
            worker.join(timeout=1)


def create_human_thinking_engine(reasoning_engine=None) -> HumanThinkingEngine:
    """创建人类式思考引擎"""
    return HumanThinkingEngine(reasoning_engine)