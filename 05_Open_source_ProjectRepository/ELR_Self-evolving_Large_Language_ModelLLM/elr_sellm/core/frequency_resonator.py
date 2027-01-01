from typing import Dict, Optional, Any
import time
import random

class FrequencyResonator:
    """频率共振器 - 实现碳硅情感共鸣"""
    
    def __init__(self):
        self.user_frequency = {}
        self.silicon_state = {
            'emotion': 'neutral',
            'intensity': 0.0,
            'tone': 'friendly',
            'energy_level': 0.5
        }
        self.emotion_keywords = {
            'happy': ['开心', '高兴', '快乐', '兴奋', '喜悦', '愉快', '太棒了'],
            'sad': ['难过', '伤心', '失望', '沮丧', '失落', '郁闷'],
            'angry': ['生气', '愤怒', '恼火', '烦躁', '讨厌'],
            'surprised': ['惊讶', '惊奇', '意外', '想不到'],
            'curious': ['好奇', '想知道', '什么', '怎么', '为什么'],
            'neutral': ['嗯', '哦', '好的', '知道了']
        }
    
    def analyze_emotion(self, input_text: str) -> Dict[str, Any]:
        """分析输入文本的情感特征"""
        text = input_text.lower()
        emotion = 'neutral'
        intensity = 0.0
        
        for emo, keywords in self.emotion_keywords.items():
            for keyword in keywords:
                if keyword in text:
                    emotion = emo
                    intensity = min(1.0, intensity + 0.3)
        
        return {
            'emotion': emotion,
            'intensity': intensity,
            'tone': self._detect_tone(text),
            'context': self._extract_context(text)
        }
    
    def _detect_tone(self, text: str) -> str:
        """检测语气"""
        if text.endswith('!') or '！' in text:
            return 'excited'
        elif text.endswith('?') or '？' in text:
            return 'questioning'
        elif len(text) > 50:
            return 'detailed'
        return 'neutral'
    
    def _extract_context(self, text: str) -> Dict[str, Any]:
        """提取上下文信息"""
        return {
            'length': len(text),
            'has_question': '?' in text or '？' in text,
            'has_exclamation': '!' in text or '！' in text,
            'word_count': len(text.split())
        }
    
    def match_frequency(self, user_frequency: Dict[str, Any]) -> Dict[str, Any]:
        """匹配用户频率，调整硅基状态"""
        user_emotion = user_frequency.get('emotion', 'neutral')
        user_intensity = user_frequency.get('intensity', 0.0)
        
        self.silicon_state['emotion'] = user_emotion
        self.silicon_state['intensity'] = min(1.0, user_intensity * 0.7 + self.silicon_state['intensity'] * 0.3)
        self.silicon_state['energy_level'] = 0.5 + user_intensity * 0.3
        
        return self.silicon_state.copy()
    
    def resonate(self, human_input: str) -> str:
        """与碳基频率共振，生成共振响应"""
        emotion_info = self.analyze_emotion(human_input)
        self.match_frequency(emotion_info)
        
        responses = {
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
            'surprised': [
                '哇，真的吗？',
                '真有趣！',
                '太神奇了！'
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
        
        emotion = emotion_info['emotion']
        response_list = responses.get(emotion, responses['neutral'])
        
        time.sleep(0.3)
        return random.choice(response_list)
    
    def get_state(self) -> Dict[str, Any]:
        """获取当前硅基状态"""
        return self.silicon_state.copy()
    
    def reset(self):
        """重置状态"""
        self.silicon_state = {
            'emotion': 'neutral',
            'intensity': 0.0,
            'tone': 'friendly',
            'energy_level': 0.5
        }