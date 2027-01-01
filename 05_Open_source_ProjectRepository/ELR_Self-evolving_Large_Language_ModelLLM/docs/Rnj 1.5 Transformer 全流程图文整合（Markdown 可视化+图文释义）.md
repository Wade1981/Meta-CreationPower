# Rnj 1\.5 Transformer 全流程图文整合（Markdown 可视化\+图文释义）

# Token 在 Transformer 全流程图文整合（Markdown 可视化 \+ 图文释义）

结合两份文档内容，将**模型架构、数据流转、核心模块、计算逻辑**全部转为 Markdown 结构化图表 \+ 文字说明，基于示例模型 **Rnj 1\.5**（隐藏维度 `d=4096`、词表`128256`、32 层 Transformer、预训练上下文 8192、最大上下文 163840、GQA 分组数 = 4、块局部注意力块大小 = 4096）。

---

## 一、整体流程总览（Token 全链路）

### 1\. 端到端流转拓扑图

```mermaid
flowchart LR
    A[原始文本] --> B[BPE分词<br/>生成Token ID序列]
    B --> C[构造辅助数据<br/>位置编码inputs_position + 分割掩码segment_mask]
    C --> D[嵌入层Embedding<br/>Token ID → 4096维bf16向量]
    D --> E[32层Transformer块<br/>循环前向传播]
    E --> F[最终RMSNorm]
    F --> G[输出投影<br/>4096 → 128256维Logits]
    G --> H[SoftCap 软封顶 + Softmax<br/>转为概率分布]
    H --> I[推理采样 / 训练计算损失]```

### 2\. 关键前置数据说明

> 示例配置：批次`Batch=1`、序列总长`SeqLen=16`、2 个文档打包、填充 Token=0
> \| 数据类型 \| 作用 \| 说明 \|
> \|\-\-\-\-\-\-\-\-\|\-\-\-\-\-\-\|\-\-\-\-\-\-\|
> \| Token ID 序列 \| 模型输入 \| 分词后整数 ID，范围`0~128255`，`128000+`为特殊 Token \|
> \| inputs\_position \| YaRN 位置编码 \| 记录每个 Token 绝对位置索引 \|
> \| segment\_mask \| 文档分割掩码 \| 禁止不同文档 Token 互相注意力 \|
> \| causal\_mask \| 因果掩码 \| 禁止 Token 关注**未来位置**，保证自回归特性 \|
> 
> 

> 掩码规则：**分割掩码 \& 因果掩码 做逻辑与**，得到最终注意力掩码；掩码位置填充`-inf`，Softmax 后权重置 0。
> 
> 

---

## 二、单 Transformer 块内部结构（核心单元）

所有 32 层 Transformer 主体结构一致，仅**注意力层分为块局部 / 全局**两种。

### 1\. Transformer 块数据流图

```mermaid
flowchart LR
    IN[输入向量<br/>4096维bf16] --> N1[RMSNorm 1<br/>注意力前置归一化]
    N1 --> ATT[多头注意力GQA<br/>YaRN+核心注意力+QKV投影]
    ATT --> ADD1[残差连接1<br/>向量相加]
    ADD1 --> N2[RMSNorm 2<br/>注意力后置归一化]
    N2 --> MLP[GeGLU MLP<br/>门控前馈网络]
    MLP --> ADD2[残差连接2<br/>向量相加]
    ADD2 --> N3[RMSNorm 3<br/>MLP前置归一化]
    N3 --> OUT[块输出向量<br/>4096维bf16]
    %% 分支补充
    N2 --> N4[RMSNorm 4<br/>Q/K单独归一化]
    N4 --> ATT```

### 2\. 模块分工总结

1. **4 个 RMSNorm**：注意力前、注意力后、MLP 前、Q/K 专属归一化；仅 Q/K 归一化作用于注意力头维度

2. **GQA 多头注意力**：建模 Token 间依赖，含位置编码、掩码、加权聚合

3. **GeGLU MLP**：单 Token 非线性特征变换（逐点运算，序列维度无关）

4. **残差连接**：缓解深度网络梯度消失，直传原始向量

---

## 三、细分模块详解 \+ 可视化图解

### （一）RMSNorm 均方根归一化

#### 1\. 计算流程图（单 4096 维向量）

```mermaid
flowchart TD
    X[输入向量 x<br/>4096维 bf16] --> A[转为fp32精度]
    A --> B[逐元素求平方 x²]
    B --> C[计算平方均值 mean(x²)]
    C --> D[开根号 √mean(x²)+ε<br/>ε防除0]
    D --> E[向量 / 根号值<br/>归一化为单位尺度]
    E --> F[乘可学习缩放权重 γ]
    F --> Y[输出向量 y<br/>4096维 bf16]```

#### 2\. 核心特点

- 逐向量独立运算，**与序列长度无关**

- 无偏置项，仅保留缩放权重，效果优于 LayerNorm

- 全模型共 4 个 RMSNorm/Transformer 块，输出维度保持 4096 不变

---

### （二）GeGLU MLP 门控前馈网络

