"""
异步对话处理器 - 完整实现异步对话流程

功能：
1. 接收输入列表（对话者输入信息）
2. 左脑把信息放进列表，从列表取最早信息提交给老师
3. 老师深度思考过程不被中断（独立线程完整执行）
4. 提交信息时通知左脑"信息已经交给老师，请等待"
5. 思考完成有内容输出时告知左脑（通过回调）
6. 左脑通过回调获取内容后进入下一步处理
7. 接收输入列表此条信息被标记已回应
8. 形成对话链，支持Transformer深度学习推理

核心设计：
- 每个老师思考任务在独立线程中完整执行，不会被中断
- 使用回调机制通知左脑思考状态变化
- 思考过程是原子操作，确保完整性
"""

from typing import Dict, List, Any, Optional, Callable
import threading
import queue
import time
import uuid

from .advanced_dialogue_processor import AdvancedDialogueProcessor, get_global_dialogue_processor
from .dialogue_chain_manager import DialogueChainManager, get_global_chain_manager
from .training_sample_manager import TrainingSampleManager, get_global_training_manager
from .multi_turn_semantic_engine import MultiTurnSemanticEngine, get_global_semantic_engine


class AsyncDialogProcessor:
    """异步对话处理器"""
    
    def __init__(self):
        self.input_queue = queue.Queue()  # 输入队列（线程安全）
        self.processing_tasks = {}  # 正在处理的任务 {task_id: task_info}
        self.running = True
        self.processing_thread = None
        
        # 依赖模块
        self.dialogue_processor = get_global_dialogue_processor()
        self.chain_manager = get_global_chain_manager()
        self.training_manager = get_global_training_manager()
        self.semantic_engine = get_global_semantic_engine()  # 多轮语义引擎
        
        # 当前对话链ID和语义对话ID
        self.current_chain_id = None
        self.current_semantic_dialogue_id = None
        
        # 回调函数 - 用于通知左脑状态变化
        self.on_submitted: Optional[Callable[[str, str], None]] = None           # 信息已提交给老师 (task_id, user_input)
        self.on_thinking_start: Optional[Callable[[str], None]] = None          # 老师开始思考 (task_id)
        self.on_thinking_progress: Optional[Callable[[str, int, str], None]] = None  # 思考进度 (task_id, progress, message)
        self.on_response_ready: Optional[Callable[[str, str, str, List[str]], None]] = None  # 响应就绪 (task_id, user_input, response, refs)
        self.on_error: Optional[Callable[[str, Exception], None]] = None        # 处理错误 (task_id, error)
        self.on_log: Optional[Callable[[str], None]] = None                     # 日志输出回调 (message)
        
        # 启动队列处理线程
        self._start_processing_thread()
    
    def _log(self, message: str):
        """日志输出方法 - 通过回调或直接打印"""
        if self.on_log:
            self.on_log(message)
        else:
            print(message)
    
    def _start_processing_thread(self):
        """启动处理线程"""
        self.processing_thread = threading.Thread(target=self._processing_loop, daemon=True)
        self.processing_thread.start()
        self._log("[异步对话处理器] 处理线程已启动")
    
    def _processing_loop(self):
        """处理循环"""
        while self.running:
            try:
                # 从队列获取输入（超时1秒）
                task = self.input_queue.get(timeout=1)
                
                if task:
                    self._process_task(task)
                
                self.input_queue.task_done()
            except queue.Empty:
                continue
            except Exception as e:
                self._log(f"[异步对话处理器] 处理循环错误: {e}")
    
    def _process_task(self, task: Dict[str, Any]):
        """处理单个任务 - 确保老师思考过程不被中断"""
        task_id = task['task_id']
        user_input = task['user_input']
        
        self._log(f"[异步对话处理器] 开始处理任务: {task_id}")
        
        try:
            # 步骤1: 创建/获取对话链
            if not self.current_chain_id:
                self.current_chain_id = self.chain_manager.create_chain()
            
            # 步骤2: 标记任务为处理中（确保思考过程不被中断）
            self.processing_tasks[task_id] = {
                'user_input': user_input,
                'status': 'submitted',
                'start_time': time.time()
            }
            
            # 步骤3: 通知左脑"信息已经交给老师，请等待"
            if self.on_submitted:
                self.on_submitted(task_id, user_input)
            
            self._log("[异步对话处理器] 信息已提交给老师，请等待...")
            
            # 步骤4: 启动独立线程执行完整的老师思考过程（原子操作，不被中断）
            # 使用非守护线程确保思考过程完整执行
            processing_thread = threading.Thread(
                target=self._execute_dialogue_process,
                args=(task_id, user_input),
                daemon=False  # 非守护线程，确保思考过程不被中断
            )
            processing_thread.start()
            
        except Exception as e:
            self._log(f"[异步对话处理器] 任务处理失败: {e}")
            # 移除任务标记
            if task_id in self.processing_tasks:
                del self.processing_tasks[task_id]
            if self.on_error:
                self.on_error(task_id, e)
    
    def _execute_dialogue_process(self, task_id: str, user_input: str):
        """执行对话处理 - 完整的老师思考流程，不被中断"""
        try:
            # 更新任务状态：老师开始思考
            if task_id in self.processing_tasks:
                self.processing_tasks[task_id]['status'] = 'thinking'
            
            # 步骤1: 创建/获取语义对话ID（多轮上下文管理）
            if not self.current_semantic_dialogue_id:
                self.current_semantic_dialogue_id = self.semantic_engine.create_dialogue()
                self._log(f"[异步对话处理器] 创建语义对话: {self.current_semantic_dialogue_id}")
            
            # 步骤2: 记录用户输入到语义引擎（生成语义Token）
            user_turn = self.semantic_engine.add_turn(
                dialogue_id=self.current_semantic_dialogue_id,
                speaker_type='user',
                content=user_input
            )
            self._log(f"[异步对话处理器] 语义Token已生成，用户输入已记录")
            
            # 步骤3: 通知左脑老师开始思考
            if self.on_thinking_start:
                self.on_thinking_start(task_id)
            
            self._log(f"[异步对话处理器] [任务{task_id}] 老师开始深度思考...")
            
            # 步骤4: 通知思考进度
            if self.on_thinking_progress:
                self.on_thinking_progress(task_id, 25, "正在分析用户意图")
            
            # 步骤5: 调用真实的Qwen模型生成响应
            # 这个过程是原子的，不会被中断
            qwen_response = self._call_qwen_model(user_input)
            
            # 步骤6: 记录老师输出到语义引擎
            teacher_turn = self.semantic_engine.add_turn(
                dialogue_id=self.current_semantic_dialogue_id,
                speaker_type='teacher',
                content=qwen_response
            )
            
            if self.on_thinking_progress:
                self.on_thinking_progress(task_id, 50, "老师响应生成完成")
            
            # 步骤7: 添加训练样本
            self.training_manager.add_sample(
                user_input=user_input,
                qwen_response=qwen_response,
                topic="对话",
                emotion="neutral",
                intent=self._detect_intent(user_input)
            )
            
            if self.on_thinking_progress:
                self.on_thinking_progress(task_id, 60, "训练样本已保存")
            
            # 步骤8: 知识蒸馏 - 从老师输出中提取知识
            knowledge = self.semantic_engine.extract_knowledge(self.current_semantic_dialogue_id)
            self._log(f"[异步对话处理器] 知识蒸馏完成，关键词: {knowledge.get('topic_keywords', [])[:3]}")
            
            if self.on_thinking_progress:
                self.on_thinking_progress(task_id, 65, "知识蒸馏完成")
            
            # 步骤9: 使用高级对话处理器处理（深度语义分析 + 方案生成 + 评分）
            result = self.dialogue_processor.process(user_input, qwen_response)
            
            # 步骤10: 记录左脑方案到语义引擎
            scheme_content = f"方案类型: {result.get('scheme_type', 'unknown')}, 评分: {result.get('final_score', 0)}"
            scheme_turn = self.semantic_engine.add_turn(
                dialogue_id=self.current_semantic_dialogue_id,
                speaker_type='left_brain',
                content=scheme_content,
                sub_type='scheme'
            )
            
            if self.on_thinking_progress:
                self.on_thinking_progress(task_id, 80, "高级对话处理完成")
            
            # 步骤11: 左脑自主推理（基于共享上下文，不依赖老师）
            left_brain_infer_result = self.semantic_engine.left_brain_infer(
                dialogue_id=self.current_semantic_dialogue_id,
                user_input=user_input
            )
            self._log(f"[异步对话处理器] 左脑自主推理完成，置信度: {left_brain_infer_result.get('confidence', 0):.2f}")
            
            # 步骤12: 记录左脑输出到语义引擎
            left_brain_turn = self.semantic_engine.add_turn(
                dialogue_id=self.current_semantic_dialogue_id,
                speaker_type='left_brain',
                content=result['final_response'],
                sub_type='output'
            )
            
            # 步骤13: 获取对话链上下文
            context = self.chain_manager.get_chain_context(self.current_chain_id)
            
            # 步骤14: 决策：提炼参考内容（用于下一轮回应方案设计）
            extracted_refs = self._extract_reference_content(result)
            # 添加左脑推理结果到参考内容
            extracted_refs.append(f"左脑推理意图: {left_brain_infer_result.get('intent', '')}")
            extracted_refs.append(f"左脑推理情感: {left_brain_infer_result.get('emotion', '')}")
            
            # 步骤15: 更新对话链
            self.chain_manager.add_turn(
                chain_id=self.current_chain_id,
                user_input=user_input,
                qwen_response=qwen_response,
                left_brain_response=result['final_response'],
                topic_keywords=self._extract_keywords(user_input)
            )
            
            if self.on_thinking_progress:
                self.on_thinking_progress(task_id, 100, "对话链更新完成")
            
            # 步骤16: 更新任务状态为完成
            if task_id in self.processing_tasks:
                self.processing_tasks[task_id]['status'] = 'completed'
                self.processing_tasks[task_id]['end_time'] = time.time()
            
            # 步骤17: 标记语义轮次已回应
            self.semantic_engine.mark_responded(self.current_semantic_dialogue_id, user_turn.turn_id)
            
            # 步骤18: 先显示思考完成消息
            self._log(f"[异步对话处理器] [任务{task_id}] 老师思考完成，内容已通知左脑")
            
            # 步骤19: 通知左脑响应就绪（思考完成，有内容输出）
            if self.on_response_ready:
                # 获取原始用户输入（从处理任务中获取）
                original_input = self.processing_tasks.get(task_id, {}).get('user_input', '')
                self.on_response_ready(task_id, original_input, result['final_response'], extracted_refs)
            
        except Exception as e:
            self._log(f"[异步对话处理器] [任务{task_id}] 对话处理失败: {e}")
            # 更新任务状态为失败
            if task_id in self.processing_tasks:
                self.processing_tasks[task_id]['status'] = 'failed'
            if self.on_error:
                self.on_error(task_id, e)
    
    def _call_qwen_model(self, user_input: str) -> str:
        """调用真实的Qwen2模型生成响应"""
        try:
            # 先尝试从开发版导入
            try:
                from elr_sellm.core_dev.capability_manager import get_global_capability_manager
                capability_manager = get_global_capability_manager()
            except ImportError:
                # 回退到稳定版
                from elr_sellm.core.capability_manager import get_global_capability_manager
                capability_manager = get_global_capability_manager()
            
            # 调试信息：打印当前可用模型
            available_models = list(capability_manager.model_pool.keys())
            self._log(f"[异步对话处理器] 当前可用模型: {available_models}")
            self._log(f"[异步对话处理器] dialogue_processor.llm_model: {getattr(self.dialogue_processor, 'llm_model', None)}")
            
            # 检查模型是否可用（支持多种匹配方式）
            model_to_use = None
            
            # 方式1: 使用dialogue_processor中设置的模型
            if getattr(self.dialogue_processor, 'llm_model', None) and self.dialogue_processor.llm_model in capability_manager.model_pool:
                model_to_use = self.dialogue_processor.llm_model
            
            # 方式2: 查找模型池中包含qwen的模型
            if model_to_use is None:
                for model_name in capability_manager.model_pool:
                    if 'qwen' in model_name.lower():
                        model_to_use = model_name
                        break
            
            # 方式3: 使用模型池中的第一个模型
            if model_to_use is None and available_models:
                model_to_use = available_models[0]
            
            if model_to_use:
                self._log(f"[异步对话处理器] 调用Qwen模型: {model_to_use}")
                
                # 构建prompt
                prompt = f"""请作为一位专业的AI助手，详细回答用户的问题：

用户问：{user_input}

请给出详细、专业的回答。
"""
                
                # 调用模型
                result = capability_manager.invoke_model(
                    model_name=model_to_use,
                    prompt=prompt,
                    max_length=512,
                    temperature=0.7,
                    debug=False
                )
                
                if result and isinstance(result, str):
                    self._log(f"[异步对话处理器] Qwen模型响应成功")
                    return result.strip()
                else:
                    self._log(f"[异步对话处理器] Qwen模型返回空响应")
                    return self._fallback_response(user_input)
            else:
                self._log(f"[异步对话处理器] 模型不可用，使用备用响应")
                return self._fallback_response(user_input)
                
        except Exception as e:
            self._log(f"[异步对话处理器] 调用Qwen模型失败: {e}")
            import traceback
            traceback.print_exc()
            return self._fallback_response(user_input)
    
    def _fallback_response(self, user_input: str) -> str:
        """备用响应（当模型不可用时）"""
        responses = {
            "记忆系统": "记忆系统的更新确实能提升对话的连贯性和上下文理解能力。通过更好的记忆管理，系统可以记住更多的对话历史，从而提供更个性化和准确的回复。",
            "天气": "天气情况会受到多种因素影响，建议您查看当地气象预报获取最新信息。保持适当的防晒和补水很重要哦。",
            "你好": "你好！我是ELR-SELLM系统，很高兴为您服务。请问有什么我可以帮助您的？",
            "什么是": "这是一个很好的问题！让我来为您详细解释一下...",
            "如何": "关于这个问题，我可以提供一些建议：首先...其次...最后..."
        }
        
        for key, response in responses.items():
            if key in user_input:
                time.sleep(1)
                return response
        
        time.sleep(0.5)
        return f"我理解您的需求：{user_input}。这是一个很有意思的话题，我们可以进一步探讨。"
    
    def _detect_intent(self, user_input: str) -> str:
        """检测意图"""
        intent_keywords = {
            "提问": ["什么", "怎么", "为什么", "如何", "哪里", "谁", "吗", "？", "呢"],
            "请求": ["帮", "请", "能否", "希望", "想", "需要"],
            "陈述": ["是", "有", "可以", "会", "能", "已经", "正在"],
            "问候": ["你好", "您好", "嗨", "哈喽"]
        }
        
        for intent, keywords in intent_keywords.items():
            if any(kw in user_input for kw in keywords):
                return intent
        
        return "陈述"
    
    def _extract_keywords(self, text: str) -> List[str]:
        """提取关键词"""
        common_words = ["的", "了", "是", "在", "和", "有", "我", "你", "他", "她", "它", 
                       "这", "那", "很", "都", "就", "也", "要", "会", "可以", "能", "不"]
        tokens = text.split()
        keywords = [t for t in tokens if len(t) > 1 and t not in common_words]
        return keywords[:5]
    
    def _extract_reference_content(self, result: Dict[str, Any]) -> List[str]:
        """提炼参考内容"""
        refs = []
        
        # 从分析结果提取
        analysis = result.get('analysis_result', {})
        keywords = analysis.get('keywords', [])
        if keywords:
            refs.append(f"关键词: {'、'.join(keywords)}")
        
        # 从方案中提取
        schemes = result.get('schemes', [])
        for scheme in schemes[:2]:
            refs.append(f"{scheme['name']}: {scheme['content'][:30]}...")
        
        return refs
    
    def submit_input(self, user_input: str) -> str:
        """提交用户输入"""
        task_id = f"task_{int(time.time() * 1000)}_{uuid.uuid4().hex[:8]}"
        
        task = {
            'task_id': task_id,
            'user_input': user_input,
            'timestamp': time.time()
        }
        
        self.input_queue.put(task)
        
        self._log(f"[异步对话处理器] 输入已提交: {task_id}")
        return task_id
    
    def set_callbacks(self, on_thinking_start: Callable[[str], None] = None,
                      on_response_ready: Callable[[str, str, List[str]], None] = None,
                      on_error: Callable[[str, Exception], None] = None):
        """设置回调函数"""
        self.on_thinking_start = on_thinking_start
        self.on_response_ready = on_response_ready
        self.on_error = on_error
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        return {
            "queue_size": self.input_queue.qsize(),
            "current_chain_id": self.current_chain_id,
            "processing_tasks_count": len(self.processing_tasks),
            "training_samples": self.training_manager.get_stats()
        }
    
    def stop(self):
        """停止处理器"""
        self.running = False
        self._log("[异步对话处理器] 正在停止...")


