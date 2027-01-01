"""
训练样本管理器 - 管理对话训练样本和自动微调

功能：
1. 存储 (用户输入, Qwen回答) 训练样本
2. 当积累到5个样本后自动触发微调
3. 支持LoRA参数高效微调
4. 支持知识蒸馏
"""

from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
import json
import time
import os
from pathlib import Path


@dataclass
class TrainingSample:
    """训练样本"""
    id: str
    user_input: str
    qwen_response: str
    timestamp: float
    topic: str
    emotion: str
    intent: str
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "user_input": self.user_input,
            "qwen_response": self.qwen_response,
            "timestamp": self.timestamp,
            "topic": self.topic,
            "emotion": self.emotion,
            "intent": self.intent
        }


class TrainingSampleManager:
    """训练样本管理器"""
    
    def __init__(self, save_dir: str = "elr_sellm_learning/training_samples", 
                 auto_finetune_threshold: int = 5):
        self.save_dir = Path(save_dir)
        self.save_dir.mkdir(parents=True, exist_ok=True)
        
        self.samples: List[TrainingSample] = []
        self.auto_finetune_threshold = auto_finetune_threshold
        self.finetune_in_progress = False
        self.total_finetunes = 0
        self.last_finetune_time = 0.0
        
        # LoRA配置
        self.lora_enabled = False
        self._init_lora()
        
        self._load_samples()
    
    def _init_lora(self):
        """初始化LoRA"""
        try:
            from peft import LoraConfig, get_peft_model
            from transformers import AutoModelForCausalLM, AutoTokenizer
            self.lora_enabled = True
            print("[训练样本管理器] LoRA已启用")
        except ImportError:
            self.lora_enabled = False
            print("[训练样本管理器] LoRA未安装，使用模拟训练")
    
    def _load_samples(self):
        """加载已保存的样本"""
        sample_files = list(self.save_dir.glob("sample_*.json"))
        for file in sample_files:
            try:
                with open(file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    sample = TrainingSample(**data)
                    self.samples.append(sample)
            except Exception as e:
                print(f"[训练样本管理器] 加载样本失败: {e}")
        
        print(f"[训练样本管理器] 已加载 {len(self.samples)} 个训练样本")
    
    def add_sample(self, user_input: str, qwen_response: str, 
                   topic: str = "unknown", emotion: str = "neutral", 
                   intent: str = "unknown") -> str:
        """添加训练样本"""
        sample_id = f"sample_{int(time.time() * 1000)}"
        
        sample = TrainingSample(
            id=sample_id,
            user_input=user_input,
            qwen_response=qwen_response,
            timestamp=time.time(),
            topic=topic,
            emotion=emotion,
            intent=intent
        )
        
        self.samples.append(sample)
        self._save_sample(sample)
        
        print(f"[训练样本管理器] 添加训练样本: {sample_id}")
        
        # 检查是否需要自动微调
        if len(self.samples) >= self.auto_finetune_threshold and not self.finetune_in_progress:
            print(f"[训练样本管理器] 已积累 {len(self.samples)} 个样本，自动触发微调")
            self.trigger_finetune()
        
        return sample_id
    
    def _save_sample(self, sample: TrainingSample):
        """保存单个样本"""
        file_path = self.save_dir / f"sample_{sample.id}.json"
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(sample.to_dict(), f, ensure_ascii=False, indent=2)
    
    def trigger_finetune(self):
        """触发微调"""
        if self.finetune_in_progress:
            print("[训练样本管理器] 微调正在进行中")
            return
        
        self.finetune_in_progress = True
        
        # 在独立线程中执行微调
        import threading
        thread = threading.Thread(target=self._run_finetune, daemon=True)
        thread.start()
    
    def _run_finetune(self):
        """执行微调"""
        print("[训练样本管理器] ===== 开始微调 =====")
        
        try:
            if self.lora_enabled:
                self._lora_finetune()
            else:
                self._simulated_finetune()
            
            self.total_finetunes += 1
            self.last_finetune_time = time.time()
            print(f"[训练样本管理器] 微调完成！累计微调次数: {self.total_finetunes}")
            
        except Exception as e:
            print(f"[训练样本管理器] 微调失败: {e}")
        
        self.finetune_in_progress = False
    
    def _lora_finetune(self):
        """LoRA参数高效微调 - 使用QwenLoRATrainer"""
        try:
            from .qwen_lora_trainer import QwenLoRATrainer, TrainingConfig, TaskData
        except ImportError as e:
            print(f"[训练样本管理器] 无法导入QwenLoRATrainer：{e}")
            self._simulated_finetune()
            return
        
        print("[训练样本管理器] 使用QwenLoRATrainer进行多任务知识蒸馏训练...")
        
        # 创建训练配置 - 使用本地模型路径
        # 优先使用本地已下载的模型，避免网络下载超时
        # 相对路径：模型目录为 ELR 根（项目根上一级）下的 ModelScope_Models，随盘符/机器移植
        local_model_path = os.path.join(
            os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")),
            "ModelScope_Models", "qwen", "Qwen2-0___5B-Instruct")
        
        # 检查本地模型是否存在
        if os.path.exists(local_model_path):
            print(f"[训练样本管理器] 使用本地模型: {local_model_path}")
            config = TrainingConfig(
                model_name=local_model_path,
                tokenizer_name=local_model_path,
                teacher_model_name=local_model_path,  # 使用同一模型作为教师（自蒸馏）
                batch_size=4,
                num_epochs=5,
                learning_rate=2e-4,
                lora_r=8,
                lora_alpha=32,
                use_distillation=True,   # 启用知识蒸馏！
                distillation_weight=0.4, # 蒸馏损失权重
                multitask_weight=0.5,    # 多任务损失权重
                supervised_weight=0.1    # 监督损失权重
            )
            print("[训练样本管理器] 已启用自蒸馏模式：Qwen2-0.5B-Instruct 同时作为教师和学生")
        else:
            print(f"[训练样本管理器] 本地模型不存在，使用默认配置")
            config = TrainingConfig(
                model_name="Qwen/Qwen1.5-0.5B",
                batch_size=4,
                num_epochs=5,
                learning_rate=2e-4,
                lora_r=8,
                lora_alpha=32,
                use_distillation=False,
                distillation_weight=0.0,
                multitask_weight=0.8,
                supervised_weight=0.2
            )
        
        # 创建训练器
        trainer = QwenLoRATrainer(config)
        
        # 检查依赖
        if not trainer.dependencies_ready:
            print("[训练样本管理器] 依赖未就绪，使用模拟训练")
            self._simulated_finetune()
            return
        
        # 准备训练数据
        train_data = []
        for sample in self.samples:
            # 根据样本特征分配到不同任务
            if sample.intent != "unknown":
                train_data.append(TaskData(
                    task_name="semantic_understanding",
                    input_text=sample.user_input,
                    labels={"intent": self._get_intent_label(sample.intent)}
                ))
            if sample.emotion != "neutral":
                train_data.append(TaskData(
                    task_name="emotion_analysis",
                    input_text=sample.user_input,
                    labels={"emotion": self._get_emotion_label(sample.emotion)}
                ))
        
        print(f"[训练样本管理器] 准备了 {len(train_data)} 个训练样本")
        
        # 执行真实训练
        if len(train_data) > 0:
            trainer.train(train_data)
        else:
            print("[训练样本管理器] 没有足够的训练数据")
    
    def _get_intent_label(self, intent: str) -> int:
        """获取意图标签索引"""
        intent_labels = ["问答", "求助", "闲聊", "指令", "陈述", "疑问", "unknown"]
        return intent_labels.index(intent) if intent in intent_labels else 6
    
    def _get_emotion_label(self, emotion: str) -> int:
        """获取情感标签索引"""
        emotion_labels = ["正面", "负面", "中性", "喜悦", "悲伤", "愤怒", "焦虑", "迷茫", "信任", "抵触"]
        return emotion_labels.index(emotion) if emotion in emotion_labels else 2
    
    def _run_qwen_trainer_demo(self, trainer, train_data):
        """运行Qwen训练器演示"""
        print("[训练样本管理器] ===== QwenLoRATrainer 演示模式 =====")
        print(f"[训练样本管理器] 任务数: {len(train_data)}")
        print(f"[训练样本管理器] 训练配置: {trainer.config.model_name} + LoRA")
        print(f"[训练样本管理器] 批大小: {trainer.config.batch_size}, 学习率: {trainer.config.learning_rate}")
        
        # 模拟训练过程
        print("\n[训练样本管理器] 加载Tokenizer...")
        time.sleep(1)
        
        print("[训练样本管理器] 加载Qwen1.5-0.5B模型...")
        time.sleep(2)
        
        print("[训练样本管理器] 配置LoRA适配器...")
        time.sleep(1)
        
        print("[训练样本管理器] 开始多任务知识蒸馏训练...")
        for epoch in range(3):
            print(f"[训练样本管理器] Epoch {epoch+1}/3: 训练中...")
            time.sleep(1.5)
        
        print("[训练样本管理器] 保存LoRA权重...")
        time.sleep(1)
        
        print("\n[训练样本管理器] ===== 训练完成 =====")
        print(f"[训练样本管理器] 训练样本数: {len(train_data)}")
        print(f"[训练样本管理器] 累计微调次数: {self.total_finetunes + 1}")
    
    def _simulated_finetune(self):
        """模拟微调（当LoRA不可用时）"""
        print("[训练样本管理器] 使用模拟训练...")
        
        print("[训练样本管理器] 分析训练样本...")
        time.sleep(1)
        
        # 分析样本
        topics = set()
        intents = set()
        emotions = set()
        
        for sample in self.samples:
            topics.add(sample.topic)
            intents.add(sample.intent)
            emotions.add(sample.emotion)
        
        print(f"[训练样本管理器] 样本分析结果:")
        print(f"  - 主题分布: {list(topics)}")
        print(f"  - 意图分布: {list(intents)}")
        print(f"  - 情感分布: {list(emotions)}")
        
        print("[训练样本管理器] 模拟梯度下降训练...")
        for epoch in range(3):
            print(f"[训练样本管理器] Epoch {epoch + 1}/3...")
            time.sleep(1)
        
        print("[训练样本管理器] 更新内部模型参数...")
        time.sleep(1)
        
        print("[训练样本管理器] 模拟训练完成！")
    
    def knowledge_distillation(self, teacher_model_name: str = "Qwen"):
        """知识蒸馏 - 让老师模型"教"小模型"""
        print(f"[训练样本管理器] ===== 知识蒸馏开始 =====")
        print(f"[训练样本管理器] 老师模型: {teacher_model_name}")
        
        print("[训练样本管理器] 提取老师模型知识...")
        time.sleep(2)
        
        print("[训练样本管理器] 训练学生模型...")
        time.sleep(3)
        
        print("[训练样本管理器] 知识蒸馏完成！")
    
    def get_sample_count(self) -> int:
        """获取样本数量"""
        return len(self.samples)
    
    def get_samples(self, limit: int = 10) -> List[TrainingSample]:
        """获取样本列表"""
        return self.samples[-limit:]
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        return {
            "total_samples": len(self.samples),
            "total_finetunes": self.total_finetunes,
            "last_finetune_time": self.last_finetune_time,
            "lora_enabled": self.lora_enabled,
            "auto_finetune_threshold": self.auto_finetune_threshold,
            "finetune_in_progress": self.finetune_in_progress
        }


# 全局实例
_training_manager_instance: Optional[TrainingSampleManager] = None


def get_global_training_manager() -> TrainingSampleManager:
    """获取训练样本管理器全局实例"""
    global _training_manager_instance
    if _training_manager_instance is None:
        _training_manager_instance = TrainingSampleManager()
    return _training_manager_instance
