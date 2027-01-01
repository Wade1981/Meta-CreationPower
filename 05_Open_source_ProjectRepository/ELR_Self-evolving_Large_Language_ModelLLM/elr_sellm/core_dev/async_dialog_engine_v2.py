"""
异步对话引擎 - 真正的异步思考+即时响应机制
设计理念：
1. 思考由独立线程负责
2. 思考完成通知回应线程回应
3. 在没有思考完成也可以回应对话碳基者
4. 告知对方"你的对话内容我需要先思考，你可以继续讲"
5. 随着知识掌握对数据集训练学习越多回应越快
6. 把对方内容拆分：需要深度思考部分 + 可以暂时回应部分
"""

from typing import Dict, List, Any, Optional, Callable, Tuple
from dataclasses import dataclass, field
from enum import Enum
import threading
import queue
import time
import uuid
import re


class Priority(Enum):
    """优先级"""
    CRITICAL = 0
    HIGH = 1
    NORMAL = 2
    LOW = 3


class TaskStatus(Enum):
    """任务状态"""
    PENDING = "pending"
    THINKING = "thinking"
    QUICK_RESPONSE_SENT = "quick_response_sent"
    COMPLETED = "completed"
    FAILED = "failed"


class ResponseType(Enum):
    """响应类型"""
    QUICK = "quick"          # 快速响应（即时）
    FULL = "full"            # 完整响应（思考后）
    THINKING_NOTICE = "thinking_notice"  # 思考提示


