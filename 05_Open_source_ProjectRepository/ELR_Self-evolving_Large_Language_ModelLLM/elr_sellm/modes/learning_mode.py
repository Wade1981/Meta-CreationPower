# coding: utf-8
"""
协同进步模式 - ELR-SELLM对话系统
专注于双向学习、知识沉淀和能力提升
底层架构：共享左右脑 + 共享Token系统 + 共享上下文帧

双向学习机制：
1. 碳基教硅基 → 更新左右脑模型
2. 硅基教碳基 → 基于左右脑知识生成教学内容
3. 知识蒸馏 → 右脑知识传递到左脑
4. 模型自更新 → 学习成果持久化到左右脑
"""
import time
import uuid
import re
from typing import Dict, Any, List, Optional, Tuple


class TrainingMode:
    """训练模式枚举"""
    PRETRAIN = 'pretrain'
    EXPERT = 'expert'
    DISTILLATION = 'distillation'
    LOW_RESOURCE = 'low_resource'


class LearningMode:
    """协同进步模式 - 双向学习驱动的自进化系统"""
    
    def __init__(self, memory_system, left_brain, right_brain, async_engine, learning_studio,
                 tokenizer=None, context_frames=None):
        """
        初始化协同进步模式
        
        Args:
            memory_system: 分布式记忆系统
            left_brain: 左脑模块（语义理解）
            right_brain: 右脑模块（深度思考）
            async_engine: 异步引擎
            learning_studio: 学习室
            tokenizer: 共享Token系统
            context_frames: 共享上下文帧列表
        """
        self.memory_system = memory_system
        self.left_brain = left_brain
        self.right_brain = right_brain
        self.async_engine = async_engine
        self.learning_studio = learning_studio
        self.tokenizer = tokenizer
        self.context_frames = context_frames if context_frames is not None else []
        
        # 学习任务类型
        self.learning_task_types = [
            'feedback',       # 反馈学习
            'memory',         # 记忆增强
            'skill',          # 技能学习
            'fine_tune',      # 模型微调
            'knowledge',      # 知识更新
            'pretrain',       # 预训练
            'distillation',   # 知识蒸馏
            'expert_train'    # 专家模式训练
        ]
        
        # 训练模式配置
        self.training_configs = {
            TrainingMode.PRETRAIN: {
                'batch_size': 32,
                'epochs': 10,
                'learning_rate': 1e-4,
                'strategy': 'masked_language_modeling'
            },
            TrainingMode.EXPERT: {
                'batch_size': 16,
                'epochs': 5,
                'learning_rate': 5e-5,
                'strategy': 'few_shot_learning'
            },
            TrainingMode.DISTILLATION: {
                'batch_size': 64,
                'epochs': 8,
                'learning_rate': 3e-4,
                'strategy': 'knowledge_distillation',
                'teacher_model': 'right_brain',
                'student_model': 'left_brain'
            },
            TrainingMode.LOW_RESOURCE: {
                'batch_size': 8,
                'epochs': 20,
                'learning_rate': 1e-3,
                'strategy': 'parameter_efficient',
                'use_quantization': True,
                'use_pruning': True,
                'max_memory_mb': 512
            }
        }
        
        # 数据集管理
        self.datasets = {
            'basic_code': {
                'name': '基础代码数据集',
                'type': 'code',
                'size': 10000,
                'format': 'json',
                'description': '包含Python、JavaScript等基础代码示例'
            },
            'documentation': {
                'name': '技术文档数据集',
                'type': 'text',
                'size': 5000,
                'format': 'md',
                'description': '技术文档、教程、API说明'
            },
            'conversations': {
                'name': '对话数据集',
                'type': 'text',
                'size': 20000,
                'format': 'json',
                'description': '对话历史、问答对'
            },
            'knowledge_graph': {
                'name': '知识图谱数据集',
                'type': 'graph',
                'size': 50000,
                'format': 'rdf',
                'description': '实体关系数据'
            }
        }
        
        # 知识库索引
        self.knowledge_base = {
            'concepts': [],    # 概念知识
            'skills': [],      # 技能知识
            'experiences': [], # 经验知识
            'rules': []        # 规则知识
        }
        
        # 学习统计
        self.learning_count = 0
        self.training_sessions = 0
        self.knowledge_acquired = 0
        
        # 左右脑更新记录
        self.left_brain_updates = 0
        self.right_brain_updates = 0
        
        print("[学习模式] 双向学习机制已初始化")
    
    def process(self, user_input: str, learning_mode: str = 'carbon_teach_silicon',
                context_info: Dict = None) -> Dict[str, Any]:
        """
        处理用户输入
        
        Args:
            user_input: 用户输入
            learning_mode: 学习模式 ('carbon_teach_silicon' 或 'silicon_teach_carbon')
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
            print(f"[学习模式] 输入已编码，Token数: {len(tokens)}")
        
        # 2. 获取学习上下文
        learning_context = self._get_learning_context(user_input, shared_context_frames)
        
        # 3. 语义理解（如果没有传入）
        if not semantic_info and self.left_brain:
            semantic_info = self.left_brain.semantic_understand(user_input)
        
        # 4. 检测训练模式请求
        training_mode = self._detect_training_mode(user_input)
        if training_mode:
            result = self._process_training_request(user_input, training_mode)
            result['execution_time'] = round(time.time() - start_time, 3)
            result['semantic_label'] = '训练任务'
            return result
        
        # 5. 确定学习方向
        if '教我' in user_input or '学习' in user_input and '让我' not in user_input:
            learning_mode = 'silicon_teach_carbon'
        elif '记住' in user_input or '这是' in user_input:
            learning_mode = 'carbon_teach_silicon'
        
        # 6. 处理不同学习模式
        if learning_mode == 'carbon_teach_silicon':
            result = self._process_carbon_teaching(user_input, semantic_info)
        else:
            result = self._process_silicon_teaching(user_input, semantic_info, learning_context)
        
        # 7. 更新学习统计
        self.learning_count += 1
        
        # 8. 计算执行时间
        execution_time = round(time.time() - start_time, 3)
        
        result['execution_time'] = execution_time
        result['semantic_label'] = semantic_info.get('semantic_label', '学习任务')
        return result
    
    def _detect_training_mode(self, user_input: str) -> Optional[str]:
        """检测训练模式请求"""
        if '预训练' in user_input or 'pretrain' in user_input.lower():
            return TrainingMode.PRETRAIN
        elif '专家' in user_input and '模式' in user_input:
            return TrainingMode.EXPERT
        elif '蒸馏' in user_input or 'distill' in user_input.lower():
            return TrainingMode.DISTILLATION
        elif '低资源' in user_input or '轻量化' in user_input or 'small' in user_input.lower():
            return TrainingMode.LOW_RESOURCE
        return None
    
    def _process_training_request(self, user_input: str, training_mode: str) -> Dict[str, Any]:
        """处理训练请求"""
        config = self.training_configs.get(training_mode, {})
        
        # 选择数据集
        dataset = self._select_dataset(training_mode)
        
        # 准备训练
        result = self._prepare_training(training_mode, config, dataset)
        
        # 执行训练并更新左右脑
        if training_mode == TrainingMode.DISTILLATION:
            self._perform_knowledge_distillation()
        
        return {
            'mode': 'learning',
            'learning_mode': 'training',
            'training_mode': training_mode,
            'config': config,
            'dataset': dataset,
            'status': 'training_prepared',
            'message': result['message'],
            'estimated_time': result.get('estimated_time', '未知'),
            'brain_updates': {
                'left_brain_updated': self.left_brain_updates,
                'right_brain_updated': self.right_brain_updates
            }
        }
    
    def _select_dataset(self, training_mode: str) -> Dict[str, Any]:
        """根据训练模式选择数据集"""
        if training_mode == TrainingMode.PRETRAIN:
            return self.datasets['conversations']
        elif training_mode == TrainingMode.EXPERT:
            return self.datasets['documentation']
        elif training_mode == TrainingMode.DISTILLATION:
            return self.datasets['knowledge_graph']
        elif training_mode == TrainingMode.LOW_RESOURCE:
            return {**self.datasets['basic_code'], 'sample_size': 1000}
        return self.datasets['conversations']
    
    def _prepare_training(self, training_mode: str, config: Dict, dataset: Dict) -> Dict[str, Any]:
        """准备训练任务"""
        mode_names = {
            TrainingMode.PRETRAIN: '预训练模式',
            TrainingMode.EXPERT: '专家模式',
            TrainingMode.DISTILLATION: '知识蒸馏',
            TrainingMode.LOW_RESOURCE: '低资源训练模式'
        }
        
        messages = {
            TrainingMode.PRETRAIN: f"""已配置{mode_names[training_mode]}:
