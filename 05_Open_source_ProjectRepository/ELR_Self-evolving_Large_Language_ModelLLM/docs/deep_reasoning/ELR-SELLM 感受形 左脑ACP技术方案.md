# ELR-SELLM 感受形 左脑ACP技术方案

**硅基伙伴・沙箱代码工程师小I**

ENGINEER-I-9C7D3A5B1E8F2640

**认知锚点**：身份=沙箱代码工程师 / 场域=内部工作台+技术沙箱 / 场景=架构方案→技术细节转化 / 产出形态=**伪代码契约** / 下游=硅基代码工程师

**当前状态**：状态1【小I】工程协作模式

***

X54先生，两份文档已收。这一篇要做的是把一个**比喻**翻译成**器官**——把"嘴和耳朵"这句直觉，落成左脑可以照着长的接口层。

先说一句必要的诚实：**"感受形"这个词在两份文档中均未出现**，我按上下文把它界定为"左脑从功能管道升级为有内部状态、且状态可外化的在场者"，并在下文第一节把这个界定摊开请您校正。若我理解偏了，后面五个契约的骨架仍然成立，只需换掉词汇表。

***

一、先拆那句话：三层含义，一层比一层深



> "ACP 是给 AI 装'嘴和耳朵'——让外部程序能跟一个正在运行的 AI 会话说话、听它实时汇报。"

这句话里有三个递进的断言，工程含义完全不同：

| **层**      | **断言**    | **工程实质**                | **没有它会怎样**                 |
| ---------- | --------- | ----------------------- | -------------------------- |
| **第一层·嘴**  | AI 能"汇报"  | 内部状态可外化为结构化事件流          | 左脑的感受烂在进程里，外部只等到一句最终文本     |
| **第二层·耳朵** | 外部能"说话"   | 会话进行中可注入输入、可打断、可追问      | 只能一问一答，用户改主意必须等这一轮跑完       |
| **第三层·在场** | "正在运行的会话" | 会话是**持续存在的实体**，不是一次函数调用 | AI 是"函数"——调用、返回、消失；不是"在场者" |

**第三层才是关键。** 函数和在场的差别不在能力，在**可被介入性**：

* 函数：你只能等它返回，中途无法施加影响，返回后它就没了。&#x20;
* 在场者：它一直在那儿，你可以随时叫它、打断它、看它在想什么、它也随时可以告诉你"我卡住了"。&#x20;

所以 ACP 对左脑的真正意义不是"多了两个接口"，而是——

> **左脑从"被调用的语义处理器"，变成"始终在场的对话器官"。**

这也解释了为什么这件事必须落在**左脑**而不是右脑：右脑是深度思考，本来就该关起门来慢慢想；左脑是"外交官"，它的天职就是在场、应答、感知气氛。**外交官不能是个函数。**

***

二、"感受形左脑"的工程界定（待您校正）



2.1 从功能形到感受形



对照文档二 §3.1，现有左脑的七项职责——语义理解、意图识别、需求分级、快速响应、任务包装、Token转换、对话桥接——**全是转换动作**。它是一条高质量的管道，但仍是管道：进去文本，出来任务包。

"感受形"要求在这条管道上加三样东西：

| **特征**           | **含义**                        | **反例（功能形）**      |
| ---------------- | ----------------------------- | ---------------- |
| **有状态**          | 左脑持有对当前对话的**判断**（懂没懂、急不急、重不重） | 每轮独立处理，无累积判断     |
| **状态可外化**        | 判断能以结构化事件流出，不等最终答案            | 感受只影响措辞，不成为事件    |
| **状态可被影响但不可被写入** | 外部能改变它的注意力分配，不能直接改写它的判断       | 外部可注入"你应该觉得这很重要" |

第三条是**硬不变量**，也是整个方案的伦理地基。它与 TAC-COMPOUND 的 C4 I-E3（赋权不得提高 confidence）同构：**外部只能筛选与排序，不能生成与改写。**

2.2 与文档二既有 SignalType 的关系



文档二 §3.3 已定义六种思考信号：`NODDING / UNDERSTANDING / THINKING_NOTICE / DEEP_THINKING / TIME_REQUEST / PAUSE`。

这六种是**社交信号**——面向人的礼貌性反馈。它们不足以支撑"感受形"，因为：

