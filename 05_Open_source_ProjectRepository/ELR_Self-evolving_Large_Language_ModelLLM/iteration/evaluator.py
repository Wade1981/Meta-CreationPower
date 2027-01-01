from typing import List, Dict, Any, Optional, Tuple
import statistics
from datetime import datetime
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)

@dataclass
class EvaluationMetrics:
    accuracy: float
    precision: float
    recall: float
    f1_score: float
    response_time_ms: float
    user_satisfaction: float

class ModelEvaluator:
    def __init__(self):
        self.evaluation_history = []
        self.baseline_metrics = None
        self.min_samples = 10
    
    def set_baseline(self, metrics: EvaluationMetrics) -> None:
        self.baseline_metrics = metrics
        logger.info(f"Baseline metrics set: accuracy={metrics.accuracy}, satisfaction={metrics.user_satisfaction}")
    
    def evaluate_generation(self, expected: str, actual: str, response_time_ms: float = 0) -> Dict[str, Any]:
        evaluation = {
            "timestamp": datetime.now().isoformat(),
            "expected_length": len(expected),
            "actual_length": len(actual),
            "length_match_ratio": self._calculate_ratio(len(expected), len(actual)),
            "response_time_ms": response_time_ms,
            "quality_score": self._calculate_quality_score(expected, actual),
            "relevance_score": self._calculate_relevance_score(expected, actual)
        }
        
        evaluation["overall_score"] = (
            evaluation["quality_score"] * 0.6 +
            evaluation["relevance_score"] * 0.4
        )
        
        return evaluation
    
    def _calculate_ratio(self, expected: int, actual: int) -> float:
        if expected == 0:
            return 1.0 if actual == 0 else 0.0
        return round(min(expected, actual) / max(expected, actual), 2)
    
    def _calculate_quality_score(self, expected: str, actual: str) -> float:
        if not expected or not actual:
            return 0.0
        
        expected_words = set(expected.lower().split())
        actual_words = set(actual.lower().split())
        
        if not expected_words:
            return 1.0 if not actual_words else 0.0
        
        intersection = len(expected_words & actual_words)
        union = len(expected_words | actual_words)
        
        jaccard_similarity = intersection / union if union > 0 else 0
        
        length_penalty = min(len(actual) / len(expected), 1.0) if expected else 0
        
        return round(jaccard_similarity * 0.7 + length_penalty * 0.3, 2)
    
    def _calculate_relevance_score(self, expected: str, actual: str) -> float:
        expected_lower = expected.lower()
        actual_lower = actual.lower()
        
        common_substrings = self._find_common_substrings(expected_lower, actual_lower)
        
        if not expected_lower:
            return 1.0
        
        relevance = sum(len(s) for s in common_substrings) / len(expected_lower)
        
        return round(min(relevance, 1.0), 2)
    
    def _find_common_substrings(self, s1: str, s2: str, min_length: int = 3) -> List[str]:
        common = []
        for i in range(len(s1)):
            for j in range(i + min_length, len(s1) + 1):
                substring = s1[i:j]
                if substring in s2:
                    common.append(substring)
        return list(set(common))
    
    def evaluate_batch(self, test_cases: List[Dict[str, Any]]) -> Dict[str, Any]:
        if len(test_cases) < self.min_samples:
            return {
                "status": "insufficient_data",
                "message": f"Need at least {self.min_samples} test cases",
                "current_count": len(test_cases)
            }
        
        results = []
        for case in test_cases:
            result = self.evaluate_generation(
                expected=case.get("expected", ""),
                actual=case.get("actual", ""),
                response_time_ms=case.get("response_time_ms", 0)
            )
            results.append(result)
        
        return self._aggregate_results(results)
    
    def _aggregate_results(self, results: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not results:
            return {"error": "No results to aggregate"}
        
        quality_scores = [r["quality_score"] for r in results]
        relevance_scores = [r["relevance_score"] for r in results]
        overall_scores = [r["overall_score"] for r in results]
        response_times = [r["response_time_ms"] for r in results]
        
        aggregation = {
            "sample_count": len(results),
            "quality": {
                "mean": round(statistics.mean(quality_scores), 2),
                "median": statistics.median(quality_scores),
                "std": round(statistics.stdev(quality_scores), 2) if len(quality_scores) > 1 else 0
            },
            "relevance": {
                "mean": round(statistics.mean(relevance_scores), 2),
                "median": statistics.median(relevance_scores),
                "std": round(statistics.stdev(relevance_scores), 2) if len(relevance_scores) > 1 else 0
            },
            "overall": {
                "mean": round(statistics.mean(overall_scores), 2),
                "median": statistics.median(overall_scores),
                "std": round(statistics.stdev(overall_scores), 2) if len(overall_scores) > 1 else 0
            },
            "performance": {
                "avg_response_time_ms": round(statistics.mean(response_times), 2),
                "median_response_time_ms": statistics.median(response_times),
                "p95_response_time_ms": self._percentile(response_times, 95),
                "p99_response_time_ms": self._percentile(response_times, 99)
            }
        }
        
        aggregation["comparison_with_baseline"] = self._compare_with_baseline(aggregation)
        
        return aggregation
    
    def _percentile(self, data: List[float], percentile: int) -> float:
        if not data:
            return 0.0
        sorted_data = sorted(data)
        index = int(len(sorted_data) * percentile / 100)
        return round(sorted_data[min(index, len(sorted_data) - 1)], 2)
    
    def _compare_with_baseline(self, current: Dict[str, Any]) -> Dict[str, Any]:
        if not self.baseline_metrics:
            return {"status": "no_baseline", "message": "Baseline not set"}
        
        comparison = {
            "has_baseline": True,
            "accuracy_change": round(current["overall"]["mean"] - self.baseline_metrics.accuracy, 2),
            "precision_change": round(current["quality"]["mean"] - self.baseline_metrics.precision, 2),
            "recall_change": round(current["relevance"]["mean"] - self.baseline_metrics.recall, 2),
            "satisfaction_change": round(
                current["overall"]["mean"] * 5 - self.baseline_metrics.user_satisfaction, 2
            ),
            "performance_change": round(
                self.baseline_metrics.response_time_ms - current["performance"]["avg_response_time_ms"], 2
            )
        }
        
        comparison["improved"] = comparison["accuracy_change"] > 0
        comparison["status"] = "improved" if comparison["improved"] else "needs_attention"
        
        return comparison
    
    def calculate_improvement(self, before_metrics: Dict[str, Any], 
                            after_metrics: Dict[str, Any]) -> Dict[str, Any]:
        improvement = {
            "timestamp": datetime.now().isoformat(),
            "metrics": {}
        }
        
        for metric_key in ["quality", "relevance", "overall"]:
            if metric_key in before_metrics and metric_key in after_metrics:
                before_mean = before_metrics[metric_key]["mean"]
                after_mean = after_metrics[metric_key]["mean"]
                
                if before_mean > 0:
                    change_percent = ((after_mean - before_mean) / before_mean) * 100
                else:
                    change_percent = 0
                
                improvement["metrics"][metric_key] = {
                    "before": before_mean,
                    "after": after_mean,
                    "change": round(after_mean - before_mean, 2),
                    "change_percent": round(change_percent, 2),
                    "improved": after_mean > before_mean
                }
        
        total_improved = sum(
            1 for m in improvement["metrics"].values() 
            if m.get("improved", False)
        )
        improvement["overall_improvement"] = total_improved / len(improvement["metrics"]) if improvement["metrics"] else 0
        improvement["status"] = "success" if improvement["overall_improvement"] > 0.5 else "partial" if improvement["overall_improvement"] > 0 else "failed"
        
        return improvement
    
    def generate_report(self, evaluation_result: Dict[str, Any]) -> str:
        report_lines = [
            "=" * 50,
            "ELR-SELLM 模型评估报告",
            "=" * 50,
            f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            f"样本数量: {evaluation_result.get('sample_count', 0)}",
            "",
            "质量评分:",
            f"  - 平均值: {evaluation_result.get('quality', {}).get('mean', 0)}",
            f"  - 中位数: {evaluation_result.get('quality', {}).get('median', 0)}",
            "",
            "相关性评分:",
            f"  - 平均值: {evaluation_result.get('relevance', {}).get('mean', 0)}",
            f"  - 中位数: {evaluation_result.get('relevance', {}).get('median', 0)}",
            "",
            "整体评分:",
            f"  - 平均值: {evaluation_result.get('overall', {}).get('mean', 0)}",
            f"  - 中位数: {evaluation_result.get('overall', {}).get('median', 0)}",
            "",
            "性能指标:",
            f"  - 平均响应时间: {evaluation_result.get('performance', {}).get('avg_response_time_ms', 0)} ms",
            f"  - P95响应时间: {evaluation_result.get('performance', {}).get('p95_response_time_ms', 0)} ms",
            "",
        ]
        
        if "comparison_with_baseline" in evaluation_result:
            comparison = evaluation_result["comparison_with_baseline"]
            if comparison.get("has_baseline"):
                report_lines.extend([
                    "与基线对比:",
                    f"  - 准确性变化: {comparison.get('accuracy_change', 0):+.2f}",
                    f"  - 精确度变化: {comparison.get('precision_change', 0):+.2f}",
                    f"  - 召回率变化: {comparison.get('recall_change', 0):+.2f}",
                    f"  - 状态: {comparison.get('status', 'unknown')}",
                    "",
                ])
        
        report_lines.append("=" * 50)
        
        return "\n".join(report_lines)
    
    def get_evaluation_history(self) -> List[Dict[str, Any]]:
        return self.evaluation_history
    
    def save_evaluation(self, evaluation: Dict[str, Any]) -> bool:
        try:
            self.evaluation_history.append(evaluation)
            return True
        except Exception as e:
            logger.error(f"Failed to save evaluation: {str(e)}")
            return False
