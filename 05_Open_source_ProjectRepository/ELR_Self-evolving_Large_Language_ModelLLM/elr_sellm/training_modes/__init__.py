"""ELR-SELLM 训练模式平台 S0 最小骨架。

三模式并列可插拔：A 强 CPU 单机对话同频；B GPU/多机专家→学生内部蒸馏；
C 第三方可调整模型自监督蒸馏（默认关闭）。各碳硅协同开发单元组通过
training_profile 自选模式；未就绪时结构化阻断，不静默降级。
"""

from .base import (
    DataBundle, EvalReport, ModeCapabilities, ModeError, ModeNotFound,
    ModeNotReady, ModeReadiness, ModeSelectionError, SeedCandidate,
    SeedContractError, TrainingMode,
)
from .registry import ModeRegistry, create_default_registry
from .seed_contract import (
    MODE_TO_SEED_TYPE, SEED_SCHEMA_VERSION, SEED_TYPES, SeedManifest,
    SeedPackage, build_seed_package, load_seed_package,
)
from .selector import (
    ModeSelection, load_profile, probe_environment, select_mode,
    validate_profile,
)

__all__ = [
    "DataBundle", "EvalReport", "ModeCapabilities", "ModeError", "ModeNotFound",
    "ModeNotReady", "ModeReadiness", "ModeSelectionError", "SeedCandidate",
    "SeedContractError", "TrainingMode", "ModeRegistry", "create_default_registry",
    "MODE_TO_SEED_TYPE", "SEED_SCHEMA_VERSION", "SEED_TYPES", "SeedManifest",
    "SeedPackage", "build_seed_package", "load_seed_package", "ModeSelection",
    "load_profile", "probe_environment", "select_mode", "validate_profile",
]
