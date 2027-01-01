"""P1 认知闭环：右脑输出 → 结构化推理链 → PLE/HGRCOP 局部修正。"""

from .chain_adapter import ChainBuildInfo, build_reasoning_chain
from .feedback_loop import FeedbackLoopResult, run_feedback_loop

__all__ = ["ChainBuildInfo", "build_reasoning_chain", "FeedbackLoopResult", "run_feedback_loop"]
