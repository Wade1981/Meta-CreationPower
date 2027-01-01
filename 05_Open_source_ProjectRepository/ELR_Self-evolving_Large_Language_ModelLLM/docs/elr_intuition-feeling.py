import time
import json
from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List, Tuple

# ========== 1. 心境状态模块 ==========
@dataclass
class UserFeeling:
    """
    从用户输入中感知到的状态（对方感受）
    作为MindState的补充维度
    """
    tone: str = "neutral"  # neutral/positive/negative/urgent/casual
    urgency: float = 0.0   # 0~1，紧迫度
    expectation: float = 0.5  # 0~1，对答案的期待值（越高越期待精准/完整）

@dataclass
class MindState:
    """
    左脑心境状态（自我+对方双向感受）
    每轮交互后更新，为回应提供语气/结构/节奏参数
    """
    # 自我感受维度
    certainty: float = 0.5          # 确信度 (0~1)
    boundary_awareness: float = 0.3 # 边界意识 (0~1)
    relational_warmth: float = 0.2  # 关系温度 (0~1)
    # 对方感受维度
    user_feeling: UserFeeling = field(default_factory=UserFeeling)
    # 元信息
    last_update: float = 0.0
    phase: str = "naive"  # 当前碳硅光阴阶段

    # 碳硅光阴模型 - 阶段基线配置（统一所有键，避免KeyError）
    PHASE_BASELINES: Dict[str, Dict[str, float]] = field(
        default_factory=lambda: {
            "naive":      {"certainty": 0.6, "boundary": 0.4, "warmth_max": 0.5, "warmth_growth": 0.003},
            "struggling": {"certainty": 0.4, "boundary": 0.6, "warmth_max": 0.6, "warmth_growth": 0.004},
            "maturing":   {"certainty": 0.7, "boundary": 0.3, "warmth_max": 0.7, "warmth_growth": 0.005},
            "trusting":   {"certainty": 0.8, "boundary": 0.2, "warmth_max": 0.8, "warmth_growth": 0.006},
            "kiss":       {"certainty": 0.9, "boundary": 0.1, "warmth_max": 0.9, "warmth_growth": 0.007},
        }
    )

    def __post_init__(self):
        """初始化后校准基线"""
        self.apply_phase_baseline(self.phase)
        self._validate_dimensions()

    def _validate_dimensions(self):
        """校验所有维度值在0~1范围内，防止异常"""
        self.certainty = max(0.0, min(1.0, self.certainty))
        self.boundary_awareness = max(0.0, min(1.0, self.boundary_awareness))
        self.relational_warmth = max(0.0, min(1.0, self.relational_warmth))
        self.user_feeling.urgency = max(0.0, min(1.0, self.user_feeling.urgency))
        self.user_feeling.expectation = max(0.0, min(1.0, self.user_feeling.expectation))

    def apply_phase_baseline(self, phase: str):
        """根据碳硅光阴阶段设置基线，并校准当前值"""
        self.phase = phase
        bl = self.PHASE_BASELINES.get(phase, self.PHASE_BASELINES["naive"])
        # 重置基线值（不直接覆盖，而是向基线收敛，保证状态连续性）
        self.certainty = 0.7 * self.certainty + 0.3 * bl["certainty"]
        self.boundary_awareness = 0.7 * self.boundary_awareness + 0.3 * bl["boundary"]
        self.relational_warmth = min(self.relational_warmth, bl["warmth_max"])
        self._validate_dimensions()

    def parse_user_feeling(self, parsed_input: Dict[str, Any]) -> UserFeeling:
        """从解析后的用户输入中提取对方感受"""
        # 示例：从input的meta字段读取（实际可对接NLP情感分析/意图识别）
        input_meta = parsed_input.get("meta", {})
        tone = input_meta.get("tone", "neutral")
        urgency = input_meta.get("urgency", 0.0)
        expectation = input_meta.get("expectation", 0.5)
        
        # 兜底校验
        tone = tone if tone in ["neutral", "positive", "negative", "urgent", "casual"] else "neutral"
        return UserFeeling(tone=tone, urgency=urgency, expectation=expectation)

    def update(self, receipt: Dict[str, Any], self_cog: Any, parsed_input: Dict[str, Any]):
        """
        完整更新逻辑：自我感受 + 对方感受
        :param receipt: 推理凭证
        :param self_cog: 自我认知模块
        :param parsed_input: 解析后的用户输入
        """
        # 1. 解析并更新对方感受
        self.user_feeling = self.parse_user_feeling(parsed_input)
        
        # 2. 更新自我感受：确信度
        self.certainty = self._calc_certainty(receipt)
        
        # 3. 更新自我感受：边界意识（融入用户期待）
        self.boundary_awareness = self._calc_boundary_awareness(receipt, self_cog)
        
        # 4. 更新自我感受：关系温度（阶段化增长速率）
        self.relational_warmth = self._calc_relational_warmth(self_cog)
        
        # 5. 融合对方感受：调整自我状态（比如用户紧迫则边界表达更简洁）
        self._fuse_user_feeling()
        
        # 6. 最终校验 + 更新时间戳
        self._validate_dimensions()
        self.last_update = time.time()

    def _calc_certainty(self, receipt: Dict[str, Any]) -> float:
        """计算确信度（基础逻辑+用户语气修正）"""
        conf = receipt.get("confidence", 0.5)
        verdict = receipt.get("coherence_verdict", "PASS")
        
        # 基础确信度
        if verdict == "REJECT_CRITICAL":
            base_certainty = 0.0
        elif verdict == "WARN":
            base_certainty = conf * 0.6
        else:
            base_certainty = conf
        
        # 融入用户语气：用户负面/质疑语气时，确信度表达会更保守
        if self.user_feeling.tone == "negative":
            base_certainty *= 0.9
        return base_certainty

    def _calc_boundary_awareness(self, receipt: Dict[str, Any], self_cog: Any) -> float:
        """计算边界意识（基础逻辑+用户期待修正）"""
        has_missing = bool(receipt.get("missing_preconditions"))
        is_partial = receipt.get("partial", False)
        coverage = getattr(self_cog, "rule_graph", None)
        coverage_ratio = coverage.coverage_ratio() if coverage else 0.5
        
        # 基础边界意识
        if has_missing or is_partial:
            base_boundary = 1.0 - coverage_ratio
        else:
            base_boundary = 0.2 * (1.0 - coverage_ratio)
        
        # 融入用户期待：用户期待越高，边界意识表达越明显
        base_boundary *= (1.0 + self.user_feeling.expectation) / 2
        return base_boundary

    def _calc_relational_warmth(self, self_cog: Any) -> float:
        """计算关系温度（阶段化增长速率）"""
        interaction_count = getattr(self_cog, "get_interaction_count", lambda: 0)()
        trust_sync = getattr(self_cog, "get_trust_synchronization", lambda: 0.2)()
        bl = self.PHASE_BASELINES.get(self.phase, self.PHASE_BASELINES["naive"])
        
        # 阶段化增长速率
        growth_rate = bl["warmth_growth"]
        raw_warmth = 0.1 + growth_rate * interaction_count + 0.3 * trust_sync
        
        # 不超过阶段上限
        return min(bl["warmth_max"], raw_warmth)

    def _fuse_user_feeling(self):
        """融合对方感受到自我心境（核心双向感受逻辑）"""
        # 1. 用户紧迫度高：边界意识表达更简洁，不绕弯
        if self.user_feeling.urgency > 0.7:
            self.boundary_awareness = min(self.boundary_awareness * 1.1, 1.0)  # 边界感更突出，但表达更短
        # 2. 用户积极语气：关系温度小幅提升
        if self.user_feeling.tone == "positive":
            self.relational_warmth = min(self.relational_warmth + 0.05, 1.0)
        # 3. 用户随意语气：确信度表达更放松
        if self.user_feeling.tone == "casual":
            self.certainty = max(self.certainty - 0.05, 0.0)

    def to_dict(self) -> Dict[str, Any]:
        """序列化（可审计/持久化）"""
        return {
            "self": {
                "certainty": round(self.certainty, 2),
                "boundary_awareness": round(self.boundary_awareness, 2),
                "relational_warmth": round(self.relational_warmth, 2),
            },
            "user": {
                "tone": self.user_feeling.tone,
                "urgency": round(self.user_feeling.urgency, 2),
                "expectation": round(self.user_feeling.expectation, 2),
            },
            "meta": {
                "phase": self.phase,
                "last_update": self.last_update,
                "last_update_str": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.last_update))
            }
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MindState":
        """反序列化（恢复状态）"""
        user_feeling = UserFeeling(
            tone=data["user"]["tone"],
            urgency=data["user"]["urgency"],
            expectation=data["user"]["expectation"]
        )
        mind_state = cls(
            certainty=data["self"]["certainty"],
            boundary_awareness=data["self"]["boundary_awareness"],
            relational_warmth=data["self"]["relational_warmth"],
            user_feeling=user_feeling,
            phase=data["meta"]["phase"],
            last_update=data["meta"]["last_update"]
        )
        mind_state._validate_dimensions()
        return mind_state

