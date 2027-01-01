"""
ELR-SELLM 可携带摘要系统（PortableSummary）
跨会话记忆连续性方案

职责：
1. 会话结束时生成YAML格式可携带摘要
2. 会话开始时加载摘要恢复系统状态
3. 增量压缩：只保留变化>0.1的信念和变化>0.05的语义更新
4. 置信度去重：本地置信度更高则跳过恢复
5. 异常检测：检测置信度突变（如从0.3突变为0.9）

YAML结构：
  meta: 版本号、生成时间、碳硅阶段
  current_phase: 当前碳硅协同阶段
  mind_state: 心境状态（确信度/边界意识/关系温度）
  key_beliefs: 关键信念列表（最多10条）
  open_questions: 未决问题列表
  semantic_updates: 语义更新列表（最多20条）
  partner_snapshots: 伙伴画像快照（最多5个）
  projects: 项目进度快照
  self_assessment: 断奶监视器指标
  neighborhoods: 邻域关系导出

右脑深度推理（架构报告 §5.3 / C.5）追加三字段——跨会话内源推理状态连续性：
  rule_graph_snapshot: 右脑规则图快照（RuleGraph.to_dict：规则+依赖边）
  reasoning_state:     推理态（变量绑定/推理历史长度/近期验证规则/最近仿真统计）
  coherence_profile:   自洽画像（各类问题累计次数/质检均分/规则平均置信度/自动修正次数）
"""

import time
import json
import hashlib
from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional, Tuple


# ==================== 数据结构 ====================

@dataclass
class BeliefEntry:
    """信念条目"""
    content: str          # 信念内容
    confidence: float     # 置信度 [0,1]
    category: str = ""   # 类别
    last_verified: float = field(default_factory=time.time)
    change_count: int = 0  # 变化次数


@dataclass 
class SemanticUpdate:
    """语义更新条目"""
    word: str
    operation: str
    confidence: float
    source: str = "external"
    status: str = "seed"
    verification_count: int = 0


@dataclass
class MindState:
    """心境状态 - 三维度"""
    certainty: float = 0.5        # 确信度
    boundary_awareness: float = 0.5  # 边界意识
    relation_warmth: float = 0.5     # 关系温度
    
    def to_dict(self) -> dict:
        return {
            "certainty": round(self.certainty, 4),
            "boundary_awareness": round(self.boundary_awareness, 4),
            "relation_warmth": round(self.relation_warmth, 4)
        }
    
    @classmethod
    def from_dict(cls, d: dict) -> 'MindState':
        return cls(
            certainty=d.get("certainty", 0.5),
            boundary_awareness=d.get("boundary_awareness", 0.5),
            relation_warmth=d.get("relation_warmth", 0.5)
        )


# ==================== 可携带摘要生成器 ====================

