# HttpDNS 网关需求详细设计

## 文档信息
- **项目名称**：ELR API 网关 - HttpDNS 网关功能
- **文档版本**：V1.0
- **编写日期**：2026-04-24
- **编写人**：陈晓岚（硅基伙伴）
- **审核人**：管理员（碳基伙伴）

---

## 一、需求背景

### 1.1 现状问题
- **端口暴露**：调用对象需要知道服务端口（如 8080），存在安全隐患
- **服务发现困难**：调用对象需要携带服务 ID 或路由前缀，增加了复杂度
- **域名解析依赖**：调用对象依赖本地 DNS 解析，无法保证解析的准确性和速度
- **跨域解析问题**：本地 DNS 可能存在域名缓存、解析劫持等问题

### 1.2 解决方案
- **HttpDNS 网关**：提供域名解析服务，网关负责将域名解析为真实 IP:Port
- **域名路由**：调用对象只需通过网关访问域名，网关自动路由到真实服务
- **健康检查**：定期检查服务可用性，确保解析到的地址可用
- **缓存加速**：Redis 缓存域名解析结果，提高解析速度

### 1.3 核心优势
| 优势 | 说明 |
|------|------|
| 域名访问 | 调用对象只需知道域名，无需关心端口和服务地址 |
| 防劫持 | 绕过本地 DNS，直接查询权威 DNS，避免域名劫持 |
| 就近访问 | 基于客户端 IP 定位最近的服务节点 |
| 健康检查 | 自动检查服务可用性，确保解析结果有效 |
| 性能优化 | Redis 缓存解析结果，减少 DNS 查询延迟 |
| 高可用 | 支持集群部署，故障自动切换 |

---

## 二、系统架构

### 2.1 整体架构图

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           调用对象端                                    │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐              │
│  │ 小程序       │    │ Web App     │    │ 移动 App    │              │
│  │ Domain:     │    │ Domain:     │    │ Domain:     │              │
│  │ api.xxx.com │    │ web.xxx.com │    │ app.xxx.com │              │
│  └──────┬──────┘    └──────┬──────┘    └──────┬──────┘              │
└─────────┼───────────────────┼───────────────────┼─────────────────────┘
          │                   │                   │
          │  HTTP/HTTPS       │                   │
          ▼                   ▼                   ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                         HttpDNS 网关集群                                 │
│  ┌─────────────────────────────────────────────────────────────────┐  │
│  │                    Spring Cloud Gateway                            │  │
│  │  ┌───────────────┐  ┌───────────────┐  ┌───────────────┐      │  │
│  │  │ HttpDNS 解析器 │  │ 路由转发器     │  │ 健康检查器    │      │  │
│  │  │               │  │               │  │               │      │  │
│  │  │ - 域名解析    │  │ - 路径匹配    │  │ - 主动探测    │      │  │
│  │  │ - DNS 查询    │  │ - 请求转发    │  │ - 心跳检测    │      │  │
│  │  │ - 缓存管理    │  │ - 负载均衡    │  │ - 故障剔除    │      │  │
│  │  └───────────────┘  └───────────────┘  └───────────────┘      │  │
│  │          │                  │                  │                │  │
│  │          └──────────────────┴──────────────────┘                │  │
│  │                              │                                   │  │
│  │  ┌─────────────────────────────────────────────────────────┐   │  │
│  │  │               Redis 集群（分布式缓存）                    │   │  │
│  │  │  - 域名解析缓存  - 服务健康状态  - 配置同步              │   │  │
│  │  └─────────────────────────────────────────────────────────┘   │  │
│  └─────────────────────────────────────────────────────────────────┘  │
│                              │                                        │
│  ┌─────────────────────────────────────────────────────────────────┐  │
│  │                    服务注册中心（可选）                            │  │
│  │  ┌───────────────┐  ┌───────────────┐  ┌───────────────┐      │  │
│  │  │ Nacos         │  │ Consul        │  │ Eureka        │      │  │
│  │  └───────────────┘  └───────────────┘  └───────────────┘      │  │
│  └─────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────┘
          │                   │                   │
          │  HTTP/HTTPS       │                   │
          ▼                   ▼                   ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                           微服务集群                                    │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐              │
│  │ Product     │    │ Order       │    │ User        │              │
│  │ Service     │    │ Service     │    │ Service     │              │
│  │ 192.168.1.10│    │ 192.168.1.20│    │ 192.168.1.30│              │
│  │ :8081       │    │ :8082       │    │ :8083       │              │
│  └─────────────┘    └─────────────┘    └─────────────┘              │
└─────────────────────────────────────────────────────────────────────────┘
```

### 2.2 请求处理流程

```
调用对象发起请求: GET https://api.products.xxx.com/products/123
        │
        ▼
