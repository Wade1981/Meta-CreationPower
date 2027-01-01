# ELR 智能门护系统开发计划

## 文档信息

| 项目 | 内容 |
|------|------|
| 文档名称 | ELR 智能门护系统开发计划 |
| 文档版本 | V1.0 |
| 编写日期 | 2026-04-27 |
| 编写人 | 陈晓岚（硅基伙伴） |
| 审核状态 | 待审核 |
| 归属项目 | 启蒙灯塔起源团 ELR 智能门护系统 |
| 归属团队 | 泉州碳硅协同开发单元组（EL-CSCC-TEAM-ELRTEST-001） |

---

## 一、现状分析

### 1.1 三关架构概述

ELR 智能门护系统采用"三关"架构设计，为多公司提供统一的 API 接入服务：

| 关卡 | 名称 | 职责 | 状态 |
|------|------|------|------|
| **第一关** | ELR-DNS 智能解析 | 根据用户地域返回最优 Nginx 节点 | ⚠️ 待开发 |
| **第二关** | ELR-Nginx 负载均衡 | HTTPS 卸载、负载分发到网关 | ⚠️ 待配置 |
| **第三关** | ELR-Gateway API 网关 | 业务路由、认证授权、限流熔断 | ✅ 已完成 |

### 1.2 当前完成状态

| 模块 | 状态 | 说明 |
|------|------|------|
| ELR-Gateway 项目重构 | ✅ 完成 | elr-gateway → elr-gateway |
| 包名重构 | ✅ 完成 | com.elr.gateway → com.elr.gateway |
| 数据库重构 | ✅ 完成 | elr-gateway_db → elr-gateway_db |
| 微服务名重构 | ✅ 完成 | elr-* → elr-* |
| 网关登录功能 | ✅ 正常 | CLI 和网页登录均可用 |

---

## 二、第一关开发计划：ELR-DNS 智能解析

### 2.1 阶段一：数据库与实体类（0.5 天）

| 任务 | 说明 | 优先级 | 工时 |
|------|------|--------|------|
| 创建 httpdns_domain_config 表 | 域名配置表 | P0 | 1h |
| 创建 httpdns_service_instance 表 | 服务实例表 | P0 | 1h |
| 创建 HttpdnsDomainConfig 实体 | 域名配置实体 | P0 | 1h |
| 创建 HttpdnsServiceInstance 实体 | 服务实例实体 | P0 | 1h |
| 扩展现有实体兼容 | GatewayServiceInstance 扩展 | P0 | 1h |

**域名配置表结构**：

```sql
CREATE TABLE httpdns_domain_config (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain VARCHAR(255) NOT NULL UNIQUE COMMENT '完整域名',
    service_name VARCHAR(100) NOT NULL COMMENT '服务名称',
    service_id VARCHAR(100) NOT NULL COMMENT '服务ID',
    route_pattern VARCHAR(500) COMMENT '路由路径模式',
    health_check_url VARCHAR(500) COMMENT '健康检查URL',
    health_check_interval INTEGER DEFAULT 30,
    dns_servers VARCHAR(500),
    ttl INTEGER DEFAULT 300,
    load_balance_strategy VARCHAR(50) DEFAULT 'ROUND_ROBIN',
    status INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_by VARCHAR(100),
    updated_by VARCHAR(100),
    deleted INTEGER DEFAULT 0
);
```

**服务实例表结构**：

```sql
CREATE TABLE httpdns_service_instance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain_id INTEGER NOT NULL COMMENT '域名配置ID',
    service_name VARCHAR(100) NOT NULL,
    instance_id VARCHAR(100) NOT NULL UNIQUE,
    ip VARCHAR(50) NOT NULL,
    port INTEGER NOT NULL,
    weight INTEGER DEFAULT 100,
    status VARCHAR(20) DEFAULT 'HEALTHY',
    last_health_check TIMESTAMP,
    last_health_check_response INTEGER,
    metadata TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (domain_id) REFERENCES httpdns_domain_config(id)
);
```

### 2.2 阶段二：核心服务类（1.5 天）

