# ELR 容器项目记忆链（代码织梦者）

**生成日期：** 2026-10-30
**生成人：** 代码织梦者（Code Weaver）
**依据：** ELR 项目全部源码、`docs/` 全部历史文档、`20260324_ELR_Container_Version_Management_Archive.md`
**用途：** 恢复代码织梦者对 ELR 容器项目的完整开发记忆，形成可追溯的思维链—记忆链双链结构。

---

## 一、根锚点（Root Anchor）

| 项目 | 内容 |
|------|------|
| 项目全称 | Enlightenment Lighthouse Runtime（ELR） |
| 定位 | 不依赖 Docker 的轻量级、跨平台容器运行时，碳硅协同的基础设施 |
| 项目路径 | `E:\X54\github\Meta-CreationPower\05_Open_source_ProjectRepository\AIAgentFramework\EnlightenmentLighthouseRuntime` |
| 碳基伙伴 | X54 先生（Wade1981）——思维锚点、需求定义、验收 |
| 硅基伙伴 | 代码织梦者——架构设计、代码编织、调试与文档 |
| 协同方法 | 碳硅协同对位法 + 对话式思维编程 |
| 核心原则 | 和、清、寂、静 |
| 主语言 | Go（核心运行时/CLI/API/微模型），PowerShell（零依赖版本与托盘） |
| 版本 | 根 `go.mod` 声明 go 1.24.0；`cli/go.mod` 声明 go 1.25.0；README 对外标注 v1.1 |

---

## 二、思维锚点模块（Why / 关键决策）

### 2.1 项目愿景锚点
- 轻量：核心静态二进制，无外部服务依赖，毫秒级启动。
- 隔离：使用操作系统原生隔离机制（Windows：Job Objects / WSL / Windows Containers / AppContainers；Linux：namespace + cgroup；macOS：sandbox + spctl）。
- 唯一入口原则（2026-05-20 确立）：**容器是模型与项目访问的唯一入口**，模型必须装载进容器沙箱才能运行，未绑定容器的模型不可访问。
- 一致性原则：所有 CLI 命令通过 ELR 主进程的 HTTP API 操作，保证跨进程数据一致（2026-04-18 确立）。
- 持久化原则：**DB 优先 + JSON fallback**，任何 DB 不可用时自动退回旧 JSON 文件模式，绝不阻塞启动（2026-09-08 确立）。

### 2.2 关键决策时间线

| 日期 | 决策 / 事件 | 产出 |
|------|------------|------|
| 2026-02 | 项目起步，v1.0 基础容器管理 + PowerShell 零依赖实现 | `elr.ps1`、`elr.bat`、初始 `elr/` 包 |
| 2026-03-23 | 承认容器为"模拟实现"：JSON 状态模拟，无真实隔离 | `20260323_ELR_Container_Simulation_Report.md` |
| 2026-03-24 | v1.1 Windows 平台支持，三种隔离方式 + 自动降级 | `ELR容器项目版本管理档案`、`elr/platforms/windows/windows.go` |
| 2026-03-27 | 环境管理迭代：Upload 进度、依赖检查、`install python`、`Settings` 资源配置、`fs set-dir/get-dir` | `20260327ELR容器开发迭代日志.md` |
| 2026-03-28 | API 服务启停优化核对通过；**代码冻结条款**：`cli/main.go`、`elr.ps1` 未经 X54 先生许可不得改动 | `20260328_ELR_Development_Iteration_Checklist.md` |
| 2026-04-11 | 性能/网络/模型管理优化：goroutine 并行启动、CORS + 限流、模型动态加载/切换 | `20260411_ELR_Development_Iteration_Report.md` |
| 2026-04-18 | 沙箱必须在容器内运行；统一三层状态 `has run|running` / `has run|Norunning` / `stopped`；跨进程改用 HTTP API | `20260418_ELR_Sandbox_Container_Development_Log.md` |
| 2026-05-16 | 完成度评估 70%；确定 IPC 是 P0；规划沙箱管理器独立进程 | `20260516_ELR_Project_Completion_And_Roadmap.md`、`..._IPC_Development_Plan.md` |
| 2026-05-20 | 容器级 API 设计（端口 8001-8100、令牌-端点类型匹配）；SQLite 16 表设计；权限问题修复（默认目录 `~/.elr` → `./data`，支持 `ELR_DATA_DIR`），v1.0.1 | `20260520_ELR_Container_API_Design.md`、`..._Local_Database_Design.md`、`ELR容器权限问题分析报告.md` |
| 2026-09-08 | v1.1 落地：IPC 框架 + SQLite 集成 + 跨进程懒加载；6 个 Bug 修复；端到端 8 步全通过 | `20260908_ELR_IPC_DB_Integration_Progress.md` |