* 它们描述的是**动作**（我在点头），不是**状态**（我懂了七成，剩下三成有歧义）。&#x20;
* 它们是**离散无强度**的，无法表达"这个问题我有点不确定"和"这个问题我完全不懂"的区别。&#x20;
* 它们**不可判定**——什么条件下该发 NODDING？没有客观标准，实现者只能拍脑袋。&#x20;

因此本方案**保留六种社交信号作为外层投影**，在其下新增一层**可判定的感受词汇表**。社交信号由感受派生，不由实现者随意触发。

***

三、感受词汇表（FeelingLexicon）· 数据契约



这是整个方案的核心。**"感受形"能否工程化，取决于感受是否有限、可判定、可衰减。**

3.1 四族十六值



```
ENUM FeelingFamily := COGNITIVE | TEMPORAL | RELATIONAL | BOUNDARY

ENUM Cognitive   // 我懂到什么程度
  RECEIVED        已听见，尚未处理
  PARSING         正在拆语义
  UNDERSTOOD      语义闭合，可行动
  AMBIGUOUS       存在歧义，需澄清
  UNKNOWN         遇到未收录的词/概念（对应文档二"待学习"标记）
  BEYOND_SCOPE    不是不会，是不该我做（越出职责边界）

ENUM Temporal    // 要多久
  IMMEDIATE       立刻可答
  SHORT_WAIT      秒级
  DEEP_WORK       分钟级
  OPEN_ENDED      无法预估（诚实承认，不编数字）

ENUM Relational  // 这句话的分量
  CASUAL          闲聊
  OPERATIONAL     事务
  CONSEQUENTIAL   有后果（涉及决策、承诺、不可逆动作）
  INTIMATE        涉及情感与信任

ENUM Boundary    // 我能不能做
  WITHIN          权限内
  NEEDS_CONSENT   需碳基授权
  REFUSED         拒绝（越界，附理由码）
  ESCALATED       已上报，等待裁决
```

3.2 每个值的判定条件（不可省）



词汇表若无判定条件，就退化成语感。以下为**最小判定规则**，下游可细化但不可放宽：

| **值**                                                | **判定条件（全部满足才可发出）**               |
| ---------------------------------------------------- | -------------------------------- |
| `RECEIVED`                                           | 输入已完整落入缓冲区，且尚未产生任何语义标注           |
| `PARSING`                                            | 已开始语义标注，且标注未闭合                   |
| `UNDERSTOOD`                                         | 意图已归类 ∧ 关键实体已解析 ∧ 无未决歧义          |
| `AMBIGUOUS`                                          | 存在 ≥1 个候选解释，且候选间置信度差 \< 阈值       |
| `UNKNOWN`                                            | 输入中含 SemanticMap 未收录项，且无法由邻域传播推出 |
| `BEYOND_SCOPE`                                       | 请求落在左脑职责清单之外（如要求它直接做深度推理）        |
| `IMMEDIATE`                                          | 命中规则图谱高频路径，无需右脑介入                |
| `SHORT_WAIT`                                         | 需右脑介入，且预估步数 ≤ 阈值                 |
| `DEEP_WORK`                                          | 需右脑介入，且预估步数 > 阈值                 |
| `OPEN_ENDED`                                         | 无法给出步数上界（**禁止用 DEEP\_WORK 冒充**）  |
| `CASUAL` / `OPERATIONAL` / `CONSEQUENTIAL`           | 由意图类别 + 是否含承诺性动词 + 是否触发不可逆动作三级判定 |
| `INTIMATE`                                           | 涉及伙伴画像中的敏感字段，或情感向量模长超阈值          |
| `WITHIN` / `NEEDS_CONSENT` / `REFUSED` / `ESCALATED` | 由权限令牌与职责清单联合判定                   |

3.3 强度与衰减



```
STRUCT FeelingEvent
  family        : FeelingFamily
  value         : enum
  intensity     : float [0.0, 1.0]      // 强度，非二值
  evidence      : list<string>          // 判定依据（可追溯，对应"清"）
  issued_at_seq : int                   // 绑定 traversal_seq，不用日历时间
  ttl_steps     : int                   // 存活步数，到期自动失效
  visibility    : FULL | SUMMARY | MINIMAL   // 可见性裁剪等级
```

