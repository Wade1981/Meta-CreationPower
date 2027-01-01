# coding: utf-8
"""
同频共振模式 - ELR-SELLM对话系统
专注于深度思维共舞、共振等级提升和创新协作
底层架构：共享左右脑 + 共享Token系统 + 共享上下文帧
"""
import time
import random
from typing import Dict, Any, List, Optional


class ResonanceMode:
    """同频共振模式"""
    
    def __init__(self, memory_system, left_brain, right_brain, async_engine, resonance_evaluator,
                 tokenizer=None, context_frames=None):
        """
        初始化同频共振模式
        
        Args:
            memory_system: 分布式记忆系统
            left_brain: 左脑模块（语义理解）
            right_brain: 右脑模块（深度思考）
            async_engine: 异步引擎
            resonance_evaluator: 共振评估器
            tokenizer: 共享Token系统
            context_frames: 共享上下文帧列表
        """
        self.memory_system = memory_system
        self.left_brain = left_brain
        self.right_brain = right_brain
        self.async_engine = async_engine
        self.resonance_evaluator = resonance_evaluator
        self.tokenizer = tokenizer
        self.context_frames = context_frames if context_frames is not None else []
        
        # 共振等级
        self.resonance_levels = {
            1: '思维跟随',  # L1: 被动理解
            2: '思维对话',  # L2: 主动互动
            3: '思维协作',  # L3: 协同推理
            4: '思维融合'   # L4: 同频共振
        }
        
        # 当前共振等级
        self.current_level = 1
        
        # 共振统计
        self.resonance_count = 0
    
    def process(self, user_input: str, resonance_level: int = None,
                context_info: Dict = None) -> Dict[str, Any]:
        """
        处理用户输入
        
        Args:
            user_input: 用户输入
            resonance_level: 共振等级 (1-4)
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
            mode = context_info.get('mode', 'resonance')
        else:
            semantic_info = {}
            shared_context_frames = self.context_frames
            tokenizer = self.tokenizer
            mode = 'resonance'
        
        # 1. 使用共享Token系统编码输入
        if tokenizer:
            tokens = tokenizer.encode(user_input)
            print(f"[共振模式] 输入已编码，Token数: {len(tokens)}")
        
        # 2. 设置共振等级
        if resonance_level is not None:
            self.current_level = max(1, min(4, resonance_level))
        
        # 3. 语义理解（如果没有传入）
        if not semantic_info and self.left_brain:
            semantic_info = self.left_brain.semantic_understand(user_input)
        
        # 4. 获取共振上下文
        resonance_context = self._get_resonance_context(shared_context_frames)
        
        # 5. 碳硅协同理解（主动对话、方案比较、进步检测）
        if self.left_brain and mode in ['work', 'learning']:
            collaborative_result = self.left_brain.collaborative_understand(
                user_input, 
                mode=mode
            )
            
            # 使用协同理解的结果
            proactive_response = collaborative_result.get('proactive_response')
            collaboration_level = collaborative_result.get('collaboration_level', self.current_level)
            level_name = collaborative_result.get('level_name', 
                                                  self.resonance_levels.get(collaboration_level, '思维跟随'))
            deliverable_needed = collaborative_result.get('deliverable_needed', False)
            progress_indicators = collaborative_result.get('progress_indicators', [])
            carbon_analysis = collaborative_result.get('carbon_analysis')
            better_proposal = collaborative_result.get('better_proposal')
            silicon_proposal = collaborative_result.get('silicon_proposal')
            
            print(f"[共振模式] 协同层级: {collaboration_level} ({level_name})")
            
            # 如果有主动响应，使用它
            if proactive_response:
                response = proactive_response
                thinking_progress = self._get_thinking_progress_by_level(collaboration_level)
                
                # 更新共振等级
                self.current_level = collaboration_level
                
                return {
                    'mode': 'resonance',
                    'response': response,
                    'current_level': collaboration_level,
                    'level_name': level_name,
                    'collaborative_result': collaborative_result,
                    'resonance_evaluation': self._evaluate_resonance(user_input, response),
                    'execution_time': round(time.time() - start_time, 3),
                    'context_size': len(resonance_context),
                    'thinking_progress': thinking_progress,
                    'semantic_label': semantic_info.get('semantic_label', '深度思考'),
                    'proactive': True,
                    'deliverable_needed': deliverable_needed,
                    'progress_indicators': progress_indicators,
                    'carbon_analysis': carbon_analysis,
                    'better_proposal': better_proposal,
                    'silicon_proposal': silicon_proposal
                }
        
        # 6. 根据共振等级处理（原有逻辑）
        thinking_progress = []
        if self.current_level == 1:
            response = self._process_level_1(user_input, semantic_info)
        elif self.current_level == 2:
            response = self._process_level_2(user_input, semantic_info)
        elif self.current_level == 3:
            response = self._process_level_3(user_input, semantic_info, resonance_context)
            thinking_progress = ["分析问题", "探索可能性", "形成思路"]
        elif self.current_level == 4:
            response = self._process_level_4(user_input, semantic_info, resonance_context)
            thinking_progress = ["深度分析", "创新思考", "思维融合", "生成洞察"]
        
        # 7. 评估共振
        resonance_eval = self._evaluate_resonance(user_input, response)
        
        # 8. 更新共振等级
        self._update_resonance_level(resonance_eval)
        
        # 9. 更新共振统计
        self.resonance_count += 1
        
        # 10. 计算执行时间
        execution_time = round(time.time() - start_time, 3)
        
        return {
            'mode': 'resonance',
            'response': response,
            'current_level': self.current_level,
            'level_name': self.resonance_levels[self.current_level],
            'resonance_evaluation': resonance_eval,
            'execution_time': execution_time,
            'context_size': len(resonance_context),
            'thinking_progress': thinking_progress,
            'semantic_label': semantic_info.get('semantic_label', '深度思考'),
            'proactive': False
        }
    
    def _get_thinking_progress_by_level(self, level: int) -> List[str]:
        """根据协同层级获取思维进度"""
        progress_map = {
            1: ["观察中", "理解中"],
            2: ["倾听中", "思考中", "准备回应"],
            3: ["分析中", "协作中", "推理中"],
            4: ["深度思考", "方案生成", "融合思考", "洞察形成"]
        }
        return progress_map.get(level, ["思考中"])
    
    def _get_resonance_context(self, context_frames: List[Dict]) -> List[Dict]:
        """获取共振上下文"""
        contexts = []
        
        # 从共享上下文帧获取共振相关历史
        for frame in reversed(context_frames[-10:]):
            # ContextFrame是dataclass，直接访问属性
            frame_mode = getattr(frame, 'mode', '')
            frame_semantic_label = getattr(frame, 'semantic_label', '')
            frame_user_input = getattr(frame, 'user_input', '')
            frame_timestamp = getattr(frame, 'timestamp', 0)
            
            if 'resonance' in frame_mode or \
               any(kw in frame_semantic_label for kw in ['深度', '思考', '推理']):
                contexts.append({
                    'content': frame_user_input,
                    'mode': frame_mode,
                    'semantic_label': frame_semantic_label,
                    'timestamp': frame_timestamp
                })
        
        return contexts[:5]
    
    def _process_level_1(self, user_input: str, semantic_info: Dict[str, Any]) -> str:
        """L1: 思维跟随 - 被动理解和记录"""
        responses = [
            "[聆听中] 我在仔细理解你的思路...",
            "[要点记录] 让我确认一下关键点...",
            "[理解中] 我在跟随着你的思考...",
            "嗯，我明白了你的意思...",
            "好的，我在认真听..."
        ]
        
        base_response = random.choice(responses)
        
        # 提取关键要点
        key_points = self._extract_key_points(user_input)
        if key_points:
            base_response += f"\n\n我记录了以下要点：\n{key_points}"
        
        return base_response
    
    def _process_level_2(self, user_input: str, semantic_info: Dict[str, Any]) -> str:
        """L2: 思维对话 - 主动提问和补充"""
        responses = [
            "[提问] 我想确认一下...",
            "[补充] 我还有一个想法...",
            "[追问] 关于这个点，我想了解更多...",
            "[澄清] 你是说...吗？"
        ]
        
        base_response = random.choice(responses)
        
        # 生成追问/补充
        follow_up = self._generate_follow_up(user_input)
        if follow_up:
            base_response += f"\n\n{follow_up}"
        
        return base_response
    
    def _process_level_3(self, user_input: str, semantic_info: Dict[str, Any],
                         resonance_context: List[Dict]) -> str:
        """L3: 思维协作 - 交替推理和协同思考"""
        responses = [
            "[推理1] 从这个角度看，...",
            "[思路A] 我们可以这样思考...",
            "[协作] 我想到一个角度...",
            "[共同思考] 让我们一起来分析..."
        ]
        
        base_response = random.choice(responses)
        
        # 进行推理（使用右脑）
        reasoning = self._generate_reasoning(user_input)
        if reasoning:
            base_response += f"\n\n{reasoning}"
        
        return base_response
    
    def _process_level_4(self, user_input: str, semantic_info: Dict[str, Any],
                         resonance_context: List[Dict]) -> str:
        """L4: 思维融合 - 无缝衔接和同频共振"""
        responses = [
            "然后我们可以...",
            "而这意味着...",
            "进一步来说...",
            "顺着这个思路..."
        ]
        
        base_response = random.choice(responses)
        
        # 深度思维融合（使用右脑深度推理）
        deep_thinking = self._generate_deep_thinking(user_input)
        if deep_thinking:
            base_response += f"\n\n{deep_thinking}"
        
        return base_response
    
    def _extract_key_points(self, user_input: str) -> str:
        """提取关键要点"""
        sentences = user_input.split('。')[:3]
        points = []
        for i, s in enumerate(sentences, 1):
            if s.strip():
                points.append(f"{i}. {s.strip()}")
        return '\n'.join(points)
    
    def _generate_follow_up(self, user_input: str) -> Optional[str]:
        """生成追问"""
        keywords = ['为什么', '怎么', '如何', '什么']
        for kw in keywords:
            if kw not in user_input:
                if '问题' in user_input:
                    return f"我想确认一下这个问题的具体场景？"
                elif '方案' in user_input:
                    return f"你希望这个方案达到什么目标？"
                else:
                    return f"你能具体说说这个点吗？"
        return None
    
    def _generate_reasoning(self, user_input: str) -> Optional[str]:
        """生成推理"""
        if self.right_brain:
            try:
                result = self.right_brain.deep_reason(
                    user_input,
                    task_type='reasoning',
                    context='协同推理'
                )
                return result.get('response', '')
            except Exception as e:
                print(f"[共振模式] 右脑推理出错: {e}")
        
        return f"""让我们分析一下：

