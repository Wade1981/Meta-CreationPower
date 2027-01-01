import threading
import queue
import time
from typing import List, Dict, Any, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed
from .capability_manager import CapabilityManager


class TaskComplexityAnalyzer:
    """任务复杂度分析器"""
    
    def __init__(self):
        self.complexity_levels = {
            'simple': {'description': '简单问题', 'subtasks': 1, 'required_models': 1},
            'medium': {'description': '中等问题', 'subtasks': 2-3, 'required_models': 2},
            'complex': {'description': '复杂问题', 'subtasks': 4-5, 'required_models': 3},
            'advanced': {'description': '高级问题', 'subtasks': 6-8, 'required_models': 4},
            'expert': {'description': '专家级问题', 'subtasks': 9-12, 'required_models': 5}
        }
    
    def analyze(self, user_input: str, qwen_response: str = "") -> Dict[str, Any]:
        """分析任务复杂度"""
        input_length = len(user_input)
        
        # 基于输入长度和Qwen响应初步判断
        if input_length < 30:
            level = 'simple'
        elif input_length < 80:
            level = 'medium'
        elif input_length < 150:
            level = 'complex'
        elif input_length < 250:
            level = 'advanced'
        else:
            level = 'expert'
        
        # 根据Qwen响应调整
        if qwen_response:
            if '深度思考' in qwen_response or '需要分析' in qwen_response:
                if level != 'expert':
                    level = list(self.complexity_levels.keys())[
                        min(list(self.complexity_levels.keys()).index(level) + 1, 4)
                    ]
        
        return {
            'level': level,
            'description': self.complexity_levels[level]['description'],
            'estimated_subtasks': self.complexity_levels[level]['subtasks'],
            'required_models': self.complexity_levels[level]['required_models']
        }


class TaskSplitter:
    """任务拆分器"""
    
    def split(self, user_input: str, complexity_info: Dict[str, Any]) -> List[str]:
        """根据复杂度拆分任务"""
        level = complexity_info['level']
        subtasks = complexity_info['estimated_subtasks']
        
        split_strategies = {
            'simple': [user_input],
            'medium': self._split_medium(user_input),
            'complex': self._split_complex(user_input),
            'advanced': self._split_advanced(user_input),
            'expert': self._split_expert(user_input)
        }
        
        return split_strategies.get(level, [user_input])
    
    def _split_medium(self, input_text: str) -> List[str]:
        """中等问题拆分 - 拆分为核心问题和补充问题"""
        return [
            f"核心问题：{input_text}",
            f"补充分析：请详细说明关于'{input_text}'的各个方面"
        ]
    
    def _split_complex(self, input_text: str) -> List[str]:
        """复杂问题拆分 - 拆分为背景、分析、解决方案"""
        return [
            f"背景分析：{input_text} - 请分析这个问题的背景和相关信息",
            f"核心分析：{input_text} - 请深入分析问题的核心要点",
            f"解决方案：{input_text} - 请提供可能的解决方案"
        ]
    
    def _split_advanced(self, input_text: str) -> List[str]:
        """高级问题拆分 - 多角度分析"""
        return [
            f"角度1-技术分析：{input_text} - 从技术角度分析",
            f"角度2-业务分析：{input_text} - 从业务角度分析",
            f"角度3-风险评估：{input_text} - 评估潜在风险",
            f"角度4-实施方案：{input_text} - 制定实施计划"
        ]
    
    def _split_expert(self, input_text: str) -> List[str]:
        """专家级问题拆分 - 全面分析"""
        return [
            f"1. 问题定义：{input_text} - 明确问题边界和目标",
            f"2. 现状分析：{input_text} - 分析当前状态",
            f"3. 可行性研究：{input_text} - 评估可行性",
            f"4. 方案设计：{input_text} - 设计解决方案",
            f"5. 实施路径：{input_text} - 制定实施路线"
        ]


class ResultAggregator:
    """结果汇总器"""
    
    def aggregate(self, subtask_results: List[Dict[str, Any]], user_input: str) -> str:
        """汇总子任务结果"""
        if len(subtask_results) == 1:
            return subtask_results[0]['response']
        
        # 按顺序整理结果
        sorted_results = sorted(subtask_results, key=lambda x: x.get('index', 0))
        
        # 构建汇总报告
        report_parts = []
        
        for i, result in enumerate(sorted_results, 1):
            part_title = result.get('title', f"分析部分{i}")
            part_content = result.get('response', '')
            if part_content:
                report_parts.append(f"【{part_title}】\n{part_content}")
        
        # 添加总结
        summary = self._generate_summary(sorted_results, user_input)
        if summary:
            report_parts.insert(0, f"【问题概述】\n{user_input}\n")
            report_parts.append(f"\n【综合总结】\n{summary}")
        
        return "\n\n".join(report_parts)
    
    def _generate_summary(self, results: List[Dict[str, Any]], original_question: str) -> str:
        """生成总结"""
        if len(results) < 2:
            return ""
        
        summaries = []
        for result in results:
            response = result.get('response', '')
            if response:
                # 提取关键信息
                lines = response.strip().split('\n')[:3]
                summaries.extend(lines)
        
        if summaries:
            return f"针对问题「{original_question}」，经过多角度分析，主要结论如下：\n" + \
                   "\n".join([f"* {s}" for s in summaries[:5]])
        return ""


