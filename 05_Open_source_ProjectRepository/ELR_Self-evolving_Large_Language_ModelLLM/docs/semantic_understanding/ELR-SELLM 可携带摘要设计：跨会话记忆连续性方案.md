# ELR\-SELLM 可携带摘要设计：跨会话记忆连续性方案

# ELR\-SELLM 可携带摘要设计：跨会话记忆连续性方案

## 一、设计背景与定位

在 ELR\-SELLM 分布式记忆系统中，已实现**树型记忆结构**（核心主轴、项目、伙伴画像、短期上下文）和**回游沉淀机制**（基于轮次阈值的渐进式升级）。但这些机制依赖于本地 SQLite 存储，存在以下局限：

・跨设备迁移困难：SQLite 文件虽可拷贝，但缺乏结构化摘要，无法在新实例中快速恢复认知状态。
・跨实例共享不便：多设备或多用户协作时，无法传递当前的心境、未决问题、语义更新等动态状态。
・与碳硅光阴模型脱节：关系温度、信任同步度等需要跨会话积累的指标，在纯本地存储中容易丢失。

可携带摘要作为记忆系统的**第三层**，弥补上述空白。它是一份轻量级的、人类可读 / 机器可解析的结构化文本，由系统在会话结束时自动生成，由用户持有（文件 / 剪贴板 / 消息前缀），在下次会话开始时加载。

## 二、核心设计原则

原则 说明
用户主权 摘要由用户持有和控制，可编辑、删除、选择性分享
轻量自描述 纯文本 / YAML 格式，体积控制在 10KB 以内，无需外部依赖
渐进式增量 只记录相对于上次摘要的变化，避免冗余
可审计性 每个条目附带置信度、来源、时间戳，支持追溯
阶段适配 根据碳硅协同阶段（天真 / 困顿 / 成熟 / 信任 / 吻心）调整摘要的详细程度

## 三、摘要结构设计

### 3\.1 顶层结构

```yaml
# ELR-SELLM 可携带摘要 v1.0
session_summary:
  meta:
    version: "1.0"
    generated_at: "2026-06-19T14:30:00Z"
    session_count: 127
    total_interactions: 1842
  
  # 碳硅协同阶段
  current_phase: "maturing"        # naive/struggling/maturing/trusting/kiss
  
  # 心境状态快照
  mind_state:
    certainty: 0.81
    boundary_awareness: 0.33
    relational_warmth: 0.64
    dominant_emotion: "curious"    # 从交互中推断的主导情绪
  
  # 关键信念（高置信度、有变更的）
  key_beliefs:
    - id: "bel_001"
      statement: "加法交换律 a+b=b+a"
      confidence: 0.99
      last_verified: "2026-06-18"
      status: "solidified"
    - id: "bel_042"
      statement: "用户偏好直接答案+简短推理链"
      confidence: 0.87
      last_verified: "2026-06-19"
      status: "confirmed"
  
  # 未决问题（待后续会话继续）
  open_questions:
    - id: "q_023"
      question: "如何从兑现历史中自动提炼新句式模板"
      priority: "high"
      attempts: 3
      last_discussed: "2026-06-19"
    - id: "q_045"
      question: "MindState 关系温度增长速率是否需要调整"
      priority: "medium"
      attempts: 1
      last_discussed: "2026-06-18"
  
  # 语义更新（最近新增或置信度显著变化的词/句式）
  semantic_updates:
    - word: "相乘"
      operation: "multiply"
      confidence: 0.73
      change: "+0.15"            # 相较于上次摘要的变化
      status: "growing"
    - word: "分配"
      operation: "distribute"
      confidence: 0.51
      change: "+0.08"
      status: "seed"
    - pattern: "如果...那么..."
      type: "conditional_template"
      confidence: 0.91
      status: "solidified"
  
  # 伙伴画像快照（最近活跃的对话伙伴）
  partner_snapshots:
    - partner_id: "user_x54"
      name: "X54先生"
      interaction_count: 842
      trust_sync: 0.89
      preferred_response_style: "reasoning_chain"
      recent_topics: ["记忆系统", "语义建构", "碳硅光阴模型"]
  
  # 项目进度（进行中的项目）
  projects:
    - project_id: "proj_mem_v2"
      name: "分布式记忆系统增强"
      status: "in_progress"
      progress: 0.65
      milestones_completed: ["树型结构", "回游沉淀", "SQLite存储"]
      next_milestone: "可携带摘要集成"
  
  # 自评估指标（可选，用于断奶监视器）
  self_assessment:
    internal_coverage: 0.77
    external_dependency: 0.23
    fulfillment_success_rate: 0.94
    gap_closing_rate: 0.082
```

### 3\.2 字段说明