┌───────────────────┐
│  域名解析请求     │
│  Host: api.xxx.com│
└────────┬──────────┘
         │
         ▼
┌───────────────────┐
│  检查本地缓存     │
└────────┬──────────┘
         │
    ┌────┴────┐
    │ 命中？  │
    └────┬────┘
      Yes │    No
    ┌────┴────┐
    │         │
    ▼         ▼
┌────────┐  ┌───────────────────┐
│返回缓存│  │ 查询 Redis 缓存   │
│IP:Port │  └────────┬──────────┘
└───┬────┘           │
    │                ▼
    │         ┌──────────────┐
    │         │  命中？      │
    │         └──────┬───────┘
    │           Yes  │    No
    │         ┌──────┴──────┐
    │         │             │
    │         ▼             ▼
    │   ┌────────┐  ┌──────────────────┐
    │   │返回缓存│  │ 查询权威 DNS      │
    │   └────────┘  │ (dnsjava)        │
    │               └────────┬─────────┘
    │                        │
    │                        ▼
    │               ┌──────────────────┐
    │               │ 执行健康检查      │
    │               │ 确定可用节点      │
    │               └────────┬─────────┘
    │                        │
    │                        ▼
    │               ┌──────────────────┐
    │               │ 缓存解析结果      │
    │               │ 到 Redis         │
    │               └────────┬─────────┘
    │                        │
    └────────────────────────┴────────────────────────┐
                                                     │
                                                     ▼
                                            ┌──────────────────┐
                                            │ 路由转发到       │
                                            │ 真实微服务       │
                                            │ 192.168.1.10:8081│
                                            └──────────────────┘
```

### 2.3 服务注册流程

```
微服务启动
    │
    ▼
┌───────────────────┐
│  注册服务信息     │
│  - Service Name   │
│  - IP:Port       │
│  - Health URL    │
│  - Metadata      │
└────────┬──────────┘
         │
         ▼
┌───────────────────┐
│  更新服务实例列表 │
│  本地 + Redis    │
└────────┬──────────┘
         │
         ▼
┌───────────────────┐
│  定时健康检查     │
│  - 主动探测      │
│  - 心跳检测      │
└────────┬──────────┘
         │
    ┌────┴────┐
    │ 健康？  │
    └────┬────┘
      Yes │    No
    ┌────┴────┐
    │         │
    │         ▼
    │  ┌────────────────┐
    └──│ 保持注册      │  标记为不健康
       │ 继续服务      │  或移除注册
       └────────────────┘
```

---

## 三、功能设计

### 3.1 核心功能模块

#### 3.1.1 HttpDNS 解析器

| 功能 | 说明 | 优先级 |
|------|------|--------|
| 域名解析 | 将域名解析为 IP:Port | P0 |
| 多 DNS 支持 | 支持多个权威 DNS 服务器 | P0 |
| 缓存管理 | Redis 缓存解析结果 | P0 |
| TTL 管理 | 支持自定义 TTL，过期自动刷新 | P0 |
| 解析策略 | 轮询、随机、加权轮询、最小延迟 | P1 |

#### 3.1.2 域名路由

| 功能 | 说明 | 优先级 |
|------|------|--------|
| 域名匹配 | 基于 Host 头精确匹配域名 | P0 |
| 路径路由 | 支持 /api/{service}/** 路径模式 | P0 |
| 协议转换 | HTTP/HTTPS 互转 | P1 |
| 重定向 | 支持 301/302 重定向 | P2 |

#### 3.1.3 健康检查

| 功能 | 说明 | 优先级 |
|------|------|--------|
| 主动探测 | 定期发送 HTTP HEAD 请求探测服务 | P0 |
| 心跳检测 | 接收服务心跳信号 | P1 |
| 故障剔除 | 自动标记不健康节点并移除 | P0 |
| 恢复检测 | 定期检测已恢复节点并重新加入 | P1 |

#### 3.1.4 负载均衡

| 功能 | 说明 | 优先级 |
|------|------|--------|
| 轮询策略 | 顺序分发请求到不同节点 | P0 |
| 随机策略 | 随机选择节点 | P0 |
| 加权策略 | 根据权重分配请求比例 | P1 |
| 最小连接 | 选择连接数最少的节点 | P1 |
| 最小延迟 | 选择响应时间最短的节点 | P1 |

### 3.2 域名配置

#### 3.2.1 域名配置表结构

```sql
CREATE TABLE httpdns_domain_config (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain VARCHAR(255) NOT NULL UNIQUE COMMENT '完整域名',
    service_name VARCHAR(100) NOT NULL COMMENT '服务名称',
    service_id VARCHAR(100) NOT NULL COMMENT '服务ID',
    route_pattern VARCHAR(500) COMMENT '路由路径模式',
    health_check_url VARCHAR(500) COMMENT '健康检查URL',
    health_check_interval INTEGER DEFAULT 30 COMMENT '健康检查间隔(秒)',
    dns_servers VARCHAR(500) COMMENT '自定义DNS服务器',
    ttl INTEGER DEFAULT 300 COMMENT '缓存TTL(秒)',
    load_balance_strategy VARCHAR(50) DEFAULT 'ROUND_ROBIN' COMMENT '负载均衡策略',
    status INTEGER DEFAULT 1 COMMENT '状态 0-禁用 1-启用',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_by VARCHAR(100),
    updated_by VARCHAR(100),
    deleted INTEGER DEFAULT 0
);

