"""P5 CAS 认知锚点：C0 身份锚点（只写一次/防克隆/不可篡改/审计）+ 观测模式。"""

from .identity_manager import (
    CloneViolation, IdentityAlreadyExists, IdentityAnchor, IdentityError,
    IdentityManager, IdentityMissing, IdentityTamperError, ImmutableViolation,
    check_identity_summary, identity_summary,
)
from .observation import ObservationMode

__all__ = [
    "IdentityAnchor", "IdentityManager", "IdentityError", "IdentityMissing",
    "IdentityAlreadyExists", "ImmutableViolation", "CloneViolation",
    "IdentityTamperError", "identity_summary", "check_identity_summary",
    "ObservationMode",
]