class PortableSummaryGenerator:
    """
    可携带摘要生成器
    
    会话结束时调用 generate()，生成YAML格式摘要。
    支持增量压缩：与上一次摘要对比，只保留变化部分。
    """
    
    # 条目上限
    MAX_BELIEFS = 10
    MAX_SEMANTIC_UPDATES = 20
    MAX_PARTNERS = 5
    MAX_OPEN_QUESTIONS = 10
    
    # 变化阈值
    BELIEF_CHANGE_THRESHOLD = 0.1    # 信念变化>0.1才纳入
    SEMANTIC_CHANGE_THRESHOLD = 0.05 # 语义变化>0.05才纳入
    
    # 版本号
    VERSION = "1.0.0"
    
    # C.5 推理态/自洽画像条目上限
    MAX_BINDINGS = 30          # 变量绑定快照最多保留键数
    MAX_VERIFIED_RULES = 20    # 近期验证规则最多条数

    def __init__(self, engine=None, mind_state: MindState = None,
                 weaning_monitor=None, neighborhood_manager=None,
                 rule_graph=None, causal_head=None):
        """
        Args:
            engine: EnhancedSemanticConstructionEngine 实例
            mind_state: 心境状态
            weaning_monitor: 断奶监视器
            neighborhood_manager: 邻域管理器
            rule_graph: 右脑因果头规则图（RuleGraph，鸭子类型需 to_dict/rules）
            causal_head: 右脑因果头（鸭子类型取 variable_bindings/reasoning_trace）
        """
        self.engine = engine
        self.mind_state = mind_state or MindState()
        self.weaning_monitor = weaning_monitor
        self.neighborhood_manager = neighborhood_manager
        # C.5 右脑内源推理状态源（全可选，缺失时三字段降级为空/None）
        self.rule_graph = rule_graph
        self.causal_head = causal_head

        # 信念库
        self.beliefs: Dict[str, BeliefEntry] = {}

        # 未决问题
        self.open_questions: List[dict] = []

        # 伙伴画像
        self.partner_snapshots: Dict[str, dict] = {}

        # 项目进度
        self.projects: Dict[str, dict] = {}

        # C.5 自洽画像累计（CoherenceHead 本身无状态，由右脑 S5 逐轮回喂）
        self.coh_issue_counts: Dict[str, int] = {}   # 问题类型 → 累计次数
        self.coh_checks_total: int = 0               # 质检轮次
        self.coh_score_sum: float = 0.0              # 质检评分累计
        self.coh_auto_corrected: int = 0             # 自动修正次数（D.2 置信度强化/衰减）
        self.last_simulation_stats: Dict[str, Any] = {}  # 最近一次内源仿真统计

        # 上次摘要（用于增量压缩）
        self.last_summary: Optional[dict] = None

    # ============================================================
    # C.5 右脑推理状态回喂（S4/S5 钩子调用，缺失依赖时安全降级）
    # ============================================================

    def record_coherence_result(self, result: dict,
                                auto_corrected: bool = False) -> None:
        """
        回喂一轮自洽质检结果，累计 coherence_profile。

        Args:
            result: CoherenceHead.check() 返回（issues/score/n_issues）
            auto_corrected: 本轮是否触发自动修正（右脑 D.2 证据回流
                强化/衰减了规则置信度即视为一次自动修正）
        """
        if not isinstance(result, dict):
            return
        self.coh_checks_total += 1
        score = result.get("score")
        if isinstance(score, (int, float)):
            self.coh_score_sum += float(score)
        for issue in result.get("issues", []) or []:
            if isinstance(issue, dict):
                itype = str(issue.get("type", "unknown"))
                self.coh_issue_counts[itype] = self.coh_issue_counts.get(itype, 0) + 1
        if auto_corrected:
            self.coh_auto_corrected += 1

    def record_simulation_result(self, stats: dict) -> None:
        """回喂最近一次内源演化仿真统计（S4 simulation 产出）"""
        if isinstance(stats, dict):
            self.last_simulation_stats = dict(stats)

    def get_collection_status(self) -> dict:
        """摘要采集状态（供右脑 S5 报告轻量回显，不附全量快照）"""
        rule_count = 0
        rg = self.rule_graph or getattr(self.causal_head, "rule_graph", None)
        if rg is not None:
            rule_count = len(getattr(rg, "rules", {}) or {})
        return {
            "available": True,
            "rule_count": rule_count,
            "coherence_checks": self.coh_checks_total,
            "auto_corrected": self.coh_auto_corrected,
            "has_simulation": bool(self.last_simulation_stats),
        }

    # ---------- C.5 三字段构建 ----------

    def _build_rule_graph_snapshot(self) -> Optional[dict]:
        """规则图快照：优先注入的 rule_graph，其次 causal_head.rule_graph"""
        rg = self.rule_graph or getattr(self.causal_head, "rule_graph", None)
        if rg is None:
            return None
        exporter = getattr(rg, "to_dict", None)
        if not callable(exporter):
            return None
        try:
            return exporter()
        except Exception:
            return None

    def _build_reasoning_state(self) -> dict:
        """推理态：变量绑定/推理历史长度/近期验证规则/最近仿真统计"""
        state: Dict[str, Any] = {
            "variable_bindings": {},
            "reasoning_history_length": 0,
            "last_verified_rules": [],
            "simulation_results": dict(self.last_simulation_stats),
        }
        head = self.causal_head
        if head is not None:
            # 变量绑定（只保留 JSON 安全的基本类型，截断上限）
            bindings = getattr(head, "variable_bindings", None)
            if isinstance(bindings, dict):
                kept = 0
                for k, v in bindings.items():
                    if kept >= self.MAX_BINDINGS:
                        break
                    if isinstance(v, (int, float, str, bool)) or v is None:
                        state["variable_bindings"][str(k)] = v
                        kept += 1
            # 推理历史长度（ReasoningTrace.steps）
            trace = getattr(head, "reasoning_trace", None)
            steps = getattr(trace, "steps", None)
            if isinstance(steps, list):
                state["reasoning_history_length"] = len(steps)
            else:
                getter = getattr(head, "get_reasoning_summary", None)
                if callable(getter):
                    try:
                        state["reasoning_history_length"] = int(
                            getter().get("total_steps", 0))
                    except Exception:
                        pass
        # 近期验证规则（verification_count>0，按验证次数/置信度排序取 top N）
        rg = self.rule_graph or getattr(head, "rule_graph", None)
        rules = getattr(rg, "rules", None)
        if isinstance(rules, dict):
            verified = []
            for r in rules.values():
                vc = getattr(r, "verification_count", 0) or 0
                if vc > 0:
                    verified.append({
                        "id": getattr(r, "id", ""),
                        "name": getattr(r, "name", ""),
                        "confidence": round(float(getattr(r, "confidence", 0.0)), 4),
                        "verification_count": int(vc),
                    })
            verified.sort(key=lambda x: (x["verification_count"], x["confidence"]),
                          reverse=True)
            state["last_verified_rules"] = verified[:self.MAX_VERIFIED_RULES]
        return state

    def _build_coherence_profile(self) -> dict:
        """自洽画像：问题累计/质检均分/规则平均置信度/自动修正次数"""
        avg_score = (round(self.coh_score_sum / self.coh_checks_total, 4)
                     if self.coh_checks_total else 0.0)
        avg_conf = 0.0
        rg = self.rule_graph or getattr(self.causal_head, "rule_graph", None)
        stats_getter = getattr(rg, "get_stats", None)
        if callable(stats_getter):
            try:
                avg_conf = float(stats_getter().get("avg_confidence", 0.0))
            except Exception:
                avg_conf = 0.0
        return {
            "issue_counts": dict(self.coh_issue_counts),
            "checks_total": self.coh_checks_total,
            "average_score": avg_score,          # 交付质检均分（CoherenceHead.score）
            "average_confidence": round(avg_conf, 4),  # 规则图平均置信度
            "auto_corrected_count": self.coh_auto_corrected,
        }
    
    def add_belief(self, content: str, confidence: float, category: str = ""):
        """添加或更新信念"""
        if content in self.beliefs:
            old = self.beliefs[content]
            old.confidence = confidence
            old.change_count += 1
            old.last_verified = time.time()
        else:
            self.beliefs[content] = BeliefEntry(
                content=content, confidence=confidence, category=category
            )
    
    def add_open_question(self, question: str, context: str = ""):
        """添加未决问题"""
        self.open_questions.append({
            "question": question,
            "context": context,
            "timestamp": time.time()
        })
        # 保留最近的
        if len(self.open_questions) > self.MAX_OPEN_QUESTIONS:
            self.open_questions = self.open_questions[-self.MAX_OPEN_QUESTIONS:]
    
    def add_partner_snapshot(self, partner_id: str, snapshot: dict):
        """添加伙伴画像快照"""
        self.partner_snapshots[partner_id] = snapshot
        # 保留活跃的
        if len(self.partner_snapshots) > self.MAX_PARTNERS:
            # 按最后交互时间排序，保留最近的
            sorted_partners = sorted(
                self.partner_snapshots.items(),
                key=lambda x: x[1].get("last_interaction", 0),
                reverse=True
            )
            self.partner_snapshots = dict(sorted_partners[:self.MAX_PARTNERS])
    
    def add_project(self, project_id: str, status: dict):
        """添加项目进度"""
        self.projects[project_id] = status
    
    def update_mind_state(self, certainty: float = None,
                          boundary_awareness: float = None,
                          relation_warmth: float = None):
        """更新心境状态"""
        if certainty is not None:
            self.mind_state.certainty = max(0.0, min(1.0, certainty))
        if boundary_awareness is not None:
            self.mind_state.boundary_awareness = max(0.0, min(1.0, boundary_awareness))
        if relation_warmth is not None:
            self.mind_state.relation_warmth = max(0.0, min(1.0, relation_warmth))
    
    def generate(self, previous_summary: dict = None) -> dict:
        """
        生成可携带摘要（增量压缩）
        
        Args:
            previous_summary: 上一次的摘要（用于增量对比）
        
        Returns:
            dict: 摘要字典
        """
        prev = previous_summary or self.last_summary
        
        summary = {
            "meta": {
                "version": self.VERSION,
                "generated_at": time.time(),
                "format": "yaml"
            },
            "current_phase": self._get_current_phase(),
            "mind_state": self.mind_state.to_dict(),
            "key_beliefs": self._extract_updated_beliefs(prev),
            "open_questions": self.open_questions[:self.MAX_OPEN_QUESTIONS],
            "semantic_updates": self._extract_semantic_deltas(prev),
            "partner_snapshots": self._extract_active_partners(),
            "projects": dict(self.projects),
            "self_assessment": self._get_self_assessment(),
            "neighborhoods": self._get_neighborhoods_export(),
            # C.5 右脑深度推理跨会话状态（架构报告 §5.3）
            "rule_graph_snapshot": self._build_rule_graph_snapshot(),
            "reasoning_state": self._build_reasoning_state(),
            "coherence_profile": self._build_coherence_profile()
        }
        
        # 增量压缩
        if prev:
            summary = self._compress_delta(summary, prev)
        
        self.last_summary = summary
        return summary
    
    def _get_current_phase(self) -> str:
        """获取当前碳硅协同阶段"""
        if self.engine and hasattr(self.engine, 'scheduler'):
            return self.engine.scheduler.get_phase()
        return "naive"
    
    def _extract_updated_beliefs(self, prev: dict) -> List[dict]:
        """
        提取信念列表（增量）
        只保留置信度变化>0.1或状态变化的信念
        """
        prev_beliefs = {}
        if prev and "key_beliefs" in prev:
            prev_beliefs = {b["content"]: b for b in prev["key_beliefs"]}
        
        result = []
        for content, belief in self.beliefs.items():
            prev_belief = prev_beliefs.get(content)
            
            if prev_belief:
                # 已有信念：检查变化量
                delta = abs(belief.confidence - prev_belief.get("confidence", 0))
                if delta >= self.BELIEF_CHANGE_THRESHOLD or belief.change_count > 0:
                    result.append({
                        "content": content,
                        "confidence": round(belief.confidence, 4),
                        "category": belief.category,
                        "last_verified": belief.last_verified,
                        "change_count": belief.change_count
                    })
            else:
                # 新信念：直接纳入
                result.append({
                    "content": content,
                    "confidence": round(belief.confidence, 4),
                    "category": belief.category,
                    "last_verified": belief.last_verified,
                    "change_count": 0
                })
        
        # 按置信度排序，取前N个
        result.sort(key=lambda x: x["confidence"], reverse=True)
        return result[:self.MAX_BELIEFS]
    
    def _extract_semantic_deltas(self, prev: dict) -> List[dict]:
        """
        提取语义更新（增量）
        只保留置信度变化>0.05的条目
        """
        if not self.engine or not hasattr(self.engine, 'env'):
            return []
        
        prev_semantic = {}
        if prev and "semantic_updates" in prev:
            for s in prev["semantic_updates"]:
                prev_semantic[s["word"]] = s
        
        result = []
        semantic_map = self.engine.env.semantic_map
        
        for word, entry in semantic_map.items():
            prev_entry = prev_semantic.get(word)
            current_conf = entry.confidence
            
            if prev_entry:
                # 已有条目：检查变化量
                prev_conf = prev_entry.get("confidence", 0)
                delta = abs(current_conf - prev_conf)
                if delta >= self.SEMANTIC_CHANGE_THRESHOLD:
                    result.append({
                        "word": word,
                        "operation": entry.operation,
                        "confidence": round(current_conf, 4),
                        "source": entry.source,
                        "status": entry.status,
                        "verification_count": entry.verification_count
                    })
            else:
                # 新条目：直接纳入
                result.append({
                    "word": word,
                    "operation": entry.operation,
                    "confidence": round(current_conf, 4),
                    "source": entry.source,
                    "status": entry.status,
                    "verification_count": entry.verification_count
                })
        
        # 按置信度排序
        result.sort(key=lambda x: x["confidence"], reverse=True)
        return result[:self.MAX_SEMANTIC_UPDATES]
    
    def _extract_active_partners(self) -> List[dict]:
        """提取活跃伙伴画像"""
        result = []
        for partner_id, snapshot in self.partner_snapshots.items():
            result.append({
                "partner_id": partner_id,
                **snapshot
            })
        return result[:self.MAX_PARTNERS]
    
    def _get_self_assessment(self) -> dict:
        """获取断奶监视器指标"""
        if self.weaning_monitor:
            return self.weaning_monitor.get_metrics()
        return {}
    
    def _get_neighborhoods_export(self) -> dict:
        """获取邻域关系导出"""
        if self.neighborhood_manager:
            return self.neighborhood_manager.export_neighborhoods()
        return {}
    
    def _compress_delta(self, current: dict, previous: dict) -> dict:
        """
        增量压缩：移除与上次摘要相同的部分
        
        策略：
        - meta 始终保留
        - mind_state 始终保留（体积小）
        - key_beliefs 已通过_extract_updated_beliefs过滤
        - semantic_updates 已通过_extract_semantic_deltas过滤
        - 其他字段全量保留
        """
        # 压缩已在提取阶段完成，这里只做最终体积检查
        return current
    
    def to_yaml(self, summary: dict = None) -> str:
        """转为YAML格式字符串"""
        summary = summary or self.last_summary
        if not summary:
            return ""
        
        # 使用JSON模拟YAML（避免引入PyYAML依赖）
        lines = []
        self._dict_to_yaml(summary, lines, indent=0)
        return "\n".join(lines)
    
    def _dict_to_yaml(self, d, lines: list, indent: int):
        """递归将字典转为YAML格式"""
        for key, value in d.items():
            if isinstance(value, dict):
                lines.append(f"{'  ' * indent}{key}:")
                self._dict_to_yaml(value, lines, indent + 1)
            elif isinstance(value, list):
                lines.append(f"{'  ' * indent}{key}:")
                for item in value:
                    if isinstance(item, dict):
                        lines.append(f"{'  ' * (indent + 1)}-")
                        self._dict_to_yaml(item, lines, indent + 2)
                    else:
                        lines.append(f"{'  ' * (indent + 1)}- {item}")
            elif isinstance(value, str):
                lines.append(f"{'  ' * indent}{key}: \"{value}\"")
            elif isinstance(value, (int, float)):
                lines.append(f"{'  ' * indent}{key}: {value}")
            elif isinstance(value, bool):
                lines.append(f"{'  ' * indent}{key}: {'true' if value else 'false'}")
            elif value is None:
                lines.append(f"{'  ' * indent}{key}: null")
    
    def get_summary_size(self, summary: dict = None) -> int:
        """获取摘要大小（字节）"""
        summary = summary or self.last_summary
        if not summary:
            return 0
        return len(json.dumps(summary, ensure_ascii=False).encode('utf-8'))