@dataclass
class AsyncTask:
    """异步任务"""
    id: str
    input_text: str
    priority: Priority
    status: TaskStatus = TaskStatus.PENDING
    result: Optional[str] = None
    quick_response: Optional[str] = None
    thinking_steps: List[str] = field(default_factory=list)
    thinking_parts: List[str] = field(default_factory=list)
    quick_parts: List[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    thinking_started_at: Optional[float] = None
    completed_at: Optional[float] = None
    confidence: float = 0.0
    needs_deep_thinking: bool = False


@dataclass
class ThinkingProgress:
    """思考进度"""
    task_id: str
    current_step: int
    total_steps: int
    step_description: str
    elapsed_time: float
    estimated_remaining: float


class ContentAnalyzer:
    """内容分析器 - 拆分需要深度思考的部分和可以暂时回应的部分"""
    
    def __init__(self):
        # 快速响应关键词（可以暂时回应）
        self.quick_keywords = [
            '你好', '嗨', 'hello', '哈喽', '早安', '晚安',
            '谢谢', '感谢', '好的', '明白', '了解',
            '是', '不是', '对', '不对', '可以', '不行',
            '继续', '好的', '嗯', '哦'
        ]
        
        # 深度思考关键词（需要深度思考）
        self.deep_keywords = [
            '什么是', '如何', '为什么', '怎么', '原理',
            '解释', '分析', '设计', '实现', '开发',
            '协同', '理念', '概念', '思考', '推理',
            '帮我', '请', '需要', '应该', '必须',
            '问题', '困难', '挑战', '复杂'
        ]
    
    def analyze(self, text: str) -> Tuple[List[str], List[str], bool]:
        """
        分析内容，拆分为快速回应部分和深度思考部分
        
        Returns:
            (quick_parts, thinking_parts, needs_deep_thinking)
        """
        quick_parts = []
        thinking_parts = []
        needs_deep = False
        
        # 检查是否包含快速响应关键词
        for keyword in self.quick_keywords:
            if keyword in text.lower():
                quick_parts.append(keyword)
        
        # 检查是否包含深度思考关键词
        for keyword in self.deep_keywords:
            if keyword in text.lower():
                thinking_parts.append(keyword)
                needs_deep = True
        
        # 如果文本较长（超过20字），通常需要深度思考
        if len(text) > 20:
            needs_deep = True
        
        # 如果包含问号，通常需要思考
        if '?' in text or '？' in text:
            needs_deep = True
        
        return quick_parts, thinking_parts, needs_deep
    
    def generate_quick_response(self, text: str, quick_parts: List[str]) -> str:
        """生成快速响应"""
        if quick_parts:
            # 有快速关键词，生成即时回应
            if any(k in text.lower() for k in ['你好', '嗨', 'hello', '哈喽']):
                return "你好！我收到了你的消息。"
            
            if any(k in text.lower() for k in ['谢谢', '感谢']):
                return "不客气！"
            
            if any(k in text.lower() for k in ['好的', '明白', '了解']):
                return "好的，我明白了。"
        
        # 默认快速响应
        return f"收到：{text[:30]}..."


class ThinkingWorker(threading.Thread):
    """思考工作线程"""
    
    def __init__(self, engine: 'AsyncDialogEngineV2'):
        super().__init__(daemon=True)
        self.engine = engine
        self.running = True
    
    def run(self):
        """工作线程主循环"""
        while self.running:
            try:
                priority, task_id = self.engine.task_queue.get(timeout=1)
                task = self.engine.tasks.get(task_id)
                
                if task:
                    self._process_task(task)
                
                self.engine.task_queue.task_done()
            except queue.Empty:
                continue
    
    def _process_task(self, task: AsyncTask):
        """处理任务"""
        task.status = TaskStatus.THINKING
        task.thinking_started_at = time.time()
        
        # 1. 首先发送快速响应（如果有）
        self._send_quick_response(task)
        
        # 2. 如果需要深度思考，发送思考提示
        if task.needs_deep_thinking:
            self._send_thinking_notice(task)
        
        # 3. 执行深度思考
        self._deep_thinking(task)
        
        # 4. 发送完整响应
        self._send_full_response(task)
    
    def _send_quick_response(self, task: AsyncTask):
        """发送快速响应"""
        if task.quick_parts:
            quick_response = self.engine.content_analyzer.generate_quick_response(
                task.input_text, task.quick_parts
            )
            task.quick_response = quick_response
            task.status = TaskStatus.QUICK_RESPONSE_SENT
            
            # 通过回调发送快速响应
            if self.engine.quick_response_callback:
                self.engine.quick_response_callback(task.id, quick_response, ResponseType.QUICK)
    
    def _send_thinking_notice(self, task: AsyncTask):
        """发送思考提示"""
        notice = f"【思考提示】你的对话内容「{task.input_text[:30]}...」我需要先思考一下，你可以继续讲，思考完成会即时回应。"
        
        task.thinking_steps.append(notice)
        
        # 通过回调发送思考提示
        if self.engine.thinking_callback:
            progress = ThinkingProgress(
                task_id=task.id,
                current_step=0,
                total_steps=4,
                step_description="开始思考",
                elapsed_time=0,
                estimated_remaining=5.0
            )
            self.engine.thinking_callback(task.id, progress)
    
    def _deep_thinking(self, task: AsyncTask):
        """深度思考过程"""
        thinking_steps = [
            ("理解用户意图", 1.0),
            ("检索相关知识", 1.5),
            ("构建思考链", 1.0),
            ("生成完整回应", 1.0)
        ]
        
        total_steps = len(thinking_steps)
        
        for i, (step_name, duration) in enumerate(thinking_steps):
            # 检查是否被中断
            if not self.running or task.status == TaskStatus.FAILED:
                return
            
            step_desc = f"[{i+1}/{total_steps}] {step_name}: {task.input_text[:30]}..."
            task.thinking_steps.append(step_desc)
            
            # 发送思考进度
            if self.engine.thinking_callback:
                elapsed = time.time() - task.thinking_started_at
                progress = ThinkingProgress(
                    task_id=task.id,
                    current_step=i + 1,
                    total_steps=total_steps,
                    step_description=step_desc,
                    elapsed_time=elapsed,
                    estimated_remaining=sum(d for _, d in thinking_steps[i+1:])
                )
                self.engine.thinking_callback(task.id, progress)
            
            # 模拟思考时间（实际应用中这里会调用神经网络推理）
            time.sleep(duration * 0.5)  # 缩短时间用于演示
    
    def _send_full_response(self, task: AsyncTask):
        """发送完整响应"""
        # 使用神经网络推理引擎生成响应（如果有）
        if self.engine.reasoning_engine:
            try:
                result = self.engine.reasoning_engine.process(task.input_text)
                task.result = result.response
                task.confidence = result.confidence
            except:
                task.result = self._generate_fallback_response(task)
        else:
            task.result = self._generate_fallback_response(task)
        
        task.status = TaskStatus.COMPLETED
        task.completed_at = time.time()
        
        # 通过回调发送完整响应
        if self.engine.response_callback:
            self.engine.response_callback(task.id, task.result, ResponseType.FULL)
    
    def _generate_fallback_response(self, task: AsyncTask) -> str:
        """生成备用响应"""
        if task.thinking_parts:
            return f"关于「{task.input_text[:30]}...」，经过思考，我的理解是：这是一个值得深入探讨的问题。"
        return f"我理解了你的意思：{task.input_text}"
    
    def stop(self):
        """停止线程"""
        self.running = False


class AsyncDialogEngineV2:
    """
    异步对话引擎 V2 - 真正的异步思考+即时响应
    
    核心特性：
    1. 思考由独立线程负责
    2. 思考完成通知回应线程回应
    3. 在没有思考完成也可以回应对话碳基者
    4. 告知对方"你的对话内容我需要先思考，你可以继续讲"
    5. 随着知识掌握对数据集训练学习越多回应越快
    6. 把对方内容拆分：需要深度思考部分 + 可以暂时回应部分
    """
    
    def __init__(self, max_workers: int = 3, reasoning_engine: Any = None):
        self.max_workers = max_workers
        self.reasoning_engine = reasoning_engine
        self.task_queue = queue.PriorityQueue()
        self.tasks: Dict[str, AsyncTask] = {}
        self.workers: List[ThinkingWorker] = []
        self.running = True
        
        # 内容分析器
        self.content_analyzer = ContentAnalyzer()
        
        # 回调函数
        self.response_callback: Optional[Callable[[str, str, ResponseType], None]] = None
        self.quick_response_callback: Optional[Callable[[str, str, ResponseType], None]] = None
        self.thinking_callback: Optional[Callable[[str, ThinkingProgress], None]] = None
        
        # 统计
        self.stats = {
            'total_tasks': 0,
            'completed_tasks': 0,
            'avg_thinking_time': 0.0,
            'avg_response_time': 0.0
        }
        
        self._start_workers()
    
    def _start_workers(self):
        """启动工作线程"""
        for _ in range(self.max_workers):
            worker = ThinkingWorker(self)
            worker.start()
            self.workers.append(worker)
    
    def submit(self, input_text: str, priority: str = "NORMAL") -> str:
        """
        提交异步任务
        
        Args:
            input_text: 输入文本
            priority: 优先级 (CRITICAL, HIGH, NORMAL, LOW)
            
        Returns:
            task_id: 任务ID
        """
        task_id = str(uuid.uuid4())[:8]
        
        priority_enum = getattr(Priority, priority.upper(), Priority.NORMAL)
        
        # 分析内容
        quick_parts, thinking_parts, needs_deep = self.content_analyzer.analyze(input_text)
        
        task = AsyncTask(
            id=task_id,
            input_text=input_text,
            priority=priority_enum,
            quick_parts=quick_parts,
            thinking_parts=thinking_parts,
            needs_deep_thinking=needs_deep
        )
        
        self.tasks[task_id] = task
        self.task_queue.put((priority_enum.value, task_id))
        self.stats['total_tasks'] += 1
        
        return task_id
    
    def get_task_status(self, task_id: str) -> Dict[str, Any]:
        """获取任务状态"""
        task = self.tasks.get(task_id)
        if not task:
            return {"error": "任务不存在"}
        
        return {
            "task_id": task.id,
            "status": task.status.value,
            "input": task.input_text,
            "quick_response": task.quick_response,
            "full_response": task.result,
            "thinking_steps": task.thinking_steps,
            "confidence": task.confidence,
            "needs_deep_thinking": task.needs_deep_thinking,
            "elapsed_time": time.time() - task.created_at if task.completed_at is None else task.completed_at - task.created_at
        }
    
    def get_all_tasks(self) -> List[Dict[str, Any]]:
        """获取所有任务"""
        return [self.get_task_status(task_id) for task_id in self.tasks.keys()]
    
    def set_response_callback(self, callback: Callable[[str, str, ResponseType], None]):
        """设置响应回调"""
        self.response_callback = callback
    
    def set_quick_response_callback(self, callback: Callable[[str, str, ResponseType], None]):
        """设置快速响应回调"""
        self.quick_response_callback = callback
    
    def set_thinking_callback(self, callback: Callable[[str, ThinkingProgress], None]):
        """设置思考进度回调"""
        self.thinking_callback = callback
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        completed = [t for t in self.tasks.values() if t.status == TaskStatus.COMPLETED]
        
        if completed:
            avg_thinking = sum(
                (t.completed_at - t.thinking_started_at) if t.thinking_started_at and t.completed_at else 0
                for t in completed
            ) / len(completed)
            
            avg_total = sum(
                (t.completed_at - t.created_at) if t.completed_at else 0
                for t in completed
            ) / len(completed)
            
            self.stats['completed_tasks'] = len(completed)
            self.stats['avg_thinking_time'] = avg_thinking
            self.stats['avg_response_time'] = avg_total
        
        return self.stats
    
    def stop(self):
        """停止引擎"""
        self.running = False
        for worker in self.workers:
            worker.stop()
            worker.join(timeout=1)
    
    def clear_completed_tasks(self):
        """清理已完成任务"""
        completed_ids = [
            task_id for task_id, task in self.tasks.items()
            if task.status == TaskStatus.COMPLETED
        ]
        for task_id in completed_ids:
            del self.tasks[task_id]


def create_async_dialog_engine(reasoning_engine: Any = None) -> AsyncDialogEngineV2:
    """创建异步对话引擎"""
    return AsyncDialogEngineV2(max_workers=3, reasoning_engine=reasoning_engine)