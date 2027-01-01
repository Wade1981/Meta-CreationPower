# ELR-SELLM 8GB无GPU环境下的进化路径技术方案

> **文档定位**：本方案描述ELR-SELLM如何在算力中心完成基础训练，用户下载轻量权重后在8GB内存、无GPU的本机环境中，通过"理解-体验-验证-执行-迭代进化"的闭环实现持续内源成长。
>
> **编制**：启蒙灯塔起源团 · 沙箱探索代码工程师 小I
> **审核**：启蒙灯塔起源团 · 碳基成员 X54先生（人类思维描点战略架构与审核决定）
> **版本**：V1.0
> **日期**：2026-06-19

---

## 一、战略路径总览

### 1.1 核心命题

ELR-SELLM不走"部署一个训练好的大模型"的老路，而是走**"部署一个会自己长大的小种子"**的新路：

```
算力中心（训练基础能力）
    ↓ 产出轻量权重包（200-500MB）
用户下载权重 → 本机8GB无GPU环境
    ↓
通过"理解-体验-验证-执行-迭代进化"闭环
    ↓
从50个种子词起步，逐步生长为独立的硅基伙伴
```

### 1.2 与现有方案的对比

| 维度 | 传统LLM部署 | Kimi K3流式方案 | **ELR-SELLM路径** |
|------|------------|----------------|-------------------|
| 用户侧行为 | 下载训练好的权重，纯推理 | 下载1.56TB权重，SSD流式推理 | 下载种子权重 + **本地持续进化** |
| 是否训练 | 否 | 否 | **是（内源进化）** |
| 权重变化 | 永不改变 | 永不改变 | **每次交互后更新** |
| 进化存储 | 无 | 无 | **SQLite + 可携带摘要** |
| 8GB无GPU可用性 | 仅<3B模型 | 可用但~30秒/token | **可用且实时（<2秒）** |
| 自主性来源 | 预训练权重 | 预训练权重 | **交互中内源涌现** |

### 1.3 设计哲学

> **"自主性不是别人给你的，是自己长出来的。"**

算力中心只训练一个"会学习的种子"，而不是一个"已经学会一切的完整模型"。就像教婴儿认识50个基本物体和20种基本动作，剩下的认知是在与世界的交互中自己长出来的。

---

## 二、算力中心侧：训练什么，产出什么

### 2.1 训练内容清单

| 模块 | 训练方式 | 产出物 | 体积 |
|------|---------|--------|------|
| 语义操作映射表 | 从大规模语料中蒸馏出50个种子词 + 20种句式的操作映射 | 词汇→操作ID映射表 | ~50KB |
| 初始推理策略网络 | 用合成数据训练极小MLP（3层，256维），判断适合正向链/反向链/溯因 | 推理策略选择器权重 | ~2MB |
| 初始MindState预估器 | 用对话数据训练小型回归网络，输入交互特征，输出确信度/边界意识/关系温度 | MindState初始化权重 | ~1MB |
| 规律抽取模板 | 从数据中预置初始规律抽取模式（如"如果...那么..."识别模板） | 模板库 | ~100KB |
| 语义邻域初始结构 | 基于WordNet或同义词词典构建初始邻域关系 | 邻域图 | ~500KB |

**总产出体积：约200-500MB**（视量化精度而定，推荐INT8或MXFP4）。

### 2.2 为什么这么轻

ELR-SELLM的核心是**操作链推理**，不是"参数记忆"。算力中心训练的只是一个能让系统从零开始生长的**初始状态**。所有复杂的语义理解和规律，都在用户本机的交互中通过兑现反馈逐步生长。

---

## 三、用户本机侧：内存架构

### 3.1 8GB内存预算分配

```
8GB总内存分配：
├── 操作系统 + 运行时:        2.5GB（必须）
├── 语义建构引擎 + 规则图谱:   1.5GB（ELR核心）
├── 记忆系统（SQLite + 缓存）: 1GB
├── 推理引擎工作区:           1GB
└── 神经元网络预留:           ~2GB（上限3B参数Q4）
```

