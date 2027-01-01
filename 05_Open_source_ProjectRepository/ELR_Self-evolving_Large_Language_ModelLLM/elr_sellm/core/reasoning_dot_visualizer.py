"""
ELR-SELLM 推理链 DOT 可视化器（开发版 core_dev）
=================================================

Phase C++.4：把 ReasoningTrace 序列化为 Graphviz DOT 文本，
- 节点：每个 ReasoningStep 一个 box，标注 step_id / rule_id / method / confidence / inputs / outputs
- 边：parent_steps → step_id（DAG 父子链）
- 颜色：按 method 区分（forward=青绿 / backward=橙 / abductive=紫 / counterfactual=粉 / consensus=绿）

纯标准库实现，不依赖 graphviz Python 包；输出可被：
  - dot 命令（Graphviz）渲染为 PNG/SVG
  - VSCode Graphviz Preview 插件实时预览
  - 在线工具 http://magjac.com/graphviz-visual-editor/

接入契约（支撑组件模式）：
    ReasoningDotVisualizer()                       # 无参构造
    .render(trace, title=None) -> str             # 接受 ReasoningTrace 实例 / dict / list[step]
    .render_dict(trace_dict, title=None) -> str    # 显式 dict 入口
    .render_to_file(trace, path, title=None)       # 写 .dot 文件
"""
from typing import Any, Dict, List, Optional


# ReasoningMethod → 颜色映射（Dark2 调色板，白字配深底）
_METHOD_COLORS = {
    "forward": "#1b9e77",          # 青绿
    "backward": "#d95f02",         # 橙
    "abductive": "#7570b3",        # 紫
    "abductive_reasoning": "#7570b3",
    "counterfactual": "#e7298a",   # 粉
    "counterfactual_reasoning": "#e7298a",
    "consensus": "#66a61e",       # 绿
    "default": "#999999",          # 灰
}


def _escape_dot(text: Any) -> str:
    """转义 DOT 字符串中的特殊字符（" \\ \\n）。"""
    if text is None:
        return ""
    s = str(text)
    s = s.replace("\\", "\\\\")
    s = s.replace('"', '\\"')
    s = s.replace("\n", "\\n")
    return s


def _format_kv(kv: Dict[str, Any], limit: int = 60) -> str:
    """格式化键值对为紧凑字符串，超长截断。"""
    if not kv:
        return ""
    parts = []
    for k, v in kv.items():
        s = f"{k}={v}"
        if len(s) > limit:
            s = s[:limit - 3] + "..."
        parts.append(s)
    return ", ".join(parts)


