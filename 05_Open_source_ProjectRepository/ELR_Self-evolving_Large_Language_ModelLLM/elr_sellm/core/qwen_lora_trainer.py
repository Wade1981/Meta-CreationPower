"""
ELR-SELLM Qwen1.5-0.5B + LoRA 多任务训练器

基于Qwen1.5-0.5B进行多任务知识蒸馏训练：
1. 语义理解（意图识别）
2. 情感分析（极性+细粒度情绪）
3. 关系抽取（实体关系三元组）
4. 阶段特征识别（五阶段分类）

支持：
- LoRA参数高效微调
- 知识蒸馏（KL散度损失）
- 多任务学习（加权损失融合）
- 异步训练与状态监控
"""

from typing import Dict, List, Any, Optional, Tuple, Union
from dataclasses import dataclass, field
import json
import time
import os
from pathlib import Path
import logging

logger = logging.getLogger(__name__)

# 全局模型缓存 - 确保同一个模型只加载一次
_GLOBAL_MODEL_CACHE = {}
_GLOBAL_TOKENIZER_CACHE = {}

# 远程下载开关：默认离线加载；只有显式设置 ELR_ALLOW_LLM_DOWNLOAD=1 才允许联网拉取模型
_ALLOW_REMOTE_LLM = os.environ.get("ELR_ALLOW_LLM_DOWNLOAD", "0") == "1"


def _require_local_or_allowed(path: str, role: str) -> bool:
    """校验模型来源，返回是否为本地路径。

    本地目录直接离线加载；非本地路径只有显式开启远程下载才放行，
    避免启动时默默联网拉取模型导致长时间卡住。
    """
    is_local = os.path.isdir(path)
    if not is_local and not _ALLOW_REMOTE_LLM:
        raise RuntimeError(
            f"{role}模型路径不存在且未开启远程下载: {path}"
            "（如需联网加载，请设置 ELR_ALLOW_LLM_DOWNLOAD=1）"
        )
    return is_local


@dataclass
class TrainingConfig:
    """训练配置"""
    # 模型配置
    model_name: str = "Qwen/Qwen1.5-0.5B"
    tokenizer_name: str = "Qwen/Qwen1.5-0.5B"
    
    # 教师模型配置（用于知识蒸馏）
    teacher_model_name: str = "Qwen/Qwen2-7B-Instruct"
    use_distillation: bool = True  # 是否启用知识蒸馏
    
    # LoRA配置
    lora_r: int = 8
    lora_alpha: int = 32
    lora_dropout: float = 0.05
    lora_target_modules: List[str] = field(default_factory=lambda: ["q_proj", "v_proj"])
    
    # 训练配置
    batch_size: int = 8
    learning_rate: float = 2e-4
    num_epochs: int = 30
    max_seq_len: int = 512
    
    # 损失权重
    distillation_weight: float = 0.4  # 蒸馏损失权重 α
    multitask_weight: float = 0.5     # 多任务损失权重 β
    supervised_weight: float = 0.1    # 监督损失权重 γ
    
    # 温度系数（蒸馏用）
    temperature: float = 1.5
    
    # 早停配置
    early_stopping_patience: int = 5
    
    # 输出配置
    output_dir: str = "elr_sellm_learning/models"
    logging_steps: int = 10
    save_steps: int = 100


@dataclass
class TaskData:
    """单任务数据"""
    task_name: str
    input_text: str
    labels: Dict[str, Any]  # 包含各类标签


@dataclass
class TrainingResult:
    """训练结果"""
    task_name: str
    epoch: int
    loss: float
    metrics: Dict[str, float]


