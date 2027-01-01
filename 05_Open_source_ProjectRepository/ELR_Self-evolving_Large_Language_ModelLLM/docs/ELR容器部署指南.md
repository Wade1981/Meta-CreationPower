# ELR-SELLM ELR容器部署指南

## 1. 部署概述

本文档描述了 ELR-SELLM 模型在 ELR 容器中的部署方案。ELR 容器提供两种模型部署模式：

| 模式 | 描述 | 当前状态 |
|------|------|---------|
| **模式一：模型属性配置模式** | 通过 `model_properties.json` 配置文件定义模型元数据 | ✅ 配置完成 |
| **模式二：项目部署模式** | 通过 ProjectManager 部署到沙箱 | ⚠️ 需要沙箱权限 |

## 2. 已完成的配置

### 2.1 model_properties.json 配置

**位置**：`D:\ELR\ELR_Self-evolving_Large_Language_ModelLLM\model_properties.json`

```json
{
  "model_name": "ELR-SELLM",
  "version": "1.0.0",
  "description": "ELR Self-evolving Large Language Model",
  "type": "text",
  "dependencies": {
    "python": "3.9",
    "pip": ["torch==2.0.0", "transformers==4.30.0", ...]
  },
  "resources": {
    "cpu": {"min_cores": 2, "recommended_cores": 4},
    "memory": {"min_ram": "2G", "recommended_ram": "4G"},
    "gpu": {"required": false}
  },
  "entry_points": {
    "api": "python -m uvicorn api.main:app --host 0.0.0.0 --port 8080",
    "cli": "python -c \"...\"",
    "inference": "python -c \"...\""
  }
}
```

### 2.2 ELR 配置文件

**位置**：`D:\ELR\EnlightenmentLighthouseRuntime\elr_config.yaml`

```yaml
data_dir: "D:\\ELR\\EnlightenmentLighthouseRuntime\\data"
file_directories:
  models: "D:\\ELR\\ELR_Self-evolving_Large_Language_ModelLLM"
python_versions:
  "3.9": "D:\\Python39\\python.exe"
```

## 3. 当前可行的部署方案

### 方案一：直接启动 API 服务（推荐）

```bash
# 进入项目目录
cd D:\ELR\ELR_Self-evolving_Large_Language_ModelLLM

# 启动服务
D:\Python39\python.exe -m uvicorn api.main:app --host 0.0.0.0 --port 8080

# 验证服务
curl http://localhost:8080/api/v1/health
```

**服务状态**：✅ 已成功验证运行

### 方案二：通过 ELR CLI（需要沙箱权限配置）

```bash
# 设置环境变量
$env:ELR_CONFIG="D:\ELR\EnlightenmentLighthouseRuntime\elr_config.yaml"

# 启动 ELR 运行时
cd D:\ELR\EnlightenmentLighthouseRuntime
.\elr.exe start

# 创建沙箱
.\elr.exe sandbox create --container sellm-container

# 启动沙箱（需要正确配置沙箱权限）
.\elr.exe sandbox start --sandbox-id <sandbox-id>

# 加载模型
.\elr.exe sandbox load-model --sandbox-id <sandbox-id> --model-id elr-sellm

# 运行模型
.\elr.exe sandbox run-model --sandbox-id <sandbox-id> --model-id elr-sellm
```

**当前状态**：⚠️ 沙箱启动需要配置自定义沙箱规则

## 4. ELR 容器部署流程

```
┌─────────────────────────────────────────────────────────────┐
│                    ELR 容器部署流程                         │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  1. 准备配置文件                                             │
│     └── model_properties.json                               │
│     └── elr_config.yaml                                     │
│                      │                                      │
│                      ▼                                      │
│  2. 启动 ELR 运行时                                          │
│     └── elr.exe start                                       │
│                      │                                      │
│                      ▼                                      │
│  3. 创建沙箱容器                                             │
│     └── elr.exe sandbox create --container <name>           │
│                      │                                      │
│                      ▼                                      │
│  4. 启动沙箱                                                 │
│     └── elr.exe sandbox start --sandbox-id <id>            │
│                      │                                      │
│                      ▼                                      │
│  5. 加载模型到沙箱                                           │
│     └── elr.exe sandbox load-model --model-id elr-sellm    │
│                      │                                      │
│                      ▼                                      │
│  6. 运行模型                                                 │
│     └── elr.exe sandbox run-model --entry-point api        │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

## 5. 配置文件说明

### 5.1 model_properties.json 字段

| 字段 | 类型 | 说明 |
|------|------|------|
| model_name | string | 模型名称 |
| version | string | 版本号 |
| type | string | 模型类型 (text/image/audio/video) |
| dependencies.python | string | Python版本要求 |
| dependencies.pip | array | pip依赖包列表 |
| resources.cpu.min_cores | int | 最小CPU核心数 |
| resources.memory.min_ram | string | 最小内存要求 |
| entry_points | object | 可执行入口点命令 |

### 5.2 elr_config.yaml 字段

| 字段 | 说明 |
|------|------|
| data_dir | ELR数据目录 |
| plugin_dir | 插件目录 |
| network.api_ports | API端口配置 |
| python_versions | Python版本映射 |
| file_directories.models | 模型目录路径 |

## 6. 服务验证

### 健康检查

```bash
curl http://localhost:8080/api/v1/health
```

**预期响应**：
```json
{
  "status": "healthy",
  "service": "ELR-SELLM",
  "version": "1.0.0"
}
```

### 文本生成测试

```bash
curl -X POST "http://localhost:8080/api/v1/generate" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Hello, ELR-SELLM!", "max_length": 50}'
```

## 7. 注意事项

### 沙箱权限问题

当前 ELR 容器访问 `C:\Users\Administrator\.elr` 目录时遇到权限限制。需要在 Trae 设置中配置自定义沙箱规则：

1. 打开 Trae 设置
2. 导航到 Conversation -> Custom Sandbox Configuration
3. 添加允许访问的目录规则：
   - `D:\ELR\*`
   - `D:\Python39\*`

### 环境变量配置

```bash
# 设置 ELR 配置路径
$env:ELR_CONFIG="D:\ELR\EnlightenmentLighthouseRuntime\elr_config.yaml"

# 设置数据目录（可选）
$env:ELR_DATA_DIR="D:\ELR\EnlightenmentLighthouseRuntime\data"
```

## 8. 部署状态总结

| 项目 | 状态 | 说明 |
|------|------|------|
| ELR 运行时 | ✅ 运行中 | 端口 16888 |
| ELR-SELLM API | ✅ 运行中 | 端口 8080 |
| model_properties.json | ✅ 已配置 | 完整配置 |
| 沙箱创建 | ✅ 成功 | 创建 sellm-container |
| 沙箱启动 | ⚠️ 需要权限 | 需配置沙箱规则 |
| 模型加载 | ⏳ 待执行 | 沙箱启动后执行 |

## 9. 下一步操作

1. **配置沙箱权限**：在 Trae 设置中添加自定义沙箱规则
2. **启动沙箱**：`elr.exe sandbox start --sandbox-id <id>`
3. **加载模型**：`elr.exe sandbox load-model --model-id elr-sellm`
4. **验证部署**：测试模型推理功能

---

**文档生成时间**：2026-05-20
**部署状态**：API服务已运行，沙箱部署待配置权限
