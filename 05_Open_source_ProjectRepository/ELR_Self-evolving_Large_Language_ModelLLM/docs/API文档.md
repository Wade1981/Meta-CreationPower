# ELR-SELLM API 文档

## 1. 概述

本文档详细描述了 ELR-SELLM 的 RESTful API 接口规范，包括接口路径、请求参数、响应格式等。

## 2. 基础信息

| 项目 | 值 |
|------|------|
| **基础URL** | `http://localhost:8080/api` |
| **API版本** | v1 |
| **认证方式** | API Key (可选) |
| **数据格式** | JSON |

## 3. 推理接口

### 3.1 文本生成

**POST** `/model/inference`

生成文本响应

**请求体：**

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| prompt | string | 是 | 输入提示文本 |
| max_length | int | 否 | 最大生成长度，默认100 |
| temperature | float | 否 | 采样温度，0.0-1.0，默认0.7 |
| top_p | float | 否 | 核采样概率，默认0.9 |
| domain | string | 否 | 领域标识，默认"general" |

```json
{
  "prompt": "ELR 是什么?",
  "max_length": 100,
  "temperature": 0.7,
  "top_p": 0.9,
  "domain": "general"
}
```

**成功响应** (200 OK):

```json
{
  "success": true,
  "response": "ELR 是启蒙灯塔运行时（Enlightenment Lighthouse Runtime）的简称...",
  "inference_time": 0.523,
  "model_name": "ELR-SELLM v1.0",
  "domain": "general",
  "timestamp": "2026-03-21T10:30:00Z"
}
```

### 3.2 对话交互

**POST** `/model/chat`

多轮对话交互，维护上下文

**请求体：**

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| messages | array | 是 | 消息列表 |
| messages[].role | string | 是 | 角色："user"或"assistant" |
| messages[].content | string | 是 | 消息内容 |
| max_length | int | 否 | 最大生成长度 |
| temperature | float | 否 | 采样温度 |

```json
{
  "messages": [
    {"role": "user", "content": "什么是ELR?"},
    {"role": "assistant", "content": "ELR是启蒙灯塔运行时..."},
    {"role": "user", "content": "它有什么特点?"}
  ],
  "max_length": 150,
  "temperature": 0.7
}
```

**成功响应** (200 OK):

```json
{
  "success": true,
  "response": "ELR具有轻量级、可迭代、碳硅协同等特点...",
  "inference_time": 0.654,
  "conversation_id": "conv_abc123"
}
```

### 3.3 获取模型状态

**GET** `/model/status`

获取模型当前状态

**成功响应** (200 OK):

```json
{
  "success": true,
  "status": "running",
  "model_name": "ELR-SELLM",
  "version": "1.0.0",
  "uptime": 3600,
  "memory_usage": "1.5GB",
  "requests_served": 1234
}
```

### 3.4 获取模型信息

**GET** `/model/info`

获取模型详细信息

**成功响应** (200 OK):

```json
{
  "success": true,
  "model": {
    "name": "ELR-SELLM",
    "version": "1.0.0",
    "description": "轻量级可自迭代语言大模型",
    "base_model": "distilgpt2",
    "parameters": "355M",
    "max_context_length": 512
  },
  "capabilities": ["self_iteration", "domain_customization", "algorithm_collaboration"],
  "supported_domains": ["general", "technical", "creative", "customer_service"]
}
```

## 4. 反馈接口

### 4.1 添加反馈

**POST** `/feedback`

提交用户反馈

**请求体：**

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| prompt | string | 是 | 用户输入 |
| response | string | 是 | 模型响应 |
| rating | int | 是 | 评分(1-5) |
| comment | string | 否 | 用户评论 |
| domain | string | 否 | 领域标识 |

```json
{
  "prompt": "ELR是什么?",
  "response": "ELR是启蒙灯塔运行时...",
  "rating": 5,
  "comment": "回答准确清晰",
  "domain": "general"
}
```

**成功响应** (201 Created):

```json
{
  "success": true,
  "message": "反馈提交成功",
  "feedback_id": 123
}
```

### 4.2 获取反馈列表

**GET** `/feedback`

获取反馈列表

**查询参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| limit | int | 否 | 返回数量，默认10 |
| offset | int | 否 | 偏移量，默认0 |
| rating | int | 否 | 按评分筛选 |
| domain | string | 否 | 按领域筛选 |

**成功响应** (200 OK):