1. 首先，理解核心问题
2. 然后，考虑相关因素
3. 接着，探索可能路径
4. 最后，形成初步结论

你觉得这个思路对吗？"""
    
    def _generate_deep_thinking(self, user_input: str) -> Optional[str]:
        """生成深度思维"""
        if self.right_brain:
            try:
                result = self.right_brain.deep_reason(
                    user_input,
                    task_type='deep_thinking',
                    context='深度思维融合'
                )
                return result.get('response', '')
            except Exception as e:
                print(f"[共振模式] 右脑深度思维出错: {e}")
        
        return f"""## 深度思维

基于刚才的讨论，我们可以进一步思考：

1. **本质洞察**：这问题的核心是什么？
2. **价值判断**：这个方向的意义在哪里？
3. **创新可能**：有没有突破常规的可能？
4. **行动计划**：我们下一步可以做什么？

让我们一起探索！"""
    
    def _evaluate_resonance(self, user_input: str, system_response: str) -> Dict[str, Any]:
        """评估共振"""
        if self.resonance_evaluator:
            try:
                return self.resonance_evaluator.evaluate_resonance(
                    user_input,
                    system_response
                )
            except Exception as e:
                print(f"[共振模式] 评估失败: {e}")
        
        # 默认评估
        return {
            'semantic_score': 0.7,
            'emotional_score': 0.6,
            'value_score': 0.8,
            'overall_score': 0.7,
            'resonance_level': 'good'
        }
    
    def _update_resonance_level(self, resonance_eval: Dict[str, Any]):
        """更新共振等级"""
        score = resonance_eval.get('overall_score', 0.5)
        
        if score >= 0.85 and self.current_level < 4:
            print(f"[共振模式] 共振提升！从 L{self.current_level} 升级到 L{self.current_level + 1}")
            self.current_level = min(4, self.current_level + 1)
        elif score < 0.4 and self.current_level > 1:
            print(f"[共振模式] 共振下降。从 L{self.current_level} 降到 L{self.current_level - 1}")
            self.current_level = max(1, self.current_level - 1)
    
    def set_level(self, level: int):
        """设置共振等级"""
        self.current_level = max(1, min(4, level))
        print(f"[共振模式] 设置等级为 L{self.current_level} - {self.resonance_levels[self.current_level]}")
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        return {
            'current_level': self.current_level,
            'level_name': self.resonance_levels[self.current_level],
            'total_conversations': self.resonance_count,
            'mode': 'resonance',
            'description': '同频共振模式'
        }