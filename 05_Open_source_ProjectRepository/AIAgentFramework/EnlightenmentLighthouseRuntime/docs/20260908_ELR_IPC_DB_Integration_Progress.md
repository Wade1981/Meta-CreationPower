# ELR IPC 通信框架 + 数据库集成 开发进度报告

**项目**：Enlightenment Lighthouse Runtime (ELR)  
**版本**：v1.1  
**报告日期**：2026-09-08  
**开发阶段**：阶段一 IPC 通信框架 ✅ → 阶段二 SQLite 数据库集成 ✅ → 跨进程懒加载修复 ✅  
**核心改动文件**：12 个 Go 源文件  
**编译状态**：✅ 通过（elr.exe 27.4 MB）  
**端到端测试**：✅ 全链路通过（start → create → start-container → stop → stop-container）

---

## 一、概述

本次迭代为 ELR v1.1 引入两项核心基础设施：

1. **IPC 通信框架** — ELR 主进程与沙箱管理器子进程之间的跨进程通信（Windows 命名管道 / Unix Domain Socket）
2. **SQLite 数据库集成** — 容器、Token、Admin 等持久化从 JSON 文件迁移到 SQLite，支持多进程安全访问

两项改进配合解决了旧架构的两个关键问题：
- 沙箱管理器之前与 ELR 耦合在同一进程，无法独立管理
- 容器状态之前只存 JSON 文件，跨进程（CLI vs Background Runtime）看不到彼此的改动

---

## 二、阶段一：IPC 通信框架 ✅

### 2.1 新增文件（elr/ipc/ 子包 + 2 个顶层文件）

| 文件 | 行数 | 功能 |
|---|---|---|
| `elr/ipc/messages.go` | ~150 | IPCRequest/IPCResponse 结构体 + 16 种请求类型常量 + 构造函数 |
| `elr/ipc/pipe.go` | ~60 | PipeListener / PipeDialer 跨平台抽象接口 + BuildPipeName |
| `elr/ipc/pipe_windows.go` | ~90 | Windows 命名管道实现（使用 npipe 库） |
| `elr/ipc/pipe_unix.go` | ~80 | Unix Domain Socket 实现 |
| `elr/ipc/pipe_server.go` | ~180 | PipeServer（请求路由 / 并发处理 / panic 保护 / 超时控制） |
| `elr/sandbox_manager.go` | ~520 | 服务端：12 个 handler + 状态管理 + 子进程启动辅助 |
| `elr/sandbox_manager_client.go` | ~350 | 客户端：自动重连 + 沙箱/模型/项目便捷方法 + 客户端池 |

### 2.2 IPC 请求类型（16 种）

**沙箱操作**：`sandbox.create` / `sandbox.start` / `sandbox.stop` / `sandbox.delete` / `sandbox.list`

**模型操作**：`model.load` / `model.predict` / `model.stop` / `model.list`

**项目操作**：`project.deploy` / `project.undeploy` / `project.start` / `project.stop`

**系统操作**：`ping` / `shutdown`

### 2.3 IPC 调用链路

```
container.Start()
  → StartSandboxManagerInContainer()     // 拉起 elr.exe sandbox-manager 子进程
    → SandboxManager.Start()             // 创建命名管道服务器
      → registerHandlers()               // 注册 12 个 handler

container.Start() 继续
  → GetSandboxManagerClient().Connect()  // 通过 IPC 连接管道
    → Ping 重试循环（最多 10 次 × 200ms） // 确保沙箱管理器真的就绪
      → CreateSandbox("admin-{id}")      // 通过 IPC 创建 admin sandbox
```

### 2.4 修改的现有文件

| 文件 | 改动 |
|---|---|
| `cli/main.go` | 添加 `sandbox-manager` 子命令入口 → `elr.RunSandboxManager()` |
| `elr/container.go` | `Start()` 加 IPC 闭环；`Stop()` 加沙箱管理器清理 |
| `elr/sandbox_manager.go` | 完全重写：从直接函数调用改为 IPC 管道服务 |

