# ELR-SELLM 快速开始指南

## 🚀 最简单的方式 - 使用启动菜单！

### 只需运行一个命令：
```bash
cd D:\ELR\ELR_Self-evolving_Large_Language_ModelLLM
python start.py
```

然后你会看到一个菜单，选择你想做什么！

---

## 📋 菜单选项说明

| 选项 | 功能 | 说明 |
|------|------|------|
| **1** | 聊天 | 规则模式的AI聊天机器人 |
| **2** | 测试神经网络 | 观看从零训练的神经网络学习XOR问题 |
| **3** | 了解神经网络 | 查看我们的神经网络技术说明 |
| **4** | 快速聊天 | 简单快速的聊天模式 |
| **0** | 退出 | 退出程序 |

---

## 🧪 你也可以直接运行单个脚本

### 1. 测试神经网络
```bash
python test_neural_network.py
```

这会：
- 创建一个从零实现的神经网络
- 训练它学习XOR问题
- 展示训练过程和结果

### 2. 与AI聊天
```bash
python test_chat_simple.py
```

这会：
- 启动规则模式的聊天机器人
- 你可以和它对话
- 它会记住对话内容

### 3. 使用API服务（旧版）
```bash
# 启动服务
python -m uvicorn api.main:app --host 0.0.0.0 --port 8085

# 或者使用PowerShell脚本
powershell -ExecutionPolicy Bypass -File .\elr-sellm.ps1 start-server
```

---

## 📁 项目文件结构

```
ELR_Self-evolving_Large_Language_ModelLLM/
├── start.py                    # ⭐ 启动菜单（推荐使用）
├── test_neural_network.py      # 神经网络测试
├── test_chat_simple.py         # 聊天测试
├── chat_neural.py              # 神经网络聊天
├── model/
│   ├── native_model.py         # 规则模式模型
│   └── neural_network.py       # 🧠 纯Python神经网络
├── api/                        # API服务
├── docs/                       # 文档目录
│   ├── NEURAL_NETWORK_GUIDE.md # 神经网络详细指南
│   └── README.md               # 总文档索引
└── ...
```

---

## 🎯 现在从哪里开始？

**推荐顺序：**

1. **首先，运行启动菜单**
   ```bash
   python start.py
   ```

2. **选择选项 2** - 测试神经网络
   - 观看真实的神经网络从零开始学习
   - 不需要任何外部依赖

3. **选择选项 4** - 快速聊天
   - 和AI进行简单对话
   - 体验我们的技术

4. **选择选项 3** - 了解技术细节
   - 了解我们是如何实现的
   - 查看核心代码

---

## 💡 提示

### 在聊天时的命令
- 输入 `quit` 或 `exit` - 退出聊天
- 输入 `info` - 查看当前模型信息

### 关于神经网络
- 我们的神经网络是**纯Python从零实现**的
- **不需要** TensorFlow, PyTorch 或其他外部库
- 它解决了XOR问题，这是一个经典的AI基准测试

---

## 🎊 祝你玩得开心！

试试启动菜单，体验我们从零构建的AI系统！
