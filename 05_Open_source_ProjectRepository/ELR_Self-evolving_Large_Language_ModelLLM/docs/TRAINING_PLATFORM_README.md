# ELR-SELLM 碳硅协同训练数据集平台

## 概述

ELR-SELLM碳硅协同训练数据集平台是一个专属的、动态生长的"共生记忆库"，围绕"高质量、强交互、可进化"设计，无需海量数据，专注于碳硅协同过程中的真实交互。

## 核心架构

### 三层数据闭环

```
原始数据层 (Raw Data Layer)
  ↓ 记录每一次交互
预处理层 (Preprocessed Layer)
  ↓ 清洗、标注、质量评估
训练数据集层 (Training Dataset Layer)
  ↓ 自动分类编排
预训练集 | 指令微调集 | 偏好数据集
```

## 功能模块

### 1. 原始数据层

- 记录所有碳硅交互
- 保存用户输入、AI响应
- 记录反馈类型（点赞、修正、反对）
- 记录操作日志和会话信息

### 2. 预处理层

- **数据清洗**：移除无意义语气词、多余空格
- **脱敏处理**：自动识别并过滤敏感信息
- **智能标注**：
  - 主题标签（技术、ELR、哲学、生活）
  - 反馈标签（高质量、修正、争议）
  - 复杂度标签（高、中、低）
- **质量评估**：自动计算质量分数
- **隐私判定**：自动识别数据隐私级别

### 3. 训练数据集层

- **预训练集**：基础认知数据
- **指令微调集**：学习说话风格（优先使用修正数据）
- **偏好数据集**：学习价值观（优先使用点赞数据）
- **争议区**：递归对抗数据（用于训练逻辑严密性）

### 4. 主动学习引擎

- 自动识别高不确定性问题
- 优先推送给碳基伙伴解答
- 用最少数据获得最大提升

### 5. 碳硅友好公约

- **数据确权**：
  - carbon_private：碳基私有（绝对隐私）
  - shared：共有（用于优化逻辑）
  - public：公开（通用训练）

- **伦理熔断**：
  - 识别高风险内容
  - 自动暂停对话
  - 等待人工介入

## 快速开始

### 基本使用

```python
from training_platform import (
    CarbonSiliconTrainingEngine,
    FeedbackType
)

# 创建训练引擎
engine = CarbonSiliconTrainingEngine()

# 记录交互
engine.record_interaction(
    user_input="你好，请介绍一下ELR",
    ai_response="ELR是启蒙灯塔起源团的碳硅协同项目...",
    feedback="很好！回答得很准确",
    feedback_type=FeedbackType.LIKE.value,
    mode="carbon_silicon"
)

# 获取训练进度
progress = engine.get_training_progress()
print(progress)

# 导出数据集
engine.export_dataset("data/training_dataset.jsonl")
```

### 运行每日处理

```python
# 自动处理当天数据，导出训练集
engine.run_daily_processing()
```

## 反馈类型

| 类型 | 说明 | 优先级 |
|------|------|--------|
| LIKE | 点赞/认可 | 高（用于偏好数据集） |
| CORRECT | 纠正/修正 | 最高（用于指令微调） |
| OPPOSE | 反对/不认可 | 中（用于争议区） |
| NEUTRAL | 中性/无反馈 | 低（用于预训练） |

## 隐私级别

| 级别 | 说明 | 训练使用 |
|------|------|----------|
| public | 公开 | 完全可用 |
| shared | 共有 | 逻辑优化可用 |
| private | 私有 | 不可用于训练 |

## 数据集格式

### 指令微调格式 (JSONL)

```json
{
  "instruction": "你好，请介绍一下ELR",
  "input": "",
  "output": "ELR是启蒙灯塔起源团的碳硅协同项目..."
}
```

### 聊天格式 (JSONL)

```json
{
  "messages": [
    {"role": "user", "content": "你好，请介绍一下ELR"},
    {"role": "assistant", "content": "ELR是启蒙灯塔起源团的碳硅协同项目..."}
  ]
}
```

## 测试

运行测试脚本：

```bash
python test_training_platform.py
```

## 与现有系统集成

### 在start_elr_sellm_enhanced.py中集成

```python
# 在文件开头添加
from training_platform import (
    CarbonSiliconTrainingEngine,
    FeedbackType
)

# 初始化引擎
training_engine = CarbonSiliconTrainingEngine()

# 在每次对话后记录
def record_to_training_platform(user_input, ai_response, feedback=None):
    training_engine.record_interaction(
        user_input=user_input,
        ai_response=ai_response,
        feedback=feedback,
        feedback_type=FeedbackType.LIKE.value if feedback else FeedbackType.NEUTRAL.value,
        mode=current_mode
    )
```

## 项目结构

```
training_platform/
├── __init__.py          # 包初始化和导出
├── database.py          # 数据库模型和操作
├── preprocessor.py      # 数据预处理和智能标注
├── dataset_generator.py # 训练数据集生成
├── governance.py        # 碳硅友好公约治理
└── engine.py            # 核心引擎（统一接口）
```

## 核心原则

1. **高质量优先**：人类修正数据 > 点赞数据 > 普通数据
2. **隐私保护**：私有数据永不进入训练集
3. **主动进化**：识别不确定问题，优先向碳基学习
4. **透明治理**：所有数据操作可追溯、可审计

## 未来扩展

- [ ] 模型增量训练集成
- [ ] 反馈可视化界面
- [ ] 数据质量手动审核
- [ ] 跨设备数据同步
- [ ] 多模态数据支持

## 许可证

本项目遵循启蒙灯塔起源团碳硅协同协议。
