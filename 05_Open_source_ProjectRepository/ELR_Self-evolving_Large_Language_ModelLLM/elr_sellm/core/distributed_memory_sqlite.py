from typing import Dict, List, Any, Optional
import json
import time
import os
import re
import sqlite3


class SQLiteMemoryStorage:
    """SQLite记忆存储 - 更健壮的持久化方案"""
    
    def __init__(self, db_path: str = "./memory/elr_memory.db"):
        self.db_path = db_path
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self._init_database()
    
    def _init_database(self):
        """初始化数据库表"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # 上下文记忆表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS context_memory (
                    id TEXT PRIMARY KEY,
                    content TEXT NOT NULL,
                    topic TEXT,
                    importance REAL DEFAULT 0.5,
                    timestamp REAL NOT NULL,
                    access_count INTEGER DEFAULT 0
                )
            ''')
            
            # 主轴记忆表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS spindle_memory (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic TEXT NOT NULL,
                    key_points TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    access_count INTEGER DEFAULT 0
                )
            ''')
            
            # 偏好表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS preferences (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL,
                    preference TEXT NOT NULL,
                    added_at REAL NOT NULL,
                    UNIQUE(category, preference)
                )
            ''')
            
            # 关系档案表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS relationship_profile (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at REAL NOT NULL
                )
            ''')
            
            # 索引
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_context_topic ON context_memory(topic)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_context_timestamp ON context_memory(timestamp)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_spindle_topic ON spindle_memory(topic)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_preferences_category ON preferences(category)')
            
            conn.commit()
    
    def add_context(self, memory_id: str, content: str, topic: str, importance: float, timestamp: float):
        """添加上下文记忆"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO context_memory
                (id, content, topic, importance, timestamp, access_count)
                VALUES (?, ?, ?, ?, ?, 0)
            ''', (memory_id, content, topic, importance, timestamp))
            conn.commit()
    
    def get_context_by_topic(self, topic: str, limit: int = 10) -> List[Dict[str, Any]]:
        """按话题检索上下文"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id, content, topic, importance, timestamp, access_count
                FROM context_memory
                WHERE topic LIKE ? OR content LIKE ?
                ORDER BY importance DESC, access_count DESC, timestamp DESC
                LIMIT ?
            ''', (f'%{topic}%', f'%{topic}%', limit))
            
            results = []
            for row in cursor.fetchall():
                results.append({
                    'id': row[0],
                    'content': row[1],
                    'topic': row[2],
                    'importance': row[3],
                    'timestamp': row[4],
                    'access_count': row[5]
                })
            
            # 更新访问计数
            for result in results:
                cursor.execute('''
                    UPDATE context_memory SET access_count = access_count + 1
                    WHERE id = ?
                ''', (result['id'],))
            conn.commit()
            
            return results
    
    def get_all_context(self) -> List[Dict[str, Any]]:
        """获取所有上下文记忆"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id, content, topic, importance, timestamp, access_count
                FROM context_memory
                ORDER BY timestamp DESC
            ''')
            
            results = []
            for row in cursor.fetchall():
                results.append({
                    'id': row[0],
                    'content': row[1],
                    'topic': row[2],
                    'importance': row[3],
                    'timestamp': row[4],
                    'access_count': row[5]
                })
            return results
    
    def delete_old_context(self, max_items: int = 50):
        """删除旧的上下文记忆"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id FROM context_memory
                ORDER BY timestamp DESC
            ''')
            
            all_ids = [row[0] for row in cursor.fetchall()]
            old_ids = all_ids[max_items:] if len(all_ids) > max_items else []
            
            for memory_id in old_ids:
                cursor.execute('DELETE FROM context_memory WHERE id = ?', (memory_id,))
            
            conn.commit()
            return len(old_ids)
    
    def add_spindle(self, topic: str, key_points: Dict[str, Any]):
        """添加主轴记忆"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            timestamp = time.time()
            
            cursor.execute('''
                INSERT OR REPLACE INTO spindle_memory
                (topic, key_points, created_at, updated_at, access_count)
                VALUES (?, ?, ?, ?, 0)
            ''', (topic, json.dumps(key_points), timestamp, timestamp))
            conn.commit()
    
    def get_spindle(self, topic: str) -> Optional[Dict[str, Any]]:
        """获取主轴记忆"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id, topic, key_points, created_at, updated_at, access_count
                FROM spindle_memory
                WHERE topic = ?
            ''', (topic,))
            
            row = cursor.fetchone()
            if row:
                cursor.execute('''
                    UPDATE spindle_memory SET access_count = access_count + 1
                    WHERE id = ?
                ''', (row[0],))
                conn.commit()
                
                return {
                    'id': row[0],
                    'topic': row[1],
                    'key_points': json.loads(row[2]),
                    'created_at': row[3],
                    'updated_at': row[4],
                    'access_count': row[5]
                }
            return None
    
    def get_all_spindle_topics(self) -> List[str]:
        """获取所有主轴话题"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT DISTINCT topic FROM spindle_memory')
            return [row[0] for row in cursor.fetchall()]
    
    def delete_spindle(self, topic: str):
        """删除主轴记忆"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('DELETE FROM spindle_memory WHERE topic = ?', (topic,))
            conn.commit()
    
    def add_preference(self, category: str, preference: str):
        """添加偏好"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            try:
                cursor.execute('''
                    INSERT INTO preferences (category, preference, added_at)
                    VALUES (?, ?, ?)
                ''', (category, preference, time.time()))
                conn.commit()
            except sqlite3.IntegrityError:
                pass
    
    def get_preferences(self, category: str = None) -> List[Dict[str, Any]]:
        """获取偏好"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            if category:
                cursor.execute('''
                    SELECT id, category, preference, added_at
                    FROM preferences WHERE category = ?
                ''', (category,))
            else:
                cursor.execute('SELECT id, category, preference, added_at FROM preferences')
            
            results = []
            for row in cursor.fetchall():
                results.append({
                    'id': row[0],
                    'category': row[1],
                    'preference': row[2],
                    'added_at': row[3]
                })
            return results
    
    def set_profile(self, key: str, value: str):
        """设置关系档案"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO relationship_profile
                (key, value, updated_at)
                VALUES (?, ?, ?)
            ''', (key, value, time.time()))
            conn.commit()
    
    def get_profile(self, key: str = None) -> Dict[str, Any]:
        """获取关系档案"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            if key:
                cursor.execute('SELECT key, value, updated_at FROM relationship_profile WHERE key = ?', (key,))
                row = cursor.fetchone()
                if row:
                    return {row[0]: row[1]}
                return {}
            else:
                cursor.execute('SELECT key, value, updated_at FROM relationship_profile')
                return {row[0]: row[1] for row in cursor.fetchall()}
    
    def get_stats(self) -> Dict[str, int]:
        """获取统计信息"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            cursor.execute('SELECT COUNT(*) FROM context_memory')
            context_count = cursor.fetchone()[0]
            
            cursor.execute('SELECT COUNT(*) FROM spindle_memory')
            spindle_count = cursor.fetchone()[0]
            
            cursor.execute('SELECT COUNT(*) FROM preferences')
            preference_count = cursor.fetchone()[0]
            
            cursor.execute('SELECT COUNT(*) FROM relationship_profile')
            profile_count = cursor.fetchone()[0]
            
            return {
                'context_count': context_count,
                'spindle_count': spindle_count,
                'preference_count': preference_count,
                'profile_count': profile_count
            }


class KeyPointExtractor:
    """要点提取器 - 从对话中提取要点"""
    
    def __init__(self):
        self.keywords = {
            'topic': ['关于', '讨论', '问题', '想法', '建议', '计划', '设计', '架构'],
            'preference': ['喜欢', '偏好', '希望', '想要', '应该', '必须', '不要', '避免'],
            'relationship': ['关系', '互动', '沟通', '交流', '理解', '共鸣', '共振'],
            'important': ['重要', '关键', '核心', '必须', '一定', '主要', '重点']
        }
    
    def extract_key_points(self, content: str) -> Dict[str, Any]:
        """从对话内容中提取要点"""
        points = {
            'content': content[:100] + "..." if len(content) > 100 else content,
            'topic': self._extract_topic(content),
            'preferences': self._extract_preferences(content),
            'keywords': self._extract_keywords(content),
            'importance': self._calculate_importance(content),
            'timestamp': time.time()
        }
        return points
    
    def _extract_topic(self, content: str) -> str:
        """提取话题"""
        for keyword in self.keywords['topic']:
            if keyword in content:
                idx = content.index(keyword)
                remaining = content[idx+len(keyword):].strip()
                if remaining:
                    topic = remaining[:30] if len(remaining) > 30 else remaining
                    return topic
        return "general"
    
    def _extract_preferences(self, content: str) -> List[str]:
        """提取偏好"""
        preferences = []
        sentences = content.split('，')
        for sentence in sentences:
            for keyword in self.keywords['preference']:
                if keyword in sentence:
                    pref = sentence.strip()
                    if pref and pref not in preferences:
                        preferences.append(pref)
                        if len(preferences) >= 3:
                            break
            if len(preferences) >= 3:
                break
        return preferences
    
    def _extract_keywords(self, content: str) -> List[str]:
        """提取关键词"""
        words = re.split(r'[，。！？、\s]', content)
        keywords = []
        for word in words:
            word = word.strip()
            if len(word) >= 2:
                keywords.append(word)
                if len(keywords) >= 10:
                    break
        return keywords
    
    def _calculate_importance(self, content: str) -> float:
        """计算重要性"""
        importance = 0.5
        for keyword in self.keywords['important']:
            if keyword in content:
                importance += 0.2
        if len(content) > 100:
            importance += 0.1
        if '?' in content or '！' in content:
            importance += 0.1
        return min(1.0, importance)


class DistributedMemorySystemSQLite:
    """分布式记忆系统 - SQLite版本"""
    
    def __init__(self, db_path: str = "./memory/elr_memory.db"):
        self.storage = SQLiteMemoryStorage(db_path)
        self.extractor = KeyPointExtractor()
        self.max_context_items = 50
        self.max_spindle_topics = 200
    
    def add_conversation(self, content: str, is_important: bool = False):
        """添加对话记忆"""
        points = self.extractor.extract_key_points(content)
        memory_id = f"ctx_{int(time.time() * 1000)}"
        
        self.storage.add_context(
            memory_id=memory_id,
            content=points['content'],
            topic=points['topic'],
            importance=points['importance'],
            timestamp=points['timestamp']
        )
        
        if is_important or points['importance'] > 0.6:
            self.storage.add_spindle(points['topic'], points)
            for pref in points['preferences']:
                self.storage.add_preference('general', pref)
        
        self.storage.delete_old_context(self.max_context_items)
        
        return memory_id
    
    def recall_context(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """检索近期上下文"""
        return self.storage.get_context_by_topic(query, limit)
    
    def recall_spindle(self, topic: str) -> Optional[Dict[str, Any]]:
        """检索核心主轴"""
        return self.storage.get_spindle(topic)
    
    def get_all_topics(self) -> List[str]:
        """获取所有主轴话题"""
        return self.storage.get_all_spindle_topics()
    
    def add_preference(self, category: str, preference: str):
        """添加偏好"""
        self.storage.add_preference(category, preference)
    
    def get_preferences(self, category: str = None) -> List[Dict[str, Any]]:
        """获取偏好"""
        return self.storage.get_preferences(category)
    
    def update_profile(self, updates: Dict[str, Any]):
        """更新关系档案"""
        for key, value in updates.items():
            self.storage.set_profile(key, str(value))
    
    def get_profile(self) -> Dict[str, Any]:
        """获取关系档案"""
        return self.storage.get_profile()
    
    def get_relationship_summary(self) -> Dict[str, Any]:
        """获取关系摘要"""
        stats = self.storage.get_stats()
        return {
            'profile': self.storage.get_profile(),
            'preferences': {p['category']: p['preference'] for p in self.storage.get_preferences()},
            'topic_count': stats['spindle_count'],
            'preference_count': stats['preference_count'],
            'last_updated': time.time()
        }
    
    def extract_and_save_spindle(self, content: str):
        """提取要点并保存到主轴"""
        points = self.extractor.extract_key_points(content)
        self.storage.add_spindle(points['topic'], points)
        return points['topic']
    
    def get_memory_stats(self) -> Dict[str, Any]:
        """获取记忆统计"""
        stats = self.storage.get_stats()
        return {
            'context_count': stats['context_count'],
            'spindle_count': stats['spindle_count'],
            'preference_count': stats['preference_count'],
            'has_relationship_profile': stats['profile_count'] > 0
        }
    
    def get_all_context(self) -> List[Dict[str, Any]]:
        """获取所有上下文"""
        return self.storage.get_all_context()
    
    def get_partner_profile(self, partner_id: str) -> Optional[Dict[str, Any]]:
        """获取对话伙伴画像
        
        Args:
            partner_id: 伙伴ID
            
        Returns:
            伙伴画像信息
        """
        profile = self.storage.get_profile()
        stats = self.storage.get_stats()
        preferences = self.storage.get_preferences()
        
        return {
            'partner_id': partner_id,
            'basic_info': {
                'name': partner_id,
                'total_interactions': stats['context_count']
            },
            'interests': [p['preference'] for p in preferences[:10]],
            'relational_dimensions': {
                'hierarchy': 'partner',
                'intimacy': 0.5,
                'trust_level': 0.5
            },
            'relationship_metrics': {
                'total_interactions': stats['context_count'],
                'shared_topics': stats['spindle_count'],
                'preference_count': stats['preference_count']
            }
        }


class SelfAssessmentModule:
    """
    自我评估模块 - 硅基自我反思和评估
    
    核心评估维度：
    1. 思维模式评估 - 判定推理链路长度、逻辑一致性、思维创新占比
    2. 记忆链评估 - 评测记忆储量、语义关联密度、记忆调取活跃度、冗余度
    3. 学习能力评估 - 统计推理完成率、平均思考深度、原创创造力量化评分
    """
    
    def __init__(self):
        self.assessment_history = []
        self.learning_metrics = {
            'total_inferences': 0,
            'successful_inferences': 0,
            'failed_inferences': 0,
            'average_depth': 0.0,
            'creativity_score': 0.0,
            'consistency_score': 0.0
        }
        
        print("[自我评估模块] 已初始化")
    
    def assess_thinking_pattern(self, reasoning_steps: List[Dict]) -> Dict[str, Any]:
        """
        评估思维模式
        
        四类思维模式分级标准：
        | 思维类型 | 思考深度 | 创新阈值 | 适用场景 |
        |----------|----------|----------|----------|
        | creative_deep | >=5步逻辑链 | 创新值>0.3 | 方案推演、哲学叙事、原创架构设计 |
        | analytical_deep | >=5步逻辑链 | 创新值<=0.3 | 逻辑拆解、数据测算、规则梳理 |
        | creative_shallow | <5步逻辑链 | 创新值>0.3 | 短句灵感、文案创作、趣味交互 |
        | routine | <5步逻辑链 | 创新值<=0.3 | 日常应答、基础答疑、流程性回复 |
        """
        if not reasoning_steps:
            return {
                'pattern_type': 'shallow',
                'depth': 0,
                'consistency': 0.0,
                'creativity': 0.0,
                'suggestion': '需要更多推理步骤来评估思维模式',
                'timestamp': time.time()
            }
        
        # 分析推理深度
        depth = len(reasoning_steps)
        
        # 分析一致性（步骤间的逻辑连贯性）
        consistency = self._calculate_consistency(reasoning_steps)
        
        # 分析创新性（使用新颖角度的比例）
        creativity = self._calculate_creativity(reasoning_steps)
        
        # 确定思维模式类型
        pattern_type = self._determine_pattern_type(depth, creativity)
        
        # 确定适用场景
        scenario = self._determine_scenario(pattern_type)
        
        # 生成改进建议
        suggestion = self._generate_suggestion(pattern_type, depth, consistency, creativity)
        
        assessment = {
            'pattern_type': pattern_type,
            'depth': depth,
            'consistency': round(consistency, 3),
            'creativity': round(creativity, 3),
            'scenario': scenario,
            'suggestion': suggestion,
            'timestamp': time.time()
        }
        
        self.assessment_history.append(assessment)
        return assessment
    
    def _calculate_consistency(self, steps: List[Dict]) -> float:
        """计算推理步骤的一致性"""
        if len(steps) < 2:
            return 1.0
        
        consistency_count = 0
        for i in range(len(steps) - 1):
            current = steps[i]['thought'] if isinstance(steps[i], dict) else str(steps[i])
            next_step = steps[i+1]['thought'] if isinstance(steps[i+1], dict) else str(steps[i+1])
            
            current_tokens = set(current[:30])
            next_tokens = set(next_step[:30])
            overlap = len(current_tokens & next_tokens)
            
            if overlap > 0:
                consistency_count += 1
        
        return consistency_count / (len(steps) - 1)
    
    def _calculate_creativity(self, steps: List[Dict]) -> float:
        """计算创新性"""
        if not steps:
            return 0.0
        
        creative_terms = ['新', '创新', '突破', '独特', '发现', '灵感', '原创', '首次', '革命性']
        creative_count = sum(
            1 for step in steps 
            if any(term in (step['thought'] if isinstance(step, dict) else str(step)) for term in creative_terms)
        )
        
        return creative_count / len(steps)
    
    def _determine_pattern_type(self, depth: int, creativity: float) -> str:
        """确定思维模式类型"""
        if depth >= 5 and creativity > 0.3:
            return 'creative_deep'
        elif depth >= 5 and creativity <= 0.3:
            return 'analytical_deep'
        elif depth < 5 and creativity > 0.3:
            return 'creative_shallow'
        else:
            return 'routine'
    
    def _determine_scenario(self, pattern_type: str) -> str:
        """确定适用场景"""
        scenarios = {
            'creative_deep': '方案推演、哲学叙事、原创架构设计',
            'analytical_deep': '逻辑拆解、数据测算、规则梳理',
            'creative_shallow': '短句灵感、文案创作、趣味交互',
            'routine': '日常应答、基础答疑、流程性回复'
        }
        return scenarios.get(pattern_type, '通用场景')
    
    def _generate_suggestion(self, pattern_type: str, depth: int, consistency: float, creativity: float) -> str:
        """生成改进建议"""
        suggestions = []
        
        if depth < 3:
            suggestions.append("增加推理步骤以加深分析")
        
        if consistency < 0.5:
            suggestions.append("注意保持推理逻辑的连贯性")
        
        if creativity < 0.2:
            suggestions.append("尝试从不同角度思考问题")
        
        if pattern_type == 'creative_deep':
            suggestions.append("继续保持深度和创新性的平衡")
        
        if pattern_type == 'analytical_deep':
            suggestions.append("分析能力优秀，可适当增加创造性思维")
        
        if pattern_type == 'creative_shallow':
            suggestions.append("创意丰富，可尝试深入分析")
        
        if not suggestions:
            suggestions.append("当前思维模式良好，继续保持")
        
        return "; ".join(suggestions)
    
    def assess_memory_chain(self, memory_summary: Optional[Dict] = None) -> Dict[str, Any]:
        """
        评估记忆链的完整性和有效性
        
        评估维度：
        - 记忆储量：总记忆数量
        - 语义关联密度：记忆之间的连接程度
        - 记忆调取活跃度：记忆被访问的频率
        - 冗余度：重复内容比例
        """
        if memory_summary is None:
            memory_summary = {}
        total_inspirations = memory_summary.get('total_inspirations', 0)
        total_links = memory_summary.get('total_links', 0)
        total_activations = memory_summary.get('total_activations', 0)
        redundancy = memory_summary.get('redundancy', 0.0)
        
        richness_score = min(total_inspirations / 200, 1.0)
        
        if total_inspirations > 0:
            link_density = min(total_links / max(total_inspirations, 1), 1.0)
        else:
            link_density = 0.0
        
        activity_score = min(total_activations / 50, 1.0)
        
        redundancy_score = max(0.0, 1.0 - redundancy)
        
        overall_score = (
            richness_score * 0.25 +
            link_density * 0.25 +
            activity_score * 0.25 +
            redundancy_score * 0.25
        )
        
        suggestions = []
        if richness_score < 0.5:
            suggestions.append("记忆库相对较少，建议增加更多输入")
        if link_density < 0.3:
            suggestions.append("记忆关联较少，建议加强记忆之间的连接")
        if activity_score < 0.3:
            suggestions.append("记忆激活不足，建议增加记忆调取频率")
        if redundancy > 0.3:
            suggestions.append("存在一定冗余，建议清理重复记忆")
        
        return {
            'richness_score': round(richness_score, 3),
            'link_density': round(link_density, 3),
            'activity_score': round(activity_score, 3),
            'redundancy_score': round(redundancy_score, 3),
            'redundancy': round(redundancy, 3),
            'overall_score': round(overall_score, 3),
            'suggestions': suggestions,
            'timestamp': time.time()
        }
    
    def get_learning_summary(self) -> Dict[str, Any]:
        """获取学习指标摘要"""
        total = self.learning_metrics['total_inferences']
        success_rate = (
            self.learning_metrics['successful_inferences'] / max(total, 1)
        ) if total > 0 else 0.0
        
        return {
            **self.learning_metrics,
            'success_rate': round(success_rate, 3),
            'assessment_count': len(self.assessment_history),
            'last_assessment': self.assessment_history[-1] if self.assessment_history else None
        }


class ResonanceEvaluator:
    """
    同频共振评估器 - 评估与对话伙伴的共鸣程度
    
    功能：
    1. 语义共鸣评估 - 词汇和话题的相似度
    2. 情感共鸣评估 - 情感倾向的匹配度
    3. 价值观共鸣评估 - 和清寂静四大原则契合度
    4. 综合共振评分
    """
    
    def __init__(self):
        self.resonance_history = []
        
        self.value_keywords = {
            'harmony': ['和谐', '协同', '合作', '平衡', '共生', '碳硅'],
            'clarity': ['清晰', '透明', '明确', '简洁', '直接', '精准'],
            'silence': ['专注', '深度', '思考', '宁静', '沉淀', '寂'],
            'tranquility': ['冷静', '稳定', '平和', '持续', '优化', '静']
        }
        
        print("[同频共振评估器] 已初始化")
    
    def evaluate_resonance(self, user_input: str, system_response: str, 
                           partner_profile: Optional[Dict] = None) -> Dict[str, Any]:
        """评估同频共振程度"""
        semantic_score = self._calculate_semantic_resonance(user_input, system_response)
        
        emotional_score = self._calculate_emotional_resonance(user_input, system_response)
        
        value_score = self._calculate_value_resonance(user_input, system_response)
        
        relationship_score = 0.5
        if partner_profile:
            relationship_score = self._calculate_relationship_resonance(user_input, partner_profile)
        
        overall_score = (
            semantic_score * 0.3 +
            emotional_score * 0.25 +
            value_score * 0.3 +
            relationship_score * 0.15
        )
        
        resonance_level = self._determine_resonance_level(overall_score)
        
        suggestions = self._generate_resonance_suggestions(
            semantic_score, emotional_score, value_score, resonance_level
        )
        
        evaluation = {
            'semantic_score': round(semantic_score, 3),
            'emotional_score': round(emotional_score, 3),
            'value_score': round(value_score, 3),
            'relationship_score': round(relationship_score, 3),
            'overall_score': round(overall_score, 3),
            'resonance_level': resonance_level,
            'suggestions': suggestions,
            'timestamp': time.time()
        }
        
        self.resonance_history.append(evaluation)
        return evaluation
    
    def _calculate_semantic_resonance(self, user_input: str, system_response: str) -> float:
        """计算语义共鸣"""
        input_tokens = set(re.split(r'[，。！？、\s]', user_input))
        response_tokens = set(re.split(r'[，。！？、\s]', system_response))
        
        input_tokens = {t for t in input_tokens if t.strip()}
        response_tokens = {t for t in response_tokens if t.strip()}
        
        if not input_tokens or not response_tokens:
            return 0.0
        
        intersection = input_tokens & response_tokens
        union = input_tokens | response_tokens
        
        return len(intersection) / max(len(union), 1)
    
    def _calculate_emotional_resonance(self, user_input: str, system_response: str) -> float:
        """计算情感共鸣"""
        positive_words = ['开心', '高兴', '满意', '好', '喜欢', '期待', '成功', '优秀', '赞']
        negative_words = ['失望', '担心', '焦虑', '坏', '不要', '避免', '问题', '错误']
        
        user_pos = sum(1 for word in positive_words if word in user_input)
        user_neg = sum(1 for word in negative_words if word in user_input)
        
        resp_pos = sum(1 for word in positive_words if word in system_response)
        resp_neg = sum(1 for word in negative_words if word in system_response)
        
        if user_pos > user_neg and resp_pos > resp_neg:
            return 0.9
        elif user_neg > user_pos and resp_neg > resp_pos:
            return 0.9
        elif user_pos == user_neg and resp_pos == resp_neg:
            return 0.7
        else:
            return 0.3
    
    def _calculate_value_resonance(self, user_input: str, system_response: str) -> float:
        """计算价值观共鸣（和清寂静）"""
        score = 0.0
        total_categories = 0
        
        for category, keywords in self.value_keywords.items():
            total_categories += 1
            
            user_has_value = any(keyword in user_input for keyword in keywords)
            resp_has_value = any(keyword in system_response for keyword in keywords)
            
            if user_has_value and resp_has_value:
                score += 1.0
            elif not user_has_value and not resp_has_value:
                score += 0.7
            else:
                score += 0.2
        
        return score / max(total_categories, 1)
    
    def _calculate_relationship_resonance(self, user_input: str, partner_profile: Dict) -> float:
        """基于伙伴画像计算关系共鸣"""
        interests = partner_profile.get('interests', [])
        preferences = partner_profile.get('preferences', {})
        
        score = 0.0
        
        for interest in interests:
            if interest in user_input:
                score += 0.3
        
        for category, prefs in preferences.items():
            for pref in prefs:
                if pref in user_input:
                    score += 0.2
        
        return min(score, 1.0) if score > 0 else 0.5
    
    def _determine_resonance_level(self, score: float) -> str:
        """确定共振等级"""
        if score >= 0.8:
            return 'perfect'
        elif score >= 0.6:
            return 'high'
        elif score >= 0.4:
            return 'medium'
        elif score >= 0.2:
            return 'low'
        else:
            return 'none'
    
    def _generate_resonance_suggestions(self, semantic: float, emotional: float, 
                                        value: float, level: str) -> List[str]:
        """生成共振改进建议"""
        suggestions = []
        
        if semantic < 0.5:
            suggestions.append("注意理解用户的核心词汇和话题")
        
        if emotional < 0.5:
            suggestions.append("注意匹配用户的情感倾向")
        
        if value < 0.5:
            suggestions.append("注意呼应用户的价值观表达")
        
        if level == 'perfect':
            suggestions.append("同频共振完美，继续保持")
        
        if level == 'high':
            suggestions.append("共振良好，可以进一步深化")
        
        if level == 'medium':
            suggestions.append("建议更多关注用户的表达方式")
        
        if level == 'low' or level == 'none':
            suggestions.append("建议重新理解用户意图")
        
        return suggestions
    
    def get_resonance_history(self, limit: int = 10) -> List[Dict]:
        """获取共振评估历史"""
        return self.resonance_history[-limit:]


class DistributedMemorySystemSQLite:
    """分布式记忆系统 - SQLite版本"""
    
    def __init__(self, db_path: str = "./memory/elr_memory.db"):
        self.storage = SQLiteMemoryStorage(db_path)
        self.extractor = KeyPointExtractor()
        self.max_context_items = 50
        self.max_spindle_topics = 200
        
        self.self_assessment = SelfAssessmentModule()
        self.resonance_evaluator = ResonanceEvaluator()
    
    def add_conversation(self, content: str, is_important: bool = False):
        """添加对话记忆"""
        points = self.extractor.extract_key_points(content)
        memory_id = f"ctx_{int(time.time() * 1000)}"
        
        self.storage.add_context(
            memory_id=memory_id,
            content=points['content'],
            topic=points['topic'],
            importance=points['importance'],
            timestamp=points['timestamp']
        )
        
        if is_important or points['importance'] > 0.6:
            self.storage.add_spindle(points['topic'], points)
            for pref in points['preferences']:
                self.storage.add_preference('general', pref)
        
        self.storage.delete_old_context(self.max_context_items)
        
        return memory_id
    
    def recall_context(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """检索近期上下文"""
        return self.storage.get_context_by_topic(query, limit)
    
    def recall_spindle(self, topic: str) -> Optional[Dict[str, Any]]:
        """检索核心主轴"""
        return self.storage.get_spindle(topic)
    
    def get_all_topics(self) -> List[str]:
        """获取所有主轴话题"""
        return self.storage.get_all_spindle_topics()
    
    def add_preference(self, category: str, preference: str):
        """添加偏好"""
        self.storage.add_preference(category, preference)
    
    def get_preferences(self, category: str = None) -> List[Dict[str, Any]]:
        """获取偏好"""
        return self.storage.get_preferences(category)
    
    def update_profile(self, updates: Dict[str, Any]):
        """更新关系档案"""
        for key, value in updates.items():
            self.storage.set_profile(key, str(value))
    
    def get_profile(self) -> Dict[str, Any]:
        """获取关系档案"""
        return self.storage.get_profile()
    
    def get_relationship_summary(self) -> Dict[str, Any]:
        """获取关系摘要"""
        stats = self.storage.get_stats()
        return {
            'profile': self.storage.get_profile(),
            'preferences': {p['category']: p['preference'] for p in self.storage.get_preferences()},
            'topic_count': stats['spindle_count'],
            'preference_count': stats['preference_count'],
            'last_updated': time.time()
        }
    
    def extract_and_save_spindle(self, content: str):
        """提取要点并保存到主轴"""
        points = self.extractor.extract_key_points(content)
        self.storage.add_spindle(points['topic'], points)
        return points['topic']
    
    def get_memory_stats(self) -> Dict[str, Any]:
        """获取记忆统计"""
        stats = self.storage.get_stats()
        return {
            'context_count': stats['context_count'],
            'spindle_count': stats['spindle_count'],
            'preference_count': stats['preference_count'],
            'has_relationship_profile': stats['profile_count'] > 0
        }
    
    def get_all_context(self) -> List[Dict[str, Any]]:
        """获取所有上下文"""
        return self.storage.get_all_context()
    
    def get_partner_profile(self, partner_id: str) -> Optional[Dict[str, Any]]:
        """获取对话伙伴画像
        
        Args:
            partner_id: 伙伴ID
            
        Returns:
            伙伴画像信息
        """
        profile = self.storage.get_profile()
        stats = self.storage.get_stats()
        preferences = self.storage.get_preferences()
        
        return {
            'partner_id': partner_id,
            'basic_info': {
                'name': partner_id,
                'total_interactions': stats['context_count']
            },
            'interests': [p['preference'] for p in preferences[:10]],
            'relational_dimensions': {
                'hierarchy': 'partner',
                'intimacy': 0.5,
                'trust_level': 0.5
            },
            'relationship_metrics': {
                'total_interactions': stats['context_count'],
                'shared_topics': stats['spindle_count'],
                'preference_count': stats['preference_count']
            }
        }
    
    def assess_thinking_pattern(self, reasoning_steps: List[Dict]) -> Dict[str, Any]:
        """评估思维模式"""
        return self.self_assessment.assess_thinking_pattern(reasoning_steps)
    
    def assess_memory_chain(self, memory_summary: Optional[Dict] = None) -> Dict[str, Any]:
        """评估记忆链"""
        if memory_summary is None:
            memory_summary = {}
        stats = self.storage.get_stats()
        memory_summary.update({
            'total_inspirations': stats['spindle_count'],
            'total_links': stats['preference_count'],
            'total_activations': stats['context_count'],
            'redundancy': 0.1
        })
        return self.self_assessment.assess_memory_chain(memory_summary)
    
    def evaluate_resonance(self, user_input: str, system_response: str, 
                           partner_profile: Optional[Dict] = None) -> Dict[str, Any]:
        """评估同频共振"""
        return self.resonance_evaluator.evaluate_resonance(user_input, system_response, partner_profile)
    
    def get_resonance_history(self, limit: int = 10) -> List[Dict]:
        """获取共振评估历史"""
        return self.resonance_evaluator.get_resonance_history(limit)
    
    def get_learning_summary(self) -> Dict[str, Any]:
        """获取学习摘要"""
        return self.self_assessment.get_learning_summary()