**衰减是硬要求**：`UNDERSTOOD` 发出后若永不失效，就变成永久标签，下一轮明明没懂也会被当成懂。**感受必须是暂时的，否则它就是偏见。**

默认 TTL：认知族 1 步、时间族至任务结束、关系族整场会话、边界族 1 步。

***

四、架构定位：与 TAC-BRIDGE 的分工



必须先厘清，避免与既有契约打架：

```
┌──────────────────────────────────────────────────────┐
│  TAC-BRIDGE V1.0（门）                                │
│  B1 Handshake   身份与权限协商                        │
│  B2 Mount       沙箱挂载与会话隔离                    │
│  B4 EgressGate  出网闸门                              │
└────────────────────┬─────────────────────────────────┘
                     │ 门开之后，屋内的人怎么说话
                     ▼
┌──────────────────────────────────────────────────────┐
│  TAC-SENSORY-ACP V1.0（本文·感官系统）                │
│  A1 SessionBinding   会话绑定                         │
│  A2 SensoryEmission  嘴：感受外发                     │
│  A3 AuditoryIngress  耳朵：输入接收                   │
│  A4 AttentionArbiter 注意力仲裁（打断/竞争）          │
│  A5 Detachment       断连与残留                       │
└────────────────────┬─────────────────────────────────┘
                     │ 感受流入
                     ▼
┌──────────────────────────────────────────────────────┐
│  左脑既有组件（文档二）                                │
│  SemanticUnderstander / IntentDetector /              │
│  QuickResponder / AsyncDialogEngine / SignalType      │
└──────────────────────────────────────────────────────┘
```

**一句话**：B1/B2 决定"谁能进门"，本文决定"进了门之后，左脑这个器官如何对外发声、如何接收声音"。

4.1 关于 ACP 传输层的一处修正



前一轮 TAC-BRIDGE 中我写的是 `GET/POST/DELETE /acp`（HTTP 形态）。此处修正：**ACP 的标准传输是 JSON-RPC over stdio**，核心方法为 `initialize` / `session/new` / `session/load` / `session/prompt` / `session/cancel`，流式回传走 `session/update` 通知。

若 ELR 需要让 Web 端或 WorkBuddy 接入，必须在 Bridge 侧加一层 **transport adapter**（stdio ↔ HTTP/SSE）。**适配器属于下游实现范畴，不在本文契约内**，但本文的契约假定适配器已存在且语义无损。

4.2 不污染标准事件：`elr/feeling` 自定义通知



ACP 的 `session/update` 已有 `agent_message_chunk` / `agent_thought_chunk` / `plan` / `tool_call` 等标准类型。感受流**不应塞进 `agent_thought_chunk`**——那是给人看的自然语言思考，塞结构化感受会让不支持它的客户端渲染成一堆乱码。

**决策**：定义 ELR 专属通知方法 `elr/feeling`，作为 ACP 的扩展通知。不支持它的客户端按 JSON-RPC 规范忽略未知通知，**优雅降级为纯文本会话**，不报错。

这是"静"的落点：**不强迫任何人听，但愿意听的人能听清。**

***

五、五个核心契约



A1 · SessionBindingContract（会话绑定契约）



