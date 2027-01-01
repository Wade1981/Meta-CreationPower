"""P3 COG-ELR：逻辑验证、元认知提炼与碳硅互检（只读审计，不自动裁决对错）。"""

from .verifier import (
    CarbonStep, LogicAuditReport, verify_chain, extract_carbon_steps,
    analyze_stance, compute_acceptance,
)

__all__ = [
    "CarbonStep", "LogicAuditReport", "verify_chain", "extract_carbon_steps",
    "analyze_stance", "compute_acceptance",
]