class ReasoningDotVisualizer:
    """推理链 DOT 可视化器（Phase C++.4）"""

    def __init__(self):
        # 兼容未来扩展：可覆盖颜色映射
        self.method_colors = dict(_METHOD_COLORS)

    # ============================================================
    # 公开 API
    # ============================================================

    def render(self, trace: Any, title: Optional[str] = None) -> str:
        """
        渲染 ReasoningTrace 为 DOT 文本（鸭子类型）。

        Args:
            trace: ReasoningTrace 实例 / trace.to_dict() 输出的 dict
                   / steps 列表
            title: 可选图标题

        Returns:
            DOT 文本字符串
        """
        # 1) dict 入口（to_dict 输出）
        if isinstance(trace, dict):
            return self.render_dict(trace, title=title)
        # 2) ReasoningTrace 实例（有 .steps 属性）
        steps_attr = getattr(trace, "steps", None)
        if steps_attr is not None:
            if not steps_attr:
                return self._empty_dot(title)
            step_dicts = [self._step_to_dict(s) for s in steps_attr]
            return self._build_dot(step_dicts, title=title)
        # 3) list[step] 入口
        if isinstance(trace, list):
            if not trace:
                return self._empty_dot(title)
            step_dicts = [self._step_to_dict(s) for s in trace]
            return self._build_dot(step_dicts, title=title)
        # 4) 无法识别
        return self._empty_dot(title)

    def render_dict(self, trace_dict: Dict[str, Any], title: Optional[str] = None) -> str:
        """从 dict（ReasoningTrace.to_dict 输出）渲染 DOT。"""
        if not isinstance(trace_dict, dict):
            return self._empty_dot(title)
        steps_raw = trace_dict.get("steps", [])
        if not steps_raw:
            return self._empty_dot(title)
        step_dicts = [
            s if isinstance(s, dict) else self._step_to_dict(s)
            for s in steps_raw
        ]
        return self._build_dot(step_dicts, title=title)

    def render_to_file(self, trace: Any, path: str,
                       title: Optional[str] = None) -> str:
        """渲染并写入 .dot 文件，返回路径。"""
        dot = self.render(trace, title=title)
        with open(path, "w", encoding="utf-8") as f:
            f.write(dot)
        return path

    # ============================================================
    # 内部工具
    # ============================================================

    def _step_to_dict(self, step: Any) -> Dict[str, Any]:
        """鸭子类型：把 step 转为 dict（兼容 dataclass / dict / 对象）。"""
        if isinstance(step, dict):
            return step
        if hasattr(step, "to_dict"):
            return step.to_dict()
        return {
            "step_id": getattr(step, "step_id", ""),
            "rule_id": getattr(step, "rule_id", "") or getattr(step, "rule_used", ""),
            "inputs": getattr(step, "inputs", {}) or {},
            "outputs": getattr(step, "outputs", {}) or {},
            "method": (getattr(step, "method", "") or
                       getattr(step, "reasoning_type", "forward")),
            "chain": getattr(step, "chain", []) or [],
            "parent_steps": getattr(step, "parent_steps", []) or [],
            "confidence": float(getattr(step, "confidence", 0.5) or 0.5),
            "timestamp": float(getattr(step, "timestamp", 0) or 0),
        }

    def _empty_dot(self, title: Optional[str]) -> str:
        """空轨迹的 DOT 占位。"""
        name = _escape_dot(title) if title else "ReasoningTrace"
        return (
            f'digraph "{name}" {{\n'
            f'  label="{name} (empty)";\n'
            f'  labelloc="t";\n'
            f'  // empty trace\n'
            f'}}\n'
        )

    def _build_dot(self, steps: List[Dict[str, Any]],
                  title: Optional[str]) -> str:
        """构建 DOT 文本。"""
        graph_name = _escape_dot(title) if title else "ReasoningTrace"
        lines: List[str] = []
        lines.append(f'digraph "{graph_name}" {{')
        lines.append(f'  label="{graph_name}";')
        lines.append('  labelloc="t";')
        lines.append('  fontsize=14;')
        lines.append('  node [shape=box, style="filled,rounded", '
                     'fontname="Microsoft YaHei"];')
        lines.append('  edge [fontname="Microsoft YaHei", fontsize=10];')
        lines.append('')

        # 节点
        lines.append('  // ===== 节点 =====')
        for s in steps:
            sid = _escape_dot(s.get("step_id", ""))
            rule_id = _escape_dot(
                s.get("rule_id", "") or s.get("rule_used", "")
            )
            method = (s.get("method", "") or
                      s.get("reasoning_type", "forward")).lower()
            try:
                conf = float(s.get("confidence", 0.5) or 0.5)
            except (TypeError, ValueError):
                conf = 0.5
            inputs = _format_kv(s.get("inputs", {}))
            outputs = _format_kv(s.get("outputs", {}))
            color = self.method_colors.get(
                method, self.method_colors["default"]
            )

            label_parts = [
                sid,
                f"rule: {rule_id}" if rule_id else "rule: -",
                f"method: {method}",
                f"conf: {conf:.3f}",
            ]
            if inputs:
                label_parts.append(f"in: {_escape_dot(inputs)}")
            if outputs:
                label_parts.append(f"out: {_escape_dot(outputs)}")
            label = "\\n".join(label_parts)

            lines.append(
                f'  "{sid}" [label="{label}", '
                f'fillcolor="{color}", fontcolor="white"];'
            )

        # 边（DAG：parent → step）
        lines.append('')
        lines.append('  // ===== 边（父→子） =====')
        edge_count = 0
        for s in steps:
            sid = _escape_dot(s.get("step_id", ""))
            parents = s.get("parent_steps", []) or []
            for p in parents:
                pid = _escape_dot(p)
                lines.append(f'  "{pid}" -> "{sid}";')
                edge_count += 1

        # 图例（method 颜色说明）
        lines.append('')
        lines.append('  // ===== 图例 =====')
        used_methods = set()
        for s in steps:
            m = (s.get("method", "") or
                 s.get("reasoning_type", "forward")).lower()
            used_methods.add(m)
        for m in sorted(used_methods):
            color = self.method_colors.get(m, self.method_colors["default"])
            lines.append(
                f'  "legend:{m}" [label="{m}", shape=ellipse, '
                f'style=filled, fillcolor="{color}", fontcolor="white"];'
            )

        # 末尾统计注释（可被测试断言）—— 放在 } 之前，保证 DOT 以 } 结尾
        lines.append(
            f'  // stats: nodes={len(steps)} edges={edge_count} '
            f'methods={sorted(used_methods)}'
        )
        lines.append('}')
        return '\n'.join(lines) + '\n'
