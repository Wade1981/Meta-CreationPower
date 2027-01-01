"""
ELR-SELLM 碳硅协同控制器（开发版 core_dev）
负责：左脑右脑线程协同、流程调度、响应整合
遵循：碳硅协同对位法

与稳定版 core/carbon_silicon_controller.py 的差异：
- 导入 core_dev 开发版左右脑（含 CarbonSiliconController 适配器接口）
- 右脑深度任务失败时降级为仅返回左脑回应，不抛出异常
- Phase C++.3：思维对位融合（句子级去重 + 冲突检测 + 优先级标注）

Phase A（接口适配阶段）：左右脑当前为同步处理模型，
start()/stop() 仅做生命周期标志管理；真线程化在后续阶段实现。
"""
import re
import time

from elr_sellm.core_dev.left_brain import LeftBrain
from elr_sellm.core_dev.right_brain import RightBrain


# ============================================================
# Phase C++.3 思维对位融合工具函数（纯标准库）
# ============================================================

# 句子分割：中英文标点 + 换行
_SENT_SPLIT = re.compile(r'(?<=[。！？!?\.\n])\s*')

# 反义词对（立场冲突检测）
_ANTONYM_PAIRS = [
    ('是', '否'), ('对', '错'),
    ('可以', '不可以'), ('会', '不会'),
    ('有', '没有'), ('能', '不能'),
    ('应该', '不应该'),
    ('yes', 'no'), ('true', 'false'),
    ('good', 'bad'), ('high', 'low'),
]


def _split_sentences(text):
    """按中英文标点 + 换行分割句子，过滤空段。"""
    if not text:
        return []
    parts = _SENT_SPLIT.split(text.strip())
    return [p.strip() for p in parts if p and p.strip()]


def _tokenize(text):
    """
    简单分词（用于相似度与冲突检测）：
    - 英文单词（小写化）
    - 中文 bigram
    - 数字串
    """
    tokens = set()
    if not text:
        return tokens
    for w in re.findall(r'[a-z_][a-z0-9_]+', text.lower()):
        tokens.add(w)
    cn = re.findall(r'[\u4e00-\u9fff]', text)
    for i in range(len(cn) - 1):
        tokens.add(cn[i] + cn[i + 1])
    for n in re.findall(r'\d+(?:\.\d+)?', text):
        tokens.add(n)
    return tokens


def _jaccard_sim(s1, s2):
    """Jaccard 相似度（词集合交并比）。"""
    t1, t2 = _tokenize(s1), _tokenize(s2)
    if not t1 or not t2:
        return 0.0
    inter = len(t1 & t2)
    union = len(t1 | t2)
    return inter / union if union else 0.0


def _has_word(text, word):
    """简单词检测：英文用词边界，中文直接子串匹配。"""
    if not text or not word:
        return False
    if word.isascii():
        return bool(re.search(r'\b' + re.escape(word) + r'\b', text.lower()))
    return word in text


def _detect_conflicts(left_sents, right_sents):
    """
    检测左右脑之间的冲突：
    1. 数值冲突：同一主题（共享非数字 token）且数值集合存在交集但不同
    2. 立场冲突：成对反义词在左右同时出现

    返回冲突说明字符串列表。
    """
    conflicts = []

    # 数值冲突
    for ls in left_sents:
        l_nums = set(re.findall(r'\d+(?:\.\d+)?', ls))
        if not l_nums:
            continue
        l_tokens = _tokenize(ls) - l_nums
        if not l_tokens:
            continue
        for rs in right_sents:
            r_nums = set(re.findall(r'\d+(?:\.\d+)?', rs))
            if not r_nums:
                continue
            r_tokens = _tokenize(rs) - r_nums
            common = l_tokens & r_tokens
            if not common:
                continue
            # 同一主题且数值集合不同 → 明确分歧（无论数值是否字符交集）
            if l_nums != r_nums:
                conflicts.append(
                    f"数值差异：左{sorted(l_nums)} vs 右{sorted(r_nums)}"
                    f"（主题: {sorted(common)[:3]}）"
                )

    # 立场冲突（反义词对）
    for ls in left_sents:
        for rs in right_sents:
            for a, b in _ANTONYM_PAIRS:
                if _has_word(ls, a) and _has_word(rs, b):
                    conflicts.append(f"立场分歧：左「{a}」vs 右「{b}」")
                elif _has_word(ls, b) and _has_word(rs, a):
                    conflicts.append(f"立场分歧：左「{b}」vs 右「{a}」")

    return conflicts


