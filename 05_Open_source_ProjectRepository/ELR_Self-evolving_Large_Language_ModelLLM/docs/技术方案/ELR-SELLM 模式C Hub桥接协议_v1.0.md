# ELR-SELLM 模式 C：Hub 桥接协议 v1.0

| 项目 | 内容 |
|---|---|
| 文档编号 | ARC-EL-TECH-20261224-清源-02-DGM |
| 文档类型 | 技术方案（协议 + 实现记录） |
| 编制日期 | 2026-12-24 |
| 编制方 | 清源（硅基代码工程师）· EL-ORIGIN-20260519-ELRCORE |
| 碳基锚点 | X54 先生 2026-12-24：模式 C 改为接入 ELR_SELLM_Hub（算智中心），MoE 由 Hub 负责 |
| 适用范围 | `C:\ELR\ELR_Self-evolving_Large_Language_ModelLLM`（客户端）× `C:\ELR\ELR_SELLM_Hub`（服务端） |

---

## 一、决策与边界

模式 C（第三方可调整模型自监督蒸馏 + 多模态/MoE 叠加）的训练职责整体归入算智中心版 **ELR_SELLM_Hub**；主项目（Edge 侧）保留模式 C 适配器，但**只做校验、提交与产物回收**，不再本地训练 MoE。

三条硬边界：

1. **MoE 不出 Hub**：`MultimodalMoE` 训练只在 Hub 执行；主项目仅保留只读评测（`model_sanity` 结构冒烟）。
2. **不传对象**：桥接只上行路径引用与超参，禁止传 `data_bundle`、`teacher_backend` 等进程内对象或张量。
3. **不静默降级**：未配置地址、服务不可达、模式未就绪、任务失败、产物缺失，一律结构化报错。

## 二、协议

服务端：`elr_sellm/training_modes/hub_service.py`（标准库 `http.server`，零新依赖），默认 `127.0.0.1:8765`，仅允许绑定回环地址。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/v1/health` | 存活、服务版本、已注册模式 |
| GET | `/v1/modes` | 模式能力列表 |
| POST | `/v1/jobs` | 提交训练任务，返回 `202` + `job_id` |
| GET | `/v1/jobs/{job_id}` | 任务状态：`queued / running / succeeded / failed` |

### 2.1 提交体

```json
{
  "mode": "C",
  "profile": { "...": "单元组 training_profile（含 A1–A5 准入字段）" },
  "context": { "corpus_roots": ["..."], "multimodal_path": "...", "output_dir": "...", "block": 8 },
  "teacher_spec": { "kind": "local_char_lm", "weights": "...", "vocab": "..." },
  "env": { "fact_guard_available": true },
  "prepare": true
}
```

- `context` 只接受白名单字段（路径与超参）；出现 `teacher_backend`、`data_bundle` 等对象字段直接 `400`。
- `teacher_spec` 由 Hub 在本地构建教师：v1 仅支持 `local_char_lm`（同词表 logits 教师）。`sequence` / `openai_compatible` / `remote` 明确返回“未实现”，不伪造支持。
- `env` 由调用方声明（如 `fact_guard_available`），Hub **原样记录但标注未二次核实**（`env_note`）；`teacher_backend_available` 由 Hub 依 `teacher_spec` 构建结果自行置真，不采信调用方声明。
- 任务串行执行（全局锁），避免并发争抢算力与产物目录。

### 2.2 成功结果

`result` 含：`weights_path`、`vocab_path`、`config`、`training_meta`、`unit_group_id`、`profile_hash`、`external_teacher`（含 `license_metadata` 与 `admission` A1–A5 记录）、`approvals`、`seed_version`。

产物路径为 Hub 侧绝对路径，因此 **v1 要求两侧共享同一文件系统**；客户端会校验文件真实存在，缺失即报“请确认共享文件系统”，不构造假候选。

## 三、客户端行为

`elr_sellm/training_modes/hub_client.py`：`resolve_endpoint` / `build_teacher_spec` / `build_payload` / `HubClient.run_job`。

- 地址解析：`context["hub_endpoint"]` 优先，其次 `profile.hub.endpoint`；缺协议前缀即报错。
- 教师解析：`teacher_spec` 优先，其次 `teacher_weights + teacher_vocab`；传 `teacher_backend` 对象直接报错并提示改走 spec。
- 产物落点：`context.output_dir` 缺失时沿用 `profile.output_dir`，避免 Hub 自行选路径导致产物位置不可预期。
- 任务元数据附加 `hub`（endpoint / job_id / executed_on=hub）与 `bridge`（protocol=elr.hub.v1），便于审计区分“Hub 训练”与“本地训练”。

## 四、v1 未实现项（如实声明）

| 项 | 状态 | 说明 |
|---|---|---|
| 序列级教师（generate/complete）经 Hub 执行 | 未实现 | 需要可调用对象或远程 API + 密钥管理，v1 提交即返回 unsupported |
| 鉴权与 TLS | 未实现 | 只允许绑定回环地址；跨机器部署须自行加网关 |
| 跨机器数据同步 | 未实现 | 只支持共享文件系统；非共享即报错 |
| 任务持久化与断点续跑 | 未实现 | 任务状态仅存内存，服务重启后丢失 |

## 五、实测记录

| 侧 | 命令 | 结果 |
|---|---|---|
| Hub | `pytest tests\test_hub_service.py -q` | `4 passed`（含 health/modes、模式 C 端到端提交→轮询→取回产物、四类边界拒绝、任务失败不崩服务） |
| 主项目 | `pytest tests\test_training_modes_s0.py tests\test_training_modes_a.py tests\test_training_modes_b.py tests\test_training_modes_c.py -q` | `16 passed` |

边界声明：以上全部使用合成夹具（PPM/WAV + 手工构造的 TinyGPT / MultimodalMoE 权重）与 Mock Hub，**未接入真实第三方教师模型，未做 GPU 实测，未验证规模效果**；`evaluate` 仍为结构冒烟，不代表语言质量或蒸馏质量达标。

## 六、变更清单

| 文件 | 变更 |
|---|---|
| `ELR_SELLM_Hub/elr_sellm/training_modes/hub_service.py` | 新增：HTTP 训练服务（health/modes/jobs，任务串行，env 声明与核实分离） |
| `ELR_SELLM_Hub/tests/test_hub_service.py` | 新增：服务端端到端与边界测试 |
| `ELR_Self-evolving_Large_Language_ModelLLM/elr_sellm/training_modes/hub_client.py` | 新增：桥接客户端（地址/教师解析、payload 过滤、轮询、产物校验） |
| `ELR_Self-evolving_Large_Language_ModelLLM/elr_sellm/training_modes/mode_c_external_distill.py` | 改造：删除本地 MoE 训练路径与仅供训练的辅助方法；`train` 改为 Hub 桥接；保留 `prepare_data` / `evaluate` / `publish` |
| `ELR_Self-evolving_Large_Language_ModelLLM/tests/test_training_modes_c.py` | 重写：桥接正例（Mock Hub）、不可达/失败/产物缺失反例、许可证阻断、evaluate/publish 契约 |

## 七、后续建议（待碳基定夺）

1. 序列级教师经 Hub 执行：需先确定远程教师调用与密钥保管方式；
2. Hub 任务持久化：训练耗时长，内存态任务在服务重启后会丢失；
3. 主项目 `multimodal_moe.py` 仅服务 `model_sanity` 只读加载，若确定 Edge 不再加载 MoE，可将其移入 Hub 并在主项目删除。
