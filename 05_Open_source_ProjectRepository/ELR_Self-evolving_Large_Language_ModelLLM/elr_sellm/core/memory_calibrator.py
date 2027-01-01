from typing import Dict, List, Any, Optional

class MemoryCalibrator:
    """记忆校准器 - 碳硅记忆整合"""
    
    def __init__(self):
        self.conflicts: List[Dict[str, Any]] = []
        self.resolution_strategies = {
            'timestamp': self._resolve_by_timestamp,
            'confidence': self._resolve_by_confidence,
            'source': self._resolve_by_source,
            'manual': self._resolve_manually
        }
    
    def check_consistency(self, human_memory: Dict[str, Any], silicon_memory: Dict[str, Any]) -> List[Dict[str, Any]]:
        """检查记忆一致性"""
        conflicts = []
        
        human_topics = set(human_memory.keys())
        silicon_topics = set(silicon_memory.keys())
        
        common_topics = human_topics & silicon_topics
        
        for topic in common_topics:
            human_content = human_memory[topic]
            silicon_content = silicon_memory[topic]
            
            if human_content != silicon_content:
                conflicts.append({
                    'topic': topic,
                    'human_version': human_content,
                    'silicon_version': silicon_content,
                    'conflict_type': 'content_mismatch',
                    'severity': self._assess_severity(human_content, silicon_content)
                })
        
        missing_in_human = silicon_topics - human_topics
        for topic in missing_in_human:
            conflicts.append({
                'topic': topic,
                'human_version': None,
                'silicon_version': silicon_memory[topic],
                'conflict_type': 'missing_in_human',
                'severity': 'low'
            })
        
        missing_in_silicon = human_topics - silicon_topics
        for topic in missing_in_silicon:
            conflicts.append({
                'topic': topic,
                'human_version': human_memory[topic],
                'silicon_version': None,
                'conflict_type': 'missing_in_silicon',
                'severity': 'medium'
            })
        
        self.conflicts = conflicts
        return conflicts
    
    def _assess_severity(self, content1: str, content2: str) -> str:
        """评估冲突严重程度"""
        if content1.strip() == content2.strip():
            return 'none'
        elif content1.lower() == content2.lower():
            return 'low'
        elif len(set(content1.split()) & set(content2.split())) > 0.5 * len(set(content1.split())):
            return 'medium'
        else:
            return 'high'
    
    def resolve_conflict(self, conflicts: List[Dict[str, Any]], strategy: str = 'timestamp') -> Dict[str, Any]:
        """解决记忆冲突"""
        results = {
            'resolved': [],
            'unresolved': [],
            'merged_memory': {}
        }
        
        resolver = self.resolution_strategies.get(strategy)
        if not resolver:
            resolver = self._resolve_by_timestamp
        
        for conflict in conflicts:
            result = resolver(conflict)
            if result['status'] == 'resolved':
                results['resolved'].append(result)
                results['merged_memory'][conflict['topic']] = result['resolved_value']
            else:
                results['unresolved'].append(result)
        
        return results
    
    def _resolve_by_timestamp(self, conflict: Dict[str, Any]) -> Dict[str, Any]:
        """按时间戳解决冲突"""
        if conflict['human_version'] and conflict['silicon_version']:
            return {
                'topic': conflict['topic'],
                'status': 'resolved',
                'strategy': 'timestamp',
                'resolved_value': conflict['silicon_version']
            }
        elif conflict['human_version']:
            return {
                'topic': conflict['topic'],
                'status': 'resolved',
                'strategy': 'timestamp',
                'resolved_value': conflict['human_version']
            }
        else:
            return {
                'topic': conflict['topic'],
                'status': 'resolved',
                'strategy': 'timestamp',
                'resolved_value': conflict['silicon_version']
            }
    
    def _resolve_by_confidence(self, conflict: Dict[str, Any]) -> Dict[str, Any]:
        """按置信度解决冲突"""
        if conflict.get('human_confidence', 0.5) > conflict.get('silicon_confidence', 0.5):
            return {
                'topic': conflict['topic'],
                'status': 'resolved',
                'strategy': 'confidence',
                'resolved_value': conflict['human_version']
            }
        else:
            return {
                'topic': conflict['topic'],
                'status': 'resolved',
                'strategy': 'confidence',
                'resolved_value': conflict['silicon_version']
            }
    
    def _resolve_by_source(self, conflict: Dict[str, Any]) -> Dict[str, Any]:
        """按来源解决冲突"""
        return {
            'topic': conflict['topic'],
            'status': 'resolved',
            'strategy': 'source',
            'resolved_value': conflict['human_version'] or conflict['silicon_version']
        }
    
    def _resolve_manually(self, conflict: Dict[str, Any]) -> Dict[str, Any]:
        """手动解决冲突"""
        return {
            'topic': conflict['topic'],
            'status': 'pending',
            'strategy': 'manual',
            'message': '需要人工干预解决此冲突'
        }
    
    def sync_memory(self, human_memory: Dict[str, Any], silicon_memory: Dict[str, Any]) -> Dict[str, Any]:
        """同步碳硅记忆"""
        conflicts = self.check_consistency(human_memory, silicon_memory)
        resolution = self.resolve_conflict(conflicts)
        
        merged_memory = {**human_memory, **silicon_memory}
        merged_memory.update(resolution['merged_memory'])
        
        return {
            'merged_memory': merged_memory,
            'conflicts_found': len(conflicts),
            'conflicts_resolved': len(resolution['resolved']),
            'conflicts_unresolved': len(resolution['unresolved']),
            'conflict_details': conflicts
        }
    
    def get_conflict_summary(self) -> Dict[str, Any]:
        """获取冲突摘要"""
        severity_counts = {'high': 0, 'medium': 0, 'low': 0}
        
        for conflict in self.conflicts:
            severity = conflict.get('severity', 'low')
            if severity in severity_counts:
                severity_counts[severity] += 1
        
        return {
            'total_conflicts': len(self.conflicts),
            'by_severity': severity_counts,
            'by_type': self._count_by_type()
        }
    
    def _count_by_type(self) -> Dict[str, int]:
        """按类型统计冲突"""
        type_counts = {}
        for conflict in self.conflicts:
            conflict_type = conflict.get('conflict_type', 'unknown')
            type_counts[conflict_type] = type_counts.get(conflict_type, 0) + 1
        return type_counts