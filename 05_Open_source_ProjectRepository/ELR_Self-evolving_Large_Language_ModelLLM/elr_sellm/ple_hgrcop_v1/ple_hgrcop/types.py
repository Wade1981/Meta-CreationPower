from dataclasses import dataclass, field
from typing import Optional
from enum import Enum

class IssueType(str, Enum):
    FACT_ERROR = "fact_error"
    LOGIC_JUMP = "logic_jump"
    OVER_CONFIDENCE = "over_confidence"
    MISSING_PREMISE = "missing_premise"
    REDUNDANT_STEP = "redundant_step"
    DIRECTION_WRONG = "direction_wrong"

class Severity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"

@dataclass
class GuidanceSignal:
    target_node: str
    issue_type: IssueType
    description: str
    suggestion: str
    severity: Severity
    confidence: float = 1.0

@dataclass
class ReasoningNode:
    node_id: str
    content: str
    premises: list[str] = field(default_factory=list)
    confidence: float = 1.0
    node_type: str = "inference"  # fact / inference / conclusion

@dataclass
class ReasoningChain:
    nodes: dict[str, ReasoningNode]
    edges: list[tuple[str, str]]
    conclusion_id: str = ""
