# coding: utf-8
"""
ELR-SELLM 记忆日志系统 - 最近对话恢复管理器

核心职责：
1. 记忆.log文件记录（位置、时间、主题关联、话题轮次）
2. 唯一记忆ID
3. 最大100条记忆限制，超过自动删除最早记录
4. 启动时读取最近10条记忆
5. log文件内容转化为共享Token上下文
6. 恢复ELR-SELLM关闭前的最近对话记忆
7. 支持关联到distributed_memory.py的树型结构（但不影响树型结构的删除规则）
8. 支持加密/解密记忆内容（内存中解密后放入Token上下文）

注意：此模块管理的记忆与distributed_memory.py的树型记忆结构独立，
只负责恢复最近对话，不管理主轴/项目/伙伴等树型层级。
"""

import sqlite3
import json
import os
import time
import uuid
import math
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime

# 尝试导入加密库
try:
    from cryptography.fernet import Fernet
    HAS_CRYPTOGRAPHY = True
except ImportError:
    HAS_CRYPTOGRAPHY = False

# 尝试导入深度语义Transformer
try:
    from elr_sellm.core.deep_semantic_transformer import get_semantic_engine, SemanticUnderstandingEngine
    DEEP_SEMANTIC_AVAILABLE = True
except ImportError:
    DEEP_SEMANTIC_AVAILABLE = False
    print("[记忆日志管理器] 深度语义Transformer未加载，语义编码功能将不可用")


class EncryptionInfo:
    """加密信息数据类"""
    def __init__(self):
        self.encrypted = False                      # 是否被加密
        self.encryption_method = ""                 # 加密方法（如 AES-GCM）
        self.encrypted_fields = []                  # 加密的字段列表
        self.encryption_positions = []              # 加密位置信息 [{field, start, end, bytes}]
        self.total_encrypted_bytes = 0              # 加密的总字节数
        self.encryption_timestamp = None            # 加密时间戳
    
    def add_encrypted_field(self, field_name: str, start_pos: int, end_pos: int, byte_count: int):
        """添加加密字段信息"""
        if field_name not in self.encrypted_fields:
            self.encrypted_fields.append(field_name)
        
        self.encryption_positions.append({
            'field': field_name,
            'start': start_pos,
            'end': end_pos,
            'bytes': byte_count
        })
        self.total_encrypted_bytes += byte_count
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            'encrypted': self.encrypted,
            'encryption_method': self.encryption_method,
            'encrypted_fields': self.encrypted_fields,
            'encryption_positions': self.encryption_positions,
            'total_encrypted_bytes': self.total_encrypted_bytes,
            'encryption_timestamp': self.encryption_timestamp
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'EncryptionInfo':
        """从字典创建"""
        info = cls()
        info.encrypted = data.get('encrypted', False)
        info.encryption_method = data.get('encryption_method', "")
        info.encrypted_fields = data.get('encrypted_fields', [])
        info.encryption_positions = data.get('encryption_positions', [])
        info.total_encrypted_bytes = data.get('total_encrypted_bytes', 0)
        info.encryption_timestamp = data.get('encryption_timestamp')
        return info


class MemoryLogEntry:
    """记忆日志条目数据类 - 支持语义向量存储"""
    def __init__(self, memory_id: str, content: str, topic: str, 
                 round_number: int, timestamp: float,
                 keywords: List[str] = None, importance: float = 0.5,
                 emotion: str = "neutral", source_file: str = "",
                 spindle_id: int = None, project_id: str = None,
                 partner_id: str = None, location: str = "",
                 encryption_info: EncryptionInfo = None,
                 source_log_file: str = "",
                 source_log_line_start: int = 0,
                 source_log_line_end: int = 0,
                 source_log_byte_start: int = 0,
                 source_log_byte_end: int = 0,
                 # ===== 新增：语义向量字段 =====
                 semantic_vector: List[float] = None,      # 语义向量（Transformer编码）
                 semantic_dim: int = 16,                    # 语义向量维度
                 attention_weights: List[float] = None,    # 注意力权重（与其他记忆的关联）
                 intent: str = "",                          # 意图识别结果
                 deep_emotion: str = "",                    # 深度情感分析结果
                 association_strength: float = 0.0):        # 关联强度
        self.memory_id = memory_id
        self.content = content
        self.topic = topic
        self.round_number = round_number
        self.timestamp = timestamp
        self.keywords = keywords or []
        self.importance = importance
        self.emotion = emotion
        self.source_file = source_file
        self.spindle_id = spindle_id      # 关联的主轴记忆ID
        self.project_id = project_id      # 关联的项目ID
        self.partner_id = partner_id      # 关联的伙伴ID
        self.location = location          # 日志文件位置
        self.encryption_info = encryption_info or EncryptionInfo()  # 加密信息
        
        # session_logger 源文件信息
        self.source_log_file = source_log_file        # 来源日志文件名（session_logger生成的文件）
        self.source_log_line_start = source_log_line_start  # 在源文件中的起始行
        self.source_log_line_end = source_log_line_end      # 在源文件中的结束行
        self.source_log_byte_start = source_log_byte_start  # 在源文件中的起始字节位置
        self.source_log_byte_end = source_log_byte_end      # 在源文件中的结束字节位置
        
        # ===== 新增：语义理解字段 =====
        self.semantic_vector = semantic_vector or []    # Transformer编码的语义向量
        self.semantic_dim = semantic_dim                # 向量维度
        self.attention_weights = attention_weights or []  # 与其他记忆的注意力权重
        self.intent = intent                            # 深度意图识别
        self.deep_emotion = deep_emotion                # 深度情感分析
        self.association_strength = association_strength  # 记忆关联强度
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            'memory_id': self.memory_id,
            'content': self.content,
            'topic': self.topic,
            'round_number': self.round_number,
            'timestamp': self.timestamp,
            'keywords': self.keywords,
            'importance': self.importance,
            'emotion': self.emotion,
            'source_file': self.source_file,
            'spindle_id': self.spindle_id,
            'project_id': self.project_id,
            'partner_id': self.partner_id,
            'location': self.location,
            'encryption_info': self.encryption_info.to_dict(),
            'source_log_file': self.source_log_file,
            'source_log_line_start': self.source_log_line_start,
            'source_log_line_end': self.source_log_line_end,
            'source_log_byte_start': self.source_log_byte_start,
            'source_log_byte_end': self.source_log_byte_end
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'MemoryLogEntry':
        """从字典创建"""
        encryption_info = EncryptionInfo.from_dict(data.get('encryption_info', {}))
        return cls(
            memory_id=data['memory_id'],
            content=data['content'],
            topic=data['topic'],
            round_number=data['round_number'],
            timestamp=data['timestamp'],
            keywords=data.get('keywords', []),
            importance=data.get('importance', 0.5),
            emotion=data.get('emotion', 'neutral'),
            source_file=data.get('source_file', ''),
            spindle_id=data.get('spindle_id'),
            project_id=data.get('project_id'),
            partner_id=data.get('partner_id'),
            location=data.get('location', ''),
            encryption_info=encryption_info,
            source_log_file=data.get('source_log_file', ''),
            source_log_line_start=data.get('source_log_line_start', 0),
            source_log_line_end=data.get('source_log_line_end', 0),
            source_log_byte_start=data.get('source_log_byte_start', 0),
            source_log_byte_end=data.get('source_log_byte_end', 0)
        )


