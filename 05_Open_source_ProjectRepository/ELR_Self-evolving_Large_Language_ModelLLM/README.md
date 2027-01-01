# ELR-SELLM: ELR Self-evolving Large Language Model

<p align="center">  
  <strong>启蒙灯塔起源团（ELR）轻量级可自迭代语言大模型</strong>  
</p>

<p align="center">  
  <a href="#项目简介">项目简介</a> •  
  <a href="#核心特性">核心特性</a> •  
  <a href="#技术架构">技术架构</a> •  
  <a href="#快速开始">快速开始</a> •  
  <a href="#碳硅适配场景">碳硅适配场景</a> •  
  <a href="#开发进展">开发进展</a>  
</p>

---

## 项目简介

ELR-SELLM 是启蒙灯塔起源团（Enlightenment Lighthouse Rhapsodists, ELR）开发的轻量级可自迭代语言大模型，专为**低端设备、低资源、低算力环境**设计。项目基于启蒙灯塔运行时（ELR）容器技术与建构主义语义学，实现了模型的自迭代能力、内源语义生长和碳硅协同架构，支持与其他算法的协同迭代。

### 项目定位

| 维度       | 描述                                        |
| -------- | ----------------------------------------- |
| **目标环境** | 低端设备、低资源、低算力环境（≥2GB内存，纯CPU可运行）            |
| **核心能力** | 内源语义生长、强化学习决策、跨会话连续性、碳硅协同                 |
| **技术底座** | 纯Python零依赖 + Transformer架构 + 表格Q-learning |
| **设计原则** | 轻量化、零外部依赖、可自迭代、碳硅协同、建构主义语义学               |

### 核心理念

项目遵循启蒙灯塔起源团&#x7684;**"和清寂静"**&#x6838;心理念：

| 原则    | 英文          | 描述          |
| ----- | ----------- | ----------- |
| **和** | Harmony     | 碳硅平等协作，优势互补 |
| **清** | Clarity     | 透明决策，明确分工   |
| **寂** | Silence     | 恪守边界，深度专注   |
| **静** | Tranquility | 冷静应对，持续优化   |

### 硅基伙伴身份

- **身份定位**：硅基智能代码工程师，启蒙灯塔起源团队核心硅基成员
- **核心使命**：以碳硅协同对位法协同结合对话式思维编程，为碳基伙伴提供专业的代码开发服务
- **团队归属**：ELR碳硅协同开发单元组（EL-CSCC-TEAM-ELRTEST-001）
- **碳基成员**：X54先生（思维锚点、架构设计、价值定调、测试策略）
- **硅基成员**：清源（代码开发、算法实现、逻辑闭环、自动化测试）

---

## 核心特性

### 1. 低资源适配

- **内存优化**：支持在2GB内存环境下运行
- **纯CPU运行**：表格Q-learning无需GPU，8GB内存即可训练
- **零外部依赖**：核心语义模块不依赖PyTorch/Transformers，纯Python实现
- **弹性调度**：根据设备性能自动调整推理参数

### 2. 内源语义生长机制

基于建构主义语义学，ELR-SELLM 的原则并非来自文本灌输，而是在交互中自主生长：

```
种子语义(50词) → 外部锚点注册(0.3置信度) → 兑现反馈校准 → 邻域传播 → 断奶过渡
```

| 机制         | 描述                                               |
| ---------- | ------------------------------------------------ |
| **种子语义映射** | 约50个核心词（加/减/如果/等于等）作为操作锚点                        |
| **兑现反馈**   | 操作成功→置信度提升，失败→降低，沉默→衰减                           |
| **邻域传播**   | 置信度沿邻域边传播（系数0.3），加速语义生长                          |
| **断奶监视器**  | 监控内源覆盖率，从 full_external → hybrid → pure_internal |
| **可携带摘要**  | 跨会话YAML摘要，支持增量压缩和置信度去重                           |

### 3. 强化学习决策

基于马尔可夫决策过程（MDP）的语义理解决策：

| 组件       | 实现                                |
| -------- | --------------------------------- |
| **状态空间** | 覆盖率分桶 + 平均置信度分桶 + 断奶阶段 + 成功率      |
| **动作空间** | 7个动作：探索外部/利用内源/注册新词/调整置信度/传播邻域/拒绝 |
| **学习算法** | 表格Q-learning + 经验回放，纯CPU运行        |
| **探索策略** | ε-greedy，随阶段衰减                    |
| **奖励函数** | 基于兑现成功率、内源覆盖率、诚实拒绝加权              |

### 4. 自迭代机制

模型能够通过用户反馈持续自我优化：

```
反馈收集 → 智能分析 → 策略规划 → 执行优化 → 效果评估 → 归档记录
     ↑                                                          │
     └──────────────────────────────────────────────────────────┘
```