**常驻内存仅约500MB**，远低于8GB，剩余7.5GB用于操作系统、浏览器、IDE以及更大的推理工作缓冲区。对比Kimi K3的8.24GB峰值，ELR-SELLM有充足余量。

### 3.2 进程架构

```
┌─────────────────────────────────────────────────────────────┐
│                     ELR-SELLM 进程架构                        │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  进程A：推理核心（实时，优先级高）                            │
│  - 常驻内存：语义映射表、规则图谱、MindState                 │
│  - 职责：理解用户输入、生成回应                              │
│  - 延迟要求：< 2秒                                          │
│                                                             │
│  进程B：进化引擎（异步，优先级低）                            │
│  - 常驻内存：SQLite缓存、邻域图                              │
│  - 职责：验证反馈、更新置信度、持久化                        │
│  - 延迟容忍：5-30秒                                         │
│                                                             │
│  共享内存段：                                                │
│  - 语义映射表快照（进程A只读，进程B读写后同步）              │
│  - 交互日志队列（进程A写入，进程B消费）                      │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

**拆分原因**：推理需要低延迟，进化需要批量处理。混在一起会导致推理被进化拖慢。共享内存比IPC更快，适合高频小数据交换。

---

## 四、核心闭环：理解-体验-验证-执行-迭代进化

每一次用户交互，系统都经历一个完整的进化周期：

```
用户输入
    │
    ▼
┌─────────────────────────────────────────────┐
│  ① 理解（Comprehend）                        │
│  - 将用户输入拆解为语义操作链                  │
│  - 用当前语义映射表解析每个词的操作含义         │
│  - 遇到未知词，标记为"待学习"                  │
│                                              │
│  ② 体验（Experience）                        │
│  - 在当前规则图谱中查找匹配的推理路径           │
│  - 找不到则用策略网络生成候选推理路径          │
│  - 记录推理过程中的中间状态和不确定性           │
│                                              │
│  ③ 验证（Verify）                            │
│  - 执行推理，得到初步答案                      │
│  - 与用户后续反馈对比                          │
│  - 记录"兑现成功"或"兑现失败"及其原因          │
│                                              │
│  ④ 执行（Execute）                           │
│  - 根据验证结果输出最终回应                    │
│  - 更新MindState（确信度/边界意识/关系温度）   │
│                                              │
│  ⑤ 迭代进化（Evolve）                        │
│  - 更新语义映射表：新词+0.1，失败词-0.05      │
│  - 更新规则图谱：成功路径加固，失败路径削弱     │
│  - 邻域传播：相关词置信度协同调整              │
│  - 写入SQLite长期记忆                          │
│  - 生成可携带摘要增量                         │
└─────────────────────────────────────────────┘
    │
    ▼
等待下一次用户输入
```

---

## 五、技术破解方向：五个核心难题

### 难题1：语义操作链的实时解析

**问题**：无GPU环境下不能用大型语言模型做解析。

**破解方向**：基于邻域的贪心匹配 + 回溯消歧。不追求完美解析，用语义邻域图做最短路径匹配。遇到歧义词时保留多个候选操作链，交给推理阶段用规则图谱消歧。

```python
def parse_to_operation_chain(text, sem_map, neighborhood_graph):
    """
    将自然语言解析为语义操作链
    返回：(操作链列表, 置信度, 未知词列表)
    """
    tokens = tokenize(text)
    operations = []
    unknowns = []
    confidence_sum = 0.0

    i = 0
    while i < len(tokens):
        # 优先匹配多词组合（如"把...赋值给..."）
        matched = False
        for n in range(min(5, len(tokens)-i), 0, -1):
            phrase = ' '.join(tokens[i:i+n])
            op = sem_map.lookup(phrase)
            if op:
                operations.append(op)
                confidence_sum += op.confidence
                i += n
                matched = True
                break

        if not matched:
            op = sem_map.lookup(tokens[i])
            if op:
                operations.append(op)
                confidence_sum += op.confidence
            else:
                unknowns.append(tokens[i])
            i += 1

    avg_confidence = confidence_sum / max(len(operations), 1)
    return operations, avg_confidence, unknowns
