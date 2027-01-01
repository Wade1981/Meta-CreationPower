from typing import List, Dict, Any, Optional, Tuple
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, TrainingArguments, Trainer
from peft import LoraConfig, get_peft_model, TaskType
import logging
import os
from datetime import datetime

logger = logging.getLogger(__name__)

class FineTuner:
    def __init__(self, model_path: Optional[str] = None):
        self.model_path = model_path or "./models/default"
        self.model = None
        self.tokenizer = None
        self.peft_config = None
        self.training_history = []
    
    def prepare_model(self, base_model_name: str = "distilgpt2", use_lora: bool = True) -> bool:
        try:
            logger.info(f"Preparing model: {base_model_name}")
            
            self.tokenizer = AutoTokenizer.from_pretrained(base_model_name)
            if self.tokenizer.pad_token is None:
                self.tokenizer.pad_token = self.tokenizer.eos_token
            
            self.model = AutoModelForCausalLM.from_pretrained(
                base_model_name,
                device_map="auto",
                trust_remote_code=True
            )
            
            if use_lora:
                self.peft_config = LoraConfig(
                    task_type=TaskType.CAUSAL_LM,
                    r=8,
                    lora_alpha=16,
                    target_modules=["q_proj", "v_proj"],
                    lora_dropout=0.05,
                    bias="none",
                    inference_mode=False
                )
                self.model = get_peft_model(self.model, self.peft_config)
                logger.info("LoRA adapter added to model")
            
            logger.info("Model preparation completed")
            return True
            
        except Exception as e:
            logger.error(f"Failed to prepare model: {str(e)}")
            return False
    
    def prepare_dataset(self, feedback_list: List[Dict[str, Any]], prompt_key: str = "prompt", 
                       response_key: str = "response") -> Dict[str, Any]:
        try:
            if not self.tokenizer:
                raise RuntimeError("Model not prepared. Call prepare_model() first.")
            
            texts = []
            for item in feedback_list:
                prompt = item.get(prompt_key, "")
                response = item.get(response_key, "")
                if prompt and response:
                    text = f"Prompt: {prompt}\nResponse: {response}\n"
                    texts.append(text)
            
            encodings = self.tokenizer(
                texts,
                truncation=True,
                padding=True,
                max_length=512,
                return_tensors="pt"
            )
            
            dataset = {
                "input_ids": encodings["input_ids"],
                "attention_mask": encodings["attention_mask"],
                "labels": encodings["input_ids"].clone()
            }
            
            logger.info(f"Prepared dataset with {len(texts)} samples")
            return dataset
            
        except Exception as e:
            logger.error(f"Failed to prepare dataset: {str(e)}")
            raise
    
    def fine_tune(self, dataset: Dict[str, Any], output_dir: str = "./models/adapted",
                  num_epochs: int = 3, batch_size: int = 2, learning_rate: float = 2e-4) -> Dict[str, Any]:
        try:
            if not self.model:
                raise RuntimeError("Model not prepared. Call prepare_model() first.")
            
            logger.info("Starting fine-tuning...")
            
            training_args = TrainingArguments(
                output_dir=output_dir,
                num_train_epochs=num_epochs,
                per_device_train_batch_size=batch_size,
                learning_rate=learning_rate,
                warmup_steps=100,
                logging_steps=10,
                save_steps=100,
                fp16=torch.cuda.is_available(),
                report_to="none"
            )
            
            trainer = Trainer(
                model=self.model,
                args=training_args,
                train_dataset=[dataset],
                data_collator=lambda data: {
                    "input_ids": torch.stack([f["input_ids"] for f in data]),
                    "attention_mask": torch.stack([f["attention_mask"] for f in data]),
                    "labels": torch.stack([f["labels"] for f in data])
                }
            )
            
            trainer.train()
            
            self.model.save_pretrained(output_dir)
            self.tokenizer.save_pretrained(output_dir)
            
            result = {
                "status": "success",
                "output_dir": output_dir,
                "num_epochs": num_epochs,
                "timestamp": datetime.now().isoformat()
            }
            
            self.training_history.append(result)
            logger.info(f"Fine-tuning completed: {result}")
            
            return result
            
        except Exception as e:
            logger.error(f"Fine-tuning failed: {str(e)}")
            return {"status": "error", "error": str(e)}
    
    def load_adapted_model(self, adapted_model_path: str) -> bool:
        try:
            self.model = AutoModelForCausalLM.from_pretrained(
                adapted_model_path,
                device_map="auto",
                trust_remote_code=True
            )
            self.tokenizer = AutoTokenizer.from_pretrained(adapted_model_path)
            logger.info(f"Loaded adapted model from {adapted_model_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to load adapted model: {str(e)}")
            return False
    
    def get_training_history(self) -> List[Dict[str, Any]]:
        return self.training_history
    
    def get_model_info(self) -> Dict[str, Any]:
        if not self.model:
            return {"status": "not_loaded"}
        
        total_params = sum(p.numel() for p in self.model.parameters())
        trainable_params = sum(p.numel() for p in self.model.parameters() if p.requires_grad)
        
        return {
            "total_parameters": total_params,
            "trainable_parameters": trainable_params,
            "trainable_ratio": round(trainable_params / total_params * 100, 2) if total_params > 0 else 0,
            "uses_peft": self.peft_config is not None,
            "peft_config": str(self.peft_config) if self.peft_config else None
        }

class IncrementalFineTuner(FineTuner):
    def __init__(self, model_path: Optional[str] = None):
        super().__init__(model_path)
        self.checkpoint_dir = "./models/checkpoints"
        os.makedirs(self.checkpoint_dir, exist_ok=True)
    
    def incremental_train(self, new_data: List[Dict[str, Any]], 
                         previous_model_path: Optional[str] = None) -> Dict[str, Any]:
        try:
            if previous_model_path:
                self.load_adapted_model(previous_model_path)
            elif not self.model:
                self.prepare_model()
            
            dataset = self.prepare_dataset(new_data)
            
            checkpoint_name = f"checkpoint_{len(self.training_history) + 1}"
            checkpoint_path = os.path.join(self.checkpoint_dir, checkpoint_name)
            
            result = self.fine_tune(
                dataset=dataset,
                output_dir=checkpoint_path,
                num_epochs=1,
                batch_size=2,
                learning_rate=1e-4
            )
            
            result["checkpoint_path"] = checkpoint_path
            result["checkpoint_name"] = checkpoint_name
            
            return result
            
        except Exception as e:
            logger.error(f"Incremental training failed: {str(e)}")
            return {"status": "error", "error": str(e)}
    
    def list_checkpoints(self) -> List[str]:
        try:
            checkpoints = []
            if os.path.exists(self.checkpoint_dir):
                checkpoints = [
                    d for d in os.listdir(self.checkpoint_dir) 
                    if os.path.isdir(os.path.join(self.checkpoint_dir, d))
                ]
            return sorted(checkpoints)
        except Exception as e:
            logger.error(f"Failed to list checkpoints: {str(e)}")
            return []
    
    def rollback_to_checkpoint(self, checkpoint_name: str) -> bool:
        try:
            checkpoint_path = os.path.join(self.checkpoint_dir, checkpoint_name)
            return self.load_adapted_model(checkpoint_path)
        except Exception as e:
            logger.error(f"Failed to rollback to checkpoint: {str(e)}")
            return False