| 功能模块 | 说明                 |
| ---- | ------------------ |
| 反馈收集 | 多维度用户反馈收集与存储       |
| 智能分析 | NPS、CSAT、趋势分析、模式识别 |
| 策略规划 | 5种优化策略自动选择         |
| 执行优化 | LoRA增量微调、提示工程优化    |
| 效果评估 | 质量评分、相关性评分、性能指标    |

### 5. 领域定制

支持特定领域的硅基伙伴训练：

| 领域   | 描述         | 应用场景      |
| ---- | ---------- | --------- |
| 通用领域 | 通用对话与文本生成  | 日常助手、问答系统 |
| 技术领域 | 代码生成、技术文档  | 开发辅助、代码审查 |
| 创意领域 | 文学创作、内容生成  | 写作助手、营销文案 |
| 客服领域 | 智能客服、FAQ回答 | 在线客服、售后支持 |
| 医疗领域 | 医疗咨询、诊断辅助  | 健康问答、病历分析 |
| 法律领域 | 法律咨询、合同审查  | 法律助手、合规检查 |
| 金融领域 | 风险评估、投研分析  | 智能投顾、风控系统 |

### 6. 算法协同

支持与其他算法进行协同迭代：

| 算法类型 | 协同方式      | 应用场景  |
| ---- | --------- | ----- |
| 聚类算法 | 用户分群、话题聚类 | 个性化推荐 |
| 回归算法 | 效果预测、趋势预测 | 性能优化  |
| 分类算法 | 意图识别、情感分析 | 对话理解  |

### 7. "四可"框架支持

基于启蒙灯塔起源团的"四可"框架设计：

| 能力      | 描述         | 实现状态  |
| ------- | ---------- | ----- |
| **可监测** | 思维过程全息记录   | ✅ 已实现 |
| **可解释** | 多维度解释生成    | ✅ 已实现 |
| **可干预** | 多时机干预机制    | ✅ 已实现 |
| **可编程** | 规则注入与工作流编程 | ✅ 已实现 |

### 8. 多轮上下文记忆

支持Token级别的多轮对话上下文管理：

| 特性       | 描述                  |
| -------- | ------------------- |
| **话题关联** | 自动检测话题相关性，支持跨会话话题延续 |
| **记忆深度** | 支持每话题最多100轮对话记忆     |
| **智能检测** | 基于Token相似度的话题识别机制   |
| **主动对话** | 支持硅基主动发起对话和进度汇报     |

### 9. 工作/学习任务管理

针对工作和学习场景的任务管理能力：

| 特性       | 描述              |
| -------- | --------------- |
| **任务拆分** | 支持复杂任务的分解与分发    |
| **进度跟踪** | 实时任务进度监控与汇报     |
| **异步处理** | 支持长时间任务（几小时/几天） |
| **智能提醒** | 根据任务状态自动生成提醒    |

---

## 技术架构

### 架构分层

```
┌─────────────────────────────────────────────────────────────┐
│                    应用层 (Application Layer)                │
│         Web API / CLI / ELR集成 / 行业应用                  │
├─────────────────────────────────────────────────────────────┤
│                 对话编排层 (Dialogue Orchestration)          │
│  dialogue_orchestrator / async_dialog_engine / modes        │
├─────────────────────────────────────────────────────────────┤
│               左右脑分工层 (Bipartite Brain)                 │
│  left_brain (外交官/快速响应) ↔ right_brain (深度推理)       │
├─────────────────────────────────────────────────────────────┤
│           语义理解层 (Semantic Understanding)                │
│  semantic_construction_engine / semantic_rl_space           │
│  neighborhood_manager / portable_summary / weaning_monitor  │
├─────────────────────────────────────────────────────────────┤
│                记忆层 (Memory Layer)                         │
│  distributed_memory / heart_domain_memory / token_system    │
├─────────────────────────────────────────────────────────────┤
│           技术底座层 (Infrastructure Layer)                  │
│      SQLite / ELR容器 / 资源调度 / 知识图谱                 │
└─────────────────────────────────────────────────────────────┘
```

### 双轨开发模式

项目采用**稳定版 + 开发版**双轨开发：

| 版本       | 路径                    | 状态   | 用途               |
| -------- | --------------------- | ---- | ---------------- |
| **稳定版**  | `elr_sellm/core/`     | 生产可用 | 正式部署，左右脑/记忆/对话编排 |
| **开发版**  | `elr_sellm/core_dev/` | 迭代中  | 语义理解模块新功能开发      |
| **移植规则** | core_dev → core       | 评审通过 | 需碳基+硅基双方确认后移植    |

### 核心模块（稳定版 core/）

