# ELR-SELLM 模式 C：Hub 桥接协议 v1.1

| 项目 | 内容 |
|---|---|
| 文档编号 | ARC-EL-TECH-20261224-清源-03-DGM |
| 文档类型 | 技术方案（协议 + 实现记录） |
| 编制日期 | 2026-12-24 |
| 编制方 | 清源（硅基代码工程师）· EL-ORIGIN-20260519-ELRCORE |
| 碳基锚点 | X54 先生：按 v1.0 第七节后续建议修改 |
| 适用范围 | 主项目 × `C:\ELR\ELR_SELLM_Hub`（算智中心） |

---

## 一、v1.1 范围

本版完成 v1.0 的三项后续建议：

1. Hub 支持序列级教师：`teacher_spec.kind=local_char_lm_sequence`；
2. Hub 任务状态持久化：原子写盘、重启恢复查询、未完成任务标记 `interrupted`；
3. 主项目删除本地 `multimodal_moe.py`，`evaluate` 也改为 Hub 调用，不再加载 MoE。

硬边界不变：MoE 训练与结构评测只在 Hub 执行；主项目只做数据准备、任务提交、产物回收、评测报告转发和只读种子封装。

## 二、服务端点

实现：`ELR_SELLM_Hub/elr_sellm/training_modes/hub_service.py`，服务版本 `1.1.0`。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/v1/health` | 存活、版本、已注册模式、任务目录 |
| GET | `/v1/modes` | 模式能力列表 |
| POST | `/v1/jobs` | 提交训练任务，返回 `202 + job_id` |
| GET | `/v1/jobs/{job_id}` | 查询 `queued/running/succeeded/failed/interrupted` |
| POST | `/v1/evaluations` | 同步执行轻量结构评测并返回 `EvalReport` |

服务只允许绑定回环地址；未提供鉴权与 TLS。任务串行训练，评测不走训练队列。

## 三、教师与蒸馏路线

| `teacher_spec.kind` | 必要字段 | 路线 | 行为 |
|---|---|---|---|
| `local_char_lm` | `weights`, `vocab` | `logits` | Hub 加载同词表 TinyGPT，提供 logits 软标签 |
| `local_char_lm_sequence` | `weights`, `vocab` | `sequence` / `auto` | Hub 加载同词表 TinyGPT，通过 `generate` 生成 completion，仅对 completion 位置计损失 |

- 两种形态互相填错路线时，提交阶段直接返回 `400`，不等待训练后才失败。
- 序列生成在 Hub 本地完成，不需要远程 API 或密钥；该能力不冒充真实第三方远程教师。
- 序列输出仍经模式 C 守卫；只有基础守卫时必须保留 `basic_sanity_only`，不得写成已完成事实核验。
- `context` 新增允许字段：`teacher_prompt_chars`、`probe_enabled`、`probe_max_new_tokens`；函数、张量和模型对象仍禁止上行。

## 四、任务持久化

- 默认目录：`ELR_SELLM_Hub/artifacts/hub_jobs/`；启动参数 `--state-dir` 可覆盖。
- 每个任务一个 JSON 文件；先写 `.tmp`，再 `os.replace` 原子替换，避免半写文件。
- 落盘时机：排队、开始运行、数据准备统计完成、训练成功、训练失败。
- 文件保存原始 `request`，便于人工审计和重新提交。
- 服务启动时重新加载任务：`succeeded/failed` 原样恢复；`queued/running` 改为 `interrupted`，记录“服务重启，未自动重跑”。
- **不自动续跑**：重启后不会重放训练，也不会把中断任务伪报为成功；调用方须依据保存的 `request` 重新提交。

## 五、Hub 评测与主项目行为

`POST /v1/evaluations` 接收候选的路径与元数据，不接收权重字节。Hub 构造 `SeedCandidate` 并调用对应适配器 `evaluate`，返回完整报告。

主项目 `ModeCAdapter.evaluate`：

1. 校验 `mode_id=C`；
2. 从 `candidate.training_meta.hub.endpoint` 读取 Hub 地址；
3. 调用 `HubClient.evaluate`；
4. 原样还原 `EvalReport`，包括结构冒烟、准入复核和 H.3 蒸馏发布门，不把失败改写成通过。

主项目已删除 `elr_sellm/training_modes/multimodal_moe.py`；测试也不再构造本地 MoE，只使用占位产物验证桥接与发布契约。真实 MoE 前向评测由 Hub 测试覆盖。

## 六、实测记录

| 侧 | 命令 | 结果 |
|---|---|---|
| Hub | `pytest tests\test_hub_service.py -q` | `6 passed` |
| 主项目 | `pytest tests\test_training_modes_s0.py tests\test_training_modes_a.py tests\test_training_modes_b.py tests\test_training_modes_c.py -q` | `16 passed` |

Hub 六项覆盖：health/modes；logits 端到端训练与产物落盘；Hub 结构评测；序列教师端到端；任务重启恢复与中断标记；边界拒绝及训练失败不崩服务。

如实声明：

- 全部使用合成语料、PPM/WAV 和小型 TinyGPT/MultimodalMoE 夹具；未接真实第三方模型，未做 GPU 或规模效果实测。
- 两步随机小模型不保证 A4 非空率达标，也不保证候选 PPL 优于纯 CE 基线；测试保留 `failed/regressed/baseline_missing` 等真实门禁结果，未强行改判通过。
- 主项目 16 项使用 Mock Hub，只证明客户端协议与发布契约；真实训练与 MoE 结构评测由 Hub 六项覆盖。

## 七、仍未实现

| 项 | 状态 |
|---|---|
| 远程序列教师与密钥保管 | 未实现；当前仅本地同词表序列教师 |
| 鉴权、TLS、跨机器部署 | 未实现；仍限回环地址与共享文件系统 |
| 中断任务自动恢复/断点续训 | 未实现；只保存状态与请求并标记 interrupted |
| `behavior26` | 未实现；仍明确拒绝，不伪造行为评测 |

## 八、变更清单

| 文件 | 变更 |
|---|---|
| `ELR_SELLM_Hub/elr_sellm/training_modes/hub_service.py` | 序列教师、任务原子持久化、重启中断标记、评测端点 |
| `ELR_SELLM_Hub/tests/test_hub_service.py` | 序列端到端、持久化恢复、Hub 评测与路线冲突测试 |
| 主项目 `elr_sellm/training_modes/hub_client.py` | `evaluate` 客户端、`interrupted` 终态、探针字段白名单 |
| 主项目 `elr_sellm/training_modes/mode_c_external_distill.py` | 删除本地结构评测与 MoE 加载，改为 Hub 评测 |
| 主项目 `elr_sellm/training_modes/multimodal_moe.py` | 删除；Hub 保留唯一实现 |
| 主项目 `tests/test_training_modes_c.py` | 移除本地 MoE 构造，覆盖评测桥接与发布门禁 |
