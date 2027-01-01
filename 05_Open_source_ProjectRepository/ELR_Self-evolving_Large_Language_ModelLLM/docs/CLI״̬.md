# ELR-SELLM CLI 使用状态

## ✅ 当前状态

- CLI 工具已成功创建并测试通过
- 服务正在运行（端口 8083）
- 模型当前未加载（is_loaded: False）

---

## 📦 创建的文件

| 文件 | 说明 |
|------|------|
| `elr-sellm.ps1` | PowerShell CLI 脚本 |
| `elr-sellm.bat` | 批处理包装脚本（推荐使用） |
| `elr-sellm-config.json` | 配置文件 |
| `demo.bat` | 演示脚本 |
| `docs/CLI使用说明.md` | 完整使用文档 |

---

## 🚀 使用方法

### 快速开始

```bash
cd D:\ELR\ELR_Self-evolving_Large_Language_ModelLLM

# 查看帮助
elr-sellm.bat help

# 检查服务状态
elr-sellm.bat status

# 检查模型状态
elr-sellm.bat model-status

# 加载模型
elr-sellm.bat load-model

# 生成文本
elr-sellm.bat generate

# 对话
elr-sellm.bat chat

# 提交反馈
elr-sellm.bat feedback
```

### 查看演示

```bash
# 运行演示脚本
demo.bat
```

---

## 📋 完整命令列表

| 命令 | 说明 |
|------|------|
| `help` | 显示帮助信息 |
| `status` | 检查服务状态 |
| `model-status` | 获取模型状态 |
| `load-model` | 加载模型（默认：distilgpt2） |
| `unload-model` | 卸载模型 |
| `generate` | 生成文本（交互式） |
| `chat` | 对话交互（交互式） |
| `chat-history` | 获取对话历史 |
| `feedback` | 提交反馈（交互式） |
| `feedback-list` | 获取反馈列表 |
| `iteration-plan` | 获取优化计划 |
| `iteration-records` | 获取迭代历史记录 |

---

## 🔧 服务控制

如果服务未运行，请启动服务：

```bash
# 打开新终端，启动服务
cd D:\ELR\ELR_Self-evolving_Large_Language_ModelLLM
D:\Python39\python.exe -m uvicorn api.main:app --host 0.0.0.0 --port 8083
```

---

## 📝 注意事项

1. 模型需要先加载才能使用生成和对话功能
2. 使用 `load-model` 命令加载模型
3. 当前默认加载 `distilgpt2` 模型
4. 所有命令都可以使用 `elr-sellm.bat` 前缀运行

---

## 🎯 下一步

现在可以：
1. 加载模型：`elr-sellm.bat load-model`
2. 生成文本：`elr-sellm.bat generate`
3. 对话交互：`elr-sellm.bat chat`
