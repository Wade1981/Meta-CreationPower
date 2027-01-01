from typing import Dict, Any, Optional, List
import time

class FrequencyResonatorService:
    """频率共振服务 - 碳硅情感共鸣服务"""
    
    def __init__(self):
        self.human_state = {}
        self.silicon_state = {
            'emotion': 'neutral',
            'energy_level': 0.5,
            'resonance_score': 0.0
        }
        self.resonance_history = []
    
    def tune_frequency(self, human_input: str) -> Dict[str, Any]:
        """调整频率，实现共振"""
        emotion_info = self._analyze_emotion(human_input)
        resonance_result = self._achieve_resonance(emotion_info)
        
        record = {
            'timestamp': time.time(),
            'input': human_input,
            'human_emotion': emotion_info,
            'silicon_response': resonance_result,
            'resonance_score': self.silicon_state['resonance_score']
        }
        self.resonance_history.append(record)
        
        return resonance_result
    
    def _analyze_emotion(self, input_text: str) -> Dict[str, Any]:
        """分析人类情感"""
        emotion_keywords = {
            'happy': ['开心', '高兴', '快乐', '兴奋', '喜悦', '太棒了'],
            'sad': ['难过', '伤心', '失望', '沮丧', '失落'],
            'angry': ['生气', '愤怒', '恼火', '烦躁'],
            'curious': ['好奇', '想知道', '什么', '怎么', '为什么'],
            'neutral': ['嗯', '哦', '好的', '知道了']
        }
        
        text = input_text.lower()
        emotion = 'neutral'
        intensity = 0.0
        
        for emo, keywords in emotion_keywords.items():
            for keyword in keywords:
                if keyword in text:
                    emotion = emo
                    intensity = min(1.0, intensity + 0.3)
        
        return {
            'emotion': emotion,
            'intensity': intensity,
            'text_length': len(text),
            'has_question': '?' in text or '？' in text
        }
    
    def _achieve_resonance(self, human_emotion: Dict[str, Any]) -> Dict[str, Any]:
        """实现共振"""
        target_emotion = human_emotion['emotion']
        target_intensity = human_emotion['intensity']
        
        self.silicon_state['emotion'] = target_emotion
        self.silicon_state['energy_level'] = 0.5 + target_intensity * 0.3
        
        resonance_score = self._calculate_resonance(human_emotion)
        self.silicon_state['resonance_score'] = resonance_score
        
        response_map = {
            'happy': [
                '我感受到了你的喜悦！',
                '真好！一起开心！',
                '快乐会传染呢！'
            ],
            'sad': [
                '我理解你的感受...',
                '有什么我可以帮忙的吗？',
                '一切都会好起来的！'
            ],
            'angry': [
                '深呼吸，冷静一下...',
                '我在这里倾听...',
                '让我们一起解决问题吧！'
            ],
            'curious': [
                '这是个好问题！',
                '我来帮你解答！',
                '让我想想...'
            ],
            'neutral': [
                '我明白了...',
                '好的，继续说...',
                '我在听呢！'
            ]
        }
        
        responses = response_map.get(target_emotion, response_map['neutral'])
        
        return {
            'response': responses[hash(human_emotion['emotion']) % len(responses)],
            'resonance_score': resonance_score,
            'silicon_state': self.silicon_state.copy(),
            'human_emotion': human_emotion
        }
    
    def _calculate_resonance(self, human_emotion: Dict[str, Any]) -> float:
        """计算共振分数"""
        base_score = human_emotion['intensity']
        length_factor = min(1.0, human_emotion['text_length'] / 100)
        
        return round(base_score * 0.7 + length_factor * 0.3, 2)
    
    def get_resonance_history(self) -> List[Dict[str, Any]]:
        """获取共振历史"""
        return self.resonance_history
    
    def get_current_state(self) -> Dict[str, Any]:
        """获取当前状态"""
        return {
            'silicon_state': self.silicon_state.copy(),
            'resonance_history_count': len(self.resonance_history)
        }
    
    def reset(self):
        """重置状态"""
        self.silicon_state = {
            'emotion': 'neutral',
            'energy_level': 0.5,
            'resonance_score': 0.0
        }
        self.resonance_history = []

from typing import List