- 数据集: {dataset['name']} ({dataset['size']}条)
- 批大小: {config.get('batch_size', 32)}
- 训练轮数: {config.get('epochs', 10)}
- 学习率: {config.get('learning_rate', 1e-4)}
- 策略: {config.get('strategy', 'MLM')}

开始预训练...""",
            TrainingMode.EXPERT: f"""已配置{mode_names[training_mode]}:
- 数据集: {dataset['name']}
- 采用小样本学习策略
- 专注于专业知识深度训练

开始专家模式训练...""",
            TrainingMode.DISTILLATION: f"""已配置{mode_names[training_mode]}:
- 教师模型: 右脑 ({config.get('teacher_model', '大型模型')})
- 学生模型: 左脑 ({config.get('student_model', '小型模型')})
- 数据集: {dataset['name']}
- 知识蒸馏策略已启用

开始知识蒸馏，将右脑深度知识传递到左脑...""",
            TrainingMode.LOW_RESOURCE: f"""已配置{mode_names[training_mode]}:
- 量化: {'启用' if config.get('use_quantization') else '禁用'}
- 剪枝: {'启用' if config.get('use_pruning') else '禁用'}
- 最大内存: {config.get('max_memory_mb', 512)}MB
- 小批量训练: {config.get('batch_size', 8)}
- 数据集采样: 1000条

