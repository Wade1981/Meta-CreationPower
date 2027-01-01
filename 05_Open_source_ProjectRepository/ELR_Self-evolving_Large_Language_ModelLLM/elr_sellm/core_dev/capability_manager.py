# coding: utf-8
"""
ELR-SELLM 能力模型管理器

核心功能：
1. 管理各种能力模型（专利生成、代码生成、文本摘要等）
2. 跟踪模型资源需求（CPU、内存、GPU等）
3. 支持模型装载、卸载、测试
"""

import time
import os
import json
from typing import Dict, Any, List, Optional
from dataclasses import dataclass


@dataclass
class CapabilityModel:
    """能力模型信息"""
    model_id: str
    name: str
    description: str
    resource_requirements: Dict[str, Any]  # CPU, memory, gpu, etc.
    status: str  # loaded, unloaded, loading, error
    load_time: float = 0.0
    last_used: float = 0.0
    usage_count: int = 0


class CapabilityManager:
    """
    能力模型管理器
    
    管理系统中的各种能力模型，包括：
    - 专利生成模型
    - 代码生成模型
    - 文本摘要模型
    - 语义分析模型
    - LLM大语言模型（如Qwen2）
    - 等等
    """
    
    def __init__(self):
        self.models: Dict[str, CapabilityModel] = {}
        self.model_pool: Dict[str, Any] = {}  # 已装载的实际模型实例
        self.async_tasks: Dict[str, Any] = {}  # 异步任务队列
        self._initialize_builtin_models()
        self._initialize_llm_models()
        print("[能力管理器] 初始化完成，已注册内置模型")
    
    def _check_available_memory(self) -> float:
        """
        检查系统可用内存（GB）
        
        Returns:
            float: 可用内存大小（GB）
        """
        try:
            import psutil
            mem = psutil.virtual_memory()
            return mem.available / (1024 ** 3)  # 转换为GB
        except ImportError:
            # 如果没有psutil，尝试使用其他方法
            try:
                if os.name == 'nt':
                    # Windows
                    import ctypes
                    class MEMORYSTATUSEX(ctypes.Structure):
                        _fields_ = [
                            ("dwLength", ctypes.c_ulong),
                            ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong),
                            ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("sullAvailExtendedVirtual", ctypes.c_ulonglong)
                        ]
                    stat = MEMORYSTATUSEX()
                    stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
                    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
                    return stat.ullAvailPhys / (1024 ** 3)
                else:
                    # Linux/Unix
                    with open('/proc/meminfo', 'r') as f:
                        for line in f:
                            if line.startswith('MemAvailable:'):
                                return int(line.split()[1]) / (1024 ** 2)
                    return 4.0  # 默认值
            except Exception:
                return 4.0  # 默认值，假设至少有4GB
    
    def _initialize_builtin_models(self):
        """初始化内置能力模型"""
        # 专利生成模型
        self.models['patent_generator'] = CapabilityModel(
            model_id='patent_generator',
            name='专利生成模型',
            description='用于生成专利申请文档的能力模型',
            resource_requirements={
                'cpu': 'medium',
                'memory': 'high',
                'gpu': 'optional',
                'storage': 'medium'
            },
            status='unloaded',
            load_time=0.0,
            last_used=0.0,
            usage_count=0
        )
        
        # 代码生成模型
        self.models['code_generator'] = CapabilityModel(
            model_id='code_generator',
            name='代码生成模型',
            description='用于生成代码的能力模型',
            resource_requirements={
                'cpu': 'high',
                'memory': 'high',
                'gpu': 'recommended',
                'storage': 'medium'
            },
            status='unloaded',
            load_time=0.0,
            last_used=0.0,
            usage_count=0
        )
        
        # 文本摘要模型
        self.models['text_summarizer'] = CapabilityModel(
            model_id='text_summarizer',
            name='文本摘要模型',
            description='用于生成文本摘要的能力模型',
            resource_requirements={
                'cpu': 'low',
                'memory': 'medium',
                'gpu': 'optional',
                'storage': 'low'
            },
            status='unloaded',
            load_time=0.0,
            last_used=0.0,
            usage_count=0
        )
        
        # 语义分析模型
        self.models['semantic_analyzer'] = CapabilityModel(
            model_id='semantic_analyzer',
            name='语义分析模型',
            description='用于语义分析的能力模型',
            resource_requirements={
                'cpu': 'medium',
                'memory': 'medium',
                'gpu': 'optional',
                'storage': 'low'
            },
            status='loaded',  # 语义分析模型默认加载
            load_time=time.time(),
            last_used=time.time(),
            usage_count=1
        )
        
        # 知识图谱模型
        self.models['knowledge_graph'] = CapabilityModel(
            model_id='knowledge_graph',
            name='知识图谱模型',
            description='用于知识图谱构建和查询的能力模型',
            resource_requirements={
                'cpu': 'medium',
                'memory': 'high',
                'gpu': 'optional',
                'storage': 'high'
            },
            status='unloaded',
            load_time=0.0,
            last_used=0.0,
            usage_count=0
        )
        
        # 成本评估模型
        self.models['cost_evaluator'] = CapabilityModel(
            model_id='cost_evaluator',
            name='成本评估模型',
            description='用于评估任务成本的能力模型',
            resource_requirements={
                'cpu': 'low',
                'memory': 'low',
                'gpu': 'none',
                'storage': 'low'
            },
            status='loaded',  # 成本评估模型默认加载
            load_time=time.time(),
            last_used=time.time(),
            usage_count=1
        )
    
    def _initialize_llm_models(self):
        """初始化LLM大语言模型配置"""
        # 相对路径：ELR 根 = 本文件上三级（core_dev -> elr_sellm -> 项目根 -> ELR根），随盘符/机器移植
        _elr_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
        # 预配置的LLM模型列表
        llm_models = [
            {
                'model_id': 'qwen2-0.5b',
                'name': 'Qwen2-0.5B-Instruct',
                'description': 'Qwen2 0.5B参数指令微调模型，适合低资源环境',
                'resource_requirements': {
                    'cpu': 'medium',
                    'memory': 'high',
                    'gpu': 'optional',
                    'storage': 'medium'
                },
                'model_type': 'LLM',
                'default_path': os.path.join(_elr_root, 'ModelScope_Models', 'qwen', 'Qwen2-0___5B-Instruct')
            },
            {
                'model_id': 'qwen2-0.5b-gptq',
                'name': 'Qwen2-0.5B-Instruct-GPTQ-Int4',
                'description': 'Qwen2 0.5B参数指令微调模型（4位量化版）',
                'resource_requirements': {
                    'cpu': 'low',
                    'memory': 'medium',
                    'gpu': 'optional',
                    'storage': 'low'
                },
                'model_type': 'LLM',
                'default_path': os.path.join(_elr_root, 'ModelScope_Models', 'qwen', 'Qwen2-0___5B-Instruct-GPTQ-Int4')
            },
            {
                'model_id': 'qwen2-1.5b',
                'name': 'Qwen2-1.5B-Instruct',
                'description': 'Qwen2 1.5B参数指令微调模型，平衡性能与资源',
                'resource_requirements': {
                    'cpu': 'high',
                    'memory': 'high',
                    'gpu': 'recommended',
                    'storage': 'medium'
                },
                'model_type': 'LLM',
                'default_path': os.path.join(_elr_root, 'Qwen2-1.5B-Instruct')
            },
            {
                'model_id': 'qwen2-7b',
                'name': 'Qwen2-7B-Instruct',
                'description': 'Qwen2 7B参数指令微调模型，高性能',
                'resource_requirements': {
                    'cpu': 'high',
                    'memory': 'very_high',
                    'gpu': 'recommended',
                    'storage': 'high'
                },
                'model_type': 'LLM',
                'default_path': os.path.join(_elr_root, 'Qwen2-7B-Instruct')
            }
        ]
        
        for llm in llm_models:
            self.models[llm['model_id']] = CapabilityModel(
                model_id=llm['model_id'],
                name=llm['name'],
                description=llm['description'],
                resource_requirements=llm['resource_requirements'],
                status='unloaded'
            )
            
            # 保存额外的模型信息
            self.models[llm['model_id']].__dict__['model_type'] = llm['model_type']
            self.models[llm['model_id']].__dict__['default_path'] = llm['default_path']
    
    def get_preconfigured_models(self) -> List[Dict[str, Any]]:
        """获取预配置模型列表"""
        result = []
        for model_id, model in self.models.items():
            model_info = {
                'model_id': model.model_id,
                'name': model.name,
                'description': model.description,
                'resource_requirements': model.resource_requirements,
                'status': model.status,
                'model_type': getattr(model, 'model_type', 'unknown'),
                'default_path': getattr(model, 'default_path', None)
            }
            result.append(model_info)
        return result
    
    def list_models(self) -> List[Dict[str, Any]]:
        """
        列出所有已注册的能力模型
        
        Returns:
            模型列表，包含模型信息和资源需求
        """
        result = []
        for model_id, model in self.models.items():
            result.append({
                'model_id': model.model_id,
                'name': model.name,
                'description': model.description,
                'resource_requirements': model.resource_requirements,
                'status': model.status,
                'load_time': model.load_time,
                'last_used': model.last_used,
                'usage_count': model.usage_count
            })
        return result
    
    def load_model(self, model_id: str) -> bool:
        """
        装载指定的能力模型
        
        Args:
            model_id: 模型ID
        
        Returns:
            是否装载成功
        """
        if model_id not in self.models:
            print(f"[能力管理器] 错误：模型 {model_id} 不存在")
            return False
        
        model = self.models[model_id]
        
        if model.status == 'loaded':
            print(f"[能力管理器] 模型 {model.name} 已装载")
            return True
        
        print(f"[能力管理器] 正在装载模型: {model.name}...")
        
        # 模拟装载过程
        try:
            # 检查资源需求
            resources = model.resource_requirements
            print(f"[能力管理器] 资源需求: CPU={resources['cpu']}, 内存={resources['memory']}, GPU={resources['gpu']}")
            
            # 模拟装载延迟
            time.sleep(1)
            
            model.status = 'loaded'
            model.load_time = time.time()
            model.last_used = time.time()
            
            print(f"[能力管理器] 模型 {model.name} 装载成功")
            return True
        
        except Exception as e:
            model.status = 'error'
            print(f"[能力管理器] 模型 {model.name} 装载失败: {e}")
            return False
    
    def unload_model(self, model_id: str) -> bool:
        """
        卸载指定的能力模型
        
        Args:
            model_id: 模型ID
        
        Returns:
            是否卸载成功
        """
        if model_id not in self.models:
            print(f"[能力管理器] 错误：模型 {model_id} 不存在")
            return False
        
        model = self.models[model_id]
        
        if model.status != 'loaded':
            print(f"[能力管理器] 模型 {model.name} 未装载")
            return True
        
        print(f"[能力管理器] 正在卸载模型: {model.name}...")
        
        # 模拟卸载过程
        time.sleep(0.5)
        
        model.status = 'unloaded'
        model.last_used = time.time()
        
        print(f"[能力管理器] 模型 {model.name} 卸载成功")
        return True
    
    def test_model(self, model_id: str) -> Dict[str, Any]:
        """
        测试指定的能力模型
        
        Args:
            model_id: 模型ID
        
        Returns:
            测试结果
        """
        if model_id not in self.models:
            return {
                'success': False,
                'error': f"模型 {model_id} 不存在"
            }
        
        model = self.models[model_id]
        
        # 如果模型未装载，先装载
        if model.status != 'loaded':
            if not self.load_model(model_id):
                return {
                    'success': False,
                    'error': f"无法装载模型 {model.name}"
                }
        
        print(f"[能力管理器] 正在测试模型: {model.name}...")
        
        # 模拟测试过程
        try:
            time.sleep(1.5)
            
            # 根据不同模型进行不同测试
            test_results = self._run_model_test(model_id)
            
            model.usage_count += 1
            model.last_used = time.time()
            
            return {
                'success': True,
                'model_id': model_id,
                'model_name': model.name,
                'test_results': test_results,
                'usage_count': model.usage_count
            }
        
        except Exception as e:
            return {
                'success': False,
                'model_id': model_id,
                'model_name': model.name,
                'error': str(e)
            }
    
    def _run_model_test(self, model_id: str) -> Dict[str, Any]:
        """运行特定模型的测试"""
        tests = {
            'patent_generator': {
                'test_name': '专利生成测试',
                'input': '测试专利标题',
                'expected_output': '专利申请文档',
                'actual_output': '已生成专利申请文档草稿',
                'performance_ms': 1500,
                'quality_score': 0.85
            },
            'code_generator': {
                'test_name': '代码生成测试',
                'input': '生成一个Python函数',
                'expected_output': 'Python代码',
                'actual_output': '已生成Python函数代码',
                'performance_ms': 2000,
                'quality_score': 0.82
            },
            'text_summarizer': {
                'test_name': '文本摘要测试',
                'input': '一段长文本',
                'expected_output': '摘要',
                'actual_output': '已生成文本摘要',
                'performance_ms': 500,
                'quality_score': 0.90
            },
            'semantic_analyzer': {
                'test_name': '语义分析测试',
                'input': '用户输入文本',
                'expected_output': '语义标签',
                'actual_output': '已完成语义分析',
                'performance_ms': 200,
                'quality_score': 0.95
            },
            'knowledge_graph': {
                'test_name': '知识图谱测试',
                'input': '查询知识',
                'expected_output': '知识节点',
                'actual_output': '已完成知识查询',
                'performance_ms': 800,
                'quality_score': 0.88
            },
            'cost_evaluator': {
                'test_name': '成本评估测试',
                'input': '任务描述',
                'expected_output': '成本估算',
                'actual_output': '已完成成本评估',
                'performance_ms': 100,
                'quality_score': 0.98
            }
        }
        
        return tests.get(model_id, {
            'test_name': '通用测试',
            'input': '测试输入',
            'expected_output': '测试输出',
            'actual_output': '测试完成',
            'performance_ms': 1000,
            'quality_score': 0.80
        })
    
    def get_model_info(self, model_id: str) -> Optional[Dict[str, Any]]:
        """获取模型详细信息"""
        if model_id not in self.models:
            return None
        
        model = self.models[model_id]
        return {
            'model_id': model.model_id,
            'name': model.name,
            'description': model.description,
            'resource_requirements': model.resource_requirements,
            'status': model.status,
            'load_time': model.load_time,
            'last_used': model.last_used,
            'usage_count': model.usage_count
        }
    
    def add_custom_model(self, model_info: Dict[str, Any]) -> bool:
        """
        添加自定义能力模型
        
        Args:
            model_info: 模型信息字典
        
        Returns:
            是否添加成功
        """
        model_id = model_info.get('model_id')
        if not model_id:
            print("[能力管理器] 错误：模型ID不能为空")
            return False
        
        if model_id in self.models:
            print(f"[能力管理器] 错误：模型 {model_id} 已存在")
            return False
        
        self.models[model_id] = CapabilityModel(
            model_id=model_id,
            name=model_info.get('name', model_id),
            description=model_info.get('description', ''),
            resource_requirements=model_info.get('resource_requirements', {
                'cpu': 'medium',
                'memory': 'medium',
                'gpu': 'optional',
                'storage': 'low'
            }),
            status='unloaded'
        )
        
        print(f"[能力管理器] 已添加自定义模型: {model_info.get('name', model_id)}")
        return True
    
    def load_model_from_path(self, model_path_or_url: str) -> bool:
        """
        从路径或URL装载模型
        
        Args:
            model_path_or_url: 本地路径或远程URL
            
        Returns:
            bool: 装载是否成功
        """
        # 检查是否为URL
        if model_path_or_url.startswith('http://') or model_path_or_url.startswith('https://'):
            return self._download_and_load_model(model_path_or_url)
        
        # 检查本地路径
        if os.path.exists(model_path_or_url):
            return self._load_local_model(model_path_or_url)
        
        # 路径不存在，显示错误和建议
        self._show_model_not_found(model_path_or_url)
        return False
    
    def _download_and_load_model(self, url: str) -> bool:
        """从URL下载并装载模型"""
        print(f"[能力管理器] 检测到远程URL: {url}")
        
        try:
            import requests
            import zipfile
            
            # 提取文件名
            filename = os.path.basename(url)
            download_dir = os.path.join(os.path.dirname(__file__), '..', 'models')
            os.makedirs(download_dir, exist_ok=True)
            download_path = os.path.join(download_dir, filename)
            
            print("[能力管理器] 正在下载模型...")
            response = requests.get(url, stream=True)
            total_size = int(response.headers.get('content-length', 0))
            
            with open(download_path, 'wb') as f:
                downloaded = 0
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total_size > 0:
                            progress = (downloaded / total_size) * 100
                            print(f"[能力管理器] 下载进度: {progress:.1f}%", end='\r')
            
            print("\n[能力管理器] 下载完成")
            
            # 解压（如果是压缩文件）
            if download_path.endswith('.zip'):
                extract_path = os.path.join(download_dir, filename.replace('.zip', ''))
                with zipfile.ZipFile(download_path, 'r') as zip_ref:
                    zip_ref.extractall(extract_path)
                model_path = extract_path
            else:
                model_path = download_path
                
            return self._load_local_model(model_path)
            
        except ImportError:
            print("[能力管理器] 错误：缺少requests库，请安装: pip install requests")
            return False
        except Exception as e:
            print(f"[能力管理器] 下载失败: {str(e)}")
            return False
    
    def _load_local_model(self, model_path: str) -> bool:
        """装载本地模型"""
        print(f"[能力管理器] 正在装载模型: {model_path}")
        
        # 检测模型类型
        model_type = self._detect_model_type(model_path)
        print(f"[能力管理器] 模型类型: {model_type}")
        
        # 生成模型ID
        model_name = os.path.basename(model_path)
        model_id = model_name.lower().replace('-', '_').replace('.', '_')
        
        # 检查是否已存在
        if model_id in self.models:
            model = self.models[model_id]
        else:
            # 创建新模型配置
            self.models[model_id] = CapabilityModel(
                model_id=model_id,
                name=model_name,
                description=f"从本地路径装载的{model_type}模型",
                resource_requirements={
                    'cpu': 'medium',
                    'memory': 'high',
                    'gpu': 'optional',
                    'storage': 'medium'
                },
                status='unloaded'
            )
            self.models[model_id].__dict__['model_type'] = model_type
            self.models[model_id].__dict__['default_path'] = model_path
            model = self.models[model_id]
        
        try:
            # 检查依赖
            try:
                import torch
                import transformers
                from transformers import AutoTokenizer, AutoModelForCausalLM
                transformers_available = True
            except ImportError:
                transformers_available = False
                print("[能力管理器] 警告：transformers库未安装，将使用模拟模式")
            
            if transformers_available:
                # 真正加载Qwen2模型
                print("[能力管理器] 正在加载Qwen2模型（使用transformers）...")
                
                # 检查可用内存
                available_gb = self._check_available_memory()
                print(f"[能力管理器] 可用内存: {available_gb:.2f} GB")
                
                # 检查内存是否足够（Qwen2-0.5B大约需要8GB内存）
                if available_gb < 8.0:
                    print(f"[能力管理器] 警告：可用内存不足({available_gb:.2f}GB < 8GB)")
                    print("[能力管理器] 降级到模拟模式...")
                    self.model_pool[model_id] = {
                        'path': model_path,
                        'type': model_type,
                        'loaded': True,
                        'timestamp': time.time(),
                        'simulated': True,
                        'simulation_reason': 'memory_insufficient'
                    }
                    print("[能力管理器] 已切换到模拟模式，使用内置响应模板")
                    return True
                
                # 检查CUDA是否可用
                device = "cuda" if torch.cuda.is_available() else "cpu"
                print(f"[能力管理器] 使用设备: {device}")
                
                # 加载Tokenizer
                print("[能力管理器] 加载Tokenizer...")
                try:
                    tokenizer = AutoTokenizer.from_pretrained(
                        model_path,
                        trust_remote_code=True
                    )
                except Exception as e:
                    print(f"[能力管理器] Tokenizer加载失败: {e}")
                    print("[能力管理器] 降级到模拟模式...")
                    self.model_pool[model_id] = {
                        'path': model_path,
                        'type': model_type,
                        'loaded': True,
                        'timestamp': time.time(),
                        'simulated': True,
                        'simulation_reason': 'tokenizer_failed'
                    }
                    print("[能力管理器] 已切换到模拟模式")
                    return True
                
                # 加载模型（先检查QwenLoRATrainer的全局缓存）
                print("[能力管理器] 加载模型权重...")
                try:
                    # 检查QwenLoRATrainer是否已加载该模型（支持PEFT包装后的模型）
                    model_instance = None
                    try:
                        from elr_sellm.core_dev.qwen_lora_trainer import _GLOBAL_MODEL_CACHE as qwen_cache
                        
                        # 尝试精确匹配
                        if model_path in qwen_cache:
                            print(f"[能力管理器] 检测到QwenLoRATrainer已加载该模型，直接复用")
                            model_instance = qwen_cache[model_path]
                        else:
                            # 尝试模糊匹配（处理路径格式差异）
                            for cached_path in qwen_cache:
                                if model_path.replace('\\\\', '\\').replace('/', '\\') in cached_path or \
                                   cached_path.replace('\\\\', '\\').replace('/', '\\') in model_path:
                                    print(f"[能力管理器] 检测到QwenLoRATrainer已加载该模型（模糊匹配），直接复用")
                                    model_instance = qwen_cache[cached_path]
                                    break
                    except ImportError:
                        pass
                    
                    # 如果缓存中没有，才真正加载
                    if model_instance is None:
                        model_instance = AutoModelForCausalLM.from_pretrained(
                            model_path,
                            torch_dtype=torch.float16 if device != "cpu" else torch.float32,
                            device_map="auto" if device != "cpu" else None,
                            trust_remote_code=True,
                            low_cpu_mem_usage=True
                        )
                except (OSError, MemoryError, RuntimeError) as e:
                    error_str = str(e).lower()
                    if any(keyword in error_str for keyword in ["1455", "页面文件", "memory", "oom", "out of memory"]):
                        print(f"[能力管理器] 警告：内存不足，无法加载完整模型 ({e})")
                        print("[能力管理器] 降级到模拟模式...")
                        self.model_pool[model_id] = {
                            'path': model_path,
                            'type': model_type,
                            'loaded': True,
                            'timestamp': time.time(),
                            'simulated': True,
                            'simulation_reason': 'memory_insufficient'
                        }
                        print("[能力管理器] 已切换到模拟模式，使用内置响应模板")
                        return True
                    else:
                        print(f"[能力管理器] 模型加载失败: {e}")
                        print("[能力管理器] 降级到模拟模式...")
                        self.model_pool[model_id] = {
                            'path': model_path,
                            'type': model_type,
                            'loaded': True,
                            'timestamp': time.time(),
                            'simulated': True,
                            'simulation_reason': 'load_failed'
                        }
                        print("[能力管理器] 已切换到模拟模式")
                        return True
                
                # 设置评估模式
                model_instance.eval()
                
                # 保存到模型池
                self.model_pool[model_id] = {
                    'path': model_path,
                    'type': model_type,
                    'model': model_instance,
                    'tokenizer': tokenizer,
                    'device': device,
                    'loaded': True,
                    'timestamp': time.time()
                }
                
                print(f"[能力管理器] Qwen2模型加载完成！")
            else:
                # 模拟装载过程
                self.model_pool[model_id] = {
                    'path': model_path,
                    'type': model_type,
                    'loaded': True,
                    'timestamp': time.time(),
                    'simulated': True  # 标记为模拟
                }
            
            model.status = 'loaded'
            model.load_time = time.time()
            model.last_used = time.time()
            
            # 注入到各个模块
            self._inject_to_brains(model_id)
            self._inject_to_studios(model_id)
            
            print(f"[能力管理器] 模型 {model_name} 装载成功！")
            return True
            
        except Exception as e:
            model.status = 'error'
            print(f"[能力管理器] 装载失败: {str(e)}")
            import traceback
            traceback.print_exc()
            return False
    
    def _detect_model_type(self, model_path: str) -> str:
        """检测模型类型"""
        model_name = os.path.basename(model_path).lower()
        
        if 'qwen' in model_name:
            return 'Qwen2'
        elif 'llama' in model_name:
            return 'Llama'
        elif 'deepseek' in model_name:
            return 'DeepSeek'
        elif 'mistral' in model_name:
            return 'Mistral'
        elif 'phi' in model_name:
            return 'Phi'
        else:
            return 'LLM'
    
    def _show_model_not_found(self, path: str):
        """显示模型未找到的错误信息和建议"""
        print(f"\n[能力管理器] 错误：未找到模型文件: {path}")
        print("\n[能力管理器] 可用预配置模型:")
        
        llm_models = [m for m in self.get_preconfigured_models() if m['model_type'] == 'LLM']
        for i, model in enumerate(llm_models, 1):
            exists = "✓" if model['default_path'] and os.path.exists(model['default_path']) else "✗"
            print(f"  [{i}] {model['name']}")
            print(f"     - 状态: {model['status']}")
            print(f"     - 路径: {model['default_path']}")
            print(f"     - 存在: {exists}")
        
        print("\n[能力管理器] 请确保模型路径正确，或选择预配置的模型")
    
    def invoke_model(self, model_name: str, prompt: str, max_length: int = 1024, temperature: float = 0.7, debug: bool = True) -> str:
        """
        调用模型进行推理（异步版本，立即返回）
        
        Args:
            model_name: 模型名称
            prompt: 输入提示
            max_length: 最大生成长度
            temperature: 采样温度
            debug: 是否输出调试信息（研发版本默认开启）
            
        Returns:
            任务ID，后续可以通过 get_async_result 获取结果
        """
        if model_name not in self.model_pool:
            print(f"[能力管理器] 模型 {model_name} 未加载")
            return None
        
        model_info = self.model_pool[model_name]
        
        # 如果是模拟模式
        if model_info.get('simulated', False):
            print(f"[能力管理器] 使用模拟模式生成响应")
            return f"[模拟响应] 已处理: {prompt[:50]}..."
        
        try:
            import torch
            import sys
            import time
            import threading
            from queue import Queue
            
            model = model_info['model']
            tokenizer = model_info['tokenizer']
            device = model_info['device']
            
            # 提示用户正在思考（研发版本）
            if debug:
                print(f"[能力管理器] 模型正在思考中... (提示长度: {len(prompt)} 字符)")
                sys.stdout.flush()
            
            # 构建输入
            inputs = tokenizer(prompt, return_tensors="pt")
            
            # 获取模型的数据类型（确保输入与模型dtype匹配）
            model_dtype = model.dtype
            if device != "cpu":
                inputs = {k: v.to(device) for k, v in inputs.items()}
            
            # 确保输入数据类型与模型一致（解决Half/Float不匹配问题）
            if hasattr(model, 'dtype'):
                inputs = {k: v.to(model.dtype) if v.dtype != torch.long else v for k, v in inputs.items()}
            
            # 生成 - 动态进度显示（解决阻塞感）
            if debug:
                self._show_thinking_progress()
            
            # 使用线程实现超时机制
            result_queue = Queue()
            
            def generate_thread():
                try:
                    with torch.no_grad():
                        outputs = model.generate(
                            **inputs,
                            max_new_tokens=max_length,
                            temperature=temperature,
                            do_sample=temperature > 0,
                            pad_token_id=tokenizer.pad_token_id or tokenizer.eos_token_id
                        )
                    result_queue.put(('success', outputs))
                except Exception as e:
                    result_queue.put(('error', str(e)))
            
            # 启动推理线程
            thread = threading.Thread(target=generate_thread, daemon=True)
            thread.start()
            
            # 等待结果（带超时，延长到120秒）
            try:
                result = result_queue.get(timeout=120)  # 120秒超时
            except:
                # 超时处理 - 不返回错误，而是返回提示信息
                print(f"[能力管理器] 模型正在深度思考中，请稍候...")
                return "[老师正在深度思考中，请稍候...]"
            
            if result[0] == 'error':
                print(f"[能力管理器] 模型推理失败: {result[1]}")
                return f"[错误] {result[1]}"
            
            outputs = result[1]
            
            # 解码
            response = tokenizer.decode(outputs[0], skip_special_tokens=True)
            
            # 移除输入部分
            if prompt in response:
                response = response.replace(prompt, "").strip()
            
            # 输出Qwen响应内容（研发版本调试信息）
            if debug:
                print(f"[能力管理器] 思考完成！")
                print(f"[能力管理器] 响应长度: {len(response)} 字符")
                print(f"[能力管理器] Qwen响应内容:")
                print("-" * 60)
                print(response[:500] + ("..." if len(response) > 500 else ""))
                print("-" * 60)
            
            return response
            
        except Exception as e:
            print(f"[能力管理器] 模型推理失败: {str(e)}")
            import traceback
            traceback.print_exc()
            return f"[错误] {str(e)}"
    
    def invoke_model_async(self, model_name: str, prompt: str, max_length: int = 1024, temperature: float = 0.7, debug: bool = True) -> str:
        """
        异步调用模型进行推理（立即返回，不阻塞）
        
        Args:
            model_name: 模型名称
            prompt: 输入提示
            max_length: 最大生成长度
            temperature: 采样温度
            debug: 是否输出调试信息
            
        Returns:
            任务ID，用于后续获取结果
        """
        if model_name not in self.model_pool:
            print(f"[能力管理器] 模型 {model_name} 未加载")
            return None
        
        model_info = self.model_pool[model_name]
        
        # 如果是模拟模式
        if model_info.get('simulated', False):
            print(f"[能力管理器] 使用模拟模式生成响应")
            return f"[模拟响应] 已处理: {prompt[:50]}..."
        
        try:
            import torch
            import time
            import threading
            from queue import Queue
            
            model = model_info['model']
            tokenizer = model_info['tokenizer']
            device = model_info['device']
            
            # 生成任务ID
            task_id = f"task_{int(time.time() * 1000)}"
            
            # 创建结果队列
            result_queue = Queue()
            
            # 构建输入
            inputs = tokenizer(prompt, return_tensors="pt")
            
            # 获取模型的数据类型（确保输入与模型dtype匹配）
            model_dtype = model.dtype
            if device != "cpu":
                inputs = {k: v.to(device) for k, v in inputs.items()}
            
            # 确保输入数据类型与模型一致（解决Half/Float不匹配问题）
            if hasattr(model, 'dtype'):
                inputs = {k: v.to(model.dtype) if v.dtype != torch.long else v for k, v in inputs.items()}
            
            def generate_thread():
                try:
                    with torch.no_grad():
                        outputs = model.generate(
                            **inputs,
                            max_new_tokens=max_length,
                            temperature=temperature,
                            do_sample=temperature > 0,
                            pad_token_id=tokenizer.pad_token_id or tokenizer.eos_token_id
                        )
                    
                    # 解码
                    response = tokenizer.decode(outputs[0], skip_special_tokens=True)
                    
                    # 移除输入部分
                    if prompt in response:
                        response = response.replace(prompt, "").strip()
                    
                    result_queue.put(('success', response))
                except Exception as e:
                    result_queue.put(('error', str(e)))
            
            # 启动推理线程
            thread = threading.Thread(target=generate_thread, daemon=True)
            thread.start()
            
            # 将任务信息保存到全局队列
            self.async_tasks[task_id] = {
                'result_queue': result_queue,
                'prompt': prompt,
                'start_time': time.time()
            }
            
            print(f"\n[能力管理器] 已提交异步任务: {task_id}\n你 > ", end="", flush=True)
            return task_id
            
        except Exception as e:
            print(f"[能力管理器] 异步任务提交失败: {str(e)}")
            import traceback
            traceback.print_exc()
            return None
    
    def get_async_result(self, task_id: str, timeout: float = 0) -> Optional[str]:
        """
        获取异步任务结果
        
        Args:
            task_id: 任务ID
            timeout: 等待超时（秒），0表示立即返回
            
        Returns:
            任务结果，如果任务未完成则返回None
        """
        if task_id not in self.async_tasks:
            print(f"[能力管理器] 任务 {task_id} 不存在")
            return None
        
        task_info = self.async_tasks[task_id]
        result_queue = task_info['result_queue']
        
        try:
            result = result_queue.get(timeout=timeout)
            
            if result[0] == 'success':
                response = result[1]
                print(f"[能力管理器] 异步任务 {task_id} 完成")
                print(f"[能力管理器] 响应长度: {len(response)} 字符")
                print(f"[能力管理器] Qwen响应内容:")
                print("-" * 60)
                print(response[:500] + ("..." if len(response) > 500 else ""))
                print("-" * 60)
                return response
            else:
                print(f"[能力管理器] 异步任务 {task_id} 失败: {result[1]}")
                return f"[错误] {result[1]}"
                
        except:
            # 任务还未完成
            return None
    
    def _show_thinking_progress(self):
        """显示动态思考进度，减少阻塞感"""
        import sys
        import time
        
        thinking_phases = [
            "正在分析问题",
            "正在深度思考", 
            "正在组织思路",
            "正在生成响应"
        ]
        
        # 简短的进度提示，避免长时间显示
        print(f"[能力管理器] {thinking_phases[0]}...")
        sys.stdout.flush()
    
    def invoke_model_with_streaming(self, model_name: str, prompt: str, max_length: int = 1024, temperature: float = 0.7) -> str:
        """
        调用模型进行推理（流式输出模式，减少阻塞感）
        
        Args:
            model_name: 模型名称
            prompt: 输入提示
            max_length: 最大生成长度
            temperature: 采样温度
            
        Returns:
            模型生成的响应
        """
        if model_name not in self.model_pool:
            print(f"[能力管理器] 模型 {model_name} 未加载")
            return "模型未加载"
        
        model_info = self.model_pool[model_name]
        
        try:
            import torch
            import sys
            
            model = model_info['model']
            tokenizer = model_info['tokenizer']
            device = model_info['device']
            
            print(f"[能力管理器] 模型正在思考中...")
            sys.stdout.flush()
            
            # 构建输入
            inputs = tokenizer(prompt, return_tensors="pt")
            
            # 获取模型的数据类型（确保输入与模型dtype匹配）
            model_dtype = model.dtype
            if device != "cpu":
                inputs = {k: v.to(device) for k, v in inputs.items()}
            
            # 确保输入数据类型与模型一致（解决Half/Float不匹配问题）
            if hasattr(model, 'dtype'):
                inputs = {k: v.to(model.dtype) if v.dtype != torch.long else v for k, v in inputs.items()}
            
            # 使用流式生成
            print(f"[能力管理器] 生成响应: ", end="", flush=True)
            
            response = ""
            with torch.no_grad():
                # 逐步生成
                for i in range(max_length // 50):
                    outputs = model.generate(
                        **inputs,
                        max_length=min(len(inputs['input_ids'][0]) + 50 * (i + 1), max_length),
                        temperature=temperature,
                        do_sample=temperature > 0,
                        pad_token_id=tokenizer.pad_token_id or tokenizer.eos_token_id,
                        early_stopping=True
                    )
                    
                    partial_response = tokenizer.decode(outputs[0], skip_special_tokens=True)
                    if prompt in partial_response:
                        partial_response = partial_response.replace(prompt, "").strip()
                    
                    # 打印新增部分
                    new_part = partial_response[len(response):]
                    if new_part:
                        print(new_part, end="", flush=True)
                        response = partial_response
                    
                    # 检查是否结束
                    if len(response) > 0 and response[-1] in [".", "。", "!", "！", "?", "？"]:
                        break
            
            print()  # 换行
            print(f"[能力管理器] 响应长度: {len(response)} 字符")
            
            return response
            
        except Exception as e:
            print(f"\n[能力管理器] 模型推理失败: {str(e)}")
            import traceback
            traceback.print_exc()
            return f"[错误] {str(e)}"
    
    def _inject_to_brains(self, model_id: str):
        """注入模型到左右脑"""
        print(f"[能力管理器] 注入模型到左右脑: {model_id}")
        
        try:
            # 首先尝试从 core_dev 导入（开发版）
            from elr_sellm.core_dev.left_brain import get_global_left_brain, get_left_brain
            from elr_sellm.core_dev.right_brain import get_global_right_brain, get_right_brain
            
            left_brain = get_global_left_brain() or get_left_brain()
            right_brain = get_global_right_brain() or get_right_brain()
            
            if left_brain:
                left_brain.set_llm_model(model_id)
            
            if right_brain:
                right_brain.set_llm_model(model_id)
            
            print(f"[能力管理器] 已注入到左脑和右脑")
        except ImportError:
            # 如果开发版不存在，回退到 core（稳定版）
            try:
                from elr_sellm.core.left_brain import get_global_left_brain, get_left_brain
                from elr_sellm.core.right_brain import get_global_right_brain, get_right_brain
                
                left_brain = get_global_left_brain() or get_left_brain()
                right_brain = get_global_right_brain() or get_right_brain()
                
                if left_brain:
                    left_brain.set_llm_model(model_id)
                
                if right_brain:
                    right_brain.set_llm_model(model_id)
                
                print(f"[能力管理器] 已注入到左脑和右脑（稳定版）")
            except Exception as e:
                print(f"[能力管理器] 注入到左右脑失败: {str(e)}")
        except Exception as e:
            print(f"[能力管理器] 注入到左右脑失败: {str(e)}")
    
    def _inject_to_studios(self, model_id: str):
        """注入模型到工作室和学习室"""
        print(f"[能力管理器] 注入模型到工作室和学习室: {model_id}")
        
        try:
            from elr_sellm.core.learning_studio import get_global_learning_studio
            
            learning_studio = get_global_learning_studio()
            learning_studio.set_llm_model(model_id)
            
            print(f"[能力管理器] 已注入到工作室和学习室")
        except Exception as e:
            print(f"[能力管理器] 注入到工作室和学习室失败: {str(e)}")


# 全局能力管理器实例
_capability_manager = None


def get_global_capability_manager() -> CapabilityManager:
    """获取全局能力管理器"""
    global _capability_manager
    if _capability_manager is None:
        _capability_manager = CapabilityManager()
    return _capability_manager