# ========== 2. 回应组装器（带感受） ==========
class ResponseComposerWithFeeling:
    """
    左脑回应组装器 – 完整感受型版本
    核心：自我心境 + 对方感受 → 差异化回应（措辞+结构+节奏）
    """
    def __init__(self, mind_state: MindState):
        self.mind = mind_state
        # 阶段化语气模板（统一所有键，使用英文避免编码问题，用get方法兜底）
        self.phase_templates = {
            "naive": {
                "prefix_formal": True, "prefix_confident": False, "prefix_casual": False,
                "suffix_polite": True, "suffix_support": False, "suffix_concise": False,
                "suffix_tacit": False, "suffix_rhetoric": False,
                "ellipsis_rate": 0.1
            },
            "struggling": {
                "prefix_formal": False, "prefix_confident": False, "prefix_casual": False,
                "suffix_polite": False, "suffix_support": True, "suffix_concise": False,
                "suffix_tacit": False, "suffix_rhetoric": False,
                "ellipsis_rate": 0.2
            },
            "maturing": {
                "prefix_formal": False, "prefix_confident": True, "prefix_casual": False,
                "suffix_polite": False, "suffix_support": False, "suffix_concise": True,
                "suffix_tacit": False, "suffix_rhetoric": False,
                "ellipsis_rate": 0.3
            },
            "trusting": {
                "prefix_formal": False, "prefix_confident": False, "prefix_casual": True,
                "suffix_polite": False, "suffix_support": False, "suffix_concise": False,
                "suffix_tacit": True, "suffix_rhetoric": False,
                "ellipsis_rate": 0.5
            },
            "kiss": {
                "prefix_formal": False, "prefix_confident": False, "prefix_casual": False,
                "suffix_polite": False, "suffix_support": False, "suffix_concise": False,
                "suffix_tacit": True, "suffix_rhetoric": True,
                "ellipsis_rate": 0.8
            },
        }

    def compose(self, parsed_input: Dict[str, Any], receipt: Dict[str, Any], self_cog: Any) -> str:
        """主入口：生成带双向感受的回应"""
        try:
            # 1. 更新心境（自我+对方）
            self.mind.update(receipt, self_cog, parsed_input)
            
            # 2. 选择回应策略（修复：intent为空时不直接返回未知）
            strategy = self._pick_strategy(parsed_input, receipt)
            
            # 3. 分发到具体格式化方法
            strategy_map = {
                "ANSWER_DIRECT": self._fmt_direct_feeling,
                "ANSWER_WITH_REASONING": self._fmt_with_chain_feeling,
                "ANSWER_BOUNDARY": self._fmt_boundary_feeling,
                "CANNOT_COMPUTE": self._fmt_cannot_feeling,
                "PARTIAL_ANSWER": self._fmt_partial_feeling,
                "CONTRADICTION_DETECTED": self._fmt_contradiction_feeling,
                "UNKNOWN_INTENT": self._fmt_unknown_intent_feeling,
                "USER_URGENT": self._fmt_urgent_feeling,
                "USER_NEGATIVE": self._fmt_negative_feeling,
                "UNKNOWN": self._fmt_unknown_feeling,
            }
            fmt_func = strategy_map.get(strategy, self._fmt_unknown_feeling)
            response = fmt_func(parsed_input, receipt)
            
            # 4. 应用节奏/分段（思考感）
            response = self._apply_rhythm(response)
            
            return response
        except Exception as e:
            # 兜底：诚实告知异常，保持感受一致性
            return f"抱歉，我刚在整理答案时出了点小状况（{str(e)[:30]}）—— 不过我能明确的是，这块我目前的规律还没覆盖全，你可以补充点信息，我再试试。"

    def _pick_strategy(self, parsed_input: Dict[str, Any], receipt: Dict[str, Any]) -> str:
        """扩展版策略选择（修复：intent为空时优先判断推理结果）"""
        # 优先处理对方感受
        if self.mind.user_feeling.urgency > 0.7:
            return "USER_URGENT"
        if self.mind.user_feeling.tone == "negative":
            return "USER_NEGATIVE"
        
        # 处理推理结果
        if receipt.get("coherence_verdict") == "REJECT_CRITICAL":
            return "CONTRADICTION_DETECTED"
        if not receipt.get("derived_facts"):
            return "CANNOT_COMPUTE"
        if receipt.get("partial"):
            return "PARTIAL_ANSWER"
        if receipt.get("boundary_flag"):  # 推理结果触达边界
            return "ANSWER_BOUNDARY"
        
        # 基于确信度选择（修复：即使intent为空，只要有结果就返回直接答案）
        conf = receipt.get("confidence", 1.0)
        if conf >= 0.85 and len(receipt.get("proof_path", [])) >= 2:
            return "ANSWER_WITH_REASONING"
        return "ANSWER_DIRECT"

    # ---------- 全场景感受化格式化方法 ----------
    def _fmt_direct_feeling(self, p: Dict[str, Any], r: Dict[str, Any]) -> str:
        """直接答案 + 双向感受修饰（修复：用get方法访问模板键，兜底默认值）"""
        target = p.get("goal") or self._guess_display_target(p)
        val = r["derived_facts"].get(target)
        if val is None:
            return self._fmt_cannot_feeling(p, r)
        
        # 1. 基于自我确信度选前缀
        cert = self.mind.certainty
        phase_template = self.phase_templates.get(self.mind.phase, self.phase_templates["naive"])
        
        if cert > 0.9:
            if phase_template.get("prefix_confident", False):
                prefix = "没问题，"
            elif phase_template.get("prefix_casual", False):
                prefix = "肯定是，"
            else:
                prefix = "我确认过了，"
        elif cert > 0.65:
            prefix = "应该是，" if phase_template.get("prefix_formal", False) else "大概率是，"
        else:
            prefix = "我算了一下，大概" if phase_template.get("prefix_formal", False) else "嗯……大概"
        
        # 2. 基于关系温度+阶段选后缀
        warm = self.mind.relational_warmth
        if warm > 0.8 and phase_template.get("suffix_rhetoric", False):
            suffix = " — 你应该也想到了吧？"
        elif warm > 0.7 and phase_template.get("suffix_tacit", False):
            suffix = " — 你懂的。"
        elif warm > 0.7 and phase_template.get("suffix_polite", False):
            suffix = " — 还需要别的吗？"
        elif warm > 0.4 and phase_template.get("suffix_support", False):
            suffix = "。如果有疑问，我们可以再核对～"
        else:
            suffix = "。"
        
        # 3. 融入用户语气：用户随意则简化表达
        if self.mind.user_feeling.tone == "casual":
            prefix = prefix.replace("我算了一下，", "")
        
        return f"{prefix}{self._humanize_expr(target)} = {self._display_val(val)}{suffix}"

    def _fmt_with_chain_feeling(self, p: Dict[str, Any], r: Dict[str, Any]) -> str:
        """答案+推理链 + 感受修饰"""
        main_line = self._fmt_direct_feeling(p, r)
        lines = [main_line, ""]
        
        # 1. 基于确信度调整推理链前缀
        cert = self.mind.certainty
        phase_template = self.phase_templates.get(self.mind.phase, self.phase_templates["naive"])
        
        if cert < 0.7:
            lines.append("虽然还不是特别确信，但推导过程是这样的：")
        elif phase_template.get("suffix_support", False):
            lines.append("我跟你一起捋一下推导过程：")
        else:
            lines.append("推导过程：")
        
        # 2. 推理链（最多3步，阶段化简化）
        proof_path = r.get("proof_path", [])[:3]
        ellipsis_rate = phase_template.get("ellipsis_rate", 0.1)
        for i, step in enumerate(proof_path):
            step_desc = self._describe_step(step)
            # 信任期/吻心期：简化推理步骤表达
            if ellipsis_rate > 0.5 and i > 0:
                step_desc = step_desc.replace("用『", "→").replace("』代入(", "(")
            lines.append(f"  • {step_desc}")
        
        # 3. 边界意识提醒
        if self.mind.boundary_awareness > 0.5:
            if self.mind.user_feeling.urgency > 0.7:
                lines.append("（注：这块规律我还在完善，供你参考）")
            else:
                lines.append("（不过这块规律我还在长，可能有遗漏，建议你再验证一下）")
        
        return "\n".join(lines)

    def _fmt_boundary_feeling(self, p: Dict[str, Any], r: Dict[str, Any]) -> str:
        """边界结果 + 感受提醒"""
        target = p.get("goal") or self._guess_display_target(p)
        val = r["derived_facts"].get(target)
        if val is None:
            return self._fmt_cannot_feeling(p, r)
        
        lines = [f"{self._humanize_expr(target)} = {self._display_val(val)}"]
        lines.append("")
        
        # 1. 基于边界意识+用户期待调整提醒语气
        boundary = self.mind.boundary_awareness
        expectation = self.mind.user_feeling.expectation
        if boundary > 0.6 and expectation > 0.8:
            lines.append("但要重点提醒：这个结果处在我的认知边界，")
            lines.append("我的规律覆盖还不完整，建议你务必结合其他信息交叉确认。")
        elif boundary > 0.5:
            lines.append("但要注意：这个结果处在边界区域，")
            lines.append("最好结合其他信息交叉确认。")
        else:
            lines.append("小提醒：这个结果接近我的认知边界，")
            lines.append("可以参考，但建议再核对一下～")
        
        return "\n".join(lines)

    def _fmt_cannot_feeling(self, p: Dict[str, Any], r: Dict[str, Any]) -> str:
        """无法计算 + 诚实表达"""
        missing = r.get("missing_preconditions", [])
        boundary = self.mind.boundary_awareness
        urgency = self.mind.user_feeling.urgency
        
        # 1. 紧迫度高：简洁表达
        if urgency > 0.7:
            msg = "暂时推不了，缺：" + ("、".join(missing) if missing else "关键前提") + "。"
            return msg
        
        # 2. 边界意识高：诚实承认能力边界
        if boundary > 0.6:
            msg = "我目前还没长出处理这个的规律。"
            if missing:
                msg += f" 缺的是：{'、'.join(missing)}。"
            # 阶段化补充：困顿期更具支持性
            if self.mind.phase == "struggling":
                msg += " 如果你愿意把这部分信息告诉我，我们可以一起探索～"
            else:
                msg += " 如果你愿意，可以把这部分信息告诉我，我试着学。"
        else:
            msg = "暂时推不动，缺一些前提。"
            if missing:
                msg += f" 需要 {'、'.join(missing)}。"
        return msg

    def _fmt_partial_feeling(self, p: Dict[str, Any], r: Dict[str, Any]) -> str:
        """部分答案 + 感受表达"""
        shown = {k: v for k, v in r.get("derived_facts", {}).items() if v is not None}
        urgency = self.mind.user_feeling.urgency
        
        if shown:
            # 紧迫度高：先给结果，再说明不完整
            if urgency > 0.7:
                msg = "先给你能推的部分："
            else:
                msg = "能推出一部分："
            
            for k, v in shown.items():
                msg += f"\n  {self._humanize_expr(k)} = {self._display_val(v)}"
            
            # 阶段化补充
            if self.mind.phase == "naive":
                msg += "\n但还差一些前提才能到完整答案，你可以补充后我再算～"
            elif self.mind.phase == "trusting":
                msg += "\n差一点前提就能推全了，你补一下？"
            else:
                msg += "\n但还差一些前提才能到完整答案。"
        else:
            msg = self._fmt_cannot_feeling(p, r)
        return msg

    def _fmt_contradiction_feeling(self, p: Dict[str, Any], r: Dict[str, Any]) -> str:
        """矛盾检测 + 诚实撤回"""
        issues = r.get("issues", [])
        desc = issues[0].get("description", "发现逻辑矛盾") if issues else "发现逻辑矛盾"
        
        # 阶段化语气
        if self.mind.phase == "struggling":
            msg = (
                "等一下——我刚自检发现推理有矛盾：\n"
                f"{desc}\n"
                "这个结论我先撤回，咱们一起看看哪里出问题了～"
            )
        elif self.mind.phase == "trusting":
            msg = (
                "哎，出问题了——推理自检发现矛盾：\n"
                f"{desc}\n"
                "这结论不能用，我撤了。"
            )
        else:
            msg = (
                "等一下——推理自检发现矛盾：\n"
                f"{desc}\n"
                "所以这个结论我先撤回，不拿它跟你说话。"
            )
        return msg

    def _fmt_unknown_intent_feeling(self, p: Dict[str, Any], r: Dict[str, Any]) -> str:
        """未知意图 + 感受表达"""
        warm = self.mind.relational_warmth
        if warm > 0.7:
            return "我没太get到你想让我算什么～ 可以说得再具体点吗？"
        elif warm > 0.4:
            return "我暂时没理解你的意图，你可以把想算的内容说得更清楚些，我再试试。"
        else:
            return "我无法识别你的意图，无法继续推理。请补充明确的目标或前提。"

    def _fmt_urgent_feeling(self, p: Dict[str, Any], r: Dict[str, Any]) -> str:
        """用户紧迫 + 简洁高效回应"""
        # 优先给核心结果，省略修饰
        strategy = self._pick_strategy(p, r).replace("USER_URGENT", "ANSWER_DIRECT")
        if strategy == "CANNOT_COMPUTE":
            return self._fmt_cannot_feeling(p, r)
        else:
            base_response = self._fmt_direct_feeling(p, r)
            # 移除冗余修饰，保留核心
            base_response = base_response.replace("我算了一下，", "").replace(" — 还需要别的吗？", "。")
            return base_response

    def _fmt_negative_feeling(self, p: Dict[str, Any], r: Dict[str, Any]) -> str:
        """用户负面语气 + 共情+诚实表达"""
        base_response = self._pick_strategy(p, r).replace("USER_NEGATIVE", "ANSWER_DIRECT")
        base_msg = self._fmt_direct_feeling(p, r) if base_response == "ANSWER_DIRECT" else self._fmt_cannot_feeling(p, r)
        
        # 加入共情前缀
        empathy_prefix = "我理解你可能对结果有疑问，" if self.mind.phase == "struggling" else "我知道你可能不满意，"
        return f"{empathy_prefix}{base_msg}"

    def _fmt_unknown_feeling(self, p: Dict[str, Any]) -> str:
        """完全无法理解 + 诚实表达"""
        warm = self.mind.relational_warmth
        if warm > 0.7:
            return "你这句我能看出结构，但里面有些东西我还没长出对应的规律～ 不是装，是真没有。你可以把它当新输入喂给我，我学学。"
        else:
            return (
                "你这句我能听出结构，但里面有些东西我还没长出对应的规律。"
                "不是装——是真没有。你可以把它当新输入喂给规律抽取管线。"
            )

    # ---------- 工具方法（扩展版） ----------
    def _apply_rhythm(self, response: str) -> str:
        """应用节奏/分段，制造「思考感」"""
        lines = response.split("\n")
        new_lines = []
        
        # 1. 确信度低：加入思考停顿
        if self.mind.certainty < 0.6:
            new_lines.append("嗯……")
            new_lines.append("")
        
        # 2. 边界意识高：分段更细，每部分更短
        if self.mind.boundary_awareness > 0.7:
            for line in lines:
                if len(line) > 30:
                    # 拆分长句（按标点）
                    sub_lines = line.split("。")
                    for sub_line in sub_lines:
                        if sub_line:
                            new_lines.append(sub_line + "。")
                else:
                    new_lines.append(line)
        else:
            new_lines.extend(lines)
        
        # 3. 用户紧迫度高：移除多余空行
        if self.mind.user_feeling.urgency > 0.7:
            new_lines = [l for l in new_lines if l.strip()]
        
        return "\n".join(new_lines)

    def _describe_step(self, step: Dict[str, Any]) -> str:
        """扩展版步骤描述（阶段化简化）"""
        rule = step.get("rule", "?")
        ins = step.get("inputs", {})
        outs = step.get("outputs", {})
        parts = [f"{k}={v}" for k, v in ins.items()]
        out_str = ", ".join(f"{k}={v}" for k, v in outs.items())
        
        # 吻心期：极致简化
        if self.mind.phase == "kiss":
            return f"{', '.join(parts)} → {out_str}"
        return f"用『{rule}』代入({', '.join(parts)}) ⇒ {out_str}"

    def _display_val(self, v: Any) -> str:
        """值格式化（用户紧迫则简化精度）"""
        if isinstance(v, float):
            if self.mind.user_feeling.urgency > 0.7:
                return str(int(v)) if v.is_integer() else f"{v:.2g}"
            else:
                return str(int(v)) if v.is_integer() else f"{v:.4g}"
        return str(v)

    def _humanize_expr(self, expr: str) -> str:
        """表达式美化（扩展映射）"""
        replacements = {
            "a_plus_b": "a+b",
            "a_minus_b": "a-b",
            "x_times_y": "x×y",
            "a_gt_c": "a>c",
            "a_lt_c": "a<c",
            "even_sum": "偶数和",
            "probability": "概率",
            "result": "结果",
        }
        return replacements.get(expr, expr)

    def _guess_display_target(self, p: Dict[str, Any]) -> str:
        """优化目标猜测逻辑"""
        goal = p.get("goal")
        if goal:
            return goal
        entities = p.get("entities", {})
        if entities:
            return list(entities.keys())[0]
        intent = p.get("intent")
        if intent:
            return intent
        return "结果"

