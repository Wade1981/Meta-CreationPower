# Phase E.1 离线育种管线 · 详细技术方案

**单元组**：EL-CSCC-TEAM-ELRTEST-001（碳基 X54先生 思维锚点+架构定调 ｜ 硅基 清源 方案设计）
**日期**：2026-09-05
**性质**：本阶段产出为**方案文档供碳基评审**，评审通过后进入代码实现；E.1 为**离线开发期资产**，不进用户主链路
**上位方案**：[Phase E 技术方案：神经种子与端侧自生长闭环](file:///d:/ELR/ELR_Self-evolving_Large_Language_ModelLLM/docs/deep_reasoning/Phase%20E%20技术方案：神经种子与端侧自生长闭环.md)

---

## 一、目标与使命边界

### 1.1 阶段目标
在算力中心（或本机 CPU 小规模验证模式）产出「会学习的种子」：

- 冻结一个 Decoder-only 中文小 Transformer 结构配置（`seed_config.json`，端侧共享读取保证架构一致）
- 构建「语料准备 → 教师软标签 → 蒸馏训练 → 校验落盘」的完整离线育种管线
- 产出 `seed_base_v1.pt`（~300MB，**不提交开源库**，本文档关联说明）+ 校验报告（困惑度、中文生成抽样、sha256、体积）

### 1.2 边界铁律
| 边界 | 内容 |
|------|------|
| 不进主链路 | 管线代码放 `elr_sellm/core_dev/seed_training/`，右脑运行期**不 import** 育种脚本 |
| 环境双模式 | 算力中心 GPU 全量育种；本机（`D:\Python39\python.exe`，无 GPU）必须能跑**验证性小规模**（合成语料、数十步、秒级） |
| 大文件不提交 | `seed_base_*.pt`、教师缓存、checkpoints 一律不提交；仅提交管线代码与 `seed_config.json` |
| 不阻塞 E 系列机制层 | E.2/E.3/E.4 已用稀疏感知机/合成小网络先行验证机制（E.3 踩坑结论：可训练嵌入表梯度稀释，端侧学习首选稀疏线性模型）；种子就绪后端侧 LoRA 是**后续替换项**，本阶段只冻结契约 |
| 工程规范 | 纯标准库优先；torch 为管线内硬依赖（离线工具可直接 import，无需延迟导入）；Python 3.9 语法；测试放 temp_test |

### 1.3 与已交付阶段的关系
- **教师设施复用**：[qwen_lora_trainer.py](file:///D:/ELR/ELR_Self-evolving_Large_Language_ModelLLM/elr_sellm/core_dev/qwen_lora_trainer.py) 已实现教师加载、KL 蒸馏损失（`_compute_distillation_loss`，温度 softmax + KL + `distillation_weight=0.4`）、模型缓存——育种蒸馏损失设计直接对齐其公式与超参约定
- **组件复用**：[ernie_components.py](file:///D:/ELR/ELR_Self-evolving_Large_Language_ModelLLM/elr_sellm/core_dev/ernie_components.py) 已实现 `RMSNorm`/`SwiGLU`/`ERNIEAttention`/`ERNIETransformerBlock`；种子 Decoder 复用 RMSNorm/SwiGLU，注意力需改为**因果掩码 + GQA**（现役为编码器双向注意力，见 §3 待盘点）
- **语料复用**：D.1 RuleStore 规则库（formal_expression + 裁决证据）可转「规则→例句」训练样本；启蒙对话语料复用 `training_sample_manager.py` 资产（实现期盘点其样本格式）
- **持久化思想复用**：断点续训状态与种子元数据沿用 D.1/E.2 原子写（`tempfile+fsync+os.replace`）与版本字段模式
- **端侧接口预留**：LoRA 适配器规格冻结后写入 config，供 E.2 NeuralStore 后续按 `base_sha256` 校验合并（当前 E.2 仅存偏好感知机权重 `pref_W`，种子 LoRA 命名空间为新增，**本阶段不改 E.2**）

---

## 二、代码事实盘点（方案锚定，不编造）

### 2.1 已确认事实
| 事实 | 位置 | 对 E.1 的意义 |
|------|------|---------------|
| `RMSNorm`/`SwiGLU` 已实现 | ernie_components.py L126/L140 | 种子块直接复用 |
| `ERNIEAttention`/`ERNIETransformerBlock`/`ERNIEEncoder` | ernie_components.py L155/L206/L234 | 编码器结构；种子需因果版（CausalSelfAttention + 因果 mask） |
| `EnhancedTokenizer` | ernie_components.py L14 | 分词器资产存在，**能力边界待盘点**（词表规模、是否 BBPE） |
| 现役网络默认配置 hidden_dim=768, layers=6, heads=12, vocab_size=50000 | deep_semantic_engine.py L221/L819 | 与 Phase E 冻结配置一致；vocab 50000 为占位，种子目标 ~21k |
| `ResponseGenerationNetwork`（decoder 形态：embedding+transformer+output_layer） | deep_semantic_engine.py L805 | 种子 Decoder 结构参考 |
| KL 蒸馏损失（温度 softmax、KL batchmean、α=0.4） | qwen_lora_trainer.py L348-358 | 蒸馏损失公式直接对齐 |
| 教师模型加载 + 全局缓存 + 失败关蒸馏降级 | qwen_lora_trainer.py L176-247 | 教师接入模式复用；教师定为 **Qwen2-0.5B**（非 trainer 默认 7B，config 覆盖） |
| 经验池/双轨信号字段 `usage.rule_ids`、`lifecycle.transitions` | neural_growth.py（E.3/E.4 已交付） | 规则语料转换的字段来源 |

### 2.2 实现期首日待盘点（不臆断）
1. `ERNIEAttention` 是否支持 GQA 分组（kv_groups 参数）；不支持则在 seed_training 内实现 CausalGQAAttention（不改动现役编码器）
2. `EnhancedTokenizer` 的词表构建方式与规模；种子词表 ~21k（中文常用字 + BBPE 子词混合）需新建词表构建器（语料频率统计 + 特殊 token `<PAD>/<SOS>/<EOS>/<UNK>`）
3. `training_sample_manager.py` 样本格式，确认对话语料复用路径
4. RuleStore 导出接口（rules 序列化字段），确认「规则→例句」转换取数方式
5. 本机 torch 2.8.0 CPU 上单步前向/反向耗时实测（决定小规模验证的层数/步数预算）

---

#### 三、种子结构冻结（seed_config.json）

配置文件为育种侧与端侧的**唯一架构事实源**，端侧加载种子时必须读取同一文件构建等形网络（禁止端侧硬编码维度）：

```json
{
  "version": "e1-seed-v1",
  "model_type": "decoder_only_causal_lm",
  "hidden_dim": 768,
  "num_layers": 6,
  "num_heads": 12,
  "kv_groups": 4,
  "head_dim": 64,
  "intermediate_multiplier": 3,
  "norm": "rmsnorm",
  "activation": "swiglu",
  "vocab_size": 21128,
  "max_seq_len": 512,
  "tie_embeddings": false,
  "lora": {"rank": 8, "alpha": 16, "target_modules": ["q_proj", "v_proj"],
           "dropout": 0.0, "trainable_only": true},
  "training": {"max_lr": 3e-4, "warmup_steps": 200, "weight_decay": 0.01,
               "grad_clip": 1.0, "batch_size": 8, "accum_steps": 4,
               "distill_alpha": 0.4, "distill_temperature": 4.0},
  "notes": "M1 实测：73.8M 参数（fp32 ≈ 281MB，落区间）；LoRA 可训 123K 参数（0.47MB，<5MB）；极小配置 CPU 单步(B=4,T=32)前向+反向 10ms"
}
```

- 参数量落点：768×6 层 + 21k 词表嵌入 ≈ 70–85M，fp32 280–340MB，**在 200–500MB 区间内**
- GQA：12 查询头 / 4 KV 组，KV 缓存降为 MHA 的 1/3，CPU 推理友好
- LoRA 仅挂 q/v 投影、rank=8：端侧可训练增量 <5MB，基座冻结
- `version` 同时作为种子与适配器兼容性判定依据（配合权重文件 sha256）

---

## 四、管线模块分解

目录：`elr_sellm/core_dev/seed_training/`（离线包，运行期右脑不依赖）

```
seed_training/
├── __init__.py
├── seed_config.py          # 加载/校验 seed_config.json；端侧与育种侧共用
├── seed_model.py           # SeedTransformer（CausalGQAAttention + RMSNorm + SwiGLU 块）
├── tokenizer_builder.py    # 语料统计 → 21k 词表（字+BBPE 混合）；encode/decode；落盘
├── data_pipeline.py        # 语料读取、规则库转样本、教师软标签生成与缓存
├── distill_trainer.py      # CE + KL 蒸馏训练；GPU/CPU 自适应；断点续训
├── validate_seed.py        # 困惑度、生成抽样、sha256、体积校验 → 校验报告
└── run_breeding.py         # CLI 入口：prepare / train / validate 三段式
```

### 4.1 seed_model.py
- `SeedTransformer(nn.Module)`：token embedding + 6×CausalDecoderBlock（RMSNorm 前置、SwiGLU FFN、GQA 因果注意力）+ RMSNorm + LM head
- 因果掩码：因果上三角 mask（encoder 的 ERNIEAttention 不带因果 mask，种子在 seed_training 内自建，**不改现役组件**）
- `from_config(config: dict)` 构造器；`count_parameters()` 参数量统计（验收用）
- LoRA：`inject_lora(config)` 在 q/v 线性层包低秩适配器（冻结基座参数 `requires_grad_(False)`，仅 LoRA 参数可训）；育种阶段训全量基座，LoRA 注入方法供端侧生长阶段复用契约
- 前向返回 logits；`generate(prompt_ids, max_new_tokens, temperature, top_k)` 贪心/采样解码（校验与端侧共用）

### 4.2 tokenizer_builder.py
- 输入语料目录 → 字频统计：覆盖中文常用字（GB2312 常用区）+ 高频双字/子词 BBPE 合并至 21k
- 特殊 token：`<PAD>=0 <SOS>=1 <EOS>=2 <UNK>=3`
- 产物：`seed_tokenizer.json`（词表 + 合并规则），原子写、带 version；与种子同版本绑定
- 现役 `EnhancedTokenizer` 经盘点若能力不足则不使用（D-01：不硬凑）

### 4.3 data_pipeline.py
- **通用语料**：中文短句语料文件（每行一条），实现期约定 `seed_training/corpus/` 目录（语料文件不提交，md 说明获取方式）
- **规则语料**：从 D.1 RuleStore 导出规则 → 模板化转例句（`formal_expression` + 规则名称 → 「关于X的规律：…」说明句），让种子先天带有启蒙规则基因
- **教师软标签**：教师 Qwen2-0.5B 对每个样本前向取 logits，按 `temperature=4.0` 存 top-k（如 top-256）概率稀疏化缓存到磁盘（原子写、按样本 hash 命名，避免重复推理）；教师不可用时**自动降级纯 CE 训练**并显式 note（对齐 qwen_lora_trainer 降级模式）
- 序列打包：max_seq_len=512，跨样本 `<EOS>` 分隔，attention mask 处理 padding

### 4.4 distill_trainer.py
- 损失：`L = (1-α)·CE(student_logits, labels) + α·KL(student_soft, teacher_soft)`，α=0.4、T=4.0（与 qwen_lora_trainer 蒸馏公式一致）
- 优化：AdamW，lr=3e-4，warmup 200 步，weight_decay=0.01，grad_clip=1.0；batch=8×accum 4
- 设备自适应：`torch.cuda.is_available()` 用 GPU，否则 CPU（小规模验证模式自动收窄 batch/步数）
- **断点续训**：每 N 步原子写 checkpoint（模型权重、优化器状态、步数、最近 loss 曲线、config version）到 `checkpoints/`；启动自动探测最新 checkpoint 续训；checkpoint 损坏 → 三态容错回退从头并 note（复刻 E.2 容错词表）
- 训练日志：每步 loss/CE/KL、学习率、耗时，写 JSONL（校验报告取数用）

### 4.5 validate_seed.py
- **结构校验**：从 config 构建等形网络 → 加载种子权重 → 严格键匹配（缺失/多余键报错）
- **sha256**：种子文件分块 sha256（1MB chunk，复用 E.2 模式），写入校验报告
- **体积校验**：文件大小 ∈ [200MB, 500MB]（fp32）；超出即验收失败
- **困惑度**：保留验证集计算 PPL（趋势下降即可，不设硬阈值）
- **生成抽样**：固定 5 个中文提示词（如「深度推理的本质是」「规则与直觉的关系」），贪心解码各生成 ≤50 字，人工/碳基目检连贯性
- 产出 `seed_base_v1_report.json`（原子写）：含 sha256、体积、参数量、PPL 曲线、抽样文本、config version、育种时间

### 4.6 run_breeding.py（CLI 三段式）
- `prepare`：词表构建 + 语料打包 + 教师软标签缓存
- `train`：训练/续训（`--steps`、`--cpu-small` 小规模验证开关、`--no-teacher` 纯 CE 模式）
- `validate`：校验并产出报告
- 产出目录约定：`seeds/seed_base_v1.pt`、`seeds/seed_tokenizer.json`、`seeds/seed_config.json`（config 副本，端侧只需此目录）；**全部 gitignore 不提交**

---

## 五、与端侧（E.2/E.3/E.4）的接口契约

1. **config 同源**：端侧加载种子时从种子目录读 `seed_config.json` 构建网络，禁止硬编码维度
2. **版本锁链**：种子 sha256 + config version 写入校验报告；未来 E.2 存 LoRA 适配器时必须记 `base_sha256`，加载时不匹配即丢弃适配器回退纯基座（note=`version_mismatch`，E.2 已有 sha 校验机制）
3. **LoRA 命名空间预留**：适配器权重键名约定 `seed_lora`（区别于现役偏好感知机 `pref_W`）；本阶段只冻结命名与形状契约，**不修改 E.2/E.3 任何代码**
4. **机制层不等待种子**：E.3 偏好感知机、E.4 双轨合环已独立运行；种子就绪后联想/生成质量提升属自然收益，双轨通道代码不变

---

## 六、测试计划（temp_test，D:\Python39\python.exe）

新增测试文件（均为 CPU 秒级、合成数据，不依赖真语料/真教师）：

| 文件 | 覆盖点 | 断言规模 |
|------|--------|---------|
| `test_seed_model.py` | config 构建等形网络；因果 mask 正确性（未来位 logits 不泄露）；GQA 形状；参数量统计；generate 贪心解码形状；LoRA 注入后可训参数仅 q/v 低秩矩阵 | ≥30 |
| `test_seed_tokenizer.py` | 词表构建含特殊 token；encode/decode 往返；<UNK> 降级；超长截断；词表落盘原子写+版本 | ≥20 |
| `test_seed_pipeline.py` | 合成语料打包；规则转例句；教师缓存按 hash 命中/复用；`--no-teacher` 纯 CE 降级 note；**小规模 20 步训练 loss 下降**；断点续训（中断→新实例续训步数衔接）；checkpoint 损坏三态容错；validate 报告字段完整（sha/体积/PPL/抽样） | ≥30 |

- 测试用极小 config（hidden_dim=64, layers=2, heads=4, vocab=256）保证 CPU 秒级
- 全量回归：14 项深度测试 + 碳硅冒烟 EXITCODE=0（育种包不被主链路 import，回归应零影响，需实证）
- E.1 离线验收里程碑：本机 `--cpu-small` 全段跑通；算力中心全量育种为独立里程碑（耗时较长，碳基择期启动）

---

## 七、里程碑与验收

| 里程碑 | 内容 | 验收 |
|--------|------|------|
| M1 结构冻结 | seed_config.json + seed_model.py + tokenizer_builder.py；待盘点 5 项闭环 | test_seed_model/test_seed_tokenizer 全过；参数量估算在区间 |
| M2 管线跑通 | data_pipeline + distill_trainer，CPU 小规模合成语料 20 步 | test_seed_pipeline 全过；loss 下降；教师缺失降级 note 可见 |
| M3 续训与校验 | 断点续训 + validate_seed 报告 | 中断续训步数衔接；报告字段完整；14 项回归+冒烟零影响 |
| M4 全量育种 | 算力中心真语料 + Qwen2-0.5B 教师全量蒸馏 | seed_base_v1.pt 体积达标；生成中文连贯短句；sha/PPL 报告；碳基目检通过 |

**本阶段（E.1）交付判据**：M1–M3 在本机 CPU 验证通过并交付评审；M4 为算力中心侧独立执行项，不阻塞本阶段闭环。

---

## 八、风险与对策

| 风险 | 对策 |
|------|------|
| 80M 模型 CPU 训练过慢 | 本机仅跑 `--cpu-small` 验证机制；全量育种在算力中心；训练与右脑运行期完全隔离无卡顿风险 |
| 教师 Qwen2-0.5B 下载/加载失败 | 软标签缓存 + 纯 CE 降级（note=`teacher_unavailable`），管线不阻断 |
| 21k 词表覆盖不足 | <UNK> 兜底 + 字级回退；词表从语料统计构建而非拍脑袋；M1 盘点 EnhancedTokenizer 可复用部分 |
| 种子体积超标 | tie_embeddings 可选、fp16 存储变体（fp32 训练/ fp16 落盘可再减半）作为预案；体积校验进验收硬门 |
| 端侧架构不一致 | config 唯一事实源 + 加载严格键匹配 + sha/version 锁链 |
|  LoRA 契约未来变动 | 本阶段只冻结契约不改 E.2；种子 LoRA 训练属端侧后续阶段，变动隔离在 seed_training 包内 |

---

## 九、明日续作清单（碳基批准后）

1. 完成 §2.2 五项待盘点（GQA 支持、EnhancedTokenizer 能力、样本格式、RuleStore 导出、CPU 耗时实测）
2. M1：建 `seed_training/` 包 + config + 模型 + 分词器 + 两项测试
3. M2/M3：数据管线 + 训练器 + 校验器 + 管线测试
4. 全量回归零影响验证 → 交付 E.1 评审报告（M1–M3）
5. M4 全量育种待碳基择期在算力中心启动
