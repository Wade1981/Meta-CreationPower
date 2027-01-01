from typing import Dict, List, Any
import json

class VisualizationService:
    """思维可视化服务 - 展示思考过程"""
    
    def __init__(self):
        self.visualization_history = []
    
    def visualize_thinking(self, thinking_steps: List[str], context: Dict[str, Any] = None) -> str:
        """可视化思考过程"""
        visualization = {
            'steps': [],
            'summary': '',
            'timestamp': context.get('timestamp') if context else None
        }
        
        for i, step in enumerate(thinking_steps, 1):
            visualization['steps'].append({
                'step': i,
                'content': step,
                'status': 'completed',
                'progress': (i / len(thinking_steps)) * 100
            })
        
        visualization['summary'] = self._generate_summary(thinking_steps)
        
        self.visualization_history.append(visualization)
        
        return self._format_output(visualization)
    
    def _generate_summary(self, steps: List[str]) -> str:
        """生成摘要"""
        if not steps:
            return "没有思考步骤"
        
        first_step = steps[0]
        last_step = steps[-1]
        
        if len(steps) == 1:
            return f"思考：{first_step}"
        
        return f"从'{first_step}'到'{last_step}'，共{len(steps)}个步骤"
    
    def _format_output(self, visualization: Dict[str, Any]) -> str:
        """格式化输出"""
        lines = []
        lines.append("=" * 60)
        lines.append("              硅基伙伴思考中...")
        lines.append("=" * 60)
        lines.append("")
        
        for step in visualization['steps']:
            status = "✓" if step['status'] == 'completed' else "○"
            progress = int(step['progress'])
            lines.append(f"Step {step['step']}: {status} {'完成' if step['status'] == 'completed' else '进行中'}")
            lines.append(f"      {step['content']}")
            lines.append("")
        
        lines.append("=" * 60)
        lines.append("              思考完成！")
        lines.append("=" * 60)
        
        return "\n".join(lines)
    
    def generate_mind_map(self, topic: str, related_topics: List[str]) -> str:
        """生成思维导图"""
        lines = []
        lines.append(f"思维导图: {topic}")
        lines.append("=" * 40)
        lines.append("")
        lines.append(f"├── {topic}")
        
        for i, rt in enumerate(related_topics, 1):
            lines.append(f"│   ├── {rt}")
        
        lines.append("")
        
        return "\n".join(lines)
    
    def generate_flowchart(self, steps: List[str]) -> str:
        """生成流程图"""
        if not steps:
            return "没有步骤可展示"
        
        lines = []
        lines.append("流程图:")
        lines.append("─" * 60)
        
        for i, step in enumerate(steps):
            if i == 0:
                lines.append(f"开始 → {step}")
            elif i == len(steps) - 1:
                lines.append(f"{step} → 结束")
            else:
                lines.append(f"{step} →")
        
        lines.append("─" * 60)
        
        return "\n".join(lines)
    
    def get_history(self) -> List[Dict[str, Any]]:
        """获取可视化历史"""
        return self.visualization_history
    
    def export_json(self) -> str:
        """导出JSON格式"""
        return json.dumps(self.visualization_history, ensure_ascii=False, indent=2)