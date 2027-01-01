from typing import List, Dict, Any, Optional, Tuple
from collections import Counter
from datetime import datetime, timedelta
import statistics
import logging

logger = logging.getLogger(__name__)

class FeedbackAnalyzer:
    def __init__(self):
        self.analysis_cache = {}
        self.min_feedback_count = 10
        self.trend_window_days = 7
    
    def analyze(self, feedback_list: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not feedback_list:
            return {"error": "No feedback data available", "status": "insufficient_data"}
        
        if len(feedback_list) < self.min_feedback_count:
            return {
                "status": "insufficient_data",
                "message": f"Need at least {self.min_feedback_count} feedback items",
                "current_count": len(feedback_list)
            }
        
        analysis = {
            "basic_stats": self._calculate_basic_stats(feedback_list),
            "distribution": self._analyze_distribution(feedback_list),
            "trends": self._analyze_trends(feedback_list),
            "patterns": self._detect_patterns(feedback_list),
            "quality_indicators": self._calculate_quality_indicators(feedback_list),
            "recommendations": []
        }
        
        analysis["recommendations"] = self._generate_recommendations(analysis)
        return analysis
    
    def _calculate_basic_stats(self, feedback_list: List[Dict[str, Any]]) -> Dict[str, Any]:
        ratings = [f.get("rating", 0) for f in feedback_list]
        
        return {
            "total_count": len(feedback_list),
            "average_rating": round(statistics.mean(ratings), 2),
            "median_rating": statistics.median(ratings),
            "mode_rating": statistics.mode(ratings) if ratings else 0,
            "min_rating": min(ratings),
            "max_rating": max(ratings),
            "std_deviation": round(statistics.stdev(ratings), 2) if len(ratings) > 1 else 0
        }
    
    def _analyze_distribution(self, feedback_list: List[Dict[str, Any]]) -> Dict[str, Any]:
        ratings = [f.get("rating", 0) for f in feedback_list]
        rating_counts = Counter(ratings)
        total = len(ratings)
        
        distribution = {}
        for rating in range(1, 6):
            count = rating_counts.get(rating, 0)
            distribution[str(rating)] = {
                "count": count,
                "percentage": round(count / total * 100, 2) if total > 0 else 0
            }
        
        positive = sum(1 for r in ratings if r >= 4)
        neutral = sum(1 for r in ratings if r == 3)
        negative = sum(1 for r in ratings if r <= 2)
        
        return {
            "by_rating": distribution,
            "sentiment": {
                "positive": {"count": positive, "percentage": round(positive / total * 100, 2) if total > 0 else 0},
                "neutral": {"count": neutral, "percentage": round(neutral / total * 100, 2) if total > 0 else 0},
                "negative": {"count": negative, "percentage": round(negative / total * 100, 2) if total > 0 else 0}
            }
        }
    
    def _analyze_trends(self, feedback_list: List[Dict[str, Any]]) -> Dict[str, Any]:
        sorted_feedback = sorted(feedback_list, key=lambda x: x.get("timestamp", ""))
        
        if len(sorted_feedback) < 5:
            return {"status": "insufficient_data", "message": "Need more data for trend analysis"}
        
        window_size = max(5, len(sorted_feedback) // 4)
        
        recent_window = sorted_feedback[-window_size:]
        older_window = sorted_feedback[-2*window_size:-window_size] if len(sorted_feedback) >= 2*window_size else sorted_feedback[:window_size]
        
        recent_avg = statistics.mean([f.get("rating", 0) for f in recent_window])
        older_avg = statistics.mean([f.get("rating", 0) for f in older_window]) if older_window else recent_avg
        
        change = recent_avg - older_avg
        change_percentage = ((recent_avg - older_avg) / older_avg * 100) if older_avg > 0 else 0
        
        if change > 0.3:
            trend = "improving"
        elif change < -0.3:
            trend = "declining"
        else:
            trend = "stable"
        
        return {
            "status": "analyzed",
            "trend": trend,
            "recent_average": round(recent_avg, 2),
            "older_average": round(older_avg, 2),
            "change": round(change, 2),
            "change_percentage": round(change_percentage, 2),
            "window_size": window_size
        }
    
    def _detect_patterns(self, feedback_list: List[Dict[str, Any]]) -> Dict[str, Any]:
        patterns = {
            "by_type": {},
            "by_time": {},
            "correlations": []
        }
        
        type_counts = Counter([f.get("feedback_type", "unknown") for f in feedback_list])
        patterns["by_type"] = dict(type_counts)
        
        try:
            for f in feedback_list:
                timestamp_str = f.get("timestamp", "")
                if timestamp_str:
                    dt = datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
                    hour = dt.hour
                    time_period = "morning" if 6 <= hour < 12 else "afternoon" if 12 <= hour < 18 else "evening" if 18 <= hour < 22 else "night"
                    patterns["by_time"][time_period] = patterns["by_time"].get(time_period, 0) + 1
        except Exception:
            pass
        
        high_rating_types = {}
        for f in feedback_list:
            f_type = f.get("feedback_type", "unknown")
            if f_type not in high_rating_types:
                high_rating_types[f_type] = {"total": 0, "high_rating": 0}
            high_rating_types[f_type]["total"] += 1
            if f.get("rating", 0) >= 4:
                high_rating_types[f_type]["high_rating"] += 1
        
        for f_type, stats in high_rating_types.items():
            if stats["total"] >= 3:
                high_ratio = stats["high_rating"] / stats["total"]
                patterns["correlations"].append({
                    "type": f_type,
                    "high_rating_ratio": round(high_ratio, 2),
                    "sample_size": stats["total"]
                })
        
        patterns["correlations"].sort(key=lambda x: x["high_rating_ratio"], reverse=True)
        
        return patterns
    
    def _calculate_quality_indicators(self, feedback_list: List[Dict[str, Any]]) -> Dict[str, Any]:
        ratings = [f.get("rating", 0) for f in feedback_list]
        avg_rating = statistics.mean(ratings)
        
        net_promoter_score = self._calculate_nps(feedback_list)
        customer_satisfaction_score = self._calculate_csat(feedback_list)
        
        return {
            "net_promoter_score": net_promoter_score,
            "customer_satisfaction_score": customer_satisfaction_score,
            "quality_index": round((avg_rating / 5) * (customer_satisfaction_score / 100), 2),
            "health_status": self._assess_health_status(avg_rating, customer_satisfaction_score)
        }
    
    def _calculate_nps(self, feedback_list: List[Dict[str, Any]]) -> int:
        promoters = sum(1 for f in feedback_list if f.get("rating", 0) >= 9)
        detractors = sum(1 for f in feedback_list if f.get("rating", 0) <= 6)
        total = len(feedback_list)
        
        if total == 0:
            return 0
        
        return round((promoters - detractors) / total * 100)
    
    def _calculate_csat(self, feedback_list: List[Dict[str, Any]]) -> float:
        satisfied = sum(1 for f in feedback_list if f.get("rating", 0) >= 4)
        total = len(feedback_list)
        
        if total == 0:
            return 0
        
        return round(satisfied / total * 100, 2)
    
    def _assess_health_status(self, avg_rating: float, csat: float) -> str:
        if avg_rating >= 4.0 and csat >= 80:
            return "excellent"
        elif avg_rating >= 3.5 and csat >= 70:
            return "good"
        elif avg_rating >= 3.0 and csat >= 60:
            return "acceptable"
        elif avg_rating >= 2.5:
            return "needs_attention"
        else:
            return "critical"
    
    def _generate_recommendations(self, analysis: Dict[str, Any]) -> List[Dict[str, Any]]:
        recommendations = []
        
        health_status = analysis.get("quality_indicators", {}).get("health_status", "unknown")
        trend = analysis.get("trends", {}).get("trend", "unknown")
        avg_rating = analysis.get("basic_stats", {}).get("average_rating", 0)
        
        if health_status == "critical":
            recommendations.append({
                "priority": "high",
                "category": "model_performance",
                "title": "Critical Performance Issues Detected",
                "description": "Average rating is below 2.5. Immediate model optimization required.",
                "action": "Schedule comprehensive model retraining with enhanced dataset"
            })
        elif health_status == "needs_attention":
            recommendations.append({
                "priority": "medium",
                "category": "model_performance",
                "title": "Performance Below Target",
                "description": f"Average rating of {avg_rating} is below acceptable threshold.",
                "action": "Consider fine-tuning with recent high-quality feedback"
            })
        
        if trend == "declining":
            recommendations.append({
                "priority": "high",
                "category": "trend_reversal",
                "title": "Declining Performance Trend",
                "description": "Recent ratings are lower than historical average.",
                "action": "Investigate recent changes and implement corrective measures"
            })
        
        negative_ratio = analysis.get("distribution", {}).get("sentiment", {}).get("negative", {}).get("percentage", 0)
        if negative_ratio > 30:
            recommendations.append({
                "priority": "medium",
                "category": "output_quality",
                "title": "High Negative Feedback Rate",
                "description": f"{negative_ratio}% of feedback is negative.",
                "action": "Review and improve output quality control mechanisms"
            })
        
        if recommendations:
            recommendations.sort(key=lambda x: {"high": 0, "medium": 1, "low": 2}[x["priority"]])
        
        return recommendations
    
    def get_optimization_targets(self, analysis: Dict[str, Any]) -> List[str]:
        targets = []
        
        if "error" in analysis or analysis.get("status") == "insufficient_data":
            return targets
        
        health_status = analysis.get("quality_indicators", {}).get("health_status", "unknown")
        if health_status in ["critical", "needs_attention"]:
            targets.append("model_performance")
        
        trend = analysis.get("trends", {}).get("trend", "stable")
        if trend == "declining":
            targets.append("trend_reversal")
        
        negative_ratio = analysis.get("distribution", {}).get("sentiment", {}).get("negative", {}).get("percentage", 0)
        if negative_ratio > 30:
            targets.append("output_quality")
        
        return list(set(targets))
