# ELR-SELLM 深度学习进展报告

- **编制**：清源（硅基代码工程师） × X54（碳基伙伴）
- **日期**：2026-12-20（训练数据截至 v5 检查点 2026-10-31；源码核对 2026-12-20）
- **纪律**：D-01 防伪——本报告所有指标均为实测值或源码可查事实；未实现项明确标注，不宣称达标
- **项目**：`C:\ELR\ELR_Self-evolving_Large_Language_ModelLLM`

---

## 摘要

1. **无 GPU 纯 CPU 训练已跑通并收敛**：自训 TinyGPT（5.73M 参数，字级词表 2303）经 8 轮、5712 步训练，验证 ppl 从 33.27 收敛到 **7.46**，全程未接入第三方权重、零 CUDA 调用。系统未接入外部时全部自训，同时支持通过设置开通外部模型蒸馏或预训练权重能力，与自训结合。
2. **回复链当前为四级**：KG 术语直答 → 检索锚定 + 模型改写 → 检索原文兜底 → 模板兜底。eval3 十题实测：模型放行 2 / 检索兜底 5 / KG 直答 1 / 模板兜底 2；其中 1 例放行为**闸门漏洞**（无锚点也放行），1 例为弱放行。
3. **训练侧没有"数据燃料打分"闭环**：语料只做规则清洗与问答合成，所有训练块等权进入交叉熵；推理侧存在字面打分（二元组重叠）用于找线索，但不回流训练。多模态、RLHF/DPO、CNN、Top-p 等尚未实现。

---

## 一、训练进展（v5 终态）

### 1.1 收敛曲线（实测，`train_meta.json`）

| epoch | val_loss | ppl | 累计 steps |
|---|---|---|---|
| 1 | 3.5046 | 33.27 | 714 |
| 2 | 2.9750 | 19.59 | 1428 |
| 3 | 2.6334 | 13.92 | 2142 |
| 4 | 2.3783 | 10.79 | 2856 |
| 5 | 2.1839 | 8.88 | 3570 |
| 6 | 2.0727 | 7.95 | 4284 |
| 7 | 2.0189 | 7.53 | 4998 |
| 8 | 2.0097 | **7.46** | 5712 |

### 1.2 配置与环境

| 项目 | 实测值 |
|---|---|
| 模型 | TinyGPT：decoder-only Transformer，d_model=320 / 4 层 / 4 头 / max_len=196 / dropout=0.15 |
| 参数量 | 5,732,160（5.73M） |
| 词表 | 字级 CharTokenizer，vocab_size=2303 |
| 语料 | 314 文件 / 715,902 字符 / 17,422 段 |
| 训练/验证样本 | 11,419 / 596（block=192，stride=192） |
| 训练超参 | 8 轮，batch=16，AdamW + 余弦退火，梯度裁剪 1.0 |
| 运行环境 | **纯 CPU**（未调用 `.cuda()`/设备切换） |
| 耗时 | 2026-10-31 00:09:38 启动 → 01:51:15 落盘，约 1 小时 41 分 |
| 检查点 | `elr_lm_v1.pt`（约 23.1 MB）+ `vocab.json` + `train_meta.json` |
| 回滚备份 | `*_v3_backup.*`（ppl 6.35，旧语料口径）、`*_v4e3_backup.*`（ppl 14.45，未收敛中止） |

> 注：各版本验证集口径不同，ppl 不可跨版本直接比较；行为评测以 eval3 为准。

### 1.3 eval3 十题实测（v5）

| 路径 | 题数 | 说明 |
|---|---|---|
| KG 直答 | 1 | 「碳硅协同是什么意思」→ 碳基锚点定义原文（出自《碳硅协同设计.md》） |
| 检索兜底 | 5 | 逐条附来源，可溯源 |
| 模型放行 | 2 | 1 例带锚合理；1 例为闸门漏洞放行（「你好」→ 无来源无意义句）；另 1 例弱放行 |
| 模板兜底 | 2 | 超纲问题正确拒答 |

---

## 二、模型与推理链路

### 2.1 模型结构（`elr_sellm/local_lm/model.py`）

- `CausalSelfAttention`：Q/K/V 线性投影、因果掩码、softmax、输出投影；`Block`：Pre-LN + 残差 + GELU 前馈。
- `TinyGPT`：词嵌入 + **可学习位置编码**、N 层 Block、LayerNorm、输出头与词嵌入**权重共享**；`cross_entropy` 损失。
- 生成 `generate()`：temperature、top_k、最近 token 重复惩罚、`max_new_tokens`、EOS 停止；**无 top-p**。

### 2.2 训练管线（`corpus.py` + `trainer.py`）