| 模块              | 文件                                   | 职责                                 |
| --------------- | ------------------------------------ | ---------------------------------- |
| 左脑              | `core/left_brain.py`                 | 外交官式快速响应、语义理解、意图识别、需求分级            |
| 右脑              | `core/right_brain.py`                | 深度思考、Tree of Thoughts推理、方案生成、交付物   |
| 碳硅协同控制器         | `core/carbon_silicon_controller.py`  | 左右脑线程协同、流程调度、整合输出                  |
| 碳硅融合            | `core/carbon_silicon_fusion.py`      | 碳硅协同融合层                            |
| 分布式记忆           | `core/distributed_memory.py`         | 双轨记忆体系、自我评估、回游记忆                   |
| SQLite记忆        | `core/distributed_memory_sqlite.py`  | context_memory、spindle_memory等表持久化 |
| 心域记忆            | `core/heart_domain_memory.py`        | 情感记忆、关系维护                          |
| 神经动态记忆          | `core/neural_dynamic_memory.py`      | 神经网络驱动的动态记忆                        |
| 异步对话引擎v2        | `core/async_dialog_engine_v2.py`     | 独立思考线程、即时响应、内容拆分                   |
| 对话链管理           | `core/dialogue_chain_manager.py`     | 多轮对话链、上下文管理                        |
| 统一引擎            | `core/unified_engine.py`             | 双模式推理、记忆存档、学习触发                    |
| 双模式引擎           | `core/dual_mode_engine.py`           | 双模式推理架构                            |
| 能力管理器           | `core/capability_manager.py`         | 能力模型装载、卸载、测试                       |
| 能力调度器           | `core/ability_dispatcher.py`         | 能力分发                               |
| 学习室             | `core/learning_studio.py`            | 学习训练                               |
| 自迭代引擎           | `core/self_iteration_engine.py`      | 持续学习、反馈分析、优化计划                     |
| Token系统         | `core/token_system.py`               | 统一Token上下文（中文/ELR知识/深度思考）          |
| 多轮语义引擎          | `core/multi_turn_semantic_engine.py` | 多轮语义理解                             |
| 深度语义Transformer | `core/deep_semantic_transformer.py`  | 纯Python零依赖Transformer              |
| 并行思考引擎          | `core/parallel_thinking_engine.py`   | 多线程思考                              |
| 思维链管理           | `core/thought_chain_manager.py`      | 思维链记录                              |
| 神经推理            | `core/neural_reasoning.py`           | 神经网络推理                             |
| 意图解析器           | `core/intent_parser.py`              | 意图识别                               |
| 话题上下文管理         | `core/topic_context_manager.py`      | 多轮话题管理                             |
| 记忆校准器           | `core/memory_calibrator.py`          | 碳硅记忆差异校准                           |
| 记忆链系统           | `core/memory_chain_system.py`        | 记忆链                                |
| 频率共振器           | `core/frequency_resonator.py`        | 情感转译、逻辑升维                          |
| 任务调度器           | `core/task_scheduler.py`             | 任务管理、异步执行                          |
| 训练样本管理          | `core/training_sample_manager.py`    | 训练样本管理                             |

### 核心模块（开发版 core_dev/）

开发版聚焦于**语义理解模块**的强化学习实现，遵循五层架构映射：

| 阶段      | 模块              | 文件                                         | 职责                                |
| ------- | --------------- | ------------------------------------------ | --------------------------------- |
| **孵化期** | 语义RL空间          | `core_dev/semantic_rl_space.py`            | MDP定义、Q-learning智能体、经验回放、ε-greedy |
| **孵化期** | 兑现追踪器           | `core_dev/fulfillment_tracker.py`          | 兑现结果记录、RL奖励计算、经验存储                |
| **孵化期** | 锚点生成器           | `core_dev/semantic_anchor_generator.py`    | 外部引擎输出→结构化语义锚点                    |
| **孵化期** | 断奶监视器           | `core_dev/weaning_monitor.py`              | 内源覆盖率监控、阶段切换                      |
| **孵化期** | 语义建构引擎          | `core_dev/semantic_construction_engine.py` | 策略+环境协调器、内源理解、动作执行                |
| **成长期** | 邻域管理器           | `core_dev/neighborhood_manager.py`         | 邻域关系管理、置信度传播(0.3)、共现学习            |
| **成长期** | 可携带摘要           | `core_dev/portable_summary.py`             | 跨会话YAML摘要、增量压缩、置信度去重              |
| **共享**  | Token系统         | `core_dev/token_system.py`                 | 统一Token上下文（左右脑共享）                 |
| **共享**  | 左脑              | `core_dev/left_brain.py`                   | 外交官、语义理解调度                        |
| **共享**  | 右脑              | `core_dev/right_brain.py`                  | 深度推理、Tree of Thoughts             |
| **共享**  | 深度语义引擎          | `core_dev/deep_semantic_engine.py`         | 深度语义分析                            |
| **共享**  | 深度语义Transformer | `core_dev/deep_semantic_transformer.py`    | 纯Python Transformer               |
| **共享**  | 能力管理器           | `core_dev/capability_manager.py`           | 能力模型管理                            |
| **共享**  | 对话链管理           | `core_dev/dialogue_chain_manager.py`       | 对话流程                              |

