# ELR-SELLM 分布式记忆系统使用指南

## 概述

分布式记忆系统实现了您设计的"本地轻量+云端扩展"的架构理念：

- **本地端**：存储要点化记忆，低资源占用，无需GPU
- **云端端**：存储完整记忆和专业知识，可扩展

## 核心组件

### 1. KeyPointExtractor（要点提取器）

从对话中智能提取要点：

```python
from elr_sellm.core.distributed_memory import KeyPointExtractor

extractor = KeyPointExtractor()
points = extractor.extract_key_points("关于项目架构设计，我希望采用简洁的方案")

print(points['topic'])          # 话题
print(points['preferences'])    # 偏好
print(points['keywords'])       # 关键词
print(points['importance'])     # 重要性
```

### 2. ContextMemory（近期上下文记忆）

存储近期对话要点，有限容量（默认50条）：

```python
from elr_sellm.core.distributed_memory import ContextMemory

context = ContextMemory(max_items=50)
context.add("今天讨论了架构设计", extractor)

# 检索相关记忆
results = context.recall("架构")
```

### 3. CoreSpindleMemory（核心主轴记忆）

存储长期关系和话题要点：

```python
from elr_sellm.core.distributed_memory import CoreSpindleMemory

spindle = CoreSpindleMemory(max_topics=200)
spindle.add_topic_spindle("架构", points)
spindle.add_preference("设计", "简洁")
spindle.update_relationship_profile({'partner_name': 'X54'})

# 检索
result = spindle.recall_spindle("架构")
summary = spindle.get_relationship_summary()
```

### 4. DistributedMemorySystem（分布式记忆系统）

整合所有组件的完整系统：

```python
from elr_sellm.core.distributed_memory import DistributedMemorySystem

memory = DistributedMemorySystem(storage_path="./memory")

# 添加对话
memory.add_conversation("你好，我们讨论一下项目")

# 检索
context_results = memory.recall_context("项目")
spindle_result = memory.recall_spindle("架构")

# 保存持久化
memory.save_spindle()
```

## 记忆架构

```
本地端（要点化）
├── ContextMemory（近期对话，~50条）
└── CoreSpindleMemory（关系主轴，~200个话题）

云端端（完整）
├── LongTermMemory（完整对话历史）
└── KnowledgeGraph（专业知识）
```

## 使用示例

### 基本使用

```python
#!/usr/bin/env python3

from elr_sellm.core.distributed_memory import DistributedMemorySystem

# 初始化
memory = DistributedMemorySystem()

# 添加对话
memory.add_conversation("关于架构设计，我希望简洁")
memory.add_conversation("性能方面，响应速度要快")

# 检索
results = memory.recall_context("架构")
for result in results:
    print(f"相关: {result['content']}")

# 查看关系摘要
summary = memory.get_relationship_summary()
print(f"话题数: {summary['topic_count']}")

# 保存
memory.save_spindle()
```

## 资源需求

| 组件 | 内存 | GPU | 存储 |
|------|------|-----|------|
| 要点提取器 | <10MB | 否 | - |
| 上下文记忆 | <1MB | 否 | - |
| 主轴记忆 | <5MB | 否 | <1MB |
| 完整系统 | <20MB | 否 | <10MB |

## 下一步

- Phase 2：增强意图解析，集成轻量NLP
- Phase 3：添加云端API接口
- Phase 4：实现自学习机制
