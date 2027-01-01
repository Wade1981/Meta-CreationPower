"""
ELR-SELLM 断奶监视器（WeaningMonitor）
Layer 4 断奶监视器

职责：
1. 监控内源语义覆盖率、外部依赖度、兑现成功率
2. 计算差距缩小速率
3. 决定何时断开外部依赖（三阶段切换）
4. 为RL奖励塑形提供阶段转移信号
5. 导出指标供可携带摘要使用

三阶段切换逻辑：
  full_external (coverage ≤ 0.5) → 全部依赖外部
  hybrid (0.5 < coverage ≤ 0.85) → 内源优先，外部补充
  pure_internal (coverage > 0.85 且 success_rate > 0.9) → 外部完全退出
"""

import time
from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .semantic_rl_space import WeaningStage


@dataclass
class WeaningMetrics:
    """断奶指标快照"""
    internal_coverage: float = 0.0       # 内源语义覆盖率
    external_dependency: float = 1.0     # 外部依赖度
    fulfillment_success_rate: float = 0.0  # 内源兑现成功率
    gap_closing_rate: float = 0.0        # 差距缩小速率
    avg_confidence: float = 0.0          # 平均置信度
    timestamp: float = field(default_factory=time.time)
    # F+.3：右脑外部 LLM 依赖计量（观测口径补充，不参与阶段判定）
    llm_dependency_rate: float = 0.0     # 右脑深度轮 LLM 实测依赖率（产出轮/总轮）
    llm_adoption_rate: float = 0.0       # LLM 产物经内源消化采纳率
    llm_block_rate: float = 0.0          # 断奶闸主动阻断 LLM 比例
    llm_total_turns: int = 0             # 右脑深度推理轮总数
    llm_output_turns: int = 0            # LLM 实际产出轮数
    llm_adopted_turns: int = 0           # LLM 产物被采纳轮数
    llm_blocked_turns: int = 0           # 断奶闸阻断 LLM 轮数