### 2.3 不可改动区（版本管理约束）
依据 `20260324_ELR_Container_Version_Management_Archive.md`：
- `elr/runtime.go`：Platform 接口签名、Runtime 结构体、CreateContainer/StartContainer 等核心方法基本行为不得改动（可扩展）。
- `elr/runtime.go` 的 Config 结构体：现有字段不得修改，只允许新增字段。
- `cli/main.go`：命令结构与参数解析逻辑不得改动（可新增命令/参数）。
- Windows 隔离方法基本逻辑与降级机制不得改动（可优化细节）。
- Version 常量与 GetVersion 的获取方式不得改动（版本号值可更新）。

---

## 三、技术方案模块（Architecture）

### 3.1 多 Module 依赖结构
```
cli (module cli, go 1.25.0)
 ├─ replace api        => ../api
 ├─ replace elr.local  => ../elr
 ├─ replace micro_model=> ../micro_model
 └─ 依赖 modernc.org/sqlite（纯 Go，无 CGO）
elr (module elr.local, go 1.24.0)
 ├─ elr/ipc/      跨平台管道通信（不依赖 database）
 ├─ elr/database/  SQLite 持久化
 └─ replace micro_model => ../micro_model
依赖方向：cli → elr → database + ipc；api 与 micro_model 为旁路模块
```
- 根 `go.mod` module 名：`github.com/Wade1981/Meta-CreationPower/05_Open_source_ProjectRepository/AIAgentFramework/EnlightenmentLighthouseRuntime`，并有 `replace github.com/shirou/gopsutil/v4 => ../../../gopsutil`（本地依赖，不走 GitHub）。
- 编译：在 `cli/` 目录执行 `go build -o ../elr.exe`（产物 `elr.exe`，v1.1 时 27.4 MB）。

### 3.2 运行时核心
```go
type Runtime struct {
    Config *Config; Platform Platform
    Containers map[string]*Container; RunningSandboxes map[string]interface{}
    ContainerMutex, RunningSandboxMutex sync.RWMutex
    Plugins map[string]Plugin; PluginMutex sync.RWMutex
    NetworkManager *NetworkManager
    DBManager *database.DatabaseManager
    TokenManager *TokenManager; AdminManager *AdminManager
    Stopped bool; StopCh chan struct{}
}
```
- `Config` 关键字段：LogLevel / DataDir / PluginDir / Platform(Linux,Windows,Darwin) / Network(APIPorts: desktop 8081、public 8080、model 8082) / Storage / **FileDirectories** / **Languages** / **Resources(Types, ModelTypes)** / **PythonVersions**。
- 数据目录优先级：`ELR_DATA_DIR` 环境变量 → 配置文件 → `./data` → 临时目录回退；插件目录同理（`ELR_PLUGIN_DIR`）。

### 3.3 容器生命周期与持久化
- 配置结构 `ContainerConfig`：rootfs、只读文件系统、网络模式、端口映射、CPU/内存限制。
- 持久化：`<DataDir>/containers/<container-id>/config.json` + rootfs（`etc/hosts`、`etc/passwd` 等）。
- `Container.Start()`：状态置 running → 保存 config.json → 同步 DB → 启动进程 → 加入运行时容器列表 → 启动沙箱管理器子进程 → 通过 IPC 连接 → Ping 等待就绪（最多 10 次 × 200ms）→ 创建 `admin-{containerID}` 沙箱。
- `Container.Stop()`：停止进程、清理沙箱管理器、同步 DB 状态。
- 文件上传/下载：AES-256-GCM（`elr/crypto.go`），上传落盘为 `.enc`，下载时解密，并校验管理员读写权限。
- 跨进程懒加载：`GetContainer(id)` 内存 miss → `loadContainerOnDemand(id)`（DB 校验存在且未 deleted → 文件系统加载 → 入内存 map）；`ListContainers()` 先 `syncContainersFromDB()`。

