# ELR-SELLM: 完全自主模式指南

## 概述

ELR-SELLM 现在提供两种运行模式：

1. **原生模式 (Native Mode)** - 纯Python实现，无外部AI依赖，可完全离线运行
2. **高级模式 (Advanced Mode)** - 使用HuggingFace，依赖外部模型

## 快速开始

### 1. 原生模式 - 最小化依赖

安装最小化依赖：
```bash
pip install -r requirements-native.txt
```

使用原生模式运行：
```bash
# 启动API服务
python -m uvicorn api.main:app --host 0.0.0.0 --port 8085

# 使用原生模式加载模型
POST /api/v1/model/load?mode=native
```

测试原生模式：
```bash
python test_native_simple.py
```

### 2. 高级模式 - 增强性能

安装完整依赖：
```bash
pip install -r requirements.txt
```

使用高级模式运行：
```bash
# 启动API服务
python -m uvicorn api.main:app --host 0.0.0.0 --port 8085

# 使用高级模式加载模型
POST /api/v1/model/load?model_name=distilgpt2&mode=advanced
```

## 模式对比

| 特性 | 原生模式 | 高级模式 |
|------|---------|---------|
| 外部依赖 | 无 | 有 (HuggingFace, torch等) |
| 离线运行 | 是 | 否 (首次需要下载) |
| 性能 | 基础 | 高 |
| 语言生成 | Markov链 | 真实大模型 |
| 内存需求 | 小 | 大 |

## API使用方法

### 健康检查
```bash
GET /api/v1/health
```

响应会显示可用的模式。

### 加载模型
```bash
# 原生模式
POST /api/v1/model/load?mode=native

# 高级模式
POST /api/v1/model/load?model_name=distilgpt2&mode=advanced&load_in_8bit=false
```

### 查看加载进度
```bash
GET /api/v1/model/progress
```

### 生成文本
```bash
POST /api/v1/generate
Content-Type: application/json

{
  "prompt": "Hello, my name is",
  "max_length": 100,
  "temperature": 0.7
}
```

### 对话聊天
```bash
POST /api/v1/chat
Content-Type: application/json

{
  "conversation_id": "1234",
  "message": "Hello, how are you?",
  "max_length": 256
}
```

## 原生模型技术说明

### MarkovLanguageModel
- 使用n-gram马尔可夫链生成文本
- 内置基础训练语料库
- 支持温度参数调节

### SimpleChatModel
- 基于规则和模板的对话系统
- 支持意图识别
- 内置回复模板库

## 文件说明

### 新增文件
- `model/native_model.py` - 纯Python原生模型实现
- `requirements-native.txt` - 原生模式最小化依赖
- `test_native_simple.py` - 原生模式测试脚本
- `test_native_mode.py` - 更全面的测试

### 更新文件
- `model/model.py` - ELRSELLM主类，支持双模式
- `api/main.py` - API服务，支持模式选择

## 测试结果

原生模式测试通过：
- ✓ 模型导入成功
- ✓ 文本生成工作正常
- ✓ 聊天功能正常
- ✓ API集成成功

## 最佳实践

1. **开发/原型阶段** - 使用原生模式，无需外部依赖
2. **生产/高性能** - 使用高级模式，获得更好效果
3. **离线环境** - 必须使用原生模式

## 架构说明

```
ELR-SELLM
├── Native Mode (纯Python)
│   ├── MarkovLanguageModel
│   └── SimpleChatModel
└── Advanced Mode (HuggingFace)
    ├── AutoModelForCausalLM
    └── AutoTokenizer
```

## 下一步

- 可以扩展原生模式的训练语料库
- 可以优化聊天模板
- 可以添加更多原生算法

---
版本: 2.0.0
日期: 2026-05-21