CREATE INDEX idx_domain ON httpdns_domain_config(domain);
CREATE INDEX idx_service_name ON httpdns_domain_config(service_name);
```

#### 3.2.2 服务实例配置

```sql
CREATE TABLE httpdns_service_instance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain_id INTEGER NOT NULL COMMENT '域名配置ID',
    service_name VARCHAR(100) NOT NULL COMMENT '服务名称',
    instance_id VARCHAR(100) NOT NULL UNIQUE COMMENT '实例ID',
    ip VARCHAR(50) NOT NULL COMMENT 'IP地址',
    port INTEGER NOT NULL COMMENT '端口',
    weight INTEGER DEFAULT 100 COMMENT '权重',
    status VARCHAR(20) DEFAULT 'HEALTHY' COMMENT '状态 HEALTHY/UNHEALTHY/DOWN',
    last_health_check TIMESTAMP COMMENT '最后健康检查时间',
    last_health_check_response INTEGER COMMENT '最后健康检查响应时间(ms)',
    metadata TEXT COMMENT '元数据 JSON',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (domain_id) REFERENCES httpdns_domain_config(id)
);

CREATE INDEX idx_instance_domain ON httpdns_service_instance(domain_id);
CREATE INDEX idx_instance_service ON httpdns_service_instance(service_name);
CREATE INDEX idx_instance_status ON httpdns_service_instance(status);
```

### 3.3 API 接口设计

#### 3.3.1 域名管理 API

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| GET | /gateway/httpdns/domains | 获取域名列表 | ADMIN |
| GET | /gateway/httpdns/domains/{id} | 获取域名详情 | ADMIN |
| POST | /gateway/httpdns/domains | 创建域名配置 | SUPER_ADMIN |
| PUT | /gateway/httpdns/domains/{id} | 更新域名配置 | SUPER_ADMIN |
| DELETE | /gateway/httpdns/domains/{id} | 删除域名配置 | SUPER_ADMIN |

#### 3.3.2 服务实例管理 API

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| GET | /gateway/httpdns/instances | 获取实例列表 | ADMIN |
| GET | /gateway/httpdns/instances/{id} | 获取实例详情 | ADMIN |
| POST | /gateway/httpdns/instances | 注册服务实例 | SERVICE |
| PUT | /gateway/httpdns/instances/{id} | 更新服务实例 | SERVICE |
| DELETE | /gateway/httpdns/instances/{id} | 注销服务实例 | SERVICE |
| POST | /gateway/httpdns/instances/{id}/health | 发送心跳 | SERVICE |

#### 3.3.3 解析查询 API

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| GET | /dns/query | 解析域名 | PUBLIC |
| GET | /dns/query/{domain} | 解析指定域名 | PUBLIC |
| GET | /dns/health/{domain} | 获取域名健康状态 | PUBLIC |

---

## 四、数据结构

### 4.1 域名配置实体

```java
public class HttpdnsDomainConfig {
    private Long id;
    private String domain;              // 完整域名
    private String serviceName;        // 服务名称
    private String serviceId;          // 服务ID
    private String routePattern;       // 路由路径模式
    private String healthCheckUrl;      // 健康检查URL
    private Integer healthCheckInterval; // 健康检查间隔(秒)
    private String dnsServers;         // 自定义DNS服务器
    private Integer ttl;               // 缓存TTL(秒)
    private String loadBalanceStrategy; // 负载均衡策略
    private Integer status;            // 状态 0-禁用 1-启用
    private LocalDateTime createdAt;
    private LocalDateTime updatedAt;
    private String createdBy;
    private String updatedBy;
    private Integer deleted;
}
```

### 4.2 服务实例实体

```java
public class HttpdnsServiceInstance {
    private Long id;
    private Long domainId;             // 域名配置ID
    private String serviceName;        // 服务名称
    private String instanceId;         // 实例ID
    private String ip;                 // IP地址
    private Integer port;              // 端口
    private Integer weight;            // 权重
    private String status;             // 状态 HEALTHY/UNHEALTHY/DOWN
    private LocalDateTime lastHealthCheck;      // 最后健康检查时间
    private Integer lastHealthCheckResponse;    // 最后健康检查响应时间(ms)
    private String metadata;           // 元数据 JSON
    private LocalDateTime createdAt;
    private LocalDateTime updatedAt;
}
```

### 4.3 解析结果缓存

```java
public class DnsResolveResult {
    private String domain;             // 域名
    private String ip;                 // 解析到的IP
    private Integer port;              // 端口
    private Long ttl;                  // TTL
    private Long resolveTime;          // 解析时间戳
    private String strategy;           // 使用的负载均衡策略
    private Integer responseTime;      // 响应时间(ms)
}
```

---

## 五、实现计划

### 5.1 阶段一：基础功能（1-2天）

| 任务 | 说明 | 优先级 |
|------|------|--------|
| 数据库表创建 | 创建 httpdns_domain_config 和 httpdns_service_instance 表 | P0 |
| 实体类开发 | 创建 HttpdnsDomainConfig 和 HttpdnsServiceInstance 实体 | P0 |
| 基础服务类 | 创建 HttpdnsService 管理域名和实例 | P0 |
| 缓存服务 | 集成 Redis 缓存解析结果 | P0 |
| 基础 API | 实现域名和实例管理 API | P0 |

### 5.2 阶段二：核心功能（2-3天）

| 任务 | 说明 | 优先级 |
|------|------|--------|
| HttpDNS 解析器 | 实现域名解析核心逻辑 | P0 |
| DNS 查询 | 集成 dnsjava 库查询权威 DNS | P0 |
| 健康检查 | 实现主动探测和心跳检测 | P0 |
| 故障剔除 | 实现不健康节点自动剔除 | P0 |

### 5.3 阶段三：高级功能（1-2天）

| 任务 | 说明 | 优先级 |
|------|------|--------|
| 负载均衡 | 实现多种负载均衡策略 | P0 |
| 地理定位 | 集成 GeoIP2 实现就近访问 | P1 |
| 监控指标 | 集成 Actuator 暴露监控指标 | P1 |
| 配置中心 | 支持动态配置更新 | P1 |

### 5.4 阶段四：高可用（1-2天）

| 任务 | 说明 | 优先级 |
|------|------|--------|
| 集群部署 | 支持多实例集群部署 | P1 |
| 熔断降级 | 集成 Sentinel 实现熔断降级 | P1 |
| 配置同步 | 实现配置和实例信息同步 | P1 |
| 单元测试 | 编写单元测试和集成测试 | P1 |

---

## 六、技术选型

### 6.1 核心技术栈

| 组件 | 技术选型 | 说明 |
|------|---------|------|
| 网关框架 | Spring Cloud Gateway | 成熟的响应式网关 |
| DNS 解析 | dnsjava | 权威 DNS 查询库 |
| 缓存 | Redis + Redisson | 分布式缓存和分布式锁 |
| 健康检查 | Spring Boot Actuator + 自定义 | 健康检查和监控 |
| 熔断降级 | Alibaba Sentinel | 熔断降级和流量控制 |
| 地理定位 | MaxMind GeoIP2 | IP 地理位置库 |

### 6.2 依赖包

```xml
<!-- DNS 解析 -->
<dependency>
    <groupId>dnsjava</groupId>
    <artifactId>dnsjava</artifactId>
    <version>3.6.1</version>