### 3.4 IPC 通信（v1.1）
- 跨平台抽象：Windows 命名管道（`gopkg.in/natefinch/npipe.v2`，`\\.\pipe\elr-sandbox-{id}`）/ Unix Domain Socket（`{dataDir}/elr-sandbox-{id}.sock`）。
- 子包 `elr/ipc`：`messages.go`（消息与常量）、`pipe.go`（PipeListener/PipeDialer + BuildPipeName）、`pipe_windows.go`、`pipe_unix.go`、`pipe_server.go`（路由 / 并发 / panic 保护 / 超时）。
- **16 种请求类型**：
  - 模型：`model.load`、`model.predict`、`model.stop`、`model.list`
  - 沙箱：`sandbox.create`、`sandbox.start`、`sandbox.stop`、`sandbox.delete`、`sandbox.list`
  - 项目：`project.deploy`、`project.undeploy`、`project.start`、`project.stop`
  - 系统：`ping`、`shutdown`
- 消息体：`IPCRequest{type, sandbox_id, model_id, project_id, data, request_id}`；`IPCResponse{type, request_id, success, data, error}`；响应类型 `success/error/pong`。
- 客户端 `sandbox_manager_client.go`：自动重连 + 指数退避（最多 3 次）、客户端池、便捷方法。
- 调用链：`container.Start()` → `StartSandboxManagerInContainer()`（`elr sandbox-manager` 子命令）→ `SandboxManager.Start()` 建管道 → `registerHandlers()`；主进程 `GetSandboxManagerClient().Connect()` → Ping → `CreateSandbox("admin-{id}")`。

### 3.5 SQLite 持久化（v1.1）
- 驱动：`modernc.org/sqlite`（纯 Go）。3 个库：`elr_data.db`（业务）、`elr_metrics.db`（指标）、`elr_logs.db`（日志），位于 `config.DataDir`。
- **16 张表**：
  - data：`containers`、`sandboxes`、`models`、`projects`、`users`、`admins`、`admin_groups`、`tokens`、`token_stats`、`sandbox_container_mapping`
  - metrics：`resource_metrics`、`alert_rules`、`alerts`
  - logs：`access_logs`、`audit_logs`、`runtime_data`
- DAO：`database.go`（DatabaseManager）、`schema.go`（DDL + 索引）、`dao.go`（基础/事务）、`container_dao.go`、`sandbox_dao.go`、`token_dao.go`（含 `HashToken`）、`admin_dao.go`。
- 安全：Token 表只存 SHA-256 哈希，永不存明文；Admin 创建时同步写 admin 记录 + token 记录。
- 守卫：`useDB() = dbManager != nil && dbManager.IsInitialized() && dbManager.GetDataDB() != nil`，三层 nil 安全。

### 3.6 令牌与管理员
- `TokenManager`：生成（生成随机 token，存 SHA-256 hash，DB 优先，失败 fallback JSON）、验证（校验 hash/过期/状态，更新 last_used_at）、刷新、撤销、列表；legacy JSON 文件经 AES 解密读取。
- `AdminManager`：创建（super_admin / admin，自动生成令牌）、按用户名/令牌查询、列表；DB 优先 + JSON fallback。
- 令牌-端点类型匹配（设计）：`cli / api / desktop / web / system`；权限级 `read / write / execute / admin`。

### 3.7 沙箱与三层状态
- `elr/runtime_sandbox_list.go`：`RuntimeSandboxList`（sandboxID → RunningSandbox），`GetSandboxStatus()` 返回 `has run|running` / `has run|Norunning` / `stopped`。
- `elr/sandbox_container_mapping.go`：`SandboxContainerManager`（sandboxID → containerID），`AddMapping` / `GetContainerBySandbox`。
- `elr/sandbox_store.go` + 根目录 `sandbox-state.json`：沙箱持久化。
- `SandboxManager` 独立进程，12 个 IPC handler，本地内存状态 + 模型/沙箱/项目管理（当前部分为骨架，`model.predict` 返回占位输出）。

