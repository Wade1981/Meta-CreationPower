# 异步思考引擎
# 支持碳基无需等待硅基回应，继续输入的对话模式
import threading
import time
import queue
import random
from enum import Enum
from typing import List, Dict, Any, Optional, Callable


class ResponsePriority(Enum):
    """响应优先级"""
    CRITICAL = 1    # 紧急 - 需要立即回应
    HIGH = 2        # 高 - 尽快回应
    NORMAL = 3      # 正常 - 按顺序回应
    LOW = 4         # 低 - 延迟回应


class ThinkingTask:
    """思考任务"""
    def __init__(self, task_id: str, input_text: str, priority: ResponsePriority = ResponsePriority.NORMAL):
        self.task_id = task_id
        self.input_text = input_text
        self.priority = priority
        self.status = "pending"
        self.created_at = time.time()
        self.started_at = None
        self.completed_at = None
        self.result = None
        self.interrupted = False

    def __lt__(self, other):
        """用于PriorityQueue比较"""
        return self.priority.value < other.priority.value


class AsyncThinkingEngine:
    """异步思考引擎 - 支持并行思考和中断"""

    def __init__(self):
        self.thread_pool = []
        self.max_threads = 3
        self.task_queue = queue.PriorityQueue()
        self.results = {}
        self.is_running = True
        self.lock = threading.Lock()

        # 启动工作线程
        self._start_workers()

    def _start_workers(self):
        """启动工作线程"""
        for _ in range(self.max_threads):
            worker = threading.Thread(target=self._worker_loop, daemon=True)
            worker.start()
            self.thread_pool.append(worker)

    def _worker_loop(self):
        """工作线程循环"""
        while self.is_running:
            try:
                # 获取最高优先级任务
                priority, task = self.task_queue.get(timeout=1)

                if task.interrupted:
                    self.task_queue.task_done()
                    continue

                # 开始处理
                task.status = "thinking"
                task.started_at = time.time()

                # 执行思考（模拟耗时）
                self._execute_thinking(task)

                # 完成
                task.status = "completed"
                task.completed_at = time.time()

                # 保存结果
                with self.lock:
                    self.results[task.task_id] = task

                self.task_queue.task_done()

            except queue.Empty:
                continue
            except Exception as e:
                print(f"Worker error: {e}")

    def _execute_thinking(self, task: ThinkingTask):
        """执行思考过程（可中断）"""
        steps = [
            "理解用户意图...",
            "检索知识库...",
            "构建逻辑链...",
            "生成方案...",
            "验证优化..."
        ]

        result_parts = []
        for step in steps:
            # 检查是否被中断
            if task.interrupted:
                result_parts.append("（思考已中断）")
                break

            # 模拟思考耗时（根据优先级调整速度）
            base_delay = 0.3 if task.priority in [ResponsePriority.CRITICAL, ResponsePriority.HIGH] else 0.5
            time.sleep(base_delay + random.uniform(0, 0.2))
            result_parts.append(step)

        if not task.interrupted:
            result_parts.append("思考完成！")

        task.result = " ".join(result_parts)

    def submit_task(self, input_text: str, priority: ResponsePriority = ResponsePriority.NORMAL) -> str:
        """提交思考任务"""
        task_id = f"task_{int(time.time() * 1000)}_{random.randint(1000, 9999)}"
        task = ThinkingTask(task_id, input_text, priority)

        # 根据优先级放入队列
        self.task_queue.put((priority.value, task))

        return task_id

    def interrupt_task(self, task_id: str):
        """中断指定任务"""
        with self.lock:
            if task_id in self.results:
                self.results[task_id].interrupted = True

    def get_task_status(self, task_id: str) -> Optional[Dict[str, Any]]:
        """获取任务状态"""
        with self.lock:
            if task_id in self.results:
                task = self.results[task_id]
                return {
                    "task_id": task.task_id,
                    "status": task.status,
                    "priority": task.priority.value,
                    "result": task.result
                }
        return None

    def get_results(self) -> Dict[str, Any]:
        """获取所有已完成的结果"""
        with self.lock:
            return {k: v.result for k, v in self.results.items() if v.status == "completed"}

    def stop(self):
        """停止引擎"""
        self.is_running = False


class ResponseScheduler:
    """响应调度器 - 策略性回应"""

    def __init__(self):
        self.thinking_engine = AsyncThinkingEngine()
        self.response_queue = []
        self.last_response_time = 0
        self.response_interval = 1.0  # 最小响应间隔

    def _detect_priority(self, input_text: str) -> ResponsePriority:
        """根据输入检测优先级"""
        urgent_keywords = ["快", "紧急", "现在", "立刻", "马上", "!"]
        high_keywords = ["?", "什么", "怎么", "为什么", "吗"]

        if any(keyword in input_text for keyword in urgent_keywords):
            return ResponsePriority.CRITICAL

        if any(keyword in input_text for keyword in high_keywords):
            return ResponsePriority.HIGH

        if len(input_text) < 10:
            return ResponsePriority.NORMAL

        return ResponsePriority.LOW

    def process_input(self, input_text: str) -> Dict[str, Any]:
        """处理输入 - 立即返回，后台处理"""
        priority = self._detect_priority(input_text)
        task_id = self.thinking_engine.submit_task(input_text, priority)

        return {
            "task_id": task_id,
            "priority": priority.name,
            "message": "已收到，正在思考中..."
        }

    def has_new_response(self) -> bool:
        """检查是否有新的响应"""
        results = self.thinking_engine.get_results()
        return len(results) > len(self.response_queue)

    def get_next_response(self) -> Optional[Dict[str, Any]]:
        """获取下一个响应"""
        results = self.thinking_engine.get_results()

        # 找到未返回的结果
        for task_id, result in results.items():
            if task_id not in [r["task_id"] for r in self.response_queue]:
                response = {
                    "task_id": task_id,
                    "result": result,
                    "timestamp": time.time()
                }
                self.response_queue.append(response)
                self.last_response_time = time.time()
                return response

        return None

    def get_all_responses(self) -> List[Dict[str, Any]]:
        """获取所有响应"""
        return self.response_queue

    def is_busy(self) -> bool:
        """检查是否有正在进行的任务"""
        return self.thinking_engine.task_queue.qsize() > 0