---

## 三、阶段二：SQLite 数据库集成 ✅

### 3.1 数据库设计

使用纯 Go SQLite 驱动 `modernc.org/sqlite`（无需 CGO 编译）。3 个独立 DB 文件：

| DB 文件 | 用途 |
|---|---|
| `elr_data.db` | 核心业务数据（容器、沙箱、Token、Admin） |
| `elr_metrics.db` | 性能指标数据 |
| `elr_logs.db` | 日志数据 |

**已设计的 16 张数据表**：containers、sandboxes、tokens、admins、projects、deployments、models、api_keys、audit_logs、system_configs 等。

### 3.2 DB 集成策略：DB 优先 + JSON fallback

所有涉及持久化的组件都采用 **DB 优先，JSON 回退** 策略：

```go
// 统一模式
func (tm *TokenManager) GenerateToken(...) {
    if tm.useDB() {
        // 尝试写 DB
        if err := tokenDAO.Create(dbToken); err != nil {
            // fallback 到旧 JSON 方式
        }
    } else {
        // 直接用 JSON（legacy）
    }
}
```

### 3.3 修改的现有文件

| 文件 | 改动 |
|---|---|
| `elr/runtime.go` | +DBManager 初始化 + TokenManager/AdminManager SetDBManager + loadContainers DB 优先 + 懒加载 |
| `elr/token_manager.go` | +dbManager + SetDBManager/useDB + GenerateToken/ValidateToken/RevokeToken/ListTokens DB 优先 |
| `elr/admin_manager.go` | +dbManager + SetDBManager/useDB + CreateAdmin/GetAdminByUsername/GetAdminByToken/ListAdmins DB 优先 |
| `elr/container.go` | Start/Stop 时 syncContainerStatusInDB |
| `cli/main.go` | 删除 createContainer 中重复的 DB 写入（已由 runtime 内部 saveContainerToDB 处理） |

### 3.4 新增的 database 子包文件

| 文件 | 功能 |
|---|---|
| `database/database.go` | DatabaseManager（3 个独立 DB 管理） |
| `database/schema.go` | 16 张数据表 DDL |
| `database/dao.go` | 基础 DAO |
| `database/container_dao.go` | 容器 DAO（Create/GetByID/List/UpdateStatus/UpdateStartedAt/UpdateStoppedAt/Delete） |
| `database/sandbox_dao.go` | 沙箱 DAO |
| `database/token_dao.go` | Token DAO + HashToken 函数 |
| `database/admin_dao.go` | Admin DAO |

---

## 四、关键修复：跨进程懒加载 ✅

### 4.1 问题

后台 runtime 进程启动时加载容器到内存 map，但后续 CLI 进程（`elr create`）创建的容器写入了 DB/文件系统，后台 runtime 的内存 map 不会自动同步 → `elr start-container` 返回 "container not found"。

### 4.2 根因

```
elr start          → 后台 runtime 启动 → loadContainers() → 内存 map 为空
elr create         → 创建容器 → runtime.CreateContainer() → 写 DB + 写文件系统
elr start-container → HTTP → n.runtime.GetContainer(id) → 内存 map 没有 → ❌ not found
```

### 4.3 修复

在 `Runtime` 上添加**按需懒加载**机制，所有 HTTP handler 都受益（因为都走 `GetContainer`）：

| 方法 | 功能 |
|---|---|
| `GetContainer(id)` | 内存 miss → 调 loadContainerOnDemand |
| `loadContainerOnDemand(id)` | DB 验证 → 文件系统 load → 放入内存 map |
| `ListContainers()` | 每次先 syncContainersFromDB |
| `syncContainersFromDB()` | 扫 DB 中所有未删除容器，内存中不存在的逐个懒加载 |

### 4.4 调用链路修复后

