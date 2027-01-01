# coding: utf-8
"""
日常伙伴对话模式 - ELR-SELLM对话系统
专注于情感共鸣和自然交流
底层架构：共享左右脑 + 共享Token系统 + 共享上下文帧
"""
import time
import random
from typing import Dict, Any, List, Optional


class PartnerMode:
    """日常伙伴对话模式"""
    
    def __init__(self, memory_system, left_brain, right_brain, async_engine,
                 tokenizer=None, context_frames=None):
        """
        初始化日常伙伴对话模式
        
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
        
        # 思考信号类型
        self.thinking_signals = [
            '嗯...',
            '我想想...',
            '好的，让我考虑一下...',
            '哦，这个问题很有意思...',
            '让我理解一下你的意思...'
        ]
        
        # 情感词汇
        self.positive_words = ['开心', '高兴', '满意', '好', '喜欢', '期待', '成功', '优秀', '赞', '快乐', '幸福']
        self.negative_words = ['失望', '担心', '焦虑', '坏', '不要', '避免', '问题', '错误', '难过', '痛苦', '悲伤']
        
        # 对话统计
        self.conversation_count = 0
    
    def process(self, user_input: str, partner_id: str = 'default', emotional_mode: bool = True,
                context_info: Dict = None) -> Dict[str, Any]:
        """
        处理用户输入
        
        Args:
            user_input: 用户输入
            partner_id: 伙伴ID
            emotional_mode: 是否启用情感模式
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
            print(f"[伙伴模式] 输入已编码，Token数: {len(tokens)}")
        
        # 2. 获取伙伴画像
        partner_profile = self._get_partner_profile(partner_id)
        
        # 3. 语义理解（使用左脑）
        if not semantic_info and self.left_brain:
            semantic_info = self.left_brain.semantic_understand(user_input)
        
        # 4. 情感检测
        emotion = self._detect_emotion(user_input)
        
        # 5. 决定是否发送思考信号
        thinking_signal = self._select_thinking_signal(user_input, emotion)
        
        # 6. 获取上下文记忆（从共享上下文帧和记忆系统）
        context_memories = self._get_context_memories(user_input, shared_context_frames)
        
        # 7. 生成响应
        response = self._generate_response(user_input, partner_profile, emotion, 
                                          context_memories, semantic_info)
        
        # 8. 更新对话统计
        self.conversation_count += 1
        
        # 9. 更新记忆系统
        self._update_memory(user_input, response, partner_id)
        
        # 10. 计算执行时间
        execution_time = round(time.time() - start_time, 3)
        
        return {
            'mode': 'partner',
            'response': response,
            'quick_response': thinking_signal,
            'emotion': emotion,
            'partner_id': partner_id,
            'execution_time': execution_time,
            'context_used': len(context_memories) > 0,
            'semantic_label': semantic_info.get('semantic_label', '日常闲聊')
        }
    
    def _get_partner_profile(self, partner_id: str) -> Dict[str, Any]:
        """获取伙伴画像"""
        if self.memory_system and hasattr(self.memory_system, 'partner_profiles'):
            profile = self.memory_system.partner_profiles.get_profile(partner_id)
            if profile:
                return profile
        return {
            'partner_id': partner_id,
            'preferences': {},
            'interests': [],
            'interaction_count': 0
        }
    
    def _detect_emotion(self, text: str) -> str:
        """检测情感"""
        positive_count = sum(1 for word in self.positive_words if word in text)
        negative_count = sum(1 for word in self.negative_words if word in text)
        
        if positive_count > negative_count:
            return 'positive'
        elif negative_count > positive_count:
            return 'negative'
        else:
            return 'neutral'
    
    def _select_thinking_signal(self, user_input: str, emotion: str) -> Optional[str]:
        """选择思考信号"""
        # 简单问题不需要思考信号
        if len(user_input) < 10:
            return None
        
        # 复杂问题使用思考信号
        return random.choice(self.thinking_signals)
    
    def _get_context_memories(self, user_input: str, context_frames: List) -> List[Dict]:
        """获取上下文记忆"""
        memories = []
        
        # 从共享上下文帧获取
        for frame in reversed(context_frames[-5:]):  # 取最近5帧
            # ContextFrame是dataclass，直接访问属性
            frame_user_input = getattr(frame, 'user_input', '')
            frame_timestamp = getattr(frame, 'timestamp', 0)
            
            if any(word in frame_user_input for word in user_input[:10]):
                memories.append({
                    'content': frame_user_input,
                    'timestamp': frame_timestamp
                })
        
        # 从记忆系统获取
        if self.memory_system and hasattr(self.memory_system, 'context_memory'):
            system_memories = self.memory_system.context_memory.recall(query=user_input, limit=3)
            memories.extend(system_memories)
        
        return memories[:5]  # 最多返回5条
    
    def _generate_response(self, user_input: str, partner_profile: Dict[str, Any], 
                          emotion: str, context_memories: List[Dict],
                          semantic_info: Dict[str, Any]) -> str:
        """
        生成响应 - 基于左右脑协作的完整流程
        
        策略：
        1. 首先尝试左脑快速响应
        2. 如果左脑不够用时或需要深度思考，调用右脑
        3. 整合响应内容
        4. 确保总有有意义的响应输出
        """
        needs_deep_reason = semantic_info.get('needs_deep_reason', False)
        demand_level = semantic_info.get('demand_level', 'simple')
        
        # 1. 尝试左脑快速响应
        left_response = None
        if self.left_brain:
            try:
                left_response = self._try_left_brain_response(user_input, semantic_info)
                if left_response:
                    print(f"[伙伴模式] 左脑快速响应: {left_response[:50]}...")
            except Exception as e:
                print(f"[伙伴模式] 左脑响应失败: {e}")
        
        # 2. 如果需要深度思考或左脑响应为空，使用右脑
        if (needs_deep_reason or not left_response) and self.right_brain:
            try:
                right_response = self._get_right_brain_response(user_input, semantic_info)
                if right_response:
                    print(f"[伙伴模式] 右脑深度思考响应: {right_response[:60]}...")
                    return right_response
            except Exception as e:
                print(f"[伙伴模式] 右脑响应失败: {e}")
        
        # 3. 如果左脑有响应，返回左脑响应
        if left_response:
            return left_response
        
        # 4. 备选响应（左右脑都不可用时）
        fallback_response = self._generate_fallback_response(user_input, emotion, context_memories)
        print(f"[伙伴模式] 使用备选响应: {fallback_response[:50]}...")
        return fallback_response
    
    def _try_left_brain_response(self, user_input: str, semantic_info: Dict[str, Any]) -> Optional[str]:
        """尝试左脑快速响应"""
        # 1. 检查是否有快速响应
        quick_response = semantic_info.get('quick_response')
        if quick_response:
            return quick_response
        
        # 2. 尝试使用左脑处理用户输入
        if self.left_brain:
            try:
                result = self.left_brain.process_user_input(user_input)
                if result and result.get('status') == 'quick_response':
                    return result.get('final_response')
            except Exception as e:
                print(f"[伙伴模式] 左脑处理用户输入失败: {e}")
        
        return None
    
    def _get_right_brain_response(self, user_input: str, semantic_info: Dict[str, Any]) -> Optional[str]:
        """获取右脑深度思考响应"""
        # 构建语义任务包
        task_packet = {
            'raw_text': user_input,
            'semantic_label': semantic_info.get('semantic_label', '日常闲聊'),
            'intent_id': semantic_info.get('category', 'general'),
            'token_ids': [],
            'context_note': semantic_info.get('context_note', []),
            'need_deep_reason': True,
            'scene_context': {}
        }
        
        # 调用右脑处理
        if self.right_brain:
            result = self.right_brain.process_semantic_task(task_packet)
            if result and result.get('status') == 'success':
                return result.get('final_response')
        
        return None
    
    def _generate_fallback_response(self, user_input: str, emotion: str, 
                                     context_memories: List[Dict]) -> str:
        """生成备选响应（当左右脑都不可用时）"""
        responses = []
        
        # 情感响应
        if emotion == 'positive':
            responses.append('我能感受到你的开心！')
            responses.append('这真是件好事！')
            responses.append('很高兴听到这个消息！')
        elif emotion == 'negative':
            responses.append('我理解你的感受...')
            responses.append('让我想想怎么能帮到你...')
            responses.append('别担心，我们一起想想办法！')
        
        # 基于输入特征的智能备选响应
        if '如何' in user_input or '怎样' in user_input:
            responses.append('这是个很好的问题！让我想想...')
        elif '什么' in user_input:
            responses.append('让我来理解一下这个概念...')
        elif '为什么' in user_input:
            responses.append('这是个很有深度的问题...')
        elif '分析' in user_input or '思考' in user_input:
            responses.append('好的，让我认真思考一下这个话题...')
        elif '《' in user_input or '》' in user_input:
            responses.append('关于这个作品/话题，我有一些想法...')
        
        # 基础响应
        if not responses:
            responses.append('我明白了！')
            responses.append('好的，我来帮你想想...')
            responses.append('有意思！')
        
        # 上下文关联
        if context_memories:
            responses.append('我记得我们之前讨论过类似的话题...')
        
        # 选择响应
        import random
        response = random.choice(responses)
        
        # 生成完整响应
        if len(user_input) > 30:
            response += ' 这个话题很有意思，让我再想想还有什么可以补充的！'
        else:
            response += ' 有什么需要我帮你的吗？'
        
        return response
    
    def _update_memory(self, user_input: str, response: str, partner_id: str):
        """更新记忆系统"""
        if self.memory_system:
            # 组合用户输入和响应作为对话内容
            conversation_content = f"用户: {user_input}\n助手: {response}"
            self.memory_system.add_conversation(
                content=conversation_content,
                partner_id=partner_id,
                is_important=False
            )
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        return {
            'total_conversations': self.conversation_count,
            'mode': 'partner',
            'description': '日常伙伴对话模式'
        }