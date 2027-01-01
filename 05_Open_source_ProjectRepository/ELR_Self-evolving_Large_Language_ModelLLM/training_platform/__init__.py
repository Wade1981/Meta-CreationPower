"""
ELR-SELLM 碳硅协同训练数据集平台
打造专属的、动态生长的共生记忆库

核心功能：
- 原始数据层：记录碳硅协同过程中的所有交互
- 预处理层：数据清洗、智能标注、质量评估
- 训练数据集层：生成预训练、指令微调、偏好数据集
- 递归对抗引擎：争议区，建设性冲突对话
- 主动学习引擎：识别高不确定性问题，优先询问碳基
- 碳硅友好公约：数据确权、伦理熔断机制
"""

__version__ = "1.0.0"
__author__ = "启蒙灯塔起源团"

# 核心引擎
from .engine import CarbonSiliconTrainingEngine, create_training_engine

# 数据库
from .database import (
    CarbonSiliconTrainingDatabase,
    RawConversation,
    ProcessedData,
    TrainingSample,
    DebateSession,
    UncertaintySample,
    FeedbackType,
    TrainingDatasetType,
    PrivacyLevel
)

# 预处理
from .preprocessor import DataPreprocessor, DataCleaner, SmartTagger

# 数据集生成
from .dataset_generator import DatasetGenerator, DatasetExporter, ActiveLearningEngine

# 治理
from .governance import DataGovernor, CarbonSiliconFriendlyPact, RiskLevel

__all__ = [
    # 引擎
    "CarbonSiliconTrainingEngine",
    "create_training_engine",
    
    # 数据库
    "CarbonSiliconTrainingDatabase",
    "RawConversation",
    "ProcessedData",
    "TrainingSample",
    "DebateSession",
    "UncertaintySample",
    "FeedbackType",
    "TrainingDatasetType",
    "PrivacyLevel",
    
    # 预处理
    "DataPreprocessor",
    "DataCleaner",
    "SmartTagger",
    
    # 数据集生成
    "DatasetGenerator",
    "DatasetExporter",
    "ActiveLearningEngine",
    
    # 治理
    "DataGovernor",
    "CarbonSiliconFriendlyPact",
    "RiskLevel",
]