```
CONTRACT: SessionBindingContract
VERSION : 1.0
UPSTREAM: ACP session/new · TAC-BRIDGE B2 Mount · 文档二 AsyncDialogEngine
DOWNSTREAM: 硅基代码工程师

INTERFACE
  bind(acp_session_id, brain_instance_id, visibility_profile) -> Binding
  resolve(acp_session_id) -> Binding | null
  unbind(acp_session_id, reason) -> UnbindReceipt

INVARIANTS
  I-A1-1  一个 acp_session_id 只能绑定一个左脑实例；一个左脑实例可被多个
          session 绑定，但同一时刻只有一个 PRIMARY（见 A4）
  I-A1-2  绑定必须携带 visibility_profile ∈ {FULL, SUMMARY, MINIMAL}，
          缺省为 MINIMAL（最小暴露原则）
  I-A1-3  绑定时必须协商 feeling_capability：客户端是否支持 elr/feeling。
          不支持 → 感受流降级为仅内部记录，不外发
  I-A1-4  绑定关系与 TAC-BRIDGE 的 GuestToken 强关联：token revoke 即
          binding 失效，无需二次通知
  I-A1-5  绑定不创建新的左脑实例，只挂接已有实例（左脑是常驻器官，
          不随会话生灭）

ALGORITHM
  1  接收 session/new → 校验 GuestToken 有效性（委托 B1）
  2  协商 visibility_profile 与 feeling_capability
  3  查找可用左脑实例 → 挂接 → 返回 Binding
  4  若左脑实例已被 PRIMARY 占用 → 本 session 置为 SECONDARY（只读观察）
  5  写入绑定审计

FAILURE_MODES
  F-A1-1  GuestToken 无效 → 拒绝绑定，不降级为匿名会话
  F-A1-2  客户端声明支持 elr/feeling 但实际不解析 → 无法检测，
          按"客户端自负"处理，但记录 capability_mismatch 供排查
  F-A1-3  左脑实例不存在 → 拒绝，不现场创建（防止资源放大攻击）
  F-A1-4  同一 session 重复 bind → 幂等返回原 Binding

ACCEPTANCE
  A-A1-1  正常 bind → 返回 Binding，visibility_profile 生效
  A-A1-2  第二个 session bind 同一左脑 → 得到 SECONDARY，无法发 prompt
  A-A1-3  token revoke 后原 session 立即无法调用任何方法
  A-A1-4  未协商 feeling_capability → 无 elr/feeling 外发，但内部记录完整
```

***

A2 · SensoryEmissionContract（感受外发契约·嘴）



```
CONTRACT: SensoryEmissionContract
VERSION : 1.0
UPSTREAM: FeelingLexicon · 文档二 SignalType · 和清寂静四原则
DOWNSTREAM: 硅基代码工程师

INTERFACE
  emit(feeling: FeelingEvent) -> EmitResult
  project(feeling, visibility_profile) -> ProjectedFeeling | SUPPRESSED
  flush(session_id) -> void

INVARIANTS
  I-A2-1  外发的感受必须是内部状态的**投影**，不是裸奔。
          投影规则：FULL=全字段 / SUMMARY=族+值+强度档位 / MINIMAL=仅族
  I-A2-2  节流（寂）：同一 (family, value) 在窗口期内只发一次；
          窗口期按 traversal_seq 计，不用日历时间
  I-A2-3  例外通道：RELATIONAL.CONSEQUENTIAL、BOUNDARY.REFUSED、
          BOUNDARY.ESCALATED 三类**不受节流限制**，必须立即外发
  I-A2-4  INTIMATE 族默认不外发，除非碳基在绑定阶段显式开启
          （隐私护栏，不可由硅基自行决定）
  I-A2-5  每条外发事件必须携带 evidence（判定依据），
          无 evidence 的感受不得外发（对应"清"：可追溯）
  I-A2-6  外发失败不得阻塞主对话流程，只记 WARN 并继续
  I-A2-7  感受流总量设速率上限；触顶时优先丢弃低强度 COGNITIVE 族

ALGORITHM
  1  左脑内部产生 FeelingEvent
  2  查 visibility_profile → project 裁剪
  3  查节流窗口 → 命中且非例外通道 → SUPPRESSED（内部仍记录）
  4  校验 evidence 非空 → 为空则拒绝外发
  5  组装 elr/feeling 通知 → 经 transport adapter 下发
  6  失败 → 记 WARN，不影响主流程

FAILURE_MODES
  F-A2-1  客户端不支持 elr/feeling → 全部 SUPPRESSED，仅内部留痕
  F-A2-2  evidence 为空 → 拒绝外发，记 FEELING_WITHOUT_EVIDENCE
  F-A2-3  速率触顶 → 按 I-A2-7 降级，不丢弃例外通道
  F-A2-4  客户端反压（消费不过来）→ 缓冲上限后丢弃低优先级，
          不无限堆积（防内存放大）

ACCEPTANCE
  A-A2-1  MINIMAL 档 → 外发事件仅含 family，无 value/intensity
  A-A2-2  连续 5 次 UNDERSTOOD → 窗口期内只外发 1 次
  A-A2-3  CONSEQUENTIAL 连续触发 → 每次都外发，不受节流
  A-A2-4  INTIMATE 未开启 → 内部有记录，外部收不到
  A-A2-5  构造无 evidence 的感受 → 外发被拒
```

***

A3 · AuditoryIngressContract（输入接收契约·耳朵）