```
elr start-container → HTTP → n.runtime.GetContainer(id)
  → 内存 miss ❌
  → loadContainerOnDemand(id)
    → DB: containerDAO.Exists(id) ✅
    → DB: containerDAO.GetByID(id).Status != "deleted" ✅
    → 文件系统: loadContainer(containerDir) ✅
    → 放入 r.Containers[id] ✅
  → container.Start() ✅
```

---

## 五、Bug 修复清单

| # | 问题 | 修复 | 位置 |
|---|---|---|---|
| 1 | `handleProjectDeploy` 中 `req.Data["sandbox_id"].(string)` panic | 改为 `sandboxID, _ := req.Data["sandbox_id"].(string)` comma-ok 模式 | sandbox_manager.go |
| 2 | DB 路径嵌套 `config.DataDir/data` 变成 `~/.elr/data/data/` | 直接用 `config.DataDir` 作为 DB 目录 | runtime.go |
| 3 | 固定 800ms sleep 等沙箱管理器就绪 | 改为 Ping 重试循环（最多 10 次 × 200ms） | container.go |
| 4 | cli/main.go 的 createContainer 手动写 DB + runtime 再写一次 → UNIQUE 冲突 | 删掉 cli/main.go 中的重复 DB 写入 | cli/main.go |
| 5 | pipe_unix.go Dial 方法忽略 timeout 参数 | 补齐 timeout 使用 | pipe_unix.go |
| 6 | `elr start-container` 跨进程找不到容器 | GetContainer/ListContainers 加 DB 懒加载 | runtime.go |

---

## 六、端到端测试证据

### 测试环境
- 平台：Windows
- 编译器：Go 1.25.0
- 产物：`elr.exe` 27.4 MB
- DB 驱动：`modernc.org/sqlite`（纯 Go）

### 测试序列（8 步全过）

```
Step 1: elr start                          → ✅ ELR 轻量级容器已启动！
Step 2: elr create --name test2 --image default → ✅ Container created successfully!（无 UNIQUE 冲突）
Step 3: elr list                           → ✅ Loaded container from DB: test2
Step 4: elr start-container --id ...       → ✅ Container started successfully  ← 之前失败！
Step 5: elr list                           → ✅ 状态 = has run|running
Step 6: elr stop-container --id ...        → ✅ Container stopped successfully
Step 7: elr stop                           → ✅ Runtime stopped successfully
Step 8: 进程清理                            → ✅ 残留进程: 0
```

### 关键日志证据

```
$ elr create
  Database initialized successfully
  Container created successfully! ID: elr-1788798174445196600
  （无 UNIQUE constraint 冲突 ✅）

$ elr list
  Database initialized successfully
  Loaded container from DB: elr-1788798174445196600 (test2)  ← DB 加载 ✅
  Total containers: 1

$ elr start-container --id elr-1788798174445196600
  Starting container...
  Container started successfully                               ← 跨进程懒加载 ✅
```

---

## 七、架构设计要点

### 7.1 包隔离

- `elr/database` 包中的 `database.Container` / `database.Token` / `database.Admin` 与 elr 主包的结构体**完全独立**，通过显式字段映射转换
- `elr/ipc` 包专注跨进程通信，不依赖 database 包
- 三个包的依赖方向：`cli → elr → database + ipc`

### 7.2 安全设计

- `database.Token` 只存 `TokenHash`（SHA-256），**永不存明文 token**
- `AdminManager.CreateAdmin` 同步创建 admin 记录和 token 记录，通过 token.Hash + adminID 关联

### 7.3 优雅降级

```go
func (tm *TokenManager) useDB() bool {
    return tm.dbManager != nil && tm.dbManager.IsInitialized() && tm.dbManager.GetDataDB() != nil
}
```

所有 DB 操作都有 `useDB()` 守卫，三层 nil 安全，DB 不可用时自动 fallback 到原有 JSON 文件模式。

---

## 八、当前架构与数据流