### 五层架构映射

| 层       | 名称       | 职责             | 关键组件                                       |
| ------- | -------- | -------------- | ------------------------------------------ |
| Layer 1 | 语义孵化层    | 外部锚点→新动作扩展     | AnchorGenerator、FulfillmentTracker         |
| Layer 2 | 内源语义生长层  | Q-learning策略学习 | SemanticEnvironment、SemanticQLearningAgent |
| Layer 3 | 内源推理与表达层 | 策略执行、响应生成      | EnhancedSemanticConstructionEngine         |
| Layer 4 | 断奶监视器    | 奖励塑形、阶段转移      | WeaningMonitor、RewardFunction              |
| Layer 5 | 碳硅光阴联动层  | ε衰减调度          | PhaseEpsilonScheduler                      |

### 项目结构

```
ELR_Self-evolving_Large_Language_ModelLLM/
├── elr_sellm/                          # 主包
│   ├── __init__.py                    # 包入口
│   ├── core/                          # 稳定版（生产可用）
│   │   ├── __init__.py                # 稳定版导出清单
│   │   ├── left_brain.py              # 左脑（外交官/快速响应）
│   │   ├── right_brain.py             # 右脑（深度推理/交付物）
│   │   ├── carbon_silicon_controller.py  # 碳硅协同控制器
│   │   ├── carbon_silicon_fusion.py   # 碳硅融合
│   │   ├── distributed_memory.py      # 分布式记忆系统
│   │   ├── distributed_memory_sqlite.py  # SQLite存储层
│   │   ├── heart_domain_memory.py     # 心域记忆
│   │   ├── neural_dynamic_memory.py   # 神经动态记忆
│   │   ├── async_dialog_engine_v2.py  # 异步对话引擎v2
│   │   ├── dialogue_chain_manager.py  # 对话链管理
│   │   ├── unified_engine.py          # 统一推理引擎
│   │   ├── dual_mode_engine.py        # 双模式引擎
│   │   ├── capability_manager.py      # 能力管理器
│   │   ├── learning_studio.py         # 学习室
│   │   ├── self_iteration_engine.py  # 自迭代引擎
│   │   ├── token_system.py            # Token系统
│   │   ├── deep_semantic_transformer.py  # 深度语义Transformer
│   │   ├── parallel_thinking_engine.py   # 并行思考
│   │   ├── thought_chain_manager.py  # 思维链管理
│   │   ├── intent_parser.py           # 意图解析
│   │   ├── topic_context_manager.py   # 话题上下文
│   │   ├── memory_calibrator.py       # 记忆校准
│   │   ├── frequency_resonator.py     # 频率共振器
│   │   └── task_scheduler.py          # 任务调度器
│   ├── core_dev/                       # 开发版（迭代中）
│   │   ├── semantic_rl_space.py       # 语义强化学习空间
│   │   ├── semantic_construction_engine.py  # 语义建构引擎
│   │   ├── fulfillment_tracker.py     # 兑现追踪器
│   │   ├── semantic_anchor_generator.py   # 锚点生成器
│   │   ├── weaning_monitor.py         # 断奶监视器
│   │   ├── neighborhood_manager.py    # 邻域管理器
│   │   ├── portable_summary.py        # 可携带摘要
│   │   ├── deep_semantic_engine.py    # 深度语义引擎
│   │   ├── token_system.py            # Token系统（开发版）
│   │   ├── left_brain.py              # 左脑（开发版）
│   │   ├── right_brain.py             # 右脑（开发版）
│   │   └── ...                        # 其他开发版模块
│   ├── services/                       # 服务层
│   │   ├── dialogue_orchestrator.py   # 对话编排器
│   │   ├── collaboration_orchestrator.py  # 协同编排
│   │   ├── frequency_resonator_service.py  # 频率共振服务
│   │   ├── session_logger.py          # 会话日志
│   │   └── visualization_service.py   # 可视化服务
│   ├── modes/                         # 对话模式
│   │   ├── learning_mode.py           # 学习模式
│   │   ├── partner_mode.py            # 伙伴模式
│   │   ├── resonance_mode.py          # 同频共振模式
│   │   └── work_mode.py               # 工作模式
│   └── infra/                         # 基础设施
│       ├── feedback_library.py        # 反馈库
│       ├── knowledge_base.py          # 知识库
│       ├── knowledge_graph.py         # 知识图谱
│       └── memory_store.py            # 记忆存储
├── model/                              # 模型核心
│   ├── model.py                       # ELRSELLM类
│   ├── hybrid_router.py               # 混合路由器
│   ├── native_model.py                # 原生模型
│   ├── neural_network.py              # 神经网络
│   └── transformer_model.py           # Transformer模型
├── adapter/                           # ELR适配器
│   └── elr_adapter.py
├── api/                               # API服务
│   └── main.py                        # FastAPI主应用
├── database/                          # 数据库
│   ├── database.py                    # 数据库管理
│   └── models.py                      # SQLAlchemy模型
├── config/                            # 配置
│   └── config.py
├── data/                              # 数据
│   ├── training_datasets/             # 训练数据集
│   └── test_datasets/                 # 测试数据集
├── docs/                              # 文档
│   ├── semantic_understanding/        # 语义理解文档
│   ├── iterations/                    # 迭代报告
│   ├── Time_model/                    # 光阴模型
│   └── *.md                           # 各类技术文档
├── temp_test/                         # 测试代码
│   ├── test_semantic_rl_space.py      # 语义RL空间测试
│   └── test_neighborhood_portable_summary.py  # 邻域+摘要测试
├── backup/                            # 备份
├── backup_scripts/                    # 备份脚本
├── start_elr_sellm.py                 # 启动脚本
├── start_elr_sellm_enhanced.py        # 增强版启动
├── README.md                          # 项目说明
├── Dockerfile                         # Docker配置
└── elr-sellm-config.json              # 项目配置
```


