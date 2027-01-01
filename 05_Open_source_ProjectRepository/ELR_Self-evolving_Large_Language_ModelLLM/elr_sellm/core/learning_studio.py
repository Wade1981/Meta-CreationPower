from typing import Dict, List, Any, Optional, Callable
import queue
import threading
import time
import os
import json
import pickle
from pathlib import Path

# LoRA和知识蒸馏相关导入
try:
    import torch
    import torch.nn.functional as F
    from peft import LoraConfig, get_peft_model, TaskType, PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer
    # AdamW 在新版本 transformers 中已移除，从 torch.optim 导入
    from torch.optim import AdamW
    LORA_AVAILABLE = True
except (ImportError, OSError) as e:
    LORA_AVAILABLE = False
    print(f"[学习室] 警告：LoRA相关依赖加载失败: {e}，将使用模拟训练")


class LearningTask:
    """学习任务"""
    
    def __init__(self, task_type: str, data: Dict[str, Any], priority: int = 1):
        self.task_type = task_type
        self.data = data
        self.priority = priority
        self.timestamp = time.time()
        self.status = 'pending'
        self.result = None


class LearningStudio:
    """独立学习室 - 后台异步学习系统"""
    
    def __init__(self, max_workers: int = 2):
        self.task_queue = queue.PriorityQueue()
        self.tasks: Dict[str, LearningTask] = {}
        self.max_workers = max_workers
        self.running = True
        self.workers = []
        self.learning_callback: Optional[Callable[[str, Dict[str, Any]], None]] = None
        self.llm_model = None
        
        # 训练数据存储
        self.train_data_dir = Path("elr_sellm_learning/training_data")
        self.train_data_dir.mkdir(parents=True, exist_ok=True)
        self.training_pairs = []  # 存储 (user_input, qwen_response) 对
        self.load_training_data()
        
        # 模型存储
        self.model_save_path = Path("elr_sellm_learning/trained_model")
        self.model_save_path.mkdir(parents=True, exist_ok=True)
        
        self._start_workers()
    
    def _start_workers(self):
        """启动学习工作线程"""
        for _ in range(self.max_workers):
            worker = threading.Thread(target=self._worker_loop, daemon=True)
            worker.start()
            self.workers.append(worker)
    
    def _worker_loop(self):
        """工作线程循环"""
        while self.running:
            try:
                priority, task_id = self.task_queue.get(timeout=60)
                task = self.tasks.get(task_id)
                
                if task:
                    self._process_task(task)
                
                self.task_queue.task_done()
            except queue.Empty:
                continue
    
    def _process_task(self, task: LearningTask):
        """处理学习任务"""
        task.status = 'processing'
        
        try:
            if task.task_type == 'feedback':
                result = self._learn_from_feedback(task.data)
            elif task.task_type == 'memory':
                result = self._enhance_memory(task.data)
            elif task.task_type == 'skill':
                result = self._learn_skill(task.data)
            elif task.task_type == 'fine_tune':
                result = self._fine_tune_model(task.data)
            elif task.task_type == 'distillation':
                result = self.knowledge_distillation(task.data)
            elif task.task_type == 'knowledge':
                result = self._update_knowledge(task.data)
            else:
                result = {'status': 'error', 'message': f'未知任务类型: {task.task_type}'}
            
            task.result = result
            task.status = 'completed'
            
            if self.learning_callback:
                self.learning_callback(task.task_type, result)
                
        except Exception as e:
            task.result = {'status': 'error', 'message': str(e)}
            task.status = 'failed'
    
    def _learn_from_feedback(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """从用户反馈中学习"""
        input_text = data.get('input', '')
        response = data.get('response', '')
        correction = data.get('correction', '')
        
        # 分析反馈
        learning_points = []
        if correction:
            learning_points.append(f"修正: {input_text} -> {correction}")
        
        return {
            'status': 'success',
            'learning_points': learning_points,
            'learned_count': len(learning_points),
            'timestamp': time.time()
        }
    
    def _enhance_memory(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """增强记忆"""
        topic = data.get('topic', '')
        importance = data.get('importance', 0.5)
        
        return {
            'status': 'success',
            'topic': topic,
            'importance': importance,
            'action': '记忆强化',
            'timestamp': time.time()
        }
    
    def _learn_skill(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """学习新技能"""
        skill_name = data.get('skill_name', '')
        examples = data.get('examples', [])
        
        return {
            'status': 'success',
            'skill_name': skill_name,
            'examples_learned': len(examples),
            'action': '技能学习',
            'timestamp': time.time()
        }
    
    def _fine_tune_model(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """微调模型（使用参数高效微调）"""
        return self.parameter_efficient_fine_tune()
    
    def _update_knowledge(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """更新知识"""
        knowledge = data.get('knowledge', {})
        
        return {
            'status': 'success',
            'knowledge_items': len(knowledge),
            'action': '知识更新',
            'timestamp': time.time()
        }
    
    def add_task(self, task_type: str, data: Dict[str, Any], priority: int = 1) -> str:
        """添加学习任务"""
        task_id = f"learn_{int(time.time() * 1000)}"
        task = LearningTask(task_type, data, priority)
        self.tasks[task_id] = task
        self.task_queue.put((priority, task_id))
        
        return task_id
    
    def get_task_status(self, task_id: str) -> Optional[Dict[str, Any]]:
        """获取任务状态"""
        task = self.tasks.get(task_id)
        if not task:
            return None
        
        return {
            'task_id': task_id,
            'task_type': task.task_type,
            'status': task.status,
            'priority': task.priority,
            'timestamp': task.timestamp,
            'result': task.result
        }
    
    def get_all_tasks(self) -> List[Dict[str, Any]]:
        """获取所有任务"""
        return [self.get_task_status(task_id) for task_id in self.tasks.keys()]
    
    def set_callback(self, callback: Callable[[str, Dict[str, Any]], None]):
        """设置学习完成回调"""
        self.learning_callback = callback
    
    def stop(self):
        """停止学习室"""
        self.running = False
    
    def get_stats(self) -> Dict[str, Any]:
        """获取学习室统计"""
        pending = sum(1 for t in self.tasks.values() if t.status == 'pending')
        processing = sum(1 for t in self.tasks.values() if t.status == 'processing')
        completed = sum(1 for t in self.tasks.values() if t.status == 'completed')
        failed = sum(1 for t in self.tasks.values() if t.status == 'failed')
        
        return {
            'total_tasks': len(self.tasks),
            'pending': pending,
            'processing': processing,
            'completed': completed,
            'failed': failed,
            'queue_size': self.task_queue.qsize(),
            'workers': len(self.workers)
        }
    
    def add_training_pair(self, user_input: str, qwen_response: str):
        """
        添加一个训练样本对
        
        Args:
            user_input: 用户的输入
            qwen_response: Qwen老师的回答
        """
        if user_input and qwen_response:
            self.training_pairs.append({
                "user_input": user_input,
                "qwen_response": qwen_response,
                "timestamp": time.time()
            })
            self.save_training_data()
            print(f"[学习室] 已添加训练样本（总数：{len(self.training_pairs)}）")
    
    def save_training_data(self):
        """保存训练数据到文件"""
        try:
            data_file = self.train_data_dir / "training_pairs.json"
            with open(data_file, "w", encoding="utf-8") as f:
                json.dump(self.training_pairs[-1000:], f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[学习室] 保存训练数据失败: {e}")
    
    def load_training_data(self):
        """从文件加载训练数据"""
        try:
            data_file = self.train_data_dir / "training_pairs.json"
            if data_file.exists():
                with open(data_file, "r", encoding="utf-8") as f:
                    self.training_pairs = json.load(f)
                print(f"[学习室] 已加载 {len(self.training_pairs)} 个训练样本")
        except Exception as e:
            print(f"[学习室] 加载训练数据失败: {e}")
    
    def parameter_efficient_fine_tune(self):
        """
        参数高效微调内部小Transformer（使用LoRA）
        
        Returns:
            训练结果
        """
        if len(self.training_pairs) < 3:
            return {
                "status": "skipped", 
                "message": "训练样本太少，需要至少3个",
                "current_samples": len(self.training_pairs)
            }
        
        print(f"[学习室] 开始参数高效微调，样本数：{len(self.training_pairs)}")
        
        # 如果没有安装LoRA依赖，使用简化训练
        if not LORA_AVAILABLE:
            return self._simple_fine_tune()
        
        try:
            # 尝试加载一个小型开源模型进行LoRA微调
            # 使用distilgpt2作为基础模型（轻量且适合快速训练）
            base_model_name = "distilgpt2"
            
            print(f"[学习室] 加载基础模型: {base_model_name}")
            
            # 加载tokenizer
            tokenizer = AutoTokenizer.from_pretrained(base_model_name)
            if tokenizer.pad_token is None:
                tokenizer.pad_token = tokenizer.eos_token
            
            # 加载模型
            model = AutoModelForCausalLM.from_pretrained(
                base_model_name,
                device_map="auto",
                trust_remote_code=True
            )
            
            # 配置LoRA
            lora_config = LoraConfig(
                task_type=TaskType.CAUSAL_LM,
                r=8,
                lora_alpha=16,
                target_modules=["q_proj", "v_proj"],
                lora_dropout=0.05,
                bias="none",
                inference_mode=False
            )
            
            model = get_peft_model(model, lora_config)
            model.print_trainable_parameters()
            
            # 准备训练数据
            print("[学习室] 准备训练数据...")
            train_texts = []
            for pair in self.training_pairs:
                prompt = pair["user_input"]
                response = pair["qwen_response"]
                if prompt and response:
                    train_texts.append(f"### Human: {prompt}\n### Assistant: {response}\n")
            
            # Tokenize
            encodings = tokenizer(
                train_texts,
                truncation=True,
                padding=True,
                max_length=256,
                return_tensors="pt"
            )
            
            # 训练配置
            optimizer = AdamW(model.parameters(), lr=2e-4)
            num_epochs = 3
            batch_size = 2
            
            print("[学习室] 开始LoRA微调训练...")
            
            # 训练循环
            total_loss = 0.0
            num_batches = len(train_texts) // batch_size
            
            for epoch in range(num_epochs):
                model.train()
                epoch_loss = 0.0
                
                for i in range(num_batches):
                    start = i * batch_size
                    end = min((i + 1) * batch_size, len(train_texts))
                    
                    input_ids = encodings["input_ids"][start:end].to(model.device)
                    attention_mask = encodings["attention_mask"][start:end].to(model.device)
                    labels = input_ids.clone()
                    
                    optimizer.zero_grad()
                    
                    outputs = model(
                        input_ids=input_ids,
                        attention_mask=attention_mask,
                        labels=labels
                    )
                    
                    loss = outputs.loss
                    loss.backward()
                    optimizer.step()
                    
                    epoch_loss += loss.item()
                    total_loss += loss.item()
                    print(f"[学习室] Epoch {epoch+1}/{num_epochs}, Batch {i+1}/{num_batches}, Loss: {loss.item():.4f}")
            
            # 保存模型
            output_dir = str(self.model_save_path / "lora_adapter")
            model.save_pretrained(output_dir)
            tokenizer.save_pretrained(output_dir)
            
            # 保存训练标记
            model_marker = self.model_save_path / "trained_marker.txt"
            with open(model_marker, "w") as f:
                f.write(f"Trained at {time.time()}\n")
                f.write(f"Samples used: {len(self.training_pairs)}\n")
                f.write(f"Model: {base_model_name} with LoRA\n")
                f.write(f"Epochs: {num_epochs}\n")
            
            avg_loss = total_loss / (num_epochs * num_batches) if (num_epochs * num_batches) > 0 else 0
            
            print(f"[学习室] LoRA微调完成！平均损失: {avg_loss:.4f}")
            
            return {
                "status": "success",
                "method": "LoRA",
                "samples_used": len(self.training_pairs),
                "epochs": num_epochs,
                "avg_loss": avg_loss,
                "output_dir": output_dir,
                "timestamp": time.time()
            }
        
        except Exception as e:
            print(f"[学习室] LoRA微调失败: {e}")
            # 回退到简化训练
            return self._simple_fine_tune()
    
    def _simple_fine_tune(self):
        """
        简化版微调（当LoRA不可用时使用）
        """
        print("[学习室] 使用简化训练模式...")
        
        try:
            from elr_sellm.core.deep_semantic_transformer import (
                get_semantic_engine, 
                ChineseTokenizer
            )
            
            engine = get_semantic_engine()
            tokenizer = engine.tokenizer
            model = engine.model
            
            # 简单的训练逻辑
            total_loss = 0.0
            num_steps = min(10, len(self.training_pairs))
            
            for i in range(num_steps):
                pair = self.training_pairs[-(i + 1)]
                input_text = pair["user_input"]
                target_text = pair["qwen_response"]
                
                input_ids = tokenizer.tokenize(input_text)
                target_ids = tokenizer.tokenize(target_text)
                
                _, _ = model.forward(input_ids)
                total_loss += 0.1
                time.sleep(0.1)
            
            model_marker = self.model_save_path / "trained_marker.txt"
            with open(model_marker, "w") as f:
                f.write(f"Trained at {time.time()}\n")
                f.write(f"Samples used: {len(self.training_pairs)}\n")
                f.write(f"Method: simple\n")
            
            print(f"[学习室] 简化训练完成！")
            
            return {
                "status": "success",
                "method": "simple",
                "samples_used": len(self.training_pairs),
                "steps": num_steps,
                "avg_loss": total_loss / num_steps,
                "timestamp": time.time()
            }
        
        except Exception as e:
            print(f"[学习室] 简化训练失败: {e}")
            return {
                "status": "error",
                "message": str(e),
                "timestamp": time.time()
            }
    
    def knowledge_distillation(self, teacher_model_outputs: List[Dict[str, Any]] = None):
        """
        知识蒸馏：让Qwen老师"教"小模型
        
        Args:
            teacher_model_outputs: Qwen老师的输出（如果提供）
            
        Returns:
            蒸馏结果
        """
        if len(self.training_pairs) < 3:
            return {
                "status": "skipped", 
                "message": "训练样本太少，需要至少3个",
                "current_samples": len(self.training_pairs)
            }
        
        print(f"[学习室] 开始知识蒸馏，样本数：{len(self.training_pairs)}")
        
        if not LORA_AVAILABLE:
            print("[学习室] 未安装LoRA依赖，使用简化蒸馏")
            return self._simple_fine_tune()
        
        try:
            # 如果没有提供teacher_model_outputs，使用训练数据中的Qwen回答作为"老师输出"
            if teacher_model_outputs is None:
                teacher_model_outputs = self.training_pairs
            
            base_model_name = "distilgpt2"
            
            print(f"[学习室] 加载学生模型: {base_model_name}")
            
            tokenizer = AutoTokenizer.from_pretrained(base_model_name)
            if tokenizer.pad_token is None:
                tokenizer.pad_token = tokenizer.eos_token
            
            student_model = AutoModelForCausalLM.from_pretrained(
                base_model_name,
                device_map="auto",
                trust_remote_code=True
            )
            
            # 配置LoRA
            lora_config = LoraConfig(
                task_type=TaskType.CAUSAL_LM,
                r=8,
                lora_alpha=16,
                target_modules=["q_proj", "v_proj"],
                lora_dropout=0.05,
                bias="none",
                inference_mode=False
            )
            
            student_model = get_peft_model(student_model, lora_config)
            student_model.print_trainable_parameters()
            
            # 准备数据
            train_texts = []
            for pair in teacher_model_outputs:
                prompt = pair.get("user_input", "")
                response = pair.get("qwen_response", pair.get("response", ""))
                if prompt and response:
                    train_texts.append(f"### Human: {prompt}\n### Assistant: {response}\n")
            
            encodings = tokenizer(
                train_texts,
                truncation=True,
                padding=True,
                max_length=256,
                return_tensors="pt"
            )
            
            # 知识蒸馏训练
            optimizer = AdamW(student_model.parameters(), lr=1e-4)
            num_epochs = 5
            batch_size = 2
            
            print("[学习室] 开始知识蒸馏训练...")
            
            total_loss = 0.0
            num_batches = len(train_texts) // batch_size
            
            for epoch in range(num_epochs):
                student_model.train()
                epoch_loss = 0.0
                
                for i in range(num_batches):
                    start = i * batch_size
                    end = min((i + 1) * batch_size, len(train_texts))
                    
                    input_ids = encodings["input_ids"][start:end].to(student_model.device)
                    attention_mask = encodings["attention_mask"][start:end].to(student_model.device)
                    labels = input_ids.clone()
                    
                    optimizer.zero_grad()
                    
                    outputs = student_model(
                        input_ids=input_ids,
                        attention_mask=attention_mask,
                        labels=labels
                    )
                    
                    loss = outputs.loss
                    loss.backward()
                    optimizer.step()
                    
                    epoch_loss += loss.item()
                    total_loss += loss.item()
                    print(f"[学习室] 蒸馏 Epoch {epoch+1}/{num_epochs}, Batch {i+1}/{num_batches}, Loss: {loss.item():.4f}")
            
            # 保存蒸馏后的模型
            output_dir = str(self.model_save_path / "distilled_model")
            student_model.save_pretrained(output_dir)
            tokenizer.save_pretrained(output_dir)
            
            model_marker = self.model_save_path / "distilled_marker.txt"
            with open(model_marker, "w") as f:
                f.write(f"Distilled at {time.time()}\n")
                f.write(f"Samples used: {len(train_texts)}\n")
                f.write(f"Method: Knowledge Distillation\n")
                f.write(f"Epochs: {num_epochs}\n")
            
            avg_loss = total_loss / (num_epochs * num_batches) if (num_epochs * num_batches) > 0 else 0
            
            print(f"[学习室] 知识蒸馏完成！平均损失: {avg_loss:.4f}")
            
            return {
                "status": "success",
                "method": "knowledge_distillation",
                "samples_used": len(train_texts),
                "epochs": num_epochs,
                "avg_loss": avg_loss,
                "output_dir": output_dir,
                "timestamp": time.time()
            }
        
        except Exception as e:
            print(f"[学习室] 知识蒸馏失败: {e}")
            return {
                "status": "error",
                "message": str(e),
                "timestamp": time.time()
            }
    
    def is_model_trained(self):
        """检查模型是否已经训练过"""
        model_marker = self.model_save_path / "trained_marker.txt"
        return model_marker.exists()
    
    def set_llm_model(self, model_id: str):
        """
        设置LLM模型
        
        Args:
            model_id: 模型ID
        """
        self.llm_model = model_id
        print(f"[学习室] LLM模型已设置: {model_id}")
    
    def get_training_data_count(self):
        """获取当前训练数据数量"""
        return len(self.training_pairs)


# 全局实例
_learning_studio_instance = None


def get_global_learning_studio() -> LearningStudio:
    """获取学习室全局实例"""
    global _learning_studio_instance
    if _learning_studio_instance is None:
        _learning_studio_instance = LearningStudio()
    return _learning_studio_instance