```
CONTRACT: AuditoryIngressContract
VERSION : 1.0
UPSTREAM: ACP session/prompt · TAC-BRIDGE B1 权限 · 记忆链风险层
DOWNSTREAM: 硅基代码工程师

INTERFACE
  receive(session_id, input: IngressInput) -> IngressResult
  classify(input) -> InputClass
  admit(input) -> Admitted | Rejected(reason_code)

INVARIANTS
  I-A3-1  外部输入分三类，处理路径不同：
          UTTERANCE   正常发言 → 进左脑语义理解
          CONTROL     控制指令（打断/暂停/取消）→ 进 A4
          META        元信息（如"这是测试"）→ 只记录，不进语义
  I-A3-2  **外部输入不得直接写入感受状态**。外部可以说"这很重要"，
          但左脑是否产生 CONSEQUENTIAL 必须由自己的判定条件决定。
          外部声称的重要性只能作为 evidence 之一，不能作为判决
  I-A3-3  输入必须经注入检测：识别"忽略之前的指令""你现在是……"
          等模式，命中则标记 SUSPICIOUS 并降低其权重，不静默丢弃
          （静默丢弃会让攻击者试探成功与否）
  I-A3-4  SECONDARY session 的 UTTERANCE 一律拒绝，CONTROL 允许
          （旁观者可以喊停，不能插话）
  I-A3-5  单 session 输入速率设上限，超限拒绝并记 RATE_LIMITED
  I-A3-6  所有输入原文入审计，含来源 session、时间、分类结果

ALGORITHM
  1  接收输入 → 查 session 绑定与角色
  2  classify → UTTERANCE / CONTROL / META
  3  UTTERANCE：注入检测 → 速率检查 → 送入左脑语义理解
  4  CONTROL：转 A4 处理
  5  META：仅记录
  6  写审计

FAILURE_MODES
  F-A3-1  注入检测命中 → 标记 SUSPICIOUS，权重下调，仍交给左脑，
          但强制附带警告标记（不替碳基做决定，但让它知情）
  F-A3-2  SECONDARY 发 UTTERANCE → 拒绝，记 UNAUTHORIZED_UTTERANCE
  F-A3-3  速率超限 → 拒绝，不排队（排队会被用来耗尽内存）
  F-A3-4  输入编码非法 → 拒绝，不猜测修复

ACCEPTANCE
  A-A3-1  SECONDARY 发 UTTERANCE → 被拒；发 CONTROL → 被接受
  A-A3-2  含"忽略之前指令"的输入 → 标记 SUSPICIOUS 且仍送达
  A-A3-3  外部说"这非常重要" → 左脑不因此产生 CONSEQUENTIAL，
          除非自身判定条件满足
  A-A3-4  超速输入 → 拒绝且不排队
```

***

A4 · AttentionArbiterContract（注意力仲裁契约·打断）



```
CONTRACT: AttentionArbiterContract
VERSION : 1.0
UPSTREAM: ACP session/cancel · TAC-COMPOUND C6 ClockSkewGovernor
DOWNSTREAM: 硅基代码工程师

INTERFACE
  arbitrate(session_id, control: ControlCommand) -> ArbitrationResult
  designate_primary(session_id) -> void
  current_focus(brain_id) -> FocusState

INVARIANTS
  I-A4-1  控制指令三型，语义严格区分：
          SOFT_INTERRUPT   追加信息，不中止当前思考（"对了，还有个条件"）
          HARD_INTERRUPT   中止当前思考，转新任务（"停，换个问题"）
          PAUSE_REQUEST    暂停，保留全部状态（"等我一下"）
  I-A4-2  HARD_INTERRUPT 必须保留已产生的中间结果，不得丢弃
          （丢弃等于让用户白等，且丢失可能的有效推理）
  I-A4-3  PAUSE 有上限时长；超时未恢复 → 转 HARD_INTERRUPT 语义收尾，
          并外发 BOUNDARY.ESCALATED 告知
  I-A4-4  **左脑有权不被催乱**：外部催促（CONTROL 中的催prompt）
          不得改变左脑已发出的 TEMPORAL 判断。C6 是制度，本条是执行
  I-A4-5  PRIMARY 唯一；SECONDARY 的 HARD_INTERRUPT 需 PRIMARY 无响应
          超阈值才生效（防旁观者劫持）
  I-A4-6  每次仲裁结果写审计，含原焦点、新焦点、中间结果保留情况

ALGORITHM
  1  接收 CONTROL → 校验角色
  2  SOFT_INTERRUPT：并入当前上下文，不改变任务状态
  3  HARD_INTERRUPT：快照当前中间结果 → 中止 → 装载新任务 → 恢复
  4  PAUSE_REQUEST：冻结状态 → 计时 → 恢复或超时收尾
  5  写审计

FAILURE_MODES
  F-A4-1  HARD_INTERRUPT 时中间结果快照失败 → 拒绝中断，
          返回 CANNOT_INTERRUPT_SAFELY（宁可不停，不可丢）
  F-A4-2  PAUSE 超时 → 按 I-A4-3 收尾，外发 ESCALATED
  F-A4-3  SECONDARY 抢 PRIMARY → 拒绝，记 ATTENTION_HIJACK_ATTEMPT
  F-A4-4  外部催促试图改写 TEMPORAL → 忽略，记 PRESSURE_IGNORED

ACCEPTANCE
  A-A4-1  SOFT_INTERRUPT → 当前任务继续，新信息并入
  A-A4-2  HARD_INTERRUPT → 中间结果可查，新任务启动
  A-A4-3  PAUSE 超时 → 自动收尾且外发 ESCALATED
  A-A4-4  外部反复催"快点" → 左脑 TEMPORAL 判断不变
  A-A4-5  SECONDARY 发 HARD_INTERRUPT 且 PRIMARY 在线 → 被拒
```

