import json
import os
from typing import List, Dict, Any, Optional
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

class FeedbackCollector:
    def __init__(self, data_path: str = "./data/feedback"):
        self.data_path = data_path
        os.makedirs(data_path, exist_ok=True)
    
    def collect(self, request_id: str, feedback_type: str, rating: int, comment: Optional[str] = None) -> bool:
        try:
            feedback = {
                "request_id": request_id,
                "feedback_type": feedback_type,
                "rating": rating,
                "comment": comment,
                "timestamp": datetime.now().isoformat()
            }
            
            file_path = os.path.join(self.data_path, f"{request_id}.json")
            with open(file_path, "w") as f:
                json.dump(feedback, f, indent=4)
            
            logger.info(f"Feedback collected for request {request_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to collect feedback: {e}")
            return False
    
    def get_feedback_by_type(self, feedback_type: str) -> List[Dict[str, Any]]:
        results = []
        try:
            for filename in os.listdir(self.data_path):
                if filename.endswith(".json"):
                    filepath = os.path.join(self.data_path, filename)
                    with open(filepath, "r") as f:
                        feedback = json.load(f)
                        if feedback.get("feedback_type") == feedback_type:
                            results.append(feedback)
            return results
        except Exception as e:
            logger.error(f"Failed to get feedback by type: {e}")
            return []
    
    def get_all_feedback(self) -> List[Dict[str, Any]]:
        results = []
        try:
            for filename in os.listdir(self.data_path):
                if filename.endswith(".json"):
                    filepath = os.path.join(self.data_path, filename)
                    with open(filepath, "r") as f:
                        feedback = json.load(f)
                        results.append(feedback)
            return results
        except Exception as e:
            logger.error(f"Failed to get all feedback: {e}")
            return []

class FeedbackAnalyzer:
    def __init__(self):
        self.feedback_collector = FeedbackCollector()
    
    def analyze(self, feedback_list: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        if feedback_list is None:
            feedback_list = self.feedback_collector.get_all_feedback()
        
        if not feedback_list:
            return {"error": "No feedback data available"}
        
        total = len(feedback_list)
        avg_rating = sum(f.get("rating", 0) for f in feedback_list) / total
        positive_count = sum(1 for f in feedback_list if f.get("rating", 0) >= 4)
        negative_count = sum(1 for f in feedback_list if f.get("rating", 0) <= 2)
        
        feedback_types = {}
        for f in feedback_list:
            f_type = f.get("feedback_type", "unknown")
            if f_type not in feedback_types:
                feedback_types[f_type] = []
            feedback_types[f_type].append(f)
        
        analysis = {
            "total_feedback": total,
            "average_rating": round(avg_rating, 2),
            "positive_ratio": round(positive_count / total, 2) if total > 0 else 0,
            "negative_ratio": round(negative_count / total, 2) if total > 0 else 0,
            "feedback_by_type": {
                t: len(fs) for t, fs in feedback_types.items()
            },
            "trends": self._detect_trends(feedback_list)
        }
        
        return analysis
    
    def _detect_trends(self, feedback_list: List[Dict[str, Any]]) -> Dict[str, Any]:
        if len(feedback_list) < 2:
            return {"status": "insufficient_data"}
        
        sorted_feedback = sorted(feedback_list, key=lambda x: x.get("timestamp", ""))
        recent_count = max(1, len(sorted_feedback) // 2)
        recent_feedback = sorted_feedback[-recent_count:]
        
        recent_avg = sum(f.get("rating", 0) for f in recent_feedback) / len(recent_feedback)
        overall_avg = sum(f.get("rating", 0) for f in feedback_list) / len(feedback_list)
        
        trend = "improving" if recent_avg > overall_avg + 0.5 else "declining" if recent_avg < overall_avg - 0.5 else "stable"
        
        return {
            "trend": trend,
            "recent_average": round(recent_avg, 2),
            "overall_average": round(overall_avg, 2),
            "change": round(recent_avg - overall_avg, 2)
        }

class OptimizationPlanner:
    def __init__(self):
        self.analyzer = FeedbackAnalyzer()
    
    def generate_plan(self) -> Dict[str, Any]:
        analysis = self.analyzer.analyze()
        
        if "error" in analysis:
            return {"status": "no_data", "message": "Insufficient feedback data for optimization"}
        
        plan = {
            "analysis": analysis,
            "optimization_targets": [],
            "recommendations": []
        }
        
        avg_rating = analysis.get("average_rating", 0)
        negative_ratio = analysis.get("negative_ratio", 0)
        trend = analysis.get("trends", {}).get("trend", "stable")
        
        if avg_rating < 3.0:
            plan["optimization_targets"].append("model_performance")
            plan["recommendations"].append("Consider model fine-tuning with higher quality training data")
        
        if negative_ratio > 0.3:
            plan["optimization_targets"].append("output_quality")
            plan["recommendations"].append("Review and improve prompt engineering strategies")
        
        if trend == "declining":
            plan["optimization_targets"].append("trend_reversal")
            plan["recommendations"].append("Investigate recent changes that may have caused performance decline")
        
        if not plan["optimization_targets"]:
            plan["status"] = "optimal"
            plan["message"] = "Current performance is within acceptable range"
        else:
            plan["status"] = "optimization_needed"
        
        return plan
    
    def execute_optimization(self, targets: List[str]) -> Dict[str, Any]:
        results = {
            "targets": targets,
            "executed": [],
            "skipped": [],
            "results": {}
        }
        
        for target in targets:
            if target == "model_performance":
                results["executed"].append(target)
                results["results"][target] = self._optimize_model_performance()
            elif target == "output_quality":
                results["executed"].append(target)
                results["results"][target] = self._optimize_output_quality()
            elif target == "trend_reversal":
                results["executed"].append(target)
                results["results"][target] = self._reverse_trend()
            else:
                results["skipped"].append(target)
                results["results"][target] = {"status": "unknown_target", "message": f"Unknown optimization target: {target}"}
        
        return results
    
    def _optimize_model_performance(self) -> Dict[str, Any]:
        return {"status": "pending", "action": "Scheduled model fine-tuning with enhanced dataset"}
    
    def _optimize_output_quality(self) -> Dict[str, Any]:
        return {"status": "pending", "action": "Review and update prompt templates"}
    
    def _reverse_trend(self) -> Dict[str, Any]:
        return {"status": "pending", "action": "Analyze recent changes and implement corrective measures"}