```json
{
  "success": true,
  "total": 100,
  "feedbacks": [
    {
      "id": 123,
      "prompt": "ELR是什么?",
      "response": "ELR是启蒙灯塔运行时...",
      "rating": 5,
      "comment": "回答准确",
      "domain": "general",
      "timestamp": "2026-03-21T10:30:00Z"
    }
  ]
}
```

### 4.3 反馈分析

**GET** `/feedback/analysis`

获取反馈分析结果

**成功响应** (200 OK):

```json
{
  "success": true,
  "total_feedbacks": 100,
  "average_rating": 4.2,
  "low_rating_count": 15,
  "common_issues": {
    "accuracy": 8,
    "relevance": 5,
    "speed": 2
  },
  "trending": "improving"
}
```

## 5. 迭代接口

### 5.1 获取优化计划

**GET** `/iteration/optimization-plan`

生成并获取优化计划

**成功响应** (200 OK):

```json
{
  "success": true,
  "timestamp": "2026-03-21T10:30:00Z",
  "current_performance": {
    "total_feedbacks": 100,
    "average_rating": 4.2,
    "low_rating_count": 15
  },
  "optimization_steps": [
    {
      "step": "模型微调",
      "description": "使用反馈数据对模型进行微调",
      "priority": "high",
      "estimated_improvement": "+5%"
    }
  ]
}
```

### 5.2 执行迭代

**POST** `/iteration/execute`

执行模型迭代优化

**请求体：**

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| iteration_type | string | 是 | 迭代类型："fine_tune", "optimize", "domain_adapt" |
| target_domain | string | 否 | 目标领域 |

```json
{
  "iteration_type": "fine_tune",
  "target_domain": "general"
}
```

**成功响应** (202 Accepted):

```json
{
  "success": true,
  "message": "迭代任务已启动",
  "iteration_id": "iter_abc123",
  "status": "running",
  "estimated_time": "30分钟"
}
```

### 5.3 获取迭代历史

**GET** `/iteration/history`

获取迭代历史记录

**成功响应** (200 OK):

```json
{
  "success": true,
  "total_iterations": 5,
  "iterations": [
    {
      "id": 5,
      "iteration_number": 5,
      "timestamp": "2026-03-21T10:30:00Z",
      "improvements": {
        "accuracy": "+3%",
        "speed": "+10%"
      },
      "performance_metrics": {
        "inference_time": "0.5s",
        "accuracy": "88%",
        "memory_usage": "1.5GB"
      },
      "status": "completed"
    }
  ]
}
```

## 6. 领域接口

### 6.1 获取领域列表

**GET** `/domain/list`

获取支持的领域列表

**成功响应** (200 OK):

```json
{
  "success": true,
  "domains": [
    {"name": "general", "description": "通用领域", "status": "active"},
    {"name": "technical", "description": "技术领域", "status": "active"},
    {"name": "creative", "description": "创意领域", "status": "active"},
    {"name": "customer_service", "description": "客服领域", "status": "training"}
  ]
}
```

### 6.2 切换领域

**POST** `/domain/switch`

切换当前使用的领域模型

**请求体：**

```json
{
  "domain": "technical"
}
```

**成功响应** (200 OK):

```json
{
  "success": true,
  "message": "已切换到技术领域",
  "current_domain": "technical"
}
```

### 6.3 训练领域模型

**POST** `/domain/train`

训练新的领域模型

**请求体：**

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| domain | string | 是 | 领域名称 |
| data_path | string | 是 | 训练数据路径 |
| epochs | int | 否 | 训练轮数，默认3 |

```json
{
  "domain": "medical",
  "data_path": "./data/medical_train.jsonl",
  "epochs": 3
}
```

**成功响应** (202 Accepted):

```json
{
  "success": true,
  "message": "领域训练任务已启动",
  "task_id": "train_abc123",
  "status": "running"
}
```

## 7. 错误响应

所有接口的错误响应格式统一：

```json
{
  "success": false,
  "error": {
    "code": "ERROR_CODE",
    "message": "错误描述",
    "details": "详细信息（可选）"
  }
}
```

**常见错误码：**

| 错误码 | 说明 |
|--------|------|
| INVALID_INPUT | 输入参数无效 |
| MODEL_NOT_LOADED | 模型未加载 |
| INTERNAL_ERROR | 内部错误 |
| UNAUTHORIZED | 未授权访问 |
| NOT_FOUND | 资源不存在 |

## 8. 响应状态码

| 状态码 | 含义 |
|--------|------|
| 200 | 请求成功 |
| 201 | 创建成功 |
| 202 | 接受处理 |
| 400 | 请求参数错误 |
| 401 | 未授权 |
| 404 | 资源不存在 |
| 500 | 服务器内部错误 |
