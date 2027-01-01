__version__ = "1.4.0"
__author__ = "许国原（人类工程X54先生）"
__implementer__ = "清源（硅基代码工程师）"
__description__ = "基于碳硅协同理念的下一代智能系统"

from .core import (
    FrequencyResonator,
    ThoughtChainManager,
    MemoryChainSystem,
    AsyncDialogEngine,
    MemoryCalibrator,
    SelfIterationEngine,
    IntentParser,
    AbilityDispatcher,
    DualModeEngine,
    ReasoningMode
)

from .services import (
    CollaborationOrchestrator,
    FrequencyResonatorService,
    VisualizationService
)

from .infra import (
    MemoryStore,
    KnowledgeGraph,
    FeedbackLibrary
)

__all__ = [
    'FrequencyResonator',
    'ThoughtChainManager',
    'MemoryChainSystem',
    'AsyncDialogEngine',
    'MemoryCalibrator',
    'SelfIterationEngine',
    'IntentParser',
    'AbilityDispatcher',
    'DualModeEngine',
    'ReasoningMode',
    'CollaborationOrchestrator',
    'FrequencyResonatorService',
    'VisualizationService',
    'MemoryStore',
    'KnowledgeGraph',
    'FeedbackLibrary'
]