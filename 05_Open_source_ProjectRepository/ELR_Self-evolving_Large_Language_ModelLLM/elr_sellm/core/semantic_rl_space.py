"""
ELR-SELLM 语义强化学习空间
基于马尔可夫决策过程（MDP）的完整强化学习框架

设计约束：8GB内存、纯CPU、零外部依赖
学习算法：表格Q-learning + 经验回放
核心公式：Q(s,a) ← Q(s,a) + α[r + γ·max(Q(s',a')) - Q(s,a)]

五层架构映射：
  Layer 1 语义孵化层 → 动作空间扩展（外部锚点→新动作）
  Layer 2 内源语义生长层 → Q-learning策略学习
  Layer 3 内源推理与表达层 → 策略执行
  Layer 4 断奶监视器 → 奖励塑形+阶段转移
  Layer 5 碳硅光阴联动层 → ε衰减调度
"""

import random
import time
import hashlib
from collections import deque, defaultdict
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple
from enum import Enum


# ==================== 枚举定义 ====================

class SemanticAction(Enum):
    """语义动作空间 - 智能体可执行的所有动作"""
    EXPLORE_EXTERNAL = "explore_external"     # 探索：调用外部引擎获取新锚点
    EXPLOIT_INTERNAL = "exploit_internal"      # 利用：使用内源语义映射表
    REGISTER_NEW_WORD = "register_new_word"    # 注册：将新词-操作映射加入映射表
    ADJUST_CONFIDENCE_UP = "adjust_up"         # 调整：提升某词置信度(+0.1)
    ADJUST_CONFIDENCE_DOWN = "adjust_down"     # 调整：降低某词置信度(-0.05)
    PROPAGATE_NEIGHBORHOOD = "propagate"        # 传播：向邻域词传播置信度
    REJECT = "reject"                           # 拒绝：诚实告知"我还没学会"


class WeaningStage(Enum):
    """断奶阶段 - 对应MDP的宏观状态"""
    FULL_EXTERNAL = "full_external"    # 完全依赖外部
    HYBRID = "hybrid"                   # 混合模式
    PURE_INTERNAL = "pure_internal"    # 纯内源运行


# ==================== 数据结构 ====================

@dataclass
class SemanticEntry:
    """语义映射表条目 - 同时作为Q-value载体"""
    word: str
    operation: str               # 映射的操作（如 "add", "compare"）
    confidence: float            # 置信度 = Q-value的语义化表示
    source: str = "seed"         # seed / external / learned
    verification_count: int = 0  # 被成功验证的次数
    status: str = "seed"         # seed / growing / solidified / forgotten
    last_verified: float = field(default_factory=time.time)


@dataclass
class SemanticState:
    """
    语义状态 - MDP的状态空间表示
    
    状态由以下维度的哈希组合而成：
    - 语义映射表覆盖率（分桶）
    - 平均置信度（分桶）
    - 断奶阶段
    - 最近交互的成败率
    """
    coverage_bucket: int       # 覆盖率分桶 [0-9]，每10%一桶
    avg_confidence_bucket: int # 平均置信度分桶 [0-9]
    weaning_stage: str         # 断奶阶段
    success_rate_bucket: int   # 最近成功率分桶 [0-9]
    
    def to_hash(self) -> str:
        """将状态转为哈希键（用于Q-table查找）"""
        key = f"{self.coverage_bucket}_{self.avg_confidence_bucket}_{self.weaning_stage}_{self.success_rate_bucket}"
        return hashlib.md5(key.encode()).hexdigest()[:16]
    
    def to_dict(self) -> dict:
        return {
            "coverage_bucket": self.coverage_bucket,
            "avg_confidence_bucket": self.avg_confidence_bucket,
            "weaning_stage": self.weaning_stage,
            "success_rate_bucket": self.success_rate_bucket
        }


@dataclass
class Experience:
    """经验回放条目 - (s, a, r, s', done)"""
    state_hash: str
    action: str
    reward: float
    next_state_hash: str
    done: bool
    timestamp: float = field(default_factory=time.time)
    
    # 上下文信息（用于调试和审计）
    utterance: str = ""
    word: str = ""
    detail: str = ""


# ==================== 奖励函数 ====================

