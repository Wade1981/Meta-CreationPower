# ELR-Nginx（自研第二关边缘网关）

> **自主可控声明**：本模块是 ELR 自己实现的 HTTP 边缘层，**不再依赖任何第三方 Nginx 二进制、配置文件语法或模块生态**。协议编解码复用经过大规模验证的 Reactor Netty（与第三关 `elr-gateway` 同源），而全部边缘业务逻辑——TLS 终止、负载均衡、健康检查、真实 IP 治理、限流、缓存、访问日志、管理面——均由本模块自主实现。

## 1. 定位

```
客户端 ──DNS──> elr-dns（第一关）          返回 Nginx 边缘节点 IP
       ──HTTPS──> elr-nginx（第二关）      TLS + 真实 IP + 限流 + LB
       ──HTTP───> elr-gateway（第三关）    鉴权 + 动态路由 + 业务
```

第二关的核心职责：
- **入口收敛**：统一 TLS 终止、HTTP/2、WebSocket 升级；
- **安全防护**：可信代理感知的真实 IP、内部身份头清洗、请求体大小限制、单 IP 限流/并发限制；
- **高可用**：主动健康检查 + 被动失败熔断、平滑加权轮询 / 最少连接、自动重试；
- **性能**：上游连接池复用、静态内存缓存、ETag/304、异步批量访问日志；
- **可观测**：结构化访问日志、`/-/edge/status` 状态快照、`/-/edge/reload` 热重载。

旧版基于官方 `nginx.exe` 的配置文件（`conf/`、`scripts/` 等）已废弃，保留在仓库仅作历史参考。

## 2. 快速启动

### 2.1 开发模式（单机）

```bash
cd ELR-Project/elr-nginx
mvn spring-boot:run
```

默认监听 **8081 HTTP**（可在 `application.yml` 修改 `server.port`）。此时：
- `http://localhost:8081/healthz` —— 边缘自身探活；
- `http://localhost:8081/edge/ping` —— 连通性测试；
- `http://localhost:8081/-/edge/status` —— 管理面状态（默认仅允许回环）。

### 2.2 生产模式（TLS + 明文端口）

```bash
mvn -B -DskipTests package
java -jar target/elr-nginx-1.0.0.jar \
  --server.port=443 \
  --server.ssl.enabled=true \
  --server.ssl.key-store=classpath:keystore.p12 \
  --server.ssl.key-store-password=changeit \
  --elr.nginx.plain-http.enabled=true \
  --elr.nginx.plain-http.port=80
```

或使用 `scripts/start-elr-nginx.sh` / `start-elr-nginx.bat`（见下方）。

## 3. 配置

### 3.1 静态配置 `application.yml`

```yaml
server:
  port: 8081

elr:
  nginx:
    # 动态配置文件路径；文件变更时自动热重载
    config-file: config/edge-upstreams.json
    config-watch-enabled: true
    config-watch-interval-ms: 5000

    # 默认上游（未命中任何路由时使用）
    default-upstream: elr_gateway

    # 兜底上游（config-file 缺失时使用）
    upstreams:
      - name: elr_gateway
        policy: smooth-wrr
        max-fails: 3
        fail-timeout-ms: 5000
        health-check:
          enabled: true
          path: /actuator/health
          interval-ms: 5000
          timeout-ms: 2000
          fails: 2
          passes: 2
        servers:
          - host: 127.0.0.1
            port: 8080
            weight: 10

    proxy:
      connect-timeout-ms: 3000
      response-timeout-ms: 60000
      max-connections: 1024
      next-upstream-tries: 3
      max-request-body-bytes: 16777216

    limits:
      rate:
        enabled: true
        default-rps: 200
        default-burst: 400
      connection:
        enabled: true
        max-per-ip: 200

    admin:
      enabled: true
      path-prefix: /-/edge
      token: ""                # 非空时必须携带 X-Edge-Token
      allowed-ips: 127.0.0.1,::1

    register:
      enabled: false           # 开启后自动向 elr-dns 注册本节点
```

完整配置项见 `src/main/java/com/elr/nginx/config/ElrNginxProperties.java`。

### 3.2 动态配置 `config/edge-upstreams.json`

文件不存在时回退到 `application.yml` 的 `elr.nginx.upstreams`。

```json
{
  "version": 1,
  "defaultUpstream": "elr_gateway",
  "comment": "热重载时 version 递增便于审计",
  "wsPaths": ["/ws/", "/socket/"],
  "routes": [
    { "pathPrefix": "/api/dns/", "upstream": "elr_dns_api" }
  ],
  "upstreams": [
    {
      "name": "elr_gateway",
      "policy": "smooth-wrr",
      "maxFails": 3,
      "failTimeoutMs": 5000,
      "healthCheck": {
        "enabled": true,
        "path": "/actuator/health",
        "intervalMs": 5000,
        "timeoutMs": 2000,
        "fails": 2,
        "passes": 2
      },
      "servers": [
        { "host": "127.0.0.1", "port": 8080, "weight": 10, "maxConns": 0, "enabled": true }
      ]
    }
  ]
}
```

