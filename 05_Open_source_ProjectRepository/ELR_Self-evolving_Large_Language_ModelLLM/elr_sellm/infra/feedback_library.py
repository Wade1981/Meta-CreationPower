from typing import Dict, List, Any
import json
import os
import time

class FeedbackLibrary:
    """反馈学习库 - 收集和管理用户反馈"""
    
    def __init__(self, storage_path: str = "./data/feedback.json"):
        self.storage_path = storage_path
        self.feedbacks: List[Dict[str, Any]] = []
        
        self._load_feedback()
    
    def add_feedback(self, user_input: str, response: str, rating: int, context: Dict[str, Any] = None) -> str:
        """添加反馈"""
        feedback = {
            'id': f"fb_{int(time.time() * 1000)}",
            'user_input': user_input,
            'response': response,
            'rating': rating,
            'context': context or {},
            'timestamp': time.time(),
            'processed': False,
            'category': self._categorize_feedback(user_input)
        }
        
        self.feedbacks.append(feedback)
        self._save_feedback()
        
        return feedback['id']
    
    def _categorize_feedback(self, input_text: str) -> str:
        """分类反馈"""
        text = input_text.lower()
        
        if any(keyword in text for keyword in ['问题', '错误', 'bug', '失败', '无法']):
            return 'issue'
        elif any(keyword in text for keyword in ['建议', '希望', '想要', '改进']):
            return 'suggestion'
        elif any(keyword in text for keyword in ['感谢', '谢谢', '好', '棒', '赞']):
            return 'positive'
        else:
            return 'general'
    
    def get_feedback_by_category(self, category: str) -> List[Dict[str, Any]]:
        """按类别获取反馈"""
        return [fb for fb in self.feedbacks if fb['category'] == category]
    
    def get_low_rating_feedback(self, threshold: int = 3) -> List[Dict[str, Any]]:
        """获取低评分反馈"""
        return [fb for fb in self.feedbacks if fb['rating'] < threshold]
    
    def mark_processed(self, feedback_id: str) -> bool:
        """标记反馈为已处理"""
        for fb in self.feedbacks:
            if fb['id'] == feedback_id:
                fb['processed'] = True
                self._save_feedback()
                return True
        return False
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        if not self.feedbacks:
            return {
                'total': 0,
                'avg_rating': 0,
                'by_category': {},
                'processed': 0,
                'unprocessed': 0
            }
        
        avg_rating = sum(fb['rating'] for fb in self.feedbacks) / len(self.feedbacks)
        
        by_category = {}
        for fb in self.feedbacks:
            cat = fb['category']
            by_category[cat] = by_category.get(cat, 0) + 1
        
        processed = sum(1 for fb in self.feedbacks if fb['processed'])
        
        return {
            'total': len(self.feedbacks),
            'avg_rating': round(avg_rating, 2),
            'by_category': by_category,
            'processed': processed,
            'unprocessed': len(self.feedbacks) - processed
        }
    
    def _load_feedback(self):
        """加载反馈数据"""
        if os.path.exists(self.storage_path):
            try:
                with open(self.storage_path, 'r', encoding='utf-8') as f:
                    self.feedbacks = json.load(f)
            except Exception:
                pass
    
    def _save_feedback(self):
        """保存反馈数据"""
        os.makedirs(os.path.dirname(self.storage_path), exist_ok=True)
        with open(self.storage_path, 'w', encoding='utf-8') as f:
            json.dump(self.feedbacks, f, ensure_ascii=False, indent=2)
    
    def export_csv(self) -> str:
        """导出为CSV格式"""
        lines = ['id,user_input,response,rating,category,timestamp,processed']
        
        for fb in self.feedbacks:
            user_input = fb['user_input'].replace(',', '，')
            response = fb['response'].replace(',', '，')
            lines.append(f"{fb['id']},{user_input},{response},{fb['rating']},{fb['category']},{fb['timestamp']},{fb['processed']}")
        
        return "\n".join(lines)