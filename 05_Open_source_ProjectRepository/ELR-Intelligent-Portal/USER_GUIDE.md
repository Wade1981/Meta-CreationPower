# ELR 智能门护系统 · 使用指南

> 面向系统管理员、运维人员与合作项目接入人员  
> 覆盖：安装启动 → 首次验证 → 管理登录 → 运行态 API 注册/注销 → 多项目门户 → 各关运维 → 生产配置 → 故障排查  
> 所有示例基于出厂 ELR 口径与本机默认端口

---

## 一、环境与安装

### 1.1 前置条件

| 项 | 要求 |
|---|---|
| JDK | **21**（必须；`java -version` 确认） |
| Maven | 3.6+，仅构建时需要 |
| 内存 | 至少 1 GB 可用 |
| Redis | 仅在生产集群模式需要；单机默认 `memory + sqlite` 无需安装 |
| 端口 | 8080（第三关）、8081/80（第二关）、8082（第一关）、8083（协调服务）需空闲 |

> Windows 环境下本机 `JAVA_HOME` 若指向无效目录，运行时请显式使用 JDK 21 绝对路径，例如 `C:/jdk-21.0.12.1/bin/java.exe`。

### 1.2 构建

```bash
cd D:/CodeBuddyCode/ELR-Project/ELR-Intelligent-Portal
for m in elr-coordinator elr-dns elr-gateway elr-nginx; do
  (cd "$m" && mvn -o package)
done
```

产物位于各模块 `target/elr-*.jar`。

### 1.3 启动

按「支撑 → 第一关 → 第三关 → 第二关」顺序分别启动（推荐四个独立终端，便于观察日志）：

```bash
# 1) 协调服务 8083
cd elr-coordinator && java -Dfile.encoding=UTF-8 -jar target/elr-coordinator-1.0.0.jar

# 2) 第一关 · 智能解析 8082
cd elr-dns && java -Dfile.encoding=UTF-8 -jar target/elr-dns-1.0.0.jar

# 3) 第三关 · API 网关 8080
cd elr-gateway && java -Dfile.encoding=UTF-8 -jar target/elr-gateway-1.0.0.jar

# 4) 第二关 · 边缘接入 8081（同时监听 80 明文探活/跳转）
cd elr-nginx && java -Dfile.encoding=UTF-8 -jar target/elr-nginx-1.0.0.jar
```

Windows 辅助脚本：
- 第三关：`elr-gateway/start.ps1`、`start-gateway.bat`、`GatewayCmd.bat`（命令行交互）
- 第二关：`elr-nginx/scripts/start-elr-nginx.bat` / `.sh`，另有 `reload-nginx`、`register-to-dns`、`smoke-test`、`gen-cert`、`stop-nginx` 同类脚本

### 1.4 首次验证清单

```bash
# 第三关
curl http://127.0.0.1:8080/actuator/health

# 第二关与边缘状态（可看到 defaultUpstream 与探活延迟）
curl http://127.0.0.1:8081/healthz
curl http://127.0.0.1:8081/-/edge/status

# 第一关解析
curl "http://127.0.0.1:8082/api/dns/resolve?domain=api.elr.com"
curl http://127.0.0.1:8082/api/dns/domains

# 管理页面
curl -I http://127.0.0.1:8080/portal.html
curl -I http://127.0.0.1:8080/admin.html
```

---

## 二、管理员登录与页面使用

### 2.1 登录取得令牌

```bash
TOKEN=$(curl -s -X POST -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"<你的管理员口令>"}' \
  http://127.0.0.1:8080/admin/auth/login \
  | python -c "import sys,json;print(json.load(sys.stdin).get('token',''))")

echo "$TOKEN"
```

后续所有管理 API 统一携带 `Authorization: Bearer $TOKEN`。

> 出厂 SQLite 种子包含 `SUPER_ADMIN` 账户 `admin`。生产部署前必须修改默认口令；所有密钥通过环境变量注入，严禁明文入库或进配置。

### 2.2 内置页面