</dependency>

<!-- Redis 缓存 -->
<dependency>
    <groupId>org.redisson</groupId>
    <artifactId>redisson-spring-boot-starter</artifactId>
    <version>3.27.0</version>
</dependency>

<!-- 地理定位 -->
<dependency>
    <groupId>com.maxmind.geoip2</groupId>
    <artifactId>geoip2</artifactId>
    <version>4.2.0</version>
</dependency>

<!-- 熔断降级 -->
<dependency>
    <groupId>com.alibaba.csp</groupId>
    <artifactId>sentinel-spring-boot-starter</artifactId>
    <version>1.8.8</version>
</dependency>
```

---

## 七、配置示例

### 7.1 application.yml 配置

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
    strategies:
      ROUND_ROBIN: 轮询
      RANDOM: 随机
      WEIGHTED: 加权
      LEAST_CONNECTIONS: 最小连接
      LEAST_RESPONSE_TIME: 最小响应时间
  cache:
    enabled: true
    redis:
      enabled: true
      prefix: "httpdns:"
      ttl: 300
```

### 7.2 域名配置示例

```json
{
  "domain": "api.products.xxx.com",
  "serviceName": "elr-product",
  "serviceId": "product-service",
  "routePattern": "/api/products/**",
  "healthCheckUrl": "/health",
  "healthCheckInterval": 30,
  "ttl": 300,
  "loadBalanceStrategy": "ROUND_ROBIN",
  "status": 1
}
```

