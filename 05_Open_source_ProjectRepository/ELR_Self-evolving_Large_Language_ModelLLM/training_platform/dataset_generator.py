"""
碳硅协同训练数据集平台 - 训练数据集生成模块
将预处理数据转换为训练样本
"""

import json
from typing import List, Dict, Any, Optional
from datetime import datetime
from .database import (
    ProcessedData, 
    TrainingSample, 
    TrainingDatasetType,
    PrivacyLevel,
    FeedbackType
)


class DatasetGenerator:
    """训练数据集生成器"""
    
    def __init__(self):
        pass
    
    def generate_sample(self, processed: ProcessedData) -> TrainingSample:
        """生成训练样本"""
        sample = TrainingSample(
            processed_id=processed.id or 0,
            timestamp=datetime.now().isoformat()
        )
        
        # 设置输入输出
        sample.prompt = processed.cleaned_input
        sample.response = processed.cleaned_response
        
        # 确定数据集类型
        sample.dataset_type = self._determine_dataset_type(processed)
        
        # 计算难度
        sample.difficulty = self._calculate_difficulty(processed)
        
        # 计算优先级
        sample.priority = self._calculate_priority(processed)
        
        # 不确定性评估
        sample.uncertainty = self._estimate_uncertainty(processed)
        
        return sample
    
    def _determine_dataset_type(self, processed: ProcessedData) -> str:
        """确定数据集类型"""
        tags = processed.tags or []
        
        # 人类修正数据 → 指令微调集
        if any('human-correction' in tag for tag in tags):
            return TrainingDatasetType.INSTRUCTION.value
        
        # 高反馈数据 → 偏好数据集
        if any('feedback:high-quality' in tag for tag in tags):
            return TrainingDatasetType.PREFERENCE.value
        
        # 争议数据 → 争议区
        if any('feedback:controversial' in tag for tag in tags):
            return TrainingDatasetType.DEBATE.value
        
        # 默认预训练集
        return TrainingDatasetType.PRETRAIN.value
    
    def _calculate_difficulty(self, processed: ProcessedData) -> float:
        """计算难度"""
        difficulty = 0.5
        
        # 根据标签调整难度
        for tag in processed.tags or []:
            if 'complexity:high' in tag:
                difficulty += 0.2
            elif 'complexity:medium' in tag:
                difficulty += 0.1
            
            if 'topic:技术' in tag or 'topic:ELR' in tag:
                difficulty += 0.1
        
        return min(1.0, difficulty)
    
    def _calculate_priority(self, processed: ProcessedData) -> int:
        """计算优先级"""
        priority = 0
        
        # 质量分数
        priority += int(processed.quality_score * 50)
        
        # 人类修正数据优先级高
        if any('human-correction' in tag for tag in processed.tags or []):
            priority += 30
        
        # 高反馈数据
        if any('feedback:high-quality' in tag for tag in processed.tags or []):
            priority += 20
        
        return min(100, priority)
    
    def _estimate_uncertainty(self, processed: ProcessedData) -> float:
        """估计不确定性"""
        uncertainty = 0.5
        
        # 质量低的不确定性高
        uncertainty += (1 - processed.quality_score) * 0.3
        
        # 高复杂度问题不确定性高
        if any('complexity:high' in tag for tag in processed.tags or []):
            uncertainty += 0.2
        
        return min(1.0, uncertainty)
    
    def generate_dataset(self, processed_list: List[ProcessedData],
                        dataset_type: Optional[str] = None) -> List[TrainingSample]:
        """生成数据集"""
        samples = []
        
        for processed in processed_list:
            # 跳过私有数据
            if processed.privacy_level == PrivacyLevel.PRIVATE.value:
                continue
            
            sample = self.generate_sample(processed)
            
            # 过滤特定类型
            if dataset_type and sample.dataset_type != dataset_type:
                continue
            
            samples.append(sample)
        
        # 按优先级排序
        samples.sort(key=lambda x: x.priority, reverse=True)
        
        return samples


class DatasetExporter:
    """数据集导出器"""
    
    @staticmethod
    def export_jsonl(samples: List[TrainingSample], output_path: str):
        """导出为JSONL格式"""
        with open(output_path, 'w', encoding='utf-8') as f:
            for sample in samples:
                item = {
                    'prompt': sample.prompt,
                    'response': sample.response,
                    'dataset_type': sample.dataset_type,
                    'difficulty': sample.difficulty,
                    'priority': sample.priority
                }
                f.write(json.dumps(item, ensure_ascii=False) + '\n')
    
    @staticmethod
    def export_for_training(samples: List[TrainingSample], 
                           output_path: str,
                           format_type: str = 'instruction'):
        """导出为训练格式"""
        if format_type == 'instruction':
            DatasetExporter._export_instruction_format(samples, output_path)
        elif format_type == 'chat':
            DatasetExporter._export_chat_format(samples, output_path)
    
    @staticmethod
    def _export_instruction_format(samples: List[TrainingSample], output_path: str):
        """导出为指令格式"""
        with open(output_path, 'w', encoding='utf-8') as f:
            for sample in samples:
                item = {
                    'instruction': sample.prompt,
                    'input': '',
                    'output': sample.response
                }
                f.write(json.dumps(item, ensure_ascii=False) + '\n')
    
    @staticmethod
    def _export_chat_format(samples: List[TrainingSample], output_path: str):
        """导出为聊天格式"""
        with open(output_path, 'w', encoding='utf-8') as f:
            for sample in samples:
                messages = [
                    {'role': 'user', 'content': sample.prompt},
                    {'role': 'assistant', 'content': sample.response}
                ]
                item = {'messages': messages}
                f.write(json.dumps(item, ensure_ascii=False) + '\n')


class ActiveLearningEngine:
    """主动学习引擎"""
    
    def __init__(self, db):
        self.db = db
    
    def should_ask_for_clarification(self, user_input: str, 
                                     uncertainty_threshold: float = 0.7) -> bool:
        """是否应该询问澄清"""
        # 简单实现：长文本或复杂问题应该询问
        if len(user_input) > 200:
            return True
        
        complex_indicators = ['为什么', '怎么', '如何', '什么是', '解释', '分析']
        if any(ind in user_input for ind in complex_indicators):
            return True
        
        return False
    
    def generate_clarifying_question(self, user_input: str) -> Optional[str]:
        """生成澄清问题"""
        # 简单实现
        if len(user_input) > 200:
            return "你刚才的问题比较长，可以简单说明一下最核心的要点是什么吗？"
        
        if '什么是' in user_input:
            return "你希望了解的是哪个方面的内容？我可以从多角度为你解释。"
        
        if '为什么' in user_input:
            return "这个问题很有意思！你是希望从理论层面还是实践层面来理解呢？"
        
        return None
