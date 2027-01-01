from typing import Dict, List, Any, Optional, Callable
import threading
import queue
import time
import uuid
from enum import Enum

class Priority(Enum):
    CRITICAL = 0
    HIGH = 1
    NORMAL = 2
    LOW = 3

class TaskStatus(Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"

class AsyncTask:
    """异步任务"""
    def __init__(self, task_id: str, input_text: str, priority: Priority):
        self.id = task_id
        self.input_text = input_text
        self.priority = priority
        self.status = TaskStatus.PENDING
        self.result: Optional[str] = None
        self.thinking_steps: List[str] = []
        self.created_at = time.time()
        self.completed_at: Optional[float] = None

class AsyncDialogEngine:
    """异步对话引擎 - 支持并行思考"""
    
    def __init__(self, max_workers: int = 3):
        self.max_workers = max_workers
        self.task_queue = queue.PriorityQueue()
        self.tasks: Dict[str, AsyncTask] = {}
        self.workers = []
        self.running = True
        self.response_callback: Optional[Callable[[str, str], None]] = None
        self.thinking_callback: Optional[Callable[[str, List[str]], None]] = None
        
        self._start_workers()
    
    def _start_workers(self):
        """启动工作线程"""
        for _ in range(self.max_workers):
            worker = threading.Thread(target=self._worker_loop, daemon=True)
            worker.start()
            self.workers.append(worker)
        self.running = True
    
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
    
    def _process_task(self, task: AsyncTask):
        """处理任务"""
        task.status = TaskStatus.PROCESSING
        
        thinking_steps = [
            f"理解用户意图: {task.input_text}",
            "检索相关知识...",
            "构建思考链...",
            "生成回应..."
        ]
        
        for step in thinking_steps:
            task.thinking_steps.append(step)
            if self.thinking_callback:
                self.thinking_callback(task.id, task.thinking_steps.copy())
            time.sleep(0.5)
        
        responses = [
            f"我理解了你的需求：{task.input_text}",
            "让我分析一下...",
            "好的，我来帮你处理！",
            "这个问题很有意思！"
        ]
        
        task.result = responses[hash(task.input_text) % len(responses)]
        task.status = TaskStatus.COMPLETED
        task.completed_at = time.time()
        
        if self.response_callback:
            self.response_callback(task.id, task.result)
    
    def submit_task(self, input_text: str, priority: str = "NORMAL") -> str:
        """提交异步任务"""
        task_id = str(uuid.uuid4())
        
        priority_enum = getattr(Priority, priority.upper(), Priority.NORMAL)
        
        task = AsyncTask(task_id, input_text, priority_enum)
        self.tasks[task_id] = task
        
        self.task_queue.put((priority_enum.value, task_id))
        
        return task_id
    
    def get_result(self, task_id: str) -> Dict[str, Any]:
        """获取任务结果"""
        task = self.tasks.get(task_id)
        if not task:
            return {"status": "error", "message": "任务不存在"}
        
        return {
            "task_id": task.id,
            "status": task.status.value,
            "result": task.result,
            "thinking_steps": task.thinking_steps,
            "created_at": task.created_at,
            "completed_at": task.completed_at
        }
    
    def interrupt(self, task_id: str) -> bool:
        """中断正在执行的任务"""
        task = self.tasks.get(task_id)
        if not task:
            return False
        
        if task.status == TaskStatus.PROCESSING:
            task.status = TaskStatus.FAILED
            task.result = "任务已中断"
            return True
        
        if task.status == TaskStatus.PENDING:
            task.status = TaskStatus.FAILED
            task.result = "任务已取消"
            return True
        
        return False
    
    def get_all_tasks(self) -> List[Dict[str, Any]]:
        """获取所有任务状态"""
        return [self.get_result(task_id) for task_id in self.tasks.keys()]
    
    def set_response_callback(self, callback: Callable[[str, str], None]):
        """设置响应回调函数"""
        self.response_callback = callback
    
    def set_thinking_callback(self, callback: Callable[[str, List[str]], None]):
        """设置思考过程回调函数"""
        self.thinking_callback = callback
    
    def stop(self):
        """停止引擎"""
        self.running = False
        for worker in self.workers:
            worker.join(timeout=1)