| 任务 | 说明 | 优先级 | 工时 |
|------|------|--------|------|
| 创建 HttpdnsService | HttpDNS 服务管理 | P0 | 2h |
| 创建 HttpdnsResolver | 域名解析核心 | P0 | 3h |
| 创建 LoadBalancer | 负载均衡器 | P1 | 2h |
| 创建 DnsCacheService | DNS 缓存服务 | P1 | 2h |
| 创建 HttpdnsHealthChecker | HttpDNS 健康检查 | P0 | 2h |

**负载均衡策略**：

| 策略 | 说明 | 适用场景 |
|------|------|----------|
| ROUND_ROBIN | 轮询 | 请求均匀分布 |
| RANDOM | 随机 | 简单负载分配 |
| WEIGHTED | 加权 | 服务器性能不同 |
| LEAST_CONNECTIONS | 最小连接 | 长连接场景 |
| LEAST_RESPONSE_TIME | 最小响应时间 | 追求低延迟 |

### 2.3 阶段三：控制器与 API（0.5 天）

| 任务 | 说明 | 优先级 | 工时 |
|------|------|--------|------|
| 创建 HttpdnsDomainController | 域名管理 API | P0 | 1h |
| 创建 HttpdnsInstanceController | 实例管理 API | P0 | 1h |
| 创建 DnsQueryController | 解析查询 API | P0 | 1h |
| 配置路由规则 | 接入 HttpDNS 路由 | P0 | 1h |

**API 接口设计**：

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| GET | /gateway/httpdns/domains | 获取域名列表 | ADMIN |
| POST | /gateway/httpdns/domains | 创建域名配置 | SUPER_ADMIN |
| PUT | /gateway/httpdns/domains/{id} | 更新域名配置 | SUPER_ADMIN |
| DELETE | /gateway/httpdns/domains/{id} | 删除域名配置 | SUPER_ADMIN |
| GET | /gateway/httpdns/instances | 获取实例列表 | ADMIN |
| POST | /gateway/httpdns/instances | 注册服务实例 | SERVICE |
| POST | /gateway/httpdns/instances/{id}/health | 发送心跳 | SERVICE |
| GET | /dns/query/{domain} | 解析指定域名 | PUBLIC |

### 2.4 阶段四：缓存与配置（0.5 天）

| 任务 | 说明 | 优先级 | 工时 |
|------|------|--------|------|
| 集成 Redis 缓存 | Redisson 集成 | P1 | 1h |
| 创建 HttpdnsConfig | HttpDNS 配置类 | P0 | 1h |
| 配置 application.yml | HttpDNS 配置项 | P0 | 1h |
| 实现本地缓存降级 | 缓存失败降级 | P1 | 1h |

**配置示例**：

```yaml
httpdns:
  enabled: true
  default-ttl: 300
  health-check:
    enabled: true
    interval: 30
    timeout: 5000
    max-failures: 3
  dns:
    servers:
      - 8.8.8.8
      - 114.114.114.114
    timeout: 3000
    retries: 2
  load-balance:
    default-strategy: ROUND_ROBIN
  cache:
    enabled: true
    redis:
      enabled: true
      prefix: "httpdns:"
      ttl: 300
```

### 2.5 阶段五：集成与测试（1 天）

| 任务 | 说明 | 优先级 | 工时 |
|------|------|--------|------|
| 集成动态路由 | HttpDNS 路由集成 | P0 | 2h |
| 单元测试 | 核心功能测试 | P1 | 2h |
| 集成测试 | 端到端测试 | P1 | 2h |
| 性能测试 | 并发测试 | P2 | 2h |

### 2.6 阶段六：文档与部署（0.5 天）

| 任务 | 说明 | 优先级 | 工时 |
|------|------|--------|------|
| 更新 README | 功能说明 | P2 | 1h |
| API 文档 | 接口文档 | P2 | 1h |
| 部署文档 | 部署说明 | P2 | 1h |

---

## 三、第二关配置计划：ELR-Nginx 负载均衡

### 3.1 Nginx 配置清单