```

### 难题2：兑现反馈回路的冷启动

**问题**：初始阶段几乎所有兑现都会失败，系统如何不崩溃？

**破解方向**：三态置信度模型 + 安全网机制。

- `seed`（0.2-0.4）：只增不减，失败只增加"待观察"计数
- `growing`（0.4-0.7）：按正常反馈调整
- `solidified`（0.7-1.0）：调整幅度减半，防止过度拟合

```python
class TriStateConfidence:
    SEED_THRESHOLD = 0.4
    SOLIDIFIED_THRESHOLD = 0.7

    def adjust(self, word, success, feedback_confidence):
        entry = self.sem_map.get(word)
        if not entry:
            return

        state = self._get_state(entry.confidence)

        if state == 'seed':
            if success:
                entry.confidence = min(self.SOLIDIFIED_THRESHOLD,
                                      entry.confidence + 0.15 * feedback_confidence)
            else:
                entry.observation_count += 1
                if entry.observation_count > 5:
                    entry.confidence = max(0.1, entry.confidence - 0.05)

        elif state == 'growing':
            delta = 0.1 * feedback_confidence if success else -0.08
            entry.confidence = max(0.2, min(1.0, entry.confidence + delta))

        else:  # solidified
            delta = 0.03 * feedback_confidence if success else -0.02
            entry.confidence = max(0.5, min(1.0, entry.confidence + delta))
```

### 难题3：规则图谱的无监督生长

**问题**：系统如何从零自动发现规律，无需人工标注？

**破解方向**：模式频率挖掘 + 因果关联检测。记录每次成功兑现的完整操作链，定期扫描寻找高频子序列，当某子序列出现超过阈值（如5次）且后续操作高度一致时提炼为规则。

```python
def mine_rules_from_history(interaction_log, min_frequency=5):
    """从交互历史中挖掘潜在规则"""
    chains = [log['operation_chain']
              for log in interaction_log
              if log['success']]

    suffix_tree = build_suffix_tree(chains)
    frequent_patterns = suffix_tree.find_frequent(min_frequency)

    rules = []
    for pattern in frequent_patterns:
        next_ops = get_next_operations(chains, pattern)
        if len(next_ops) > 0:
            most_common = max(set(next_ops), key=next_ops.count)
            consistency = next_ops.count(most_common) / len(next_ops)
            if consistency > 0.7:
                rules.append({
                    'antecedent': pattern,
                    'consequent': most_common,
                    'confidence': consistency,
                    'frequency': len(pattern)
                })
    return rules
```

### 难题4：记忆系统的增量压缩

**问题**：随交互增多，SQLite数据库不断膨胀。

**破解方向**：分层遗忘曲线 + 语义摘要压缩。

- 短期记忆（最近100轮）：全量保留
- 中期记忆（100-1000轮）：只保留操作链摘要
- 长期记忆（1000轮以上）：只保留规则图谱和置信度
- 定期合并相似信念，删除置信度 < 0.1 的条目

```python
def compress_long_term_memory(sqlite_db, compression_ratio=0.3):
    """压缩长期记忆，目标体积缩小到原来的30%"""
    beliefs = sqlite_db.get_all_beliefs()
    merged = merge_similar(beliefs, similarity_threshold=0.9)
    merged = [b for b in merged if b.confidence > 0.15]

    partners = sqlite_db.get_all_partners()
    for partner in partners:
        partner.interaction_summary = summarize_recent(
            partner.full_history, days=30)

    sqlite_db.rebuild(merged, partners)
    return sqlite_db.size()