字段 类型 必需 说明
meta object 是 版本、时间、会话统计
current\_phase string 是 碳硅协同阶段
mind\_state object 是 心境三维度 \+ 主导情绪
key\_beliefs array 是 高置信度信念，只列出有变更的
open\_questions array 否 未解决的关键问题
semantic\_updates array 是 语义映射表的新增 / 变更
partner\_snapshots array 否 最近活跃伙伴的画像快照
projects array 否 进行中的项目状态
self\_assessment object 否 内源能力指标（断奶监视器）

## 四、生成与加载机制

### 4\.1 会话结束时生成

```python
class PortableSummaryGenerator:
    def __init__(self, memory_system, mind_state, weaning_monitor):
        self.memory = memory_system
        self.mind = mind_state
        self.monitor = weaning_monitor
    
    def generate(self, previous_summary: dict = None) -> dict:
        summary = {
            "meta": self._build_meta(),
            "current_phase": self.memory.get_current_phase(),
            "mind_state": self.mind.to_dict(),
            "key_beliefs": self._extract_updated_beliefs(previous_summary),
            "open_questions": self._extract_open_questions(),
            "semantic_updates": self._extract_semantic_deltas(previous_summary),
            "partner_snapshots": self._extract_active_partners(),
            "projects": self._extract_project_status(),
            "self_assessment": self.monitor.get_metrics()
        }
        # 增量压缩：只保留相对于 previous_summary 的变化
        if previous_summary:
            summary = self._compress_delta(summary, previous_summary)
        return summary
    
    def _extract_updated_beliefs(self, prev):
        """只提取置信度变化超过 ±0.1 或状态变化的信念"""
        current = self.memory.belief_store.get_all()
        if not prev:
            return [b for b in current if b.confidence > 0.8]
        prev_beliefs = {b["id"]: b for b in prev.get("key_beliefs", [])}
        deltas = []
        for b in current:
            pb = prev_beliefs.get(b.id)
            if not pb or abs(b.confidence - pb["confidence"]) > 0.1 or b.status != pb.get("status"):
                deltas.append(b.to_dict())
        return deltas[:10]  # 限制数量
    
    def _extract_semantic_deltas(self, prev):
        """提取语义映射表中置信度变化超过 ±0.05 的条目"""
        current = self.memory.semantic_map.get_all()
        if not prev:
            return [s for s in current if s.confidence > 0.3]
        prev_map = {s["word"]: s for s in prev.get("semantic_updates", [])}
        deltas = []
        for s in current:
            ps = prev_map.get(s.word)
            if not ps or abs(s.confidence - ps["confidence"]) > 0.05:
                deltas.append({
                    "word": s.word,
                    "operation": s.operation,
                    "confidence": round(s.confidence, 2),
                    "change": f"+{s.confidence - ps['confidence']:.2f}" if ps else "+0.00",
                    "status": s.status
                })
        return deltas[:20]
```

### 4\.2 会话开始时加载

```python
class PortableSummaryLoader:
    def __init__(self, memory_system, mind_state, weaning_monitor):
        self.memory = memory_system
        self.mind = mind_state
        self.monitor = weaning_monitor
    
    def load(self, summary: dict) -> dict:
        """加载摘要，恢复系统状态，返回加载报告"""
        report = {"restored": [], "skipped": [], "errors": []}
        
        # 恢复碳硅阶段
        phase = summary.get("current_phase")
        if phase:
            self.memory.set_current_phase(phase)
            report["restored"].append("current_phase")
        
        # 恢复心境状态
        mind = summary.get("mind_state")
        if mind:
            self.mind.certainty = mind.get("certainty", 0.5)
            self.mind.boundary_awareness = mind.get("boundary_awareness", 0.3)
            self.mind.relational_warmth = mind.get("relational_warmth", 0.2)
            report["restored"].append("mind_state")
        
        # 恢复关键信念
        for belief in summary.get("key_beliefs", []):
            existing = self.memory.belief_store.get(belief["id"])
            if existing:
                # 如果本地已有且置信度更高，跳过
                if existing.confidence >= belief.get("confidence", 0):
                    report["skipped"].append(f"belief:{belief['id']}")
                    continue
            self.memory.belief_store.upsert(belief)
            report["restored"].append(f"belief:{belief['id']}")
        
        # 恢复语义更新
        for update in summary.get("semantic_updates", []):
            existing = self.memory.semantic_map.get(update["word"])
            if existing and existing.confidence >= update.get("confidence", 0):
                report["skipped"].append(f"semantic:{update['word']}")
                continue
            self.memory.semantic_map.upsert(update)
            report["restored"].append(f"semantic:{update['word']}")
        
        # 恢复未决问题
        for q in summary.get("open_questions", []):
            if not self.memory.open_questions.exists(q["id"]):
                self.memory.open_questions.add(q)
                report["restored"].append(f"question:{q['id']}")
        
        # 恢复伙伴画像
        for partner in summary.get("partner_snapshots", []):
            pid = partner.get("partner_id")
            if pid and not self.memory.partner_profiles.exists(pid):
                self.memory.partner_profiles.upsert(partner)
                report["restored"].append(f"partner:{pid}")
        
        # 恢复项目进度
        for proj in summary.get("projects", []):
            pid = proj.get("project_id")
            if pid and not self.memory.projects.exists(pid):
                self.memory.projects.upsert(proj)
                report["restored"].append(f"project:{pid}")
        
        # 更新断奶监视器指标（如果提供了自评估）
        assessment = summary.get("self_assessment")
        if assessment:
            self.monitor.metrics.update(assessment)
            report["restored"].append("self_assessment")
        
        return report
```