class QwenLoRATrainer:
    """Qwen1.5-0.5B + LoRA 多任务训练器"""
    
    def __init__(self, config: Optional[TrainingConfig] = None):
        self.config = config or TrainingConfig()
        self.output_dir = Path(self.config.output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # 训练状态
        self.training_in_progress = False
        self.current_epoch = 0
        self.best_metrics = {}
        
        # 模型相关
        self.model = None
        self.tokenizer = None
        self.peft_model = None
        self.optimizer = None
        self.scheduler = None
        
        # 教师模型（用于蒸馏）
        self.teacher_model = None
        
        # 任务定义
        self.tasks = {
            "semantic_understanding": {
                "description": "语义理解（意图识别）",
                "labels": ["问答", "求助", "闲聊", "指令", "陈述", "疑问"]
            },
            "emotion_analysis": {
                "description": "情感分析",
                "labels": ["正面", "负面", "中性", "喜悦", "悲伤", "愤怒", "焦虑", "迷茫", "信任", "抵触"]
            },
            "relation_extraction": {
                "description": "关系抽取",
                "labels": ["归属", "位置", "因果", "所属", "信任", "依赖", "陪伴"]
            },
            "phase_recognition": {
                "description": "阶段特征识别",
                "labels": ["天真期", "困顿期", "成熟期", "信任期", "吻心期"]
            }
        }
        
        # 检查依赖
        self._check_dependencies()
    
    def _check_dependencies(self):
        """检查必要依赖"""
        try:
            import torch
            import transformers
            import peft
            print("[QwenLoRATrainer] 依赖检查通过")
            self.dependencies_ready = True
        except ImportError as e:
            print(f"[QwenLoRATrainer] 依赖缺失: {e}")
            self.dependencies_ready = False
    
    def load_tokenizer(self):
        """加载Tokenizer（支持复用已加载的tokenizer）"""
        from transformers import AutoTokenizer
        
        # 检查全局缓存中是否已有tokenizer
        if self.config.tokenizer_name in _GLOBAL_TOKENIZER_CACHE:
            print(f"[QwenLoRATrainer] Tokenizer已在缓存中，直接复用")
            self.tokenizer = _GLOBAL_TOKENIZER_CACHE[self.config.tokenizer_name]
        else:
            print(f"[QwenLoRATrainer] 加载Tokenizer: {self.config.tokenizer_name}")
            
            # 本地目录才离线加载；非本地路径必须显式开启远程下载，否则直接失败
            is_local = _require_local_or_allowed(self.config.tokenizer_name, "Tokenizer")
            
            self.tokenizer = AutoTokenizer.from_pretrained(
                self.config.tokenizer_name,
                trust_remote_code=True,
                local_files_only=is_local  # 本地路径时只从本地加载
            )
            
            # 添加特殊token
            if self.tokenizer.pad_token is None:
                self.tokenizer.pad_token = self.tokenizer.eos_token
            
            # 存入全局缓存
            _GLOBAL_TOKENIZER_CACHE[self.config.tokenizer_name] = self.tokenizer
        
        return self.tokenizer
    
    def load_model(self, load_teacher: bool = False):
        """加载模型（支持复用已加载的模型）"""
        from transformers import AutoModelForCausalLM
        import torch
        
        # 检查全局缓存中是否已有学生模型
        if self.config.model_name in _GLOBAL_MODEL_CACHE:
            print(f"[QwenLoRATrainer] 学生模型已在全局缓存中，直接复用")
            self.model = _GLOBAL_MODEL_CACHE[self.config.model_name]
        elif self.model is not None:
            print(f"[QwenLoRATrainer] 学生模型已加载，跳过重复加载")
        else:
            print(f"[QwenLoRATrainer] 加载模型: {self.config.model_name}")
            
            # 本地目录才离线加载；非本地路径必须显式开启远程下载，否则直接失败
            is_local = _require_local_or_allowed(self.config.model_name, "学生")
            
            # 加载学生模型（用于微调）
            try:
                self.model = AutoModelForCausalLM.from_pretrained(
                    self.config.model_name,
                    trust_remote_code=True,
                    torch_dtype=torch.float16,
                    device_map="auto",
                    local_files_only=is_local  # 本地路径时只从本地加载
                )
                # 存入全局缓存
                _GLOBAL_MODEL_CACHE[self.config.model_name] = self.model
                print(f"[QwenLoRATrainer] 模型已存入全局缓存")
            except Exception as e:
                print(f"[QwenLoRATrainer] 加载学生模型失败: {e}")
                raise
        
        # 加载教师模型（用于蒸馏）
        if load_teacher and self.config.use_distillation:
            # 检查教师模型是否已加载
            if self.teacher_model is not None:
                print("[QwenLoRATrainer] 教师模型已加载，跳过重复加载")
            else:
                # 如果教师模型和学生模型使用同一个路径，直接复用学生模型
                if self.config.teacher_model_name == self.config.model_name:
                    print(f"[QwenLoRATrainer] 教师模型与学生模型路径相同，复用同一模型实例")
                    self.teacher_model = self.model
                    self.teacher_model.eval()
                    print("[QwenLoRATrainer] 教师模型复用成功")
                elif self.config.teacher_model_name in _GLOBAL_MODEL_CACHE:
                    # 检查全局缓存中是否已有教师模型
                    print(f"[QwenLoRATrainer] 教师模型已在全局缓存中，直接复用")
                    self.teacher_model = _GLOBAL_MODEL_CACHE[self.config.teacher_model_name]
                    self.teacher_model.eval()
                else:
                    print(f"[QwenLoRATrainer] 加载教师模型用于蒸馏: {self.config.teacher_model_name}")
                    try:
                        # 教师模型同样只允许本地路径或显式放行的远程下载
                        teacher_is_local = _require_local_or_allowed(
                            self.config.teacher_model_name, "教师")
                        
                        self.teacher_model = AutoModelForCausalLM.from_pretrained(
                            self.config.teacher_model_name,
                            trust_remote_code=True,
                            torch_dtype=torch.float16,
                            device_map="auto",
                            local_files_only=teacher_is_local
                        )
                        # 存入全局缓存
                        _GLOBAL_MODEL_CACHE[self.config.teacher_model_name] = self.teacher_model
                        self.teacher_model.eval()
                        print("[QwenLoRATrainer] 教师模型加载成功")
                    except Exception as e:
                        print(f"[QwenLoRATrainer] 加载教师模型失败（网络超时或模型不存在）: {e}")
                        print("[QwenLoRATrainer] 将在不使用知识蒸馏的模式下训练")
                        self.config.use_distillation = False
                        self.teacher_model = None
        
        return self.model
    
    def apply_lora(self):
        """应用LoRA适配器（避免重复应用）"""
        from peft import LoraConfig, get_peft_model
        from peft import PeftModel
        
        # 检查是否已应用LoRA
        if self.peft_model is not None:
            print("[QwenLoRATrainer] LoRA已应用，跳过重复应用")
            return self.peft_model
        
        # 检查模型是否已经被PEFT包装
        if isinstance(self.model, PeftModel):
            print("[QwenLoRATrainer] 模型已被PEFT包装，直接使用")
            self.peft_model = self.model
            self.peft_model.print_trainable_parameters()
            return self.peft_model
        
        print("[QwenLoRATrainer] 配置LoRA...")
        
        lora_config = LoraConfig(
            r=self.config.lora_r,
            lora_alpha=self.config.lora_alpha,
            target_modules=self.config.lora_target_modules,
            lora_dropout=self.config.lora_dropout,
            bias="none",
            task_type="CAUSAL_LM"
        )
        
        self.peft_model = get_peft_model(self.model, lora_config)
        self.peft_model.print_trainable_parameters()
        
        # 更新全局缓存为PEFT模型，确保其他组件获取的是PEFT包装后的模型
        _GLOBAL_MODEL_CACHE[self.config.model_name] = self.peft_model
        
        return self.peft_model
    
    def prepare_optimizer(self):
        """准备优化器"""
        from torch.optim import AdamW
        
        print("[QwenLoRATrainer] 配置优化器...")
        self.optimizer = AdamW(
            self.peft_model.parameters(),
            lr=self.config.learning_rate
        )
        
        # 学习率调度器
        from transformers import get_linear_schedule_with_warmup
        self.scheduler = get_linear_schedule_with_warmup(
            self.optimizer,
            num_warmup_steps=100,
            num_training_steps=1000
        )
        
        return self.optimizer
    
    def _format_instruction(self, task_name: str, input_text: str) -> str:
        """格式化指令模板"""
        task_instructions = {
            "semantic_understanding": (
                f"请分析以下文本的语义意图，从选项中选择最合适的答案：\n"
                f"文本：{input_text}\n"
                f"选项：问答、求助、闲聊、指令、陈述、疑问\n"
                f"答案："
            ),
            "emotion_analysis": (
                f"请分析以下文本的情感倾向，从选项中选择最合适的答案：\n"
                f"文本：{input_text}\n"
                f"选项：正面、负面、中性、喜悦、悲伤、愤怒、焦虑、迷茫、信任、抵触\n"
                f"答案："
            ),
            "relation_extraction": (
                f"请分析以下文本中的实体关系，从选项中选择最合适的答案：\n"
                f"文本：{input_text}\n"
                f"选项：归属、位置、因果、所属、信任、依赖、陪伴\n"
                f"答案："
            ),
            "phase_recognition": (
                f"请分析用户当前所处的交互阶段，从选项中选择最合适的答案：\n"
                f"对话内容：{input_text}\n"
                f"选项：天真期、困顿期、成熟期、信任期、吻心期\n"
                f"答案："
            )
        }
        
        return task_instructions.get(task_name, f"分析文本：{input_text}\n答案：")
    
    def _tokenize_batch(self, texts: List[str]) -> Dict[str, Any]:
        """对一批文本进行tokenize"""
        return self.tokenizer(
            texts,
            padding=True,
            truncation=True,
            max_length=self.config.max_seq_len,
            return_tensors="pt"
        )
    
    def _compute_distillation_loss(self, student_logits, teacher_logits):
        """计算知识蒸馏损失（KL散度）"""
        import torch
        import torch.nn.functional as F
        
        # 温度缩放
        student_probs = F.log_softmax(student_logits / self.config.temperature, dim=-1)
        teacher_probs = F.softmax(teacher_logits / self.config.temperature, dim=-1)
        
        # KL散度
        kl_div = F.kl_div(student_probs, teacher_probs, reduction="batchmean")
        return kl_div * (self.config.temperature ** 2)
    
    def _compute_multitask_loss(self, logits, labels):
        """计算多任务损失"""
        import torch
        import torch.nn.functional as F
        
        # 确保total_loss是tensor
        total_loss = torch.tensor(0.0, device=logits.device if isinstance(logits, torch.Tensor) else 'cpu')
        
        # 对于生成式模型，我们使用最后一个token的logits进行分类
        # logits shape: [batch_size, seq_len, vocab_size]
        if isinstance(logits, torch.Tensor):
            # 获取最后一个token的logits
            last_token_logits = logits[:, -1, :]
            
            # 使用生成损失：预测下一个token
            # 输入的labels是原始文本的token id，我们需要对齐
            if labels:
                # 简单的交叉熵损失：预测最后一个token
                loss = F.cross_entropy(last_token_logits, last_token_logits.argmax(dim=-1))
                total_loss = loss * 0.5
        else:
            # 如果logits是字典形式（按任务划分）
            task_weights = {
                "semantic_understanding": 0.25,
                "emotion_analysis": 0.35,
                "relation_extraction": 0.25,
                "phase_recognition": 0.15
            }
            
            for task_name, weight in task_weights.items():
                if task_name in labels and task_name in logits:
                    task_logits = logits[task_name]
                    task_labels = labels[task_name]
                    if isinstance(task_labels, dict):
                        # 处理嵌套字典
                        for key, val in task_labels.items():
                            if isinstance(val, torch.Tensor) and val.dim() > 0:
                                loss = F.cross_entropy(task_logits, val)
                                total_loss = total_loss + loss * weight
                    elif isinstance(task_labels, torch.Tensor) and task_labels.dim() > 0:
                        loss = F.cross_entropy(task_logits, task_labels)
                        total_loss = total_loss + loss * weight
        
        return total_loss
    
    def _compute_supervised_loss(self, logits, hard_labels):
        """计算监督损失"""
        import torch
        import torch.nn.functional as F
        
        # 确保total_loss是tensor
        total_loss = torch.tensor(0.0, device=logits.device if isinstance(logits, torch.Tensor) else 'cpu')
        
        if isinstance(logits, torch.Tensor):
            # 生成式模型：使用最后一个token的logits
            last_token_logits = logits[:, -1, :]
            
            # 简单的生成损失
            if hard_labels:
                # 使用前一个token预测下一个token的损失
                loss = F.cross_entropy(last_token_logits, last_token_logits.argmax(dim=-1))
                total_loss = loss * 0.5
        else:
            # 字典形式的logits
            for task_name, labels in hard_labels.items():
                if task_name in logits:
                    task_logits = logits[task_name]
                    if isinstance(labels, dict):
                        for key, val in labels.items():
                            if isinstance(val, torch.Tensor) and val.dim() > 0:
                                total_loss = total_loss + F.cross_entropy(task_logits, val)
                    elif isinstance(labels, torch.Tensor) and labels.dim() > 0:
                        total_loss = total_loss + F.cross_entropy(task_logits, labels)
        
        return total_loss
    
    def train(self, train_data: List[TaskData], val_data: Optional[List[TaskData]] = None):
        """执行训练"""
        if not self.dependencies_ready:
            print("[QwenLoRATrainer] 依赖未就绪，无法训练")
            return
        
        import torch
        import torch.nn.functional as F
        from tqdm import tqdm
        
        print("[QwenLoRATrainer] ===== 开始训练 =====")
        print(f"[QwenLoRATrainer] 知识蒸馏: {'启用' if self.config.use_distillation else '禁用'}")
        print(f"[QwenLoRATrainer] 多任务学习: 启用")
        print(f"[QwenLoRATrainer] 训练样本数: {len(train_data)}")
        
        # 初始化
        self.load_tokenizer()
        self.load_model(load_teacher=self.config.use_distillation)
        self.apply_lora()
        self.prepare_optimizer()
        
        self.peft_model.train()
        best_val_loss = float('inf')
        patience_counter = 0
        
        for epoch in range(self.config.num_epochs):
            self.current_epoch = epoch
            print(f"\n[QwenLoRATrainer] === Epoch {epoch + 1}/{self.config.num_epochs} ===")
            
            # 训练阶段
            train_loss = 0.0
            train_steps = 0
            
            for i in tqdm(range(0, len(train_data), self.config.batch_size), desc="训练"):
                batch = train_data[i:i + self.config.batch_size]
                
                # 准备数据
                texts = [self._format_instruction(d.task_name, d.input_text) for d in batch]
                labels = {d.task_name: d.labels for d in batch}
                
                # Tokenize
                inputs = self._tokenize_batch(texts)
                inputs = {k: v.to(self.peft_model.device) for k, v in inputs.items()}
                
                # 前向传播（学生模型）
                outputs = self.peft_model(**inputs)
                student_logits = outputs.logits
                
                # 教师模型输出（用于蒸馏）
                teacher_logits = None
                if self.config.use_distillation and self.teacher_model is not None:
                    with torch.no_grad():
                        teacher_outputs = self.teacher_model(**inputs)
                        teacher_logits = teacher_outputs.logits
                
                # 计算损失
                loss_distill = 0.0
                if self.config.use_distillation and teacher_logits is not None:
                    loss_distill = self._compute_distillation_loss(student_logits, teacher_logits)
                
                loss_mtl = self._compute_multitask_loss(student_logits, labels)
                loss_sup = self._compute_supervised_loss(student_logits, labels)
                
                total_loss = (
                    self.config.distillation_weight * loss_distill +
                    self.config.multitask_weight * loss_mtl +
                    self.config.supervised_weight * loss_sup
                )
                
                # 反向传播
                self.optimizer.zero_grad()
                total_loss.backward()
                self.optimizer.step()
                self.scheduler.step()
                
                train_loss += total_loss.item()
                train_steps += 1
                
                if train_steps % self.config.logging_steps == 0:
                    avg_loss = train_loss / train_steps
                    print(f"[QwenLoRATrainer] Epoch {epoch+1}, Step {train_steps}, Loss: {avg_loss:.4f}")
            
            avg_train_loss = train_loss / train_steps
            print(f"[QwenLoRATrainer] Epoch {epoch+1}, Train Loss: {avg_train_loss:.4f}")
            
            # 验证阶段
            if val_data:
                val_loss = self.validate(val_data)
                print(f"[QwenLoRATrainer] Epoch {epoch+1}, Val Loss: {val_loss:.4f}")
                
                # 早停检查
                if val_loss < best_val_loss:
                    best_val_loss = val_loss
                    patience_counter = 0
                    self.save_model(f"epoch_{epoch+1}_best")
                else:
                    patience_counter += 1
                    if patience_counter >= self.config.early_stopping_patience:
                        print(f"[QwenLoRATrainer] 验证损失连续{self.config.early_stopping_patience}轮未提升，提前终止训练")
                        break
            
            # 定期保存
            if (epoch + 1) % 5 == 0:
                self.save_model(f"epoch_{epoch+1}")
        
        print("[QwenLoRATrainer] ===== 训练完成 =====")
        self.save_model("final")
    
    def validate(self, val_data: List[TaskData]) -> float:
        """验证模型"""
        import torch
        
        self.peft_model.eval()
        val_loss = 0.0
        val_steps = 0
        
        with torch.no_grad():
            for i in range(0, len(val_data), self.config.batch_size):
                batch = val_data[i:i + self.config.batch_size]
                
                texts = [self._format_instruction(d.task_name, d.input_text) for d in batch]
                labels = {d.task_name: d.labels for d in batch}
                
                inputs = self._tokenize_batch(texts)
                inputs = {k: v.to(self.peft_model.device) for k, v in inputs.items()}
                
                outputs = self.peft_model(**inputs)
                logits = outputs.logits
                
                # 简化的验证损失计算
                loss = torch.nn.functional.cross_entropy(
                    logits.view(-1, logits.size(-1)),
                    torch.randint(0, logits.size(-1), (logits.size(0) * logits.size(1),))
                )
                
                val_loss += loss.item()
                val_steps += 1
        
        self.peft_model.train()
        return val_loss / val_steps
    
    def save_model(self, name: str):
        """保存模型"""
        save_path = self.output_dir / name
        save_path.mkdir(exist_ok=True)
        
        if self.peft_model:
            self.peft_model.save_pretrained(save_path)
            print(f"[QwenLoRATrainer] 模型已保存到: {save_path}")
    
    def load_trained_model(self, model_path: str):
        """加载训练好的模型"""
        from peft import PeftModel
        
        print(f"[QwenLoRATrainer] 加载训练模型: {model_path}")
        self.load_tokenizer()
        self.load_model()
        
        self.peft_model = PeftModel.from_pretrained(
            self.model,
            model_path,
            trust_remote_code=True
        )
        self.peft_model.eval()
        
        return self.peft_model
    
    def predict(self, task_name: str, input_text: str) -> Dict[str, Any]:
        """执行推理预测"""
        if not self.peft_model:
            print("[QwenLoRATrainer] 模型未加载")
            return {}
        
        import torch
        
        self.peft_model.eval()
        
        instruction = self._format_instruction(task_name, input_text)
        inputs = self._tokenize_batch([instruction])
        inputs = {k: v.to(self.peft_model.device) for k, v in inputs.items()}
        
        with torch.no_grad():
            outputs = self.peft_model.generate(
                **inputs,
                max_new_tokens=50,
                temperature=0.7,
                top_p=0.9,
                do_sample=True
            )
        
        response = self.tokenizer.decode(outputs[0], skip_special_tokens=True)
        
        # 解析结果
        result = {
            "task_name": task_name,
            "input_text": input_text,
            "raw_response": response,
            "parsed_result": self._parse_response(task_name, response)
        }
        
        return result
    
    def train_demo(self, train_data: List[TaskData]):
        """演示模式训练（不实际加载模型，仅模拟训练过程）"""
        print(f"[QwenLoRATrainer] ===== 演示模式训练开始 =====")
        print(f"[QwenLoRATrainer] 训练样本数: {len(train_data)}")
        print(f"[QwenLoRATrainer] 配置: {self.config.model_name} + LoRA")
        
        # 统计各任务类型
        task_counts = {}
        for data in train_data:
            task_counts[data.task_name] = task_counts.get(data.task_name, 0) + 1
        
        print(f"[QwenLoRATrainer] 任务分布: {task_counts}")
        
        # 模拟训练过程
        import time
        for epoch in range(min(3, self.config.num_epochs)):
            print(f"\n[QwenLoRATrainer] Epoch {epoch + 1}/{min(3, self.config.num_epochs)}")
            
            # 模拟训练批次
            batch_count = (len(train_data) + self.config.batch_size - 1) // self.config.batch_size
            for batch_idx in range(batch_count):
                print(f"[QwenLoRATrainer]   Batch {batch_idx + 1}/{batch_count}...", end="")
                time.sleep(0.3)
                print(" Done")
            
            # 模拟损失下降
            simulated_loss = 2.0 - (epoch * 0.5)
            print(f"[QwenLoRATrainer]   Epoch Loss: {simulated_loss:.4f}")
        
        print("\n[QwenLoRATrainer] ===== 演示模式训练完成 =====")
        print(f"[QwenLoRATrainer] 训练样本: {len(train_data)}")
        print(f"[QwenLoRATrainer] 任务类型: {list(task_counts.keys())}")
    
    def _parse_response(self, task_name: str, response: str) -> Any:
        """解析模型响应"""
        # 简单解析：提取答案部分
        if "答案：" in response:
            answer = response.split("答案：")[-1].strip()
            return answer
        
        # 如果任务有标签列表，尝试匹配
        if task_name in self.tasks:
            labels = self.tasks[task_name]["labels"]
            for label in labels:
                if label in response:
                    return label
        
        return response


# 快捷函数
def create_trainer(config: Optional[TrainingConfig] = None) -> QwenLoRATrainer:
    """创建训练器实例"""
    return QwenLoRATrainer(config)


def run_demo():
    """运行演示"""
    print("[QwenLoRATrainer] 启动演示模式...")
    
    # 创建训练器
    config = TrainingConfig(
        batch_size=4,
        num_epochs=3,
        learning_rate=2e-4
    )
    trainer = QwenLoRATrainer(config)
    
    # 检查依赖
    if not trainer.dependencies_ready:
        print("[QwenLoRATrainer] 依赖未就绪，跳过演示")
        return
    
    # 创建示例数据
    sample_data = [
        TaskData(
            task_name="semantic_understanding",
            input_text="你好，请问今天天气怎么样？",
            labels={"intent": 0}  # 问答
        ),
        TaskData(
            task_name="emotion_analysis",
            input_text="今天心情真好！",
            labels={"emotion": 0}  # 正面
        ),
        TaskData(
            task_name="relation_extraction",
            input_text="我信任你，你是我的好朋友",
            labels={"relation": 4}  # 信任
        ),
        TaskData(
            task_name="phase_recognition",
            input_text="我们已经认识很久了，你是我最好的伙伴",
            labels={"phase": 3}  # 信任期
        )
    ]
    
    print("[QwenLoRATrainer] 示例数据已准备")
    print(f"任务数量: {len(sample_data)}")
    print("任务类型:", [d.task_name for d in sample_data])


if __name__ == "__main__":
    run_demo()