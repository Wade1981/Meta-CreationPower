import argparse
import os
import json
import logging
from transformers import AutoModelForCausalLM, AutoTokenizer, Trainer, TrainingArguments
from datasets import Dataset

class DomainTrainer:
    def __init__(self, model_path=None, domain="general"):
        """
        初始化领域训练器
        
        Args:
            model_path (str): 基础模型路径
            domain (str): 领域名称
        """
        self.model_path = model_path
        self.domain = domain
        self.model = None
        self.tokenizer = None
        
        # 配置日志
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
        
        # 加载基础模型
        self.load_model()
    
    def load_model(self):
        """
        加载基础模型和分词器
        """
        try:
            if self.model_path and os.path.exists(self.model_path):
                # 加载自定义模型
                self.logger.info(f"加载基础模型从路径: {self.model_path}")
                self.tokenizer = AutoTokenizer.from_pretrained(self.model_path)
                self.model = AutoModelForCausalLM.from_pretrained(self.model_path)
            else:
                # 使用默认轻量级模型
                self.logger.info("使用默认轻量级模型")
                model_name = "distilgpt2"  # 约 355M 参数
                self.tokenizer = AutoTokenizer.from_pretrained(model_name)
                self.model = AutoModelForCausalLM.from_pretrained(model_name)
            
            self.logger.info("模型加载成功")
        except Exception as e:
            self.logger.error(f"模型加载失败: {str(e)}")
            raise
    
    def load_data(self, data_path):
        """
        加载训练数据
        
        Args:
            data_path (str): 数据文件路径
            
        Returns:
            Dataset: 训练数据集
        """
        try:
            self.logger.info(f"加载数据从路径: {data_path}")
            
            # 读取数据文件
            with open(data_path, 'r', encoding='utf-8') as f:
                data = [json.loads(line) for line in f if line.strip()]
            
            # 准备训练数据
            train_data = []
            for item in data:
                prompt = item.get('prompt', '')
                completion = item.get('completion', '')
                if prompt and completion:
                    # 格式化为模型输入
                    input_text = f"{prompt}\n{completion}"
                    train_data.append({"text": input_text})
            
            # 创建数据集
            dataset = Dataset.from_list(train_data)
            
            # 分词
            def tokenize_function(examples):
                return self.tokenizer(examples["text"], padding="max_length", truncation=True, max_length=512)
            
            tokenized_dataset = dataset.map(tokenize_function, batched=True)
            self.logger.info(f"数据加载完成，共 {len(tokenized_dataset)} 条数据")
            return tokenized_dataset
        except Exception as e:
            self.logger.error(f"数据加载失败: {str(e)}")
            raise
    
    def train(self, train_dataset, output_dir="./model/domain_models"):
        """
        训练模型
        
        Args:
            train_dataset (Dataset): 训练数据集
            output_dir (str): 模型保存路径
        """
        try:
            # 确保输出目录存在
            domain_output_dir = os.path.join(output_dir, self.domain)
            os.makedirs(domain_output_dir, exist_ok=True)
            
            # 配置训练参数
            training_args = TrainingArguments(
                output_dir=domain_output_dir,
                evaluation_strategy="epoch",
                learning_rate=2e-5,
                per_device_train_batch_size=4,
                per_device_eval_batch_size=4,
                num_train_epochs=3,
                weight_decay=0.01,
                save_strategy="epoch",
                load_best_model_at_end=True,
            )
            
            # 创建训练器
            trainer = Trainer(
                model=self.model,
                args=training_args,
                train_dataset=train_dataset,
                eval_dataset=train_dataset.select(range(min(100, len(train_dataset)))),  # 使用部分数据作为验证集
            )
            
            # 开始训练
            self.logger.info(f"开始训练 {self.domain} 领域模型")
            trainer.train()
            
            # 保存模型
            self.model.save_pretrained(domain_output_dir)
            self.tokenizer.save_pretrained(domain_output_dir)
            self.logger.info(f"模型保存成功到: {domain_output_dir}")
            
            # 创建领域模型配置文件
            config = {
                "domain": self.domain,
                "base_model": self.model.config.name_or_path,
                "trained_at": "2026-03-21",
                "dataset_size": len(train_dataset)
            }
            
            with open(os.path.join(domain_output_dir, "domain_config.json"), 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
            
            self.logger.info(f"{self.domain} 领域模型训练完成")
        except Exception as e:
            self.logger.error(f"训练失败: {str(e)}")
            raise
    
    def create_domain_adapter(self, domain_config_path, output_path="./adapter"):
        """
        创建领域适配器
        
        Args:
            domain_config_path (str): 领域配置文件路径
            output_path (str): 适配器保存路径
        """
        try:
            # 读取领域配置
            with open(domain_config_path, 'r', encoding='utf-8') as f:
                domain_config = json.load(f)
            
            # 创建适配器配置
            adapter_config = {
                "domain": domain_config["domain"],
                "model_path": os.path.dirname(domain_config_path),
                "adapter_type": "domain",
                "created_at": "2026-03-21",
                "description": f"{domain_config['domain']} 领域适配器"
            }
            
            # 保存适配器配置
            os.makedirs(output_path, exist_ok=True)
            adapter_file = os.path.join(output_path, f"{domain_config['domain']}_adapter.json")
            
            with open(adapter_file, 'w', encoding='utf-8') as f:
                json.dump(adapter_config, f, ensure_ascii=False, indent=2)
            
            self.logger.info(f"领域适配器创建成功: {adapter_file}")
        except Exception as e:
            self.logger.error(f"创建领域适配器失败: {str(e)}")
            raise

def main():
    parser = argparse.ArgumentParser(description="训练特定领域的硅基伙伴")
    parser.add_argument("--domain", type=str, default="general", help="领域名称")
    parser.add_argument("--data", type=str, required=True, help="训练数据路径")
    parser.add_argument("--model", type=str, default=None, help="基础模型路径")
    parser.add_argument("--output", type=str, default="./model/domain_models", help="模型保存路径")
    
    args = parser.parse_args()
    
    # 创建训练器
    trainer = DomainTrainer(model_path=args.model, domain=args.domain)
    
    # 加载数据
    train_dataset = trainer.load_data(args.data)
    
    # 训练模型
    trainer.train(train_dataset, output_dir=args.output)
    
    # 创建领域适配器
    domain_config_path = os.path.join(args.output, args.domain, "domain_config.json")
    trainer.create_domain_adapter(domain_config_path)

if __name__ == "__main__":
    main()