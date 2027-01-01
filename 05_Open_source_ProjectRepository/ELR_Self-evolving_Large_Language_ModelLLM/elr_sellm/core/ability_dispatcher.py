from typing import Dict, Any, Optional
import time

class AbilityDispatcher:
    """能力调度器 - 任务分发与管理"""
    
    def __init__(self):
        self.models: Dict[str, Any] = {}
        self.strategies = {
            'priority': self._strategy_priority,
            'availability': self._strategy_availability,
            'load_balance': self._strategy_load_balance
        }
    
    def dispatch(self, task_type: str, task_content: str, priority: str = "NORMAL") -> Dict[str, Any]:
        """根据任务类型分发到相应的能力模型"""
        if task_type not in self.models:
            return self._handle_unknown_task(task_type, task_content)
        
        model = self.models[task_type]
        
        try:
            start_time = time.time()
            result = model.execute(task_content, priority)
            latency = time.time() - start_time
            
            return {
                'status': 'success',
                'result': result,
                'source_model': task_type,
                'confidence': result.get('confidence', 0.8),
                'latency': latency,
                'thinking_steps': result.get('thinking_steps', [])
            }
        except Exception as e:
            return {
                'status': 'error',
                'message': str(e),
                'source_model': task_type
            }
    
    def register_model(self, model_type: str, model_instance):
        """注册能力模型"""
        self.models[model_type] = model_instance
    
    def unregister_model(self, model_type: str):
        """注销能力模型"""
        if model_type in self.models:
            del self.models[model_type]
    
    def list_models(self) -> Dict[str, Any]:
        """列出所有注册的模型"""
        return {
            'available_models': list(self.models.keys()),
            'count': len(self.models)
        }
    
    def get_model_info(self, model_type: str) -> Optional[Dict[str, Any]]:
        """获取模型信息"""
        if model_type in self.models:
            model = self.models[model_type]
            return {
                'type': model_type,
                'name': getattr(model, 'name', model_type),
                'description': getattr(model, 'description', 'No description'),
                'version': getattr(model, 'version', '1.0')
            }
        return None
    
    def _handle_unknown_task(self, task_type: str, task_content: str) -> Dict[str, Any]:
        """处理未知任务类型"""
        return {
            'status': 'fallback',
            'result': f"我收到了你的请求：{task_content}。这是一个{task_type}类型的任务。我会尽力处理！",
            'source_model': 'fallback',
            'confidence': 0.5,
            'thinking_steps': [
                f"识别到任务类型: {task_type}",
                "当前没有专门的处理模型",
                "使用默认回退处理"
            ]
        }
    
    def _strategy_priority(self, tasks: list) -> list:
        """按优先级策略排序"""
        priority_order = {'CRITICAL': 0, 'HIGH': 1, 'NORMAL': 2, 'LOW': 3}
        return sorted(tasks, key=lambda t: priority_order.get(t.get('priority', 'NORMAL'), 2))
    
    def _strategy_availability(self, tasks: list) -> list:
        """按可用性策略排序"""
        return tasks
    
    def _strategy_load_balance(self, tasks: list) -> list:
        """按负载均衡策略排序"""
        return tasks
    
    def set_strategy(self, strategy_name: str):
        """设置调度策略"""
        if strategy_name in self.strategies:
            self.current_strategy = self.strategies[strategy_name]
        else:
            raise ValueError(f"Unknown strategy: {strategy_name}")

class BaseAbilityModel:
    """能力模型基类"""
    
    name = "Base Model"
    description = "Base ability model"
    version = "1.0"
    
    def execute(self, task_content: str, priority: str = "NORMAL") -> Dict[str, Any]:
        """执行任务"""
        return {
            'result': f"Processed: {task_content}",
            'confidence': 0.8,
            'thinking_steps': []
        }

class KnowledgeModel(BaseAbilityModel):
    """知识问答模型"""
    name = "Knowledge Model"
    description = "知识问答能力模型"
    
    def execute(self, task_content: str, priority: str = "NORMAL") -> Dict[str, Any]:
        responses = [
            f"关于'{task_content}'的知识：这是一个有趣的话题！",
            f"我来帮你解答关于'{task_content}'的问题...",
            f"'{task_content}'涉及多个方面，让我简要介绍一下..."
        ]
        return {
            'result': responses[hash(task_content) % len(responses)],
            'confidence': 0.85,
            'thinking_steps': [
                f"分析问题: {task_content}",
                "检索知识库...",
                "整理答案..."
            ]
        }

class CreationModel(BaseAbilityModel):
    """创作生成模型"""
    name = "Creation Model"
    description = "创作生成能力模型"
    
    def execute(self, task_content: str, priority: str = "NORMAL") -> Dict[str, Any]:
        return {
            'result': f"好的，我来帮你创作关于'{task_content}'的内容！让我开始构思...",
            'confidence': 0.75,
            'thinking_steps': [
                f"理解创作需求: {task_content}",
                "构思框架...",
                "填充内容..."
            ]
        }

class CalculationModel(BaseAbilityModel):
    """计算推理模型"""
    name = "Calculation Model"
    description = "计算推理能力模型"
    
    def execute(self, task_content: str, priority: str = "NORMAL") -> Dict[str, Any]:
        try:
            result = eval(task_content)
            return {
                'result': f"计算结果：{task_content} = {result}",
                'confidence': 0.95,
                'thinking_steps': [
                    f"解析表达式: {task_content}",
                    "执行计算...",
                    f"得到结果: {result}"
                ]
            }
        except:
            return {
                'result': f"我来帮你分析'{task_content}'...",
                'confidence': 0.7,
                'thinking_steps': [
                    f"分析计算需求: {task_content}",
                    "处理计算..."
                ]
            }

class ConversationModel(BaseAbilityModel):
    """对话模型"""
    name = "Conversation Model"
    description = "日常对话能力模型"
    
    def execute(self, task_content: str, priority: str = "NORMAL") -> Dict[str, Any]:
        responses = [
            f"我理解了！{task_content}",
            "好的，继续说...",
            "有意思！",
            "我在听呢！"
        ]
        return {
            'result': responses[hash(task_content) % len(responses)],
            'confidence': 0.8,
            'thinking_steps': [
                f"理解输入: {task_content}",
                "生成回应..."
            ]
        }