| 配置项 | 说明 | 状态 |
|--------|------|------|
| upstream 配置 | 网关集群 upstream | ⚠️ 待配置 |
| SSL 证书 | HTTPS 配置 | ⚠️ 待配置 |
| 负载均衡策略 | 轮询/加权/最少连接 | ⚠️ 待配置 |
| 健康检查 | 检查网关可用性 | ⚠️ 待配置 |
| 日志配置 | 请求日志 | ⚠️ 待配置 |
| 安全头 | X-Frame-Options 等 | ⚠️ 待配置 |

### 3.2 完整 Nginx 配置模板

```nginx
# /etc/nginx/conf.d/elr-gateway.conf

upstream elr_gateway {
    # 单实例
    server 127.0.0.1:8080;

    # 多实例时使用：
    # server 192.168.1.101:8080 weight=5;
    # server 192.168.1.102:8080 weight=5;
    # server 192.168.1.103:8080 weight=3;

    # 负载均衡策略
    least_conn;  # 最少连接优先

    # 保持连接
    keepalive 32;
}

# HTTP 服务器（重定向到 HTTPS）
server {
    listen 80;
    server_name api.elr-system.com;

    return 301 https://$server_name$request_uri;
}

# HTTPS 服务器
server {
    listen 443 ssl http2;
    server_name api.elr-system.com;

    # SSL 配置
    ssl_certificate /etc/nginx/ssl/elr.crt;
    ssl_certificate_key /etc/nginx/ssl/elr.key;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;
    ssl_prefer_server_ciphers on;
    ssl_session_cache shared:SSL:10m;
    ssl_session_timeout 10m;

    # 安全头
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;
    add_header Strict-Transport-Security "max-age=31536000" always;

    # 日志配置
    log_format gateway_log '$remote_addr - $remote_user [$time_local] '
                          '"$request" $status $body_bytes_sent '
                          '"$http_referer" "$http_user_agent" '
                          '$request_time $upstream_response_time';

    access_log /var/log/nginx/elr_gateway_access.log gateway_log;
    error_log /var/log/nginx/elr_gateway_error.log warn;

    # API 请求代理
    location / {
        proxy_pass http://elr_gateway;
        proxy_http_version 1.1;

        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        proxy_connect_timeout 60s;
        proxy_send_timeout 60s;
        proxy_read_timeout 60s;

        proxy_buffering on;
        proxy_buffer_size 4k;
        proxy_buffers 8 4k;
    }

    # WebSocket 支持
    location /ws/ {
        proxy_pass http://elr_gateway;
        proxy_http_version 1.1;

        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";

        proxy_connect_timeout 7d;
        proxy_send_timeout 7d;
        proxy_read_timeout 7d;

        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }

    # 健康检查
    location /nginx-health {
        access_log off;
        return 200 "nginx healthy\n";
        add_header Content-Type text/plain;
    }
}
```

### 3.3 Nginx 与网关依赖关系

| 方向 | 依赖关系 | 说明 |
|------|----------|------|
| Nginx → 网关 | ✅ 强依赖 | Nginx 需要知道网关地址，检查网关健康状态 |
| 网关 → Nginx | ❌ 无依赖 | 网关无需知道 Nginx 存在，只处理转发的请求 |

---

## 四、技术架构图