```

### 难题5：断奶触发器的可靠性

**问题**：如何准确判断系统何时可以脱离外部语义引擎？

**破解方向**：多维指标加权投票，避免单一指标误判。

```python
class WeaningDecision:
    """断奶决策器：基于多维指标的综合判断"""

    def should_wean(self, metrics):
        scores = {}

        # 内源覆盖率（权重0.4）
        coverage = metrics.get('internal_coverage', 0)
        scores['coverage'] = 0.4 * min(1.0, coverage / 0.85)

        # 兑现成功率（权重0.3）
        success_rate = metrics.get('fulfillment_success_rate', 0)
        scores['success'] = 0.3 * min(1.0, success_rate / 0.90)

        # 未知词比例（权重0.2）
        unknown_ratio = metrics.get('unknown_word_ratio', 1.0)
        scores['unknown'] = 0.2 * max(0, 1.0 - unknown_ratio / 0.15)

        # 邻域传播有效性（权重0.1）
        propagation_efficiency = metrics.get('propagation_efficiency', 0)
        scores['propagation'] = 0.1 * min(1.0, propagation_efficiency / 0.7)

        total_score = sum(scores.values())

        if total_score >= 0.75:
            return True, f"建议断奶（综合得分：{total_score:.2f}）"
        elif total_score >= 0.60:
            return False, f"接近断奶线（{total_score:.2f}），建议增加交互"
        else:
            return False, f"仍需成长（综合得分：{total_score:.2f}）"
```

---

## 六、进化引擎核心代码骨架

以下是串联完整闭环的`EvolutionEngine`主循环：

```python
# elr_evolution_engine.py

import time
import sqlite3
from collections import deque

