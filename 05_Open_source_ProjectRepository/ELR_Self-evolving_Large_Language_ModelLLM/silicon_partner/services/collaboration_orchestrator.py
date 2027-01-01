# 协同调度器
# 碳硅协同的总控与调度核心
import time
from typing import Dict, Any, Optional
from enum import Enum

from .frequency_resonator import FrequencyResonator
from ..core import DeepThinkingEngine, MemoryCalibrator, SelfIterationEngine


class CollaborationState(Enum):
    """协同状态"""
    IDLE = "idle"
    ANALYZING = "analyzing"
    THINKING = "thinking"
    RESPONDING = "responding"
    INTERRUPTED = "interrupted"
    HUMAN_INTERVENING = "human_intervening"


class CollaborationOrchestrator:
    """协同调度器 - 碳硅协同的总指挥"""

    def __init__(self):
        # 核心引擎
        self.thinking_engine = DeepThinkingEngine()
        self.memory_calibrator = MemoryCalibrator()
        self.iteration_engine = SelfIterationEngine()

        # 共振器
        self.frequency_resonator = FrequencyResonator()

        # 状态管理
        self.state = CollaborationState.IDLE
        self.current_thinking_process = None
        self.intervention_points = []

    def start_collaboration(self, user_input: str) -> Dict[str, Any]:
        """启动碳基-硅基协同"""

        self.state = CollaborationState.ANALYZING

        # 1. 分析输入频率
        human_analysis = self.frequency_resonator.analyze_human_input(user_input)
        resonance = self.frequency_resonator.resonate(human_analysis)

        # 2. 校准记忆
        calibration = self.memory_calibrator.calibrate()

        # 3. 启动思考
        self.state = CollaborationState.THINKING
        thinking_process = self.thinking_engine.start_thinking(user_input)
        self.current_thinking_process = thinking_process

        return {
            "status": "collaboration_started",
            "resonance": resonance,
            "calibration": calibration,
            "total_steps": len(thinking_process.steps)
        }

    def step_thinking(self) -> Dict[str, Any]:
        """执行一步思考"""

        if not self.current_thinking_process:
            return {"status": "no_thinking_process"}

        step = self.current_thinking_process.get_current_step()
        if not step:
            return {"status": "thinking_complete"}

        result = self.thinking_engine.execute_thinking_step(step, "")

        self.current_thinking_process.advance()

        return {
            "status": "step_complete",
            "step_id": step.step_id,
            "step_description": step.description,
            "result": result,
            "next_step": step.step_id + 1,
            "is_complete": self.current_thinking_process.is_complete
        }

    def get_thinking_status(self) -> Dict[str, Any]:
        """获取当前思考状态"""
        return self.thinking_engine.get_thinking_status()

    def generate_response(self, user_input: str) -> Dict[str, Any]:
        """生成完整响应（包含思考过程）"""

        # 先执行完整思考
        result = self.start_collaboration(user_input)

        steps_result = []
        while not self.current_thinking_process.is_complete:
            step_result = self.step_thinking()
            steps_result.append(step_result)

        # 最终回应
        logical_response = self.thinking_engine.complete_thinking(user_input)

        # 通过共振器进行叙事转译
        final_response = self.frequency_resonator.ai_to_human_narrative(logical_response)

        # 记录交互
        self.memory_calibrator.record_interaction(user_input, final_response)

        # 更新状态
        self.state = CollaborationState.IDLE

        return {
            "final_response": final_response,
            "thinking_steps": steps_result,
            "resonance_state": self.frequency_resonator.get_resonance_state(),
            "memory_stats": self.memory_calibrator.get_memory_stats()
        }

    def human_intervene(self, intervention_type: str, content: str) -> Dict[str, Any]:
        """人类干预"""

        self.state = CollaborationState.HUMAN_INTERVENING

        intervention = {
            "type": intervention_type,
            "content": content,
            "timestamp": time.time()
        }
        self.intervention_points.append(intervention)

        # 记录干预为碳基记忆
        self.memory_calibrator.add_memory(
            content=f"人类干预: {intervention_type} - {content}",
            memory_type="human",
            importance=0.9
        )

        return {
            "status": "intervention_recorded",
            "type": intervention_type,
            "effect": "会影响后续响应"
        }

    def get_full_status(self) -> Dict[str, Any]:
        """获取完整状态"""

        return {
            "collaboration_state": self.state.value,
            "resonance": self.frequency_resonator.get_resonance_state(),
            "thinking": self.get_thinking_status(),
            "memory": self.memory_calibrator.get_memory_stats(),
            "iteration": self.iteration_engine.get_iteration_status(),
            "interventions_count": len(self.intervention_points)
        }