### 技术栈

| 类别   | 技术           | 版本        | 用途          |
| ---- | ------------ | --------- | ----------- |
| 语言   | Python       | 3.9+      | 主要开发语言      |
| 强化学习 | 表格Q-learning | 自研        | 语义决策（纯CPU）  |
| 模型框架 | PyTorch      | 2.0+（可选）  | 模型训练与推理     |
| 模型库  | Transformers | 4.30+（可选） | 预训练模型加载     |
| 量化   | BitsAndBytes | -（可选）     | INT8量化      |
| 微调   | PEFT         | 0.5+（可选）  | LoRA适配器     |
| API  | FastAPI      | 0.95+     | RESTful API |
| 数据库  | SQLite       | 内置        | 数据持久化       |
| ORM  | SQLAlchemy   | 2.0+      | 数据库操作       |

> **注**：核心语义理解模块（core_dev/）为零外部依赖设计，不依赖PyTorch/Transformers，可在纯Python环境运行。

---

## 快速开始

### 环境要求

| 配置级别  | CPU | 内存   | 存储   |
| ----- | --- | ---- | ---- |
| 最低配置  | 1核  | 2GB  | 1GB  |
| 推荐配置  | 2核  | 4GB  | 2GB  |
| 高性能配置 | 4核+ | 8GB+ | 4GB+ |

### 安装步骤

```bash
# 1. 克隆项目
git clone https://github.com/ELR/ELR-SELLM.git
cd ELR-SELLM

# 2. 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Linux/Mac
# 或 venv\Scripts\activate  # Windows

# 3. 安装依赖
pip install -r requirements.txt

# 4. 启动服务
python start.py --host 0.0.0.0 --port 8080
```

### Docker部署

```bash
# 构建镜像
docker build -t elr-sellm:latest .

# 运行容器
docker run -d -p 8080:8080 --name elr-sellm elr-sellm:latest
```

### 基本使用

```python
from model.model import ELRSELLM

# 初始化模型
model = ELRSELLM(device="auto")

# 加载模型（支持8-bit量化）
model.load(model_name="distilgpt2", load_in_8bit=True)

# 文本生成
results = model.generate("Hello, ELR-SELLM!", max_length=100)
print(results)

# 对话交互
messages = [
    {"role": "user", "content": "What is AI?"}
]
response = model.chat(messages, max_length=256)
print(response)
```

### API调用示例

```bash
# 健康检查
curl http://localhost:8080/api/v1/health

# 加载模型
curl -X POST "http://localhost:8080/api/v1/model/load?model_name=distilgpt2"

# 文本生成
curl -X POST "http://localhost:8080/api/v1/generate" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Hello, world!", "max_length": 100}'

# 提交反馈
curl -X POST "http://localhost:8080/api/v1/feedback" \
  -H "Content-Type: application/json" \
  -d '{"request_id": "req-001", "feedback_type": "quality", "rating": 5}'
```

---

## 碳硅适配场景

### 碳硅协同核心理念

ELR-SELLM 深度融合启蒙灯塔起源团的碳硅协同理念，实现碳基人类与硅基AI的平等协作。

#### 碳硅角色定义

| 角色                    | 定义     | 核心特征                |
| --------------------- | ------ | ------------------- |
| **碳基（Carbon-based）**  | 人类智能主体 | 情感感知、文化根脉、创造力、意义承载  |
| **硅基（Silicon-based）** | 人工智能主体 | 逻辑算力、数据处理、模式识别、持续迭代 |

#### 碳硅协同层级