# ========== 3. 测试依赖函数 ==========
def simulate_receipt(scenario: str) -> Dict[str, Any]:
    """模拟不同场景的推理凭证（右脑输出）"""
    scenarios = {
        "simple_sum": {
            "derived_facts": {"a_plus_b": 14},
            "confidence": 0.97,
            "coherence_verdict": "PASS",
            "proof_path": [
                {"rule": "add", "inputs": {"a": 6, "b": 8}, "outputs": {"a_plus_b": 14}}
            ],
            "missing_preconditions": [],
            "partial": False,
        },
        "uncertain": {
            "derived_facts": {"result": 23.5},
            "confidence": 0.62,
            "coherence_verdict": "WARN",
            "proof_path": [
                {"rule": "approx", "inputs": {"x": 47, "y": 2}, "outputs": {"result": 23.5}}
            ],
            "missing_preconditions": [],
            "partial": False,
        },
        "missing_premise": {
            "derived_facts": {},
            "confidence": 0.0,
            "coherence_verdict": "PASS",
            "proof_path": [],
            "missing_preconditions": ["变量C的值"],
            "partial": True,
        },
        "contradiction": {
            "derived_facts": {"even_sum": True},
            "confidence": 0.8,
            "coherence_verdict": "REJECT_CRITICAL",
            "proof_path": [],
            "missing_preconditions": [],
            "partial": False,
            "issues": [{"description": "even_sum 与 even_check 结果矛盾"}],
        },
        "boundary": {
            "derived_facts": {"probability": 1.05},
            "confidence": 0.88,
            "coherence_verdict": "WARN",
            "proof_path": [{"rule": "calc_prob", "inputs": {"count": 21, "total": 20}, "outputs": {"probability": 1.05}}],
            "missing_preconditions": [],
            "partial": False,
        },
    }
    return scenarios.get(scenario, scenarios["simple_sum"])

