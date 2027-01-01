# ELR-SELLM CLI 使用说明

## 快速开始

### 方法 1：使用批处理脚本（推荐）

```bash
# 进入项目目录
cd D:\ELR\ELR_Self-evolving_Large_Language_ModelLLM

# 直接运行批处理脚本，无需担心执行策略问题
elr-sellm.bat help
elr-sellm.bat status
elr-sellm.bat generate
```

### 方法 2：绕过执行策略

```bash
# 使用 powershell 直接调用
powershell -ExecutionPolicy Bypass -File .\elr-sellm.ps1 help
powershell -ExecutionPolicy Bypass -File .\elr-sellm.ps1 status
```

### 方法 3：设置当前终端执行策略

```powershell
# 仅对当前终端生效
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force

# 现在可以直接运行
.\elr-sellm.ps1 help
```

---

## 完整命令列表

### 服务管理

| 命令 | 说明 |
|------|------|
| `start` | 启动 ELR-SELLM 服务 |
| `stop` | 停止 ELR-SELLM 服务 |
| `status` | 检查服务状态 |

### 模型管理

| 命令 | 说明 |
|------|------|
| `model-status` | 获取当前模型状态 |
| `load-model` | 加载模型（默认：distilgpt2） |
| `unload-model` | 卸载当前模型 |

### 推理

| 命令 | 说明 |
|------|------|
| `generate` | 生成文本（交互式输入提示） |
| `chat` | 对话交互（交互式输入消息） |
| `chat-history` | 获取对话历史（默认会话） |

### 反馈与迭代

| 命令 | 说明 |
|------|------|
| `feedback` | 提交反馈（交互式输入） |
| `feedback-list` | 获取反馈列表 |
| `iteration-plan` | 获取优化计划 |
| `iteration-records` | 获取迭代历史记录 |

---

## 使用示例

### 1. 检查服务状态

```bash
elr-sellm.bat status
```

### 2. 生成文本

```bash
elr-sellm.bat generate
# 按提示输入您的提示内容
```

### 3. 对话交互

```bash
elr-sellm.bat chat
# 按提示输入您的消息
```

### 4. 提交反馈

```bash
elr-sellm.bat feedback
# 按提示输入请求 ID 和评论
```

---

## 配置文件

配置文件位置：`elr-sellm-config.json`

```json
{
  "host": "localhost",
  "port": 8083,
  "api_version": "v1",
  "model": {
    "default_model": "distilgpt2",
    "load_in_8bit": true,
    "max_length": 512,
    "temperature": 0.7,
    "top_p": 0.9
  },
  "logging": {
    "level": "INFO",
    "format": "json"
  },
  "database": {
    "path": "./data/elr-sellm.db"
  }
}
```

---

## 如果服务未启动

如果您看到错误，请先确保服务已启动：

```bash
# 打开新终端，启动服务
cd D:\ELR\ELR_Self-evolving_Large_Language_ModelLLM
D:\Python39\python.exe -m uvicorn api.main:app --host 0.0.0.0 --port 8083
```

---

## 文件说明

| 文件 | 说明 |
|------|------|
| `elr-sellm.ps1` | PowerShell 脚本（需绕过执行策略） |
| `elr-sellm.bat` | 批处理包装脚本（推荐使用） |
| `elr-sellm-config.json` | 配置文件 |
