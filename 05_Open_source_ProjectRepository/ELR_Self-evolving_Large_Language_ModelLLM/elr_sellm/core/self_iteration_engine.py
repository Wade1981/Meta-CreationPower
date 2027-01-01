from typing import Dict, List, Any, Optional
import time
import json
import os

class SelfIterationEngine:
    """自迭代引擎 - 持续学习优化"""
    
    def __init__(self, feedback_dir: str = "./feedback"):
        self.feedback_dir = feedback_dir
        self.feedbacks: List[Dict[str, Any]] = []
        self.iteration_history: List[Dict[str, Any]] = []
        self.current_iteration = 0
        
        os.makedirs(feedback_dir, exist_ok=True)
        self._load_feedback()
    
    def collect_feedback(self, feedback: Dict[str, Any]) -> bool:
        """收集用户反馈"""
        feedback_entry = {
            'id': f"fb_{int(time.time() * 1000)}",
            'timestamp': time.time(),
            'content': feedback.get('content', ''),
            'rating': feedback.get('rating', 0),
            'category': feedback.get('category', 'general'),
            'context': feedback.get('context', {}),
            'processed': False
        }
        
        self.feedbacks.append(feedback_entry)
        self._save_feedback()
        return True
    
    def analyze_patterns(self) -> Dict[str, Any]:
        """分析反馈模式"""
        patterns = {
            'overall_rating': 0,
            'category_distribution': {},
            'common_issues': [],
            'suggestions': [],
            'trends': []
        }
        
        if not self.feedbacks:
            return patterns
        
        total_rating = sum(fb['rating'] for fb in self.feedbacks)
        patterns['overall_rating'] = total_rating / len(self.feedbacks)
        
        for fb in self.feedbacks:
            category = fb['category']
            patterns['category_distribution'][category] = \
                patterns['category_distribution'].get(category, 0) + 1
            
            if fb['rating'] < 3:
                patterns['common_issues'].append({
                    'content': fb['content'],
                    'category': category
                })
            elif fb['rating'] >= 4 and fb['content']:
                patterns['suggestions'].append(fb['content'])
        
        patterns['common_issues'] = sorted(
            patterns['common_issues'],
            key=lambda x: len(x['content']),
            reverse=True
        )[:5]
        
        patterns['suggestions'] = patterns['suggestions'][:5]
        
        return patterns
    
    def generate_plan(self) -> List[Dict[str, Any]]:
        """生成优化计划"""
        patterns = self.analyze_patterns()
        plan = []
        
        if patterns['overall_rating'] < 3:
            plan.append({
                'priority': 'high',
                'action': 'improve_overall_quality',
                'description': '整体评分较低，需要全面优化',
                'estimated_effort': 'high'
            })
        
        for issue in patterns['common_issues']:
            plan.append({
                'priority': 'medium',
                'action': 'address_specific_issue',
                'description': f"解决常见问题: {issue['content'][:50]}...",
                'category': issue['category'],
                'estimated_effort': 'medium'
            })
        
        for suggestion in patterns['suggestions']:
            plan.append({
                'priority': 'low',
                'action': 'implement_suggestion',
                'description': f"实现建议: {suggestion[:50]}...",
                'estimated_effort': 'low'
            })
        
        return plan
    
    def execute_iteration(self) -> bool:
        """执行迭代优化"""
        self.current_iteration += 1
        
        iteration_record = {
            'iteration': self.current_iteration,
            'timestamp': time.time(),
            'plan': self.generate_plan(),
            'patterns': self.analyze_patterns(),
            'status': 'completed'
        }
        
        self.iteration_history.append(iteration_record)
        
        for fb in self.feedbacks:
            fb['processed'] = True
        
        self._save_feedback()
        self._save_iteration_history()
        
        return True
    
    def get_iteration_status(self) -> Dict[str, Any]:
        """获取迭代状态"""
        patterns = self.analyze_patterns()
        
        return {
            'current_iteration': self.current_iteration,
            'total_feedbacks': len(self.feedbacks),
            'processed_feedbacks': sum(1 for fb in self.feedbacks if fb['processed']),
            'overall_rating': patterns['overall_rating'],
            'pending_actions': len(self.generate_plan()),
            'iteration_history': self.iteration_history[-5:]
        }
    
    def _load_feedback(self):
        """加载反馈数据"""
        try:
            with open(os.path.join(self.feedback_dir, "feedback.json"), 'r', encoding='utf-8') as f:
                self.feedbacks = json.load(f)
        except FileNotFoundError:
            pass
        
        try:
            with open(os.path.join(self.feedback_dir, "iterations.json"), 'r', encoding='utf-8') as f:
                self.iteration_history = json.load(f)
                if self.iteration_history:
                    self.current_iteration = self.iteration_history[-1]['iteration']
        except FileNotFoundError:
            pass
    
    def _save_feedback(self):
        """保存反馈数据"""
        with open(os.path.join(self.feedback_dir, "feedback.json"), 'w', encoding='utf-8') as f:
            json.dump(self.feedbacks, f, ensure_ascii=False, indent=2)
    
    def _save_iteration_history(self):
        """保存迭代历史"""
        with open(os.path.join(self.feedback_dir, "iterations.json"), 'w', encoding='utf-8') as f:
            json.dump(self.iteration_history, f, ensure_ascii=False, indent=2)
    
    def reset(self):
        """重置迭代状态"""
        self.feedbacks = []
        self.iteration_history = []
        self.current_iteration = 0
        self._save_feedback()
        self._save_iteration_history()