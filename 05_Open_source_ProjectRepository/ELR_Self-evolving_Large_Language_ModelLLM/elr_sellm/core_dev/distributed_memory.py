"""
ELR-SELLM 分布式记忆系统 - 完整架构实现（SQLite存储版）

双轨记忆体系：
1. 核心主轴记忆 CoreSpindleMemory - 主体长效基底记忆
2. 对话伙伴记忆 PartnerProfileSystem - 外部交互靶向记忆

自我评估模块：
- 思维模式评估
- 记忆链评估
- 学习能力评估

间性关系记忆（碳硅协同专用）：
- 层级关系、情绪适配、协作默契、认知差、信任梯度、长期诉求

回游记忆机制：
- 多轮上下文对话后才进行深刻记忆，而非每轮都记忆

存储方式：SQLite（更健壮的持久化方案）
"""

from typing import Dict, List, Any, Optional, Tuple
import json
import time
import os
import re
import sqlite3


# ==================== SQLite存储层 ====================

class SQLiteMemoryStorage:
    """SQLite记忆存储 - 更健壮的持久化方案"""
    
    def __init__(self, db_path: str = "./memory/elr_memory.db"):
        self.db_path = db_path
        if db_path != ":memory:":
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
                    preferences TEXT,
                    keywords TEXT,
                    importance REAL DEFAULT 0.5,
                    emotion TEXT,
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
                    importance REAL DEFAULT 0.5,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    access_count INTEGER DEFAULT 0
                )
            ''')
            
            # 数据库迁移：检查并添加缺失的列
            self._migrate_database(cursor)
            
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
            
            # 互动模式记录表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS interaction_patterns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    partner_id TEXT NOT NULL,
                    content TEXT,
                    duration REAL DEFAULT 0.0,
                    timestamp REAL NOT NULL
                )
            ''')
            
            # 伙伴画像表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS partner_profiles (
                    partner_id TEXT PRIMARY KEY,
                    basic_info TEXT,
                    preferences TEXT,
                    interests TEXT,
                    relational_dimensions TEXT,
                    emotional_adaptation TEXT,
                    cognitive_gap TEXT,
                    trust_gradient TEXT,
                    long_term_goals TEXT,
                    relationship_metrics TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                )
            ''')
            
            # 项目记忆表（树干层级）
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS project_memory (
                    project_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT,
                    status TEXT DEFAULT 'active',
                    progress REAL DEFAULT 0.0,
                    priority TEXT DEFAULT 'medium',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    last_interaction REAL,
                    interaction_count INTEGER DEFAULT 0,
                    associated_spindles TEXT,
                    key_points TEXT
                )
            ''')
            
            # 索引
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_context_topic ON context_memory(topic)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_context_timestamp ON context_memory(timestamp)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_spindle_topic ON spindle_memory(topic)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_preferences_category ON preferences(category)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_interaction_partner ON interaction_patterns(partner_id)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_project_status ON project_memory(status)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_project_priority ON project_memory(priority)')
            
            conn.commit()
    
    def add_context(self, memory_id: str, content: str, topic: str, preferences: List[str], 
                    keywords: List[str], importance: float, emotion: str, timestamp: float):
        """添加上下文记忆"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # 先检查表结构
            cursor.execute("PRAGMA table_info(context_memory)")
            columns = {row[1] for row in cursor.fetchall()}
            
            # 构建插入语句
            insert_cols = ['id', 'content', 'topic']
            values_placeholders = ['?', '?', '?']
            values_list = [memory_id, content, topic]
            
            # 添加可选列
            optional_cols = [
                ('preferences', json.dumps(preferences)),
                ('keywords', json.dumps(keywords)),
                ('importance', importance),
                ('emotion', emotion),
                ('timestamp', timestamp),
                ('access_count', 0)
            ]
            
            for col_name, col_value in optional_cols:
                if col_name in columns:
                    insert_cols.append(col_name)
                    values_placeholders.append('?')
                    values_list.append(col_value)
            
            # 确保至少有 timestamp 和 access_count（如果存在的话）
            if 'timestamp' in columns and 'timestamp' not in insert_cols:
                # timestamp 已经在上面添加了
                pass
            elif 'timestamp' in columns:
                insert_cols.append('timestamp')
                values_placeholders.append('?')
                values_list.append(timestamp)
            
            if 'access_count' in columns and 'access_count' not in insert_cols:
                insert_cols.append('access_count')
                values_placeholders.append('?')
                values_list.append(0)
            
            # 构建完整的查询
            query = f'''
                INSERT OR REPLACE INTO context_memory
                ({', '.join(insert_cols)})
                VALUES ({', '.join(values_placeholders)})
            '''
            
            cursor.execute(query, values_list)
            conn.commit()
    
    def get_context_by_topic(self, topic: str, limit: int = 10) -> List[Dict[str, Any]]:
        """按话题检索上下文"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # 先检查表结构
            cursor.execute("PRAGMA table_info(context_memory)")
            columns = {row[1]: i for i, row in enumerate(cursor.fetchall())}
            
            # 构建查询语句
            select_cols = ['id', 'content', 'topic']
            optional_cols = ['preferences', 'keywords', 'importance', 'emotion', 'timestamp', 'access_count']
            for col in optional_cols:
                if col in columns:
                    select_cols.append(col)
            
            query = f'''
                SELECT {', '.join(select_cols)}
                FROM context_memory
                WHERE topic LIKE ? OR content LIKE ?
                ORDER BY timestamp DESC
                LIMIT ?
            '''
            
            cursor.execute(query, (f'%{topic}%', f'%{topic}%', limit))
            
            results = []
            for row in cursor.fetchall():
                # 构建结果字典
                result = {'id': row[0], 'content': row[1], 'topic': row[2], 'relevance': 0.0}
                
                # 处理可选列
                idx = 3
                for col in optional_cols:
                    if col in columns and idx < len(row):
                        if col in ['preferences', 'keywords']:
                            # 尝试解析 JSON，如果失败则返回默认值
                            try:
                                result[col] = json.loads(row[idx]) if row[idx] is not None else []
                            except (json.JSONDecodeError, TypeError):
                                result[col] = []
                        else:
                            result[col] = row[idx]
                        idx += 1
                    else:
                        # 使用默认值
                        if col == 'importance':
                            result[col] = 0.5
                        elif col in ['preferences', 'keywords']:
                            result[col] = []
                        else:
                            result[col] = None
                
                results.append(result)
            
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
            
            # 先检查表结构
            cursor.execute("PRAGMA table_info(context_memory)")
            columns = {row[1]: i for i, row in enumerate(cursor.fetchall())}
            
            # 构建查询语句
            select_cols = ['id', 'content', 'topic']
            optional_cols = ['preferences', 'keywords', 'importance', 'emotion', 'timestamp', 'access_count']
            for col in optional_cols:
                if col in columns:
                    select_cols.append(col)
            
            query = f'''
                SELECT {', '.join(select_cols)}
                FROM context_memory
                ORDER BY timestamp DESC
            '''
            
            cursor.execute(query)
            
            results = []
            for row in cursor.fetchall():
                # 构建结果字典
                result = {'id': row[0], 'content': row[1], 'topic': row[2]}
                
                # 处理可选列
                idx = 3
                for col in optional_cols:
                    if col in columns and idx < len(row):
                        if col in ['preferences', 'keywords']:
                            # 尝试解析 JSON，如果失败则返回默认值
                            try:
                                result[col] = json.loads(row[idx]) if row[idx] is not None else []
                            except (json.JSONDecodeError, TypeError):
                                result[col] = []
                        else:
                            result[col] = row[idx]
                        idx += 1
                    else:
                        # 使用默认值
                        if col == 'importance':
                            result[col] = 0.5
                        elif col in ['preferences', 'keywords']:
                            result[col] = []
                        else:
                            result[col] = None
                
                results.append(result)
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
            importance = key_points.get('importance', 0.5)
            
            # 先检查表结构
            cursor.execute("PRAGMA table_info(spindle_memory)")
            columns = {row[1] for row in cursor.fetchall()}
            
            # 构建插入语句
            insert_cols = ['topic', 'key_points', 'created_at', 'updated_at', 'access_count']
            values_placeholders = ['?', '?', '?', '?', '0']
            values_list = [topic, json.dumps(key_points), timestamp, timestamp]
            
            # 添加 importance 列（如果存在）
            if 'importance' in columns:
                # 在 created_at 之前插入 importance
                idx = insert_cols.index('created_at')
                insert_cols.insert(idx, 'importance')
                values_placeholders.insert(idx, '?')
                values_list.insert(idx, importance)
            
            # 构建完整的查询
            query = f'''
                INSERT OR REPLACE INTO spindle_memory
                ({', '.join(insert_cols)})
                VALUES ({', '.join(values_placeholders)})
            '''
            
            cursor.execute(query, values_list)
            conn.commit()
    
    def get_spindle(self, topic: str) -> Optional[Dict[str, Any]]:
        """获取主轴记忆"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # 先检查表结构
            cursor.execute("PRAGMA table_info(spindle_memory)")
            columns = [row[1] for row in cursor.fetchall()]
            
            # 构建查询语句
            if 'importance' in columns:
                query = '''
                    SELECT id, topic, key_points, importance, created_at, updated_at, access_count
                    FROM spindle_memory
                    WHERE topic = ?
                '''
            else:
                query = '''
                    SELECT id, topic, key_points, created_at, updated_at, access_count
                    FROM spindle_memory
                    WHERE topic = ?
                '''
            
            cursor.execute(query, (topic,))
            row = cursor.fetchone()
            
            if row:
                cursor.execute('''
                    UPDATE spindle_memory SET access_count = access_count + 1
                    WHERE id = ?
                ''', (row[0],))
                conn.commit()
                
                # 根据返回的列数构建结果
                if len(row) == 7:  # 有 importance 列
                    return {
                        'id': row[0],
                        'topic': row[1],
                        'key_points': json.loads(row[2]),
                        'importance': row[3],
                        'created_at': row[4],
                        'updated_at': row[5],
                        'access_count': row[6],
                        'points': json.loads(row[2]).get('keywords', [])
                    }
                else:  # 没有 importance 列
                    return {
                        'id': row[0],
                        'topic': row[1],
                        'key_points': json.loads(row[2]),
                        'importance': 0.5,  # 默认值
                        'created_at': row[3],
                        'updated_at': row[4],
                        'access_count': row[5],
                        'points': json.loads(row[2]).get('keywords', [])
                    }
            return None
    
    def search_spindles(self, query: str) -> List[Dict[str, Any]]:
        """搜索主轴记忆"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # 先检查表结构
            cursor.execute("PRAGMA table_info(spindle_memory)")
            columns = [row[1] for row in cursor.fetchall()]
            
            # 构建查询语句
            if 'importance' in columns:
                query_str = '''
                    SELECT id, topic, key_points, importance, created_at, updated_at, access_count
                    FROM spindle_memory
                    WHERE topic LIKE ? OR key_points LIKE ?
                    ORDER BY importance DESC, access_count DESC
                '''
            else:
                query_str = '''
                    SELECT id, topic, key_points, created_at, updated_at, access_count
                    FROM spindle_memory
                    WHERE topic LIKE ? OR key_points LIKE ?
                    ORDER BY access_count DESC
                '''
            
            cursor.execute(query_str, (f'%{query}%', f'%{query}%'))
            
            results = []
            for row in cursor.fetchall():  # 修复：使用 fetchall() 而不是 fetchone()
                if row:
                    key_points = json.loads(row[2])
                    match_score = 0.0
                    if query in row[1]:
                        match_score += 0.5
                    if query in row[2]:
                        match_score += 0.3
                    
                    # 根据列数构建结果
                    if len(row) == 7:
                        results.append({
                            'id': row[0],
                            'topic': row[1],
                            'key_points': key_points,
                            'importance': row[3],
                            'created_at': row[4],
                            'updated_at': row[5],
                            'access_count': row[6],
                            'match_score': match_score
                        })
                    else:
                        results.append({
                            'id': row[0],
                            'topic': row[1],
                            'key_points': key_points,
                            'importance': 0.5,
                            'created_at': row[3],
                            'updated_at': row[4],
                            'access_count': row[5],
                            'match_score': match_score
                        })
            return results
    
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
    
    def add_interaction_pattern(self, partner_id: str, content: str, duration: float = 0.0):
        """记录互动模式"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO interaction_patterns (partner_id, content, duration, timestamp)
                VALUES (?, ?, ?, ?)
            ''', (partner_id, content, duration, time.time()))
            conn.commit()
    
    def get_interaction_patterns(self, partner_id: str = None, limit: int = 100) -> List[Dict[str, Any]]:
        """获取互动模式记录"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            if partner_id:
                cursor.execute('''
                    SELECT id, partner_id, content, duration, timestamp
                    FROM interaction_patterns WHERE partner_id = ?
                    ORDER BY timestamp DESC LIMIT ?
                ''', (partner_id, limit))
            else:
                cursor.execute('''
                    SELECT id, partner_id, content, duration, timestamp
                    FROM interaction_patterns ORDER BY timestamp DESC LIMIT ?
                ''', (limit,))
            
            results = []
            for row in cursor.fetchall():
                results.append({
                    'id': row[0],
                    'partner_id': row[1],
                    'content': row[2],
                    'duration': row[3],
                    'timestamp': row[4]
                })
            return results
    
    def create_partner_profile(self, partner_id: str, initial_info: Dict = None):
        """创建伙伴画像"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            timestamp = time.time()
            default_profile = {
                'basic_info': initial_info or {},
                'preferences': {},
                'interests': [],
                'relational_dimensions': {
                    'hierarchy': 'equal',
                    'intimacy': 0.0,
                    'trust_level': 0.0,
                    'synergy_degree': 0.0,
                    'position_distance': 0.0,
                    'role_relation': 'peer'
                },
                'emotional_adaptation': {
                    'emotion_threshold': 0.5,
                    'sensitive_points': [],
                    'comfort_strategies': []
                },
                'cognitive_gap': {
                    'knowledge_gap': 0.0,
                    'blind_spots': [],
                    'philosophy_diff': []
                },
                'trust_gradient': {
                    'level': 0,
                    'privacy_access': 0.0,
                    'deep_talk_access': False
                },
                'long_term_goals': {
                    'objectives': [],
                    'project_plans': [],
                    'spiritual_needs': [],
                    'value_pursuits': []
                },
                'relationship_metrics': {
                    'total_interactions': 0,
                    'avg_interaction_length': 0.0,
                    'last_interaction_time': None,
                    'engagement_score': 0.0
                }
            }
            
            cursor.execute('''
                INSERT OR REPLACE INTO partner_profiles
                (partner_id, basic_info, preferences, interests, relational_dimensions,
                 emotional_adaptation, cognitive_gap, trust_gradient, long_term_goals,
                 relationship_metrics, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                partner_id,
                json.dumps(default_profile['basic_info']),
                json.dumps(default_profile['preferences']),
                json.dumps(default_profile['interests']),
                json.dumps(default_profile['relational_dimensions']),
                json.dumps(default_profile['emotional_adaptation']),
                json.dumps(default_profile['cognitive_gap']),
                json.dumps(default_profile['trust_gradient']),
                json.dumps(default_profile['long_term_goals']),
                json.dumps(default_profile['relationship_metrics']),
                timestamp,
                timestamp
            ))
            conn.commit()
    
    def update_partner_profile(self, partner_id: str, updates: Dict):
        """更新伙伴画像"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            cursor.execute('SELECT * FROM partner_profiles WHERE partner_id = ?', (partner_id,))
            row = cursor.fetchone()
            
            if row:
                profile = {
                    'basic_info': json.loads(row[1]),
                    'preferences': json.loads(row[2]),
                    'interests': json.loads(row[3]),
                    'relational_dimensions': json.loads(row[4]),
                    'emotional_adaptation': json.loads(row[5]),
                    'cognitive_gap': json.loads(row[6]),
                    'trust_gradient': json.loads(row[7]),
                    'long_term_goals': json.loads(row[8]),
                    'relationship_metrics': json.loads(row[9])
                }
                
                if 'basic_info' in updates:
                    profile['basic_info'].update(updates['basic_info'])
                if 'preferences' in updates:
                    for k, v in updates['preferences'].items():
                        if k not in profile['preferences']:
                            profile['preferences'][k] = []
                        if v not in profile['preferences'][k]:
                            profile['preferences'][k].append(v)
                if 'interests' in updates:
                    for interest in updates['interests']:
                        if interest not in profile['interests']:
                            profile['interests'].append(interest)
                if 'relational_dimensions' in updates:
                    profile['relational_dimensions'].update(updates['relational_dimensions'])
                if 'emotional_adaptation' in updates:
                    profile['emotional_adaptation'].update(updates['emotional_adaptation'])
                if 'cognitive_gap' in updates:
                    profile['cognitive_gap'].update(updates['cognitive_gap'])
                if 'trust_gradient' in updates:
                    profile['trust_gradient'].update(updates['trust_gradient'])
                if 'long_term_goals' in updates:
                    for k, vs in updates['long_term_goals'].items():
                        if k in profile['long_term_goals']:
                            for v in vs:
                                if v not in profile['long_term_goals'][k]:
                                    profile['long_term_goals'][k].append(v)
                
                cursor.execute('''
                    UPDATE partner_profiles
                    SET basic_info = ?, preferences = ?, interests = ?, relational_dimensions = ?,
                        emotional_adaptation = ?, cognitive_gap = ?, trust_gradient = ?,
                        long_term_goals = ?, relationship_metrics = ?, updated_at = ?
                    WHERE partner_id = ?
                ''', (
                    json.dumps(profile['basic_info']),
                    json.dumps(profile['preferences']),
                    json.dumps(profile['interests']),
                    json.dumps(profile['relational_dimensions']),
                    json.dumps(profile['emotional_adaptation']),
                    json.dumps(profile['cognitive_gap']),
                    json.dumps(profile['trust_gradient']),
                    json.dumps(profile['long_term_goals']),
                    json.dumps(profile['relationship_metrics']),
                    time.time(),
                    partner_id
                ))
                conn.commit()
    
    def get_partner_profile(self, partner_id: str) -> Optional[Dict]:
        """获取伙伴画像"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM partner_profiles WHERE partner_id = ?', (partner_id,))
            row = cursor.fetchone()
            
            if row:
                return {
                    'partner_id': row[0],
                    'basic_info': json.loads(row[1]),
                    'preferences': json.loads(row[2]),
                    'interests': json.loads(row[3]),
                    'relational_dimensions': json.loads(row[4]),
                    'emotional_adaptation': json.loads(row[5]),
                    'cognitive_gap': json.loads(row[6]),
                    'trust_gradient': json.loads(row[7]),
                    'long_term_goals': json.loads(row[8]),
                    'relationship_metrics': json.loads(row[9]),
                    'created_at': row[10],
                    'updated_at': row[11]
                }
            return None
    
    def get_all_partners(self) -> List[str]:
        """获取所有伙伴ID"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT partner_id FROM partner_profiles')
            return [row[0] for row in cursor.fetchall()]
    
    # ==================== 项目记忆（树干层级）操作 ====================
    
    def add_project(self, project_id: str, name: str, description: str = '', 
                    priority: str = 'medium'):
        """添加项目记忆"""
        now = time.time()
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO project_memory 
                (project_id, name, description, status, progress, priority, 
                 created_at, updated_at, last_interaction, interaction_count)
                VALUES (?, ?, ?, 'active', 0.0, ?, ?, ?, ?, 0)
            ''', (project_id, name, description, priority, now, now, now))
            conn.commit()
    
    def update_project(self, project_id: str, updates: Dict[str, Any]):
        """更新项目记忆"""
        now = time.time()
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            set_clauses = []
            params = []
            
            if 'name' in updates:
                set_clauses.append('name = ?')
                params.append(updates['name'])
            if 'description' in updates:
                set_clauses.append('description = ?')
                params.append(updates['description'])
            if 'status' in updates:
                set_clauses.append('status = ?')
                params.append(updates['status'])
            if 'progress' in updates:
                set_clauses.append('progress = ?')
                params.append(updates['progress'])
            if 'priority' in updates:
                set_clauses.append('priority = ?')
                params.append(updates['priority'])
            if 'associated_spindles' in updates:
                set_clauses.append('associated_spindles = ?')
                params.append(json.dumps(updates['associated_spindles']))
            if 'key_points' in updates:
                set_clauses.append('key_points = ?')
                params.append(json.dumps(updates['key_points']))
            
            set_clauses.append('updated_at = ?')
            params.append(now)
            
            if set_clauses:
                query = f'UPDATE project_memory SET {", ".join(set_clauses)} WHERE project_id = ?'
                params.append(project_id)
                cursor.execute(query, params)
                conn.commit()
    
    def record_project_interaction(self, project_id: str):
        """记录项目互动（用于多轮协同评估）"""
        now = time.time()
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE project_memory 
                SET last_interaction = ?, interaction_count = interaction_count + 1, updated_at = ?
                WHERE project_id = ?
            ''', (now, now, project_id))
            conn.commit()
    
    def get_project(self, project_id: str) -> Optional[Dict[str, Any]]:
        """获取项目详情"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM project_memory WHERE project_id = ?', (project_id,))
            row = cursor.fetchone()
            
            if row:
                return {
                    'project_id': row[0],
                    'name': row[1],
                    'description': row[2],
                    'status': row[3],
                    'progress': row[4],
                    'priority': row[5],
                    'created_at': row[6],
                    'updated_at': row[7],
                    'last_interaction': row[8],
                    'interaction_count': row[9],
                    'associated_spindles': json.loads(row[10]) if row[10] else [],
                    'key_points': json.loads(row[11]) if row[11] else {}
                }
            return None
    
    def get_all_projects(self, status_filter: str = None) -> List[Dict[str, Any]]:
        """获取所有项目"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            if status_filter:
                cursor.execute('SELECT * FROM project_memory WHERE status = ? ORDER BY priority DESC, updated_at DESC', 
                              (status_filter,))
            else:
                cursor.execute('SELECT * FROM project_memory ORDER BY priority DESC, updated_at DESC')
            
            projects = []
            for row in cursor.fetchall():
                projects.append({
                    'project_id': row[0],
                    'name': row[1],
                    'description': row[2],
                    'status': row[3],
                    'progress': row[4],
                    'priority': row[5],
                    'created_at': row[6],
                    'updated_at': row[7],
                    'last_interaction': row[8],
                    'interaction_count': row[9],
                    'associated_spindles': json.loads(row[10]) if row[10] else [],
                    'key_points': json.loads(row[11]) if row[11] else {}
                })
            return projects
    
    def search_projects(self, query: str) -> List[Dict[str, Any]]:
        """搜索项目"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT * FROM project_memory 
                WHERE name LIKE ? OR description LIKE ?
                ORDER BY updated_at DESC
            ''', (f'%{query}%', f'%{query}%'))
            
            projects = []
            for row in cursor.fetchall():
                projects.append({
                    'project_id': row[0],
                    'name': row[1],
                    'description': row[2],
                    'status': row[3],
                    'progress': row[4],
                    'priority': row[5],
                    'created_at': row[6],
                    'updated_at': row[7],
                    'last_interaction': row[8],
                    'interaction_count': row[9],
                    'associated_spindles': json.loads(row[10]) if row[10] else [],
                    'key_points': json.loads(row[11]) if row[11] else {}
                })
            return projects
    
    def delete_project(self, project_id: str):
        """删除项目"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('DELETE FROM project_memory WHERE project_id = ?', (project_id,))
            conn.commit()
    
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
            
            cursor.execute('SELECT COUNT(*) FROM partner_profiles')
            partner_count = cursor.fetchone()[0]
            
            cursor.execute('SELECT COUNT(*) FROM project_memory')
            project_count = cursor.fetchone()[0]
            
            return {
                'context_count': context_count,
                'spindle_count': spindle_count,
                'preference_count': preference_count,
                'profile_count': profile_count,
                'partner_count': partner_count,
                'project_count': project_count
            }
    
    def _migrate_database(self, cursor):
        """执行数据库迁移，检查并添加缺失的列"""
        # 检查 spindle_memory 表的列
        cursor.execute("PRAGMA table_info(spindle_memory)")
        spindle_columns = {row[1] for row in cursor.fetchall()}
        
        # 添加缺失的列
        if 'importance' not in spindle_columns:
            try:
                cursor.execute("ALTER TABLE spindle_memory ADD COLUMN importance REAL DEFAULT 0.5")
                print("[数据库迁移] 添加 spindle_memory.importance 列")
            except sqlite3.OperationalError:
                pass
        
        # 检查 context_memory 表的列
        cursor.execute("PRAGMA table_info(context_memory)")
        context_columns = {row[1] for row in cursor.fetchall()}
        
        # 添加缺失的列
        for col in ['preferences', 'keywords', 'emotion']:
            if col not in context_columns:
                try:
                    if col == 'preferences':
                        cursor.execute("ALTER TABLE context_memory ADD COLUMN preferences TEXT")
                    elif col == 'keywords':
                        cursor.execute("ALTER TABLE context_memory ADD COLUMN keywords TEXT")
                    elif col == 'emotion':
                        cursor.execute("ALTER TABLE context_memory ADD COLUMN emotion TEXT")
                    print(f"[数据库迁移] 添加 context_memory.{col} 列")
                except sqlite3.OperationalError:
                    pass
        
        # 检查 context_memory 是否有 importance 列
        if 'importance' not in context_columns:
            try:
                cursor.execute("ALTER TABLE context_memory ADD COLUMN importance REAL DEFAULT 0.5")
                print("[数据库迁移] 添加 context_memory.importance 列")
            except sqlite3.OperationalError:
                pass


