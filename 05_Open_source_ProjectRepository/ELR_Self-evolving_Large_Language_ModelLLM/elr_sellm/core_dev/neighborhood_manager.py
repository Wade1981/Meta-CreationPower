"""
ELR-SELLM 邻域管理器（NeighborhoodManager）
基于语义时空邻域关联法则

职责：
1. 管理语义邻域结构（词→相关词列表）
2. 实现置信度邻域传播（传播系数0.3）
3. 动态扩展邻域关系（从交互中学习）
4. 检测孤立词（无邻域关系的词）
5. 提供语义网络统计

四大法则映射：
  - 拓扑连续性：邻域关系保持语义连续
  - 同胚不变性：相似操作结构保持邻域
  - 自组织演化：邻域从交互中动态生长
  - 邻域关联：置信度沿邻域边传播
"""

import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Dict, List, Set, Optional, Tuple


@dataclass
class NeighborhoodEdge:
    """邻域边 - 两个词之间的邻域关系"""
    word_a: str
    word_b: str
    relation_type: str = "synonym"   # synonym / co_occurrence / operation_shared
    strength: float = 1.0             # 关系强度 [0,1]
    created_at: float = field(default_factory=time.time)
    co_occurrence_count: int = 0       # 共现次数


class NeighborhoodManager:
    """
    语义邻域管理器
    
    管理词与词之间的邻域关系，实现置信度传播。
    
    核心机制：
    - 当某个词的置信度变化时，向其邻域词传播（传播系数0.3）
    - 传播是双向的，但有上限保护
    - 邻域关系可以从交互中动态学习（共现关系）
    
    集成方式：
    - 由 EnhancedSemanticConstructionEngine 在 PROPAGATE_NEIGHBORHOOD 动作中调用
    - 传播结果反馈到 SemanticEnvironment.update_confidence
    """
    
    PROPAGATION_FACTOR = 0.3  # 传播系数
    
    # 初始邻域定义（按操作类型分组）
    INITIAL_NEIGHBORHOODS = {
        "binary_arithmetic": ["加", "减", "乘", "除", "加上", "减去", "相加", "相减", "相乘", "相除", "乘以", "除以", "求和"],
        "comparison": ["大于", "小于", "等于", "不等于", "至少", "至多", "比较"],
        "conditional": ["如果", "那么", "否则", "假设", "条件"],
        "quantifier": ["所有", "存在", "每个", "有些", "任意"],
        "assignment": ["等于", "是", "设为", "赋值", "定义"],
        "logical": ["并且", "或者", "不是", "非", "且", "或"],
        "request": ["请", "帮", "算", "求", "帮我"],
        "relation": ["属于", "包含", "位于"],
    }
    
    def __init__(self, semantic_map: Dict = None):
        """
        Args:
            semantic_map: 语义映射表引用（SemanticEnvironment.semantic_map）
        """
        self.semantic_map = semantic_map or {}
        
        # 邻域关系存储：word → {neighbor_word: NeighborhoodEdge}
        self.neighborhoods: Dict[str, Dict[str, NeighborhoodEdge]] = defaultdict(dict)
        
        # 操作类型索引：operation → [words]
        self.operation_index: Dict[str, List[str]] = defaultdict(list)
        
        # 共现统计：用于动态学习邻域
        self.co_occurrence_counts: Dict[Tuple[str, str], int] = defaultdict(int)
        
        # 传播历史（用于审计）
        self.propagation_history: deque = deque(maxlen=500)
        
        # 初始化邻域
        self._build_initial_neighborhoods()
        self._build_operation_index()
    
    def _build_initial_neighborhoods(self):
        """基于操作类型构建初始邻域"""
        for group_name, words in self.INITIAL_NEIGHBORHOODS.items():
            # 同组内所有词互为邻域
            for i, word_a in enumerate(words):
                for j, word_b in enumerate(words):
                    if i != j:
                        self._add_edge(word_a, word_b, "operation_shared", 0.8)
    
    def _build_operation_index(self):
        """从语义映射表构建操作类型索引"""
        self.operation_index.clear()
        if self.semantic_map:
            for word, entry in self.semantic_map.items():
                operation = getattr(entry, 'operation', '') if hasattr(entry, 'operation') else entry.get('operation', '')
                if operation:
                    self.operation_index[operation].append(word)
    
    def _add_edge(self, word_a: str, word_b: str, 
                  relation_type: str = "synonym", 
                  strength: float = 1.0) -> NeighborhoodEdge:
        """添加邻域边（双向）"""
        edge = NeighborhoodEdge(
            word_a=word_a, word_b=word_b,
            relation_type=relation_type,
            strength=strength
        )
        self.neighborhoods[word_a][word_b] = edge
        # 反向边
        reverse_edge = NeighborhoodEdge(
            word_a=word_b, word_b=word_a,
            relation_type=relation_type,
            strength=strength
        )
        self.neighborhoods[word_b][word_a] = reverse_edge
        return edge
    
    def propagate_confidence(self, word: str, delta: float,
                             semantic_map: Dict = None) -> List[dict]:
        """
        当某个词置信度变化时，向邻域词传播
        
        传播公式：neighbor_confidence += delta * PROPAGATION_FACTOR
        
        Args:
            word: 置信度发生变化的词
            delta: 置信度变化量（正为提升，负为降低）
            semantic_map: 语义映射表（用于实际更新置信度）
        
        Returns:
            list: 传播记录列表 [{word, delta, new_confidence}]
        """
        if word not in self.neighborhoods:
            return []
        
        # 更新语义映射表引用
        if semantic_map:
            self.semantic_map = semantic_map
            self._build_operation_index()
        
        propagation_records = []
        propagated_delta = delta * self.PROPAGATION_FACTOR
        
        for neighbor_word, edge in self.neighborhoods[word].items():
            if neighbor_word in self.semantic_map:
                entry = self.semantic_map[neighbor_word]
                if hasattr(entry, 'confidence'):
                    old_conf = entry.confidence
                    # 传播有上限保护
                    new_conf = max(0.0, min(1.0, old_conf + propagated_delta * edge.strength))
                    actual_delta = new_conf - old_conf
                    
                    if abs(actual_delta) > 0.001:  # 忽略微小变化
                        entry.confidence = new_conf
                        entry.last_verified = time.time()
                        
                        propagation_records.append({
                            "source_word": word,
                            "neighbor_word": neighbor_word,
                            "relation_type": edge.relation_type,
                            "old_confidence": round(old_conf, 4),
                            "new_confidence": round(new_conf, 4),
                            "delta": round(actual_delta, 4),
                            "propagated_delta": round(propagated_delta * edge.strength, 4)
                        })
        
        # 记录传播历史
        if propagation_records:
            self.propagation_history.append({
                "timestamp": time.time(),
                "source_word": word,
                "source_delta": round(delta, 4),
                "propagated_count": len(propagation_records),
                "records": propagation_records
            })
        
        return propagation_records
    
    def get_neighborhood(self, word: str) -> List[str]:
        """获取某个词的邻域词列表"""
        if word not in self.neighborhoods:
            return []
        return list(self.neighborhoods[word].keys())
    
    def add_neighborhood(self, word: str, neighbors: List[str],
                         relation_type: str = "co_occurrence",
                         strength: float = 0.5):
        """
        动态添加邻域关系（从交互中学习）
        
        当两个词经常在同一个句子中出现时，建立共现邻域关系
        """
        for neighbor in neighbors:
            if neighbor != word:
                # 检查是否已存在
                if neighbor not in self.neighborhoods.get(word, {}):
                    self._add_edge(word, neighbor, relation_type, strength)
    
    def learn_from_co_occurrence(self, tokens: List[str]):
        """
        从token共现中学习邻域关系
        
        同一句子中出现的词，如果共现次数超过阈值，
        则建立共现邻域关系
        """
        CO_OCCURRENCE_THRESHOLD = 3  # 共现阈值
        
        # 统计共现
        for i, word_a in enumerate(tokens):
            for j, word_b in enumerate(tokens):
                if i < j and word_a != word_b:
                    key = tuple(sorted([word_a, word_b]))
                    self.co_occurrence_counts[key] += 1
                    
                    # 超过阈值，建立邻域关系
                    if self.co_occurrence_counts[key] >= CO_OCCURRENCE_THRESHOLD:
                        if word_b not in self.neighborhoods.get(word_a, {}):
                            strength = min(1.0, self.co_occurrence_counts[key] / 10.0)
                            self._add_edge(word_a, word_b, "co_occurrence", strength)
    
    def find_isolated_words(self) -> List[str]:
        """
        找出孤立词（无邻域关系的词）
        
        这些词需要建立关联，提示系统关注
        """
        if not self.semantic_map:
            return []
        
        isolated = []
        for word in self.semantic_map:
            if word not in self.neighborhoods or len(self.neighborhoods[word]) == 0:
                isolated.append(word)
        return isolated
    
    def get_neighborhood_by_operation(self, word: str) -> List[str]:
        """
        基于操作类型获取邻域
        
        如果word映射到操作X，返回所有映射到操作X的词
        """
        if not self.semantic_map or word not in self.semantic_map:
            return []
        
        entry = self.semantic_map[word]
        operation = getattr(entry, 'operation', '') if hasattr(entry, 'operation') else ''
        if not operation:
            return []
        
        # 更新操作索引
        self._build_operation_index()
        
        # 返回同操作类型的词（排除自身）
        return [w for w in self.operation_index.get(operation, []) if w != word]
    
    def get_network_stats(self) -> dict:
        """获取语义网络统计"""
        total_edges = sum(len(neighbors) for neighbors in self.neighborhoods.values())
        node_count = len(self.neighborhoods)
        
        # 按关系类型统计
        type_counts = defaultdict(int)
        for word, neighbors in self.neighborhoods.items():
            for neighbor, edge in neighbors.items():
                type_counts[edge.relation_type] += 1
        
        # 平均度数
        avg_degree = total_edges / max(node_count, 1)
        
        return {
            "node_count": node_count,
            "edge_count": total_edges // 2,  # 双向边，除以2
            "avg_degree": round(avg_degree, 2),
            "by_relation_type": dict(type_counts),
            "co_occurrence_pairs": len(self.co_occurrence_counts),
            "propagation_count": len(self.propagation_history)
        }
    
    def get_propagation_history(self, n: int = 10) -> List[dict]:
        """获取最近N次传播历史"""
        recent = list(self.propagation_history)[-n:]
        return [
            {
                "timestamp": r["timestamp"],
                "source_word": r["source_word"],
                "source_delta": r["source_delta"],
                "propagated_count": r["propagated_count"]
            }
            for r in recent
        ]
    
    def update_semantic_map(self, semantic_map: Dict):
        """更新语义映射表引用并重建索引"""
        self.semantic_map = semantic_map
        self._build_operation_index()
    
    def export_neighborhoods(self) -> dict:
        """导出邻域关系（供可携带摘要使用）"""
        result = {}
        for word, neighbors in self.neighborhoods.items():
            result[word] = [
                {
                    "neighbor": n,
                    "type": e.relation_type,
                    "strength": round(e.strength, 2)
                }
                for n, e in neighbors.items()
            ]
        return result
    
    def import_neighborhoods(self, data: dict):
        """从可携带摘要导入邻域关系"""
        for word, neighbors in data.items():
            for neighbor_info in neighbors:
                self._add_edge(
                    word, neighbor_info["neighbor"],
                    neighbor_info.get("type", "synonym"),
                    neighbor_info.get("strength", 0.5)
                )