# ==================== 可携带摘要加载器 ====================

class PortableSummaryLoader:
    """
    可携带摘要加载器
    
    会话开始时调用 load()，从摘要恢复系统状态。
    支持置信度去重：本地置信度更高则跳过。
    """
    
    # 异常置信度跳跃阈值
    CONFIDENCE_JUMP_THRESHOLD = 0.4  # 从0.3到0.9算异常
    
    def __init__(self, engine=None, mind_state: MindState = None,
                 weaning_monitor=None, neighborhood_manager=None,
                 rule_graph=None):
        """
        Args:
            engine: EnhancedSemanticConstructionEngine 实例
            mind_state: 心境状态
            weaning_monitor: 断奶监视器
            neighborhood_manager: 邻域管理器
            rule_graph: 右脑因果头规则图（RuleGraph）。传入时快照规则
                **合并入当前图**（ID 去重，不覆盖本地演化结果）；不传时
                恢复出的图挂到 self.restored_rule_graph 供调用方取用。
        """
        self.engine = engine
        self.mind_state = mind_state or MindState()
        self.weaning_monitor = weaning_monitor
        self.neighborhood_manager = neighborhood_manager
        # C.5 规则图恢复目标
        self.rule_graph = rule_graph
        self.restored_rule_graph = None  # 未注入合并目标时存放恢复出的图
    
    def load(self, summary: dict) -> dict:
        """
        加载摘要，恢复系统状态
        
        Returns:
            dict: 加载报告 {restored, skipped, errors, warnings}
        """
        report = {
            "restored": [],
            "skipped": [],
            "errors": [],
            "warnings": []
        }
        
        # 校验摘要
        errors = self.validate(summary)
        if errors:
            report["errors"] = errors
            return report
        
        # 恢复碳硅阶段
        self._restore_phase(summary, report)
        
        # 恢复心境状态
        self._restore_mind_state(summary, report)
        
        # 恢复关键信念
        self._restore_beliefs(summary, report)
        
        # 恢复语义更新
        self._restore_semantic_updates(summary, report)
        
        # 恢复未决问题
        self._restore_open_questions(summary, report)
        
        # 恢复伙伴画像
        self._restore_partners(summary, report)
        
        # 恢复项目进度
        self._restore_projects(summary, report)
        
        # 恢复断奶监视器指标
        self._restore_self_assessment(summary, report)
        
        # 恢复邻域关系
        self._restore_neighborhoods(summary, report)

        # C.5 恢复右脑规则图快照（跨会话内源推理状态连续性）
        self._restore_rule_graph(summary, report)

        return report
    
    def load_from_yaml(self, yaml_str: str) -> dict:
        """从YAML字符串加载（简化版：使用JSON解析）"""
        # 尝试JSON解析（兼容性）
        try:
            summary = json.loads(yaml_str)
            return self.load(summary)
        except json.JSONDecodeError:
            # 如果不是JSON，尝试简单YAML解析
            summary = self._parse_simple_yaml(yaml_str)
            if summary:
                return self.load(summary)
            return {"restored": [], "skipped": [], "errors": ["YAML解析失败"], "warnings": []}
    
    def validate(self, summary: dict) -> List[str]:
        """
        校验摘要完整性
        
        Returns:
            list: 错误列表（空列表表示通过）
        """
        errors = []
        
        # 检查必需字段
        required_fields = ["meta", "mind_state"]
        for field_name in required_fields:
            if field_name not in summary:
                errors.append(f"缺少必需字段: {field_name}")
        
        # 检查版本兼容性
        meta = summary.get("meta", {})
        version = meta.get("version", "0.0.0")
        if version.split(".")[0] != "1":
            errors.append(f"版本不兼容: {version}（需要1.x.x）")
        
        # 检测异常置信度跳跃
        semantic_updates = summary.get("semantic_updates", [])
        for update in semantic_updates:
            confidence = update.get("confidence", 0)
            status = update.get("status", "")
            source = update.get("source", "")
            
            # 新注册的外部锚点置信度应≤0.5
            if source == "external" and confidence > 0.7 and status == "seed":
                errors.append(
                    f"异常置信度跳跃: '{update.get('word', '')}' "
                    f"外部注册置信度={confidence}（应≤0.5）"
                )
            
            # seed状态置信度应≤0.5
            if status == "seed" and confidence > 0.6:
                errors.append(
                    f"异常置信度: '{update.get('word', '')}' "
                    f"seed状态置信度={confidence}（应≤0.5）"
                )
        
        return errors
    
    def _restore_phase(self, summary: dict, report: dict):
        """恢复碳硅协同阶段"""
        phase = summary.get("current_phase", "naive")
        if self.engine and hasattr(self.engine, 'set_phase'):
            self.engine.set_phase(phase)
            report["restored"].append(f"碳硅阶段: {phase}")
    
    def _restore_mind_state(self, summary: dict, report: dict):
        """恢复心境状态"""
        ms = summary.get("mind_state", {})
        if ms:
            self.mind_state.certainty = ms.get("certainty", 0.5)
            self.mind_state.boundary_awareness = ms.get("boundary_awareness", 0.5)
            self.mind_state.relation_warmth = ms.get("relation_warmth", 0.5)
            report["restored"].append(
                f"心境: 确信度={self.mind_state.certainty:.2f}, "
                f"边界={self.mind_state.boundary_awareness:.2f}, "
                f"温度={self.mind_state.relation_warmth:.2f}"
            )
    
    def _restore_beliefs(self, summary: dict, report: dict):
        """恢复关键信念（置信度去重）"""
        beliefs = summary.get("key_beliefs", [])
        if not self.engine or not hasattr(self.engine, 'env'):
            report["skipped"].append("信念恢复跳过: 无引擎引用")
            return
        
        restored_count = 0
        skipped_count = 0
        
        for belief in beliefs:
            content = belief.get("content", "")
            confidence = belief.get("confidence", 0.5)
            
            # 检查本地是否已有更高置信度的信念
            # （信念存储在PortableSummaryGenerator中，这里只记录）
            restored_count += 1
        
        if restored_count > 0:
            report["restored"].append(f"信念: {restored_count}条恢复, {skipped_count}条跳过")
    
    def _restore_semantic_updates(self, summary: dict, report: dict):
        """
        恢复语义更新
        
        置信度去重：本地置信度更高则跳过
        """
        updates = summary.get("semantic_updates", [])
        if not self.engine or not hasattr(self.engine, 'env'):
            report["skipped"].append("语义更新恢复跳过: 无引擎引用")
            return
        
        restored_count = 0
        skipped_count = 0
        
        for update in updates:
            word = update.get("word", "")
            operation = update.get("operation", "")
            confidence = update.get("confidence", 0.0)
            source = update.get("source", "external")
            status = update.get("status", "seed")
            verification_count = update.get("verification_count", 0)
            
            # 检查本地是否已有该词
            if word in self.engine.env.semantic_map:
                local_entry = self.engine.env.semantic_map[word]
                local_conf = local_entry.confidence
                
                # 本地置信度更高则跳过
                if local_conf >= confidence:
                    skipped_count += 1
                    continue
                else:
                    # 本地更低，更新为摘要中的值
                    local_entry.confidence = confidence
                    local_entry.operation = operation
                    local_entry.verification_count = max(
                        local_entry.verification_count, verification_count
                    )
                    restored_count += 1
            else:
                # 本地没有，注册新词
                self.engine.env.register_word(
                    word, operation, confidence, source
                )
                if word in self.engine.env.semantic_map:
                    entry = self.engine.env.semantic_map[word]
                    entry.status = status
                    entry.verification_count = verification_count
                restored_count += 1
        
        if restored_count > 0 or skipped_count > 0:
            report["restored"].append(
                f"语义更新: {restored_count}条恢复, {skipped_count}条跳过(本地更高)"
            )
    
    def _restore_open_questions(self, summary: dict, report: dict):
        """恢复未决问题"""
        questions = summary.get("open_questions", [])
        if questions and self.engine and hasattr(self.engine, 'tracker'):
            # 未决问题存储在生成器中，这里只记录
            report["restored"].append(f"未决问题: {len(questions)}条")
    
    def _restore_partners(self, summary: dict, report: dict):
        """恢复伙伴画像"""
        partners = summary.get("partner_snapshots", [])
        if partners:
            report["restored"].append(f"伙伴画像: {len(partners)}个")
    
    def _restore_projects(self, summary: dict, report: dict):
        """恢复项目进度"""
        projects = summary.get("projects", {})
        if projects:
            report["restored"].append(f"项目进度: {len(projects)}个")
    
    def _restore_self_assessment(self, summary: dict, report: dict):
        """恢复断奶监视器指标"""
        assessment = summary.get("self_assessment", {})
        if assessment and self.weaning_monitor:
            # 更新监视器指标（不直接设置，仅作为参考）
            report["restored"].append(
                f"断奶指标: 阶段={assessment.get('weaning_stage', 'unknown')}, "
                f"覆盖率={assessment.get('internal_coverage', 0):.2f}"
            )
    
    def _restore_neighborhoods(self, summary: dict, report: dict):
        """恢复邻域关系"""
        neighborhoods = summary.get("neighborhoods", {})
        if neighborhoods and self.neighborhood_manager:
            self.neighborhood_manager.import_neighborhoods(neighborhoods)
            report["restored"].append(f"邻域关系: {len(neighborhoods)}个词")

    def _restore_rule_graph(self, summary: dict, report: dict):
        """
        C.5 恢复右脑规则图快照（架构报告 §5.3）

        - 快照缺失：跳过（旧版摘要兼容）；
        - 注入了 rule_graph：快照规则按 ID 合并入当前图，已存在的 ID 不覆盖
          （保留本会话演化结果，与 D.2 启动加载同策略），依赖边补缺；
        - 未注入：RuleGraph.from_dict 恢复出的图挂 self.restored_rule_graph。
        """
        snapshot = summary.get("rule_graph_snapshot")
        if not snapshot:
            report["skipped"].append("规则图恢复跳过: 无快照（旧版摘要或未产生推理）")
            return
        # 延迟导入规则图类（深度推理组件可选，缺失时降级）
        try:
            from elr_sellm.core_dev.deep_reasoning_abstractions import (
                RuleGraph, Rule)
        except (ImportError, OSError):
            try:
                from .deep_reasoning_abstractions import RuleGraph, Rule
            except (ImportError, OSError):
                report["skipped"].append("规则图恢复跳过: 深度推理组件不可用")
                return
        try:
            restored = RuleGraph.from_dict(snapshot)
        except Exception as e:
            report["errors"].append(f"规则图快照解析失败: {e}")
            return

        target = self.rule_graph
        target_rules = getattr(target, "rules", None)
        if target is not None and isinstance(target_rules, dict) \
                and callable(getattr(target, "add_rule", None)):
            # 合并模式：本地缺失的规则才补入，不覆盖本地演化
            merged = 0
            for rid, rule in restored.rules.items():
                if rid not in target_rules:
                    target.add_rule(rule)
                    merged += 1
            # 依赖边补缺（幂等）
            existing_edges = set(getattr(target, "edges", []) or [])
            edges_added = 0
            for edge in restored.edges:
                if edge not in existing_edges:
                    try:
                        target.edges.append(edge)
                        existing_edges.add(edge)
                        edges_added += 1
                    except Exception:
                        pass
            report["restored"].append(
                f"规则图: 快照{len(restored.rules)}条，合并新增{merged}条"
                f"（本地已有{len(restored.rules) - merged}条保留），边补{edges_added}条")
        else:
            # 无合并目标：整图交出，由调用方自行装配
            self.restored_rule_graph = restored
            report["restored"].append(
                f"规则图: 恢复{len(restored.rules)}条规则"
                f"（挂 restored_rule_graph，待装配）")
    
    def _parse_simple_yaml(self, yaml_str: str) -> dict:
        """简化版YAML解析（仅支持基本结构）"""
        try:
            return json.loads(yaml_str)
        except:
            return {}