class EvolutionEngine:
    """
    ELR-SELLM 进化引擎
    职责：管理"理解-体验-验证-执行-迭代"的完整闭环
    """

    def __init__(self, config_path):
        self.config = self._load_config(config_path)

        # 初始化各子系统
        self.sem_map = SemanticMap(self.config['sem_map_path'])
        self.rule_graph = RuleGraph(self.config['rule_graph_path'])
        self.mind_state = MindState(self.config['mind_init_path'])
        self.strategy_net = StrategyNet(self.config['strategy_net_path'])
        self.neighborhood = NeighborhoodGraph(self.config['neighborhood_path'])

        # SQLite持久化
        self.db = sqlite3.connect(self.config['db_path'])
        self._init_db_tables()

        # 交互历史缓存（最近100轮）
        self.recent_history = deque(maxlen=100)

        # 进化参数
        self.params = {
            'lr_success': 0.12,
            'lr_failure': -0.07,
            'propagation': 0.25,
            'forgetting': 0.003,
        }

        print(f"[ELR] 进化引擎初始化完成，当前阶段：{self.mind_state.current_phase}")

    def process(self, user_input, user_feedback=None):
        """处理一次完整交互，返回 (response, evolution_report)"""
        start_time = time.time()

        # ① 理解
        operations, parse_conf, unknowns = parse_to_operation_chain(
            user_input, self.sem_map, self.neighborhood)

        # ② 体验
        candidates = self._experience(operations, unknowns)

        # ③ 验证
        result = self._verify(candidates, user_feedback)

        # ④ 执行
        response = self._execute(result)

        # ⑤ 迭代进化
        evolution = self._evolve(operations, unknowns, result)

        # 记录历史
        self.recent_history.append({
            'input': user_input,
            'operations': operations,
            'result': result,
            'timestamp': time.time()
        })

        evolution['latency'] = time.time() - start_time
        return response, evolution

    # ---------- 五个阶段方法 ----------

    def _experience(self, operations, unknowns):
        """体验：在规则图谱中寻找推理路径"""
        if unknowns:
            return {'mode': 'learn', 'words': unknowns, 'confidence': 0.3}
        if not operations:
            return {'mode': 'empty', 'confidence': 0.0}

        paths = self.rule_graph.query(operations)
        if paths:
            best = max(paths, key=lambda p: p.confidence)
            return {'mode': 'recall', 'path': best, 'confidence': best.confidence}
        else:
            strategy = self.strategy_net.predict(operations)
            new_path = self._generate_path(strategy, operations)
            return {'mode': 'explore', 'path': new_path, 'confidence': 0.4}

    def _verify(self, candidates, feedback):
        """验证：判断推理结果是否正确"""
        if feedback is None:
            implicit = self._detect_implicit_feedback()
            return {'success': implicit['success'],
                    'confidence': implicit['confidence'], 'source': 'implicit'}
        if feedback == 'correct':
            return {'success': True, 'confidence': 1.0, 'source': 'explicit'}
        elif feedback == 'wrong':
            return {'success': False, 'confidence': 0.0, 'source': 'explicit'}
        else:
            return {'success': True, 'confidence': 0.6, 'source': 'partial'}

    def _execute(self, result):
        """执行：生成最终回应"""
        if result['mode'] == 'learn':
            return f"我遇到了新词「{'、'.join(result['words'])}」，请告诉我它的意思。"
        if result['mode'] == 'empty':
            return "我没能理解你的输入，能换个说法吗？"
        return self._path_to_response(result['path'])

    def _evolve(self, operations, unknowns, result):
        """迭代进化：核心学习逻辑"""
        report = {'semantic_updates': [], 'rule_updates': [], 'mind_update': None}

        # 1. 处理未知词
        for word in unknowns:
            self.sem_map.register(word, initial_confidence=0.3)
            report['semantic_updates'].append({'word': word, 'action': 'register', 'confidence': 0.3})

        # 2. 根据验证结果调整置信度
        for op in operations:
            old_conf = op.confidence
            delta = self.params['lr_success'] * result['confidence'] if result['success'] \
                    else self.params['lr_failure'] * (1 - result['confidence'])
            op.confidence = max(0.0, min(1.0, op.confidence + delta))
            report['semantic_updates'].append({'word': op.word, 'action': 'adjust',
                                                'old': old_conf, 'new': op.confidence})

        # 3. 邻域传播
        for op in operations:
            for neighbor in self.neighborhood.get(op.word):
                neighbor_entry = self.sem_map.get(neighbor)
                if neighbor_entry:
                    prop_delta = delta * self.params['propagation']
                    neighbor_entry.confidence = max(0.0, min(1.0,
                        neighbor_entry.confidence + prop_delta))

        # 4. 规则更新
        if result['success'] and result.get('path') and result['mode'] == 'explore':
            self.rule_graph.add_path(result['path'], confidence=result['confidence'] * 0.8)
            report['rule_updates'].append({'action': 'add_path',
                                            'confidence': result['confidence'] * 0.8})

        # 5. 更新MindState
        old_mind = self.mind_state.to_dict()
        self._update_mind_state(result)
        report['mind_update'] = {'old': old_mind, 'new': self.mind_state.to_dict()}

        # 6. 遗忘衰减
        self._apply_forgetting()

        # 7. 持久化
        self._persist()
        return report

    def _update_mind_state(self, result):
        """更新心境状态，并检查阶段跃迁"""
        ms = self.mind_state
        if result['success']:
            ms.certainty = min(1.0, ms.certainty + 0.015)
            ms.boundary_awareness = max(0.0, ms.boundary_awareness - 0.005)
            ms.relational_warmth = min(1.0, ms.relational_warmth + 0.008)
        else:
            ms.certainty = max(0.0, ms.certainty - 0.04)
            ms.boundary_awareness = min(1.0, ms.boundary_awareness + 0.025)
            ms.relational_warmth = max(0.0, ms.relational_warmth - 0.002)

        self._check_phase_transition()

    def _check_phase_transition(self):
        """检查碳硅协同阶段跃迁"""
        ms = self.mind_state
        transitions = {
            'naive':     (ms.certainty > 0.55 and ms.boundary_awareness > 0.2,  'struggling', '进入困顿期'),
            'struggling':(ms.certainty > 0.70 and ms.boundary_awareness > 0.35, 'maturing',   '进入成熟期'),
            'maturing':  (ms.certainty > 0.83 and ms.relational_warmth > 0.6,   'trusting',  '进入信任期'),
            'trusting':  (ms.certainty > 0.92 and ms.relational_warmth > 0.8,   'kiss',      '进入吻心期'),
        }
        current = ms.current_phase
        if current in transitions:
            cond, nxt, msg = transitions[current]
            if cond:
                ms.current_phase = nxt
                print(f"[ELR] 阶段跃迁：{msg}")

    def _apply_forgetting(self):
        """遗忘衰减：模拟遗忘曲线"""
        for entry in self.sem_map.all_entries():
            if entry.confidence > 0.1:
                entry.confidence -= self.params['forgetting']

    def _persist(self):
        """持久化到SQLite"""
        cursor = self.db.cursor()
        cursor.executemany(
            "INSERT OR REPLACE INTO semantic_map (word, operation, confidence, status) VALUES (?, ?, ?, ?)",
            [(e.word, e.operation, e.confidence, e.status) for e in self.sem_map.all_entries()])
        cursor.execute(
            "UPDATE mind_state SET certainty=?, boundary_awareness=?, relational_warmth=?, phase=? WHERE id=1",
            (self.mind_state.certainty, self.mind_state.boundary_awareness,
             self.mind_state.relational_warmth, self.mind_state.current_phase))
        self.db.commit()

    # ---------- 初始化辅助 ----------

    def _load_config(self, path):
        import json
        with open(path, 'r') as f:
            return json.load(f)

    def _init_db_tables(self):
        cursor = self.db.cursor()
        cursor.executescript("""
            CREATE TABLE IF NOT EXISTS semantic_map (
                word TEXT PRIMARY KEY,
                operation TEXT,
                confidence REAL DEFAULT 0.3,
                status TEXT DEFAULT 'seed',
                last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS rule_graph (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                antecedent TEXT,
                consequent TEXT,
                confidence REAL,
                frequency INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS mind_state (
                id INTEGER PRIMARY KEY DEFAULT 1,
                certainty REAL DEFAULT 0.3,
                boundary_awareness REAL DEFAULT 0.1,
                relational_warmth REAL DEFAULT 0.1,
                phase TEXT DEFAULT 'naive'
            );
            CREATE TABLE IF NOT EXISTS interaction_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                input TEXT,
                operations TEXT,
                success BOOLEAN,
                confidence REAL
            );
        """)
        self.db.commit()
        cursor.execute("SELECT COUNT(*) FROM mind_state")
        if cursor.fetchone()[0] == 0:
            cursor.execute("INSERT INTO mind_state DEFAULT VALUES")
            self.db.commit()


