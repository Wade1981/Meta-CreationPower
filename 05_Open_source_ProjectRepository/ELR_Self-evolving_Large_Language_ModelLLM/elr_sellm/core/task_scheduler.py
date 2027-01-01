# coding: utf-8
"""
ELR-SELLM 任务调度器 - 工作/学习任务管理系统

核心功能：
1. 工作/学习话题不自动清理，而是生成进度提醒
2. 任务拆分与分发（右脑 → 工作室/学习室模型）
3. 异步任务管理（支持长时间任务）
4. 主动汇报机制（硅基主动对话）
"""

import time
import uuid
import threading
from typing import Dict, Any, List, Optional, Callable
from enum import Enum
from dataclasses import dataclass


class TaskStatus(Enum):
    """任务状态"""
    PENDING = "pending"           # 待处理
    PROCESSING = "processing"     # 处理中
    COMPLETED = "completed"       # 已完成
    FAILED = "failed"             # 失败
    WAITING = "waiting"           # 等待用户反馈
    PAUSED = "paused"             # 暂停


class TaskPriority(Enum):
    """任务优先级"""
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


@dataclass
class Task:
    """任务数据类"""
    task_id: str
    topic_id: str
    task_type: str  # work, learning, general
    description: str
    status: TaskStatus
    priority: TaskPriority
    created_at: float
    updated_at: float
    progress: float = 0.0  # 0-100
    subtasks: Optional[List[str]] = None
    assigned_to: Optional[str] = None  # studio, learning_studio, capability_model
    result: Optional[Dict] = None
    error: Optional[str] = None
    expected_duration: float = 0.0  # 预计时长（秒）
    actual_duration: float = 0.0
    
    def __post_init__(self):
        if self.subtasks is None:
            self.subtasks = []