| 页面 | 地址 | 使用者 | 用途 |
|---|---|---|---|
| 项目运行总览 | `http://127.0.0.1:8080/portal.html` | 非技术管理员 | 登录查看当前项目 KPI、接口清单、运行服务、令牌状态、脱敏审计报告，可切换/激活项目 |
| 网关管理后台 | `http://127.0.0.1:8080/admin.html` | 技术管理员 | 路由、服务、环境与密钥管理 |
| 网关首页 | `http://127.0.0.1:8080/index.html` | 运维 | 入口说明与状态 |
| 认证测试页 | `http://127.0.0.1:8080/test-auth.html` | 排障 | 认证状态验证 |
| 第二关状态 | `http://127.0.0.1:8081/-/edge/status` | 运维 | 上游探活、限流拒绝、日志队列状态 |

### 2.3 交互式命令行

第三关启动后支持控制台命令，也可通过 `GatewayCmd.bat` 进入：

| 命令 | 说明 |
|---|---|
| `help` / `?` | 帮助 |
| `status` | 网关运行状态 |
| `routes` / `routes <id>` | 查看路由 |
| `add-route` / `del-route <id>` / `reload` | 新增、删除、重载路由 |
| `config` / `config set <k> <v>` / `set-port <port>` | 配置查看与调整 |
| `db` / `db enable` / `db disable` / `db test` / `sync` | 数据库与同步 |
| `log [行数\|error\|关键字]` | 日志查看与搜索 |
| `exit` / `quit` / `shutdown` | 关闭网关 |

---

## 三、三后缀双认证与安全令牌

### 3.1 访问后缀契约

| 后缀 | 适用 | 凭证 |
|---|---|---|
| `/gateway/admin/**` | 网关管理员 | 管理员登录 JWT（`Bearer`）或管理级 API Key |
| `/api/**` | 前端 / 合作应用 | 管理员签发的最小权限安全令牌（`X-API-Key` 或 `Authorization: Bearer`） |
| `/gateway/services/**` | 服务节点 | 服务凭证 |

匿名或伪造凭证访问受保护路径返回 **401**；权限不足返回 **403**；令牌核销后立即失效。

### 3.2 签发最小权限前端令牌

```bash
curl -s -X POST -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
        "keyName": "demo-frontend-read",
        "serviceName": "demo-app",
        "clientType": "miniprogram",
        "permissions": "GET:/api/demo/**",
        "rateLimit": 300
      }' \
  http://127.0.0.1:8080/gateway/admin/api-keys
```

响应中 `data.apiKey` 为 `<keyId>:<keySecret>` 明文，**仅此一次可见**，请立即妥善保存。前端调用：

```bash
curl -H "X-API-Key: <data.apiKey>" http://127.0.0.1:8081/api/demo/health
```

短权限别名（可选）：`gateway.security.frontend-api.permissions` 支持 `别名=方法:路径` 映射，默认 `ui-config:read=GET:/api/ui-config/**`。

### 3.3 停用与核销令牌

```bash
# 停用 / 启用
curl -X POST -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" -d '{"enabled":false}' \
  http://127.0.0.1:8080/gateway/admin/api-keys/<keyId>/status

# 删除核销
curl -X DELETE -H "Authorization: Bearer $TOKEN" \
  http://127.0.0.1:8080/gateway/admin/api-keys/<keyId>
```

> **严禁**向前端/小程序下发 `permissions="*"`，该权限等价于 `API_ADMIN`，可访问管理端点。

---

## 四、运行态 API 注册与注销（无需重启）

### 4.1 注册新应用 API 路由

在第三关运行态注册，客户端无需改地址：

```bash
curl -s -X POST -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
        "routeId": "route-demo",
        "pathPattern": "/api/demo/**",
        "serviceUrl": "http://127.0.0.1:19090"
      }' \
  http://127.0.0.1:8080/gateway/admin/routes

# 热重载路由并同步刷新认证白名单
curl -X POST -H "Authorization: Bearer $TOKEN" \
  http://127.0.0.1:8080/gateway/admin/routes/reload
```

### 4.2 查询、变更与注销

```bash
# 全部 / 单条
curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8080/gateway/admin/routes
curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8080/gateway/admin/routes/route-demo

# 修改
curl -X PUT -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"serviceUrl":"http://127.0.0.1:19091"}' \
  http://127.0.0.1:8080/gateway/admin/routes/route-demo

# 注销并热重载
curl -X DELETE -H "Authorization: Bearer $TOKEN" \
  http://127.0.0.1:8080/gateway/admin/routes/route-demo
curl -X POST -H "Authorization: Bearer $TOKEN" \
  http://127.0.0.1:8080/gateway/admin/routes/reload
```

