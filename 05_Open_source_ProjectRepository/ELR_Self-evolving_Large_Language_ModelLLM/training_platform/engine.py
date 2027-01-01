"""
碳硅协同训练数据集平台 - 核心引擎
整合所有模块，提供统一接口
"""

import os
import json
from typing import List, Dict, Any, Optional, Callable
from datetime import datetime
from .database import (
    CarbonSiliconTrainingDatabase,
    RawConversation,
    ProcessedData,
    TrainingSample,
    UncertaintySample,
    FeedbackType,
    TrainingDatasetType
)
from .preprocessor import DataPreprocessor
from .dataset_generator import DatasetGenerator, DatasetExporter, ActiveLearningEngine
from .governance import DataGovernor


class CarbonSiliconTrainingEngine:
    """碳硅协同训练引擎"""
    
    def __init__(self, db_path: str = "data/carbon_silicon_training.db"):
        # 确保数据目录存在
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        
        self.db = CarbonSiliconTrainingDatabase(db_path)
        self.preprocessor = DataPreprocessor()
        self.generator = DatasetGenerator()
        self.governor = DataGovernor()
        self.active_learner = ActiveLearningEngine(self.db)
        
        # 会话状态
        self.current_session_id = datetime.now().strftime('%Y%m%d_%H%M%S')
        self.conversation_history = []
    
    def record_interaction(self, user_input: str, ai_response: str, 
                          feedback: Optional[str] = None,
                          feedback_type: str = FeedbackType.NEUTRAL.value,
                          mode: str = "") -> int:
        """记录交互"""
        # 创建原始对话
        raw_conv = RawConversation(
            timestamp=datetime.now().isoformat(),
            user_input=user_input,
            ai_response=ai_response,
            feedback=feedback,
            feedback_type=feedback_type,
            session_id=self.current_session_id,
            mode=mode
        )
        
        # 保存原始数据
        conv_id = self.db.add_raw_conversation(raw_conv)
        raw_conv.id = conv_id
        
        # 预处理
        processed = self.preprocessor.process(raw_conv)
        processed.raw_id = conv_id
        processed_id = self.db.add_processed_data(processed)
        processed.id = processed_id
        
        # 生成训练样本（非私有数据）
        if processed.privacy_level != 'private':
            sample = self.generator.generate_sample(processed)
            sample.processed_id = processed_id
            self.db.add_training_sample(sample)
        
        # 记录高不确定性样本
        uncertainty = self._calculate_uncertainty(user_input)
        if uncertainty > 0.7:
            unc_sample = UncertaintySample(
                user_input=user_input,
                timestamp=datetime.now().isoformat(),
                uncertainty_score=uncertainty
            )
            self.db.add_uncertainty_sample(unc_sample)
        
        self.conversation_history.append(raw_conv)
        
        return conv_id
    
    def _calculate_uncertainty(self, text: str) -> float:
        """计算不确定性"""
        uncertainty = 0.5
        
        # 文本长度
        if len(text) > 200:
            uncertainty += 0.2
        
        # 复杂问题
        complex_indicators = ['为什么', '怎么', '如何', '什么是', '解释', '分析']
        if any(ind in text for ind in complex_indicators):
            uncertainty += 0.2
        
        # 未知词汇
        unknown_words = self._detect_unknown_words(text)
        if unknown_words:
            uncertainty += 0.1 * len(unknown_words)
        
        return min(1.0, uncertainty)
    
    def _detect_unknown_words(self, text: str) -> List[str]:
        """检测未知词汇（简单实现）"""
        # 这里可以加载已知词汇表，简单返回空
        return []
    
    def get_high_quality_samples(self, min_quality: float = 0.7, 
                                 limit: int = 100) -> List[ProcessedData]:
        """获取高质量样本"""
        return self.db.get_high_quality_data(min_quality, limit)
    
    def export_dataset(self, output_path: str, 
                       dataset_type: Optional[str] = None,
                       format_type: str = 'instruction'):
        """导出数据集"""
        processed_list = self.get_high_quality_samples(limit=1000)
        samples = self.generator.generate_dataset(processed_list, dataset_type)
        DatasetExporter.export_for_training(samples, output_path, format_type)
    
    def get_training_progress(self) -> Dict[str, Any]:
        """获取训练进展"""
        stats = self.db.get_statistics()
        return {
            'stats': stats,
            'pending_uncertainties': len(self.db.get_unresolved_uncertainties()),
            'high_quality_rate': self._calculate_high_quality_rate(stats)
        }
    
    def _calculate_high_quality_rate(self, stats: Dict) -> float:
        """计算高质量数据比例"""
        total = stats.get('total_processed', 0)
        high_quality = stats.get('high_quality_count', 0)
        if total == 0:
            return 0.0
        return high_quality / total
    
    def run_daily_processing(self):
        """运行每日处理：将当天的高质量数据导出为训练数据"""
        print("[处理] 开始每日数据处理...")
        
        # 获取统计
        stats = self.get_training_progress()
        print(f"当前数据统计: {stats}")
        
        # 导出各类型数据集
        output_dir = "data/training_datasets"
        os.makedirs(output_dir, exist_ok=True)
        
        for dataset_type in [
            TrainingDatasetType.PRETRAIN.value,
            TrainingDatasetType.INSTRUCTION.value,
            TrainingDatasetType.PREFERENCE.value
        ]:
            output_path = os.path.join(output_dir, f"{dataset_type}_dataset.jsonl")
            self.export_dataset(output_path, dataset_type)
            print(f"导出 {dataset_type} 数据集到: {output_path}")
        
        # 导出完整数据集
        full_path = os.path.join(output_dir, "full_dataset.jsonl")
        self.export_dataset(full_path)
        print(f"导出完整数据集到: {full_path}")
        
        print("[OK] 每日处理完成!")


# 快捷接口
def create_training_engine() -> CarbonSiliconTrainingEngine:
    """创建训练引擎"""
    return CarbonSiliconTrainingEngine()