class TaskScheduler:
    """
    任务调度器 - 管理工作/学习任务的生命周期
    
    核心流程：
    1. 右脑深度思考后拆分任务
    2. 分发任务到工作室/学习室模型
    3. 跟踪任务进度
    4. 超时提醒
    5. 主动汇报进度给用户
    """
    
    def __init__(self):
        self.tasks: Dict[str, Task] = {}
        self.topic_tasks: Dict[str, List[str]] = {}  # topic_id -> [task_ids]
        self.task_lock = threading.Lock()
        self.reminders: Dict[str, Dict] = {}  # 待处理提醒
        
        # 启动定时检查线程
        self._start_scheduler_thread()
        
        print("[任务调度器] 初始化完成")
    
    def _start_scheduler_thread(self):
        """启动定时调度线程"""
        def scheduler_loop():
            while True:
                self._check_task_timeouts()
                self._check_progress_updates()
                time.sleep(60)  # 每分钟检查一次
        
        thread = threading.Thread(target=scheduler_loop, daemon=True)
        thread.start()
        print("[任务调度器] 定时检查线程已启动")
    
    def _check_task_timeouts(self):
        """检查任务超时"""
        now = time.time()
        with self.task_lock:
            for task_id, task in list(self.tasks.items()):
                # 检查长时间运行的任务
                if task.status == TaskStatus.PROCESSING:
                    elapsed = now - task.created_at
                    # 超过1小时未完成的任务生成提醒
                    if elapsed > 3600:  # 1小时
                        self._create_timeout_reminder(task)
    
    def _check_progress_updates(self):
        """检查需要汇报进度的任务"""
        now = time.time()
        with self.task_lock:
            for task_id, task in list(self.tasks.items()):
                # 工作/学习任务每30分钟汇报一次进度
                if task.task_type in ['work', 'learning']:
                    if task.status == TaskStatus.PROCESSING:
                        elapsed = now - task.created_at
                        # 每30分钟生成进度提醒
                        if elapsed % 1800 < 60:  # 约每30分钟
                            self._create_progress_reminder(task)
    
    def _create_timeout_reminder(self, task: Task):
        """创建任务超时提醒"""
        reminder = {
            'type': 'timeout',
            'task_id': task.task_id,
            'topic_id': task.topic_id,
            'task_type': task.task_type,
            'message': f"任务'{task.description}'已运行超过1小时，当前进度{task.progress}%",
            'timestamp': time.time(),
            'urgent': True
        }
        self.reminders[task.task_id] = reminder
        print(f"[任务调度器] 任务超时提醒: {task.task_id}")
    
    def _create_progress_reminder(self, task: Task):
        """创建进度汇报提醒"""
        reminder = {
            'type': 'progress',
            'task_id': task.task_id,
            'topic_id': task.topic_id,
            'task_type': task.task_type,
            'message': f"任务'{task.description}'当前进度{task.progress}%",
            'timestamp': time.time(),
            'urgent': False,
            'progress': task.progress
        }
        self.reminders[task.task_id] = reminder
        print(f"[任务调度器] 进度提醒: {task.task_id} - {task.progress}%")
    
    def create_task(self, topic_id: str, task_type: str, description: str,
                    priority: str = 'normal', expected_duration: float = 0.0) -> str:
        """
        创建新任务
        
        Args:
            topic_id: 话题ID
            task_type: 任务类型（work, learning, general）
            description: 任务描述
            priority: 优先级（low, normal, high, urgent）
            expected_duration: 预计时长（秒）
        
        Returns:
            任务ID
        """
        task_id = f"task_{uuid.uuid4().hex[:8]}"
        
        task = Task(
            task_id=task_id,
            topic_id=topic_id,
            task_type=task_type,
            description=description,
            status=TaskStatus.PENDING,
            priority=TaskPriority[priority.upper()],
            created_at=time.time(),
            updated_at=time.time(),
            progress=0.0,
            subtasks=[],
            expected_duration=expected_duration
        )
        
        with self.task_lock:
            self.tasks[task_id] = task
            if topic_id not in self.topic_tasks:
                self.topic_tasks[topic_id] = []
            self.topic_tasks[topic_id].append(task_id)
        
        print(f"[任务调度器] 创建任务: {task_id} ({task_type})")
        return task_id
    
    def split_task(self, task_id: str, subtask_descriptions: List[str]) -> List[str]:
        """
        拆分任务为子任务
        
        Args:
            task_id: 父任务ID
            subtask_descriptions: 子任务描述列表
        
        Returns:
            子任务ID列表
        """
        if task_id not in self.tasks:
            return []
        
        parent_task = self.tasks[task_id]
        subtask_ids = []
        
        with self.task_lock:
            for desc in subtask_descriptions:
                subtask_id = self.create_task(
                    topic_id=parent_task.topic_id,
                    task_type=parent_task.task_type,
                    description=desc,
                    priority=parent_task.priority.value.lower()
                )
                subtask_ids.append(subtask_id)
                parent_task.subtasks.append(subtask_id)
                parent_task.updated_at = time.time()
        
        print(f"[任务调度器] 任务拆分为 {len(subtask_ids)} 个子任务: {task_id}")
        return subtask_ids
    
    def assign_task(self, task_id: str, assignee: str):
        """
        分配任务给执行器
        
        Args:
            task_id: 任务ID
            assignee: 执行者（studio, learning_studio, capability_model_name）
        """
        if task_id in self.tasks:
            self.tasks[task_id].assigned_to = assignee
            self.tasks[task_id].status = TaskStatus.PROCESSING
            self.tasks[task_id].updated_at = time.time()
            print(f"[任务调度器] 任务分配: {task_id} -> {assignee}")
    
    def update_progress(self, task_id: str, progress: float):
        """
        更新任务进度
        
        Args:
            task_id: 任务ID
            progress: 进度（0-100）
        """
        if task_id in self.tasks:
            self.tasks[task_id].progress = min(max(0.0, progress), 100.0)
            self.tasks[task_id].updated_at = time.time()
            
            # 检查是否完成
            if progress >= 100:
                self.tasks[task_id].status = TaskStatus.COMPLETED
                self.tasks[task_id].actual_duration = time.time() - self.tasks[task_id].created_at
                self._create_completion_reminder(self.tasks[task_id])
            
            print(f"[任务调度器] 任务进度更新: {task_id} - {progress}%")
    
    def _create_completion_reminder(self, task: Task):
        """创建任务完成提醒"""
        reminder = {
            'type': 'completion',
            'task_id': task.task_id,
            'topic_id': task.topic_id,
            'task_type': task.task_type,
            'message': f"任务'{task.description}'已完成！",
            'timestamp': time.time(),
            'urgent': True,
            'progress': 100.0,
            'duration': task.actual_duration
        }
        self.reminders[task.task_id] = reminder
        print(f"[任务调度器] 任务完成提醒: {task.task_id}")
    
    def set_task_result(self, task_id: str, result: Dict):
        """设置任务结果"""
        if task_id in self.tasks:
            self.tasks[task_id].result = result
            self.tasks[task_id].status = TaskStatus.COMPLETED
            self.tasks[task_id].updated_at = time.time()
            self.tasks[task_id].actual_duration = time.time() - self.tasks[task_id].created_at
            print(f"[任务调度器] 任务结果已设置: {task_id}")
    
    def fail_task(self, task_id: str, error: str):
        """标记任务失败"""
        if task_id in self.tasks:
            self.tasks[task_id].status = TaskStatus.FAILED
            self.tasks[task_id].error = error
            self.tasks[task_id].updated_at = time.time()
            
            reminder = {
                'type': 'failure',
                'task_id': task_id,
                'topic_id': self.tasks[task_id].topic_id,
                'task_type': self.tasks[task_id].task_type,
                'message': f"任务'{self.tasks[task_id].description}'失败: {error}",
                'timestamp': time.time(),
                'urgent': True
            }
            self.reminders[task_id] = reminder
            print(f"[任务调度器] 任务失败: {task_id} - {error}")
    
    def get_task(self, task_id: str) -> Optional[Task]:
        """获取任务信息"""
        return self.tasks.get(task_id)
    
    def get_topic_tasks(self, topic_id: str) -> List[Task]:
        """获取话题相关的所有任务"""
        task_ids = self.topic_tasks.get(topic_id, [])
        return [self.tasks.get(tid) for tid in task_ids if self.tasks.get(tid)]
    
    def get_pending_reminders(self, topic_id: str = None) -> List[Dict]:
        """
        获取待处理提醒
        
        Args:
            topic_id: 可选，过滤特定话题的提醒
        
        Returns:
            提醒列表
        """
        if topic_id:
            return [r for r in self.reminders.values() if r.get('topic_id') == topic_id]
        return list(self.reminders.values())
    
    def clear_reminder(self, task_id: str):
        """清除提醒"""
        if task_id in self.reminders:
            del self.reminders[task_id]
    
    def get_task_status(self, task_id: str) -> Dict[str, Any]:
        """获取任务状态摘要"""
        task = self.tasks.get(task_id)
        if not task:
            return {'error': '任务不存在'}
        
        return {
            'task_id': task.task_id,
            'topic_id': task.topic_id,
            'task_type': task.task_type,
            'description': task.description,
            'status': task.status.value,
            'priority': task.priority.value,
            'progress': task.progress,
            'created_at': task.created_at,
            'updated_at': task.updated_at,
            'assigned_to': task.assigned_to,
            'result': task.result,
            'error': task.error
        }
    
    def get_all_tasks(self, status_filter: str = None) -> List[Task]:
        """获取所有任务"""
        tasks = list(self.tasks.values())
        if status_filter:
            tasks = [t for t in tasks if t.status.value == status_filter]
        return tasks
    
    def get_work_learning_tasks(self) -> List[Task]:
        """获取所有工作/学习任务"""
        return [t for t in self.tasks.values() if t.task_type in ['work', 'learning']]


# 全局任务调度器实例
_task_scheduler = None


def get_global_task_scheduler() -> TaskScheduler:
    """获取全局任务调度器"""
    global _task_scheduler
    if _task_scheduler is None:
        _task_scheduler = TaskScheduler()
    return _task_scheduler