> `config/gateway-routes.json` 为加密落盘的路由副本，由系统自动维护，**不要手工编辑**。  
> 历史兼容端点 `/gateway/admin/routes/refresh` 与 `/gateway/routes/reload` 保留原行为；`/gateway/admin/routes/reload` 为增强端点，额外刷新白名单。

### 4.3 路径转发提示

`DynamicRouteService` 会按 `pathPattern` 段数生成 `StripPrefix` 过滤器。例如 `/api/demo/**` 可能把 `/api/demo` 两段剥掉后再转发至业务服务，因此后端服务应同时兼容「带前缀」与「剥离后」两种路径，或在接入前通过管理端点核对实际到达路径。

---

## 五、多项目运行态门户配置

出厂仅内置 `elr` 自有项目。合作项目全部通过运行态 API 按需创建，不写回 ELR 出厂工程。

```bash
# 查询项目列表与运行报告
curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8080/gateway/admin/portal/projects
curl -H "Authorization: Bearer $TOKEN" "http://127.0.0.1:8080/gateway/admin/portal/projects/elr/report"
curl -H "Authorization: Bearer $TOKEN" "http://127.0.0.1:8080/gateway/admin/portal/audit?limit=20"

# 创建合作项目档案（projectId 必填）
curl -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"projectId":"example","displayName":"示例项目","category":"PARTNER","theme":{"primary":"#8E2B25","background":"#F8F4EC"}}' \
  http://127.0.0.1:8080/gateway/admin/portal/projects

# 仅应用该项目网关配置（不切换当前门户）
curl -X POST -H "Authorization: Bearer $TOKEN" \
  http://127.0.0.1:8080/gateway/admin/portal/projects/example/apply

# 激活项目（切换门户身份并即时应用 + 热重载）
curl -X POST -H "Authorization: Bearer $TOKEN" \
  http://127.0.0.1:8080/gateway/admin/portal/projects/example/activate
```

项目档案保存在 `elr-gateway/config/portal-projects.json`（原子写 + 文件锁），路由按 `route-<项目>-` 前缀强隔离；运行报告已脱敏，不含密钥明文。

---

## 六、第二关（边缘层）运维

### 6.1 上游与热重载

配置文件 `elr-nginx/config/edge-upstreams.json` 修改后自动热重载（5s 轮询），也可主动触发：

```bash
curl -X POST http://127.0.0.1:8081/-/edge/reload
curl http://127.0.0.1:8081/-/edge/config
curl http://127.0.0.1:8081/-/edge/status
```

管理面默认仅允许回环 IP；生产可配置 `ELR_NGINX_ADMIN_TOKEN` 并携带 `X-Edge-Token` 头。

### 6.2 单节点摘流与恢复

```bash
# 优雅摘流 / 恢复 / 清除摘除标记 / 调整权重
curl -X POST http://127.0.0.1:8081/-/edge/upstreams/elr_gateway/servers/<serverId>/drain
curl -X POST http://127.0.0.1:8081/-/edge/upstreams/elr_gateway/servers/<serverId>/resume
curl -X POST http://127.0.0.1:8081/-/edge/upstreams/elr_gateway/servers/<serverId>/clear-eject
curl -X POST http://127.0.0.1:8081/-/edge/upstreams/elr_gateway/servers/<serverId>/weight
```

限流默认 `default-rps: 200`、`default-burst: 400`；登录/注册/验证码由 `strict-paths` 收紧至 `1~5 rps`；静态资源缓存仅针对 `.js/.css/.png` 等扩展名，TTL 60s。

---

## 七、第一关（智能解析）运维

```bash
# 解析与统计（读接口匿名）
curl "http://127.0.0.1:8082/api/dns/resolve?domain=api.elr.com"
curl http://127.0.0.1:8082/api/dns/domains
curl http://127.0.0.1:8082/api/dns/instances
curl http://127.0.0.1:8082/api/dns/stats

# GeoIP 前缀表热加载
curl -X POST http://127.0.0.1:8082/api/dns/geo/reload
```

写接口（POST/PUT/DELETE `/api/dns/**`）保护策略：
- 已配置 `ELR_DNS_ADMIN_API_KEY` 时必须携带 `X-API-Key`，否则 401；
- 未配置时仅允许回环地址写入，其余来源 403。

`elr-dns` 的 `register.enabled` 在第二关开启后，每 30s 向第一关心跳注册；实例超过 `instance.ttl-seconds: 120` 未心跳即自动删除。

---

