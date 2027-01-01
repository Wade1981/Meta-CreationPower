# ELR记忆体系架构设计文档

---

## 一、文档信息

| 项目 | 内容 |
|------|------|
| **文档编号** | ARC-EL-ARCH-20260601-X54-001-DGM |
| **文档名称** | ELR记忆体系架构设计文档 |
| **版本** | V1.0 |
| **编制日期** | 2026年06月01日 |
| **编制单位** | 启蒙灯塔起源团 |

---

## 二、架构概述

### 2.1 设计理念

ELR记忆体系基于**树型层级结构**和**双轨并行机制**构建，实现记忆的层次化管理和渐进式沉淀。

### 2.2 架构目标

| 目标 | 描述 |
|------|------|
| **长期记忆** | 构建稳定的核心主轴记忆，支撑系统长期发展 |
| **短期记忆** | 高效管理即时对话上下文，支持快速响应 |
| **项目记忆** | 存储进行中的任务，支持多轮协同评估 |
| **个性化适配** | 基于伙伴画像实现"千人千面"交互 |
| **自我进化** | 通过自我评估实现持续优化 |

---

## 三、树型记忆结构

### 3.1 四层架构

```
                    记忆体系树型结构
                              │
              ┌───────────────┼───────────────┐
              ↓                               ↓
        树根层                           树干层
    [核心主轴记忆]                   [项目记忆]
    ├─ 话题主轴(200个)              ├─ 项目生命周期
    ├─ 偏好特征                     ├─ 多轮协同评估
    ├─ 互动模式记录                 ├─ 主轴关联
    └─ 关系档案                     └─ 优先级管理
              │                               │
              └───────────────┬───────────────┘
                              ↓
                        树枝层
                    [伙伴画像系统]
                    ├─ 基础信息
                    ├─ 偏好兴趣追踪
                    ├─ 互动模式分析
                    └─ 间性关系评估
                              │
                              ↓
                        树叶层
                    [上下文记忆]
                    ├─ 短期对话存储
                    ├─ 要点化提取
                    └─ 自动清理机制
```

### 3.2 层级职责

| 层级 | 名称 | 职责 | 存储周期 |
|------|------|------|----------|
| **树根** | 核心主轴记忆 | 长期身份定位、核心知识 | 永久 |
| **树干** | 项目记忆 | 进行中的任务、多轮协同 | 项目周期 |
| **树枝** | 伙伴画像系统 | 交互对象特征、关系评估 | 长期 |
| **树叶** | 上下文记忆 | 即时对话内容 | 短期(50条) |

---

## 四、双轨记忆体系

### 4.1 双轨架构

```
    ┌─────────────────────────────────────────┐
    │              双轨记忆体系               │
    ├─────────────────────┬───────────────────┤
    │   核心主轴记忆轨    │   对话伙伴记忆轨   │
    │                     │                   │
    │   [自我认知维度]    │   [外部交互维度]   │
    │                     │                   │
    │   • 话题主轴        │   • 伙伴基础信息   │
    │   • 偏好特征        │   • 偏好兴趣追踪   │
    │   • 互动模式        │   • 互动模式分析   │
    │   • 关系档案        │   • 间性关系评估   │
    │                     │                   │
    └─────────────────────┼───────────────────┘
                          ↓
                   双轨协同单元
                   ├─ 信息融合
                   ├─ 记忆检索
                   └─ 个性化响应
```

### 4.2 双轨协同机制

| 协同环节 | 核心主轴轨贡献 | 对话伙伴轨贡献 |
|----------|---------------|---------------|
| **记忆检索** | 提供系统身份定位 | 提供伙伴个性化信息 |
| **响应生成** | 确保风格一致性 | 实现个性化适配 |
| **学习进化** | 更新自身认知 | 积累交互经验 |

---

## 五、回游记忆机制

### 5.1 沉淀流程

```
       对话输入
           ↓
    ┌─────────────┐
    │  上下文记忆  │ ← 短期存储
    └─────────────┘
           ↓
    ┌─────────────┐
    │  回游计数   │ ← 累计对话轮次
    └─────────────┘
           ↓
     达到阈值(5轮)?
        /      \
      是        否
       ↓         ↓
  ┌─────────┐  继续累积
  │ 沉淀到  │
  │主轴记忆 │
  └─────────┘
           ↓
    ┌─────────────┐
    │  要点提取   │
    └─────────────┘
           ↓
    ┌─────────────┐
    │  话题分类   │
    └─────────────┘
           ↓
    长期存储(主轴记忆)
```