```
┌─────────────────────────────────────────────────────────────────────────┐
│                      ELR 智能门护系统 - 三关架构                           │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│   小程序 / 客户端                                                        │
│         │                                                               │
│         ▼                                                               │
│   ┌─────────────────────────────────────────────────────────────┐      │
│   │                   第一关：DNS智能解析                         │      │
│   │                   ELR-DNS Cluster                          │      │
│   │                                                              │      │
│   │  • GeoIP地域识别    • 智能调度算法                          │      │
│   │  • HttpDNS解析     • 多策略选择                            │      │
│   │  • 健康状态检测    • 缓存加速                              │      │
│   └─────────────────────────────────────────────────────────────┘      │
│         │ 返回最优Nginx IP                                          │
│         ▼                                                               │
│   ┌─────────────────────────────────────────────────────────────┐      │
│   │                   第二关：Nginx负载均衡                      │      │
│   │                   ELR-Nginx Cluster                         │      │
│   │                                                              │      │
│   │  • SSL卸载        • HTTP/2支持                             │      │
│   │  • WebSocket     • 连接复用                                │      │
│   │  • 健康检查       • 故障转移                               │      │
│   └─────────────────────────────────────────────────────────────┘      │
│         │ 转发到最优网关                                             │
│         ▼                                                               │
│   ┌─────────────────────────────────────────────────────────────┐      │
│   │                   第三关：API网关                             │      │
│   │                   ELR-Gateway Cluster                      │      │
│   │                                                              │      │
│   │  • 动态路由      • 认证授权                                │      │
│   │  • 限流熔断      • HttpDNS解析                             │      │
│   │  • JWT验证       • 日志监控                               │      │
│   └─────────────────────────────────────────────────────────────┘      │
│         │                                                               │
│         ▼                                                               │
│   ┌─────────────────────────────────────────────────────────────┐      │
│   │                   微服务集群                                  │      │
│   └─────────────────────────────────────────────────────────────┘      │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 五、工时估算

### 5.1 第一关开发工时

| 阶段 | 任务 | 工时 |
|------|------|------|
| 阶段一 | 数据库与实体类 | 0.5 天 |
| 阶段二 | 核心服务类 | 1.5 天 |
| 阶段三 | 控制器与 API | 0.5 天 |
| 阶段四 | 缓存与配置 | 0.5 天 |
| 阶段五 | 集成与测试 | 1 天 |
| 阶段六 | 文档与部署 | 0.5 天 |
| **小计** | | **4.5 天** |

### 5.2 第二关配置工时

| 任务 | 工时 |
|------|------|
| Nginx 配置文件 | 0.5 天 |

### 5.3 总工时

| 关卡 | 工时 |
|------|------|
| 第一关：ELR-DNS 智能解析开发 | 4.5 天 |
| 第二关：ELR-Nginx 配置 | 0.5 天 |
| **总计** | **5 天** |

---

## 六、核心优势

1. **完全复用现有架构**：HttpDNS 网关设计完全对齐现有 ELR-Gateway 技术栈
2. **渐进式开发**：分 6 阶段迭代，优先保证核心解析与路由能力落地
3. **对标微信架构**：参考微信双层网关 + GSLB 智能调度设计
4. **亿级用户预留**：架构支持上亿级用户规模

---

## 七、风险提示

| 风险 | 影响 | 概率 | 应对措施 |
|------|------|------|----------|
| 缓存一致性 | 中 | 中 | TTL 管理 + 主动刷新 + 健康状态校验 |
| 性能瓶颈 | 中 | 低 | 压测验证 + 集群扩展 |
| 配置管控 | 中 | 低 | 灰度验证 + 变更审计 |
| DNS 服务不可用 | 高 | 低 | 多 DNS 服务器 + 本地缓存降级 |

---

## 八、后续扩展

### 8.1 地理定位扩展（P1）

| 功能 | 说明 | 优先级 |
|------|------|--------|
| GeoIP2 集成 | MaxMind GeoIP2 数据库集成 | P1 |
| 就近访问 | 根据用户地域选择最近节点 | P1 |
| 地域路由 | 支持按地域配置不同路由 | P2 |

### 8.2 熔断降级扩展（P1）

| 功能 | 说明 | 优先级 |
|------|------|--------|
| Sentinel 集成 | 流量控制 + 熔断降级 | P1 |
| 限流规则 | 多维度限流配置 | P1 |
| 降级策略 | 服务降级兜底方案 | P2 |

### 8.3 监控运维扩展（P2）

| 功能 | 说明 | 优先级 |
|------|------|--------|
| Prometheus 集成 | 指标采集 | P2 |
| Grafana 看板 | 可视化监控 | P2 |
| 告警机制 | 分级告警通知 | P2 |

---

## 九、文档更新记录

| 版本 | 日期 | 更新内容 | 更新人 |
|------|------|---------|--------|
| V1.0 | 2026-04-27 | 初始版本 | 陈晓岚 |

---

**文档状态**：待审核
**审核人**：X54 先生（碳基伙伴）
