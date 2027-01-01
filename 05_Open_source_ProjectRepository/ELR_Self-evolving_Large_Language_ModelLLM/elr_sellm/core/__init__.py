from .frequency_resonator import FrequencyResonator
from .thought_chain_manager import ThoughtChainManager
from .memory_chain_system import MemoryChainSystem
from .async_dialog_engine import AsyncDialogEngine
from .memory_calibrator import MemoryCalibrator
from .self_iteration_engine import SelfIterationEngine
from .intent_parser import IntentParser
from .ability_dispatcher import AbilityDispatcher, BaseAbilityModel, KnowledgeModel, CreationModel, CalculationModel, ConversationModel
from .distributed_memory import KeyPointExtractor, ContextMemory, CoreSpindleMemory, DistributedMemorySystem, SQLiteMemoryStorage
from .learning_studio import LearningStudio, LearningTask
from .neural_thinking import NeuralIntentParser, NeuralReasoningEngine, NeuralTaskDecomposer, NeuralAbilityLayer, NeuralThinkingSystem, ReasoningStep
from .dual_mode_engine import DualModeEngine, ReasoningMode, IntentResult, ReasoningResult, TaskDecomposition
from .unified_engine import UnifiedEngine, UnifiedIntent, UnifiedReasoning, UnifiedResponse
from .human_thinking import HumanThinkingEngine, create_human_thinking_engine, ThinkingMode, ThinkingSignal, SignalType, HUMAN_THINKING_AVAILABLE
from .async_dialog_engine_v2 import AsyncDialogEngineV2, create_async_dialog_engine, ResponseType, ThinkingProgress
from .token_system import create_enhanced_token_system, TOKEN_SYSTEM_AVAILABLE
from .carbon_silicon_fusion import (
    CarbonSiliconFusionEngine,
    create_carbon_silicon_fusion_engine,
    FusionResult,
    FusionMode,
    LeftBrainLayer,
    RightBrainLayer,
    IntegrationLayer
)
from .advanced_dialogue_processor import AdvancedDialogueProcessor, get_global_dialogue_processor
from .dialogue_chain_manager import DialogueChainManager, get_global_chain_manager
from .training_sample_manager import TrainingSampleManager, get_global_training_manager
from .async_dialog_processor import AsyncDialogProcessor, get_global_async_processor

__all__ = [
    'FrequencyResonator',
    'ThoughtChainManager',
    'MemoryChainSystem',
    'AsyncDialogEngine',
    'MemoryCalibrator',
    'SelfIterationEngine',
    'IntentParser',
    'AbilityDispatcher',
    'BaseAbilityModel',
    'KnowledgeModel',
    'CreationModel',
    'CalculationModel',
    'ConversationModel',
    'KeyPointExtractor',
    'ContextMemory',
    'CoreSpindleMemory',
    'DistributedMemorySystem',
    'SQLiteMemoryStorage',
    'LearningStudio',
    'LearningTask',
    'NeuralIntentParser',
    'NeuralReasoningEngine',
    'NeuralTaskDecomposer',
    'NeuralAbilityLayer',
    'NeuralThinkingSystem',
    'ReasoningStep',
    'DualModeEngine',
    'ReasoningMode',
    'IntentResult',
    'ReasoningResult',
    'TaskDecomposition',
    'UnifiedEngine',
    'UnifiedIntent',
    'UnifiedReasoning',
    'UnifiedResponse',
    'HumanThinkingEngine',
    'create_human_thinking_engine',
    'ThinkingMode',
    'ThinkingSignal',
    'SignalType',
    'HUMAN_THINKING_AVAILABLE',
    'AsyncDialogEngineV2',
    'create_async_dialog_engine',
    'ResponseType',
    'ThinkingProgress',
    'create_enhanced_token_system',
    'TOKEN_SYSTEM_AVAILABLE',
    'CarbonSiliconFusionEngine',
    'create_carbon_silicon_fusion_engine',
    'FusionResult',
    'FusionMode',
    'LeftBrainLayer',
    'RightBrainLayer',
    'IntegrationLayer',
    'AdvancedDialogueProcessor',
    'get_global_dialogue_processor',
    'DialogueChainManager',
    'get_global_chain_manager',
    'TrainingSampleManager',
    'get_global_training_manager',
    'AsyncDialogProcessor',
    'get_global_async_processor'
]

# ---- 神经元涌现基座（ELR-SELLM Edge 基础模块）----
from .emergence import (
    NeuronEmergenceKernel, EmergenceHub, LearningScene,
    DialogueCollisionScene, ReflectionScene, CrossDomainScene, SceneResult,
)

__all__ = __all__ + [
    'NeuronEmergenceKernel', 'EmergenceHub',
    'LearningScene', 'DialogueCollisionScene', 'ReflectionScene',
    'CrossDomainScene', 'SceneResult',
]