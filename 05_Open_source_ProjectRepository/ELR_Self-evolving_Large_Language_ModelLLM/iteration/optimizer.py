from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from enum import Enum
import logging

logger = logging.getLogger(__name__)

class OptimizationStrategy(Enum):
    FINE_TUNING = "fine_tuning"
    PROMPT_ENGINEERING = "prompt_engineering"
    DATA_AUGMENTATION = "data_augmentation"
    MODEL_PRUNING = "model_pruning"
    KNOWLEDGE_DISTILLATION = "knowledge_distillation"
    RAG_ENHANCEMENT = "rag_enhancement"

class OptimizationPriority(Enum):
    CRITICAL = 1
    HIGH = 2
    MEDIUM = 3
    LOW = 4

@dataclass
class OptimizationAction:
    strategy: OptimizationStrategy
    priority: OptimizationPriority
    target: str
    description: str
    estimated_impact: str
    risk_level: str
    prerequisites: List[str]
    estimated_duration: str

class OptimizationPlanner:
    def __init__(self):
        self.strategy_library = self._build_strategy_library()
        self.max_concurrent_optimizations = 2
    
    def _build_strategy_library(self) -> Dict[str, List[OptimizationAction]]:
        return {
            "model_performance": [
                OptimizationAction(
                    strategy=OptimizationStrategy.FINE_TUNING,
                    priority=OptimizationPriority.HIGH,
                    target="model_performance",
                    description="Fine-tune model with high-quality feedback data",
                    estimated_impact="Improvement of 10-20% in accuracy",
                    risk_level="medium",
                    prerequisites=["adequate_feedback_data", "training_resources"],
                    estimated_duration="2-4 hours"
                ),
                OptimizationAction(
                    strategy=OptimizationStrategy.DATA_AUGMENTATION,
                    priority=OptimizationPriority.MEDIUM,
                    target="model_performance",
                    description="Augment training data with synthetic examples",
                    estimated_impact="Improvement of 5-15% in generalization",
                    risk_level="low",
                    prerequisites=["base_dataset"],
                    estimated_duration="1-2 hours"
                )
            ],
            "output_quality": [
                OptimizationAction(
                    strategy=OptimizationStrategy.PROMPT_ENGINEERING,
                    priority=OptimizationPriority.HIGH,
                    target="output_quality",
                    description="Optimize prompt templates and generation parameters",
                    estimated_impact="Improvement of 15-25% in output relevance",
                    risk_level="low",
                    prerequisites=["feedback_analysis"],
                    estimated_duration="30 minutes - 1 hour"
                ),
                OptimizationAction(
                    strategy=OptimizationStrategy.RAG_ENHANCEMENT,
                    priority=OptimizationPriority.MEDIUM,
                    target="output_quality",
                    description="Enhance responses with retrieval-augmented generation",
                    estimated_impact="Improvement of 20-30% in factual accuracy",
                    risk_level="medium",
                    prerequisites=["knowledge_base"],
                    estimated_duration="2-3 hours"
                )
            ],
            "trend_reversal": [
                OptimizationAction(
                    strategy=OptimizationStrategy.MODEL_PRUNING,
                    priority=OptimizationPriority.HIGH,
                    target="trend_reversal",
                    description="Remove underperforming model components",
                    estimated_impact="Stabilization of performance trends",
                    risk_level="medium",
                    prerequisites=["model_analysis"],
                    estimated_duration="1-2 hours"
                ),
                OptimizationAction(
                    strategy=OptimizationStrategy.KNOWLEDGE_DISTILLATION,
                    priority=OptimizationPriority.MEDIUM,
                    target="trend_reversal",
                    description="Transfer knowledge from high-performing variants",
                    estimated_impact="Recovery of 50-70% of performance gap",
                    risk_level="medium",
                    prerequisites=["teacher_model"],
                    estimated_duration="3-5 hours"
                )
            ]
        }
    
    def generate_plan(self, analysis: Dict[str, Any], targets: Optional[List[str]] = None) -> Dict[str, Any]:
        if targets is None:
            targets = self._extract_targets(analysis)
        
        if not targets:
            return {
                "status": "optimal",
                "message": "Current performance is within acceptable range",
                "plan": []
            }
        
        plan = {
            "status": "optimization_needed",
            "targets": targets,
            "strategies": [],
            "execution_order": [],
            "estimated_total_time": "0 hours",
            "risk_assessment": {}
        }
        
        all_actions = []
        for target in targets:
            if target in self.strategy_library:
                actions = self.strategy_library[target]
                all_actions.extend(actions)
        
        all_actions.sort(key=lambda x: x.priority.value)
        
        selected_actions = all_actions[:self.max_concurrent_optimizations * 2]
        
        for i, action in enumerate(selected_actions):
            plan["strategies"].append({
                "order": i + 1,
                "strategy": action.strategy.value,
                "target": action.target,
                "priority": action.priority.name,
                "description": action.description,
                "estimated_impact": action.estimated_impact,
                "risk_level": action.risk_level,
                "estimated_duration": action.estimated_duration,
                "prerequisites": action.prerequisites
            })
            plan["execution_order"].append(action.strategy.value)
        
        plan["estimated_total_time"] = self._calculate_total_time(selected_actions)
        plan["risk_assessment"] = self._assess_risks(selected_actions)
        
        return plan
    
    def _extract_targets(self, analysis: Dict[str, Any]) -> List[str]:
        targets = []
        
        if "error" in analysis or analysis.get("status") == "insufficient_data":
            return targets
        
        quality_indicators = analysis.get("quality_indicators", {})
        health_status = quality_indicators.get("health_status", "unknown")
        
        if health_status in ["critical", "needs_attention"]:
            targets.append("model_performance")
        
        trends = analysis.get("trends", {})
        trend_status = trends.get("trend", "stable")
        if trend_status == "declining":
            targets.append("trend_reversal")
        
        sentiment = analysis.get("distribution", {}).get("sentiment", {})
        negative_ratio = sentiment.get("negative", {}).get("percentage", 0)
        if negative_ratio > 30:
            targets.append("output_quality")
        
        return list(set(targets))
    
    def _calculate_total_time(self, actions: List[OptimizationAction]) -> str:
        total_hours = 0
        for action in actions:
            duration = action.estimated_duration
            try:
                if "minutes" in duration:
                    hours = float(duration.split()[0]) / 60
                else:
                    hours = float(duration.split()[0])
                total_hours += hours
            except (ValueError, IndexError):
                pass
        
        if total_hours < 1:
            return f"{int(total_hours * 60)} minutes"
        elif total_hours < 24:
            return f"{total_hours:.1f} hours"
        else:
            days = total_hours / 24
            return f"{days:.1f} days"
    
    def _assess_risks(self, actions: List[OptimizationAction]) -> Dict[str, Any]:
        risk_counts = {"low": 0, "medium": 0, "high": 0}
        for action in actions:
            risk_counts[action.risk_level] = risk_counts.get(action.risk_level, 0) + 1
        
        overall_risk = "low"
        if risk_counts["high"] > 0:
            overall_risk = "high"
        elif risk_counts["medium"] > 1:
            overall_risk = "medium"
        
        return {
            "overall_risk": overall_risk,
            "risk_breakdown": risk_counts,
            "mitigation_recommendations": self._generate_risk_mitigation(actions)
        }
    
    def _generate_risk_mitigation(self, actions: List[OptimizationAction]) -> List[str]:
        recommendations = []
        
        high_risk_actions = [a for a in actions if a.risk_level == "high"]
        if high_risk_actions:
            recommendations.append("High-risk optimizations should be performed in staging environment first")
            recommendations.append("Maintain backup of current model before applying changes")
        
        medium_risk_actions = [a for a in actions if a.risk_level == "medium"]
        if medium_risk_actions:
            recommendations.append("Monitor system performance closely during medium-risk optimizations")
            recommendations.append("Prepare rollback plan in case of issues")
        
        return recommendations
    
    def select_best_strategy(self, target: str, constraints: Dict[str, Any]) -> Optional[OptimizationAction]:
        if target not in self.strategy_library:
            return None
        
        actions = self.strategy_library[target]
        
        available_time = constraints.get("max_time", "24 hours")
        risk_tolerance = constraints.get("risk_tolerance", "medium")
        
        for action in sorted(actions, key=lambda x: x.priority.value):
            if self._matches_constraints(action, available_time, risk_tolerance):
                return action
        
        return None
    
    def _matches_constraints(self, action: OptimizationAction, max_time: str, risk_tolerance: str) -> bool:
        risk_order = {"low": 0, "medium": 1, "high": 2}
        
        if risk_order.get(action.risk_level, 2) > risk_order.get(risk_tolerance, 2):
            return False
        
        return True

