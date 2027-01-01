from typing import Dict, List, Any, Optional
import json
import os

class KnowledgeGraph:
    """知识图谱 - 存储和查询知识关系"""
    
    def __init__(self, storage_path: str = "./data/knowledge_graph.json"):
        self.storage_path = storage_path
        self.nodes: Dict[str, Dict[str, Any]] = {}
        self.edges: List[Dict[str, Any]] = []
        
        self._load_graph()
    
    def add_node(self, node_id: str, label: str, properties: Optional[Dict[str, Any]] = None):
        """添加节点"""
        self.nodes[node_id] = {
            'id': node_id,
            'label': label,
            'properties': properties or {},
            'created_at': self._get_timestamp()
        }
    
    def add_edge(self, source_id: str, target_id: str, relation_type: str, properties: Optional[Dict[str, Any]] = None):
        """添加边（关系）"""
        if source_id not in self.nodes or target_id not in self.nodes:
            raise ValueError("源节点或目标节点不存在")
        
        edge = {
            'id': f"edge_{len(self.edges) + 1}",
            'source': source_id,
            'target': target_id,
            'relation': relation_type,
            'properties': properties or {},
            'created_at': self._get_timestamp()
        }
        
        self.edges.append(edge)
    
    def get_node(self, node_id: str) -> Optional[Dict[str, Any]]:
        """获取节点"""
        return self.nodes.get(node_id)
    
    def get_related_nodes(self, node_id: str, relation_type: Optional[str] = None) -> List[Dict[str, Any]]:
        """获取相关节点"""
        related = []
        
        for edge in self.edges:
            if relation_type and edge['relation'] != relation_type:
                continue
            
            if edge['source'] == node_id:
                related.append(self.nodes.get(edge['target']))
            elif edge['target'] == node_id:
                related.append(self.nodes.get(edge['source']))
        
        return [n for n in related if n]
    
    def search_nodes(self, query: str) -> List[Dict[str, Any]]:
        """搜索节点"""
        results = []
        query_lower = query.lower()
        
        for node in self.nodes.values():
            if query_lower in node['label'].lower():
                results.append(node)
            elif any(query_lower in str(v).lower() for v in node['properties'].values()):
                results.append(node)
        
        return results
    
    def delete_node(self, node_id: str):
        """删除节点"""
        if node_id in self.nodes:
            del self.nodes[node_id]
            self.edges = [e for e in self.edges if e['source'] != node_id and e['target'] != node_id]
    
    def delete_edge(self, edge_id: str):
        """删除边"""
        self.edges = [e for e in self.edges if e['id'] != edge_id]
    
    def get_stats(self) -> Dict[str, int]:
        """获取统计信息"""
        return {
            'nodes': len(self.nodes),
            'edges': len(self.edges)
        }
    
    def _load_graph(self):
        """加载知识图谱"""
        if os.path.exists(self.storage_path):
            try:
                with open(self.storage_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.nodes = data.get('nodes', {})
                    self.edges = data.get('edges', [])
            except Exception:
                pass
    
    def save_graph(self):
        """保存知识图谱"""
        data = {
            'nodes': self.nodes,
            'edges': self.edges
        }
        
        os.makedirs(os.path.dirname(self.storage_path), exist_ok=True)
        with open(self.storage_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    
    def _get_timestamp(self) -> float:
        """获取时间戳"""
        import time
        return time.time()
    
    def export_graphviz(self) -> str:
        """导出为Graphviz格式"""
        lines = ["digraph KnowledgeGraph {"]
        
        for node in self.nodes.values():
            label = node['label'].replace('"', '\\"')
            lines.append(f'    "{node["id"]}" [label="{label}"];')
        
        for edge in self.edges:
            relation = edge['relation'].replace('"', '\\"')
            lines.append(f'    "{edge["source"]}" -> "{edge["target"]}" [label="{relation}"];')
        
        lines.append("}")
        
        return "\n".join(lines)