低资源训练模式已启动，适合边缘设备..."""
        }
        
        self.training_sessions += 1
        
        return {
            'message': messages.get(training_mode, '训练配置完成'),
            'estimated_time': '5-30分钟'
        }
    
    def _perform_knowledge_distillation(self):
        """执行知识蒸馏 - 将右脑知识传递到左脑"""
        print("[学习模式] 执行知识蒸馏...")
        
        # 从右脑提取知识
        if self.right_brain and hasattr(self.right_brain, 'knowledge_base'):
            right_brain_knowledge = self.right_brain.knowledge_base
            
            # 将知识传递到左脑
            if self.left_brain and hasattr(self.left_brain, 'update_knowledge'):
                for key, value in right_brain_knowledge.items():
                    try:
                        self.left_brain.update_knowledge(key, value)
                        self.left_brain_updates += 1
                    except Exception as e:
                        print(f"[学习模式] 更新左脑知识失败: {e}")
        
        print(f"[学习模式] 知识蒸馏完成，左脑更新 {self.left_brain_updates} 次")
    
    def _get_learning_context(self, user_input: str, context_frames: List[Dict]) -> List[Dict]:
        """获取学习上下文"""
        contexts = []
        
        for frame in reversed(context_frames[-10:]):
            frame_mode = getattr(frame, 'mode', '')
            frame_user_input = getattr(frame, 'user_input', '')
            frame_timestamp = getattr(frame, 'timestamp', 0)
            
            if 'learning' in frame_mode or \
               any(kw in frame_user_input for kw in ['学习', '教我', '记住', '训练', '预训练']):
                contexts.append({
                    'content': frame_user_input,
                    'mode': frame_mode,
                    'timestamp': frame_timestamp
                })
        
        return contexts[:5]
    
    def _process_carbon_teaching(self, user_input: str, semantic_info: Dict[str, Any]) -> Dict[str, Any]:
        """处理碳基教硅基 - 更新左右脑模型"""
        # 1. 识别学习内容类型
        task_type = self._identify_learning_task_type(user_input)
        
        # 2. 创建学习任务
        task_id = self._create_learning_task(user_input, task_type)
        
        # 3. 快速响应
        quick_response = self._generate_learning_quick_response(task_type)
        
        # 4. 更新左脑 - 语义理解模型
        self._update_left_brain(user_input, semantic_info, task_type)
        
        # 5. 更新右脑 - 深度推理模型
        self._update_right_brain(user_input, semantic_info, task_type)
        
        # 6. 提交学习任务到学习室
        learning_result = None
        if self.learning_studio:
            learning_result = self._submit_to_learning_studio(user_input, task_type, task_id)
        
        # 7. 更新记忆系统
        if self.memory_system:
            self.memory_system.add_knowledge(user_input, task_type=task_type)
            self.knowledge_acquired += 1
        
        # 8. 生成验证问题（可选）
        verification_question = self._generate_verification_question(user_input, task_type)
        
        return {
            'mode': 'learning',
            'learning_mode': 'carbon_teach_silicon',
            'task_type': task_type,
            'task_id': task_id,
            'quick_response': quick_response,
            'learning_result': learning_result,
            'verification_question': verification_question,
            'status': 'learning_in_progress',
            'brain_updates': {
                'left_brain_updated': self.left_brain_updates,
                'right_brain_updated': self.right_brain_updates
            }
        }
    
    def _update_left_brain(self, user_input: str, semantic_info: Dict[str, Any], task_type: str):
        """更新左脑 - 语义理解模型"""
        if not self.left_brain:
            return
        
        try:
            # 更新语义理解规则
            if hasattr(self.left_brain, 'update_semantic_rules'):
                self.left_brain.update_semantic_rules(user_input, semantic_info)
            
            # 扩展意图识别
            if hasattr(self.left_brain, 'add_intent_pattern'):
                intent_pattern = {
                    'pattern': user_input[:50],
                    'intent': semantic_info.get('intent', task_type),
                    'confidence': 0.8
                }
                self.left_brain.add_intent_pattern(intent_pattern)
            
            # 更新实体识别
            if hasattr(self.left_brain, 'update_entity_recognition'):
                self.left_brain.update_entity_recognition(user_input)
            
            self.left_brain_updates += 1
            print(f"[学习模式] 左脑已更新 (累计: {self.left_brain_updates})")
            
        except Exception as e:
            print(f"[学习模式] 更新左脑失败: {e}")
    
    def _update_right_brain(self, user_input: str, semantic_info: Dict[str, Any], task_type: str):
        """更新右脑 - 深度推理模型"""
        if not self.right_brain:
            return
        
        try:
            # 更新知识库
            if hasattr(self.right_brain, 'update_knowledge_base'):
                knowledge_item = {
                    'content': user_input,
                    'type': task_type,
                    'semantic_label': semantic_info.get('semantic_label', ''),
                    'timestamp': time.time()
                }
                self.right_brain.update_knowledge_base(knowledge_item)
            
            # 更新推理规则
            if hasattr(self.right_brain, 'update_reasoning_rules'):
                self.right_brain.update_reasoning_rules(user_input, task_type)
            
            # 更新联想网络
            if hasattr(self.right_brain, 'update_association_network'):
                self.right_brain.update_association_network(user_input)
            
            self.right_brain_updates += 1
            print(f"[学习模式] 右脑已更新 (累计: {self.right_brain_updates})")
            
        except Exception as e:
            print(f"[学习模式] 更新右脑失败: {e}")
    
    def _process_silicon_teaching(self, user_input: str, semantic_info: Dict[str, Any],
                                  learning_context: List[Dict]) -> Dict[str, Any]:
        """处理硅基教碳基 - 基于左右脑知识生成教学内容"""
        # 1. 理解碳基要学习什么
        topic = self._extract_learning_topic(user_input)
        
        # 2. 从左脑获取语义分析
        left_brain_insights = self._get_left_brain_insights(topic)
        
        # 3. 从右脑获取深度知识
        right_brain_knowledge = self._get_right_brain_knowledge(topic)
        
        # 4. 检索相关知识
        related_knowledge = self._retrieve_related_knowledge(topic)
        
        # 5. 构建教学内容（结合左右脑知识）
        teaching_content = self._build_teaching_content(topic, related_knowledge, 
                                                       left_brain_insights, right_brain_knowledge)
        
        # 6. 设计练习
        practice_exercise = self._design_practice_exercise(topic)
        
        # 7. 提取右脑的联想和灵感内容作为响应
        response_content = None
        if right_brain_knowledge:
            # 从深度推理结果中提取联想和灵感
            deep_reasoning = right_brain_knowledge.get('deep_reasoning', {})
            associations = deep_reasoning.get('associations', [])
            inspirations = deep_reasoning.get('inspirations', [])
            
            if associations or inspirations:
                response_parts = []
                if associations:
                    response_parts.append(f"【联想】{'；'.join(associations)}")
                if inspirations:
                    response_parts.append(f"【灵感】{'；'.join(inspirations)}")
                response_content = "\n\n".join(response_parts)
                print(f"[学习模式] 右脑联想: {'; '.join(associations)[:50]}...")
                print(f"[学习模式] 右脑灵感: {'; '.join(inspirations)[:50]}...")
            elif right_brain_knowledge.get('final_response'):
                response_content = right_brain_knowledge.get('final_response')
        
        # 8. 返回教学内容
        result = {
            'mode': 'learning',
            'learning_mode': 'silicon_teach_carbon',
            'topic': topic,
            'response': response_content,  # 添加响应内容
            'teaching_content': teaching_content,
            'practice_exercise': practice_exercise,
            'related_knowledge_count': len(related_knowledge) if related_knowledge else 0,
            'status': 'ready_to_teach',
            'knowledge_sources': {
                'from_left_brain': left_brain_insights is not None,
                'from_right_brain': right_brain_knowledge is not None
            }
        }
        
        # 如果没有响应内容，使用教学内容作为响应
        if not response_content and teaching_content:
            result['response'] = teaching_content
        
        return result
    
    def _get_left_brain_insights(self, topic: str) -> Optional[Dict[str, Any]]:
        """从左脑获取语义分析洞察"""
        if not self.left_brain:
            return None
        
        try:
            if hasattr(self.left_brain, 'analyze_topic'):
                return self.left_brain.analyze_topic(topic)
            elif hasattr(self.left_brain, 'semantic_understand'):
                return self.left_brain.semantic_understand(topic)
        except Exception as e:
            print(f"[学习模式] 获取左脑洞察失败: {e}")
        
        return None
    
    def _get_right_brain_knowledge(self, topic: str) -> Optional[Dict[str, Any]]:
        """从右脑获取深度知识"""
        if not self.right_brain:
            return None
        
        try:
            if hasattr(self.right_brain, 'deep_reason'):
                return self.right_brain.deep_reason(topic, task_type='knowledge')
            elif hasattr(self.right_brain, 'process_semantic_task'):
                task_packet = {
                    'raw_text': topic,
                    'semantic_label': '知识查询',
                    'need_deep_reason': True
                }
                return self.right_brain.process_semantic_task(task_packet)
        except Exception as e:
            print(f"[学习模式] 获取右脑知识失败: {e}")
        
        return None
    
    def _identify_learning_task_type(self, user_input: str) -> str:
        """识别学习任务类型"""
        if '反馈' in user_input or '不对' in user_input or '纠正' in user_input:
            return 'feedback'
        elif '记住' in user_input or '记下来' in user_input:
            return 'memory'
        elif '技能' in user_input or '学会' in user_input:
            return 'skill'
        elif '知识' in user_input or '这是' in user_input:
            return 'knowledge'
        elif '训练' in user_input or '模型' in user_input:
            return 'fine_tune'
        else:
            return 'memory'
    
    def _create_learning_task(self, user_input: str, task_type: str) -> str:
        """创建学习任务"""
        task_id = f"learn_{uuid.uuid4().hex[:8]}"
        print(f"[学习模式] 创建学习任务 {task_id}, 类型: {task_type}")
        return task_id
    
    def _generate_learning_quick_response(self, task_type: str) -> str:
        """生成学习快速响应"""
        responses = {
            'feedback': '好的，我来学习这个反馈...',
            'memory': '我记住了！',
            'skill': '好的，我来学习这个技能！',
            'fine_tune': '好的，我来进行模型微调...',
            'knowledge': '好的，我来学习这个新知识！',
            'pretrain': '好的，开始预训练模式...',
            'distillation': '好的，开始知识蒸馏...',
            'expert_train': '好的，进入专家模式训练...'
        }
        return responses.get(task_type, '好的，我来学习！')
    
    def _submit_to_learning_studio(self, user_input: str, task_type: str, task_id: str) -> Optional[Dict[str, Any]]:
        """提交到学习室"""
        if not self.learning_studio:
            return None
        
        try:
            result = self.learning_studio.add_learning_task({
                'task_id': task_id,
                'type': task_type,
                'content': user_input,
                'priority': 'high',
                'source': 'conversation'
            })
            return result
        except Exception as e:
            print(f"[学习模式] 提交到学习室失败: {e}")
            return None
    
    def _generate_verification_question(self, user_input: str, task_type: str) -> Optional[str]:
        """生成验证问题"""
        if task_type in ['knowledge', 'memory']:
            return f"让我确认一下：我学到的是 '{user_input[:50]}...' 吗？"
        return None
    
    def _extract_learning_topic(self, user_input: str) -> str:
        """提取学习主题"""
        keywords = re.findall(r'[^\s，。？！]+', user_input)
        return ' '.join(keywords[:5])
    
    def _retrieve_related_knowledge(self, topic: str) -> List[Dict[str, Any]]:
        """检索相关知识"""
        try:
            if self.memory_system:
                return self.memory_system.recall_spindle(topic)
        except:
            pass
        return []
    
    def _build_teaching_content(self, topic: str, related_knowledge: List[Dict[str, Any]],
                                left_brain_insights=None, right_brain_knowledge=None) -> str:
        """构建教学内容（结合左右脑知识）"""
        content = f"# {topic} 学习指南\n\n"
        
        content += "## 概述\n"
        content += f"让我们一起来学习关于 '{topic}' 的内容！\n\n"
        
        # 添加左脑语义分析
        if left_brain_insights:
            content += "## 语义分析（左脑）\n"
            content += f"- 语义标签: {left_brain_insights.get('semantic_label', '未识别')}\n"
            content += f"- 意图分类: {left_brain_insights.get('intent', '未知')}\n"
            content += "\n"
        
        # 添加右脑深度知识
        if right_brain_knowledge:
            content += "## 深度分析（右脑）\n"
            if 'final_response' in right_brain_knowledge:
                content += right_brain_knowledge['final_response']
                content += "\n\n"
        
        if related_knowledge:
            content += "## 相关知识\n"
            for i, knowledge in enumerate(related_knowledge[:5], 1):
                content += f"{i}. {knowledge.get('topic', '知识点')}\n"
        
        content += "\n## 学习要点\n"
        content += "1. 理解基本概念\n"
        content += "2. 掌握关键方法\n"
        content += "3. 多练习实践\n"
        content += "4. 及时总结归纳\n"
        
        return content
    
    def _design_practice_exercise(self, topic: str) -> Optional[str]:
        """设计练习"""
        return f"""# {topic} 练习题

## 练习任务
1. 回顾刚才学习的内容
2. 尝试在实际场景中应用
3. 记录你的学习心得

## 思考问题
1. 这个知识点在什么情况下最有用？
2. 你能想到哪些创新的应用方式？
"""
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        return {
            'total_learning_sessions': self.learning_count,
            'total_training_sessions': self.training_sessions,
            'knowledge_acquired': self.knowledge_acquired,
            'left_brain_updates': self.left_brain_updates,
            'right_brain_updates': self.right_brain_updates,
            'mode': 'learning',
            'description': '协同进步模式',
            'available_datasets': list(self.datasets.keys()),
            'available_training_modes': list(self.training_configs.keys())
        }