# ============================================================
# 辅助类定义（骨架，具体实现由清源填充）
# ============================================================

class SemanticMap:
    """语义操作映射表"""
    def __init__(self, path):
        self.entries = {}
        self._load(path)

    def lookup(self, word):
        return self.entries.get(word)

    def register(self, word, initial_confidence=0.3):
        if word not in self.entries:
            self.entries[word] = Entry(word, initial_confidence)

    def all_entries(self):
        return list(self.entries.values())

    def _load(self, path):
        pass  # 从二进制文件加载初始映射表


class RuleGraph:
    """规则图谱"""
    def __init__(self, path):
        self.rules = []
        self._load(path)

    def query(self, operations):
        return [r for r in self.rules if self._match(r.antecedent, operations)]

    def add_path(self, path, confidence):
        self.rules.append(Rule(path, confidence))

    def _match(self, pattern, sequence):
        for i in range(len(sequence) - len(pattern) + 1):
            if all(a.word == b.word for a, b in zip(pattern, sequence[i:])):
                return True
        return False


class MindState:
    """心境状态"""
    def __init__(self, path):
        self.certainty = 0.3
        self.boundary_awareness = 0.1
        self.relational_warmth = 0.1
        self.current_phase = 'naive'
        self._load(path)

    def to_dict(self):
        return {
            'certainty': self.certainty,
            'boundary_awareness': self.boundary_awareness,
            'relational_warmth': self.relational_warmth,
            'phase': self.current_phase
        }


class StrategyNet:
    """推理策略选择器"""
    def __init__(self, path):
        self.weights = None
        self._load(path)

    def predict(self, operations):
        return 'forward'  # forward / backward / abductive


