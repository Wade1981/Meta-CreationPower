"""S0 多模式语言种子训练平台：统一接口与数据契约（设计对齐方案 v1.1 §五）。

范围：仅定义接口/注册/选择/就绪阻断/统一种子契约；具体训练实现留给 S1–S3 适配器。
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable


class ModeError(Exception):
    """训练模式平台错误基类。"""


class ModeNotFound(ModeError):
    """模式未注册。"""


class ModeSelectionError(ModeError):
    """profile/模式选择非法。"""


class ModeNotReady(ModeError):
    """所选模式前置条件未满足（禁止静默降级）。"""

    def __init__(self, mode_id: str, missing: List[str]):
        self.mode_id = mode_id
        self.missing = list(missing)
        super().__init__(f"模式 {mode_id} 未就绪，缺少前置: {missing}")


class SeedContractError(ModeError):
    """统一种子契约校验失败。"""


@dataclass(frozen=True)
class ModeCapabilities:
    mode_id: str                      # "A" / "B" / "C"
    mode_name: str
    seed_type: str                    # self_trained / internal_distilled / external_assisted
    description: str
    hardware_requirements: List[str] = field(default_factory=list)
    distributed_required: bool = False
    external_required: bool = False
    online_training_allowed: bool = False   # S0：三模式均禁止在线热训

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ModeReadiness:
    mode_id: str
    ready: bool
    missing_requirements: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    checked_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class DataBundle:
    samples: List[dict] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    train_text: str = ""
    val_text: str = ""
    train_weights: List[float] = field(default_factory=list)


@dataclass
class SeedCandidate:
    mode_id: str
    seed_type: str
    weights_path: str
    vocab_path: str
    config: Dict[str, Any]
    training_meta: Dict[str, Any] = field(default_factory=dict)
    unit_group_id: str = ""
    profile_hash: Optional[str] = None
    fallback_from: Optional[str] = None
    external_teacher: Optional[Dict[str, Any]] = None
    approvals: Dict[str, Any] = field(default_factory=dict)
    seed_version: str = ""


@dataclass
class EvalReport:
    suite: str
    passed: bool
    metrics: Dict[str, Any] = field(default_factory=dict)
    notes: str = ""
    evaluated_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return asdict(self)


@runtime_checkable
class TrainingMode(Protocol):
    mode_id: str
    seed_type: str

    def capabilities(self) -> ModeCapabilities:
        ...

    def check_ready(self, profile: dict, env: Optional[dict] = None) -> ModeReadiness:
        ...

    def prepare_data(self, context: dict) -> DataBundle:
        ...

    def train(self, context: dict) -> SeedCandidate:
        ...

    def evaluate(self, candidate: SeedCandidate, suite: str) -> EvalReport:
        ...

    def publish(self, candidate: SeedCandidate, report: EvalReport, package_dir: str):
        ...