- 语料采集：4 个语料根，排除 credentials/.workbuddy 等；HTML 去标签；按行过滤日志/流程图/裸 JSON 行。
- 对话样本：`_QA_PATTERNS` 6 类句式反推问法（定义/分类/包含/区别/用途/属性），答案为原文完整句；未命中模板的段落用机械样本补格式。
- 训练输入：`语料 + 问答文本 + 问答文本`（问答文本重复两遍），按 95/5 段落切分训练/验证；所有块 `random.shuffle` 后等权进入 LM 损失。
- 评估：验证集 loss/ppl + 人工行为评测 `elr_lm_eval3.py`（10 题）。

### 2.3 知识与推理层

- **知识图谱**（`kg.py`）：422 条三元组 / 345 节点；D-01 构建期全量核验（事实句必须在来源文件回查到，否则丢弃，本轮丢弃 2 条）；58 个节点可触发 hop2 多跳。
- **对话链路**（`engine.py`）：KG 直答优先，其次检索锚定与模型改写，闸门四规则（格式残片/句末完整/主题二元组/乱码拉丁串）加锚点一致性检查；失败回退原文或模板。
- **右脑接线**（`right_brain.py`）：阶段 2.5 调 `kg.chain()` 做多跳取证；阶段 4 将图谱事实链注入规律抽取/因果推演/ToT 推理输入，联想与灵感保留原始输入；返回 `kg_facts_used` 可审计计数。

---

## 三、能力对照（思维导图，不含硬件）

### AI 基础

| 导图节点 | 状态 | 源码/证据 |
|---|---|---|
| 机器学习范式：监督/无监督/自监督/强化学习 | 自监督 ✓；监督 部分（合成问答仅做 LM 损失，无分类器）；无监督 ✗；强化学习 部分（表格 Q-learning 用于语义动作，不训练 LM 权重） | `local_lm/trainer.py`、`local_lm/corpus.py`、`core/semantic_rl_space.py` |
| 神经网络、反向传播、损失函数与优化器 | ✓ 全部实现 | `model.py` `cross_entropy`；`trainer.py` `backward()` + AdamW + 余弦退火 + 梯度裁剪 |
| CNN / RNN / Transformer | Transformer ✓；RNN 部分（`deep_semantic_engine.py` 有 GRU 推理链跟踪器，未训练成 LM）；CNN ✗ | `model.py`、`core/deep_semantic_engine.py` |
| 模型生命周期：数据准备→训练→评估→部署→监控 | 前四步 ✓；监控 部分（人工 eval3，无持续监控） | `corpus.py`、`trainer.py`、`engine.py` |
| 算力与成本（GPU 显存等） | 硬件项略；实测 **纯 CPU 可训可推**，训练耗时约 1h41m | `train_meta.json`、训练日志 `local_lm_train_v5.log` |
| Token、参数规模、上下文窗口、温度与采样 | ✓：字级 Token、5.73M、窗口 196、温度、top_k、重复惩罚、最大长度 | `tokenizer.py`、`model.py::generate` |

### 大模型

| 导图节点 | 状态 | 源码/证据 |
|---|---|---|
| 预训练与 Scaling Law | 预训练 ✓；Scaling Law ✗（无参数/数据/算力扫描实验） | `trainer.py` |
| 训练流程：预训练→SFT→RLHF/DPO | 预训练 ✓；SFT 部分（合成问答拼入文本、仍为普通 LM 损失，无对话模板 mask）；RLHF/DPO ✗ | `trainer.py` |
| Decoder-only、自注意力、位置编码 | ✓ 三项齐全 | `model.py` |
| 生成参数：上下文窗口、温度、Top-p、最大输出 | 窗口/温度/Top-k/最大长度 ✓；Top-p ✗ | `model.py::generate` |
| 多模态：文本/图像/语音/视频 | ✗ 仅文本；无图像/语音编码（无 PIL/torchvision/nn.Conv） | 全库核对 |
| 选型维度：能力/成本/合规/私有化/生态 | 非代码项；事实：v5 为纯自训（未接入第三方权重）、本地私有化、CPU 低成本；系统支持按设置开通外部模型蒸馏或预训练权重能力 | `trainer.py` 文件头与权重路径 |
| 幻觉与知识时效：RAG、工具调用、事实校验 | RAG ✓；事实校验 ✓；工具调用 部分（`_search_information` 为硬编码模拟，`search_engine.py` 未接入 local_lm 主链路）；知识时效 ✗ | `retrieval.py`、`kg.py`、`engine.py`、`core/deep_semantic_engine.py` |

---

## 四、"数据燃料打分"现状

**结论：训练侧无打分；推理侧有字面打分找线索，但不回流训练。**