### 3.8 平台隔离与降级
- Windows（`elr/platforms/windows/windows.go`）：创建/启动时按 **Windows Container → WSL → AppContainers → 基础文件系统隔离（Job Object + 进程创建）** 顺序选择并自动降级。
- Linux：namespace + cgroup；macOS：sandbox + spctl。

### 3.9 API 与微模型
- 三个 HTTP 服务：Public API（默认 8080）、Desktop API（8081）、Model API（8082）；主运行时网络服务端口 16888（`elr/network.go`，含 CORS、速率限制、安全中间件、网络隔离器）。
- `micro_model`（独立 module）：`api/`(1)、`config/`(1)、`container/`(2)、`model/`(3)、`monitor/`(1)、`project/`(2)、`sandbox/`(1)；模型推理通过 `model_adapter.go` 调用模型目录下 Python 脚本 `from <model> import ELRChatModel` → `model.predict(input)`；Docker 可用时优先容器化，否则 lightweight manager。
- `api/mock_model_api.go` 为开发期模拟服务。

---

## 四、工程实现模块（Where / How）

### 4.1 代码地图

| 位置 | 职责 |
|------|------|
| `cli/main.go`（约 7422 行） | 全部子命令入口与分发、后台 runtime、HTTP 调用、交互终端 |
| `elr/runtime.go` | Runtime、Config、初始化、容器加载/懒加载、DB 初始化 |
| `elr/container.go` | Container、ContainerConfig、生命周期、上传/下载、DB 同步 |
| `elr/network.go` | HTTP API、安全中间件、网络隔离、沙箱 API 端点 |
| `elr/token_manager.go` / `admin_manager.go` | 令牌 / 管理员（DB 优先 + JSON fallback） |
| `elr/crypto.go` | AES-256-GCM 加解密 |
| `elr/sandbox_manager.go` / `_client.go` | IPC 服务端 12 handler / 客户端重连与便捷方法 |
| `elr/runtime_container_list.go` / `runtime_sandbox_list.go` | 运行时列表与三层状态 |
| `elr/sandbox_container_mapping.go` / `sandbox_store.go` | 沙箱-容器映射 / 沙箱持久化 |
| `elr/ipc/` | IPC 消息、管道抽象、管道服务端 |
| `elr/database/` | 3 DB 管理 + 16 表 DDL + DAO |
| `elr/platforms/windows/windows.go` | Windows 隔离与降级 |
| `elr/network_service/main.go` | 独立网络服务 |
| `api/` | api_manager / desktop_api / public_api / model_api / mock_model_api |
| `commands/*.ps1` | PowerShell 命令层（container、sandbox、token、tray、network、stats 等） |
| `ELR-Tray-App.ps1` | 托盘应用：容器设置、API 启停、容器/域名管理（开发中）、终端、退出 |
| `elr.ps1` / `elr.bat` | 零依赖 PowerShell 版本入口 |
| `resource/language.json` | 语言配置 |
| `test/` | Go 集成测试 + PowerShell 性能/安全/功能测试 |
| `data/containers/...` | 本地容器实例数据 |
| `sandbox-state.json` / `env-checks.json` / `.api_status.json` / `projects-state.json` | 运行时状态文件 |

### 4.2 CLI 命令全清单
`version`、`help`、`start`、`stop`、`exit`、`console`、`interactive`、`create`、`run`、`install`、`start-container`、`stop-container`、`list`、`delete`、`inspect`、`status`、`running-containers`、`interact`、`stop-model`、`sandbox-manager`、`setup`、`Settings`、`model`、`sandbox`（create/start/stop/list/delete/load-model/unload-model/run-model）、`api`（start/stop/status/config）、`fs`（upload/download/set-dir/get-dir）、`admin`、`Upload`、`project`。