class RewardFunction:
    """
    奖励函数 - 定义强化学习的奖励信号
    
    奖励设计原则：
    1. 即时奖励：兑现成功/失败
    2. 探索成本：调用外部引擎有成本
    3. 成长奖励：新词注册和验证有额外奖励
    4. 阶段奖励：断奶里程碑有大奖
    5. 惩罚信号：沉默和错误修正有轻微惩罚
    """
    
    # 奖励常量
    REWARD_SUCCESS = 1.0           # 成功兑现
    REWARD_FAILURE = -0.5         # 兑现失败
    REWARD_EXPLORE_COST = -0.1     # 探索成本
    REWORD_NEW_WORD_VERIFIED = 0.3 # 新词验证成功
    REWARD_WEANING_MILESTONE = 0.5 # 断奶阶段提升
    REWARD_SILENCE = -0.05        # 用户沉默（未反馈）
    REWARD_REJECT_HONEST = 0.1    # 诚实拒绝（正确认识边界）
    REWARD_PROPAGATE = 0.05       # 邻域传播成功
    
    def compute_reward(self, action: str, success: bool,
                       is_new_word: bool = False,
                       weaning_transition: bool = False,
                       user_silent: bool = False,
                       honest_reject: bool = False) -> float:
        """
        计算单步奖励
        
        Args:
            action: 执行的动作
            success: 是否成功兑现
            is_new_word: 是否是新注册并验证的词
            weaning_transition: 是否触发了断奶阶段转移
            user_silent: 用户是否沉默（未反馈）
            honest_reject: 是否是诚实拒绝（正确认识边界）
        
        Returns:
            float: 综合奖励值
        """
        reward = 0.0
        
        # 动作基础成本
        if action == SemanticAction.EXPLORE_EXTERNAL.value:
            reward += self.REWARD_EXPLORE_COST
        elif action == SemanticAction.EXPLOIT_INTERNAL.value:
            pass  # 利用无额外成本
        elif action == SemanticAction.REJECT.value:
            if honest_reject:
                reward += self.REWARD_REJECT_HONEST
        
        # 兑现结果
        if user_silent:
            reward += self.REWARD_SILENCE
        elif success:
            reward += self.REWARD_SUCCESS
        else:
            reward += self.REWARD_FAILURE
        
        # 新词验证奖励
        if is_new_word and success:
            reward += self.REWORD_NEW_WORD_VERIFIED
        
        # 断奶阶段转移大奖
        if weaning_transition:
            reward += self.REWARD_WEANING_MILESTONE
        
        return round(reward, 4)


# ==================== Q-Learning 智能体 ====================