class CarbonSiliconController:
    """
    碳硅协同控制器 - 对位法核心实现
    权责对位、思维对位、节奏对位
    """

    def __init__(self, knowledge_base=None, neural_memory=None, heart_domain=None):
        self.knowledge_base = knowledge_base
        self.neural_memory = neural_memory
        self.heart_domain = heart_domain

        # 初始化左右脑（适配器接口：均支持可选参构造）
        self.left_brain = LeftBrain(knowledge_base)
        self.right_brain = RightBrain(neural_memory, heart_domain)

        # 协作状态
        self.running = False
        self.conversation_history = []

        print("[碳硅协同控制器] 初始化完成（开发版 core_dev）")

    def start(self):
        """启动左右脑"""
        if not self.left_brain.started:
            self.left_brain.start()
        if not self.right_brain.started:
            self.right_brain.start()
        self.running = True
        print("[碳硅协同控制器] 左右脑已启动，对位法协同就绪")

    def stop(self):
        """停止左右脑"""
        self.left_brain.stop()
        self.right_brain.stop()
        self.running = False
        print("[碳硅协同控制器] 左右脑已停止")

    def process_query(self, user_input, mode='partner'):
        """
        完整的碳硅协同处理流程
        1. 左脑快速回应（即时回应 + 需求分级）
        2. 判断是否需要右脑深度思考
        3. 如果需要，右脑进行深度思考
        4. 整合左右脑输出

        Args:
            user_input: 用户原始输入
            mode: 对话模式 partner/work/learning/resonance
                  partner 模式最高 medium（快应），work/learning/resonance
                  可达 deep/deliverable（触发右脑深度思考）
        """
        start_time = time.time()

        # 阶段1：左脑即时回应（快速反应）
        print("\n" + "=" * 70)
        print(f"[左脑即时回应]（模式: {mode}）")
        print("=" * 70)
        self.left_brain.submit_query(user_input)
        left_response = self.left_brain.get_response(timeout=5, current_mode=mode)

        if not left_response:
            # 如果左脑没有回应，返回默认
            return {
                'quick_response': "收到！让我思考一下...",
                'deep_delivery': None,
                'integrated_response': "收到！让我思考一下...",
                'elapsed_time': time.time() - start_time
            }

        # 显示左脑回应
        print(f"\n{left_response['content']}")

        # 判断是否需要右脑深度思考
        need_deep_thinking = left_response.get('need_deep_thinking', True)
        if not need_deep_thinking:
            print("\n[右脑] 不需要深度思考，流程结束")
            return {
                'quick_response': left_response['content'],
                'deep_delivery': None,
                'integrated_response': left_response['content'],
                'elapsed_time': time.time() - start_time
            }

        # 阶段2：右脑深度思考
        print("\n" + "=" * 70)
        print("[右脑深度思考]")
        print("=" * 70)
        print("正在进行深度思考，请稍候...")

        deep_delivery = None
        task_ok = self.right_brain.submit_deep_task(user_input, left_response)
        if task_ok:
            deep_delivery = self.right_brain.get_deep_delivery(timeout=30)

        if not deep_delivery:
            # 右脑深度任务失败：降级为仅返回左脑回应，不中断流程
            print("[右脑] 深度思考未能完成，降级返回左脑回应")
            return {
                'quick_response': left_response['content'],
                'deep_delivery': None,
                'integrated_response': left_response['content'],
                'elapsed_time': time.time() - start_time
            }

        # 阶段3：整合左右脑输出
        integrated_response = self._integrate_responses(left_response, deep_delivery)

        # 记录对话
        self.conversation_history.append({
            'input': user_input,
            'left_response': left_response,
            'deep_delivery': deep_delivery,
            'integrated_response': integrated_response,
            'timestamp': time.time()
        })

        total_time = time.time() - start_time
        return {
            'quick_response': left_response['content'],
            'deep_delivery': deep_delivery,
            'integrated_response': integrated_response,
            'elapsed_time': total_time
        }

    def _integrate_responses(self, left_response, deep_delivery):
        """
        整合左右脑的输出（Phase C++.3 思维对位融合）
        - 句子级去重：Jaccard 相似度 ≥ 0.7 视为重复，左脑该句被剔除
        - 冲突检测：数值差异 + 立场反义词
        - 优先级标注：段级标签 [左脑快应] / [右脑深度]，左在前右在后

        输出格式（保留原文段落完整性，便于上层 in 断言）：
            [左脑快应]
            {左脑非重复句}

            [右脑深度]
            {右脑原文}

            [分歧] ...（如有冲突）

            [融合] 去重=N 冲突=M
        """
        left_content = (left_response.get('content') or '').strip()
        right_content = (deep_delivery.get('content') or '').strip() if deep_delivery else ''

        # 边界：单边缺失时直接返回另一边
        if not right_content:
            return left_content
        if not left_content:
            return right_content

        left_sents = _split_sentences(left_content)
        right_sents = _split_sentences(right_content)

        # 去重：左脑句子若与右脑任一句子 Jaccard ≥ 0.7，跳过左脑该句
        dedup_count = 0
        kept_left_sents = []
        for ls in left_sents:
            is_dup = any(_jaccard_sim(ls, rs) >= 0.7 for rs in right_sents)
            if is_dup:
                dedup_count += 1
            else:
                kept_left_sents.append(ls)
        # 若左脑无句子被去重，保留原文段（不重组，便于上层 in 断言）
        if dedup_count == 0:
            kept_left = left_content
        else:
            kept_left = '\n'.join(kept_left_sents)

        # 冲突检测
        conflicts = _detect_conflicts(left_sents, right_sents)

        # 段落拼接：段级标签保留原文段落完整性
        parts = []
        if kept_left:
            parts.append(f"[左脑快应]\n{kept_left}")
        if right_sents:
            parts.append(f"[右脑深度]\n{right_content}")
        integrated = '\n\n'.join(parts)

        # 冲突说明
        if conflicts:
            conflict_notes = '\n'.join(f"[分歧] {c}" for c in conflicts)
            integrated = f"{integrated}\n\n{conflict_notes}"

        # 元信息行（紧凑、可解析、可被测试断言）
        meta = f"[融合] 去重={dedup_count} 冲突={len(conflicts)}"
        integrated = f"{integrated}\n\n{meta}"

        return integrated

    def display_thinking_process(self, deep_delivery):
        """显示右脑思考过程"""
        if not deep_delivery:
            return

        print("\n" + "=" * 70)
        print("[思考过程可视化]")
        print("=" * 70)

        thinking_steps = deep_delivery.get('thinking_steps', [])
        for i, step in enumerate(thinking_steps, 1):
            print(f"\n步骤 {i}/{len(thinking_steps)}: {step['name']}")
            print(f"  {step['description']}")

    def display_final_result(self, result):
        """显示最终结果"""
        print("\n" + "=" * 70)
        print("[最终回应]")
        print("=" * 70)
        print(f"\n{result['integrated_response']}")

        if result['deep_delivery']:
            print(f"\n[深度思考] 耗时: {result['deep_delivery'].get('elapsed_time', 0):.2f} 秒")

        print(f"\n[总耗时] {result['elapsed_time']:.2f} 秒")

    def __enter__(self):
        """上下文管理 - 启动"""
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """上下文管理 - 停止"""
        self.stop()