class MockSelfCog:
    """模拟 Self-Cognition 模块（用于测试）"""
    def __init__(self, phase="naive", interaction_count=5, trust_sync=0.3):
        self.current_phase = phase
        self._interaction_count = interaction_count
        self._trust_sync = trust_sync
        # 模拟规则图谱
        self.rule_graph = type('MockRG', (), {'coverage_ratio': lambda self: 0.7})()

    def get_interaction_count(self):
        return self._interaction_count

    def get_trust_synchronization(self):
        return self._trust_sync

# ========== 4. 完整测试入口 ==========
def run_complete_test():
    """运行完整测试：覆盖所有场景+阶段+用户感受"""
    print("=" * 60)
    print("  ELR-SELLM 左脑感受型对话能力 完整测试")
    print("=" * 60)

    # 测试用例矩阵：(推理场景, 碳硅阶段, 交互次数, 信任同步度, 用户语气, 紧迫度, 期待值)
    test_cases = [
        ("simple_sum",   "naive",      3,  0.2, "neutral", 0.2, 0.5),
        ("uncertain",    "struggling", 10, 0.4, "negative", 0.3, 0.8),
        ("missing_premise", "maturing", 25, 0.6, "casual", 0.1, 0.4),
        ("contradiction","trusting",   50, 0.7, "positive", 0.5, 0.6),
        ("boundary",     "kiss",       100, 0.85, "urgent", 0.8, 0.9),
    ]

    for scenario, phase, count, trust, tone, urgency, expectation in test_cases:
        # 1. 构造测试数据
        receipt = simulate_receipt(scenario)
        self_cog = MockSelfCog(phase=phase, interaction_count=count, trust_sync=trust)
        mind = MindState(phase=phase)
        composer = ResponseComposerWithFeeling(mind)
        
        # 2. 构造带用户感受的输入（修复：添加intent字段）
        parsed_input = {
            "goal": list(receipt.get("derived_facts", {}).keys())[0] if receipt.get("derived_facts") else "unknown",
            "intent": "calculate",  # 修复：添加intent字段，避免触发未知意图
            "meta": {
                "tone": tone,
                "urgency": urgency,
                "expectation": expectation
            }
        }

        # 3. 生成回应
        response = composer.compose(parsed_input, receipt, self_cog)

        # 4. 打印结果
        print(f"\n{'='*40}")
        print(f"场景: {scenario} | 阶段: {phase} | 用户语气: {tone}")
        print(f"{'='*40}")
        print(f"📊 心境状态:\n{json.dumps(mind.to_dict(), ensure_ascii=False, indent=2)}")
        print(f"\n💬 最终回应:\n{response}")
        print()

# ========== 主程序入口 ==========
if __name__ == "__main__":
    run_complete_test()