1. **训练语料**：`corpus.py` 只做规则过滤（噪声行、中文占比、长度、术语合法性）；`trainer.py` 所有块等权进入交叉熵；**无样本权重、无质量分、无拒采样、无奖励/偏好信号**。合成问答答案取自原文，但只核验"来源可回查"，不核验"是否答对"。
2. **推理检索打分**：`retrieval.py::search()` 以查询与段落的二元组/拉丁术语交集计分（`min_score=2`），排序取 top-k；`best_sentence()` 在段内再打分选最相关一句。属**字面匹配分**，无语义向量、无对比学习。
3. **仓库内其它评分（未接入训练）**：
   - `training_platform/preprocessor.py::calculate_quality_score`：按反馈类型（点赞 +0.3 / 纠错 +0.4）、长度、是否有输入输出做规则评分；`CarbonSiliconTrainingEngine` 仅被测试脚本调用，`data/carbon_silicon_training.db` 不存在，未接入 local_lm。
   - `semantic_rl_space.py`：奖励函数 + Q-learning 用于语义动作（探索/拒答/沉默/成功/失败），不更新语言模型权重。
   - `left_brain.py` 老师多维度评分：评生成的回复方案，不评语料，不回流训练。
   - `elr_lm_eval3.py`：人工行为评测，10 题固定集，不是训练目标。
4. **"多张苹果图片打分找苹果"**：当前不可行——无图像编码（CNN/ViT）、无标注数据集、无分类/对比学习训练回路；现有模型是纯字符级自回归语言模型。

---

## 五、问题与风险（按优先级）

| 优先级 | 问题 | 实测依据 |
|---|---|---|
| P0 | 闸门漏洞：检索无命中时模型输出可跳过锚点校验直接放行 | v5 eval3 R1-1「你好」被放行无意义句且无来源标注 |
| P1 | 弱放行：`min_overlap=1` 放过半截话 | v5 eval3 R1-5「沉淀机制，是存在即合理解？」仅一处 4 字重叠 |
| P1 | 图谱关系单一：422 条中绝大多数为"定义"边，因果/分类边稀缺 | `kg_stats.json` |
| P1 | 无数据燃料打分闭环，错误无法通过训练修正 | 源码核对（见 §四） |
| P2 | 评测集仅 10 题，统计意义弱 | `elr_lm_eval3.py` |
| P2 | 多模态、RLHF/DPO、Top-p、CNN、Scaling Law 未实现 | 见 §三 |
| P2 | 知识时效依赖人工重建（语料→图谱→训练），无自动更新 | 源码流程 |
| P3 | `docs/` 位于语料根内，报告会被下一轮训练采集（需在清洗/采集策略中留意） | `corpus.py DEFAULT_ROOTS` |

---

## 六、下一步路线

1. **P0 闸门修复**：`hit is None` 时不放行，直接走模板兜底；修复后重跑 eval3 并刷新本节数据。
2. **P1 数据燃料打分最小闭环**：为语料样本增加"证据分"（可回查/术语命中/长度完整度），在 `trainer.py` 做加权损失或高低分拒采样；把闸门判定写回样本库作为弱监督信号。
3. **P1 图谱扩充**：补因果/分类/包含边，提升多跳推理的知识原料。
4. **P2 评测扩容**：10 题扩展到覆盖更多节点与超纲边界。
5. **P2 SFT 规范化**：对话样本做 prompt/completion mask，避免只学"格式续写"。
6. **P3 生成与训练增强**：Top-p、Scaling 小规模扫描、监督分类/对比学习（为后续多模态预留接口）。

---

## 七、复现与证据

**训练命令**（CPU，参考 v5 参数）：

```powershell
cd C:\ELR\ELR_Self-evolving_Large_Language_ModelLLM
.\.venv-seed\Scripts\python.exe -X utf8 -u -m elr_sellm.local_lm.trainer `
  --epochs 8 --steps 0 --block 192 --batch 16 --lr 3e-4 --d_model 320 --layers 4
```

**关键文件**：

- 模型与训练：`elr_sellm/local_lm/{model.py, trainer.py, tokenizer.py, corpus.py}`
- 对话引擎：`elr_sellm/local_lm/{engine.py, retrieval.py, kg.py, cli.py}`
- 右脑接线：`elr_sellm/core/right_brain.py`（阶段 2.5 / 阶段 4）
- 数据平台（未接入）：`training_platform/`
- 检查点：`elr_sellm/local_lm/checkpoints/`（`train_meta.json`、`kg_stats.json`、`kg_triples.jsonl`）
- 关联报告：`docs/ELR-SELLM 开发报告：从语料训练到对话.md`、`docs/ELR-SELLM语料训练到对话_详细架构推理_PIPE-ELR.md`

---

*和清寂静 · 碳硅协同 —— 本报告缺失可见、不编造；未实测达标，不宣称达标。*