## 八、生产配置检查清单

| # | 检查项 | 操作 |
|---|---|---|
| 1 | JDK 21 | 四模块统一 JDK 21 运行；容器镜像同步升级 |
| 2 | 控制面数据库 | `gateway.storage.backend=postgres`，通过 `DB_HOST/DB_PORT/DB_USERNAME/DB_PASSWORD/DB_NAME` 注入；SQLite 严禁跨主机网络文件系统 |
| 3 | 会话与集群同步 | `gateway.session.store-mode=redis`、`gateway.cluster.sync-mode=redis`（或 `http` 指向协调服务） |
| 4 | 可信代理 | `gateway.security.trusted-proxies` 追加第二关内网网段，严禁 `*` |
| 5 | 第二关 TLS | 使用 `elr-nginx/config/application-prod.yml`（443 + 80 跳转 + 证书） |
| 6 | 第二关注册 | `elr.nginx.register.enabled=true`，注入 `ELR_DNS_ADMIN_API_KEY`，`port: 443` |
| 7 | 上游多节点 | `edge-upstreams.json` 填多台第三关地址，`policy: smooth-wrr`，健康检查 `/actuator/health` |
| 8 | 连接与日志 | `proxy.max-connections: 4096`、`access-log.queue-capacity: 32768` 或采样 |
| 9 | 第一关共享状态 | `elr.dns.store-mode=redis`（或 `http`） |
| 10 | 密钥与口令 | 修改出厂 `admin` 口令；`COORDINATOR_TOKEN`、`ELR_NGINX_ADMIN_TOKEN` 等全部走环境变量 |
| 11 | 压测与演练 | 按 `docs/ELR三关性能验证方案.md` 逐级压测并做 N+1 摘除演练 |

---

## 九、故障排查速查

| 现象 | 常见原因 | 处理 |
|---|---|---|
| 401 未授权 | 未带令牌 / 令牌伪造或已核销 / 会话存储切 `redis` 但未部署 / 多节点 `session.store-mode=memory` | 登录重取令牌；核对 `session.store-mode` 与 Redis 连通性 |
| 403 禁止访问 | 前端令牌越权访问 `/gateway/admin/**` 或其它应用 `/api/**`；DNS/边缘写接口来源非回环且缺密钥 | 按最小权限重新签发令牌；配置 `ELR_DNS_ADMIN_API_KEY` 或 `X-Edge-Token` |
| 429 限流 | 触发默认 200 rps/每 IP 或 strict-paths；第二关独立部署但网关 `trusted-proxies` 未加其网段，导致全站按第二关 IP 聚合 | 校准 `trusted-proxies`；按实测调整 `default-rps` / `default-burst` |
| 502 / 上游不可用 | 第三关未启动或健康检查未通过；`edge-upstreams.json` 上游地址错误 | 查看 `/-/edge/status` 的 `probeFailed` 与上游列表；修正配置后 `POST /-/edge/reload` |
| 路由注册后不生效 | 忘记调用 `/gateway/admin/routes/reload`；白名单未刷新；路径 `StripPrefix` 段数与后端不一致 | 调用 `/reload`；确认后端同时兼容带前缀与剥离后路径 |
| 80 端口被占用 | 本机已有其他 Web 服务 | 关闭占用进程，或调整 `elr.nginx.plain-http.port` |
| 控制台中文乱码 | Windows 默认 GBK 代码页 | 启动加 `-Dfile.encoding=UTF-8`，终端执行 `chcp 65001` |
| 启动报 `mapping values are not allowed here` | YAML 中以冒号结尾的值未加引号（如 `key-prefix`） | 按现有 `application.yml` 保留双引号 |
| 多节点路由不同步 | `cluster.sync-mode=memory` | 切 `redis` 或 `http`，确认 30s 对账正常 |

---

## 十、安全建议

1. 管理端点绝不加入 `gateway.auth.whitelist`；仅限内网或经第二关白名单访问。
2. 前端仅持有最小权限短令牌，定期轮换，发生泄露立刻 `DELETE /gateway/admin/api-keys/{keyId}` 核销。
3. 生产 HTTPS 必须启用；明文 80 仅保留健康探活、ACME 与跳转。
4. 访问日志默认不记录 query，排障时如需开启 `include-query` 须先确认无敏感参数。
5. 项目运行报告已脱敏，但仍应限制 `/portal.html` 的访问来源与管理员账号权限。