# ==================== 要点提取器 ====================

class KeyPointExtractor:
    """要点提取器 - 从对话中提取要点"""
    
    def __init__(self):
        self.keywords = {
            'topic': ['关于', '讨论', '问题', '想法', '建议', '计划', '设计', '架构', '核心'],
            'preference': ['喜欢', '偏好', '希望', '想要', '应该', '必须', '不要', '避免'],
            'relationship': ['关系', '互动', '沟通', '交流', '理解', '共鸣', '共振'],
            'important': ['重要', '关键', '核心', '必须', '一定', '主要', '重点'],
            'emotion': ['开心', '高兴', '满意', '失望', '担心', '焦虑', '期待', '希望']
        }
    
    def extract_key_points(self, content: str) -> Dict[str, Any]:
        """从对话内容中提取要点"""
        points = {
            'content': content[:100] + "..." if len(content) > 100 else content,
            'topic': self._extract_topic(content),
            'preferences': self._extract_preferences(content),
            'keywords': self._extract_keywords(content),
            'importance': self._calculate_importance(content),
            'emotion': self._extract_emotion(content),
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
    
    def _extract_emotion(self, content: str) -> str:
        """提取情感倾向"""
        positive = ['开心', '高兴', '满意', '期待', '喜欢', '好', '优秀', '成功']
        negative = ['失望', '担心', '焦虑', '不要', '避免', '坏', '问题', '错误']
        
        pos_count = sum(1 for word in positive if word in content)
        neg_count = sum(1 for word in negative if word in content)
        
        if pos_count > neg_count:
            return 'positive'
        elif neg_count > pos_count:
            return 'negative'
        return 'neutral'


# ==================== 近期上下文记忆 ====================

class ContextMemory:
    """近期上下文记忆 - 要点化存储"""
    
    def __init__(self, storage: SQLiteMemoryStorage, max_items: int = 50):
        self.storage = storage
        self.max_items = max_items
    
    def add(self, content: str, extractor: KeyPointExtractor) -> str:
        """添加上下文记忆（要点化）"""
        points = extractor.extract_key_points(content)
        memory_id = f"ctx_{int(time.time() * 1000)}"
        
        self.storage.add_context(
            memory_id=memory_id,
            content=points['content'],
            topic=points['topic'],
            preferences=points['preferences'],
            keywords=points['keywords'],
            importance=points['importance'],
            emotion=points['emotion'],
            timestamp=points['timestamp']
        )
        
        self.storage.delete_old_context(self.max_items)
        
        return memory_id
    
    def recall(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """检索相关上下文"""
        return self.storage.get_context_by_topic(query, limit)
    
    def clear(self):
        """清空上下文记忆"""
        # SQLite中不提供清空功能，如需清空需要额外实现
        pass
    
    def get_all(self) -> List[Dict[str, Any]]:
        """获取所有上下文"""
        return self.storage.get_all_context()


# ==================== 项目记忆（树干层级）====================

class ProjectMemory:
    """
    项目记忆 - 树干层级记忆
    
    定位：存储进行中的项目，支持多轮互动协同评估，连接主轴与上下文
    
    树型结构位置：
    - 树根：核心主轴记忆（长期身份定位）
    - 树干：项目记忆（进行中的任务/项目）
    - 树枝：对话伙伴画像（外部交互对象）
    - 树叶：短期上下文记忆（即时对话内容）
    
    特性：
    - 项目生命周期管理：active/in_progress/completed/suspended
    - 多轮协同评估：interaction_count 记录互动次数，支持超越短期记忆的长期项目
    - 主轴关联：可关联到多个核心主轴话题
    - 优先级管理：high/medium/low
    """
    
    def __init__(self, storage: SQLiteMemoryStorage):
        self.storage = storage
        print("[项目记忆] 已初始化（树干层级）")
    
    def create_project(self, project_id: str, name: str, description: str = '', 
                       priority: str = 'medium'):
        """创建新项目"""
        self.storage.add_project(project_id, name, description, priority)
        print(f"[项目记忆] 创建项目: {name}")
    
    def update_project(self, project_id: str, updates: Dict[str, Any]):
        """更新项目信息"""
        self.storage.update_project(project_id, updates)
    
    def record_interaction(self, project_id: str):
        """记录项目互动（用于多轮协同评估）"""
        self.storage.record_project_interaction(project_id)
        
        # 获取当前互动次数，用于评估
        project = self.storage.get_project(project_id)
        if project and project['interaction_count'] >= 5:
            print(f"[项目记忆] 项目 {project['name']} 已达到5次互动，建议进行深度评估")
    
    def get_project(self, project_id: str) -> Optional[Dict[str, Any]]:
        """获取项目详情"""
        return self.storage.get_project(project_id)
    
    def get_all_projects(self, status_filter: str = None) -> List[Dict[str, Any]]:
        """获取所有项目"""
        return self.storage.get_all_projects(status_filter)
    
    def search_projects(self, query: str) -> List[Dict[str, Any]]:
        """搜索项目"""
        return self.storage.search_projects(query)
    
    def associate_spindle(self, project_id: str, spindle_topic: str):
        """关联项目到主轴话题"""
        project = self.storage.get_project(project_id)
        if project:
            spindles = project.get('associated_spindles', [])
            if spindle_topic not in spindles:
                spindles.append(spindle_topic)
                self.storage.update_project(project_id, {'associated_spindles': spindles})
                print(f"[项目记忆] 项目 {project['name']} 关联主轴: {spindle_topic}")
    
    def evaluate_project_maturity(self, project_id: str) -> Dict[str, Any]:
        """评估项目成熟度（基于多轮互动）"""
        project = self.storage.get_project(project_id)
        if not project:
            return {'project_id': project_id, 'maturity': 'unknown', 'score': 0.0}
        
        interaction_count = project.get('interaction_count', 0)
        progress = project.get('progress', 0.0)
        
        # 基于互动次数和进度计算成熟度
        maturity_score = min(1.0, (interaction_count * 0.15) + (progress * 0.5))
        
        if maturity_score >= 0.8:
            maturity_level = '成熟'
        elif maturity_score >= 0.5:
            maturity_level = '发展中'
        elif maturity_score >= 0.2:
            maturity_level = '初期'
        else:
            maturity_level = '萌芽'
        
        return {
            'project_id': project_id,
            'project_name': project['name'],
            'interaction_count': interaction_count,
            'progress': progress,
            'maturity': maturity_level,
            'score': round(maturity_score, 2)
        }

# ==================== 核心主轴记忆 ====================

class CoreSpindleMemory:
    """
    核心主轴记忆 - 主体长效基底记忆
    
    定位：自身长期定调、专属人设、固定互动主线，永久留存不轻易清空
    
    组成：
    - 话题主轴：上限200个专属核心话题，锁定长期交流主线
    - 偏好特征：固定思维倾向、行文风格、应答习惯、价值取向
    - 互动模式记录：历史高频沟通形式、指令响应逻辑、协作节奏
    - 关系档案：自身定位身份、职能权责、层级锚点、身份绑定记录
    """
    
    def __init__(self, storage: SQLiteMemoryStorage, max_topics: int = 200):
        self.storage = storage
        self.max_topics = max_topics
        
        # 偏好特征
        self.preferences: Dict[str, List[str]] = {
            'thinking_style': [],
            'writing_style': [],
            'response_style': [],
            'values': []
        }
        
        # 互动模式记录
        self.interaction_patterns: List[Dict] = []
        
        # 关系档案
        self.relationship_profile: Dict[str, Any] = {
            'identity': '',
            'roles': [],
            'hierarchy': '',
            'identity_bindings': []
        }
        
        print("[核心主轴记忆] 已初始化")
    
    def add_topic_spindle(self, topic: str, key_points: Dict[str, Any]):
        """添加话题主轴"""
        self.storage.add_spindle(topic, key_points)
        
        # 更新偏好特征
        for pref in key_points.get('preferences', []):
            self.add_preference('response_style', pref)
    
    def add_preference(self, category: str, value: str):
        """添加偏好特征"""
        if category in self.preferences:
            if value not in self.preferences[category]:
                self.preferences[category].append(value)
                self.storage.add_preference(category, value)
    
    def set_preferences(self, preferences: Dict[str, List[str]]):
        """批量设置偏好特征"""
        for category, values in preferences.items():
            if category in self.preferences:
                for value in values:
                    if value not in self.preferences[category]:
                        self.preferences[category].append(value)
                        self.storage.add_preference(category, value)
    
    def record_interaction_pattern(self, pattern: Dict):
        """记录互动模式"""
        self.interaction_patterns.append({
            **pattern,
            'timestamp': time.time()
        })
        if len(self.interaction_patterns) > 100:
            self.interaction_patterns = self.interaction_patterns[-100:]
    
    def update_relationship_profile(self, updates: Dict[str, Any]):
        """更新关系档案"""
        self.relationship_profile.update(updates)
        for key, value in updates.items():
            self.storage.set_profile(key, str(value))
    
    def recall_spindle(self, topic: str) -> Optional[Dict[str, Any]]:
        """检索话题主轴"""
        return self.storage.get_spindle(topic)
    
    def search_spindles(self, query: str) -> List[Dict[str, Any]]:
        """搜索相关话题主轴"""
        return self.storage.search_spindles(query)
    
    def get_all_spindle_topics(self) -> List[str]:
        """获取所有主轴话题"""
        return self.storage.get_all_spindle_topics()
    
    def get_summary(self) -> Dict[str, Any]:
        """获取核心主轴记忆摘要"""
        stats = self.storage.get_stats()
        preferences_from_db = self.storage.get_preferences()
        preferences_summary = {}
        for pref in preferences_from_db:
            cat = pref['category']
            if cat not in preferences_summary:
                preferences_summary[cat] = 0
            preferences_summary[cat] += 1
        
        return {
            'topic_count': stats['spindle_count'],
            'preferences': preferences_summary,
            'interaction_pattern_count': len(self.interaction_patterns),
            'relationship_profile': self.relationship_profile,
            'updated_at': time.time()
        }


# ==================== 对话伙伴画像系统 ====================

class PartnerProfileSystem:
    """
    对话伙伴画像系统 - 外部交互靶向记忆
    
    定位：精准识别对话对象，实现千人千面适配交互
    
    组成：
    - 伙伴基础信息：身份标识、圈层定位、身份标签、基础属性
    - 偏好兴趣追踪：喜好方向、排斥内容、关注领域、行为倾向
    - 互动模式分析：沟通语速、行文风格、指令习惯、情绪表达特征
    - 间性关系评估：双方亲密度、信任层级、协作契合度、立场距离、主次关系判定
    """
    
    def __init__(self, storage: SQLiteMemoryStorage):
        self.storage = storage
        self.current_partner_id = None
        print("[对话伙伴画像系统] 已初始化")
    
    def create_profile(self, partner_id: str, initial_info: Dict = None):
        """创建对话伙伴画像"""
        self.storage.create_partner_profile(partner_id, initial_info)
    
    def update_profile(self, partner_id: str, updates: Dict):
        """更新伙伴画像"""
        # 先检查是否存在，不存在则创建
        if not self.storage.get_partner_profile(partner_id):
            self.create_profile(partner_id)
        
        self.storage.update_partner_profile(partner_id, updates)
    
    def log_interaction(self, partner_id: str, content: str, duration: float = 0.0):
        """记录互动"""
        # 先检查是否存在，不存在则创建
        if not self.storage.get_partner_profile(partner_id):
            self.create_profile(partner_id)
        
        # 记录互动模式
        self.storage.add_interaction_pattern(partner_id, content, duration)
        
        # 更新伙伴画像中的关系指标
        profile = self.storage.get_partner_profile(partner_id)
        if profile:
            metrics = profile['relationship_metrics']
            metrics['total_interactions'] += 1
            metrics['last_interaction_time'] = time.time()
            
            # 更新平均互动时长
            current_avg = metrics['avg_interaction_length']
            metrics['avg_interaction_length'] = (
                (current_avg * (metrics['total_interactions'] - 1) + duration) /
                metrics['total_interactions']
            )
            
            # 更新参与度评分
            engagement = min(duration / 60, 1.0)
            metrics['engagement_score'] = (metrics['engagement_score'] * 0.8 + engagement * 0.2)
            
            self.update_profile(partner_id, {'relationship_metrics': metrics})
    
    def assess_relationship(self, partner_id: str) -> Dict[str, Any]:
        """评估间性关系"""
        profile = self.storage.get_partner_profile(partner_id)
        
        if not profile:
            return {
                'partner_id': partner_id,
                'status': 'unknown',
                'score': 0.0,
                'suggestion': '需要更多互动来评估关系'
            }
        
        metrics = profile['relationship_metrics']
        dimensions = profile['relational_dimensions']
        
        interaction_score = min(metrics['total_interactions'] / 10, 1.0)
        engagement_score = metrics['engagement_score']
        recency_score = self._calculate_recency(metrics['last_interaction_time'])
        
        intimacy_score = dimensions['intimacy']
        trust_score = dimensions['trust_level']
        synergy_score = dimensions['synergy_degree']
        
        overall_score = (
            interaction_score * 0.2 +
            engagement_score * 0.2 +
            recency_score * 0.1 +
            intimacy_score * 0.2 +
            trust_score * 0.2 +
            synergy_score * 0.1
        )
        
        status = self._determine_relationship_status(overall_score)
        suggestions = self._generate_relationship_suggestions(
            status, metrics['total_interactions'], engagement_score, dimensions
        )
        
        return {
            'partner_id': partner_id,
            'status': status,
            'score': round(overall_score, 3),
            'interaction_score': round(interaction_score, 3),
            'engagement_score': round(engagement_score, 3),
            'recency_score': round(recency_score, 3),
            'intimacy': round(intimacy_score, 3),
            'trust_level': round(trust_score, 3),
            'synergy_degree': round(synergy_score, 3),
            'total_interactions': metrics['total_interactions'],
            'relational_dimensions': dimensions,
            'suggestions': suggestions,
            'timestamp': time.time()
        }
    
    def _calculate_recency(self, last_time: float) -> float:
        """计算互动新鲜度"""
        if last_time is None:
            return 0.0
        
        hours_since = (time.time() - last_time) / 3600
        
        if hours_since < 1:
            return 1.0
        elif hours_since < 24:
            return 0.7
        elif hours_since < 72:
            return 0.4
        else:
            return 0.1
    
    def _determine_relationship_status(self, score: float) -> str:
        """确定关系状态"""
        if score >= 0.8:
            return 'close'
        elif score >= 0.6:
            return 'good'
        elif score >= 0.4:
            return 'developing'
        elif score >= 0.2:
            return 'acquaintance'
        else:
            return 'distant'
    
    def _generate_relationship_suggestions(self, status: str, total_interactions: int, 
                                           engagement: float, dimensions: Dict) -> List[str]:
        """生成关系建议"""
        suggestions = []
        
        if status == 'distant':
            suggestions.append("建议增加互动频率来加深了解")
        
        if status == 'acquaintance':
            suggestions.append("建议探索共同兴趣话题")
        
        if status == 'developing':
            suggestions.append("建议定期互动以巩固关系")
        
        if status == 'good':
            suggestions.append("关系良好，继续保持")
        
        if status == 'close':
            suggestions.append("关系紧密，可以分享更深层次的话题")
        
        if engagement < 0.3:
            suggestions.append("注意提高互动质量和深度")
        
        if dimensions['trust_level'] < 0.5:
            suggestions.append("建议逐步建立信任")
        
        if dimensions['synergy_degree'] < 0.5:
            suggestions.append("寻找更多协作契合点")
        
        return suggestions
    
    def get_profile(self, partner_id: str) -> Optional[Dict]:
        """获取伙伴画像"""
        return self.storage.get_partner_profile(partner_id)
    
    def get_all_partners(self) -> List[str]:
        """获取所有伙伴ID"""
        return self.storage.get_all_partners()


# ==================== 自我评估模块 ====================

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
        | creative_deep | ≥5步逻辑链 | 创新值＞0.3 | 方案推演、哲学叙事、原创架构设计 |
        | analytical_deep | ≥5步逻辑链 | 创新值≤0.3 | 逻辑拆解、数据测算、规则梳理 |
        | creative_shallow | ＜5步逻辑链 | 创新值＞0.3 | 短句灵感、文案创作、趣味交互 |
        | routine | ＜5步逻辑链 | 创新值≤0.3 | 日常应答、基础答疑、流程性回复 |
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
        
        depth = len(reasoning_steps)
        consistency = self._calculate_consistency(reasoning_steps)
        creativity = self._calculate_creativity(reasoning_steps)
        
        pattern_type = self._determine_pattern_type(depth, creativity)
        scenario = self._determine_scenario(pattern_type)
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
    
    def update_learning_metrics(self, success: bool, depth: int, creativity: float, consistency: float):
        """更新学习指标"""
        self.learning_metrics['total_inferences'] += 1
        if success:
            self.learning_metrics['successful_inferences'] += 1
        else:
            self.learning_metrics['failed_inferences'] += 1
        
        current_avg = self.learning_metrics['average_depth']
        self.learning_metrics['average_depth'] = (
            (current_avg * (self.learning_metrics['total_inferences'] - 1) + depth) /
            self.learning_metrics['total_inferences']
        )
        
        self.learning_metrics['creativity_score'] = (
            self.learning_metrics['creativity_score'] * 0.9 + creativity * 0.1
        )
        
        self.learning_metrics['consistency_score'] = (
            self.learning_metrics['consistency_score'] * 0.9 + consistency * 0.1
        )
    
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


# ==================== 同频共振评估器 ====================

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


# ==================== 回游记忆机制 ====================

class MemorySwimBackMechanism:
    """
    回游记忆机制 - 多轮对话后进行深刻记忆
    
    核心逻辑：
    - 不是每轮对话都进行记忆，而是在经过多轮上下文对话后进行回游
    - 回游完成后才进行深刻记忆保存
    - 避免频繁的记忆写入，提高记忆质量
    
    触发条件：
    - 对话轮次达到阈值（默认5轮）
    - 检测到话题转换
    - 用户明确结束对话
    - 系统主动触发回游
    """
    
    def __init__(self, swim_back_threshold: int = 5):
        self.swim_back_threshold = swim_back_threshold
        self.current_conversation_round = 0
        self.pending_memories: List[Dict] = []
        self.conversation_topic = None
        self.is_swimming_back = False
        
        print("[回游记忆机制] 已初始化，回游阈值: {}轮".format(swim_back_threshold))
    
    def add_pending_memory(self, content: str, user_input: str, response: str, task_type: str = None):
        """添加待记忆内容到pending队列"""
        self.current_conversation_round += 1
        
        pending_item = {
            'round': self.current_conversation_round,
            'content': content,
            'user_input': user_input,
            'response': response,
            'task_type': task_type,
            'timestamp': time.time()
        }
        
        self.pending_memories.append(pending_item)
        
        if self._should_swim_back():
            self.trigger_swim_back()
    
    def _should_swim_back(self) -> bool:
        """判断是否应该触发回游"""
        if self.current_conversation_round >= self.swim_back_threshold:
            return True
        return False
    
    def trigger_swim_back(self):
        """触发回游记忆"""
        if self.is_swimming_back:
            return
        
        self.is_swimming_back = True
        print(f"[回游记忆机制] 触发回游，本轮次: {self.current_conversation_round}")
        
        self._process_swim_back()
        
        self.is_swimming_back = False
        self.current_conversation_round = 0
    
    def _process_swim_back(self):
        """处理回游记忆"""
        if not self.pending_memories:
            return
        
        merged_content = self._merge_conversations()
        key_points = self._extract_core_points(merged_content)
        
        self._mark_as_deep_memory(merged_content, key_points)
        
        self.pending_memories = []
        
        print(f"[回游记忆机制] 回游完成")
    
    def _merge_conversations(self) -> str:
        """合并多轮对话内容"""
        merged = []
        for item in self.pending_memories:
            merged.append(f"用户: {item['user_input']}")
            merged.append(f"系统: {item['response']}")
        return "\n".join(merged)
    
    def _extract_core_points(self, content: str) -> List[str]:
        """提取核心要点"""
        key_points = []
        
        sentences = content.split('。')
        for sentence in sentences:
            if len(sentence) > 10:
                keywords = ['核心', '重要', '关键', '必须', '应该', '建议', '需要']
                if any(keyword in sentence for keyword in keywords):
                    key_points.append(sentence.strip())
        
        return key_points[:5]
    
    def _mark_as_deep_memory(self, merged_content: str, key_points: List[str]):
        """标记为深刻记忆"""
        pass
    
    def get_swim_back_status(self) -> Dict[str, Any]:
        """获取回游状态"""
        return {
            'current_round': self.current_conversation_round,
            'threshold': self.swim_back_threshold,
            'pending_count': len(self.pending_memories),
            'is_swimming_back': self.is_swimming_back
        }
    
    def reset(self):
        """重置回游状态"""
        self.current_conversation_round = 0
        self.pending_memories = []
        self.conversation_topic = None
        self.is_swimming_back = False


# ==================== 分布式记忆系统 ====================

class DistributedMemorySystem:
    """
    分布式记忆系统 - 完整架构（SQLite存储版）
    
    双轨记忆体系：
    1. 核心主轴记忆 CoreSpindleMemory - 主体长效基底记忆
    2. 对话伙伴记忆 PartnerProfileSystem - 外部交互靶向记忆
    
    增强模块：
    - 自我评估模块 SelfAssessmentModule
    - 同频共振评估器 ResonanceEvaluator
    - 回游记忆机制 MemorySwimBackMechanism
    
    整体闭环逻辑：
    硅基内在记忆（神经元动态+心域瞬时）
        ↓
    核心主轴记忆（锁定自身基底）
        ↓
    伙伴档案记忆（适配外部对象）
        ↓
    自我评估模块（实时校准思维层级）
        ↓
    间性关系记忆（优化碳硅协同距离与默契）
    """
    
    def __init__(self, db_path: str = "./memory/elr_memory.db", swim_back_threshold: int = 5):
        # SQLite存储
        self.storage = SQLiteMemoryStorage(db_path)
        
        # 基础记忆组件
        self.extractor = KeyPointExtractor()
        self.context_memory = ContextMemory(self.storage, max_items=50)
        self.core_spindle = CoreSpindleMemory(self.storage, max_topics=200)
        
        # 项目记忆（树干层级）- 存储进行中的项目，支持多轮互动协同评估
        self.project_memory = ProjectMemory(self.storage)
        
        # 对话伙伴记忆
        self.partner_profiles = PartnerProfileSystem(self.storage)
        
        # 自我评估模块
        self.self_assessment = SelfAssessmentModule()
        
        # 共振评估器
        self.resonance_evaluator = ResonanceEvaluator()
        
        # 回游记忆机制
        self.swim_back = MemorySwimBackMechanism(swim_back_threshold)
        
        # 当前会话ID
        self.current_conversation_id = "DIALOG-7B3F9E2D8C5A610"
        
        print("[分布式记忆系统] 完整初始化完成（SQLite存储）")
        print(f"[分布式记忆系统] 会话ID: {self.current_conversation_id}")
        print("[分布式记忆系统] 树型记忆结构: 树根(主轴) → 树干(项目) → 树枝(伙伴) → 树叶(上下文)")
    
    def add_conversation(self, content: str, partner_id: str = None, is_important: bool = False):
        """添加对话记忆（通过回游机制）"""
        context_id = self.context_memory.add(content, self.extractor)
        
        self.swim_back.add_pending_memory(
            content=content,
            user_input=content,
            response=""
        )
        
        swim_back_status = self.swim_back.get_swim_back_status()
        if is_important or swim_back_status['current_round'] >= swim_back_status['threshold']:
            self._commit_to_spindle(content, partner_id)
        
        if partner_id:
            self.partner_profiles.log_interaction(partner_id, content)
        
        return context_id
    
    def _commit_to_spindle(self, content: str, partner_id: str = None):
        """提交到核心主轴记忆（深刻记忆）"""
        points = self.extractor.extract_key_points(content)
        topic = points['topic']
        
        self.core_spindle.add_topic_spindle(topic, points)
        
        for pref in points['preferences']:
            self.core_spindle.add_preference('response_style', pref)
        
        print(f"[分布式记忆系统] 深刻记忆已保存，话题: {topic}")
    
    def recall_context(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """检索近期上下文"""
        return self.context_memory.recall(query, limit)
    
    def recall_spindle(self, topic: str) -> Optional[Dict[str, Any]]:
        """检索核心主轴"""
        return self.core_spindle.recall_spindle(topic)
    
    def search_spindles(self, query: str) -> List[Dict[str, Any]]:
        """搜索核心主轴"""
        return self.core_spindle.search_spindles(query)
    
    def add_knowledge(self, content: str, task_type: str = 'knowledge') -> str:
        """
        添加知识到记忆系统（用于学习模式）
        
        Args:
            content: 知识内容
            task_type: 任务类型（knowledge, learning, skill等）
        
        Returns:
            保存的话题名称
        """
        print(f"[分布式记忆系统] 添加知识: {content[:30]}...")
        
        # 提取要点
        points = self.extractor.extract_key_points(content)
        topic = points['topic'] or "general_knowledge"
        
        # 保存到核心主轴记忆
        self.core_spindle.add_topic_spindle(topic, points)
        
        # 添加到上下文记忆
        self.context_memory.add(content, self.extractor)
        
        # 添加到回游记忆机制
        self.swim_back.add_pending_memory(
            content=content,
            user_input=content,
            response="",
            task_type=task_type
        )
        
        print(f"[分布式记忆系统] 知识已保存，话题: {topic}")
        return topic
    
    def get_relationship_summary(self) -> Dict[str, Any]:
        """获取关系摘要"""
        return self.core_spindle.get_summary()
    
    def extract_and_save_spindle(self, content: str) -> str:
        """提取要点并保存到主轴"""
        points = self.extractor.extract_key_points(content)
        topic = points['topic']
        self.core_spindle.add_topic_spindle(topic, points)
        return topic
    
    def get_memory_stats(self) -> Dict[str, Any]:
        """获取记忆统计"""
        spindle_summary = self.core_spindle.get_summary()
        swim_back_status = self.swim_back.get_swim_back_status()
        stats = self.storage.get_stats()
        
        return {
            'context_count': stats['context_count'],
            'spindle_count': stats['spindle_count'],
            'preference_count': stats['preference_count'],
            'partner_count': stats['partner_count'],
            'has_relationship_profile': stats['profile_count'] > 0,
            'swim_back_status': swim_back_status,
            'conversation_id': self.current_conversation_id
        }
    
    # ==================== 自我评估接口 ====================
    
    def assess_thinking_pattern(self, reasoning_steps: List[Dict]) -> Dict[str, Any]:
        """评估思维模式"""
        return self.self_assessment.assess_thinking_pattern(reasoning_steps)
    
    def assess_memory_chain(self) -> Dict[str, Any]:
        """评估记忆链"""
        spindle_summary = self.core_spindle.get_summary()
        
        # 获取所有话题并计算总链接数
        topics = self.storage.get_all_spindle_topics()
        total_links = 0
        for topic in topics:
            spindle = self.storage.get_spindle(topic)
            if spindle:
                total_links += len(spindle.get('points', []))
        
        inspiration_summary = {
            'total_inspirations': spindle_summary['topic_count'],
            'total_links': total_links,
            'total_activations': len(topics),
            'redundancy': 0.1
        }
        return self.self_assessment.assess_memory_chain(inspiration_summary)
    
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
    
    # ==================== 伙伴画像接口 ====================
    
    def create_partner_profile(self, partner_id: str, initial_info: Dict = None):
        """创建伙伴画像"""
        self.partner_profiles.create_profile(partner_id, initial_info)
    
    def update_partner_profile(self, partner_id: str, updates: Dict):
        """更新伙伴画像"""
        self.partner_profiles.update_profile(partner_id, updates)
    
    def get_partner_profile(self, partner_id: str) -> Optional[Dict]:
        """获取伙伴画像"""
        return self.partner_profiles.get_profile(partner_id)
    
    def assess_relationship(self, partner_id: str) -> Dict[str, Any]:
        """评估间性关系"""
        return self.partner_profiles.assess_relationship(partner_id)
    
    def get_all_partners(self) -> List[str]:
        """获取所有伙伴ID"""
        return self.partner_profiles.get_all_partners()
    
    def end_conversation(self) -> Dict[str, Any]:
        """
        结束对话并保存记忆
        
        Returns:
            更新的记忆内容摘要
        """
        updates = {}
        
        print("[分布式记忆系统] 结束对话，保存记忆...")
        
        # 触发回游记忆机制
        swim_back_status = self.swim_back.get_swim_back_status()
        if swim_back_status['pending_count'] > 0:
            print(f"[分布式记忆系统] 触发回游记忆，待处理记忆数: {swim_back_status['pending_count']}")
            self.swim_back.trigger_swim_back()
            updates['swim_back_triggered'] = f"已处理 {swim_back_status['pending_count']} 条待处理记忆"
        
        # 获取记忆统计
        stats = self.get_memory_stats()
        updates['context_count'] = stats['context_count']
        updates['spindle_count'] = stats['spindle_count']
        updates['partner_count'] = stats['partner_count']
        
        # 获取最近的核心主轴话题
        topics = self.core_spindle.get_all_spindle_topics()
        if topics:
            updates['recent_topics'] = topics[:5]
        
        # 重置回游状态
        self.swim_back.reset()
        
        print(f"[分布式记忆系统] 对话记忆已保存")
        return updates