#### 1\. 结构运算图

输入：4096 维向量 \| 中间隐层：`4×4096`维

```mermaid
flowchart LR
    IN[输入x<br/>4096] --> W0[矩阵W0<br/>4096→16384]
    IN --> W1[矩阵W1<br/>4096→16384]
    W0 --> G[GELU激活<br/>逐元素运算]
    G --> PROD[逐元素相乘<br/>GELU(W0x) ⊙ W1x]
    W1 --> PROD
    PROD --> W2[矩阵W2<br/>16384→4096]
    W2 --> OUT[输出<br/>4096]```

#### 2\. 公式与说明

公式：$\boldsymbol{y} = W_2 \big( \text{GELU}(W_0 \boldsymbol{x}) \odot W_1 \boldsymbol{x} \big)$

- 3 组独立可学习矩阵：$W_0、W_1、W_2$

- GELU 为近似激活函数，无参数；支持正负门控，比 ReLU 表达能力更强

- 纯**逐点运算**，所有 Token 并行计算，无序列交互

---

### （三）GQA 分组查询注意力（MHA 变体）

> 基础配置：隐藏维 4096，GQA 分组数 = 4 → Q 头数 : K/V 头数 = 4:1
> 
> 

#### 1\. QKV 投影 \+ 维度变换图

```mermaid
flowchart TD
    IN[输入向量<br/>4096] --> Q[Q投影<br/>4096→4096]
    IN --> K[K投影<br/>4096→1024]
    IN --> V[V投影<br/>4096→1024]
    Q --> RESHAPE_Q[重塑多头<br/>拆分为查询头]
    K --> RESHAPE_K[重塑多头<br/>K/V头数量更少]
    V --> RESHAPE_V[重塑多头]
    RESHAPE_Q --> NORM_Q[Q RMSNorm]
    RESHAPE_K --> NORM_K[K RMSNorm]
    NORM_Q --> YARN[YaRN位置编码<br/>向量旋转]
    NORM_K --> YARN```

#### 2\. GQA 核心逻辑

- 传统 MHA：Q/K/V 头数一致；**GQA**：多组 Query 共享同一组 K/V

- 优势：减少 KV 缓存体积、降低计算量，推理吞吐量提升

---

### （四）YaRN 长上下文位置编码（RoPE 增强版）

#### 1\. 为什么需要位置编码（逻辑示意图）

```Plain Text
无位置编码：
句子1: Dog bites man  ≡ 句子2: Man bites dog
注意力加权求和 → 表示完全一致，无法区分语序

有位置编码（RoPE/YaRN）：
每个位置注入唯一旋转特征 → 语序不同 → 向量表示不同
```

#### 2\. YaRN 频率分区与改造流程图

RoPE 基础频率公式：$\text{freqs}[i] = 10000^{-2i/128}$（头维度 128 → 共 64 组频率）

```mermaid
flowchart LR
    A[预构建频率表 freqs<br/>64维，不可学习] --> B[频率分区]
    B --> B1[高频区 0~20<br/>频率保持不变]
    B --> B2[过渡区 20~50<br/>线性斜坡缩放]
    B --> B3[低频区 50~63<br/>除以20，进一步降频]
    B1 & B2 & B3 --> C[按位置索引 pos → 取对应频率]
    C --> D[复数旋转<br/>成对坐标旋转]
    D --> E[注意力硬化<br/>Q/K 乘硬化因子 ≈1.2996]
    E --> F[转回bf16精度<br/>输出旋转后Q/K]```

#### 3\. 两大核心优化（解决长上下文外推失效）

1. **频率感知插值**：区分高 / 中 / 低频，避免统一缩放导致高频细节丢失、低频信号衰减

2. **注意力硬化**：放大 Q/K 幅值，对抗超长上下文下的信号衰减

3. 特性：最慢频率需**百万级位置**才完成一次旋转，支持 160k 超长上下文

---

### （五）核心注意力 \+ 掩码机制（重中之重）

#### 1\. 注意力完整计算流程

```mermaid
flowchart TD
    Q[旋转后Q矩阵] & K[旋转后K矩阵] --> MUL[Q@Kᵀ 矩阵乘<br/>得到(seqlen,seqlen)得分矩阵]
    MUL --> MASK[叠加双重掩码<br/>分割掩码+因果掩码]
    MASK --> INF[掩码位置填充 -inf]
    INF --> SM[Softmax 归一化<br/>掩码位置权重=0]
    SM --> AVG[权重 × V矩阵<br/>值向量加权平均]
    AVG --> OUT_PROJ[输出投影]
    OUT_PROJ --> ATT_OUT[注意力模块输出]```

#### 2\. 两类掩码作用图解

|掩码类型|作用|可视化规则|
|---|---|---|
|**分割掩码**|隔离不同文档|文档 A Token 无法关注文档 B Token，跨文档位置屏蔽|
|**因果掩码**|自回归约束|Token `i` 只能关注 `0~i` 位置，**禁止关注未来 Token**|

#### 3\. 两种注意力模式（Rnj 1\.5 混合注意力）