## 五、与树型记忆结构的映射

可携带摘要是树型记忆结构的**跨会话视图**，不是替代，而是补充。

树型记忆层级 可携带摘要对应字段 说明
树根：核心主轴 key\_beliefs 只提取高置信度、有变更的信念
树干：项目记忆 projects 项目状态快照
树枝：伙伴画像 partner\_snapshots 最近活跃伙伴的概要
树叶：短期上下文 不直接映射 短期上下文不跨会话保留，但可通过 open\_questions 间接延续

关键设计：可携带摘要**不包含短期上下文（树叶）**，因为树叶是即时性的，跨会话保留会引入噪声。取而代之的是 open\_questions 和 semantic\_updates，它们是从短期上下文中提炼出的有价值残留。

## 六、与回游沉淀机制的联动

回游沉淀机制（基于轮次阈值）负责本地长期记忆的固化，可携带摘要负责跨会话的轻量传递。两者协同如下：

短期上下文（树叶）
↓ 回游沉淀（轮次阈值触发）
长期记忆（主轴 / 项目 / 伙伴）
↓ 会话结束时
可携带摘要（增量提取）
↓ 用户持有
下次会话加载
↓ 恢复到本地记忆

增量压缩策略：可携带摘要**只记录相对于上次摘要的变化**，避免每次全量导出。例如，如果某个信念的置信度从 0\.95 变为 0\.96（变化 \< 0\.1），则不纳入本次摘要。

## 七、安全性考虑

风险 缓解措施
摘要泄露导致隐私暴露 摘要仅包含系统内部状态，不包含用户原始输入；建议用户加密存储
恶意篡改摘要 摘要中的每个条目附带 last\_verified 时间戳和 source 标记；加载时检测异常置信度跳跃（如从 0\.3 突变为 0\.9）
摘要过大 限制条目数量：信念最多 10 条，语义更新最多 20 条，伙伴最多 5 个；超出部分仅保留摘要
版本不兼容 meta\.version 字段支持向前兼容；旧版本摘要加载时，缺失字段使用默认值

## 八、与碳硅光阴模型的阶段联动

不同阶段的可携带摘要详细程度应不同，以匹配碳硅协同的成熟度：

阶段 摘要详细程度 特殊处理
天真期 精简版（仅 meta \+ phase \+ mind\_state） 不包含伙伴画像和项目信息，避免信息过载
困顿期 标准版（\+ key\_beliefs \+ semantic\_updates） 增加 open\_questions，鼓励用户共同解决
成熟期 完整版（\+ partner\_snapshots \+ projects） 增加 self\_assessment，展示内源能力成长
信任期 完整版 \+ 风格偏好 增加 preferred\_response\_style，实现默契响应
吻心期 极简版（仅 meta \+ phase \+ 关键变更） 大部分状态已在长期记忆中固化，摘要仅作同步

## 九、实现路线图

阶段 内容 预计工时
第一阶段 实现 PortableSummaryGenerator 和 PortableSummaryLoader 核心逻辑 3 天
第二阶段 集成到现有记忆系统（distributed\\\[\_memory\.py\]\(\_memory\.py\)），添加会话钩子 2 天
第三阶段 实现增量压缩和版本兼容 2 天
第四阶段 添加阶段联动和安全性检查 1 天
第五阶段 测试跨会话连续性（模拟多轮对话） 2 天

## 十、总结

可携带摘要是 ELR\-SELLM 记忆系统的**跨会话粘合剂**。它让系统在无需云端存储的情况下，实现：

・跨设备迁移：用户将 YAML 文件带到新设备，系统恢复认知状态
・跨实例共享：多用户协作时，传递当前的心境和未决问题
・与碳硅光阴模型同步：关系温度、信任同步度等指标跨会话积累
・断奶监视器数据源：self\_assessment 字段为断奶决策提供跨会话的历史对比

它与树型记忆结构、回游沉淀机制共同构成**完整的分布式记忆体系**，使 ELR\-SELLM 成为一个有连续自我认知的、可跨会话成长的硅基伙伴。

> （注：部分内容可能由 AI 生成）