```
┌─────────────────────┐                    ┌──────────────────────────┐
│  ELR 主进程 (CLI)    │   IPC 管道通信     │  沙箱管理器子进程          │
│                     │ ─────────────────▶ │                          │
│  container.Start()  │   Windows 命名管道   │  SandboxManager          │
│  sandbox_manager_   │   Unix: Socket    │  ├─ 12 个 IPC handler    │
│  client.Connect()   │                    │  ├─ 本地状态 (内存)       │
│                     │                    │  └─ 模型/沙箱/项目管理     │
└─────────┬───────────┘                    └──────────────────────────┘
          │
          │ SQLite
          ▼
┌─────────────────────┐
│  elr_data.db        │  containers / tokens / admins / ...
│  elr_metrics.db     │  性能指标
│  elr_logs.db        │  日志
└─────────────────────┘
```

---

## 九、已知限制与后续计划

### 9.1 已知限制

| 项目 | 说明 |
|---|---|
| 默认 DataDir | `defaultConfig()` 返回 `./data` 相对路径，不是绝对路径 `~/.elr/data/` |
| IPC 管道命名 | Windows: `\\.\pipe\elr-sandbox-{id}`，Unix: `{dataDir}/elr-sandbox-{id}.sock` |
| 沙箱管理器 handler | 当前是骨架实现，model.predict 返回占位输出，后续需接入 micro_model 系统 |
| API 端点对接 | `network.go` 的 `/api/container/start` 等 HTTP handler 目前直接调 `container.Start()`，未对接 IPC 沙箱管理器 |

### 9.2 后续计划

1. **统一默认 DataDir** → 改为绝对路径 `~/.elr/data/`
2. **IPC handler 真实实现** → model.predict 接入 micro_model，sandbox 接入真实隔离机制
3. **Network API 对接 IPC** → `/api/container/*` 改为通过 IPC 走沙箱管理器
4. **CLI 命令改造** → `interactWithModel` 从 CLI 直接加载模型改为 HTTP → IPC 走沙箱管理器
5. **数据迁移脚本** → JSON 文件中已有 Token/Admin 数据迁移到 SQLite

---

## 十、编译与部署

### 编译命令（用户验证过的）

```powershell
cd "E:\X54\github\Meta-CreationPower\05_Open_source_ProjectRepository\AIAgentFramework\EnlightenmentLighthouseRuntime\cli"
$env:GOPROXY = "https://goproxy.cn,direct"
& "C:\Users\Administrator\sdk\go1.25.0\bin\go.exe" build -v -o "../elr.exe"
```

### 编译产物

- **路径**：`EnlightenmentLighthouseRuntime/elr.exe`
- **大小**：27.4 MB
- **依赖**：
  - `modernc.org/sqlite` — 纯 Go SQLite 驱动
  - `gopkg.in/natefinch/npipe.v2` — Windows 命名管道
  - `github.com/google/uuid` — UUID 生成

### Git 提交建议

```
# 阶段一：IPC 通信框架
git add elr/ipc/ elr/sandbox_manager.go elr/sandbox_manager_client.go cli/main.go elr/container.go
git commit -m "feat(elr): add IPC pipe communication framework for sandbox manager

- Add cross-platform pipe abstraction (Windows named pipe / Unix domain socket)
- Add 16 IPC request types: sandbox.*, model.*, project.*, system.*
- Add auto-reconnect + exponential backoff client
- Add Ping retry loop for sandbox manager readiness
- Add admin sandbox auto-creation on container start"

# 阶段二：SQLite 数据库集成
git add elr/database/ elr/runtime.go elr/token_manager.go elr/admin_manager.go cli/main.go
git commit -m "feat(elr): integrate SQLite database with DB-first JSON-fallback strategy

- Add 3 independent SQLite DBs: elr_data.db, elr_metrics.db, elr_logs.db
- Add 16 table schema with full DAO layer
- TokenManager/AdminManager: DB-first, JSON fallback
- Runtime: loadContainers from DB, lazy-load on cross-process access
- Fix: GetContainer/ListContainers lazy-sync from DB"
```

---

**报告完成** | 代码织梦者 (Code Weaver) | 2026-09-08
