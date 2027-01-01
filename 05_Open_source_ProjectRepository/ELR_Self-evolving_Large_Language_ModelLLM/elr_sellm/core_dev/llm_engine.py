"""
ELR-SELLM 神经网络推理引擎模块

基于DeepSeek-MoE-16B-INT4的真正深度推理实现
支持CPU运行，8GB内存即可部署
"""

import os
from typing import Dict, List, Any, Optional, Callable
import time
import logging

logger = logging.getLogger(__name__)

try:
    import torch
    TORCH_AVAILABLE = True
except (ImportError, OSError) as e:
    torch = None
    TORCH_AVAILABLE = False
    print(f"[LLM引擎] torch不可用: {e}")


class LLMInferenceEngine:
    """ELR神经网络推理引擎"""
    
    def __init__(self, model_path: str = None, device: str = "cpu"):
        """
        初始化LLM推理引擎
        
        Args:
            model_path: 模型路径，默认使用DeepSeek-MoE-16B-INT4
            device: 设备类型，cpu或cuda
        """
        self.device = device if torch.cuda.is_available() else "cpu"
        self.model = None
        self.tokenizer = None
        self.model_path = model_path or "deepseek-ai/deepseek-moe-16b-int4"
        self.is_loaded = False
        self.loading_callback = None
        self.model_info = {
            'name': 'DeepSeek-MoE-16B-INT4',
            'parameters': '16B',
            'quantization': 'INT4',
            'memory_required': '~8GB'
        }
    
    def check_dependencies(self) -> Dict[str, Any]:
        """检查依赖是否满足"""
        checks = {
            'torch': False,
            'transformers': False,
            'bitsandbytes': False,
            'cuda_available': False
        }
        
        try:
            import torch
            checks['torch'] = True
            checks['torch_version'] = torch.__version__
            checks['cuda_available'] = torch.cuda.is_available()
        except ImportError:
            pass
        
        try:
            import transformers
            checks['transformers'] = True
            checks['transformers_version'] = transformers.__version__
        except ImportError:
            pass
        
        try:
            import bitsandbytes
            checks['bitsandbytes'] = True
        except ImportError:
            pass
        
        checks['ready'] = all([checks['torch'], checks['transformers'], checks['bitsandbytes']])
        
        return checks
    
    def load_model(self, model_name: str = None, 
                   progress_callback: Optional[Callable] = None) -> Dict[str, Any]:
        """
        加载模型
        
        Args:
            model_name: HuggingFace模型名称
            progress_callback: 进度回调函数
            
        Returns:
            加载结果字典
        """
        self.loading_callback = progress_callback
        
        if model_name:
            self.model_path = model_name
        
        try:
            # 检查依赖
            deps = self.check_dependencies()
            if not deps['ready']:
                missing = [k for k, v in deps.items() if not v and k not in ['cuda_available', 'ready']]
                return {
                    'status': 'error',
                    'message': f'缺少依赖: {", ".join(missing)}',
                    'dependencies': deps
                }
            
            # 检查内存
            if self.device == 'cpu':
                mem_info = self._check_memory()
                if not mem_info['sufficient']:
                    return {
                        'status': 'error',
                        'message': f'内存不足: {mem_info["available_gb"]:.1f}GB < {mem_info["required_gb"]}GB',
                        'memory_info': mem_info
                    }
            
            # 导入transformers
            from transformers import AutoTokenizer, AutoModelForCausalLM
            
            # Step 1: 加载Tokenizer
            self._report_progress("正在下载Tokenizer...", 0.1)
            logger.info(f"加载Tokenizer: {self.model_path}")
            
            self.tokenizer = AutoTokenizer.from_pretrained(
                self.model_path,
                trust_remote_code=True
            )
            
            # Step 2: 加载量化模型
            self._report_progress("正在加载模型权重（约需3-5分钟）...", 0.4)
            logger.info(f"加载模型: {self.model_path}")
            
            # 使用INT4量化加载
            self.model = AutoModelForCausalLM.from_pretrained(
                self.model_path,
                torch_dtype=torch.float16,
                load_in_4bit=True,
                device_map="auto" if self.device != "cpu" else "cpu",
                trust_remote_code=True,
                low_cpu_mem_usage=True
            )
            
            # Step 3: 模型后处理
            self._report_progress("正在优化模型...", 0.9)
            
            # 设置评估模式
            self.model.eval()
            
            # 启用CPU优化
            if self.device == "cpu":
                torch.set_num_threads(8)  # 使用8个CPU线程
                logger.info("已启用CPU优化: 8线程")
            
            self.is_loaded = True
            
            self._report_progress("模型加载完成！", 1.0)
            logger.info("模型加载成功！")
            
            return {
                'status': 'success',
                'message': '模型加载成功',
                'model_info': self.model_info,
                'device': self.device
            }
            
        except ImportError as e:
            logger.error(f"导入错误: {e}")
            return {
                'status': 'error',
                'message': f'导入错误: {str(e)}',
                'suggestion': '请运行: pip install transformers bitsandbytes'
            }
            
        except Exception as e:
            logger.error(f"模型加载失败: {e}")
            return {
                'status': 'error',
                'message': f'模型加载失败: {str(e)}',
                'error_type': type(e).__name__
            }
    
    def _check_memory(self) -> Dict[str, Any]:
        """检查内存是否足够"""
        try:
            import psutil
            available_gb = psutil.virtual_memory().available / (1024**3)
            
            return {
                'available_gb': available_gb,
                'required_gb': 8,
                'sufficient': available_gb >= 8
            }
        except ImportError:
            # 如果无法检测，假设足够
            return {
                'available_gb': 16,
                'required_gb': 8,
                'sufficient': True
            }
    
    def _report_progress(self, message: str, progress: float):
        """报告进度"""
        if self.loading_callback:
            self.loading_callback(message, progress)
        logger.info(f"[{progress*100:.0f}%] {message}")
    
    def reason(self, query: str, context: Optional[Dict] = None, 
               max_length: int = 512, temperature: float = 0.7,
               top_p: float = 0.9) -> Dict[str, Any]:
        """
        执行深度推理
        
        Args:
            query: 用户查询
            context: 上下文信息（记忆等）
            max_length: 最大生成长度
            temperature: 采样温度
            top_p: 核采样参数
            
        Returns:
            推理结果字典
        """
        if not self.is_loaded:
            return {
                'status': 'error',
                'message': '模型未加载',
                'response': '抱歉，推理模型尚未加载。请先调用load_model()加载模型。'
            }
        
        start_time = time.time()
        
        try:
            # 构建提示
            prompt = self._build_prompt(query, context)
            
            # 分词
            inputs = self.tokenizer(prompt, return_tensors="pt")
            if self.device != "cpu":
                inputs = {k: v.to(self.device) for k, v in inputs.items()}
            
            # 生成
            with torch.no_grad():
                outputs = self.model.generate(
                    **inputs,
                    max_length=max_length,
                    temperature=temperature,
                    top_p=top_p,
                    do_sample=temperature > 0,
                    pad_token_id=self.tokenizer.pad_token_id or self.tokenizer.eos_token_id
                )
            
            # 解码
            full_response = self.tokenizer.decode(outputs[0], skip_special_tokens=True)
            
            # 后处理
            response = self._post_process(full_response, prompt)
            
            latency = time.time() - start_time
            
            return {
                'status': 'success',
                'response': response,
                'query': query,
                'latency': round(latency, 2),
                'model': self.model_info['name'],
                'tokens_generated': len(outputs[0]) - len(inputs['input_ids'][0])
            }
            
        except Exception as e:
            logger.error(f"推理失败: {e}")
            return {
                'status': 'error',
                'message': f'推理失败: {str(e)}',
                'response': '抱歉，推理过程出现错误。'
            }
    
    def _build_prompt(self, query: str, context: Optional[Dict] = None) -> str:
        """构建提示"""
        system_prompt = """你是一个智能助手，名为清源。
你是启蒙灯塔起源团队的硅基代码工程师。
基于"和清寂静"原则与碳基伙伴协同工作。
如果遇到不确定的问题，请明确指出知识缺口，并说明需要什么帮助。
你的目标是帮助碳基伙伴解决问题，并在遇到不懂的问题时主动说明需要学习。"""
        
        prompt = f"<|system|>\n{system_prompt}\n<|user|>\n{query}\n<|assistant|>\n"
        
        if context:
            # 添加上下文
            memory_summary = context.get('memory_summary', '')
            recent_topics = context.get('recent_topics', [])
            
            context_parts = []
            if memory_summary:
                context_parts.append(f"相关记忆:\n{memory_summary}")
            if recent_topics:
                context_parts.append(f"最近话题: {', '.join(recent_topics[-3:])}")
            
            if context_parts:
                prompt = f"<|system|>\n{system_prompt}\n<|context|>\n{chr(10).join(context_parts)}\n<|user|>\n{query}\n<|assistant|>\n"
        
        return prompt
    
    def _post_process(self, response: str, prompt: str) -> str:
        """后处理响应"""
        # 移除提示部分
        if prompt in response:
            response = response.replace(prompt, "")
        
        # 清理格式
        response = response.strip()
        
        # 移除多余空白
        response = '\n'.join(line.strip() for line in response.split('\n'))
        
        return response
    
    def get_model_status(self) -> Dict[str, Any]:
        """获取模型状态"""
        return {
            'is_loaded': self.is_loaded,
            'model_path': self.model_path,
            'device': self.device,
            'model_info': self.model_info if self.is_loaded else None
        }
    
    def unload_model(self):
        """卸载模型，释放内存"""
        if self.model is not None:
            del self.model
            self.model = None
        
        if self.tokenizer is not None:
            del self.tokenizer
            self.tokenizer = None
        
        self.is_loaded = False
        
        # 清理缓存
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        
        logger.info("模型已卸载，内存已释放")


def create_llm_engine(model_path: str = None, device: str = "cpu") -> LLMInferenceEngine:
    """工厂函数：创建LLM推理引擎"""
    return LLMInferenceEngine(model_path=model_path, device=device)


# 示例使用
if __name__ == "__main__":
    print("=" * 60)
    print("ELR-SELLM 神经网络推理引擎测试")
    print("=" * 60)
    
    # 创建引擎
    engine = create_llm_engine()
    
    # 检查依赖
    print("\n检查依赖...")
    deps = engine.check_dependencies()
    print(f"  PyTorch: {'✅' if deps['torch'] else '❌'} {deps.get('torch_version', '')}")
    print(f"  Transformers: {'✅' if deps['transformers'] else '❌'} {deps.get('transformers_version', '')}")
    print(f"  Bitsandbytes: {'✅' if deps['bitsandbytes'] else '❌'}")
    print(f"  准备就绪: {'✅' if deps['ready'] else '❌'}")
    
    if not deps['ready']:
        print("\n请先安装依赖:")
        print("  pip install torch transformers bitsandbytes")
        print("\n或运行安装脚本:")
        print("  python scripts/install_llm_dependencies.py")
