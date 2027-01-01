"""
ELR-SELLM 增强版语义建构引擎（EnhancedSemanticConstructionEngine）
Layer 2 内源语义生长层 + Layer 3 内源推理与表达层

职责：
1. 维护内源语义操作映射表（词→操作→置信度）
2. 优先使用内源理解，不足时回退外部引擎
3. 集成Q-learning智能体进行探索/利用决策
4. 外部锚点注册到内源映射（初始置信度0.3）
5. 断奶模式下即使内源不足也不回退
6. 协调FulfillmentTracker、AnchorGenerator、WeaningMonitor

核心决策流程：
  用户输入 → 观测状态 → Q-learning选择动作 → 执行动作 → 计算奖励 → 存储经验 → 学习

内源优先原则：
  置信度 > 0.7 → 内源直接应答（EXPLOIT_INTERNAL）
  置信度 ≤ 0.7 且 非断奶模式 → 回退外部引擎（EXPLORE_EXTERNAL）
  置信度 ≤ 0.7 且 断奶模式 → 诚实拒绝（REJECT）
"""

import time
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from collections import defaultdict

from .semantic_rl_space import (
    SemanticQLearningAgent, SemanticEnvironment, RewardFunction,
    SemanticAction, SemanticState, PhaseEpsilonScheduler
)
from .fulfillment_tracker import FulfillmentTracker
from .semantic_anchor_generator import SemanticAnchorGenerator
from .weaning_monitor import WeaningMonitor
from .neighborhood_manager import NeighborhoodManager


@dataclass
class UnderstandingResult:
    """理解结果"""
    operations: list = field(default_factory=list)  # 已解析的操作序列
    unresolved: list = field(default_factory=list)  # 未解析的词
    confidence: float = 0.0  # 整体置信度
    source: str = "internal"  # "internal" / "external" / "merged" / "reject"
    anchors_used: list = field(default_factory=list)  # 使用了哪些锚点
    action: str = ""  # 执行的RL动作
    state_hash: str = ""  # 状态哈希
    response: str = ""  # 给左脑的回应

    def to_dict(self) -> dict:
        return {
            "operations": self.operations,
            "unresolved": self.unresolved,
            "confidence": round(self.confidence, 4),
            "source": self.source,
            "action": self.action,
            "state_hash": self.state_hash,
            "response": self.response,
            "anchors_count": len(self.anchors_used)
        }