class MemoryLogger:
    """记忆日志管理器 - 专注于最近对话恢复"""
    
    MAX_MEMORIES = 100      # 最大记忆条数
    LOAD_ON_START = 10     # 启动时加载的记忆条数
    
    def __init__(self, db_path: str = "./memory/memory_logger.db",
                 log_dir: str = "./memory/logs",
                 encryption_key: str = None):
        """
        初始化记忆日志管理器
        
        Args:
            db_path: SQLite数据库路径
            log_dir: 记忆日志目录
            encryption_key: 加密/解密密钥（如果使用加密）
        """
        self.db_path = db_path
        self.log_dir = log_dir
        
        # 加密相关
        self.encryption_key = encryption_key
        self.fernet = None
        if self.encryption_key and HAS_CRYPTOGRAPHY:
            self.fernet = Fernet(self.encryption_key.encode())
            print(f"[记忆日志管理器] 加密密钥已加载，支持解密功能")
        
        # ===== 新增：深度语义Transformer引擎 =====
        self.semantic_engine = None
        if DEEP_SEMANTIC_AVAILABLE:
            try:
                self.semantic_engine = get_semantic_engine()
                print(f"[记忆日志管理器] 深度语义Transformer引擎已加载")
            except Exception as e:
                print(f"[记忆日志管理器] 深度语义引擎加载失败: {e}")
        
        # 确保目录存在
        os.makedirs(os.path.dirname(db_path) if os.path.dirname(db_path) else ".", exist_ok=True)
        os.makedirs(log_dir, exist_ok=True)
        
        # 初始化数据库
        self._init_database()
        
        # 当前会话状态
        self.current_topic = "默认话题"
        self.current_round = 0
        
        # 记忆缓存（最近对话，已解密）
        self.memory_cache: List[MemoryLogEntry] = []
        
        # 回游记忆链
        self.memory_chain: List[str] = []
        
        # ===== 新增：语义空间地图 =====
        self.semantic_space_map: Dict[str, List[float]] = {}  # memory_id -> semantic_vector
        self.semantic_similarity_cache: Dict[Tuple[str, str], float] = {}  # (id1, id2) -> similarity
        
        # 关联的树型结构ID
        self.current_spindle_id: int = None
        self.current_project_id: str = None
        self.current_partner_id: str = None
        
        # 共享Token上下文（已解密）
        self.token_context: str = ""
        
        print(f"[记忆日志管理器] 初始化完成")
        print(f"[记忆日志管理器] 数据库: {db_path}")
        print(f"[记忆日志管理器] 日志目录: {log_dir}")
        print(f"[记忆日志管理器] 加密功能: {'已启用' if self.fernet else '未启用'}")
    
    def set_encryption_key(self, key: str):
        """
        设置加密/解密密钥
        
        Args:
            key: AES密钥（base64编码）
        """
        self.encryption_key = key
        if HAS_CRYPTOGRAPHY and key:
            self.fernet = Fernet(key.encode())
            print(f"[记忆日志管理器] 加密密钥已设置")
    
    # ===================== Phase 1: 记忆语义编码 =====================
    
    def _encode_semantic_vector(self, text: str) -> Tuple[List[float], Dict[str, Any]]:
        """
        将文本通过Transformer编码为语义向量
        
        Args:
            text: 待编码的文本
            
        Returns:
            (semantic_vector, understanding_result) - 语义向量和理解结果
        """
        if not self.semantic_engine:
            # 如果没有语义引擎，返回空向量
            return [], {"intent": "unknown", "emotion": "neutral"}
        
        try:
            # 使用深度语义引擎进行理解
            understanding = self.semantic_engine.understand(text)
            
            # 获取语义向量（通过Transformer前向传播）
            token_ids = self.semantic_engine.tokenizer.tokenize(text)
            logits, semantic_vector = self.semantic_engine.model.forward(token_ids)
            
            # 转换为Python列表格式
            vector_list = list(semantic_vector) if semantic_vector else []
            
            return vector_list, understanding
            
        except Exception as e:
            print(f"[记忆日志管理器] 语义编码失败: {e}")
            return [], {"intent": "unknown", "emotion": "neutral"}
    
    def _calculate_semantic_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """
        计算两个语义向量的相似度（余弦相似度）
        
        Args:
            vec1: 语义向量1
            vec2: 语义向量2
            
        Returns:
            相似度值（0-1）
        """
        if not vec1 or not vec2 or len(vec1) != len(vec2):
            return 0.0
        
        try:
            dot = sum(a * b for a, b in zip(vec1, vec2))
            n1 = math.sqrt(sum(x * x for x in vec1))
            n2 = math.sqrt(sum(x * x for x in vec2))
            
            if n1 == 0 or n2 == 0:
                return 0.0
            
            return round(dot / (n1 * n2 + 1e-9), 4)
            
        except Exception as e:
            return 0.0
    
    # ===================== Phase 3: Attention关联机制 =====================
    
    def _build_attention_weights(self, new_vector: List[float], 
                                   existing_vectors: Dict[str, List[float]]) -> Dict[str, float]:
        """
        构建新记忆与现有记忆的注意力权重
        
        Args:
            new_vector: 新记忆的语义向量
            existing_vectors: 现有记忆的语义向量字典 {memory_id: vector}
            
        Returns:
            注意力权重字典 {memory_id: weight}
        """
        if not new_vector or not existing_vectors:
            return {}
        
        # 计算所有相似度
        similarities = {}
        for mem_id, vec in existing_vectors.items():
            sim = self._calculate_semantic_similarity(new_vector, vec)
            similarities[mem_id] = sim
        
        # 使用softmax转换为注意力权重
        if similarities:
            max_sim = max(similarities.values())
            exp_sims = {k: math.exp(v - max_sim) for k, v in similarities.items()}
            sum_exp = sum(exp_sims.values())
            
            attention_weights = {k: round(v / sum_exp, 4) for k, v in exp_sims.items()}
            return attention_weights
        
        return {}
    
    # ===================== Phase 4: 归纳头提取 =====================
    
    def _extract_user_preferences(self, memories: List[MemoryLogEntry]) -> Dict[str, Any]:
        """
        从记忆模式中提取用户偏好
        
        Args:
            memories: 记忆列表
            
        Returns:
            用户偏好字典
        """
        if not memories:
            return {"topics": [], "keywords": [], "intent_patterns": [], "emotion_trends": []}
        
        # 统计话题偏好
        topic_counts = {}
        keyword_counts = {}
        intent_counts = {}
        emotion_counts = {}
        
        for mem in memories:
            # 话题统计
            if mem.topic:
                topic_counts[mem.topic] = topic_counts.get(mem.topic, 0) + 1
            
            # 关键词统计
            for kw in mem.keywords:
                keyword_counts[kw] = keyword_counts.get(kw, 0) + 1
            
            # 意图统计
            if mem.intent:
                intent_counts[mem.intent] = intent_counts.get(mem.intent, 0) + 1
            
            # 情感统计
            if mem.deep_emotion:
                emotion_counts[mem.deep_emotion] = emotion_counts.get(mem.deep_emotion, 0) + 1
            elif mem.emotion:
                emotion_counts[mem.emotion] = emotion_counts.get(mem.emotion, 0) + 1
        
        # 按频率排序
        sorted_topics = sorted(topic_counts.items(), key=lambda x: x[1], reverse=True)[:5]
        sorted_keywords = sorted(keyword_counts.items(), key=lambda x: x[1], reverse=True)[:10]
        sorted_intents = sorted(intent_counts.items(), key=lambda x: x[1], reverse=True)[:5]
        sorted_emotions = sorted(emotion_counts.items(), key=lambda x: x[1], reverse=True)[:5]
        
        return {
            "topics": [t[0] for t in sorted_topics],
            "keywords": [k[0] for k in sorted_keywords],
            "intent_patterns": [i[0] for i in sorted_intents],
            "emotion_trends": [e[0] for e in sorted_emotions],
            "topic_counts": dict(sorted_topics),
            "keyword_counts": dict(sorted_keywords)
        }
    
    def _predict_topic_continuation(self, memories: List[MemoryLogEntry], 
                                      current_input: str = "") -> List[str]:
        """
        预测用户可能的话题延续
        
        Args:
            memories: 记忆列表
            current_input: 当前用户输入
            
        Returns:
            可能的话题延续列表
        """
        if not memories:
            return []
        
        # 获取用户偏好
        preferences = self._extract_user_preferences(memories)
        
        # 基于偏好生成话题延续
        predictions = []
        
        # 1. 基于热门话题
        for topic in preferences["topics"][:3]:
            predictions.append(f"继续讨论{topic}")
        
        # 2. 基于关键词关联
        if preferences["keywords"]:
            top_keywords = preferences["keywords"][:3]
            predictions.append(f"探索{top_keywords[0]}相关内容")
        
        # 3. 基于意图模式
        if preferences["intent_patterns"]:
            top_intent = preferences["intent_patterns"][0]
            if top_intent == "question":
                predictions.append("继续提问深入探讨")
            elif top_intent == "request":
                predictions.append("继续请求帮助")
        
        # 4. 如果有语义引擎，生成联想
        if self.semantic_engine and current_input:
            try:
                associations = self.semantic_engine.generate_associations(current_input, num_samples=2)
                predictions.extend(associations[:2])
            except Exception as e:
                pass
        
        return predictions[:5]  # 返回最多5个预测
    
    # ===================== Phase 5: 语义理解生成 =====================
    
    def generate_semantic_reconnection_prompt(self) -> str:
        """
        基于语义理解生成重连接提示
        
        Returns:
            重连接提示文本
        """
        if not self.memory_cache:
            return ""
        
        # 获取用户偏好
        preferences = self._extract_user_preferences(self.memory_cache)
        
        # 预测话题延续
        predictions = self._predict_topic_continuation(self.memory_cache)
        
        # 构建语义空间地图摘要
        semantic_summary = self._build_semantic_space_summary()
        
        prompt = f"""
──────────────────────────────────────────────────────────────
[语义记忆回游]
──────────────────────────────────────────────────────────────
我们之前讨论过这些话题：
{self._format_topic_list(preferences['topics'])}

关键词偏好：{', '.join(preferences['keywords'][:5])}

意图模式：{', '.join(preferences['intent_patterns'])}

情感趋势：{', '.join(preferences['emotion_trends'])}

语义空间地图：
{semantic_summary}

建议话题延续：
{self._format_predictions(predictions)}

你想继续哪个话题，还是开启新的话题？
──────────────────────────────────────────────────────────────
"""
        return prompt
    
    def _build_semantic_space_summary(self) -> str:
        """构建语义空间地图摘要"""
        if not self.semantic_space_map:
            return "暂无语义空间数据"
        
        # 计算语义聚类
        clusters = self._cluster_memories_by_semantic()
        
        summary_lines = []
        for cluster_name, mem_ids in clusters.items():
            summary_lines.append(f"  - {cluster_name}: {len(mem_ids)}条记忆")
        
        return "\n".join(summary_lines) if summary_lines else "暂无聚类数据"
    
    def _cluster_memories_by_semantic(self) -> Dict[str, List[str]]:
        """基于语义相似度聚类记忆"""
        if not self.semantic_space_map:
            return {}
        
        # 简单聚类：基于相似度阈值
        clusters = {}
        processed = set()
        threshold = 0.7  # 相似度阈值
        
        for mem_id, vec in self.semantic_space_map.items():
            if mem_id in processed:
                continue
            
            # 找到相似的记忆
            cluster = [mem_id]
            processed.add(mem_id)
            
            for other_id, other_vec in self.semantic_space_map.items():
                if other_id in processed:
                    continue
                
                sim = self._calculate_semantic_similarity(vec, other_vec)
                if sim >= threshold:
                    cluster.append(other_id)
                    processed.add(other_id)
            
            # 使用第一个记忆的话题作为聚类名称
            cluster_name = f"聚类_{len(clusters) + 1}"
            for mem in self.memory_cache:
                if mem.memory_id == mem_id and mem.topic:
                    cluster_name = mem.topic
                    break
            
            clusters[cluster_name] = cluster
        
        return clusters
    
    def _format_topic_list(self, topics: List[str]) -> str:
        """格式化话题列表"""
        if not topics:
            return "暂无话题记录"
        
        lines = []
        for i, topic in enumerate(topics, 1):
            lines.append(f"  {i}. {topic}")
        
        return "\n".join(lines)
    
    def _format_predictions(self, predictions: List[str]) -> str:
        """格式化预测列表"""
        if not predictions:
            return "暂无预测"
        
        lines = []
        for i, pred in enumerate(predictions, 1):
            lines.append(f"  {i}. {pred}")
        
        return "\n".join(lines)
    
    def _decrypt_content(self, encrypted_content: str) -> str:
        """
        解密内容
        
        Args:
            encrypted_content: 加密的内容
            
        Returns:
            解密后的内容
        """
        if not self.fernet or not encrypted_content:
            return encrypted_content
        
        try:
            decrypted_bytes = self.fernet.decrypt(encrypted_content.encode())
            return decrypted_bytes.decode('utf-8')
        except Exception as e:
            print(f"[记忆日志管理器] 解密失败: {e}")
            return encrypted_content
    
    def _decrypt_memory_entry(self, entry: MemoryLogEntry) -> MemoryLogEntry:
        """
        解密单个记忆条目（在内存中解密）
        
        Args:
            entry: 加密的记忆条目
            
        Returns:
            解密后的记忆条目
        """
        if not entry.encryption_info.encrypted:
            return entry
        
        if not self.fernet:
            print(f"[记忆日志管理器] 警告：记忆已加密但无密钥可解密: {entry.memory_id}")
            return entry
        
        # 创建解密后的条目
        decrypted_entry = MemoryLogEntry(
            memory_id=entry.memory_id,
            content=entry.content,  # 先保留原内容
            topic=entry.topic,
            round_number=entry.round_number,
            timestamp=entry.timestamp,
            keywords=entry.keywords,
            importance=entry.importance,
            emotion=entry.emotion,
            source_file=entry.source_file,
            spindle_id=entry.spindle_id,
            project_id=entry.project_id,
            partner_id=entry.partner_id,
            location=entry.location,
            encryption_info=entry.encryption_info,
            source_log_file=entry.source_log_file,
            source_log_line_start=entry.source_log_line_start,
            source_log_line_end=entry.source_log_line_end,
            source_log_byte_start=entry.source_log_byte_start,
            source_log_byte_end=entry.source_log_byte_end
        )
        
        # 解密内容字段
        if 'content' in entry.encryption_info.encrypted_fields:
            decrypted_entry.content = self._decrypt_content(entry.content)
        
        return decrypted_entry
    
    def _init_database(self):
        """初始化数据库表 - 记忆日志表（支持旧表迁移）"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                
                # 检查字段数量是否匹配
                cursor.execute("PRAGMA table_info(memory_log)")
                existing_columns = [row[1] for row in cursor.fetchall()]
                
                # 检查是否有完整的字段（包含语义向量）
                expected_columns = [
                    'memory_id', 'content', 'topic', 'round_number', 'timestamp',
                    'keywords', 'importance', 'emotion', 'source_file', 'access_count',
                    'created_at', 'spindle_id', 'project_id', 'partner_id', 'location',
                    'encrypted', 'encryption_method', 'encrypted_fields',
                    'encryption_positions', 'total_encrypted_bytes', 'encryption_timestamp',
                    'source_log_file', 'source_log_line_start', 'source_log_line_end',
                    'source_log_byte_start', 'source_log_byte_end',
                    # ===== 新增：语义向量字段 =====
                    'semantic_vector', 'semantic_dim', 'attention_weights',
                    'intent', 'deep_emotion', 'association_strength'
                ]
                
                # 如果字段不匹配，删除旧表重新创建
                if len(existing_columns) != len(expected_columns):
                    print(f"[记忆日志管理器] 旧数据库表字段不匹配（{len(existing_columns)} != {len(expected_columns)}），重新创建表")
                    cursor.execute("DROP TABLE IF EXISTS memory_log")
                    conn.commit()
                    
                # 检查表是否存在
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='memory_log'")
                table_exists = cursor.fetchone() is not None
                
                if not table_exists:
                    # 创建新表（包含所有字段 + 语义向量字段）
                    cursor.execute('''
                        CREATE TABLE memory_log (
                            memory_id TEXT PRIMARY KEY,
                            content TEXT NOT NULL,
                            topic TEXT NOT NULL,
                            round_number INTEGER DEFAULT 0,
                            timestamp REAL NOT NULL,
                            keywords TEXT,
                            importance REAL DEFAULT 0.5,
                            emotion TEXT DEFAULT 'neutral',
                            source_file TEXT,
                            access_count INTEGER DEFAULT 0,
                            created_at REAL NOT NULL,
                            spindle_id INTEGER,
                            project_id TEXT,
                            partner_id TEXT,
                            location TEXT,
                            encrypted INTEGER DEFAULT 0,
                            encryption_method TEXT,
                            encrypted_fields TEXT,
                            encryption_positions TEXT,
                            total_encrypted_bytes INTEGER DEFAULT 0,
                            encryption_timestamp REAL,
                            source_log_file TEXT,
                            source_log_line_start INTEGER DEFAULT 0,
                            source_log_line_end INTEGER DEFAULT 0,
                            source_log_byte_start INTEGER DEFAULT 0,
                            source_log_byte_end INTEGER DEFAULT 0,
                            semantic_vector TEXT,
                            semantic_dim INTEGER DEFAULT 16,
                            attention_weights TEXT,
                            intent TEXT,
                            deep_emotion TEXT,
                            association_strength REAL DEFAULT 0.0,
                            FOREIGN KEY(spindle_id) REFERENCES distributed_memory_spindle(id),
                            FOREIGN KEY(project_id) REFERENCES distributed_memory_project(project_id),
                            FOREIGN KEY(partner_id) REFERENCES distributed_memory_partner(partner_id)
                        )
                    ''')
                    print("[记忆日志管理器] 创建新数据库表（含语义向量字段）")
                else:
                    # 表已存在，检查并添加缺失的字段（数据库迁移）
                    new_columns = [
                        ('encrypted', 'INTEGER DEFAULT 0'),
                        ('encryption_method', 'TEXT'),
                        ('encrypted_fields', 'TEXT'),
                        ('encryption_positions', 'TEXT'),
                        ('total_encrypted_bytes', 'INTEGER DEFAULT 0'),
                        ('encryption_timestamp', 'REAL'),
                        ('source_log_file', 'TEXT'),
                        ('source_log_line_start', 'INTEGER DEFAULT 0'),
                        ('source_log_line_end', 'INTEGER DEFAULT 0'),
                        ('source_log_byte_start', 'INTEGER DEFAULT 0'),
                        ('source_log_byte_end', 'INTEGER DEFAULT 0'),
                        # ===== 新增：语义向量字段 =====
                        ('semantic_vector', 'TEXT'),
                        ('semantic_dim', 'INTEGER DEFAULT 16'),
                        ('attention_weights', 'TEXT'),
                        ('intent', 'TEXT'),
                        ('deep_emotion', 'TEXT'),
                        ('association_strength', 'REAL DEFAULT 0.0')
                    ]
                    
                    # 添加缺失的字段
                    added_columns = []
                    for col_name, col_type in new_columns:
                        if col_name not in existing_columns:
                            try:
                                cursor.execute(f'ALTER TABLE memory_log ADD COLUMN {col_name} {col_type}')
                                added_columns.append(col_name)
                            except Exception as e:
                                print(f"[记忆日志管理器] 添加字段 {col_name} 失败: {e}")
                    
                    if added_columns:
                        print(f"[记忆日志管理器] 已添加新字段: {', '.join(added_columns)}")
                
                # 索引（安全创建）
                try:
                    cursor.execute('CREATE INDEX IF NOT EXISTS idx_memory_topic ON memory_log(topic)')
                    cursor.execute('CREATE INDEX IF NOT EXISTS idx_memory_timestamp ON memory_log(timestamp)')
                    cursor.execute('CREATE INDEX IF NOT EXISTS idx_memory_importance ON memory_log(importance)')
                    
                    # 检查 encrypted 字段是否存在后再创建索引
                    cursor.execute("PRAGMA table_info(memory_log)")
                    columns = [row[1] for row in cursor.fetchall()]
                    if 'encrypted' in columns:
                        cursor.execute('CREATE INDEX IF NOT EXISTS idx_memory_encrypted ON memory_log(encrypted)')
                except Exception as e:
                    print(f"[记忆日志管理器] 创建索引时出错: {e}")
                
                conn.commit()
        except Exception as e:
            print(f"[记忆日志管理器] 数据库初始化失败: {e}")
            # 尝试删除旧数据库重新创建
            try:
                import os
                if os.path.exists(self.db_path):
                    os.remove(self.db_path)
                    print(f"[记忆日志管理器] 已删除旧数据库，将重新创建")
                    # 再次初始化
                    self._init_database()
            except Exception as e2:
                print(f"[记忆日志管理器] 无法恢复: {e2}")
    
    def _generate_memory_id(self) -> str:
        """生成唯一记忆ID"""
        return f"log_{uuid.uuid4().hex[:12]}"
    
    def _get_log_file_path(self) -> str:
        """获取当前日志文件路径"""
        date_str = time.strftime("%Y%m%d")
        return os.path.join(self.log_dir, f"memory_{date_str}.log")
    
    def _write_to_log_file(self, entry: MemoryLogEntry):
        """写入记忆日志文件"""
        log_file = self._get_log_file_path()
        entry.location = log_file
        
        # 日志格式（包含完整信息，包括加密和源文件信息）
        log_entry = {
            'memory_id': entry.memory_id,
            'location': log_file,
            'time': datetime.fromtimestamp(entry.timestamp).strftime("%Y-%m-%d %H:%M:%S"),
            'topic': entry.topic,
            'topic_round': entry.round_number,
            'content': entry.content[:200] + "..." if len(entry.content) > 200 else entry.content,
            'keywords': entry.keywords,
            'importance': entry.importance,
            'emotion': entry.emotion,
            'timestamp': entry.timestamp,
            'spindle_id': entry.spindle_id,
            'project_id': entry.project_id,
            'partner_id': entry.partner_id,
            'encrypted': entry.encryption_info.encrypted,
            'encryption_method': entry.encryption_info.encryption_method,
            'encrypted_fields': entry.encryption_info.encrypted_fields,
            'total_encrypted_bytes': entry.encryption_info.total_encrypted_bytes,
            'source_log_file': entry.source_log_file,
            'source_log_line_start': entry.source_log_line_start,
            'source_log_line_end': entry.source_log_line_end,
            'source_log_byte_start': entry.source_log_byte_start,
            'source_log_byte_end': entry.source_log_byte_end
        }
        
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(log_entry, ensure_ascii=False) + "\n")
    
    def _read_log_file(self, log_file: str) -> List[MemoryLogEntry]:
        """从日志文件读取记忆"""
        entries = []
        if not os.path.exists(log_file):
            return entries
        
        try:
            with open(log_file, "r", encoding="utf-8") as f:
                for line in f:
                    try:
                        log_entry = json.loads(line.strip())
                        entry = MemoryLogEntry(
                            memory_id=log_entry['memory_id'],
                            content=log_entry['content'],
                            topic=log_entry['topic'],
                            round_number=log_entry.get('topic_round', 0),
                            timestamp=log_entry['timestamp'],
                            keywords=log_entry.get('keywords', []),
                            importance=log_entry.get('importance', 0.5),
                            emotion=log_entry.get('emotion', 'neutral'),
                            source_file='',
                            spindle_id=log_entry.get('spindle_id'),
                            project_id=log_entry.get('project_id'),
                            partner_id=log_entry.get('partner_id'),
                            location=log_entry.get('location', log_file)
                        )
                        entries.append(entry)
                    except (json.JSONDecodeError, KeyError):
                        continue
        except Exception as e:
            print(f"[记忆日志管理器] 读取日志文件失败: {e}")
        
        return entries
    
    def _cleanup_old_memories(self):
        """清理超过限制的旧记忆（仅清理记忆日志，不影响树型结构）"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # 获取总条数
            cursor.execute('SELECT COUNT(*) FROM memory_log')
            count = cursor.fetchone()[0]
            
            if count > self.MAX_MEMORIES:
                delete_count = count - self.MAX_MEMORIES
                
                # 获取最早的记忆ID
                cursor.execute('''
                    SELECT memory_id FROM memory_log
                    ORDER BY timestamp ASC
                    LIMIT ?
                ''', (delete_count,))
                
                old_ids = [row[0] for row in cursor.fetchall()]
                
                # 删除旧记忆
                placeholders = ','.join('?' * len(old_ids))
                cursor.execute(f'''
                    DELETE FROM memory_log
                    WHERE memory_id IN ({placeholders})
                ''', old_ids)
                
                conn.commit()
                print(f"[记忆日志管理器] 已清理 {delete_count} 条旧记忆日志（最早的记忆）")
                print(f"[记忆日志管理器] 注意：这不影响树型记忆结构中的主轴/项目/伙伴记忆")
    
    def set_context(self, topic: str = None, round_number: int = None,
                   spindle_id: int = None, project_id: str = None,
                   partner_id: str = None):
        """
        设置当前上下文（关联到树型结构）
        
        Args:
            topic: 当前话题
            round_number: 话题轮次
            spindle_id: 关联的主轴记忆ID
            project_id: 关联的项目ID
            partner_id: 关联的伙伴ID
        """
        if topic is not None:
            self.current_topic = topic
        if round_number is not None:
            self.current_round = round_number
        if spindle_id is not None:
            self.current_spindle_id = spindle_id
        if project_id is not None:
            self.current_project_id = project_id
        if partner_id is not None:
            self.current_partner_id = partner_id
    
    def add_memory(self, content: str, topic: str = None, round_number: int = None,
                   keywords: List[str] = None, importance: float = 0.5,
                   emotion: str = "neutral", source_file: str = "",
                   spindle_id: int = None, project_id: str = None,
                   partner_id: str = None, encryption_info: EncryptionInfo = None,
                   source_log_file: str = "", source_log_line_start: int = 0,
                   source_log_line_end: int = 0, source_log_byte_start: int = 0,
                   source_log_byte_end: int = 0) -> str:
        """
        添加新记忆日志（支持语义编码）
        
        Args:
            content: 记忆内容
            topic: 话题名称（自动使用当前上下文）
            round_number: 话题轮次（自动使用当前上下文）
            keywords: 关键词列表
            importance: 重要性 (0-1)
            emotion: 情感标签
            source_file: 来源文件
            spindle_id: 关联的主轴记忆ID
            project_id: 关联的项目ID
            partner_id: 关联的伙伴ID
            encryption_info: 加密信息（如果内容被加密）
            source_log_file: 来源日志文件名（session_logger生成的log文件）
            source_log_line_start: 在源日志文件中的起始行
            source_log_line_end: 在源日志文件中的结束行
            source_log_byte_start: 在源日志文件中的起始字节位置
            source_log_byte_end: 在源日志文件中的结束字节位置
        
        Returns:
            记忆ID
        """
        # 使用当前上下文
        topic = topic or self.current_topic
        round_number = round_number if round_number is not None else self.current_round
        spindle_id = spindle_id or self.current_spindle_id
        project_id = project_id or self.current_project_id
        partner_id = partner_id or self.current_partner_id
        
        # 创建记忆条目
        memory_id = self._generate_memory_id()
        timestamp = time.time()
        
        # ===== Phase 1: 语义编码 =====
        semantic_vector = []
        semantic_dim = 16
        intent = ""
        deep_emotion = ""
        attention_weights = {}
        association_strength = 0.0
        
        if self.semantic_engine:
            # 进行语义编码
            semantic_vector, understanding = self._encode_semantic_vector(content)
            semantic_dim = len(semantic_vector) if semantic_vector else 16
            intent = understanding.get("intent", "")
            deep_emotion = understanding.get("emotion", "")
            
            # ===== Phase 3: 构建注意力权重 =====
            if semantic_vector and self.semantic_space_map:
                attention_weights = self._build_attention_weights(semantic_vector, self.semantic_space_map)
                
                # 计算关联强度（与最相似记忆的相似度）
                if attention_weights:
                    max_weight_id = max(attention_weights.items(), key=lambda x: x[1])[0]
                    association_strength = self._calculate_semantic_similarity(
                        semantic_vector, 
                        self.semantic_space_map.get(max_weight_id, [])
                    )
            
            # 更新语义空间地图
            if semantic_vector:
                self.semantic_space_map[memory_id] = semantic_vector
        
        entry = MemoryLogEntry(
            memory_id=memory_id,
            content=content,
            topic=topic,
            round_number=round_number,
            timestamp=timestamp,
            keywords=keywords or [],
            importance=importance,
            emotion=emotion,
            source_file=source_file,
            spindle_id=spindle_id,
            project_id=project_id,
            partner_id=partner_id,
            encryption_info=encryption_info or EncryptionInfo(),
            source_log_file=source_log_file,
            source_log_line_start=source_log_line_start,
            source_log_line_end=source_log_line_end,
            source_log_byte_start=source_log_byte_start,
            source_log_byte_end=source_log_byte_end,
            # ===== 新增：语义向量字段 =====
            semantic_vector=semantic_vector,
            semantic_dim=semantic_dim,
            attention_weights=list(attention_weights.values()) if attention_weights else [],
            intent=intent,
            deep_emotion=deep_emotion,
            association_strength=association_strength
        )
        
        # 保存到数据库（包含语义向量）
        encryption_info = entry.encryption_info
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO memory_log
                (memory_id, content, topic, round_number, timestamp,
                 keywords, importance, emotion, source_file, access_count, created_at,
                 spindle_id, project_id, partner_id, location,
                 encrypted, encryption_method, encrypted_fields,
                 encryption_positions, total_encrypted_bytes, encryption_timestamp,
                 source_log_file, source_log_line_start, source_log_line_end,
                 source_log_byte_start, source_log_byte_end,
                 semantic_vector, semantic_dim, attention_weights,
                 intent, deep_emotion, association_strength)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                memory_id, content, topic, round_number, timestamp,
                json.dumps(keywords or []), importance, emotion, source_file, 0, timestamp,
                spindle_id, project_id, partner_id, "",
                1 if encryption_info.encrypted else 0,
                encryption_info.encryption_method,
                json.dumps(encryption_info.encrypted_fields),
                json.dumps(encryption_info.encryption_positions),
                encryption_info.total_encrypted_bytes,
                encryption_info.encryption_timestamp,
                source_log_file, source_log_line_start, source_log_line_end,
                source_log_byte_start, source_log_byte_end,
                # ===== 新增：语义向量字段 =====
                json.dumps(semantic_vector), semantic_dim,
                json.dumps(attention_weights), intent, deep_emotion, association_strength
            ))
            conn.commit()
        
        # 写入日志文件
        self._write_to_log_file(entry)
        
        # 更新缓存
        self.memory_cache.append(entry)
        self.memory_cache.sort(key=lambda x: x.timestamp, reverse=True)
        
        # 清理旧记忆
        self._cleanup_old_memories()
        
        print(f"[记忆日志管理器] 记忆已添加: {memory_id}")
        return memory_id
    
    def get_recent_memories(self, limit: int = None) -> List[MemoryLogEntry]:
        """
        获取最近的记忆
        
        Args:
            limit: 返回条数（默认为LOAD_ON_START=10）
        
        Returns:
            记忆条目列表
        """
        limit = limit or self.LOAD_ON_START
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT memory_id, content, topic, round_number, timestamp,
                       keywords, importance, emotion, source_file,
                       spindle_id, project_id, partner_id, location,
                       encrypted, encryption_method, encrypted_fields,
                       encryption_positions, total_encrypted_bytes, encryption_timestamp,
                       source_log_file, source_log_line_start, source_log_line_end,
                       source_log_byte_start, source_log_byte_end
                FROM memory_log
                ORDER BY timestamp DESC
                LIMIT ?
            ''', (limit,))
            
            results = []
            for row in cursor.fetchall():
                try:
                    keywords = json.loads(row[5]) if row[5] else []
                except:
                    keywords = []
                
                # 创建加密信息对象
                encryption_info = EncryptionInfo()
                encryption_info.encrypted = bool(row[13])
                encryption_info.encryption_method = row[14] or ""
                try:
                    encryption_info.encrypted_fields = json.loads(row[15]) if row[15] else []
                except:
                    encryption_info.encrypted_fields = []
                try:
                    encryption_info.encryption_positions = json.loads(row[16]) if row[16] else []
                except:
                    encryption_info.encryption_positions = []
                encryption_info.total_encrypted_bytes = row[17] or 0
                encryption_info.encryption_timestamp = row[18]
                
                entry = MemoryLogEntry(
                    memory_id=row[0],
                    content=row[1],
                    topic=row[2],
                    round_number=row[3],
                    timestamp=row[4],
                    keywords=keywords,
                    importance=row[6],
                    emotion=row[7],
                    source_file=row[8],
                    spindle_id=row[9],
                    project_id=row[10],
                    partner_id=row[11],
                    location=row[12] or "",
                    encryption_info=encryption_info,
                    source_log_file=row[19] or "",
                    source_log_line_start=row[20] or 0,
                    source_log_line_end=row[21] or 0,
                    source_log_byte_start=row[22] or 0,
                    source_log_byte_end=row[23] or 0
                )
                results.append(entry)
            
            return results
    
    def load_on_startup(self) -> List[MemoryLogEntry]:
        """
        启动时加载最近的记忆（自动解密加密内容）
        
        Returns:
            最近的记忆条目列表（已解密，放入内存和共享Token上下文）
        """
        print(f"[记忆日志管理器] 正在恢复最近对话...")
        print(f"[记忆日志管理器] 加载最近 {self.LOAD_ON_START} 条记忆...")
        
        # 从数据库加载原始记忆（可能包含加密内容）
        raw_memories = self.get_recent_memories(self.LOAD_ON_START)
        
        # 如果数据库没有记忆，尝试从 elr_sellm_logs 目录读取最近的 log 文件
        if not raw_memories:
            print(f"[记忆日志管理器] 数据库中无记忆记录，尝试从 elr_sellm_logs 目录恢复...")
            raw_memories = self._load_from_session_logs()
            if raw_memories:
                print(f"[记忆日志管理器] 已从会话日志恢复 {len(raw_memories)} 条记忆")
        
        # 在内存中解密加密的记忆
        self.memory_cache = []
        encrypted_count = 0
        
        for entry in raw_memories:
            if entry.encryption_info.encrypted:
                encrypted_count += 1
                decrypted_entry = self._decrypt_memory_entry(entry)
                self.memory_cache.append(decrypted_entry)
                print(f"[记忆日志管理器] 已解密记忆: {entry.memory_id} (话题: {entry.topic})")
            else:
                self.memory_cache.append(entry)
        
        # 同时读取对应的日志文件内容
        self._load_log_files_for_memories()
        
        # 生成共享Token上下文（已解密的内容）
        self.token_context = self.generate_token_context()
        
        print(f"[记忆日志管理器] 已恢复 {len(self.memory_cache)} 条最近对话")
        print(f"[记忆日志管理器] 其中 {encrypted_count} 条已在内存中解密")
        print(f"[记忆日志管理器] 共享Token上下文已生成")
        
        if self.memory_chain:
            print(f"[记忆日志管理器] 回游记忆链: {' → '.join(self.memory_chain[-5:])}")
        
        return self.memory_cache
    
    def _load_from_session_logs(self) -> List[MemoryLogEntry]:
        """
        从 elr_sellm_logs 目录读取最近的会话日志文件并恢复记忆
        
        Returns:
            恢复的记忆条目列表
        """
        session_logs_dir = os.path.join(os.path.dirname(os.path.dirname(self.db_path)), "elr_sellm_logs")
        
        if not os.path.exists(session_logs_dir):
            print(f"[记忆日志管理器] 会话日志目录不存在: {session_logs_dir}")
            return []
        
        # 获取所有 log 文件，按修改时间排序
        log_files = []
        for filename in os.listdir(session_logs_dir):
            if filename.startswith("elr_sellm_") and filename.endswith(".log"):
                filepath = os.path.join(session_logs_dir, filename)
                log_files.append((os.path.getmtime(filepath), filepath))
        
        # 按修改时间从新到旧排序，取最近的10个文件
        log_files.sort(reverse=True, key=lambda x: x[0])
        recent_files = log_files[:10]
        
        recovered_memories = []
        
        for _, log_filepath in recent_files:
            try:
                # 读取会话日志文件
                with open(log_filepath, 'r', encoding='utf-8') as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        
                        # 尝试解析为 JSON 格式
                        try:
                            data = json.loads(line)
                        except:
                            continue
                        
                        # 提取对话信息
                        user_content = data.get('user_content', '')
                        ai_content = data.get('ai_content', '')
                        topic = data.get('topic', '默认话题')
                        round_number = data.get('round_number', 0)
                        timestamp = data.get('timestamp', time.time())
                        
                        if not user_content and not ai_content:
                            continue
                        
                        # 构建记忆内容
                        memory_content = []
                        if user_content:
                            memory_content.append(f"用户: {user_content}")
                        if ai_content:
                            memory_content.append(f"AI: {ai_content}")
                        
                        # 创建加密信息
                        encryption_info = EncryptionInfo()
                        encryption_info.encrypted = data.get('encryption_result', {}).get('encrypted', False)
                        if encryption_info.encrypted:
                            encryption_result = data.get('encryption_result', {})
                            encryption_info.encryption_method = encryption_result.get('encryption_method', '')
                            encryption_info.encrypted_fields = encryption_result.get('encrypted_fields', [])
                            encryption_info.encryption_positions = encryption_result.get('encryption_positions', [])
                            encryption_info.total_encrypted_bytes = encryption_result.get('total_encrypted_bytes', 0)
                            encryption_info.encryption_timestamp = encryption_result.get('encryption_timestamp', None)
                        
                        # 添加记忆（不写入数据库，只在内存中）
                        memory_id = self._generate_memory_id()
                        entry = MemoryLogEntry(
                            memory_id=memory_id,
                            content='\n'.join(memory_content),
                            topic=topic,
                            round_number=round_number,
                            timestamp=timestamp,
                            keywords=[],
                            importance=0.5,
                            emotion='neutral',
                            source_file='',
                            spindle_id=None,
                            project_id=None,
                            partner_id=None,
                            location=log_filepath,
                            encryption_info=encryption_info,
                            source_log_file=log_filepath,
                            source_log_line_start=0,
                            source_log_line_end=0,
                            source_log_byte_start=0,
                            source_log_byte_end=0
                        )
                        
                        recovered_memories.append(entry)
                        
            except Exception as e:
                print(f"[记忆日志管理器] 读取会话日志失败 {log_filepath}: {e}")
                continue
        
        # 按时间从新到旧排序
        recovered_memories.sort(key=lambda x: x.timestamp, reverse=True)
        return recovered_memories[:self.LOAD_ON_START]
    
    def get_token_context(self) -> str:
        """
        获取共享Token上下文（已解密的记忆内容）
        
        Returns:
            Token上下文字符串
        """
        if not self.token_context:
            self.token_context = self.generate_token_context()
        return self.token_context
    
    def _load_log_files_for_memories(self):
        """加载记忆关联的日志文件内容"""
        for entry in self.memory_cache:
            if entry.location and os.path.exists(entry.location):
                log_entries = self._read_log_file(entry.location)
                # 找到对应的记忆
                for log_entry in log_entries:
                    if log_entry.memory_id == entry.memory_id:
                        # 更新完整内容
                        entry.content = log_entry.content
                        break
    
    def build_memory_chain(self) -> List[str]:
        """
        构建回游记忆链
        
        Returns:
            记忆链（按时间倒序排列的记忆ID列表）
        """
        if not self.memory_cache:
            self.load_on_startup()
        
        # 按时间倒序排列
        self.memory_chain = [entry.memory_id for entry in self.memory_cache]
        return self.memory_chain
    
    def generate_token_context(self) -> str:
        """
        生成共享Token上下文（用于恢复对话）
        
        Returns:
            Token上下文字符串
        """
        # 防止递归：如果缓存为空，直接返回空字符串，不再调用 load_on_startup
        if not self.memory_cache:
            return ""
        
        context_parts = []
        context_parts.append("【最近对话记忆恢复】")
        context_parts.append("")
        
        # 按时间顺序（从旧到新）
        for i, entry in enumerate(reversed(self.memory_cache)):
            time_str = datetime.fromtimestamp(entry.timestamp).strftime("%m-%d %H:%M")
            
            # 话题标记
            topic_marker = ""
            if i == 0 or entry.topic != self.memory_cache[len(self.memory_cache) - 1 - i + 1].topic:
                topic_marker = f" [话题: {entry.topic}]"
            
            context_parts.append(f"{time_str}{topic_marker}")
            context_parts.append(f"  {entry.content}")
            context_parts.append("")
        
        # 添加关键词摘要
        all_keywords = []
        for entry in self.memory_cache:
            all_keywords.extend(entry.keywords)
        
        if all_keywords:
            unique_keywords = list(set(all_keywords))[:10]
            context_parts.append("【关键词】: " + ", ".join(unique_keywords))
        
        return "\n".join(context_parts)
    
    def generate_reconnection_prompt(self) -> str:
        """
        生成重连接提示（引导用户继续对话）
        
        Returns:
            重连接提示字符串
        """
        if not self.memory_cache:
            return ""
        
        # 按话题分组统计
        topic_counts = {}
        for entry in self.memory_cache:
            topic = entry.topic or "默认话题"
            if topic not in topic_counts:
                topic_counts[topic] = 0
            topic_counts[topic] += 1
        
        # 按出现次数排序
        sorted_topics = sorted(topic_counts.items(), key=lambda x: x[1], reverse=True)
        
        # 构建提示
        prompt_parts = []
        prompt_parts.append("【记忆回游】我们之前讨论过这些话题：")
        prompt_parts.append("")
        
        for i, (topic, count) in enumerate(sorted_topics[:5], 1):
            prompt_parts.append(f"  {i}. {topic}（{count}次对话）")
        
        # 添加关键词
        all_keywords = []
        for entry in self.memory_cache:
            all_keywords.extend(entry.keywords)
        
        if all_keywords:
            unique_keywords = list(set(all_keywords))[:8]
            prompt_parts.append("")
            prompt_parts.append(f"关键词：{', '.join(unique_keywords)}")
        
        prompt_parts.append("")
        prompt_parts.append("你想继续哪个话题，还是开启新的话题？")
        
        return "\n".join(prompt_parts)
    
    def get_memories_by_topic(self, topic: str) -> List[MemoryLogEntry]:
        """
        获取特定话题的记忆
        
        Args:
            topic: 话题名称
        
        Returns:
            记忆列表
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT memory_id, content, topic, round_number, timestamp,
                       keywords, importance, emotion, source_file,
                       spindle_id, project_id, partner_id, location
                FROM memory_log
                WHERE topic LIKE ?
                ORDER BY timestamp DESC
            ''', (f'%{topic}%',))
            
            results = []
            for row in cursor.fetchall():
                try:
                    keywords = json.loads(row[5]) if row[5] else []
                except:
                    keywords = []
                
                entry = MemoryLogEntry(
                    memory_id=row[0],
                    content=row[1],
                    topic=row[2],
                    round_number=row[3],
                    timestamp=row[4],
                    keywords=keywords,
                    importance=row[6],
                    emotion=row[7],
                    source_file=row[8],
                    spindle_id=row[9],
                    project_id=row[10],
                    partner_id=row[11],
                    location=row[12] or ""
                )
                results.append(entry)
            
            return results
    
    def get_memory_summary(self) -> Dict[str, Any]:
        """
        获取记忆摘要
        
        Returns:
            摘要信息
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # 总数
            cursor.execute('SELECT COUNT(*) FROM memory_log')
            total = cursor.fetchone()[0]
            
            # 按话题统计
            cursor.execute('''
                SELECT topic, COUNT(*) as cnt
                FROM memory_log
                GROUP BY topic
                ORDER BY cnt DESC
                LIMIT 10
            ''')
            topics = [{'topic': row[0], 'count': row[1]} for row in cursor.fetchall()]
            
            # 最近的记忆
            recent = self.get_recent_memories(3)
            
            # 加密统计
            cursor.execute('''
                SELECT COUNT(*) FROM memory_log WHERE encrypted = 1
            ''')
            encrypted_count = cursor.fetchone()[0]
            
            return {
                'total_memories': total,
                'max_memories': self.MAX_MEMORIES,
                'load_on_start': self.LOAD_ON_START,
                'topics': topics,
                'recent_topics': [e.topic for e in recent],
                'cache_size': len(self.memory_cache),
                'encrypted_count': encrypted_count
            }
    
    def print_encryption_info(self, memory_id: str = None):
        """
        打印记忆的加密信息摘要
        
        Args:
            memory_id: 记忆ID，如果为None则打印所有加密记忆的信息
        """
        if memory_id:
            # 打印单个记忆的加密信息
            entry = self.get_memory_by_id(memory_id)
            if entry:
                info = entry.encryption_info
                print(f"\n[加密信息] 记忆ID: {memory_id}")
                print(f"  是否加密: {'是' if info.encrypted else '否'}")
                if info.encrypted:
                    print(f"  加密方法: {info.encryption_method}")
                    print(f"  加密字段: {', '.join(info.encrypted_fields)}")
                    print(f"  加密位置数: {len(info.encryption_positions)}")
                    print(f"  加密总字节: {info.total_encrypted_bytes} bytes")
                    print(f"  加密时间: {datetime.fromtimestamp(info.encryption_timestamp).isoformat() if info.encryption_timestamp else '未知'}")
                    print(f"  详细位置:")
                    for pos in info.encryption_positions:
                        print(f"    - 字段: {pos['field']}, 位置: {pos['start']}-{pos['end']}, 字节: {pos['bytes']}")
        else:
            # 打印所有加密记忆的汇总信息
            encrypted_entries = [e for e in self.memory_cache if e.encryption_info.encrypted]
            if encrypted_entries:
                print(f"\n[加密记忆汇总]")
                print(f"  加密记忆总数: {len(encrypted_entries)}")
                for entry in encrypted_entries:
                    info = entry.encryption_info
                    print(f"\n  记忆ID: {entry.memory_id}")
                    print(f"    话题: {entry.topic}")
                    print(f"    加密方法: {info.encryption_method}")
                    print(f"    加密字段: {', '.join(info.encrypted_fields)}")
                    print(f"    加密字节: {info.total_encrypted_bytes} bytes")
    
    def clear_all_memories(self):
        """清空所有记忆日志（谨慎使用）"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('DELETE FROM memory_log')
            conn.commit()
        
        self.memory_cache = []
        self.memory_chain = []
        print("[记忆日志管理器] 已清空所有记忆日志")
        print("[记忆日志管理器] 注意：这不影响树型记忆结构")


# 全局实例
_memory_logger_instance: Optional[MemoryLogger] = None


def get_memory_logger(db_path: str = "./memory/memory_logger.db",
                     log_dir: str = "./memory/logs",
                     encryption_key: str = None) -> MemoryLogger:
    """
    获取全局记忆日志管理器实例
    
    Args:
        db_path: SQLite数据库路径
        log_dir: 记忆日志目录
        encryption_key: 加密/解密密钥（可选）
        
    Returns:
        记忆日志管理器实例
    """
    global _memory_logger_instance
    if _memory_logger_instance is None:
        _memory_logger_instance = MemoryLogger(db_path, log_dir, encryption_key)
    elif encryption_key is not None and _memory_logger_instance.encryption_key is None:
        _memory_logger_instance.set_encryption_key(encryption_key)
    return _memory_logger_instance


def reset_memory_logger():
    """重置全局记忆日志管理器实例"""
    global _memory_logger_instance
    _memory_logger_instance = None
