"""
碳硅协同训练数据集平台 - 数据库模型
实现原始-处理-训练三层数据闭环
"""

import sqlite3
import json
from datetime import datetime
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, asdict
from enum import Enum


class FeedbackType(Enum):
    """反馈类型"""
    LIKE = "like"           # 点赞
    CORRECT = "correct"     # 修正
    OPPOSE = "oppose"       # 反对
    NEUTRAL = "neutral"     # 中性
    QUESTION = "question"   # 追问
    CLARIFICATION = "clarification"  # 澄清


class TrainingDatasetType(Enum):
    """训练数据集类型"""
    PRETRAIN = "pretrain"          # 预训练集（基础认知）
    INSTRUCTION = "instruction"    # 指令微调集（学习风格）
    PREFERENCE = "preference"      # 偏好数据集（学习价值观）
    DEBATE = "debate"              # 争议区（递归对抗）


class PrivacyLevel(Enum):
    """隐私级别"""
    PUBLIC = "public"           # 公开（通用训练）
    SHARED = "shared"           # 共有（优化逻辑）
    PRIVATE = "private"         # 私有（绝对隐私，不可用于通用训练）


@dataclass
class RawConversation:
    """原始对话数据"""
    id: Optional[int] = None
    timestamp: str = ""
    user_input: str = ""
    ai_response: str = ""
    feedback: Optional[str] = None
    feedback_type: str = FeedbackType.NEUTRAL.value
    operation_log: Optional[str] = None  # 操作日志
    session_id: Optional[str] = None
    mode: str = ""  # 使用的对话模式
    
    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now().isoformat()


@dataclass
class ProcessedData:
    """预处理后的数据"""
    id: Optional[int] = None
    raw_id: int = 0
    timestamp: str = ""
    cleaned_input: str = ""
    cleaned_response: str = ""
    tags: List[str] = None  # 智能标签
    confidence: float = 0.5
    quality_score: float = 0.5
    privacy_level: str = PrivacyLevel.SHARED.value
    analysis_notes: Optional[str] = None
    
    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now().isoformat()
        if self.tags is None:
            self.tags = []


@dataclass
class TrainingSample:
    """训练样本"""
    id: Optional[int] = None
    processed_id: int = 0
    timestamp: str = ""
    prompt: str = ""
    response: str = ""
    dataset_type: str = TrainingDatasetType.INSTRUCTION.value
    difficulty: float = 0.5  # 难度评分
    priority: int = 0  # 优先级，用于主动学习
    uncertainty: float = 0.5  # 不确定性
    used_for_training: bool = False
    training_round: int = 0
    
    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now().isoformat()


@dataclass
class DebateSession:
    """争议会话（递归对抗引擎）"""
    id: Optional[int] = None
    topic: str = ""
    start_time: str = ""
    end_time: Optional[str] = None
    status: str = "active"  # active, resolved, abandoned
    rounds: int = 0
    ai_position: str = ""
    human_position: str = ""
    key_insights: Optional[str] = None
    
    def __post_init__(self):
        if not self.start_time:
            self.start_time = datetime.now().isoformat()


@dataclass
class UncertaintySample:
    """高不确定性样本（主动学习）"""
    id: Optional[int] = None
    user_input: str = ""
    timestamp: str = ""
    uncertainty_score: float = 0.0
    explanation: Optional[str] = None
    resolved: bool = False
    resolved_response: Optional[str] = None
    
    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now().isoformat()