class SemanticQLearningAgent:
    """
    语义Q-Learning智能体
    
    使用表格Q-learning，无需神经网络，适合CPU运行
    
    核心公式：
        Q(s,a) ← Q(s,a) + α[r + γ·max(Q(s',a')) - Q(s,a)]
    
    超参数：
        α (learning_rate): 学习率，控制更新步长
        γ (discount_factor): 折扣因子，控制未来奖励权重
        ε (epsilon): 探索率，控制探索vs利用的平衡
    """
    
    def __init__(self,
                 learning_rate: float = 0.1,
                 discount_factor: float = 0.95,
                 epsilon: float = 1.0,
                 epsilon_min: float = 0.05,
                 epsilon_decay: float = 0.995,
                 replay_buffer_size: int = 1000,
                 batch_size: int = 32):
        """
        Args:
            learning_rate: 学习率α
            discount_factor: 折扣因子γ
            epsilon: 初始探索率ε
            epsilon_min: 最小探索率
            epsilon_decay: ε衰减率（每次交互后乘以此值）
            replay_buffer_size: 经验回放缓冲区大小
            batch_size: 每次从缓冲区采样的批量大小
        """
        self.alpha = learning_rate
        self.gamma = discount_factor
        self.epsilon = epsilon
        self.epsilon_min = epsilon_min
        self.epsilon_decay = epsilon_decay
        self.batch_size = batch_size
        
        # Q-table: {state_hash: {action_name: Q_value}}
        self.q_table: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
        
        # 经验回放缓冲区
        self.replay_buffer: deque = deque(maxlen=replay_buffer_size)
        
        # 统计信息
        self.total_steps = 0
        self.total_updates = 0
        self.exploration_count = 0
        self.exploitation_count = 0
    
    def select_action(self, state_hash: str, available_actions: List[str],
                      force_exploit: bool = False) -> str:
        """
        ε-greedy策略选择动作
        
        Args:
            state_hash: 当前状态的哈希键
            available_actions: 当前可用动作列表
            force_exploit: 是否强制利用（断奶测试时使用）
        
        Returns:
            str: 选择的动作名称
        """
        if not available_actions:
            return SemanticAction.REJECT.value
        
        # ε-greedy: 以ε概率随机探索
        if not force_exploit and random.random() < self.epsilon:
            self.exploration_count += 1
            return random.choice(available_actions)
        
        # 利用: 选择Q值最大的动作
        self.exploitation_count += 1
        state_q = self.q_table.get(state_hash, {})
        
        if not state_q:
            # Q-table中没有该状态的记录，随机选择
            return random.choice(available_actions)
        
        # 从可用动作中选Q值最大的
        best_action = None
        best_q = float('-inf')
        for action in available_actions:
            q_val = state_q.get(action, 0.0)
            if q_val > best_q:
                best_q = q_val
                best_action = action
        
        return best_action or random.choice(available_actions)
    
    def store_experience(self, state_hash: str, action: str,
                         reward: float, next_state_hash: str,
                         done: bool, **context):
        """存储经验到回放缓冲区"""
        exp = Experience(
            state_hash=state_hash,
            action=action,
            reward=reward,
            next_state_hash=next_state_hash,
            done=done,
            utterance=context.get('utterance', ''),
            word=context.get('word', ''),
            detail=context.get('detail', '')
        )
        self.replay_buffer.append(exp)
        self.total_steps += 1
        
        # ε衰减
        if self.epsilon > self.epsilon_min:
            self.epsilon *= self.epsilon_decay
    
    def learn(self, batch_size: int = None):
        """
        从经验回放中学习 - 批量更新Q-table
        
        Q(s,a) ← Q(s,a) + α[r + γ·max(Q(s',a')) - Q(s,a)]
        """
        bs = batch_size or self.batch_size
        
        if len(self.replay_buffer) < bs:
            return  # 缓冲区不足，跳过学习
        
        # 随机采样批量经验
        batch = random.sample(self.replay_buffer, bs)
        
        for exp in batch:
            current_q = self.q_table[exp.state_hash].get(exp.action, 0.0)
            
            if exp.done:
                # 终止状态：目标Q值就是奖励
                target = exp.reward
            else:
                # 非终止状态：目标Q值 = r + γ·max(Q(s',a'))
                next_q_values = self.q_table.get(exp.next_state_hash, {})
                max_next_q = max(next_q_values.values()) if next_q_values else 0.0
                target = exp.reward + self.gamma * max_next_q
            
            # Q值更新
            new_q = current_q + self.alpha * (target - current_q)
            self.q_table[exp.state_hash][exp.action] = round(new_q, 6)
            self.total_updates += 1
    
    def learn_single(self, state_hash: str, action: str,
                     reward: float, next_state_hash: str, done: bool):
        """
        单步在线学习（不等批量，立即更新）
        适用于孵化期需要快速学习的场景
        """
        current_q = self.q_table[state_hash].get(action, 0.0)
        
        if done:
            target = reward
        else:
            next_q_values = self.q_table.get(next_state_hash, {})
            max_next_q = max(next_q_values.values()) if next_q_values else 0.0
            target = reward + self.gamma * max_next_q
        
        new_q = current_q + self.alpha * (target - current_q)
        self.q_table[state_hash][action] = round(new_q, 6)
        self.total_updates += 1
    
    def get_q_value(self, state_hash: str, action: str) -> float:
        """获取某个状态-动作的Q值"""
        return self.q_table.get(state_hash, {}).get(action, 0.0)
    
    def get_state_value(self, state_hash: str) -> float:
        """获取状态价值 V(s) = max_a Q(s,a)"""
        q_values = self.q_table.get(state_hash, {})
        return max(q_values.values()) if q_values else 0.0
    
    def get_epsilon(self) -> float:
        """获取当前探索率"""
        return self.epsilon
    
    def get_stats(self) -> dict:
        """获取智能体统计信息"""
        total_actions = self.exploration_count + self.exploitation_count
        exploration_rate = self.exploration_count / max(total_actions, 1)
        return {
            "total_steps": self.total_steps,
            "total_updates": self.total_updates,
            "exploration_count": self.exploration_count,
            "exploitation_count": self.exploitation_count,
            "exploration_rate": round(exploration_rate, 4),
            "current_epsilon": round(self.epsilon, 4),
            "q_table_size": len(self.q_table),
            "replay_buffer_size": len(self.replay_buffer)
        }
    
    def decay_epsilon(self):
        """手动衰减ε（用于碳硅光阴联动层按阶段调度）"""
        if self.epsilon > self.epsilon_min:
            self.epsilon = max(self.epsilon_min, self.epsilon * self.epsilon_decay)


# ==================== 环境接口 ====================

