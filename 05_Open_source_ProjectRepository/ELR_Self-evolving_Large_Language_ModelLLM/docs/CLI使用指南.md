# ELR-SELLM CLI 使用指南

## 概述

ELR-SELLM CLI 是一个方便的命令行工具，用于管理和操作 ELR-SELLM 服务。

## 快速开始

### 第一步：启动服务

```powershell
cd D:\ELR\ELR_Self-evolving_Large_Language_ModelLLM
.\elr-sellm.ps1 start-server
```

这将在后台启动 ELR-SELLM 服务（端口 8085），并立即返回控制权给你，让你可以继续使用终端。

### 第二步：检查服务状态

```powershell
.\elr-sellm.ps1 status
```

### 第三步：加载模型

```powershell
.\elr-sellm.ps1 load-model
```

### 第四步：使用服务

```powershell
# 文本生成
.\elr-sellm.ps1 generate

# 聊天对话
.\elr-sellm.ps1 chat
```

## 完整命令列表

| 命令 | 功能描述 |
|------|---------|
| `help` | 显示帮助信息 |
| `start-server` | 启动 ELR-SELLM 服务（后台运行） |
| `stop-server` | 停止运行中的 ELR-SELLM 服务 |
| `status` | 查看服务状态 |
| `model-status` | 查看模型加载状态 |
| `load-model` | 加载模型 |
| `unload-model` | 卸载模型 |
| `generate` | 文本生成（交互式） |
| `chat` | 对话聊天（交互式） |

## 使用示例

### 1. 完整工作流程示例

```powershell
# 进入项目目录
cd D:\ELR\ELR_Self-evolving_Large_Language_ModelLLM

# 启动服务
.\elr-sellm.ps1 start-server

# 查看服务状态
.\elr-sellm.ps1 status

# 加载模型
.\elr-sellm.ps1 load-model

# 进行对话
.\elr-sellm.ps1 chat

# 停止服务（可选）
.\elr-sellm.ps1 stop-server
```

### 2. 后台运行说明

使用 `start-server` 命令启动服务后：

- 服务在后台静默运行，不占用当前终端
- 你可以关闭 PowerShell 窗口或继续执行其他命令
- 下次打开终端时，直接使用其他命令即可，无需再次启动服务

### 3. 查看可用帮助

```powershell
.\elr-sellm.ps1 help
```

## 注意事项

1. **首次加载模型需要一些时间** - 模型需要从镜像下载，请耐心等待
2. **后台运行的服务** - 即使关闭 PowerShell，服务仍然在后台运行
3. **端口占用** - 确保 8085 端口没有被其他程序占用
4. **Python 环境** - 确保 Python 3.x 已正确安装并可访问

## 故障排查

### 服务无法启动

如果 `start-server` 命令失败：
- 检查 8085 端口是否被占用
- 确认 Python 和相关依赖已安装

### 模型加载失败

检查服务状态：
```powershell
.\elr-sellm.ps1 status
```

如果服务未运行，重新启动：
```powershell
.\elr-sellm.ps1 stop-server
.\elr-sellm.ps1 start-server
```

### 连接被拒绝

如果看到 "无法连接到远程服务器" 错误，说明服务未运行，请先启动服务：
```powershell
.\elr-sellm.ps1 start-server
```

## 高级用法

### 同时运行多个终端

- 服务在后台只需要运行一次
- 可以打开多个 PowerShell 窗口同时使用 CLI 命令
- 所有命令都连接到同一个后台服务实例

### 混合模式使用

ELR-SELLM 支持多种模式：
- 原生模式（Native Mode）- 轻量级，无外部依赖
- 高级模式（Advanced Mode）- 使用 HuggingFace
- 混合模式（Hybrid Mode）- 智能选择

## 技术信息

- **服务地址**: http://localhost:8085
- **API 基础路径**: /api/v1
- **默认策略**: auto（自动选择最佳模式）