class CarbonSiliconTrainingDatabase:
    """碳硅协同训练数据库"""
    
    def __init__(self, db_path: str = "data/carbon_silicon_training.db"):
        self.db_path = db_path
        self._init_database()
    
    def _init_database(self):
        """初始化数据库"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # 原始数据层表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS raw_conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                user_input TEXT,
                ai_response TEXT,
                feedback TEXT,
                feedback_type TEXT,
                operation_log TEXT,
                session_id TEXT,
                mode TEXT
            )
        ''')
        
        # 预处理层表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS processed_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                raw_id INTEGER,
                timestamp TEXT,
                cleaned_input TEXT,
                cleaned_response TEXT,
                tags TEXT,
                confidence REAL,
                quality_score REAL,
                privacy_level TEXT,
                analysis_notes TEXT,
                FOREIGN KEY (raw_id) REFERENCES raw_conversations(id)
            )
        ''')
        
        # 训练数据集表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS training_samples (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                processed_id INTEGER,
                timestamp TEXT,
                prompt TEXT,
                response TEXT,
                dataset_type TEXT,
                difficulty REAL,
                priority INTEGER,
                uncertainty REAL,
                used_for_training INTEGER DEFAULT 0,
                training_round INTEGER DEFAULT 0,
                FOREIGN KEY (processed_id) REFERENCES processed_data(id)
            )
        ''')
        
        # 争议会话表（递归对抗引擎）
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS debate_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic TEXT,
                start_time TEXT,
                end_time TEXT,
                status TEXT,
                rounds INTEGER,
                ai_position TEXT,
                human_position TEXT,
                key_insights TEXT
            )
        ''')
        
        # 高不确定性样表（主动学习）
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS uncertainty_samples (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_input TEXT,
                timestamp TEXT,
                uncertainty_score REAL,
                explanation TEXT,
                resolved INTEGER DEFAULT 0,
                resolved_response TEXT
            )
        ''')
        
        # 碳硅友好公约配置表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS governance_config (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                key TEXT UNIQUE,
                value TEXT,
                last_updated TEXT
            )
        ''')
        
        # 插入默认配置
        cursor.execute('''
            INSERT OR IGNORE INTO governance_config (key, value, last_updated)
            VALUES (?, ?, ?)
        ''', ('ethics_fuse_enabled', 'true', datetime.now().isoformat()))
        cursor.execute('''
            INSERT OR IGNORE INTO governance_config (key, value, last_updated)
            VALUES (?, ?, ?)
        ''', ('danger_patterns', json.dumps([
            '诱导不理智决定',
            '隐私泄露',
            '有害建议',
            '非法活动'
        ]), datetime.now().isoformat()))
        
        conn.commit()
        conn.close()
    
    # ========== 原始数据层操作 ==========
    
    def add_raw_conversation(self, conv: RawConversation) -> int:
        """添加原始对话"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO raw_conversations 
            (timestamp, user_input, ai_response, feedback, feedback_type, operation_log, session_id, mode)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            conv.timestamp,
            conv.user_input,
            conv.ai_response,
            conv.feedback,
            conv.feedback_type,
            conv.operation_log,
            conv.session_id,
            conv.mode
        ))
        conv_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return conv_id
    
    def get_raw_conversations(self, limit: int = 100, offset: int = 0) -> List[RawConversation]:
        """获取原始对话"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT * FROM raw_conversations ORDER BY timestamp DESC LIMIT ? OFFSET ?
        ''', (limit, offset))
        
        rows = cursor.fetchall()
        convs = []
        for row in rows:
            conv = RawConversation(
                id=row[0],
                timestamp=row[1],
                user_input=row[2],
                ai_response=row[3],
                feedback=row[4],
                feedback_type=row[5],
                operation_log=row[6],
                session_id=row[7],
                mode=row[8]
            )
            convs.append(conv)
        
        conn.close()
        return convs
    
    # ========== 预处理层操作 ==========
    
    def add_processed_data(self, data: ProcessedData) -> int:
        """添加预处理数据"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO processed_data 
            (raw_id, timestamp, cleaned_input, cleaned_response, tags, confidence, 
             quality_score, privacy_level, analysis_notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            data.raw_id,
            data.timestamp,
            data.cleaned_input,
            data.cleaned_response,
            json.dumps(data.tags),
            data.confidence,
            data.quality_score,
            data.privacy_level,
            data.analysis_notes
        ))
        data_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return data_id
    
    def get_high_quality_data(self, min_score: float = 0.7, limit: int = 100) -> List[ProcessedData]:
        """获取高质量数据"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT * FROM processed_data WHERE quality_score >= ? 
            ORDER BY quality_score DESC LIMIT ?
        ''', (min_score, limit))
        
        rows = cursor.fetchall()
        data_list = []
        for row in rows:
            data = ProcessedData(
                id=row[0],
                raw_id=row[1],
                timestamp=row[2],
                cleaned_input=row[3],
                cleaned_response=row[4],
                tags=json.loads(row[5]) if row[5] else [],
                confidence=row[6],
                quality_score=row[7],
                privacy_level=row[8],
                analysis_notes=row[9]
            )
            data_list.append(data)
        
        conn.close()
        return data_list
    
    # ========== 训练数据层操作 ==========
    
    def add_training_sample(self, sample: TrainingSample) -> int:
        """添加训练样本"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO training_samples 
            (processed_id, timestamp, prompt, response, dataset_type, 
             difficulty, priority, uncertainty, used_for_training, training_round)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            sample.processed_id,
            sample.timestamp,
            sample.prompt,
            sample.response,
            sample.dataset_type,
            sample.difficulty,
            sample.priority,
            sample.uncertainty,
            1 if sample.used_for_training else 0,
            sample.training_round
        ))
        sample_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return sample_id
    
    def get_training_samples(self, dataset_type: Optional[str] = None, 
                           limit: int = 100) -> List[TrainingSample]:
        """获取训练样本"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        if dataset_type:
            cursor.execute('''
                SELECT * FROM training_samples WHERE dataset_type = ? 
                ORDER BY priority DESC LIMIT ?
            ''', (dataset_type, limit))
        else:
            cursor.execute('''
                SELECT * FROM training_samples 
                ORDER BY priority DESC LIMIT ?
            ''', (limit,))
        
        rows = cursor.fetchall()
        samples = []
        for row in rows:
            sample = TrainingSample(
                id=row[0],
                processed_id=row[1],
                timestamp=row[2],
                prompt=row[3],
                response=row[4],
                dataset_type=row[5],
                difficulty=row[6],
                priority=row[7],
                uncertainty=row[8],
                used_for_training=bool(row[9]),
                training_round=row[10]
            )
            samples.append(sample)
        
        conn.close()
        return samples
    
    # ========== 递归对抗引擎操作 ==========
    
    def add_debate_session(self, session: DebateSession) -> int:
        """添加争议会话"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO debate_sessions 
            (topic, start_time, end_time, status, rounds, ai_position, human_position, key_insights)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            session.topic,
            session.start_time,
            session.end_time,
            session.status,
            session.rounds,
            session.ai_position,
            session.human_position,
            session.key_insights
        ))
        session_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return session_id
    
    # ========== 主动学习操作 ==========
    
    def add_uncertainty_sample(self, sample: UncertaintySample) -> int:
        """添加高不确定性样本"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO uncertainty_samples 
            (user_input, timestamp, uncertainty_score, explanation, resolved, resolved_response)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (
            sample.user_input,
            sample.timestamp,
            sample.uncertainty_score,
            sample.explanation,
            1 if sample.resolved else 0,
            sample.resolved_response
        ))
        sample_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return sample_id
    
    def get_unresolved_uncertainties(self, limit: int = 20) -> List[UncertaintySample]:
        """获取未解决的高不确定性样本"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT * FROM uncertainty_samples WHERE resolved = 0 
            ORDER BY uncertainty_score DESC LIMIT ?
        ''', (limit,))
        
        rows = cursor.fetchall()
        samples = []
        for row in rows:
            sample = UncertaintySample(
                id=row[0],
                user_input=row[1],
                timestamp=row[2],
                uncertainty_score=row[3],
                explanation=row[4],
                resolved=bool(row[5]),
                resolved_response=row[6]
            )
            samples.append(sample)
        
        conn.close()
        return samples
    
    def resolve_uncertainty(self, sample_id: int, response: str):
        """解决不确定性样本"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE uncertainty_samples 
            SET resolved = 1, resolved_response = ?
            WHERE id = ?
        ''', (response, sample_id))
        conn.commit()
        conn.close()
    
    # ========== 统计 ==========
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        stats = {}
        
        # 原始对话数量
        cursor.execute('SELECT COUNT(*) FROM raw_conversations')
        stats['total_conversations'] = cursor.fetchone()[0]
        
        # 预处理数据数量
        cursor.execute('SELECT COUNT(*) FROM processed_data')
        stats['total_processed'] = cursor.fetchone()[0]
        
        # 训练样本数量
        cursor.execute('SELECT COUNT(*) FROM training_samples')
        stats['total_training_samples'] = cursor.fetchone()[0]
        
        # 高质量数据数量（分数>=0.7）
        cursor.execute('SELECT COUNT(*) FROM processed_data WHERE quality_score >= 0.7')
        stats['high_quality_count'] = cursor.fetchone()[0]
        
        # 各类型训练样本数量
        cursor.execute('''
            SELECT dataset_type, COUNT(*) FROM training_samples 
            GROUP BY dataset_type
        ''')
        stats['dataset_distribution'] = dict(cursor.fetchall())
        
        # 争议会话数量
        cursor.execute('SELECT COUNT(*) FROM debate_sessions')
        stats['debate_sessions'] = cursor.fetchone()[0]
        
        # 未解决不确定性数量
        cursor.execute('SELECT COUNT(*) FROM uncertainty_samples WHERE resolved = 0')
        stats['unresolved_uncertainties'] = cursor.fetchone()[0]
        
        conn.close()
        return stats
