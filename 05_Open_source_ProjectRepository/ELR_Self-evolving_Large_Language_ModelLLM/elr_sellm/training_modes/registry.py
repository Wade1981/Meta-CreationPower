"""S0 模式注册表：三模式并列注册，按单元组 profile 选择。"""

from __future__ import annotations

from typing import Dict, List

from .base import ModeError, ModeNotFound, TrainingMode
from .mode_a_cpu_dialogue import ModeAAdapter
from .mode_b_distributed_kd import ModeBAdapter
from .mode_c_external_distill import ModeCAdapter


class ModeRegistry:
    def __init__(self):
        self._modes: Dict[str, TrainingMode] = {}

    def register(self, mode: TrainingMode) -> None:
        mode_id = getattr(mode, "mode_id", None)
        if not isinstance(mode_id, str) or not mode_id.strip():
            raise ModeError("模式缺少合法 mode_id")
        for attr in ("seed_type", "capabilities", "check_ready",
                     "prepare_data", "train", "evaluate", "publish"):
            if not hasattr(mode, attr):
                raise ModeError(f"模式 {mode_id} 缺少接口成员: {attr}")
        if mode_id in self._modes:
            raise ModeError(f"模式重复注册: {mode_id}")
        if not isinstance(mode, TrainingMode):
            raise ModeError(f"模式 {mode_id} 未满足 TrainingMode 协议")
        self._modes[mode_id] = mode

    def get(self, mode_id: str) -> TrainingMode:
        if mode_id not in self._modes:
            raise ModeNotFound(f"未注册的模式: {mode_id}")
        return self._modes[mode_id]

    def mode_ids(self) -> List[str]:
        return sorted(self._modes)

    def list_modes(self) -> List[dict]:
        return [self._modes[mid].capabilities().to_dict() for mid in self.mode_ids()]


def create_default_registry() -> ModeRegistry:
    reg = ModeRegistry()
    reg.register(ModeAAdapter())
    reg.register(ModeBAdapter())
    reg.register(ModeCAdapter())
    return reg
