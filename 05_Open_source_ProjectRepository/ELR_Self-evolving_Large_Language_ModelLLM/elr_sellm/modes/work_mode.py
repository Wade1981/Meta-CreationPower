# coding: utf-8
"""
工作协同模式 - ELR-SELLM对话系统
专注于高效工作、项目管理和交付物生成
底层架构：共享左右脑 + 共享Token系统 + 共享上下文帧
"""
import time
import uuid
from typing import Dict, Any, List, Optional, Tuple


class WorkMode:
    """工作协同模式"""
    
    def __init__(self, memory_system, left_brain, right_brain, async_engine,
                 tokenizer=None, context_frames=None):
        """
        初始化工作协同模式
        
        Args:
            memory_system: 分布式记忆系统
            left_brain: 左脑模块（语义理解）
            right_brain: 右脑模块（深度思考）
            async_engine: 异步引擎
            tokenizer: 共享Token系统
            context_frames: 共享上下文帧列表
        """
        self.memory_system = memory_system
        self.left_brain = left_brain
        self.right_brain = right_brain
        self.async_engine = async_engine
        self.tokenizer = tokenizer
        self.context_frames = context_frames if context_frames is not None else []
        
        # 交付物类型
        self.deliverable_types = [
            'analysis',      # 分析报告
            'design',        # 架构设计
            'plan',          # 任务计划
            'implementation', # 代码实现
            'test',          # 测试方案
            'patent'         # 专利申请文档
        ]
        
        # 工作统计
        self.work_count = 0
        
        # 初始化专利生成器（延迟加载）
        self.patent_generator = None
        self._init_patent_generator()
    
    def process(self, user_input: str, project_id: str = None, 
               deliverable_type: str = 'analysis', context_info: Dict = None) -> Dict[str, Any]:
        """
        处理用户输入
        
        Args:
            user_input: 用户输入
            project_id: 项目ID
            deliverable_type: 交付物类型
            context_info: 上下文信息（包含语义信息、上下文帧、tokenizer）
        
        Returns:
            响应字典
        """
        start_time = time.time()
        
        # 使用传入的上下文信息或默认值
        if context_info:
            semantic_info = context_info.get('semantic_info', {})
            shared_context_frames = context_info.get('context_frames', self.context_frames)
            tokenizer = context_info.get('tokenizer', self.tokenizer)
        else:
            semantic_info = {}
            shared_context_frames = self.context_frames
            tokenizer = self.tokenizer
        
        # 1. 使用共享Token系统编码输入
        if tokenizer:
            tokens = tokenizer.encode(user_input)
            print(f"[工作模式] 输入已编码，Token数: {len(tokens)}")
        
        # 2. 如果没有项目ID，创建临时项目
        if not project_id:
            project_id = f"proj_{uuid.uuid4().hex[:8]}"
        
        # 3. 获取项目记忆和上下文
        project_info = self._get_project_info(project_id)
        context_memories = self._get_context_memories(user_input, shared_context_frames)
        
        # 4. 语义理解和需求分级
        if not semantic_info and self.left_brain:
            semantic_info = self.left_brain.semantic_understand(user_input)
        demand_level = self._classify_demand_level(user_input)
        
        # 5. 确定是否需要深度思考
        needs_deep_thinking = demand_level in ['deep', 'complex']
        
        # 6. 快速响应
        quick_response = self._generate_quick_response(user_input, demand_level)
        
        # 7. 如果需要深度思考，提交异步任务
        task_id = None
        thinking_progress = []
        response_content = None  # 添加响应内容
        deliverable_content = None  # 添加交付物内容
        
        if needs_deep_thinking:
            task_id, thinking_progress, response_content, deliverable_content = self._submit_deep_thinking_task(
                user_input,
                project_id,
                deliverable_type
            )
        
        # 8. 更新工作统计
        self.work_count += 1
        
        # 9. 更新项目记忆
        if not project_info:
            self._create_project(project_id, user_input)
        
        # 10. 生成交付物（同步或异步）
        deliverable = None
        if not needs_deep_thinking:
            deliverable = self._generate_deliverable_sync(
                user_input,
                project_id,
                deliverable_type,
                semantic_info
            )
        elif deliverable_content:
            # 如果有右脑生成的交付物内容，使用它
            deliverable = {
                'type': deliverable_type,
                'project_id': project_id,
                'generated_at': time.time(),
                'status': 'generated_by_right_brain',
                'content': deliverable_content
            }
        
        # 11. 计算执行时间
        execution_time = round(time.time() - start_time, 3)
        
        return {
            'mode': 'work',
            'response': response_content,  # 添加响应内容
            'quick_response': quick_response,
            'project_id': project_id,
            'deliverable_type': deliverable_type,
            'task_id': task_id,
            'needs_deep_thinking': needs_deep_thinking,
            'deliverable': deliverable,
            'demand_level': demand_level,
            'execution_time': execution_time,
            'thinking_progress': thinking_progress,
            'semantic_label': semantic_info.get('semantic_label', '工作任务')
        }
    
    def _get_project_info(self, project_id: str) -> Optional[Dict[str, Any]]:
        """获取项目信息"""
        if self.memory_system and hasattr(self.memory_system, 'project_memory'):
            return self.memory_system.project_memory.get_project(project_id)
        return None
    
    def _get_context_memories(self, user_input: str, context_frames: List) -> List[Dict]:
        """获取上下文记忆"""
        memories = []
        
        # 从共享上下文帧获取项目相关记忆
        for frame in reversed(context_frames[-10:]):
            # ContextFrame是dataclass，直接访问属性
            semantic_label = getattr(frame, 'semantic_label', '')
            user_input_val = getattr(frame, 'user_input', '')
            mode_val = getattr(frame, 'mode', '')
            timestamp_val = getattr(frame, 'timestamp', 0)
            
            if 'project' in semantic_label.lower() or \
               any(kw in user_input_val for kw in ['项目', '任务', '工作']):
                memories.append({
                    'content': user_input_val,
                    'mode': mode_val,
                    'timestamp': timestamp_val
                })
        
        return memories[:5]
    
    def _classify_demand_level(self, user_input: str) -> str:
        """需求分级"""
        if len(user_input) > 100 or any(keyword in user_input for keyword in ['分析', '设计', '方案', '计划']):
            return 'deep'
        elif len(user_input) > 50:
            return 'complex'
        else:
            return 'simple'
    
    def _generate_quick_response(self, user_input: str, demand_level: str) -> str:
        """生成快速响应"""
        if demand_level == 'deep':
            return '好的，我来帮你分析这个问题。这需要一些时间，让我先理清楚思路...'
        elif demand_level == 'complex':
            return '收到，让我看看怎么处理这个问题...'
        else:
            return '好的，我来处理！'
    
    def _submit_deep_thinking_task(self, user_input: str, project_id: str, 
                                  deliverable_type: str) -> Tuple[str, List, Optional[str], Optional[str]]:
        """提交深度思考任务
        
        Returns:
            Tuple: (task_id, thinking_progress, response_content, deliverable_content)
        """
        task_id = f"task_{uuid.uuid4().hex[:8]}"
        
        # 使用右脑进行深度思考
        thinking_progress = []
        response_content = None
        deliverable_content = None
        
        if self.right_brain:
            try:
                # 发送任务到右脑进行深度推理
                result = self.right_brain.deep_reason(
                    user_input,
                    task_type=deliverable_type,
                    context=f"项目: {project_id}"
                )
                thinking_progress = result.get('thinking_steps', [])
                
                # 提取右脑的深度推理结果
                reasoning_result = result.get('deep_reasoning', {})
                
                # 从深度推理结果中提取联想和灵感内容
                associations = reasoning_result.get('associations', [])
                inspirations = reasoning_result.get('inspirations', [])
                
                # 提取交付物内容
                deliverable_result = result.get('deliverable', {})
                if deliverable_result.get('content'):
                    deliverable_content = deliverable_result.get('content', '')
                elif result.get('final_response'):
                    deliverable_content = result.get('final_response', '')
                elif reasoning_result.get('tot_result'):
                    deliverable_content = str(reasoning_result.get('tot_result', ''))
                
                # 使用联想和灵感生成响应内容
                if associations or inspirations:
                    response_parts = []
                    if associations:
                        response_parts.append(f"【联想】{'；'.join(associations)}")
                    if inspirations:
                        response_parts.append(f"【灵感】{'；'.join(inspirations)}")
                    response_content = "\n\n".join(response_parts)
                    
                    print(f"[工作模式] 右脑联想: {'; '.join(associations)[:50]}...")
                    print(f"[工作模式] 右脑灵感: {'; '.join(inspirations)[:50]}...")
                elif result.get('final_response'):
                    # 如果没有联想和灵感，使用最终响应
                    response_content = result.get('final_response')
                    print(f"[工作模式] 右脑最终响应: {response_content[:50]}...")
                    
            except Exception as e:
                print(f"[工作模式] 右脑深度思考出错: {e}")
                import traceback
                traceback.print_exc()
        
        print(f"[工作模式] 已提交深度思考任务 {task_id}")
        
        return task_id, thinking_progress, response_content, deliverable_content
    
    def _create_project(self, project_id: str, user_input: str):
        """创建新项目"""
        if self.memory_system and hasattr(self.memory_system, 'project_memory'):
            self.memory_system.project_memory.create_project(
                project_id,
                f"临时项目 {project_id}",
                f"通过对话创建的项目，需求: {user_input[:50]}..."
            )
            print(f"[项目记忆] 创建项目: 临时项目 {project_id}")
    
    def _init_patent_generator(self):
        """初始化专利生成器（延迟加载）"""
        try:
            from elr_sellm.core.patent_generator import get_patent_generator
            self.patent_generator = get_patent_generator()
            print("[工作模式] 专利生成器已连接")
        except ImportError as e:
            print(f"[工作模式] 专利生成器加载失败: {e}")
            self.patent_generator = None
    
    def _generate_deliverable_sync(self, user_input: str, project_id: str, 
                                 deliverable_type: str, semantic_info: Dict) -> Dict[str, Any]:
        """同步生成交付物"""
        deliverable = {
            'type': deliverable_type,
            'project_id': project_id,
            'generated_at': time.time(),
            'status': 'generated'
        }
        
        if deliverable_type == 'analysis':
            deliverable['content'] = self._generate_analysis_report(user_input, project_id)
        elif deliverable_type == 'design':
            deliverable['content'] = self._generate_design_doc(user_input, project_id)
        elif deliverable_type == 'plan':
            deliverable['content'] = self._generate_task_plan(user_input, project_id)
        elif deliverable_type == 'implementation':
            deliverable['content'] = self._generate_code_template(user_input, project_id)
        elif deliverable_type == 'test':
            deliverable['content'] = self._generate_test_plan(user_input, project_id)
        elif deliverable_type == 'patent':
            deliverable = self._generate_patent_via_generator(user_input, project_id)
        
        return deliverable
    
    def _generate_patent_via_generator(self, user_input: str, project_id: str) -> Dict[str, Any]:
        """通过独立专利生成器生成专利文档"""
        if not self.patent_generator:
            return {
                'type': 'patent',
                'project_id': project_id,
                'generated_at': time.time(),
                'status': 'error',
                'content': '专利生成器未初始化'
            }
        
        try:
            result = self.patent_generator.generate_patent(user_input, project_id)
            return {
                'type': 'patent',
                'project_id': project_id,
                'generated_at': time.time(),
                'status': result.get('status', 'generated'),
                'content': result.get('content', ''),
                'title': result.get('title', ''),
                'file_path': result.get('file_path', '')
            }
        except Exception as e:
            print(f"[工作模式] 调用专利生成器失败: {e}")
            return {
                'type': 'patent',
                'project_id': project_id,
                'generated_at': time.time(),
                'status': 'error',
                'content': f'生成失败: {str(e)}'
            }
    
    def _generate_analysis_report(self, user_input: str, project_id: str) -> str:
        """生成分析报告"""
        return f"""# 分析报告 - {project_id}

## 问题分析
{user_input}

## 核心要点
1. 需要明确具体需求
2. 确定实施范围
3. 评估技术可行性

## 建议
1. 收集更多相关信息
2. 制定详细计划
3. 分阶段实施

生成时间: {time.strftime('%Y-%m-%d %H:%M:%S')}
"""
    
    def _generate_design_doc(self, user_input: str, project_id: str) -> str:
        """生成架构设计"""
        return f"""# 架构设计 - {project_id}

## 设计概述
{user_input}

## 核心组件
1. 前端界面
2. 业务逻辑层
3. 数据存储层
4. API接口层

## 技术选型
- 推荐使用现代开发框架
- 数据库根据需求选择
- 考虑可扩展性

生成时间: {time.strftime('%Y-%m-%d %H:%M:%S')}
"""
    
    def _generate_task_plan(self, user_input: str, project_id: str) -> str:
        """生成任务计划"""
        return f"""# 任务计划 - {project_id}

## 任务列表
1. [ ] 需求分析与确认
2. [ ] 技术方案设计
3. [ ] 开发与实现
4. [ ] 测试与验证
5. [ ] 部署上线

## 里程碑
- M1: 需求确认
- M2: 设计完成
- M3: 开发完成
- M4: 测试通过
- M5: 上线发布

生成时间: {time.strftime('%Y-%m-%d %H:%M:%S')}
"""
    
    def _generate_code_template(self, user_input: str, project_id: str) -> str:
        """生成代码模板"""
        return f"""# 代码实现 - {project_id}

```python
# ELR-SELLM 项目代码模板
# 需求: {user_input}

class {project_id.replace('-', '_').capitalize()}:
    def __init__(self):
        self.name = "{project_id}"
    
    def execute(self):
        pass

if __name__ == '__main__':
    project = {project_id.replace('-', '_').capitalize()}()
    project.execute()
```

生成时间: {time.strftime('%Y-%m-%d %H:%M:%S')}
"""
    
    def _generate_test_plan(self, user_input: str, project_id: str) -> str:
        """生成测试方案"""
        return f"""# 测试方案 - {project_id}

## 测试范围
{user_input}

## 测试类型
1. 单元测试
2. 集成测试
3. 系统测试
4. 用户验收测试

## 测试用例
- 测试用例模板
- 预期结果
- 测试条件

生成时间: {time.strftime('%Y-%m-%d %H:%M:%S')}
"""
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        return {
            'total_work_items': self.work_count,
            'mode': 'work',
            'description': '工作协同模式'
        }