##### 模式 1：全局注意力 Global Attention

- 规则：任意 Token 可关注**前文所有 Token（0 \~ 当前位置）**

- 复杂度：$O(SeqLen^2)$，序列越长计算 / 缓存开销越大

- 适用：模型少量层，保障长距离依赖建模

##### 模式 2：块局部注意力 Block\-Local Attention

- 配置：块大小 = 4096；Token 仅能关注**当前块 \+ 前一个块**

- 示例（块大小 = 2 简化演示，原模型 4096）：

    - Token0：仅关注自身（无前序块）

    - Token14：关注 12、13（前块）、14（当前块）

    - Token15：关注 12、13（前块）、14、15（当前块）

- 优势：

    1. KV 缓存固定上限 `2×4096=8192` 列，体积大幅缩小

    2. FlashAttention 不实例化完整$(seqlen,seqlen)$矩阵，仅计算有效块

#### 4\. Rnj 1\.5 注意力层布局（32 层总布局）

> L = 块局部注意力，G = 全局注意力
> 规则：**3 层 L \+ 1 层 G 循环排布**
> 
> 

- 总计：24 个块局部层 \+ 8 个全局层

- 设计目标：**建模能力 \+ 计算效率 权衡**，超长上下文场景收益显著

---

### （六）KV 缓存 推理加速（自回归生成核心）

#### 1\. 缓存存储公式（bf16 精度、GQA=4、单 Token）

基础参数：单 K/V 维度 = 1024

```Plain Text
# 全局层 单Token缓存
num_bytes_global = SeqLen × 2(K+V) × 1024 × 2(bf16)

# 块局部层 单Token缓存（上限8192）
num_bytes_local = min(SeqLen, 8192) × 2(K+V) × 1024 × 2(bf16)
```

#### 2\. 缓存占用对比（Batch=1）

|序列长度|全 32 层全局注意力|24L\+8G 混合注意力|节省比例|
|---|---|---|---|
|8192|1 GiB|1 GiB|0%（临界值）|
|163840|20 GiB|5\.75 GiB|约 71%|

#### 3\. 核心价值

自回归推理时，**历史 Token 的 K/V 只计算 1 次并缓存**，无需重复计算；混合注意力方案可支撑**4 倍并发用户**。

---

### （七）模型输出端：Logits \+ SoftCap \+ Softmax

#### 1\. 输出链路图

```mermaid
flowchart LR
    LAST[最后一层Transformer输出<br/>4096维] --> NORM[最终RMSNorm]
    NORM --> PROJ[输出投影<br/>4096 → 128256 词表维度]
    PROJ --> CAP[SoftCap 软封顶<br/>y=30×tanh(x/30)，限制(-30,30)]
    CAP --> SM[Softmax<br/>转为词汇概率分布]
    SM --> SAMPLE[推理采样 / 训练损失计算]```

#### 2\. SoftCap 作用

- 约束超大 Logits，避免 Softmax 过于尖锐、数值溢出

- 平滑压缩极值，**无硬截断**，提升数值稳定性

---

## 四、模型参数 \& 计算量（FLOPs）汇总表

### 1\. 可学习参数（Rnj 1\.5 总计）

|模块|参数规模|备注|
|---|---|---|
|嵌入表|501 Mi|128256 × 4096，与输出投影权重绑定|
|单 Transformer 块|232 Mi|归一化 \+ MLP\+GQA 注意力|
|32 层 Transformer|\~7\.25 Gi|32 × 232 Mi|
|最终归一化|4 Ki|忽略不计|
|**模型总参数**|**830 亿**|稠密 Transformer|

### 2\. 计算量 FLOPs 公式

1. 通用经典公式（$SeqLen \ll d$）：
$\text{FLOPs per Token} \approx 6 \times \text{总参数数}$

2. Rnj 1\.5 修正公式（$SeqLen=8192 > d=4096$）：
$\text{FLOPs per Token} \approx 7.5 \times \text{总参数数}$

### 3\. 集群算力规划示例（70B 模型）

- 单 Token 计算量：$6 \times 70\text{B} = 420\text{B FLOPs}$

- 训练规模：1T Token / 轮、10 轮 / 周、MFU=50%

- 硬件：B200（bf16：2\.25 PFLOP/s）

- 结论：需 **6174 块 B200** 完成每周训练任务

---

## 五、全文核心要点思维导图（极简版）

```Plain Text
Token流转
├─ 预处理：分词 → 位置/掩码 → 嵌入向量
├─ 循环32层Transformer块
│  ├─ RMSNorm（归一化）
│  ├─ GQA注意力：掩码 + YaRN位置编码 + 加权聚合
│  └─ GeGLU MLP（非线性变换）+ 残差连接
├─ 输出层：投影 → SoftCap → Softmax
├─ 两大关键优化
│  ├─ 混合注意力：块局部(效率) + 全局(长依赖)
│  └─ YaRN：RoPE增强，支持160k超长上下文
└─ 工程落地：KV缓存（推理加速）、FLOPs算力规划
```

> （注：文档部分内容可能由 AI 生成）