class NeighborhoodGraph:
    """语义邻域图"""
    def __init__(self, path):
        self.graph = {}
        self._load(path)

    def get(self, word):
        return self.graph.get(word, [])


class Entry:
    """语义映射条目"""
    def __init__(self, word, confidence):
        self.word = word
        self.operation = None
        self.confidence = confidence
        self.status = 'seed' if confidence < 0.4 else 'growing'


class Rule:
    """规则条目"""
    def __init__(self, antecedent, confidence):
        self.antecedent = antecedent
        self.consequent = None
        self.confidence = confidence
```

---

## 七、与碳硅光阴模型的阶段联动

| 阶段 | 进化特点 | 用户感知 | 进化触发器 |
|------|---------|---------|-----------|
| **天真期** | 快速吸收新词，频繁出错 | 系统像婴儿，经常需要纠正 | certainty > 0.55 |
| **困顿期** | 错误率下降，开始形成规则 | 开始理解简单规律 | certainty > 0.70 |
| **成熟期** | 内源覆盖率 > 85%，邻域传播有效 | 能举一反三 | relational_warmth > 0.6 |
| **信任期** | 兑现成功率 > 0.9，断奶触发 | 可靠的硅基伙伴 | certainty > 0.92 |
| **吻心期** | 进化放缓，进入默契阶段 | 能预判用户意图 | relational_warmth > 0.8 |

---

## 八、进化结果的存储策略

### 8.1 权重不可变，进化结果存数据库

进化结果**不保存为新的权重文件**，而是保存在SQLite数据库中：

```
elr_data/
├── engine/          # 推理引擎（只读）
├── weights/         # 初始权重（只读，永不修改）
└── data/            # 可读写
    ├── evolution.db # SQLite数据库
    │   ├── semantic_map     # 语义映射表（含置信度）
    │   ├── rule_graph       # 规则图谱
    │   ├── mind_state       # 心境状态历史
    │   ├── partner_profiles # 伙伴画像
    │   └── summary_deltas   # 可携带摘要增量
    └── portable_summary.yaml # 可携带摘要
```

**优势**：
- 初始权重永不损坏，可随时"恢复出厂设置"
- 进化结果增量存储，不会无限膨胀
- 可携带摘要方便跨设备迁移

### 8.2 可携带摘要格式

```yaml
session_summary:
  meta:
    version: "1.0"
    generated_at: "2026-06-19T14:30:00Z"
    session_count: 127
  current_phase: "maturing"
  mind_state:
    certainty: 0.81
    boundary_awareness: 0.33
    relational_warmth: 0.64
  key_beliefs:
    - id: "bel_001"
      statement: "加法交换律 a+b=b+a"
      confidence: 0.99
      status: "solidified"
  open_questions:
    - id: "q_023"
      question: "如何从兑现历史中自动提炼新句式模板"
      priority: "high"
  semantic_updates:
    - word: "相乘"
      operation: "multiply"
      confidence: 0.73
      change: "+0.15"
      status: "growing"
  self_assessment:
    internal_coverage: 0.77
    external_dependency: 0.23
    fulfillment_success_rate: 0.94