# 全局实例
_async_processor_instance: Optional[AsyncDialogProcessor] = None


def get_global_async_processor() -> AsyncDialogProcessor:
    """获取异步对话处理器全局实例"""
    global _async_processor_instance
    if _async_processor_instance is None:
        _async_processor_instance = AsyncDialogProcessor()
    return _async_processor_instance


# 测试
if __name__ == "__main__":
    print("===== 异步对话处理器测试 =====")
    
    def on_thinking(user_input):
        print(f"\n[回调] 老师正在思考: \"{user_input}\"")
        print("[回调] 您可以继续输入，我会依次处理...")
    
    def on_response(task_id, response, refs):
        print(f"\n[回调] 响应就绪 - 任务ID: {task_id}")
        print(f"[回调] 最终回应:\n{response}")
        if refs:
            print(f"[回调] 提炼的参考内容:")
            for ref in refs:
                print(f"  - {ref}")
    
    def on_error(task_id, error):
        print(f"\n[回调] 错误 - 任务ID: {task_id}, 错误: {error}")
    
    processor = AsyncDialogProcessor()
    processor.set_callbacks(on_thinking, on_response, on_error)
    
    # 模拟用户输入
    test_inputs = [
        "老师我们elr_sellm系统更新更强大记忆系统了",
        "这个记忆系统是如何工作的？",
        "能详细解释一下吗？"
    ]
    
    for i, input_text in enumerate(test_inputs):
        print(f"\n=== 输入 {i+1} ===")
        task_id = processor.submit_input(input_text)
        print(f"已提交: {task_id}")
        time.sleep(0.5)  # 模拟用户输入间隔
    
    # 等待处理完成
    time.sleep(10)
    
    print("\n===== 测试完成 =====")
    print("统计信息:", processor.get_stats())