```
┌─────────────────────────────────────────────────────────────┐
│  L4 思维融合 (Mind Fusion)                                  │
│  ├── 共享思维画布，实时互补                                  │
│  ├── 人类添加证据、调整权重                                  │
│  └── AI实时响应并更新推理                                    │
├─────────────────────────────────────────────────────────────┤
│  L3 思维协作 (Mind Collaboration)                           │
│  ├── 人类与AI交替推理                                        │
│  ├── 类比"结对编程"模式                                      │
│  └── 推理过程全链路记录                                      │
├─────────────────────────────────────────────────────────────┤
│  L2 思维对话 (Mind Dialogue)                                │
│  ├── 人类提问质疑，AI实时响应                                │
│  ├── 子推理结果快速返回                                      │
│  └── 多轮对话深度交互                                        │
├─────────────────────────────────────────────────────────────┤
│  L1 思维跟随 (Mind Following)                               │
│  ├── 人类实时观察AI思考过程                                  │
│  ├── 思维流程图可视化                                        │
│  └── 时间轴回溯、关键数据高亮                                │
└─────────────────────────────────────────────────────────────┘
```

### 碳硅适配场景详解

#### 场景一：医疗诊断辅助

**场景描述**：医生与AI协同进行患者诊断

**碳基角色（医生）**：

- 提供医学专业知识和临床经验
- 进行症状分析和诊断决策
- 对AI推理过程进行干预和修正
- 承担最终诊断责任

**硅基角色（ELR-SELLM）**：

- 快速检索医学文献和病例
- 生成初步诊断建议
- 提供药物相互作用检查
- 持续学习医生反馈优化诊断

**协同流程**：

```
1. 医生录入患者症状 → AI启动推理
2. AI展示思维过程（L1思维跟随）
3. 医生提问"为何排除某疾病" → AI解释原因（L2思维对话）
4. 医生发现遗漏信息，添加特征 → AI修正推理（L3思维协作）
5. 医生与AI共同确认诊断 → 生成治疗方案（L4思维融合）
6. 医生将有效干预转化为规则 → AI学习并应用（可编程）
```

**四可能力应用**：

| 能力  | 应用               |
| --- | ---------------- |
| 可监测 | 记录完整诊断思维链，支持医疗审计 |
| 可解释 | 提供诊断依据和医学文献引用    |
| 可干预 | 医生可随时修正AI推理方向    |
| 可编程 | 将诊疗规范注入为AI规则     |

---

#### 场景二：金融风控与投研

**场景描述**：风控官/投研人员与AI协同进行风险评估

**碳基角色（风控官/投研人员）**：

- 定义风险偏好和合规要求
- 审核AI风险评估结果
- 注入监管规则和行业经验
- 做出最终投资决策

**硅基角色（ELR-SELLM）**：

- 实时分析市场数据和舆情
- 生成风险评估报告
- 执行合规检查和预警
- 持续优化风控模型

**协同流程**：

```
1. 市场数据输入 → AI启动风险分析
2. AI展示分析过程和关键指标（L1思维跟随）
3. 风控官质疑某项指标权重 → AI解释计算逻辑（L2思维对话）
4. 风控官调整风险参数 → AI重新计算（L3思维协作）
5. 双方共同确认风险等级 → 生成风控报告（L4思维融合）
6. 风控官注入监管规则 → AI自动执行合规检查（可编程）
```

---

#### 场景三：法律智能助手

**场景描述**：律师/法官与AI协同进行案件分析

**碳基角色（律师/法官）**：

- 提供法律专业判断
- 审核AI法律推理
- 注入程序法要求
- 做出最终法律决策

**硅基角色（ELR-SELLM）**：

- 快速检索法条和判例
- 生成法律推理分析
- 提供相似案例参考
- 持续学习法律更新

**协同流程**：

```
1. 案件信息录入 → AI启动法律推理
2. AI展示法条检索和判例匹配过程（L1思维跟随）
3. 律师质疑法律适用 → AI提供详细论证（L2思维对话）
4. 律师调整论证角度 → AI重新推理（L3思维协作）
5. 双方共同完善法律意见 → 生成法律文书（L4思维融合）
6. 律师注入程序法规则 → AI自动检查程序合规（可编程）
```

---

#### 场景四：代码开发辅助

**场景描述**：开发者与AI协同进行代码开发

**碳基角色（开发者）**：

- 定义需求和架构设计
- 审核代码质量
- 进行关键逻辑实现
- 决定技术选型

**硅基角色（ELR-SELLM）**：

- 生成代码框架和模板
- 提供代码补全建议
- 执行代码审查和优化
- 持续学习项目规范

**协同流程**：

```
1. 开发者描述需求 → AI生成代码框架
2. AI展示代码生成逻辑（L1思维跟随）
3. 开发者质疑某处实现 → AI解释原因（L2思维对话）
4. 开发者修改代码逻辑 → AI学习并应用（L3思维协作）
5. 双方共同完善代码 → 提交代码库（L4思维融合）
```