class SemanticEnvironment:
    """
    语义强化学习环境
    
    作为MDP的环境，负责：
    1. 状态观测：从语义映射表和交互历史中生成状态
    2. 动作执行：执行智能体选择的动作
    3. 奖励计算：根据执行结果计算奖励
    4. 状态转移：更新环境状态
    
    这是连接Q-Learning智能体和语义建构引擎的桥梁。
    """
    
    def __init__(self, reward_fn: RewardFunction = None):
        self.reward_fn = reward_fn or RewardFunction()
        
        # 语义映射表（环境的核心状态载体）
        self.semantic_map: Dict[str, SemanticEntry] = {}
        
        # 交互历史（用于状态计算）
        self.recent_results: deque = deque(maxlen=100)  # 最近100次交互结果
        
        # 当前断奶阶段
        self.weaning_stage = WeaningStage.FULL_EXTERNAL.value
        
        # 初始化种子语义
        self._init_seed_semantics()
    
    def _init_seed_semantics(self):
        """初始化种子语义映射表（约50个核心词）"""
        seeds = {
            # 算术操作
            "加": ("add", 0.99), "减": ("subtract", 0.99),
            "乘": ("multiply", 0.99), "除": ("divide", 0.95),
            "等于": ("equal", 0.99), "大于": ("greater_than", 0.95),
            "小于": ("less_than", 0.95), "加上": ("add", 0.90),
            "减去": ("subtract", 0.90),
            
            # 逻辑操作
            "如果": ("if", 0.95), "那么": ("then", 0.90),
            "否则": ("else", 0.90), "并且": ("and", 0.90),
            "或者": ("or", 0.85), "不是": ("not", 0.85),
            
            # 量词
            "所有": ("forall", 0.90), "存在": ("exists", 0.85),
            "每个": ("each", 0.85), "有些": ("some", 0.80),
            
            # 指令
            "请": ("request", 0.85), "帮": ("help", 0.85),
            "算": ("calculate", 0.90), "求": ("solve", 0.85),
            "比较": ("compare", 0.85),
            
            # 关系
            "属于": ("belong", 0.80), "包含": ("contain", 0.80),
            "位于": ("locate", 0.75),
            
            # 赋值
            "是": ("assign", 0.90), "设为": ("set", 0.85),
            "定义": ("define", 0.80),
        }
        
        for word, (operation, confidence) in seeds.items():
            self.semantic_map[word] = SemanticEntry(
                word=word, operation=operation,
                confidence=confidence, source="seed",
                verification_count=10, status="solidified"
            )
    
    def observe_state(self) -> SemanticState:
        """
        观测当前环境状态
        
        将连续的状态空间离散化为分桶，便于表格Q-learning处理
        """
        # 计算覆盖率
        total_words = len(self.semantic_map)
        if total_words == 0:
            coverage = 0.0
            avg_confidence = 0.0
        else:
            # 覆盖率 = 有映射的词数 / (有映射 + 未解析的历史词数)
            # 简化：用平均置信度作为覆盖率代理
            confidences = [e.confidence for e in self.semantic_map.values()]
            avg_confidence = sum(confidences) / len(confidences)
            coverage = len([c for c in confidences if c > 0.5]) / total_words
        
        # 计算最近成功率
        if self.recent_results:
            success_count = sum(1 for r in self.recent_results if r)
            success_rate = success_count / len(self.recent_results)
        else:
            success_rate = 0.0
        
        # 分桶（每10%一桶，0-9）
        coverage_bucket = min(int(coverage * 10), 9)
        avg_confidence_bucket = min(int(avg_confidence * 10), 9)
        success_rate_bucket = min(int(success_rate * 10), 9)
        
        return SemanticState(
            coverage_bucket=coverage_bucket,
            avg_confidence_bucket=avg_confidence_bucket,
            weaning_stage=self.weaning_stage,
            success_rate_bucket=success_rate_bucket
        )
    
    def get_available_actions(self, utterance: str, 
                              internal_confidence: float,
                              weaning_mode: bool) -> List[str]:
        """
        根据当前情况获取可用动作列表
        
        Args:
            utterance: 用户输入
            internal_confidence: 内源理解置信度
            weaning_mode: 是否处于断奶模式
        
        Returns:
            可用动作名称列表
        """
        actions = []
        
        # 断奶模式下不提供外部探索
        if not weaning_mode:
            actions.append(SemanticAction.EXPLORE_EXTERNAL.value)
        
        # 内源利用始终可用
        actions.append(SemanticAction.EXPLOIT_INTERNAL.value)
        
        # 检查是否有新词可以注册
        from .token_system import ELR_Tokenizer
        tokenizer = ELR_Tokenizer()
        tokens = tokenizer._preprocess(utterance)
        for token in tokens:
            if token not in self.semantic_map and len(token) > 0:
                actions.append(SemanticAction.REGISTER_NEW_WORD.value)
                break  # 只需提示一次
        
        # 置信度调整
        if internal_confidence > 0.7:
            actions.append(SemanticAction.ADJUST_CONFIDENCE_UP.value)
        else:
            actions.append(SemanticAction.ADJUST_CONFIDENCE_DOWN.value)
        
        # 邻域传播（当有高置信度词时）
        has_high_conf = any(e.confidence > 0.8 for e in self.semantic_map.values())
        if has_high_conf:
            actions.append(SemanticAction.PROPAGATE_NEIGHBORHOOD.value)
        
        # 诚实拒绝（始终可用）
        actions.append(SemanticAction.REJECT.value)
        
        return actions
    
    def record_result(self, success: bool):
        """记录交互结果（用于状态计算）"""
        self.recent_results.append(success)
    
    def update_confidence(self, word: str, delta: float):
        """更新某词的置信度（=Q值的语义化更新）"""
        if word in self.semantic_map:
            entry = self.semantic_map[word]
            entry.confidence = max(0.0, min(1.0, entry.confidence + delta))
            entry.last_verified = time.time()
            
            # 状态流转
            if entry.confidence > 0.8 and entry.verification_count >= 5:
                entry.status = "solidified"
            elif entry.confidence > 0.5:
                entry.status = "growing"
            elif entry.confidence < 0.1:
                entry.status = "forgotten"
    
    def register_word(self, word: str, operation: str, 
                      confidence: float = 0.3, source: str = "external"):
        """注册新词到语义映射表"""
        if word not in self.semantic_map:
            self.semantic_map[word] = SemanticEntry(
                word=word, operation=operation,
                confidence=confidence, source=source,
                verification_count=0, status="seed"
            )
            return True
        return False  # 已存在
    
    def increment_verification(self, word: str):
        """增加验证次数"""
        if word in self.semantic_map:
            self.semantic_map[word].verification_count += 1
    
    def get_coverage(self) -> float:
        """获取当前内源覆盖率"""
        if not self.semantic_map:
            return 0.0
        high_conf = sum(1 for e in self.semantic_map.values() if e.confidence > 0.5)
        return high_conf / len(self.semantic_map)
    
    def get_success_rate(self) -> float:
        """获取最近成功率"""
        if not self.recent_results:
            return 0.0
        return sum(1 for r in self.recent_results if r) / len(self.recent_results)
    
    def set_weaning_stage(self, stage: str):
        """设置断奶阶段"""
        self.weaning_stage = stage
    
    def get_word_confidence(self, word: str) -> float:
        """获取某词的置信度"""
        entry = self.semantic_map.get(word)
        return entry.confidence if entry else 0.0
    
    def export_state_snapshot(self) -> dict:
        """导出当前状态快照（供可携带摘要使用）"""
        return {
            "total_words": len(self.semantic_map),
            "coverage": self.get_coverage(),
            "avg_confidence": sum(e.confidence for e in self.semantic_map.values()) / max(len(self.semantic_map), 1),
            "success_rate": self.get_success_rate(),
            "weaning_stage": self.weaning_stage,
            "word_count_by_status": {
                status: sum(1 for e in self.semantic_map.values() if e.status == status)
                for status in ["seed", "growing", "solidified", "forgotten"]
            }
        }


# ==================== 碳硅光阴ε调度器 ====================

class PhaseEpsilonScheduler:
    """
    碳硅光阴联动层 - ε衰减调度器
    
    根据碳硅协同阶段调整探索率ε：
    - 天真期：ε=0.9（高度探索，大量依赖外部）
    - 困顿期：ε=0.6（平衡探索与利用）
    - 成熟期：ε=0.3（主要利用，少量探索）
    - 信任期：ε=0.1（几乎纯利用）
    - 吻心期：ε=0.05（最小探索，深度默契）
    """
    
    PHASE_EPSILON = {
        "naive": 0.9,
        "struggling": 0.6,
        "maturing": 0.3,
        "trusting": 0.1,
        "kiss": 0.05
    }
    
    def __init__(self, agent: SemanticQLearningAgent):
        self.agent = agent
        self.current_phase = "naive"
    
    def set_phase(self, phase: str):
        """设置碳硅协同阶段，调整ε"""
        if phase in self.PHASE_EPSILON:
            self.current_phase = phase
            self.agent.epsilon = self.PHASE_EPSILON[phase]
    
    def get_phase(self) -> str:
        return self.current_phase
    
    def get_phase_epsilon(self) -> float:
        return self.agent.epsilon