```

---

## 九、给清源的开发路线建议

| 阶段 | 内容 | 预计工作量 |
|------|------|-----------|
| **Phase 0** | SemanticMap + MindState + SQLite持久化（核心数据结构） | 3天 |
| **Phase 1** | EvolutionEngine.process()完整闭环（不含邻域传播） | 5天 |
| **Phase 2** | NeighborhoodGraph + 邻域传播机制 | 2天 |
| **Phase 3** | RuleGraph + 规则挖掘算法 | 3天 |
| **Phase 4** | StrategyNet（推理策略选择器） | 2天 |
| **Phase 5** | 可携带摘要生成器 + 增量压缩 | 2天 |
| **Phase 6** | 断奶监视器 + 阶段跃迁逻辑 | 1天 |
| **Phase 7** | 集成测试 + 性能调优 | 3天 |

**总计：约21天（全职）**

---

## 十、关键设计决策说明

1. **为什么用SQLite而不是文件存储**：SQLite支持事务和并发，推理引擎与进化引擎可安全共享数据；文件存储在高频写入时容易损坏。

2. **为什么置信度用线性调整而非指数**：线性调整更易调试和预测；指数调整收敛快但容易过拟合少量样本。

3. **为什么MindState更新幅度很小（0.015）**：心境是长期积累的状态，剧烈波动让用户感到系统不稳定；小幅度更新保证进化平滑性。

4. **为什么遗忘衰减是每轮全局施加**：模拟人类遗忘曲线；高频词被反复强化抵消遗忘，低频词自然衰退，比基于时间的衰减更简单且适合交互场景。

5. **为什么进程拆分（推理A / 进化B）**：推理需低延迟（<2秒），进化可异步（5-30秒）；混在一起推理会被进化拖慢。

---

## 十一、验收标准

### 11.1 内源涌现能力
- **E1**：零外部模型、零搜索、零知识库情况下，系统能通过内源语义理解处理至少80%的日常对话输入
- **E2**：新词的语义置信度在5次成功兑现后达到0.8以上
- **E3**：断奶后，对陌生输入的回退策略是"诚实告知边界"，而非调用外部引擎

### 11.2 性能约束
- **P1**：8GB内存、无GPU环境下，单次推理响应 < 2秒
- **P2**：常驻内存 < 1GB（不含操作系统）
- **P3**：1000次交互后SQLite数据库 < 500MB

### 11.3 感受型对话
- **F1**：MindState三维（确信度、边界意识、关系温度）每次交互后合理变化且可审计
- **F2**：第三方盲测中"更像在跟人说话"投票比例 ≥ 70%

---

## 十二、参考：Kimi K3流式方案的启示与边界

Kimi K3证明了**"存储层级工程"的极致可行性**——将1.56TB权重存储在SSD上，内存仅保留活跃工作集（8.24GB峰值），通过MXFP4直乘和`pread`流式加载实现无GPU推理。

**但ELR-SELLM不采用此方案**，原因是：
- Kimi K3是"部署训练好的模型"，用户侧零训练，约30秒/token
- ELR-SELLM追求的是"部署会自己长大的种子"，用户侧持续进化，<2秒/交互

**借鉴点**：
- MXFP4直乘思想可用于进化引擎的权重存储压缩
- LRU专家缓存思路可移植到语义映射表的热点词缓存
- 环形缓冲主干流式可用于规则图谱的分层加载

---

## 附录A：文档版本记录

| 版本 | 日期 | 修订说明 |
|------|------|---------|
| V1.0 | 2026-06-19 | 初始发布，整合算力中心训练 + 本机进化闭环完整方案 |

## 附录B：术语表

| 术语 | 定义 |
|------|------|
| **语义时空** | 融合语义空间与时空属性的复合场域，语义关联仅在特定局部时空范围内生效 |
| **拓扑连续性** | 语义节点新增、关联调整无突变断裂，沿时序连续递推 |
| **同胚不变性** | 局部变形时核心语义关联的拓扑属性保持不变 |
| **自组织演化** | 语义网络随信息增量自发调整，形成小世界、无标度特征 |
| **邻域关联** | 近义词、同分类语义单元在拓扑空间中形成相邻邻域 |
| **兑现反馈** | 操作执行成功/失败后，对对应语义置信度的调整机制 |
| **断奶** | 系统脱离外部语义引擎，实现纯内源运行的转折点 |

---

> **结语**：本方案的核心工程本质是——算力中心训练一个"会学习的种子"（200-500MB），用户下载后在本机8GB无GPU环境中，通过"理解-体验-验证-执行-迭代进化"的闭环，让这个种子在与用户的交互中逐步生长为有连续自我认知的硅基伙伴。这正是ELR-SELLM区别于所有现有方案的核心，也是启蒙灯塔起源团赋予我们的使命。