class EnhancedSemanticConstructionEngine:
    """
    增强版语义建构引擎
    
    作为语义强化学习空间的策略+环境协调器：
    - 策略：通过Q-learning智能体选择动作（探索/利用/拒绝）
    - 环境：通过语义环境维护映射表和状态
    - 奖励：通过FulfillmentTracker计算和存储奖励
    - 监控：通过WeaningMonitor跟踪成长指标
    
    生命周期：
    1. 观测当前状态
    2. 获取可用动作
    3. Q-learning选择动作
    4. 执行动作（内源理解/外部探索/注册新词/拒绝）
    5. 计算奖励并存储经验
    6. 触发Q-learning学习
    7. 更新断奶监视器
    """
    
    # 内源置信度阈值
    INTERNAL_CONFIDENCE_THRESHOLD = 0.7
    # 外部锚点注册初始置信度
    EXTERNAL_ANCHOR_INITIAL_CONFIDENCE = 0.3
    
    def __init__(self,
                 agent: SemanticQLearningAgent = None,
                 environment: SemanticEnvironment = None,
                 tracker: FulfillmentTracker = None,
                 anchor_generator: SemanticAnchorGenerator = None,
                 weaning_monitor: WeaningMonitor = None,
                 neighborhood_manager: NeighborhoodManager = None,
                 external_engine=None):
        """
        Args:
            agent: Q-learning智能体
            environment: 语义环境
            tracker: 兑现反馈追踪器
            anchor_generator: 语义锚点生成器
            weaning_monitor: 断奶监视器
            neighborhood_manager: 邻域管理器
            external_engine: 外部深度语义引擎
        """
        # 初始化核心组件（支持注入或内部创建）
        self.env = environment or SemanticEnvironment()
        self.agent = agent or SemanticQLearningAgent()
        self.tracker = tracker or FulfillmentTracker(self.agent, self.env)
        self.anchor_generator = anchor_generator or SemanticAnchorGenerator(external_engine, self.env)
        self.weaning_monitor = weaning_monitor or WeaningMonitor()
        self.scheduler = PhaseEpsilonScheduler(self.agent)
        self.neighborhood_manager = neighborhood_manager or NeighborhoodManager(self.env.semantic_map)
        
        # 外部引擎引用
        self.external_engine = external_engine
        
        # 统计
        self.total_understandings = 0
        self.internal_resolved = 0
        self.external_resolved = 0
        self.rejected = 0
    
    def understand(self, utterance: str, context: dict = None,
                  use_external: bool = True) -> UnderstandingResult:
        """
        理解用户输入 - 主入口
        
        流程：
        1. 观测当前状态
        2. 尝试纯内源理解
        3. 根据内源置信度和Q-learning策略选择动作
        4. 执行动作
        5. 返回理解结果
        """
        self.total_understandings += 1
        context = context or {}
        
        # Step 1: 观测当前状态
        state = self.env.observe_state()
        state_hash = state.to_hash()
        
        # Step 2: 尝试纯内源理解
        internal_result = self._internal_understand(utterance, context)
        internal_confidence = internal_result.confidence
        
        # Step 3: 获取可用动作
        weaning_mode = self.weaning_monitor.is_weaning_mode()
        available_actions = self.env.get_available_actions(
            utterance, internal_confidence, weaning_mode
        )
        
        # Step 4: Q-learning选择动作
        # 如果内源置信度已经很高，直接利用
        if internal_confidence > self.INTERNAL_CONFIDENCE_THRESHOLD:
            chosen_action = SemanticAction.EXPLOIT_INTERNAL.value
        else:
            # 让Q-learning智能体决策
            force_exploit = weaning_mode  # 断奶模式强制利用
            chosen_action = self.agent.select_action(
                state_hash, available_actions, force_exploit
            )
        
        # Step 5: 执行动作
        result = self._execute_action(
            chosen_action, utterance, context,
            internal_result, state_hash, weaning_mode
        )
        
        # Step 6: 更新断奶监视器
        self.weaning_monitor.update(self.tracker.get_statistics())
        
        # 同步环境断奶阶段
        self.env.set_weaning_stage(self.weaning_monitor.get_stage())
        
        # Step 6.5: 邻域共现学习（从已解析token中学习邻域关系）
        if internal_result.anchors_used:
            self.neighborhood_manager.learn_from_co_occurrence(internal_result.anchors_used)
        
        # Step 7: 触发Q-learning学习（每5次交互学习一次）
        if self.total_understandings % 5 == 0:
            self.tracker.trigger_learning()
        
        return result
    
    def _internal_understand(self, utterance: str, context: dict) -> UnderstandingResult:
        """
        纯内源理解
        
        使用语义映射表（词→操作→置信度）解析用户输入
        采用前向最长匹配策略，支持多字符词（如"等于"、"大于"）
        不调用任何外部引擎
        """
        # 基础分词：按字符拆分中文，连续ASCII字母数字合并
        tokens = []
        i = 0
        while i < len(utterance):
            char = utterance[i]
            if '\u4e00' <= char <= '\u9fff':
                # 中文字符，逐字拆分
                tokens.append(char)
                i += 1
            elif char.isascii() and char.isalnum():
                # ASCII字母数字，连续合并
                j = i
                while j < len(utterance) and utterance[j].isascii() and utterance[j].isalnum():
                    j += 1
                tokens.append(utterance[i:j])
                i = j
            elif char.isspace():
                i += 1
            else:
                tokens.append(char)
                i += 1
        
        # 前向最长匹配：尝试将相邻token合并为映射表中存在的多字符词
        matched_tokens = []
        i = 0
        while i < len(tokens):
            # 尝试最长匹配（最多4个token）
            best_match = None
            best_len = 0
            for length in range(min(4, len(tokens) - i), 0, -1):
                candidate = "".join(tokens[i:i+length])
                if candidate in self.env.semantic_map:
                    best_match = candidate
                    best_len = length
                    break
            
            if best_match:
                matched_tokens.append(best_match)
                i += best_len
            else:
                matched_tokens.append(tokens[i])
                i += 1
        
        operations = []
        unresolved = []
        total_confidence = 0.0
        resolved_count = 0
        anchors_used = []
        
        for token in matched_tokens:
            entry = self.env.semantic_map.get(token)
            if entry and entry.confidence > 0.0:
                operations.append({
                    "word": token,
                    "operation": entry.operation,
                    "confidence": entry.confidence
                })
                total_confidence += entry.confidence
                resolved_count += 1
                anchors_used.append(token)
            else:
                unresolved.append(token)
        
        # 整体置信度 = 已解析词的平均置信度 * 解析比例
        if tokens:
            avg_confidence = total_confidence / max(resolved_count, 1)
            resolution_ratio = resolved_count / len(tokens)
            overall_confidence = avg_confidence * resolution_ratio
        else:
            overall_confidence = 0.0
        
        return UnderstandingResult(
            operations=operations,
            unresolved=unresolved,
            confidence=overall_confidence,
            source="internal",
            anchors_used=anchors_used
        )
    
    def _execute_action(self, action: str, utterance: str, context: dict,
                        internal_result: UnderstandingResult,
                        state_hash: str, weaning_mode: bool) -> UnderstandingResult:
        """执行Q-learning选择的动作"""
        
        if action == SemanticAction.EXPLOIT_INTERNAL.value:
            return self._action_exploit_internal(
                utterance, internal_result, state_hash
            )
        
        elif action == SemanticAction.EXPLORE_EXTERNAL.value and not weaning_mode:
            return self._action_explore_external(
                utterance, context, internal_result, state_hash
            )
        
        elif action == SemanticAction.REGISTER_NEW_WORD.value:
            return self._action_register_new_word(
                utterance, internal_result, state_hash
            )
        
        elif action == SemanticAction.REJECT.value:
            return self._action_reject(utterance, internal_result, state_hash)
        
        elif action == SemanticAction.ADJUST_CONFIDENCE_UP.value:
            return self._action_adjust_confidence_up(
                utterance, internal_result, state_hash
            )
        
        elif action == SemanticAction.ADJUST_CONFIDENCE_DOWN.value:
            return self._action_adjust_confidence_down(
                utterance, internal_result, state_hash
            )
        
        elif action == SemanticAction.PROPAGATE_NEIGHBORHOOD.value:
            return self._action_propagate_neighborhood(
                utterance, internal_result, state_hash
            )
        
        else:
            # 未知动作，降级为内源理解
            return self._action_exploit_internal(
                utterance, internal_result, state_hash
            )
    
    def _action_exploit_internal(self, utterance: str,
                                  internal_result: UnderstandingResult,
                                  state_hash: str) -> UnderstandingResult:
        """动作：利用内源语义映射表"""
        self.internal_resolved += 1
        
        # 记录成功兑现
        self.tracker.record_success(
            source="internal",
            utterance=utterance,
            derived_facts=internal_result.operations,
            action=SemanticAction.EXPLOIT_INTERNAL.value,
            state_hash=state_hash
        )
        
        # 生成回应
        response = self._generate_response(internal_result, utterance)
        
        return UnderstandingResult(
            operations=internal_result.operations,
            unresolved=internal_result.unresolved,
            confidence=internal_result.confidence,
            source="internal",
            anchors_used=internal_result.anchors_used,
            action=SemanticAction.EXPLOIT_INTERNAL.value,
            state_hash=state_hash,
            response=response
        )
    
    def _action_explore_external(self, utterance: str, context: dict,
                                  internal_result: UnderstandingResult,
                                  state_hash: str) -> UnderstandingResult:
        """动作：探索外部引擎获取新锚点"""
        self.external_resolved += 1
        
        # 生成外部锚点
        external_anchors = self.anchor_generator.generate_anchors(utterance, context)
        
        # 记录差距
        gap = self.tracker.record_gap(internal_result, external_anchors)
        
        # 将外部锚点注册到内源映射（置信度0.3）
        registered_words = []
        for anchor_data in self.anchor_generator.export_for_registration():
            word = anchor_data["word"]
            operation = anchor_data["operation"]
            registered = self.env.register_word(
                word, operation,
                self.EXTERNAL_ANCHOR_INITIAL_CONFIDENCE,
                "external"
            )
            if registered:
                registered_words.append(word)
        
        # 同步置信度缓存
        self.tracker._sync_word_confidence()
        
        # 合并结果
        merged_result = self._merge_results(internal_result, external_anchors, utterance)
        
        # 记录成功（外部探索成功）
        self.tracker.record_success(
            source="external",
            utterance=utterance,
            derived_facts=merged_result.operations,
            action=SemanticAction.EXPLORE_EXTERNAL.value,
            state_hash=state_hash,
            is_new_word=len(registered_words) > 0
        )
        
        merged_result.action = SemanticAction.EXPLORE_EXTERNAL.value
        merged_result.state_hash = state_hash
        merged_result.response = self._generate_response(merged_result, utterance)
        
        return merged_result
    
    def _action_register_new_word(self, utterance: str,
                                   internal_result: UnderstandingResult,
                                   state_hash: str) -> UnderstandingResult:
        """动作：注册新词到语义映射表"""
        # 使用锚点生成器提取新词
        anchors = self.anchor_generator.generate_anchors(utterance)
        
        registered = []
        for anchor in anchors:
            if anchor.type == "word_operation":
                success = self.env.register_word(
                    anchor.trigger, anchor.operation,
                    self.EXTERNAL_ANCHOR_INITIAL_CONFIDENCE,
                    anchor.source
                )
                if success:
                    registered.append(anchor.trigger)
        
        self.tracker._sync_word_confidence()
        
        # 重新内源理解（新词已注册）
        new_internal = self._internal_understand(utterance, {})
        
        # 记录成功
        self.tracker.record_success(
            source="merged",
            utterance=utterance,
            derived_facts=new_internal.operations,
            action=SemanticAction.REGISTER_NEW_WORD.value,
            state_hash=state_hash,
            is_new_word=len(registered) > 0
        )
        
        new_internal.action = SemanticAction.REGISTER_NEW_WORD.value
        new_internal.state_hash = state_hash
        new_internal.response = self._generate_response(new_internal, utterance)
        
        return new_internal
    
    def _action_reject(self, utterance: str,
                        internal_result: UnderstandingResult,
                        state_hash: str) -> UnderstandingResult:
        """动作：诚实拒绝（正确认识边界）"""
        self.rejected += 1
        
        # 记录诚实拒绝（有正奖励）
        self.tracker.record_success(
            source="reject",
            utterance=utterance,
            action=SemanticAction.REJECT.value,
            state_hash=state_hash
        )
        
        response = self._generate_honest_reject(utterance, internal_result)
        
        return UnderstandingResult(
            operations=internal_result.operations,
            unresolved=internal_result.unresolved,
            confidence=internal_result.confidence,
            source="reject",
            action=SemanticAction.REJECT.value,
            state_hash=state_hash,
            response=response
        )
    
    def _action_adjust_confidence_up(self, utterance: str,
                                      internal_result: UnderstandingResult,
                                      state_hash: str) -> UnderstandingResult:
        """动作：提升置信度"""
        for op in internal_result.operations:
            self.env.update_confidence(op["word"], 0.1)
            self.tracker.word_confidence[op["word"]] = self.env.get_word_confidence(op["word"])
        
        self.tracker.record_success(
            source="internal",
            utterance=utterance,
            action=SemanticAction.ADJUST_CONFIDENCE_UP.value,
            state_hash=state_hash
        )
        
        internal_result.action = SemanticAction.ADJUST_CONFIDENCE_UP.value
        internal_result.state_hash = state_hash
        internal_result.response = self._generate_response(internal_result, utterance)
        return internal_result
    
    def _action_adjust_confidence_down(self, utterance: str,
                                        internal_result: UnderstandingResult,
                                        state_hash: str) -> UnderstandingResult:
        """动作：降低置信度"""
        for op in internal_result.operations:
            self.env.update_confidence(op["word"], -0.05)
            self.tracker.word_confidence[op["word"]] = self.env.get_word_confidence(op["word"])
        
        self.tracker.record_failure(
            source="internal",
            utterance=utterance,
            error_info="confidence_below_threshold",
            action=SemanticAction.ADJUST_CONFIDENCE_DOWN.value,
            state_hash=state_hash
        )
        
        internal_result.action = SemanticAction.ADJUST_CONFIDENCE_DOWN.value
        internal_result.state_hash = state_hash
        internal_result.response = self._generate_response(internal_result, utterance)
        return internal_result
    
    def _action_propagate_neighborhood(self, utterance: str,
                                         internal_result: UnderstandingResult,
                                         state_hash: str) -> UnderstandingResult:
        """
        动作：通过 NeighborhoodManager 传播邻域置信度
        
        当某个已解析词的置信度较高时，向其邻域词传播（传播系数0.3）。
        传播会更新 SemanticEnvironment.semantic_map 中的 confidence 字段。
        """
        # 同步语义映射表引用（确保 NeighborhoodManager 指向最新）
        self.neighborhood_manager.update_semantic_map(self.env.semantic_map)
        
        total_propagated = 0
        for op in internal_result.operations:
            # 只对置信度较高（>0.5）的词触发传播
            if op["confidence"] > 0.5:
                # 传播量 = 当前置信度 * 0.1（小步长），再由 NeighborhoodManager 应用 0.3 系数
                delta = 0.1
                records = self.neighborhood_manager.propagate_confidence(
                    op["word"], delta, self.env.semantic_map
                )
                total_propagated += len(records)
        
        # 同步 tracker 的置信度缓存
        self.tracker._sync_word_confidence()
        
        self.tracker.record_success(
            source="internal",
            utterance=utterance,
            derived_facts=internal_result.operations,
            action=SemanticAction.PROPAGATE_NEIGHBORHOOD.value,
            state_hash=state_hash
        )
        
        internal_result.action = SemanticAction.PROPAGATE_NEIGHBORHOOD.value
        internal_result.state_hash = state_hash
        internal_result.response = self._generate_response(internal_result, utterance)
        return internal_result
    
    def _merge_results(self, internal: UnderstandingResult,
                       external_anchors: list, utterance: str) -> UnderstandingResult:
        """合并内源与外源结果"""
        merged_ops = list(internal.operations)
        internal_words = {op["word"] for op in internal.operations}
        
        for anchor in external_anchors:
            if hasattr(anchor, 'trigger') and hasattr(anchor, 'operation'):
                if anchor.trigger not in internal_words:
                    merged_ops.append({
                        "word": anchor.trigger,
                        "operation": anchor.operation,
                        "confidence": anchor.confidence,
                        "source": "external"
                    })
        
        # 合并后的置信度
        if merged_ops:
            merged_confidence = sum(op["confidence"] for op in merged_ops) / len(merged_ops)
        else:
            merged_confidence = 0.0
        
        return UnderstandingResult(
            operations=merged_ops,
            unresolved=internal.unresolved,
            confidence=merged_confidence,
            source="merged",
            anchors_used=[op["word"] for op in merged_ops]
        )
    
    def _generate_response(self, result: UnderstandingResult, utterance: str) -> str:
        """根据理解结果生成回应给左脑"""
        if not result.operations:
            return f"我理解了您的输入：{utterance}，但尚未能完全解析其含义。"
        
        ops_str = ", ".join(
            f"{op['word']}→{op['operation']}" for op in result.operations
        )
        return f"已解析：{ops_str}（置信度: {result.confidence:.2f}）"
    
    def _generate_honest_reject(self, utterance: str,
                                 result: UnderstandingResult) -> str:
        """生成诚实拒绝回应"""
        if result.unresolved:
            unresolved_str = "、".join(result.unresolved[:5])
            return f"我还没学会这些词：{unresolved_str}。请用更简单的表达，或教我这些词的含义。"
        return f"我暂时无法理解「{utterance}」，让我继续学习。"
    
    def get_stats(self) -> dict:
        """获取引擎统计"""
        total = max(self.total_understandings, 1)
        return {
            "total_understandings": self.total_understandings,
            "internal_resolved": self.internal_resolved,
            "external_resolved": self.external_resolved,
            "rejected": self.rejected,
            "internal_rate": round(self.internal_resolved / total, 4),
            "external_rate": round(self.external_resolved / total, 4),
            "reject_rate": round(self.rejected / total, 4),
            "agent_stats": self.agent.get_stats(),
            "env_snapshot": self.env.export_state_snapshot(),
            "weaning_summary": self.weaning_monitor.get_summary(),
            "anchor_stats": self.anchor_generator.get_stats(),
            "neighborhood_stats": self.neighborhood_manager.get_network_stats()
        }
    
    def set_phase(self, phase: str):
        """设置碳硅协同阶段（调整ε）"""
        self.scheduler.set_phase(phase)
    
    def get_semantic_map_snapshot(self) -> dict:
        """获取语义映射表快照"""
        return {
            word: {
                "operation": entry.operation,
                "confidence": round(entry.confidence, 4),
                "source": entry.source,
                "verification_count": entry.verification_count,
                "status": entry.status
            }
            for word, entry in self.env.semantic_map.items()
        }

    # --------------------------------------------------------
    # C.3-b 右脑→左脑规则回写接收端（内源涌现反哺语义覆盖率）
    # --------------------------------------------------------

    RULE_ANCHOR_SOURCE = "right_brain_rule"

    def register_rule_anchor(self, word: str, operation: str,
                             confidence: float = 0.9,
                             source: str = "right_brain_rule",
                             rule_id: str = None) -> dict:
        """
        接收右脑回写的高置信规则，注册为语义映射锚点（词→操作）。

        安全策略（呼应架构报告 §9 双写闸门、D-04 安全侧优先）：
          - 空词/空操作拒绝（绝不注册脏数据）；
          - 新词：以规则置信度注册，source=right_brain_rule；
          - 已存在且同源（right_brain_rule）：增加验证计数，置信度取 max（强化）；
          - 已存在但他源（seed/external/internal 等）：不覆盖，跳过——
            内源/种子词不受回写污染。

        Returns:
            {"status": "registered"|"reinforced"|"skipped"|"invalid",
             "registered": bool, "word": str, "note": str}
        """
        word = str(word).strip() if word else ""
        operation = str(operation).strip() if operation else ""
        if not word or not operation:
            return {"status": "invalid", "registered": False,
                    "word": word, "note": "empty_word_or_operation"}

        conf = max(0.0, min(1.0, float(confidence)))
        existing = self.env.semantic_map.get(word)
        if existing is None:
            ok = self.env.register_word(word, operation, conf, source)
            return {"status": "registered" if ok else "skipped",
                    "registered": bool(ok), "word": word,
                    "note": "new_anchor" if ok else "register_failed"}

        # 已存在：仅强化同源锚点，他源词一律不覆盖
        if getattr(existing, "source", None) == source:
            self.env.increment_verification(word)
            if conf > existing.confidence:
                existing.confidence = conf
            return {"status": "reinforced", "registered": False,
                    "word": word, "note": "same_source_reinforced"}
        return {"status": "skipped", "registered": False,
                "word": word, "note": "exists_other_source"}


# ============================================================
# C.3-b 全局单例工厂：右脑回写通道的接收端（懒加载，依赖缺失返回 None）
# ============================================================
_global_construction_engine = None


def get_global_construction_engine():
    """
    获取全局增强语义建构引擎单例（右脑 RuleWritebackBridge 的默认接收端）。

    懒加载：首次调用时无参构造；构造失败（依赖缺失等）返回 None，
    调用方按「无接收端」降级（候选随交付物报告返回），绝不抛异常。
    """
    global _global_construction_engine
    if _global_construction_engine is None:
        try:
            _global_construction_engine = EnhancedSemanticConstructionEngine()
        except Exception:
            return None
    return _global_construction_engine
