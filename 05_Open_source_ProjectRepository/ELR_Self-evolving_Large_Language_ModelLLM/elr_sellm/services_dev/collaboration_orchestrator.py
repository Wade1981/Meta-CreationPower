from typing import Dict, List, Any, Optional
import time
import os

try:
    from ..core.distributed_memory import DistributedMemorySystem
    HAS_SQLITE = True
except ImportError:
    HAS_SQLITE = False

try:
    from ..core.learning_studio import LearningStudio
    HAS_LEARNING_STUDIO = True
except ImportError:
    HAS_LEARNING_STUDIO = False


class CollaborationOrchestrator:
    """协同调度器 - 碳硅协同对话管理（集成记忆系统）"""
    
    def __init__(self, db_path: str = None):
        self.dialog_history: List[Dict[str, Any]] = []
        self.current_context = {}
        self.collaboration_level = 1  # L1-L4
        self.is_active = False
        
        # 集成分布式记忆系统
        if HAS_SQLITE:
            if db_path is None:
                base_dir = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
                db_path = os.path.join(base_dir, "data", "collaboration_memory.db")
            self.memory = DistributedMemorySystem(db_path=db_path)
            self.use_memory = True
        else:
            self.memory = None
            self.use_memory = False
        
        # 集成独立学习室
        if HAS_LEARNING_STUDIO:
            self.learning_studio = LearningStudio(max_workers=2)
            self.use_learning_studio = True
        else:
            self.learning_studio = None
            self.use_learning_studio = False
    
    def start_collaboration(self, context: Optional[Dict[str, Any]] = None):
        """开始协同对话"""
        self.is_active = True
        if context:
            self.current_context = context
        
        result = {
            'status': 'started',
            'collaboration_level': f"L{self.collaboration_level}",
            'context': self.current_context,
            'timestamp': time.time(),
            'memory_enabled': self.use_memory
        }
        
        if self.use_memory:
            result['relationship_summary'] = self.memory.get_relationship_summary()
        
        return result
    
    def end_collaboration(self):
        """结束协同对话"""
        self.is_active = False
        summary = self._generate_summary()
        
        # 保存重要对话到记忆系统
        if self.use_memory and self.dialog_history:
            self._save_important_dialogues()
        
        return {
            'status': 'ended',
            'summary': summary,
            'total_interactions': len(self.dialog_history),
            'timestamp': time.time()
        }
    
    def process_input(self, user_input: str, priority: str = "NORMAL") -> Dict[str, Any]:
        """处理用户输入"""
        if not self.is_active:
            return {'status': 'error', 'message': '协同对话未开始'}
        
        # Step 1: 保存输入到记忆系统
        if self.use_memory:
            is_important = priority in ['CRITICAL', 'HIGH']
            memory_id = self.memory.add_conversation(user_input, is_important=is_important)
        else:
            memory_id = None
        
        # Step 2: 检索相关记忆
        related_memory = []
        if self.use_memory:
            related_context = self.memory.recall_context(user_input)
            related_memory = related_context[:3]
        
        # Step 3: 生成思考步骤
        thinking_steps = self._generate_thinking_steps(user_input, priority, related_memory)
        
        input_record = {
            'id': f"input_{int(time.time() * 1000)}",
            'type': 'user',
            'content': user_input,
            'priority': priority,
            'timestamp': time.time(),
            'context': self.current_context.copy(),
            'memory_id': memory_id,
            'related_memory': related_memory
        }
        
        self.dialog_history.append(input_record)
        
        # Step 4: 生成响应
        response = self._generate_response(user_input, priority, related_memory)
        
        response_record = {
            'id': f"response_{int(time.time() * 1000)}",
            'type': 'silicon',
            'content': response['result'],
            'thinking_steps': response.get('thinking_steps', []),
            'timestamp': time.time()
        }
        
        self.dialog_history.append(response_record)
        
        return {
            'status': 'success',
            'response': response,
            'interaction_id': input_record['id'],
            'memory_id': memory_id,
            'related_memory_count': len(related_memory)
        }
    
    def _generate_thinking_steps(self, user_input: str, priority: str, related_memory: List[Dict]) -> List[str]:
        """生成思考步骤"""
        steps = []
        
        steps.append(f"Step 1: 接收碳基输入: {user_input[:30]}...")
        
        steps.append(f"Step 2: 检索记忆系统...")
        if related_memory:
            topics = [m.get('topic', 'unknown') for m in related_memory[:2]]
            steps.append(f"       相关话题: {', '.join(topics)}")
        
        steps.append(f"Step 3: 解析对话意图，优先级: {priority}")
        
        steps.append(f"Step 4: 深度思考，构建响应...")
        
        steps.append(f"Step 5: 准备反馈...")
        
        return steps
    
    def _generate_response(self, user_input: str, priority: str, related_memory: List[Dict]) -> Dict[str, Any]:
        """生成响应（基于记忆增强）"""
        
        # 根据记忆增强响应
        enhanced_content = ""
        if related_memory:
            memories_text = " ".join([m.get('content', '')[:20] for m in related_memory[:2]])
            if memories_text:
                enhanced_content = f"结合之前的讨论：{memories_text}... "
        
        responses = {
            'CRITICAL': [
                f"收到紧急请求：{user_input}，我马上处理！",
                f"紧急任务已收到，正在优先处理：{user_input}"
            ],
            'HIGH': [
                f"好的，我来帮你解答关于'{user_input}'的问题...",
                f"这是一个很好的问题！让我分析一下：{user_input}"
            ],
            'NORMAL': [
                f"我理解了你的需求：{user_input}",
                f"好的，继续说...",
                f"有意思！关于'{user_input}'..."
            ],
            'LOW': [
                f"我来仔细分析一下'{user_input}'这个问题...",
                f"这个问题需要深入思考，我会尽快回复..."
            ]
        }
        
        response_list = responses.get(priority, responses['NORMAL'])
        base_response = response_list[hash(user_input) % len(response_list)]
        
        return {
            'result': enhanced_content + base_response,
            'thinking_steps': [
                f"接收输入: {user_input}",
                f"优先级: {priority}",
                "基于记忆生成响应..." if enhanced_content else "生成响应..."
            ],
            'confidence': 0.8,
            'enhanced': bool(enhanced_content)
        }
    
    def _save_important_dialogues(self):
        """保存重要对话到记忆系统"""
        if not self.use_memory:
            return
        
        for record in self.dialog_history[-10:]:
            if record['type'] == 'user':
                self.memory.add_conversation(record['content'], is_important=True)
    
    def _generate_summary(self) -> str:
        """生成对话摘要"""
        if not self.dialog_history:
            return "对话为空"
        
        user_inputs = [
            entry['content'] for entry in self.dialog_history 
            if entry['type'] == 'user'
        ]
        
        return f"本次对话包含 {len(user_inputs)} 条用户输入，涵盖主题包括：{', '.join(user_inputs[:3])}"
    
    def get_history(self) -> List[Dict[str, Any]]:
        """获取对话历史"""
        return self.dialog_history
    
    def get_related_topics(self) -> List[str]:
        """获取相关话题"""
        if not self.use_memory:
            return []
        return self.memory.get_all_topics()
    
    def get_memory_stats(self) -> Dict[str, Any]:
        """获取记忆统计"""
        if not self.use_memory:
            return {'memory_enabled': False}
        return self.memory.get_memory_stats()
    
    def set_collaboration_level(self, level: int):
        """设置协同层级"""
        if 1 <= level <= 4:
            self.collaboration_level = level
            return True
        return False
    
    def _should_trigger_learning(self, user_input: str, response: Dict[str, Any]) -> bool:
        """判断是否需要触发学习"""
        learning_triggers = [
            '不对', '错了', '应该是', '不是这样', '错误',
            '教我', '学习', '记住', '学习一下', '帮我记',
            '这个不对', '你错了', '纠正一下', '重新说'
        ]
        
        return any(trigger in user_input for trigger in learning_triggers)
    
    def add_learning_task(self, task_type: str, data: Dict[str, Any]) -> Optional[str]:
        """添加学习任务到学习室"""
        if not self.use_learning_studio:
            return None
        
        return self.learning_studio.add_task(task_type, data)
    
    def get_learning_status(self) -> Dict[str, Any]:
        """获取学习室状态"""
        if not self.use_learning_studio:
            return {'learning_studio_enabled': False}
        
        return {
            'learning_studio_enabled': True,
            **self.learning_studio.get_stats()
        }
    
    def process_input_with_learning(self, user_input: str, priority: str = "NORMAL") -> Dict[str, Any]:
        """处理输入并触发学习"""
        result = self.process_input(user_input, priority)
        
        # 检测是否需要学习
        if self._should_trigger_learning(user_input, result):
            learning_data = {
                'input': user_input,
                'response': result.get('response', {}),
                'priority': priority,
                'timestamp': time.time()
            }
            task_id = self.add_learning_task('feedback', learning_data)
            if task_id:
                result['learning_task_id'] = task_id
        
        return result
    
    def get_status(self) -> Dict[str, Any]:
        """获取协同状态"""
        status = {
            'is_active': self.is_active,
            'collaboration_level': f"L{self.collaboration_level}",
            'total_interactions': len(self.dialog_history),
            'context': self.current_context,
            'memory_enabled': self.use_memory,
            'learning_studio_enabled': self.use_learning_studio
        }
        
        if self.use_memory:
            status['memory_stats'] = self.memory.get_memory_stats()
            status['related_topics'] = self.get_related_topics()
        
        if self.use_learning_studio:
            status['learning_stats'] = self.learning_studio.get_stats()
        
        return status