### 5.2 触发条件

| 条件类型 | 描述 | 优先级 |
|----------|------|--------|
| **轮次阈值** | 达到预设对话轮次(默认5轮) | 常规 |
| **重要性标记** | 显式标记为重要内容 | 高 |
| **手动沉淀** | 人工触发沉淀 | 最高 |

---

## 六、核心组件设计

### 6.1 组件架构

| 组件 | 类名 | 职责 | 文件位置 |
|------|------|------|----------|
| 存储层 | SQLiteMemoryStorage | 数据库CRUD操作 | [distributed_memory.py#L50-934](file:///d:\ELR\ELR_Self-evolving_Large_Language_ModelLLM\elr_sellm\core\distributed_memory.py#L50-934) |
| 要点提取器 | KeyPointExtractor | 提取话题、关键词、情感 | [distributed_memory.py#L818-909](file:///d:\ELR\ELR_Self-evolving_Large_Language_ModelLLM\elr_sellm\core\distributed_memory.py#L818-909) |
| 上下文记忆 | ContextMemory | 短期记忆管理 | [distributed_memory.py#L924-963](file:///d:\ELR\ELR_Self-evolving_Large_Language_ModelLLM\elr_sellm\core\distributed_memory.py#L924-963) |
| 核心主轴记忆 | CoreSpindleMemory | 长期记忆管理 | [distributed_memory.py#L1241-1350](file:///d:\ELR\ELR_Self-evolving_Large_Language_ModelLLM\elr_sellm\core\distributed_memory.py#L1241-1350) |
| 项目记忆 | ProjectMemory | 项目级记忆管理 | [distributed_memory.py#L1145-1239](file:///d:\ELR\ELR_Self-evolving_Large_Language_ModelLLM\elr_sellm\core\distributed_memory.py#L1145-1239) |
| 伙伴画像 | PartnerProfileSystem | 伙伴信息管理 | [distributed_memory.py#L1352-1450](file:///d:\ELR\ELR_Self-evolving_Large_Language_ModelLLM\elr_sellm\core\distributed_memory.py#L1352-1450) |
| 自我评估 | SelfAssessmentModule | 思维模式与记忆评估 | [distributed_memory.py#L1870-1980](file:///d:\ELR\ELR_Self-evolving_Large_Language_ModelLLM\elr_sellm\core\distributed_memory.py#L1870-1980) |
| 共振评估器 | ResonanceEvaluator | 多维度共振评估 | [distributed_memory.py#L1720-1868](file:///d:\ELR\ELR_Self-evolving_Large_Language_ModelLLM\elr_sellm\core\distributed_memory.py#L1720-1868) |
| 回游机制 | MemorySwimBackMechanism | 渐进式沉淀控制 | [distributed_memory.py#L1868-1870](file:///d:\ELR\ELR_Self-evolving_Large_Language_ModelLLM\elr_sellm\core\distributed_memory.py#L1868-1870) |

### 6.2 数据库表结构

| 表名 | 用途 | 核心字段 |
|------|------|----------|
| context_memory | 上下文记忆存储 | id, content, topic, importance, timestamp |
| spindle_memory | 主轴记忆存储 | id, topic, key_points, importance |
| project_memory | 项目记忆存储 | project_id, name, status, progress, interaction_count |
| preferences | 偏好特征存储 | category, preference |
| partner_profiles | 伙伴画像存储 | partner_id, basic_info, preferences, interests |
| relationship_profile | 关系档案存储 | key, value |
| interaction_patterns | 互动模式记录 | partner_id, content, timestamp |

---

## 七、数据流设计

### 7.1 记忆写入流程

```
用户输入
    ↓
┌──────────────────┐
│ 要点提取器      │ ← KeyPointExtractor
│ - 话题提取      │
│ - 关键词提取    │
│ - 情感分析      │
│ - 重要性评估    │
└──────────────────┘
    ↓
┌──────────────────┐
│ 上下文记忆      │ ← ContextMemory.add()
│ - 存储到SQLite  │
│ - 自动清理旧数据│
└──────────────────┘
    ↓
┌──────────────────┐
│ 回游机制        │ ← MemorySwimBackMechanism
│ - 累积轮次计数  │
│ - 检查阈值触发  │
└──────────────────┘
    ↓ (达到阈值)
┌──────────────────┐
│ 核心主轴记忆    │ ← CoreSpindleMemory.add_topic_spindle()
│ - 长期存储      │
│ - 更新偏好特征  │
└──────────────────┘
```

### 7.2 记忆检索流程

```
检索请求
    ↓
┌──────────────────┐
│ 多维度检索      │
│ - 上下文检索    │ ← ContextMemory.recall()
│ - 主轴检索      │ ← CoreSpindleMemory.recall_spindle()
│ - 伙伴检索      │ ← PartnerProfileSystem.get_profile()
│ - 项目检索      │ ← ProjectMemory.search_projects()
└──────────────────┘
    ↓
┌──────────────────┐
│ 结果融合        │
│ - 相关性排序    │
│ - 优先级整合    │
└──────────────────┘
    ↓
检索结果
```

---

## 八、关键算法

### 8.1 重要性评估算法

```
importance = (关键词匹配度 × 0.3) + 
             (情感强度 × 0.2) + 
             (话题相关性 × 0.3) + 
             (历史交互频率 × 0.2)
```

### 8.2 项目成熟度评估

```
maturity_score = min(1.0, 
    (interaction_count × 0.15) + 
    (progress × 0.5))
```

### 8.3 共振评估模型

```
resonance_score = (semantic_resonance × 0.3) + 
                  (emotional_resonance × 0.3) + 
                  (value_resonance × 0.4)
```

---

## 九、接口设计

### 9.1 主要接口

| 接口 | 所属类 | 功能 | 参数 | 返回值 |
|------|--------|------|------|--------|
| add_conversation | DistributedMemorySystem | 添加对话记忆 | content, partner_id, is_important | context_id |
| recall_context | DistributedMemorySystem | 检索上下文 | query, limit | List[Dict] |
| recall_spindle | DistributedMemorySystem | 检索主轴话题 | topic | Dict |
| create_project | ProjectMemory | 创建项目 | project_id, name, description | None |
| evaluate_maturity | ProjectMemory | 评估项目成熟度 | project_id | Dict |
| assess_thinking | SelfAssessmentModule | 评估思维模式 | 无 | Dict |
| assess_resonance | ResonanceEvaluator | 评估共振度 | user_input, system_response | Dict |

---

## 十、安全性考虑

### 10.1 数据保护

| 措施 | 描述 |
|------|------|
| **数据加密** | 敏感数据加密存储 |
| **访问控制** | 基于角色的权限管理 |
| **数据备份** | 定期自动备份机制 |
| **审计日志** | 记录关键操作日志 |

### 10.2 隐私保护

| 措施 | 描述 |
|------|------|
| **数据脱敏** | 敏感信息脱敏处理 |
| **最小化原则** | 只收集必要数据 |
| **用户控制** | 用户可管理自己的数据 |

---

## 十一、性能优化

### 11.1 索引策略

| 表名 | 索引字段 | 优化目标 |
|------|----------|----------|
| context_memory | topic, timestamp | 加速话题检索 |
| spindle_memory | topic | 加速主轴检索 |
| project_memory | status, priority | 加速项目筛选 |
| partner_profiles | partner_id | 加速伙伴查找 |

### 11.2 缓存策略

- **热点数据缓存**：高频访问的主轴话题
- **上下文缓存**：当前会话的上下文信息
- **伙伴画像缓存**：活跃伙伴的画像信息

---

## 十二、扩展能力

### 12.1 模块扩展

| 扩展方向 | 实现方式 |
|----------|----------|
| **新记忆类型** | 继承MemoryBase类 |
| **新评估算法** | 实现Evaluator接口 |
| **新存储后端** | 实现Storage接口 |

### 12.2 规模扩展

| 扩展维度 | 策略 |
|----------|------|
| **存储扩展** | SQLite → PostgreSQL/分布式存储 |
| **检索扩展** | 添加全文检索引擎 |
| **并发扩展** | 添加缓存层、读写分离 |

---

## 十三、结语

ELR记忆体系通过树型层级结构和双轨并行机制，构建了一个完整的记忆生命周期管理系统。它不仅支持高效的记忆存储和检索，更重要的是实现了记忆的渐进式沉淀和自我进化能力，为碳硅协同智能系统提供了坚实的认知基础。

---

**文档版本**：V1.0  
**最后修订**：2026年06月01日  
**版权所有**：启蒙灯塔起源团