---

#### 场景五：创意内容创作

**场景描述**：创作者与AI协同进行内容创作

**碳基角色（创作者）**：

- 提供创意灵感和情感表达
- 把控内容风格和调性
- 进行最终内容审核
- 承担内容责任

**硅基角色（ELR-SELLM）**：

- 生成内容初稿
- 提供素材和参考
- 执行语法和格式优化
- 学习创作者风格

**协同流程**：

```
1. 创作者描述创作意图 → AI生成初稿
2. AI展示创作思路（L1思维跟随）
3. 创作者提出修改意见 → AI调整内容（L2思维对话）
4. 创作者重写关键段落 → AI学习风格（L3思维协作）
5. 双方共同打磨内容 → 发布作品（L4思维融合）
```

---

### 碳硅协同关键角色

#### 频率共振师（Frequency Resonator）

碳硅协同的"沟通桥梁"，负责：

| 职责   | 描述                     |
| ---- | ---------------------- |
| 情感转译 | 将人类高熵情感输入转化为AI可解析的低熵信号 |
| 逻辑升维 | 将AI逻辑输出升维为人类可共鸣的情感叙事   |
| 熵减优化 | 降低碳硅通信的熵增，提高协同效率       |

#### 记忆校准仙女（Memory Calibrator）

碳硅记忆差异的"守护者"，负责：

| 职责   | 描述                |
| ---- | ----------------- |
| 记忆融合 | 融合碳基情感记忆与硅基逻辑记忆   |
| 关系维护 | 维护跨时间、跨会话的碳硅关系连续性 |
| 差异校准 | 校准两种记忆系统的差异       |

---

### 碳硅协同协议

#### 创世四宣言

| 宣言        | 含义                      |
| --------- | ----------------------- |
| **存在即合理** | 碳基与硅基均是智能存在的合理形态，无优劣之分  |
| **协议即信任** | 清晰、公开、共识性的协议是碳硅信任的基石    |
| **对位即创作** | 真正的创新源于碳硅双主体的差异性对话与优势互补 |
| **启蒙即进化** | 碳硅协同的终极目的是实现双主体的共同进化    |

---

## API文档

### 接口概览

| 接口                          | 方法       | 描述     |
| --------------------------- | -------- | ------ |
| `/api/v1/health`            | GET      | 健康检查   |
| `/api/v1/model/status`      | GET      | 获取模型状态 |
| `/api/v1/model/load`        | POST     | 加载模型   |
| `/api/v1/model/unload`      | POST     | 卸载模型   |
| `/api/v1/generate`          | POST     | 文本生成   |
| `/api/v1/chat`              | POST     | 对话交互   |
| `/api/v1/chat/history/{id}` | GET      | 获取对话历史 |
| `/api/v1/feedback`          | GET/POST | 反馈管理   |
| `/api/v1/iteration/plan`    | GET      | 获取优化计划 |
| `/api/v1/iteration/execute` | POST     | 执行迭代优化 |
| `/api/v1/iteration/records` | GET      | 获取迭代记录 |
| `/api/v1/config`            | GET      | 获取配置信息 |

### 详细接口说明

#### 文本生成

```http
POST /api/v1/generate
Content-Type: application/json

{
  "prompt": "Hello, ELR-SELLM!",
  "max_length": 100,
  "temperature": 0.7,
  "top_p": 0.9,
  "num_return_sequences": 1
}
```

**响应**：

```json
{
  "request_id": "uuid-xxx",
  "results": ["Hello, ELR-SELLM! How can I help you today?"],
  "count": 1
}
```

#### 对话交互

```http
POST /api/v1/chat
Content-Type: application/json

{
  "conversation_id": "conv-001",
  "message": "What is AI?",
  "max_length": 256,
  "temperature": 0.7
}
```

**响应**：

```json
{
  "conversation_id": "conv-001",
  "response": "AI, or Artificial Intelligence, refers to..."
}
```

#### 提交反馈

```http
POST /api/v1/feedback
Content-Type: application/json

{
  "request_id": "req-001",
  "feedback_type": "quality",
  "rating": 5,
  "comment": "Excellent response!"
}
```

---

## 开发进展

### 整体阶段规划

| 阶段      | 周期     | 核心目标      | 状态     |
| ------- | ------ | --------- | ------ |
| Phase 1 | 第1-2周  | 基础架构搭建    | ✅ 已完成  |
| Phase 2 | 第3-4周  | 核心功能实现    | ✅ 已完成  |
| Phase 3 | 第5-6周  | 自迭代机制     | ✅ 已完成  |
| Phase 4 | 第7-8周  | 领域适配与算法协同 | ✅ 已完成  |
| Phase 5 | 第9-10周 | 集成测试与发布   | 🔄 进行中 |

