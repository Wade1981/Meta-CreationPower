"""
原生+高级混合模式路由器
"""
from enum import Enum
from typing import Optional, Dict, Any
import logging
import os

logger = logging.getLogger(__name__)


class ModeStrategy(Enum):
    """模式策略枚举"""
    AUTO = "auto"
    NATIVE_ONLY = "native"
    ADVANCED_ONLY = "advanced"
    HYBRID = "hybrid"
    FALLBACK = "fallback"


class HybridRouter:
    """
    智能路由器，管理原生和高级两种模式的协同
    """
    
    def __init__(self, strategy: ModeStrategy = ModeStrategy.AUTO):
        self.strategy = strategy
        self.native_model = None
        self.advanced_model = None
        self.native_loaded = False
        self.advanced_loaded = False
        self.fallback_enabled = True
        self.request_stats = {
            "native_requests": 0,
            "advanced_requests": 0,
            "fallback_count": 0
        }
        self._has_advanced = self._check_advanced_available()
    
    def _check_advanced_available(self) -> bool:
        """检查高级模式依赖是否可用"""
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer
            return True
        except ImportError:
            logger.info("高级模式依赖未安装，将使用原生模式")
            return False
    
    def check_resources(self) -> Dict[str, Any]:
        """检查系统资源"""
        try:
            import psutil
            memory = psutil.virtual_memory()
            available_gb = memory.available / (1024 ** 3)
        except (ImportError, Exception):
            available_gb = 4.0
        
        # 检查GPU
        gpu_available = False
        if self._has_advanced:
            try:
                import torch
                gpu_available = torch.cuda.is_available()
            except:
                pass
        
        return {
            "memory_available_gb": available_gb,
            "gpu_available": gpu_available,
            "can_run_advanced": available_gb >= 4 and self._has_advanced
        }
    
    def load_models(self, native_only: bool = False):
        """加载模型"""
        from .model import ELRSELLM
        
        # 加载原生模式（总是可用）
        logger.info("加载原生模式...")
        self.native_model = ELRSELLM(device="cpu", mode="native")
        self.native_model.load()
        self.native_loaded = True
        
        # 加载高级模式（如果需要且可用）
        if not native_only and self._has_advanced and self.strategy in [
            ModeStrategy.ADVANCED_ONLY, ModeStrategy.HYBRID, ModeStrategy.FALLBACK, ModeStrategy.AUTO
        ]:
            try:
                logger.info("加载高级模式...")
                self.advanced_model = ELRSELLM(device="cpu", mode="advanced")
                self.advanced_model.load()
                self.advanced_loaded = True
                logger.info("高级模式加载成功")
            except Exception as e:
                logger.error(f"高级模式加载失败: {e}")
                if self.fallback_enabled:
                    logger.info("将使用原生模式作为备份")
    
    def select_model_for_request(self, request_data: Dict) -> Any:
        """根据请求选择合适的模型"""
        resources = self.check_resources()
        
        # 策略：仅原生
        if self.strategy == ModeStrategy.NATIVE_ONLY:
            self.request_stats["native_requests"] += 1
            return self.native_model
        
        # 策略：仅高级
        if self.strategy == ModeStrategy.ADVANCED_ONLY and self.advanced_loaded:
            self.request_stats["advanced_requests"] += 1
            return self.advanced_model
        
        # 策略：自动选择
        if self.strategy == ModeStrategy.AUTO:
            # 分析请求复杂度
            complexity = self._analyze_complexity(request_data)
            
            # 资源检查
            if resources["can_run_advanced"] and self.advanced_loaded and complexity in ["high", "critical"]:
                self.request_stats["advanced_requests"] += 1
                return self.advanced_model
            else:
                self.request_stats["native_requests"] += 1
                return self.native_model
        
        # 策略：备份模式（先试高级，失败用原生）
        if self.strategy == ModeStrategy.FALLBACK:
            if self.advanced_loaded:
                try:
                    self.request_stats["advanced_requests"] += 1
                    return self.advanced_model
                except:
                    pass
            
            self.request_stats["native_requests"] += 1
            self.request_stats["fallback_count"] += 1
            return self.native_model
        
        # 默认：原生模式
        self.request_stats["native_requests"] += 1
        return self.native_model
    
    def _analyze_complexity(self, request_data: Dict) -> str:
        """分析请求复杂度"""
        prompt = request_data.get("prompt", "")
        max_length = request_data.get("max_length", 100)
        
        # 简单规则判断复杂度
        if max_length > 500 or len(str(prompt)) > 500:
            return "critical"
        if max_length > 200 or len(str(prompt)) > 200:
            return "high"
        if max_length > 100 or len(str(prompt)) > 100:
            return "medium"
        return "low"
    
    def generate(self, prompt: str, **kwargs):
        """生成文本（自动选择模型）"""
        model = self.select_model_for_request({
            "prompt": prompt,
            **kwargs
        })
        return model.generate(prompt, **kwargs)
    
    def chat(self, messages: list, **kwargs):
        """对话（自动选择模型）"""
        model = self.select_model_for_request({
            "prompt": str(messages),
            **kwargs
        })
        return model.chat(messages, **kwargs)
    
    def get_stats(self) -> Dict:
        """获取统计信息"""
        return {
            "strategy": self.strategy.value,
            "native_loaded": self.native_loaded,
            "advanced_loaded": self.advanced_loaded,
            "has_advanced_dependencies": self._has_advanced,
            "stats": self.request_stats,
            "resources": self.check_resources()
        }
    
    def unload(self):
        """卸载所有模型"""
        if self.native_model:
            self.native_model.unload()
            self.native_model = None
            self.native_loaded = False
        
        if self.advanced_model:
            self.advanced_model.unload()
            self.advanced_model = None
            self.advanced_loaded = False
        
        logger.info("所有模型已卸载")