class WeaningMonitor:
    """
    断奶监视器
    
    监控语义强化学习空间的成长指标，决定何时断开外部依赖。
    
    集成方式：
    - 从 FulfillmentTracker.get_statistics() 获取指标更新
    - 通知 SemanticEnvironment.set_weaning_stage() 切换阶段
    - 通知 SemanticQLearningAgent 调整探索策略
    """
    
    # 断奶阈值
    COVERAGE_THRESHOLD_HYBRID = 0.5      # 进入混合模式的覆盖率阈值
    COVERAGE_THRESHOLD_WEAN = 0.85       # 进入纯内源模式的覆盖率阈值
    SUCCESS_RATE_THRESHOLD = 0.9         # 纯内源模式的成功率要求
    
    # 指标历史窗口
    HISTORY_SIZE = 200
    
    def __init__(self):
        self.metrics = WeaningMetrics()
        self.stage = WeaningStage.FULL_EXTERNAL.value
        self.history: deque = deque(maxlen=self.HISTORY_SIZE)
        self.weaning_triggered = False
        self.weaning_timestamp = None
        self.stage_transitions = []  # 阶段转移历史
    
    def update(self, tracker_stats: dict):
        """
        从 FulfillmentTracker 统计信息更新指标
        
        Args:
            tracker_stats: FulfillmentTracker.get_statistics() 的返回值
        """
        prev_coverage = self.metrics.internal_coverage
        prev_success_rate = self.metrics.fulfillment_success_rate
        
        # 更新指标
        self.metrics.internal_coverage = tracker_stats.get("internal_coverage", 0.0)
        self.metrics.external_dependency = tracker_stats.get("external_dependency", 1.0)
        self.metrics.fulfillment_success_rate = tracker_stats.get("internal_success_rate", 0.0)
        
        # 从环境快照获取平均置信度
        env_snap = tracker_stats.get("env_snapshot", {})
        self.metrics.avg_confidence = env_snap.get("avg_confidence", 0.0)
        
        # 计算差距缩小速率
        if self.history:
            prev = self.history[-1]
            coverage_delta = self.metrics.internal_coverage - prev.internal_coverage
            time_delta = max(self.metrics.timestamp - prev.timestamp, 0.001)
            self.metrics.gap_closing_rate = coverage_delta / time_delta
        else:
            self.metrics.gap_closing_rate = 0.0
        
        # 记录历史
        self.history.append(WeaningMetrics(
            internal_coverage=self.metrics.internal_coverage,
            external_dependency=self.metrics.external_dependency,
            fulfillment_success_rate=self.metrics.fulfillment_success_rate,
            gap_closing_rate=self.metrics.gap_closing_rate,
            avg_confidence=self.metrics.avg_confidence
        ))
        
        # 检查阶段转移
        self._check_stage_transition()

    def update_right_brain_metrics(self, rb_stats: dict) -> dict:
        """
        F+.3：接收右脑外部 LLM 依赖计量（LLMDependencyMeter 逐轮推送）。

        只补充「观测口径」（LLM 调用频率/产物采纳率/断奶阻断率），不触发
        阶段转移——断奶阶段仍由 internal_coverage/fulfillment_success_rate
        驱动（零差异原则；阈值联动属策略决策，留碳基定调）。

        Args:
            rb_stats: LLMDependencyMeter._rb_snapshot() 的返回值。

        Returns:
            {"note": "updated"/"invalid_stats", ...}；异常不外抛。
        """
        if not isinstance(rb_stats, dict):
            return {"note": "invalid_stats"}

        def _ratio(key: str) -> float:
            try:
                v = float(rb_stats.get(key, 0.0) or 0.0)
            except (TypeError, ValueError):
                v = 0.0
            if v < 0.0:
                return 0.0
            if v > 1.0:
                return 1.0
            return v

        def _count(key: str) -> int:
            try:
                return max(int(rb_stats.get(key, 0) or 0), 0)
            except (TypeError, ValueError):
                return 0

        try:
            self.metrics.llm_dependency_rate = _ratio("llm_dependency_rate")
            self.metrics.llm_adoption_rate = _ratio("llm_adoption_rate")
            self.metrics.llm_block_rate = _ratio("llm_block_rate")
            self.metrics.llm_total_turns = _count("llm_total_turns")
            self.metrics.llm_output_turns = _count("llm_output_turns")
            self.metrics.llm_adopted_turns = _count("llm_adopted_turns")
            self.metrics.llm_blocked_turns = _count("llm_blocked_turns")
            return {
                "note": "updated",
                "llm_dependency_rate": round(self.metrics.llm_dependency_rate, 4),
                "llm_adoption_rate": round(self.metrics.llm_adoption_rate, 4),
                "llm_block_rate": round(self.metrics.llm_block_rate, 4),
                "llm_total_turns": self.metrics.llm_total_turns,
            }
        except Exception as e:
            return {"note": f"update_failed: {type(e).__name__}"}

    def _check_stage_transition(self):
        """检查是否需要切换断奶阶段"""
        old_stage = self.stage
        coverage = self.metrics.internal_coverage
        success_rate = self.metrics.fulfillment_success_rate
        
        if coverage > self.COVERAGE_THRESHOLD_WEAN and success_rate > self.SUCCESS_RATE_THRESHOLD:
            new_stage = WeaningStage.PURE_INTERNAL.value
        elif coverage > self.COVERAGE_THRESHOLD_HYBRID:
            new_stage = WeaningStage.HYBRID.value
        else:
            new_stage = WeaningStage.FULL_EXTERNAL.value
        
        if new_stage != old_stage:
            self.stage = new_stage
            transition = {
                "from": old_stage,
                "to": new_stage,
                "timestamp": time.time(),
                "metrics": {
                    "coverage": round(coverage, 4),
                    "success_rate": round(success_rate, 4),
                    "external_dependency": round(self.metrics.external_dependency, 4)
                }
            }
            self.stage_transitions.append(transition)
            
            # 如果进入纯内源模式，标记断奶触发
            if new_stage == WeaningStage.PURE_INTERNAL.value and not self.weaning_triggered:
                self.weaning_triggered = True
                self.weaning_timestamp = time.time()
    
    def should_wean(self) -> bool:
        """是否应该触发断奶"""
        return self.stage == WeaningStage.PURE_INTERNAL.value
    
    def get_stage(self) -> str:
        """获取当前断奶阶段"""
        return self.stage
    
    def is_weaning_mode(self) -> bool:
        """是否处于断奶模式（纯内源）"""
        return self.stage == WeaningStage.PURE_INTERNAL.value
    
    def get_metrics(self) -> dict:
        """获取当前指标（供可携带摘要使用）"""
        return {
            "internal_coverage": round(self.metrics.internal_coverage, 4),
            "external_dependency": round(self.metrics.external_dependency, 4),
            "fulfillment_success_rate": round(self.metrics.fulfillment_success_rate, 4),
            "gap_closing_rate": round(self.metrics.gap_closing_rate, 6),
            "avg_confidence": round(self.metrics.avg_confidence, 4),
            "weaning_stage": self.stage,
            "weaning_triggered": self.weaning_triggered,
            "weaning_timestamp": self.weaning_timestamp,
            # F+.3：右脑外部 LLM 依赖计量（观测口径，C.5 摘要自动携带）
            "llm_dependency_rate": round(self.metrics.llm_dependency_rate, 4),
            "llm_adoption_rate": round(self.metrics.llm_adoption_rate, 4),
            "llm_block_rate": round(self.metrics.llm_block_rate, 4),
            "llm_total_turns": self.metrics.llm_total_turns,
            "llm_output_turns": self.metrics.llm_output_turns,
            "llm_adopted_turns": self.metrics.llm_adopted_turns,
            "llm_blocked_turns": self.metrics.llm_blocked_turns
        }
    
    def force_wean(self) -> bool:
        """
        强制进入断奶模式
        
        用于：
        - 测试断奶后系统能力
        - 外部引擎不可用时的应急切换
        
        Returns:
            bool: 是否成功切换（如果已是纯内源模式则返回False）
        """
        if self.stage == WeaningStage.PURE_INTERNAL.value:
            return False
        
        old_stage = self.stage
        self.stage = WeaningStage.PURE_INTERNAL.value
        self.weaning_triggered = True
        self.weaning_timestamp = time.time()
        
        self.stage_transitions.append({
            "from": old_stage,
            "to": WeaningStage.PURE_INTERNAL.value,
            "timestamp": time.time(),
            "metrics": dict(self.get_metrics()),
            "forced": True
        })
        return True
    
    def get_trend(self, window: int = 50) -> dict:
        """
        获取最近N次交互的趋势
        
        Returns:
            dict: 覆盖率趋势、成功率趋势、差距缩小趋势
        """
        if len(self.history) < 2:
            return {
                "coverage_trend": "stable",
                "success_rate_trend": "stable",
                "gap_closing_trend": "stable",
                "data_points": len(self.history)
            }
        
        recent = list(self.history)[-window:]
        
        # 计算趋势（简单线性回归斜率）
        coverages = [m.internal_coverage for m in recent]
        success_rates = [m.fulfillment_success_rate for m in recent]
        gap_rates = [m.gap_closing_rate for m in recent]
        
        coverage_slope = self._compute_slope(coverages)
        success_slope = self._compute_slope(success_rates)
        gap_slope = self._compute_slope(gap_rates)
        
        return {
            "coverage_trend": self._slope_to_label(coverage_slope),
            "success_rate_trend": self._slope_to_label(success_slope),
            "gap_closing_trend": self._slope_to_label(gap_slope),
            "coverage_slope": round(coverage_slope, 6),
            "success_slope": round(success_slope, 6),
            "data_points": len(recent),
            "window": window
        }
    
    def _compute_slope(self, values: list) -> float:
        """计算简单线性回归斜率"""
        n = len(values)
        if n < 2:
            return 0.0
        x_mean = (n - 1) / 2
        y_mean = sum(values) / n
        numerator = sum((i - x_mean) * (v - y_mean) for i, v in enumerate(values))
        denominator = sum((i - x_mean) ** 2 for i in range(n))
        if denominator == 0:
            return 0.0
        return numerator / denominator
    
    def _slope_to_label(self, slope: float) -> str:
        """将斜率转为趋势标签"""
        if slope > 0.001:
            return "improving"
        elif slope < -0.001:
            return "declining"
        else:
            return "stable"
    
    def get_stage_transitions(self) -> list:
        """获取阶段转移历史"""
        return self.stage_transitions
    
    def get_summary(self) -> dict:
        """获取完整摘要（用于报告和日志）"""
        return {
            "current_stage": self.stage,
            "metrics": self.get_metrics(),
            "trend": self.get_trend(),
            "stage_history_count": len(self.stage_transitions),
            "history_size": len(self.history)
        }