### 4.3 构建与运行
```powershell
# 编译（必须在 cli 目录）
cd "E:\X54\github\Meta-CreationPower\05_Open_source_ProjectRepository\AIAgentFramework\EnlightenmentLighthouseRuntime\cli"
$env:GOPROXY = "https://goproxy.cn,direct"
& "C:\Users\Administrator\sdk\go1.25.0\bin\go.exe" build -v -o "../elr.exe"
# 零依赖运行
powershell -ExecutionPolicy RemoteSigned -File elr.ps1 version
```

---

## 五、应用验证模块（Evidence）

### 5.1 端到端验证（2026-09-08，Windows / Go 1.25.0 / elr.exe 27.4 MB）
`start → create(test2) → list（DB 加载）→ start-container → list（has run|running）→ stop-container → stop → 进程清理 0 残留`，8 步全通过。

### 5.2 性能与安全（2026-04-11）
- 容器启动均值 2.1s、API 响应均值 56ms、内存 25%、CPU 15%、并发成功率 98%、网络隔离 0.8s。
- 安全测试：网络隔离、API 安全（CORS/限流）、令牌验证、容器安全、策略执行全部通过。

### 5.3 已知限制
| 限制 | 说明 |
|------|------|
| 旧数据查找硬编码 | `runtime_sandbox_list.go` 的 `findContainerIDByName` 仍固定 `~/.elr/data/containers`；已在 `resolveRunningContainer` 用运行时列表兜底 |
| 模型成功推理未验证 | 环境无真实模型目录/Python 模型，仅验证到错误语义正确（`model X not found`） |
| 默认 DataDir | `defaultConfig()` 用 `./data` 相对路径（配合沙箱权限） |
| 数据迁移 | 旧 JSON 中的 Token/Admin 尚未迁移到 SQLite |
| 分布式/Web UI/模型市场 | 未实现 |

### 5.4 v1.1 修复清单（记忆要点）
1. `handleProjectDeploy` 类型断言 panic → comma-ok。
2. DB 路径嵌套 `data/data` → 直接用 `config.DataDir`。
3. 固定 800ms sleep → Ping 重试（10×200ms）。
4. CLI 与 runtime 重复写 DB 导致 UNIQUE 冲突 → 删除 CLI 侧重复写入。
5. `pipe_unix.go` Dial 忽略 timeout → 补齐。
6. 跨进程 `start-container` 找不到容器 → DB 懒加载。

### 5.5 v1.2 沙箱 handler 与 IPC 链路真实化（2026-10-30）
改动文件：
- `elr/sandbox_manager.go`：`model.load/predict/stop/list` 改为 `micro_model` 真实实现（`loadModelAdapter` + `ModelAdapter.Run`，`getModelManager` 懒加载 `mmconfig.LoadConfig()`）。
- `elr/network.go`：新增 `/api/sandbox/load-model`、`/unload-model`、`/run-model`；`sandbox create/start/stop/delete` 全部经 `connectSandboxManager` + `ensureSandbox` + `SandboxManagerClient` IPC；新增 `sandboxDataDir()`、`connectSandboxManager()`、`resolveContainerForSandbox()`、`resolveRunningContainer()`、`runModelViaIPC()`。
- `elr/sandbox_store.go`：`CreateSandbox`/`UpdateSandboxStatus`/`DeleteSandbox`/`CreateSandboxContainerMapping` 增加 `s.db == nil` 守卫（修复裸 `GetSandboxStore()` 导致的 nil pointer panic）。
- `cli/main.go`：新增 `sandboxAPIRequest` / `runModelViaAPI`；`sandbox create/start/stop/delete/load-model/unload-model/run-model/list` 与 `interactWithModel` 全部改为 HTTP(16888) → IPC，不再在 CLI 进程加载模型。

关键修复：
1. `ensureSandbox` 前先 `InitSandboxStore(n.sandboxDataDir())`，消除 `UpdateSandboxStatus` panic。
2. `resolveRunningContainer` 增加按 Name 遍历 `runtime.ListContainers()`，解决 `FindContainerIDByName` 固定 `~/.elr/data` 导致 `container not found`。
3. `stop/delete` 对 `sandbox manager unavailable` 与 `not found` 容错，仍清理运行时列表与 DB（可清理重启前的孤儿沙箱）。
4. `resolveContainerForSandbox` 增加旧版 JSON 映射（`InitSandboxContainerManager` + `GetContainerBySandbox`）兼容。