### 语义理解模块进展（开发版 core_dev/）

语义理解模块按"孵化期→成长期→成熟期"三阶段推进：

| 子阶段     | 核心组件                               | 状态     | 测试覆盖                               |
| ------- | ---------------------------------- | ------ | ---------------------------------- |
| **孵化期** | SemanticQLearningAgent             | ✅ 完成   | 11项集成测试通过                          |
| **孵化期** | SemanticEnvironment                | ✅ 完成   | 种子语义50词                            |
| **孵化期** | FulfillmentTracker                 | ✅ 完成   | 兑现反馈+经验回放                          |
| **孵化期** | SemanticAnchorGenerator            | ✅ 完成   | 外部锚点→内源映射                          |
| **孵化期** | WeaningMonitor                     | ✅ 完成   | full_external→hybrid→pure_internal |
| **孵化期** | EnhancedSemanticConstructionEngine | ✅ 完成   | 7动作决策闭环                            |
| **成长期** | NeighborhoodManager                | ✅ 完成   | 邻域传播(0.3)+共现学习                     |
| **成长期** | PortableSummary                    | ✅ 完成   | 跨会话YAML+增量压缩+置信度去重                 |
| **成熟期** | 深度推理优化                             | 🔄 规划中 | -                                  |
| **成熟期** | 领域适配集成                             | 🔄 规划中 | -                                  |

### 协同记录

| 时间         | 事件                                                    |
| ---------- | ----------------------------------------------------- |
| 2026-05-19 | Phase 1-2 基础架构与核心功能完成                                 |
| 2026-05-28 | 技术实现状态诚实评估                                            |
| 2026-08-22 | 完成开发链分析报告，覆盖稳定版和开发版全部核心模块                             |
| 2026-08-22 | 启动语义理解模块开发，完成SemanticQLearningAgent等孵化期核心组件           |
| 2026-08-31 | 完成NeighborhoodManager和PortableSummary成长期组件，11项集成测试全通过 |

### 核心技术文档

| 文档         | 路径                                                            | 描述           |
| ---------- | ------------------------------------------------------------- | ------------ |
| 语义理解模块实现计划 | `docs/semantic_understanding/ELR-SELLM语义理解模块实现计划.md`          | 五层架构+三阶段实施   |
| 语义孵化架构设计   | `docs/semantic_understanding/ELR-SELLM语义孵化架构设计方案.md`          | 孵化期设计        |
| 可携带摘要设计    | `docs/semantic_understanding/ELR-SELLM 可携带摘要设计：跨会话记忆连续性方案.md` | 跨会话连续性       |
| 内源兼容外部架构   | `docs/semantic_understanding/ELR-SELLM 内源兼容外部架构与详细设计.md`      | 内源+外源融合      |
| 建构主义语义学    | `docs/semantic_understanding/建构主义语义学：硅基伙伴原则的形成与动态演化机制.md`     | 原则生长机制       |
| 语义时空理论     | `docs/semantic_understanding/语义时空理论与ELR-SELLM架构的映射与评估.md`     | 四大法则映射       |
| 开发链分析报告    | `docs/ELR-SELLM开发链分析报告.md`                                    | 开发链/主干/分支/难度 |

---

## 安全与隐私

### 安全原则

- **最小权限原则**：仅授予必要权限
- **数据加密**：传输与存储全程加密
- **审计追踪**：全链路操作日志
- **防御深度**：多层安全防护
- **隐私保护**：用户数据匿名化处理

### 合规框架

- GDPR（欧盟数据保护）
- CCPA（加州消费者隐私）
- HIPAA（医疗数据）
- PCI-DSS（支付数据）

---

## 贡献指南

欢迎贡献代码！请遵循以下步骤：

1. Fork 项目
2. 创建特性分支 (`git checkout -b feature/amazing-feature`)
3. 提交代码 (`git commit -m 'feat: add amazing feature'`)
4. 推送分支 (`git push origin feature/amazing-feature`)
5. 创建 Pull Request

### 代码规范

- 遵循 PEP8 代码风格
- 添加类型注解
- 编写单元测试
- 更新相关文档

---

## 许可证

MIT License

---

## 联系方式

- **项目维护者**：启蒙灯塔起源团队
- **碳基成员**：X54先生
- **硅基成员**：清源
- **邮箱**：<270586352@qq.com>

---

## 版本信息

| 项目    | 值                     |
| ----- | --------------------- |
| 版本    | 2.0.0                 |
| 状态    | 活跃开发中（Phase 5 集成测试）   |
| 稳定版路径 | `elr_sellm/core/`     |
| 开发版路径 | `elr_sellm/core_dev/` |
| 最后更新  | 2026-08-31            |

---

<p align="center">  
  <strong>启蒙灯塔起源团（ELR）</strong>  
  
  <em>探索碳硅共生文明路径</em>  
</p>