class ParallelThinkingEngine:
    """
    并行思考引擎 - 基于8GB资源限制
    
    资源计算：
    - Qwen2-0.5B FP16: ~2.5GB 内存
    - Qwen2-0.5B FP32: ~5GB 内存
    - GPTQ-Int4: ~1.2GB 内存
    
    8GB内存配置：
    - FP16: 最多2个模型 (2.5GB × 2 = 5GB，剩余3GB用于系统)
    - GPTQ-Int4: 最多4个模型 (1.2GB × 4 = 4.8GB，剩余3.2GB用于系统)
    
    架构设计：
    1. 左脑：语义理解 + 任务规划
    2. 右脑池：多模型并行推理
    3. 结果汇总：整合各模型输出
    """
    
    def __init__(self, capability_manager: CapabilityManager, max_models: int = 2):
        self.capability_manager = capability_manager
        self.task_analyzer = TaskComplexityAnalyzer()
        self.task_splitter = TaskSplitter()
        self.result_aggregator = ResultAggregator()
        
        # 基于8GB内存的模型数量限制
        self.max_models = min(max_models, self._calculate_max_models())
        self.active_models = []
        
        print(f"[并行思考引擎] 初始化完成，最大并行模型数: {self.max_models}")
    
    def _calculate_max_models(self) -> int:
        """根据8GB内存计算最大模型数"""
        # 假设使用GPTQ-Int4量化模型，每个约1.2GB
        # 预留3GB给系统和其他开销
        model_memory = 1.2  # GB per model
        total_memory = 8
        system_overhead = 3
        
        available_memory = total_memory - system_overhead
        max_models = int(available_memory / model_memory)
        
        # 至少保留1个模型，最多5个
        return max(1, min(max_models, 5))
    
    def _get_available_models(self) -> List[str]:
        """获取可用的模型名称列表"""
        return list(self.capability_manager.model_pool.keys())
    
    def _execute_subtask(self, task: str, model_name: str, index: int) -> Dict[str, Any]:
        """执行单个子任务"""
        try:
            response = self.capability_manager.invoke_model(
                model_name=model_name,
                prompt=task,
                max_length=512,
                temperature=0.7,
                debug=False  # 关闭调试信息以提高性能
            )
            
            return {
                'index': index,
                'task': task,
                'model': model_name,
                'response': response,
                'success': True
            }
        except Exception as e:
            return {
                'index': index,
                'task': task,
                'model': model_name,
                'response': f"执行失败: {str(e)}",
                'success': False
            }
    
    def think(self, user_input: str, qwen_intent: str = "") -> Dict[str, Any]:
        """
        执行并行思考
        
        Args:
            user_input: 用户输入
            qwen_intent: Qwen意图理解结果
        
        Returns:
            包含最终响应和中间结果的字典
        """
        start_time = time.time()
        
        # 1. 分析任务复杂度
        print(f"[并行思考引擎] 分析任务复杂度...")
        complexity_info = self.task_analyzer.analyze(user_input, qwen_intent)
        print(f"[并行思考引擎] 复杂度级别: {complexity_info['description']}")
        print(f"[并行思考引擎] 预计子任务数: {complexity_info['estimated_subtasks']}")
        
        # 2. 确定并行度（不超过最大模型数）
        parallel_degree = min(
            complexity_info['required_models'],
            self.max_models,
            len(self._get_available_models())
        )
        print(f"[并行思考引擎] 并行度: {parallel_degree}")
        
        # 3. 拆分任务
        print(f"[并行思考引擎] 拆分任务...")
        subtasks = self.task_splitter.split(user_input, complexity_info)
        
        # 4. 如果只有一个子任务，直接执行
        if len(subtasks) == 1 or parallel_degree <= 1:
            print(f"[并行思考引擎] 单任务模式，直接执行...")
            model_name = self._get_available_models()[0]
            result = self._execute_subtask(subtasks[0], model_name, 0)
            
            return {
                'final_response': result['response'],
                'complexity': complexity_info,
                'subtasks': subtasks,
                'subtask_results': [result],
                'parallel_degree': 1,
                'execution_time': time.time() - start_time
            }
        
        # 5. 多任务并行执行
        print(f"[并行思考引擎] 并行执行 {len(subtasks)} 个子任务...")
        available_models = self._get_available_models()
        results = []
        
        # 使用线程池并行执行
        with ThreadPoolExecutor(max_workers=parallel_degree) as executor:
            futures = []
            
            for i, subtask in enumerate(subtasks):
                model_name = available_models[i % len(available_models)]
                future = executor.submit(
                    self._execute_subtask,
                    subtask,
                    model_name,
                    i
                )
                futures.append(future)
                print(f"[并行思考引擎] 提交子任务 {i+1}: {subtask[:50]}...")
            
            # 收集结果
            for future in as_completed(futures):
                result = future.result()
                results.append(result)
                print(f"[并行思考引擎] 完成子任务 {result['index']+1}")
        
        # 6. 汇总结果
        print(f"[并行思考引擎] 汇总结果...")
        final_response = self.result_aggregator.aggregate(results, user_input)
        
        execution_time = time.time() - start_time
        print(f"[并行思考引擎] 并行思考完成，耗时: {execution_time:.2f}秒")
        
        return {
            'final_response': final_response,
            'complexity': complexity_info,
            'subtasks': subtasks,
            'subtask_results': results,
            'parallel_degree': parallel_degree,
            'execution_time': execution_time
        }
    
    def get_status(self) -> Dict[str, Any]:
        """获取引擎状态"""
        return {
            'max_models': self.max_models,
            'available_models': self._get_available_models(),
            'active_tasks': []
        }