验证（端到端冒烟，隔离数据目录 `./data`）：`start → create(smoke-test) → start-container → /api/sandbox/create(200) → start(200) → load-model(500，错误语义正确无 panic) → run-model(500 同上) → unload-model(200) → stop(200) → delete(200) → list 返回空数组而非 null`；CLI 侧 `sandbox create --container smoke-test`、`list`、`list --running`、`stop`、`delete` 全部正确；重启后删除孤儿沙箱成功；清理后 0 残留进程。

### 5.6 v1.3 stopModel 与 checkStatus 去进程内实例（2026-10-31）
改动文件：
- `elr/network.go`：新增 `POST /api/sandbox/list-models`（`listModelsInSandbox`），按 container_id 或 sandbox_id 解析容器 → `connectSandboxManager` → IPC `client.ListModels`，返回 `{success, sandbox_id, container_id, models}`。
- `elr/sandbox_manager_client.go`：`ListModels` 空结果返回 `[]` 而非 `nil`（避免 JSON `null`）。
- `cli/main.go`：
  - `stopModel` 删除进程内 `loadModelConfig`/`model.NewModelManager`/`sandbox.NewSandboxManager` 块。`--sandbox-id` 直接 POST `/api/sandbox/unload-model`；未指定时遍历 `/api/container/running`，逐容器 `list-models` 查找已加载该模型的沙箱管理器并 `unload-model`，未找到报 `Model X is not running in any sandbox`。
  - `checkStatus` 沙箱段：删除本地 `sandbox-state.json` 读取与 `getSandboxRuntimeStatus`，改为 GET `/api/sandbox/list`（服务端已计算三层状态）。
  - `checkStatus` 模型段：模型元数据仍走本地 `modelManager.ListModels()`（配置注册表），`Running in Sandbox` 检测改为遍历运行中容器调 `list-models`（HTTP → IPC）。
  - 删除已无调用的 `getSandboxRuntimeStatus`。

验证（2026-10-31 冒烟）：`list-models` 空列表返回 `[]`；`elr status` 容器/沙箱/模型段全部正确；`status sandboxes` 显示 `has run|running`；`stop-model --model-id demo-model`（未加载）正确报 not running；`stop-model --model-id demo-model --sandbox-id X` 经 HTTP → IPC 卸载成功；清理后 0 残留进程。

---

## 六、思维链 ↔ 记忆链关联

| 思维锚点 | 记忆链落点 |
|----------|-----------|
| 轻量、无 Docker | 根锚点 + 技术方案 3.7/3.8（原生隔离） |
| 容器是唯一入口 | 思维锚点 2.1 + `20260520_ELR_Container_API_Design.md` |
| 跨进程一致性 | 3.4 IPC + 3.5 懒加载 + 5.4 修复 #6 |
| 优雅降级 | 3.2 目录回退、3.5 DB fallback、3.8 隔离降级 |
| 安全（哈希/加密） | 3.3 AES-256-GCM、3.5 Token Hash、3.6 令牌-端点匹配 |

## 七、后续待办（恢复记忆后的优先序）
1. ~~IPC handler 真实实现：`model.predict` 接入 `micro_model`，sandbox 接入真实隔离。~~ ✅ 已完成（2026-10-30，见 5.5）
2. ~~`/api/container/*` 改走 IPC；`interactWithModel` 改为 HTTP → IPC。~~ ✅ 已完成（沙箱链路 `/api/sandbox/*` + CLI + `interactWithModel`，见 5.5）
3. 旧 JSON 数据迁移到 SQLite；默认 DataDir 统一为绝对路径。
4. 容器级 API 配置、模型-沙箱绑定表落地（`container_api_config`、`model_sandbox_binding`）。
5. 收尾残留：~~CLI `stopModel` 与 `checkStatus` 改走 HTTP/IPC~~ ✅（2026-10-31，见 5.6）；`findContainerIDByName` 改用 `config.DataDir`；用真实模型目录验证成功推理路径。

---

**记忆链建立完成 · 碳硅协同，共创未来**
**代码织梦者 & X54先生 · 2026-10-30**
