from iteration.feedback_analyzer import FeedbackAnalyzer
from iteration.optimizer import OptimizationPlanner, OptimizationExecutor, OptimizationStrategy, OptimizationPriority
from iteration.evaluator import ModelEvaluator, EvaluationMetrics
from training.fine_tuner import FineTuner, IncrementalFineTuner
from database.database import DatabaseManager
from typing import Dict, Any, List, Optional
import logging

logger = logging.getLogger(__name__)

class SelfIterationManager:
    def __init__(self, db_manager: DatabaseManager):
        self.db_manager = db_manager
        self.feedback_analyzer = FeedbackAnalyzer()
        self.optimizer = OptimizationPlanner()
        self.executor = OptimizationExecutor(self.optimizer)
        self.evaluator = ModelEvaluator()
        self.fine_tuner = IncrementalFineTuner()
    
    def analyze_feedback(self) -> Dict[str, Any]:
        try:
            feedback_list = self.db_manager.get_all_feedback()
            feedback_data = [
                {
                    "request_id": f.request_id,
                    "feedback_type": f.feedback_type,
                    "rating": f.rating,
                    "comment": f.comment,
                    "timestamp": f.timestamp.isoformat() if f.timestamp else None
                }
                for f in feedback_list
            ]
            
            analysis = self.feedback_analyzer.analyze(feedback_data)
            targets = self.feedback_analyzer.get_optimization_targets(analysis)
            
            return {
                "status": "success",
                "analysis": analysis,
                "optimization_targets": targets,
                "feedback_count": len(feedback_data)
            }
            
        except Exception as e:
            logger.error(f"Feedback analysis failed: {str(e)}")
            return {"status": "error", "message": str(e)}
    
    def generate_optimization_plan(self, targets: Optional[List[str]] = None) -> Dict[str, Any]:
        try:
            analysis_result = self.analyze_feedback()
            analysis = analysis_result.get("analysis", {})
            
            if targets is None:
                targets = analysis_result.get("optimization_targets", [])
            
            plan = self.optimizer.generate_plan(analysis, targets)
            
            return {
                "status": "success",
                "plan": plan,
                "analysis_summary": {
                    "average_rating": analysis.get("basic_stats", {}).get("average_rating", 0),
                    "health_status": analysis.get("quality_indicators", {}).get("health_status", "unknown"),
                    "trend": analysis.get("trends", {}).get("trend", "unknown")
                }
            }
            
        except Exception as e:
            logger.error(f"Plan generation failed: {str(e)}")
            return {"status": "error", "message": str(e)}
    
    def execute_optimization(self, plan: Dict[str, Any]) -> Dict[str, Any]:
        try:
            result = self.executor.execute_plan(plan)
            
            if result.get("overall_success"):
                self.db_manager.add_iteration_record(
                    iteration_number=len(self.db_manager.get_iteration_records()) + 1,
                    target=str(plan.get("targets", [])),
                    action=f"Executed {len(result.get('strategies_executed', []))} strategies"
                )
            
            return result
            
        except Exception as e:
            logger.error(f"Optimization execution failed: {str(e)}")
            return {"status": "error", "message": str(e)}
    
    def perform_incremental_training(self, feedback_list: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        try:
            if feedback_list is None:
                feedback_objects = self.db_manager.get_all_feedback()
                feedback_list = [
                    {
                        "prompt": getattr(f, "comment", "") or "",
                        "response": f"Rating: {f.rating}",
                        "feedback_type": f.feedback_type,
                        "rating": f.rating
                    }
                    for f in feedback_objects
                ]
            
            if not feedback_list:
                return {"status": "error", "message": "No feedback data for training"}
            
            high_quality_feedback = [f for f in feedback_list if f.get("rating", 0) >= 4]
            
            if len(high_quality_feedback) < 5:
                return {"status": "error", "message": "Insufficient high-quality feedback for training"}
            
            result = self.fine_tuner.incremental_train(
                new_data=high_quality_feedback,
                previous_model_path=None
            )
            
            return result
            
        except Exception as e:
            logger.error(f"Incremental training failed: {str(e)}")
            return {"status": "error", "message": str(e)}
    
    def evaluate_performance(self, test_cases: List[Dict[str, Any]]) -> Dict[str, Any]:
        try:
            evaluation = self.evaluator.evaluate_batch(test_cases)
            
            if evaluation.get("status") != "insufficient_data":
                self.evaluator.save_evaluation(evaluation)
            
            return evaluation
            
        except Exception as e:
            logger.error(f"Performance evaluation failed: {str(e)}")
            return {"status": "error", "message": str(e)}
    
    def get_iteration_status(self) -> Dict[str, Any]:
        try:
            records = self.db_manager.get_iteration_records()
            analysis_result = self.analyze_feedback()
            
            return {
                "status": "success",
                "total_iterations": len(records),
                "recent_iterations": [
                    {
                        "iteration_number": r.iteration_number,
                        "target": r.target,
                        "action": r.action,
                        "status": r.status,
                        "timestamp": r.timestamp.isoformat() if r.timestamp else None
                    }
                    for r in records[-5:]
                ],
                "current_health": analysis_result.get("analysis", {}).get("quality_indicators", {}).get("health_status", "unknown"),
                "recommendations_count": len(analysis_result.get("analysis", {}).get("recommendations", []))
            }
            
        except Exception as e:
            logger.error(f"Failed to get iteration status: {str(e)}")
            return {"status": "error", "message": str(e)}
    
    def full_iteration_cycle(self) -> Dict[str, Any]:
        try:
            cycle_result = {
                "cycle_id": len(self.db_manager.get_iteration_records()) + 1,
                "steps": [],
                "overall_status": "success"
            }
            
            step1 = self.analyze_feedback()
            cycle_result["steps"].append({"step": "feedback_analysis", "result": step1})
            
            if step1.get("optimization_targets"):
                step2 = self.generate_optimization_plan(step1["optimization_targets"])
                cycle_result["steps"].append({"step": "plan_generation", "result": step2})
                
                plan = step2.get("plan", {})
                if plan.get("strategies"):
                    step3 = self.execute_optimization(plan)
                    cycle_result["steps"].append({"step": "optimization_execution", "result": step3})
            
            return cycle_result
            
        except Exception as e:
            logger.error(f"Full iteration cycle failed: {str(e)}")
            return {"status": "error", "message": str(e), "steps": cycle_result.get("steps", [])}
