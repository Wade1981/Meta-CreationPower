# 硅基伙伴核心模块
# 基于碳硅协同理念
from enum import Enum
from typing import List, Dict, Any, Optional

class CollaborationLevel(Enum):
    """碳硅协同层级"""
    L1_THOUGHT_OBSERVING = "L1"      # 思维跟随
    L2_THOUGHT_DIALOGUE = "L2"      # 思维对话
    L3_THOUGHT_COLLABORATION = "L3"  # 思维协作
    L4_THOUGHT_FUSION = "L4"         # 思维融合


class ThoughtStep:
    """思考步骤"""
    def __init__(self, step_id: int, description: str, status: str = "pending"):
        self.step_id = step_id
        self.description = description
        self.status = status
        self.output = ""
        self.timestamp = None


class ThinkingProcess:
    """思考过程"""
    def __init__(self):
        self.steps: List[ThoughtStep] = []
        self.current_step = 0
        self.is_complete = False
        self.start_time = None
        self.end_time = None

    def add_step(self, description: str):
        step = ThoughtStep(len(self.steps) + 1, description)
        self.steps.append(step)
        return step

    def get_current_step(self) -> Optional[ThoughtStep]:
        if self.current_step < len(self.steps):
            return self.steps[self.current_step]
        return None

    def advance(self):
        self.current_step += 1
        if self.current_step >= len(self.steps):
            self.is_complete = True