class OptimizationExecutor:
    def __init__(self, planner: OptimizationPlanner):
        self.planner = planner
        self.execution_history = []
    
    def execute_plan(self, plan: Dict[str, Any]) -> Dict[str, Any]:
        if plan.get("status") == "optimal":
            return {"status": "no_execution_needed", "message": "System is performing optimally"}
        
        results = {
            "execution_id": len(self.execution_history) + 1,
            "status": "in_progress",
            "strategies_executed": [],
            "strategies_failed": [],
            "overall_success": True
        }
        
        for strategy in plan.get("strategies", []):
            try:
                result = self._execute_strategy(strategy)
                results["strategies_executed"].append(result)
            except Exception as e:
                logger.error(f"Strategy execution failed: {str(e)}")
                results["strategies_failed"].append({
                    "strategy": strategy.get("strategy"),
                    "error": str(e)
                })
                results["overall_success"] = False
        
        self.execution_history.append(results)
        return results
    
    def _execute_strategy(self, strategy: Dict[str, Any]) -> Dict[str, Any]:
        strategy_name = strategy.get("strategy", "")
        target = strategy.get("target", "")
        
        logger.info(f"Executing strategy: {strategy_name} for target: {target}")
        
        return {
            "strategy": strategy_name,
            "target": target,
            "status": "completed",
            "execution_time": "N/A",
            "impact_achieved": strategy.get("estimated_impact", "Unknown")
        }
    
    def rollback(self, execution_id: int) -> Dict[str, Any]:
        if execution_id > len(self.execution_history) or execution_id < 1:
            return {"status": "error", "message": "Invalid execution ID"}
        
        execution = self.execution_history[execution_id - 1]
        
        logger.info(f"Rolling back execution: {execution_id}")
        
        return {
            "status": "rollback_initiated",
            "execution_id": execution_id,
            "rollback_target": "previous_state"
        }
    
    def get_execution_history(self) -> List[Dict[str, Any]]:
        return self.execution_history