---

## 八、调用示例

### 8.1 调用对象访问方式

```
调用对象:
  请求: GET https://api.products.xxx.com/products/123
  Headers:
    Host: api.products.xxx.com
    Authorization: Bearer xxx

网关解析:
  域名: api.products.xxx.com
  解析结果: 192.168.1.10:8081
  路由: /products/123 -> http://192.168.1.10:8081/api/products/123

微服务响应:
  返回产品数据
```

### 8.2 管理 API 调用

```bash
# 创建域名配置
curl -X POST http://localhost:8080/gateway/httpdns/domains \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer xxx" \
  -d '{
    "domain": "api.products.xxx.com",
    "serviceName": "elr-product",
    "serviceId": "product-service",
    "routePattern": "/api/products/**",
    "healthCheckUrl": "/health",
    "healthCheckInterval": 30,
    "ttl": 300,
    "loadBalanceStrategy": "ROUND_ROBIN"
  }'

# 注册服务实例
curl -X POST http://localhost:8080/gateway/httpdns/instances \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer xxx" \
  -d '{
    "domain": "api.products.xxx.com",
    "serviceName": "elr-product",
    "instanceId": "product-instance-1",
    "ip": "192.168.1.10",
    "port": 8081,
    "weight": 100
  }'

# 发送心跳
curl -X POST http://localhost:8080/gateway/httpdns/instances/product-instance-1/health \
  -H "Authorization: Bearer xxx"

# 解析域名
curl http://localhost:8080/dns/query/api.products.xxx.com
```

---

## 九、监控指标

### 9.1 Actuator 端点

| 端点 | 说明 |
|------|------|
| /actuator/health | 健康状态 |
| /actuator/metrics/httpdns.resolves | 解析请求统计 |
| /actuator/metrics/httpdns.cache.hits | 缓存命中统计 |
| /actuator/metrics/httpdns.health.checks | 健康检查统计 |
| /actuator/metrics/httpdns.instances | 实例数量统计 |

### 9.2 自定义指标

| 指标 | 类型 | 说明 |
|------|------|------|
| httpdns_resolves_total | Counter | 解析请求总数 |
| httpdns_resolve_duration_seconds | Histogram | 解析耗时分布 |
| httpdns_cache_hits_total | Counter | 缓存命中总数 |
| httpdns_cache_misses_total | Counter | 缓存未命中总数 |
| httpdns_health_check_duration_seconds | Histogram | 健康检查耗时 |
| httpdns_instances_healthy | Gauge | 健康实例数量 |
| httpdns_instances_unhealthy | Gauge | 不健康实例数量 |

---

## 十、风险与注意事项

### 10.1 风险识别

| 风险 | 影响 | 概率 | 应对措施 |
|------|------|------|---------|
| DNS 服务不可用 | 高 | 低 | 本地缓存 + 多 DNS 服务器 |
| Redis 不可用 | 中 | 低 | 本地缓存降级 |
| 健康检查风暴 | 中 | 中 | 限制检查频率 + 熔断 |
| 缓存一致性问题 | 中 | 中 | 缓存过期 + 主动刷新 |

### 10.2 注意事项

1. **安全性**
   - 域名配置需要管理员权限
   - 服务实例注册需要认证
   - 敏感信息加密存储

2. **性能**
   - 合理设置缓存 TTL
   - 控制健康检查频率
   - 限制并发解析数量

3. **可用性**
   - 启用本地缓存降级
   - 配置多 DNS 服务器
   - 实现熔断降级机制

---

## 十一、文档更新记录

| 版本 | 日期 | 更新内容 | 更新人 |
|------|------|---------|--------|
| V1.0 | 2026-04-24 | 初始版本 | 陈晓岚 |

---

**文档状态**：待审核
**审核人**：管理员（碳基伙伴）