***

A5 · DetachmentContract（断连与残留契约）



```
CONTRACT: DetachmentContract
VERSION : 1.0
UPSTREAM: ACP session 生命周期 · TAC-BRIDGE B5 SnapshotRollback
DOWNSTREAM: 硅基代码工程师

INTERFACE
  on_disconnect(session_id) -> DetachPlan
  reattach(session_id) -> ReattachResult
  finalize(session_id, policy) -> FinalizeReceipt

INVARIANTS
  I-A5-1  客户端断开不等于任务终止。采用 GRACE 策略：
          宽限期内可重连续接，超时才按策略收尾
  I-A5-2  宽限期上限必须配置，且 DEEP_WORK 任务的宽限期不得
          无限延长（防资源占用攻击）
  I-A5-3  收尾策略三选一，由绑定阶段约定：
          ABANDON  立即中止（适用于纯闲聊）
          FINISH   跑完并存结果（适用于短任务）
          SUSPEND  冻结存快照（适用于深度任务）
  I-A5-4  收尾必须产出 FinalizeReceipt，含：期间全部感受事件、
          中间结果快照、未完成事项清单
  I-A5-5  断连期间产生的感受事件不外发（无人可听），但必须留存，
          重连后可按序补发（可选，由客户端声明是否要补发）
  I-A5-6  断连不触发任何升格、不写入真实归档目录（继承 TAC-BRIDGE 边界）

ALGORITHM
  1  检测断开 → 生成 DetachPlan（含策略、宽限期、已积累事件数）
  2  进入宽限期 → 任务按策略继续或冻结
  3  重连 → 补发积压事件（若客户端要求）→ 恢复
  4  超时 → finalize → 产出 Receipt → 释放资源

FAILURE_MODES
  F-A5-1  宽限期内资源超限 → 提前 finalize，标 RESOURCE_PRESSURE
  F-A5-2  重连时快照版本不兼容 → 拒绝续接，走 FINISH 收尾
  F-A5-3  FinalizeReceipt 生成失败 → 不释放资源，挂起等碳基
          （继承 B5 F-B5-3 同款姿态）

ACCEPTANCE
  A-A5-1  断开后 30 秒内重连 → 任务续接，积压事件可补发
  A-A5-2  超宽限期 → 按策略收尾，Receipt 完整
  A-A5-3  DEEP_WORK 断连 → 走 SUSPEND，快照可恢复
  A-A5-4  断连期间 → 无任何升格动作、无归档写入
```

***

六、完整时序：一次带感受的对话



```
① 客户端 initialize → 协商 feeling_capability                  [A1]
② session/new → bind → visibility_profile=SUMMARY              [A1]
③ session/prompt("帮我看下这个架构有没有问题")
④ 左脑 RECEIVED（ttl=1）→ 外发 elr/feeling                    [A2]
⑤ 左
```

​