修改后保存文件，5 秒内自动热重载，无需重启。

## 4. 管理接口

默认路径前缀 `/-edge`，访问受 `allowed-ips` 与可选 `token` 保护。

| 接口 | 方法 | 说明 |
|---|---|---|
| `/-/edge/status` | GET | 全量状态快照 |
| `/-/edge/config` | GET | 当前动态配置元信息 |
| `/-/edge/reload` | POST | 手动热重载 |
| `/-/edge/upstreams/{name}/servers/{id}/drain` | POST | 人工摘除节点 |
| `/-/edge/upstreams/{name}/servers/{id}/resume` | POST | 恢复节点并清熔断 |
| `/-/edge/upstreams/{name}/servers/{id}/clear-eject` | POST | 清被动熔断窗口 |
| `/-/edge/upstreams/{name}/servers/{id}/weight?value=0` | POST | 临时覆写权重（0 表示不接新流） |

带令牌时请求头：
```bash
curl -H "X-Edge-Token: your-token" http://127.0.0.1:8081/-/edge/status
```

## 5. 与三关协同

### 5.1 与第一关 elr-dns

- elr-dns 暴露 `/actuator/health` 供第二关健康检查；
- 开启 `elr.nginx.register.enabled=true` 后，本节点自动向 elr-dns 注册为 `domainName` 的实例，参与 DNS 加权轮询；
- elr-dns 写接口需要 `X-API-Key`（见 `elr-dns` 配置）。

### 5.2 与第三关 elr-gateway

- 第二关透传 `X-Real-IP`、`X-Forwarded-For`、`X-Forwarded-Proto`、`X-Forwarded-Port`、`X-Request-Id`；
- 清洗所有内部身份头（`X-User-Id`、`X-Service-Id` 等），与第三关 `GatewayEntryGuardWebFilter` 保持一致；
- 第三关必须在 `gateway.security.trusted-proxies` 中填入第二关所在网段，否则会把所有请求当成直连客户端，导致按 IP 风控失效。

## 6. 启动脚本

### Windows

```bat
scripts\start-elr-nginx.bat [profile]
```

### Linux / macOS

```bash
scripts/start-elr-nginx.sh [profile]
```

支持 `dev` / `prod` 两个 profile：
- `dev`：8081 HTTP，无 TLS，管理面允许回环；
- `prod`：443 HTTPS + 80 明文端口，自动加载 `config/keystore.p12`。

停止：直接 `Ctrl+C` 或 `kill <pid>`；jar 内置优雅停机。

## 7. 扩容与回滚

### 水平扩容

1. 复制 `elr-nginx` 实例到更多机器；
2. 每个实例开启 `register.enabled=true` 并指向同一 `elr-dns`；
3. elr-dns 自动将新节点加入解析池。

### 网关扩容

在 `edge-upstreams.json` 的 `elr_gateway` 中追加 `server` 行，保存即热重载，无需重启第二关。

### 回滚

- 配置回滚：还原 `edge-upstreams.json` 到上一版本，保存后自动回滚；
- 代码回滚：替换 jar 为上一稳定包，重启进程。

## 8. 关键源码目录

```
elr-nginx/src/main/java/com/elr/nginx/
├── config/               # 配置模型 + 动态配置热重载
├── proxy/                # 反向代理核心（WebFilter + Reactor Netty）
├── upstream/             # 上游注册表 + 平滑加权/最少连接
├── health/               # 主动健康检查
├── limit/                # 令牌桶限流 + 单 IP 并发限制
├── cache/                # 静态资源内存缓存
├── log/                  # 异步访问日志
├── ws/                   # WebSocket 隧道
├── admin/                # 管理面
├── plain/                # 明文端口（ACME/探针/301）
├── local/                # 本地 Controller
├── integration/          # elr-dns 注册
└── support/              # IP / 真实 IP 解析工具
```

## 9. 测试

```bash
mvn test
```

当前包含：
- 平滑加权轮询分布测试；
- 令牌桶限流测试；
- IP/CIDR 匹配测试；
- 静态缓存 ETag/304 测试。

## 10. 联调清单

1. `elr-dns` 启动后 `/actuator/health` 返回 `{"status":"UP"}`；
2. `elr-nginx` 启动日志打印“动态配置已加载”且至少包含一个上游；
3. `curl http://localhost:8081/healthz` 返回 UP；
4. 请求经第二关到第三关，第三关 `X-Real-IP` 为真实客户端 IP；
5. 关闭一个网关实例，第二关在 5 秒内将其标记为 UNHEALTHY 或 EJECTED；
6. 修改 `edge-upstreams.json` 的 `version`，5 秒内 `/-/edge/config` 返回新版本；
7. 高频访问 `/api/login` 被限流返回 429；
8. 静态资源（如 `.js`）二次请求命中缓存或 304；
9. WebSocket 路径 `/ws/` 能正常建立双向连接；
10. 管理面非白名单 IP 访问返回 403。
