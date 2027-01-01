from typing import Dict, List, Any, Optional
from dataclasses import dataclass
import uuid
import time

@dataclass
class ThoughtNode:
    """思维节点"""
    id: str
    content: str
    type: str  # 'input', 'thought', 'action', 'result'
    timestamp: float
    confidence: float = 1.0
    next_node_id: Optional[str] = None

class ThoughtChainManager:
    """思维链管理器 - 超上下文思维链"""
    
    def __init__(self, max_length: int = 20):
        self.max_length = max_length
        self.chains: Dict[str, List[ThoughtNode]] = {}
        self.current_chain_id: Optional[str] = None
    
    def create_chain(self, initial_input: str) -> str:
        """创建新的思维链"""
        chain_id = str(uuid.uuid4())
        self.chains[chain_id] = []
        self.current_chain_id = chain_id
        
        initial_node = ThoughtNode(
            id=str(uuid.uuid4()),
            content=initial_input,
            type='input',
            timestamp=time.time(),
            confidence=1.0
        )
        self.chains[chain_id].append(initial_node)
        
        return chain_id
    
    def build_chain(self, context: Dict[str, Any], max_length: int = 10) -> List[ThoughtNode]:
        """构建超越单轮对话的思维链"""
        if not self.current_chain_id:
            self.create_chain(context.get('input', ''))
        
        chain = self.chains[self.current_chain_id]
        steps = []
        
        if context.get('intent') == 'question':
            steps = [
                ('分析问题', self._analyze_question),
                ('检索知识', self._retrieve_knowledge),
                ('构建答案', self._construct_answer),
                ('验证答案', self._validate_answer)
            ]
        elif context.get('intent') == 'creation':
            steps = [
                ('理解需求', self._understand_requirement),
                ('构思框架', self._outline_structure),
                ('填充内容', self._fill_content),
                ('润色优化', self._polish_content)
            ]
        else:
            steps = [
                ('理解输入', self._understand_input),
                ('生成回应', self._generate_response)
            ]
        
        for step_name, step_func in steps[:max_length]:
            thought = step_func(context)
            node = ThoughtNode(
                id=str(uuid.uuid4()),
                content=thought,
                type='thought',
                timestamp=time.time(),
                confidence=0.8 + random.random() * 0.2
            )
            
            if chain:
                chain[-1].next_node_id = node.id
            
            chain.append(node)
            
            if len(chain) > self.max_length:
                chain.pop(0)
            
            yield node
        
        return chain
    
    def _analyze_question(self, context: Dict) -> str:
        return f"分析问题: {context.get('input', '')}"
    
    def _retrieve_knowledge(self, context: Dict) -> str:
        return f"检索知识库中关于 '{context.get('topic', '')}' 的信息..."
    
    def _construct_answer(self, context: Dict) -> str:
        return "构建答案，整合信息..."
    
    def _validate_answer(self, context: Dict) -> str:
        return "验证答案准确性..."
    
    def _understand_requirement(self, context: Dict) -> str:
        return f"理解创作需求: {context.get('input', '')}"
    
    def _outline_structure(self, context: Dict) -> str:
        return "构思内容框架..."
    
    def _fill_content(self, context: Dict) -> str:
        return "填充具体内容..."
    
    def _polish_content(self, context: Dict) -> str:
        return "润色优化表达..."
    
    def _understand_input(self, context: Dict) -> str:
        return f"理解输入: {context.get('input', '')}"
    
    def _generate_response(self, context: Dict) -> str:
        return "生成适当的回应..."
    
    def extend_chain(self, existing_chain: List[ThoughtNode], new_input: str) -> List[ThoughtNode]:
        """扩展现有思维链"""
        new_node = ThoughtNode(
            id=str(uuid.uuid4()),
            content=new_input,
            type='input',
            timestamp=time.time(),
            confidence=1.0
        )
        
        if existing_chain:
            existing_chain[-1].next_node_id = new_node.id
        
        existing_chain.append(new_node)
        
        if len(existing_chain) > self.max_length:
            existing_chain.pop(0)
        
        return existing_chain
    
    def retrieve_context(self, topic: str) -> Dict[str, Any]:
        """检索相关思维上下文"""
        relevant_chains = []
        
        for chain_id, chain in self.chains.items():
            for node in chain:
                if topic.lower() in node.content.lower():
                    relevant_chains.append({
                        'chain_id': chain_id,
                        'node_id': node.id,
                        'content': node.content,
                        'timestamp': node.timestamp
                    })
        
        return {
            'topic': topic,
            'relevant_chains': relevant_chains,
            'count': len(relevant_chains)
        }
    
    def get_current_chain(self) -> Optional[List[ThoughtNode]]:
        """获取当前思维链"""
        if self.current_chain_id:
            return self.chains.get(self.current_chain_id)
        return None
    
    def clear_chain(self, chain_id: Optional[str] = None):
        """清除指定思维链"""
        if chain_id:
            if chain_id in self.chains:
                del self.chains[chain_id]
                if self.current_chain_id == chain_id:
                    self.current_chain_id = None
        else:
            self.chains = {}
            self.current_chain_id = None

import random