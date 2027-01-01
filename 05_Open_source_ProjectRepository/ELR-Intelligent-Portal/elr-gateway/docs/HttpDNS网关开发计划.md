# HttpDNS 网关开发计划

## 文档信息
- **项目名称**：ELR API 网关 - HttpDNS 网关功能
- **文档版本**：V1.0
- **编写日期**：2026-04-24
- **编写人**：陈晓岚（硅基伙伴）
- **审核人**：管理员（碳基伙伴）

---

## 一、项目现状分析

### 1.1 已具备的能力

#### 1.1.1 服务注册与发现
| 能力 | 说明 | 可复用度 |
|------|------|---------|
| LightweightServiceRegistry | 轻量级服务注册机制 | ⭐⭐⭐⭐⭐ 高复用 |
| LocalServiceInstancePersistence | 本地服务实例持久化 | ⭐⭐⭐⭐⭐ 高复用 |
| ServiceRegistry 接口 | 服务注册标准接口 | ⭐⭐⭐⭐⭐ 高复用 |
| RegistryFactory | 注册工厂（支持Nacos/本地） | ⭐⭐⭐⭐⭐ 高复用 |
| GatewayServiceInstance 实体 | 服务实例数据模型 | ⭐⭐⭐⭐⭐ 高复用 |

#### 1.1.2 路由与转发
| 能力 | 说明 | 可复用度 |
|------|------|---------|
| DynamicRouteService | 动态路由服务 | ⭐⭐⭐⭐⭐ 高复用 |
| GatewayRouteEntity | 路由配置实体 | ⭐⭐⭐⭐ 中等复用 |
| LocalRoutePersistence | 本地路由持久化 | ⭐⭐⭐⭐⭐ 高复用 |
| ElrRouterConfig | 路由配置类 | ⭐⭐⭐⭐⭐ 高复用 |

#### 1.1.3 健康检查
| 能力 | 说明 | 可复用度 |
|------|------|---------|
| HealthCheckService | 健康检查服务 | ⭐⭐⭐⭐⭐ 高复用 |
| HealthChecker | 健康检查执行器 | ⭐⭐⭐⭐⭐ 高复用 |
| GatewayHealthHistory | 健康检查历史 | ⭐⭐⭐⭐⭐ 高复用 |

#### 1.1.4 数据管理
| 能力 | 说明 | 可复用度 |
|------|------|---------|
| DatabaseManager | 数据库管理 | ⭐⭐⭐⭐⭐ 高复用 |
| GatewayService 实体 | 微服务数据模型 | ⭐⭐⭐⭐⭐ 高复用 |

### 1.2 需要新增的能力

#### 1.2.1 核心功能
| 能力 | 说明 | 优先级 |
|------|------|--------|
| HttpDNS 解析器 | 域名解析核心逻辑 | P0 |
| 域名路由配置 | 域名与服务的映射 | P0 |
| 域名配置表 | httpdns_domain_config | P0 |
| 服务实例扩展 | httpdns_service_instance | P0 |
| DNS 查询功能 | dnsjava 集成 | P0 |
| Redis 缓存 | 解析结果缓存 | P1 |
| 负载均衡策略 | 多种均衡算法 | P1 |

#### 1.2.2 高级功能
| 能力 | 说明 | 优先级 |
|------|------|--------|
| 地理定位 | GeoIP2 集成 | P2 |
| 熔断降级 | Sentinel 集成 | P2 |
| 监控指标 | Actuator 增强 | P2 |

---

## 二、复用现有代码的优势

### 2.1 架构优势

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        现有架构可复用部分                                 │
└─────────────────────────────────────────────────────────────────────────┘

                          ┌───────────────────┐
                          │  GatewayApplication │
                          └─────────┬─────────┘
                                    │
          ┌─────────────────────────┼─────────────────────────┐
          │                         │                         │
          ▼                         ▼                         ▼
┌───────────────────┐   ┌───────────────────┐   ┌───────────────────┐
│ RegistryFactory    │   │ DynamicRouteService│   │ HealthCheckService│
│ (服务注册工厂)     │   │ (动态路由)        │   │ (健康检查)        │
│                   │   │                   │   │                   │
│ - Nacos模式      │   │ - 路由加载        │   │ - 定时检查       │
│ - 本地模式        │   │ - 路由刷新        │   │ - 状态更新       │
│ ✅ 可直接复用     │   │ ✅ 需扩展域名解析 │   │ ✅ 需扩展HttpDNS │
└───────────────────┘   └───────────────────┘   └───────────────────┘
          │                         │                         │
          └─────────────────────────┼─────────────────────────┘
                                    │
                                    ▼
                          ┌───────────────────┐
                          │DatabaseManager    │
                          │(数据库管理)        │
                          │                   │
                          │ - SQLite本地     │
                          │ - 路由表          │
                          │ - 服务实例表      │
                          │ ✅ 需新增HttpDNS表│
                          └───────────────────┘
```

### 2.2 复用策略

#### 2.2.1 服务注册复用
- **现有**：`LightweightServiceRegistry` 管理服务实例注册/注销
- **复用**：扩展支持 HttpDNS 服务实例管理
- **优势**：心跳检测、健康检查机制可直接复用

#### 2.2.2 路由转发复用
- **现有**：`DynamicRouteService` 管理路由配置
- **复用**：扩展支持基于域名的路由解析
- **优势**：路径匹配、过滤器链可直接复用

#### 2.2.3 健康检查复用
- **现有**：`HealthCheckService` 执行定时健康检查
- **复用**：扩展 HttpDNS 服务实例健康检查
- **优势**：检查逻辑、状态更新可直接复用

---

## 三、开发计划

### 3.1 阶段一：数据库与实体类（0.5天）

#### 任务清单
| 任务 | 说明 | 依赖 | 工时 |
|------|------|------|------|
| 创建 httpdns_domain_config 表 | 域名配置表 | 无 | 1h |
| 创建 httpdns_service_instance 表 | 服务实例表 | 域名配置表 | 1h |
| 创建 HttpdnsDomainConfig 实体 | 域名配置实体 | 数据库表 | 1h |
| 创建 HttpdnsServiceInstance 实体 | 服务实例实体 | 数据库表 | 1h |
| 扩展 GatewayServiceInstance | 兼容 HttpDNS 实例 | 实体类 | 1h |

#### 详细设计

**域名配置表**：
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

**服务实例表**：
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

### 3.2 阶段二：核心服务类（1.5天）

#### 任务清单
| 任务 | 说明 | 依赖 | 工时 |
|------|------|------|------|
| 创建 HttpdnsService | HttpDNS 服务管理 | 实体类 | 2h |
| 创建 HttpdnsResolver | 域名解析器 | HttpdnsService | 3h |
| 创建 DnsCacheService | DNS 缓存服务 | Redis 集成 | 2h |
| 创建 LoadBalancer | 负载均衡器 | HttpdnsResolver | 2h |
| 创建 HttpdnsHealthChecker | HttpDNS 健康检查 | HealthCheckService | 2h |

#### 详细设计

**HttpdnsResolver 域名解析器**：
```java
public class HttpdnsResolver {
    // 核心方法
    public DnsResolveResult resolve(String domain) {
        // 1. 检查本地缓存
        // 2. 检查 Redis 缓存
        // 3. 查询权威 DNS
        // 4. 执行健康检查
        // 5. 应用负载均衡策略
        // 6. 缓存结果
        // 7. 返回解析结果
    }

    // 负载均衡策略
    public String selectInstance(List<HttpdnsServiceInstance> instances, String strategy) {
        // ROUND_ROBIN: 轮询
        // RANDOM: 随机
        // WEIGHTED: 加权
        // LEAST_CONNECTIONS: 最小连接
        // LEAST_RESPONSE_TIME: 最小响应时间
    }
}
```

### 3.3 阶段三：控制器与API（0.5天）

#### 任务清单
| 任务 | 说明 | 依赖 | 工时 |
|------|------|------|------|
| 创建 HttpdnsDomainController | 域名管理 API | HttpdnsService | 1h |
| 创建 HttpdnsInstanceController | 实例管理 API | HttpdnsService | 1h |
| 创建 DnsQueryController | 解析查询 API | HttpdnsResolver | 1h |
| 配置路由规则 | 接入 HttpDNS 路由 | 控制器 | 1h |

### 3.4 阶段四：缓存与配置（0.5天）

#### 任务清单
| 任务 | 说明 | 依赖 | 工时 |
|------|------|------|------|
| 集成 Redis 缓存 | Redisson 集成 | pom.xml | 1h |
| 创建 HttpdnsConfig | HttpDNS 配置类 | application.yml | 1h |
| 配置 application.yml | HttpDNS 配置项 | HttpdnsConfig | 1h |
| 实现本地缓存降级 | 缓存失败降级 | Redis 集成 | 1h |

### 3.5 阶段五：集成与测试（1天）

#### 任务清单
| 任务 | 说明 | 依赖 | 工时 |
|------|------|------|------|
| 集成动态路由 | HttpDNS 路由集成 | 路由配置 | 2h |
| 单元测试 | 核心功能测试 | 服务类 | 2h |
| 集成测试 | 端到端测试 | 单元测试 | 2h |
| 性能测试 | 并发测试 | 集成测试 | 2h |

### 3.6 阶段六：文档与部署（0.5天）

#### 任务清单
| 任务 | 说明 | 依赖 | 工时 |
|------|------|------|------|
| 更新 README | 功能说明 | 集成测试 | 1h |
| API 文档 | 接口文档 | 控制器 | 1h |
| 部署文档 | 部署说明 | README | 1h |
| 更新数据库脚本 | SQL 脚本 | 数据库表 | 1h |

---

## 四、技术实现细节

### 4.1 核心类设计

#### 4.1.1 HttpdnsResolver

```java
@Service
public class HttpdnsResolver {

    private final HttpdnsService httpdnsService;
    private final DnsCacheService dnsCacheService;
    private final LoadBalancer loadBalancer;

    /**
     * 解析域名
     */
    public DnsResolveResult resolve(String domain) {
        // 1. 检查缓存
        DnsResolveResult cached = dnsCacheService.getFromCache(domain);
        if (cached != null && !cached.isExpired()) {
            return cached;
        }

        // 2. 查询数据库获取域名配置
        HttpdnsDomainConfig domainConfig = httpdnsService.getDomainConfig(domain);
        if (domainConfig == null) {
            return null;
        }

        // 3. 获取健康的服务实例
        List<HttpdnsServiceInstance> healthyInstances =
            httpdnsService.getHealthyInstances(domainConfig.getId());

        if (healthyInstances.isEmpty()) {
            return null;
        }

        // 4. 应用负载均衡策略
        HttpdnsServiceInstance selectedInstance =
            loadBalancer.select(healthyInstances, domainConfig.getLoadBalanceStrategy());

        // 5. 构建解析结果
        DnsResolveResult result = DnsResolveResult.builder()
            .domain(domain)
            .ip(selectedInstance.getIp())
            .port(selectedInstance.getPort())
            .ttl(domainConfig.getTtl())
            .resolveTime(System.currentTimeMillis())
            .strategy(domainConfig.getLoadBalanceStrategy())
            .build();

        // 6. 缓存结果
        dnsCacheService.cacheResult(domain, result);

        return result;
    }
}
```

#### 4.1.2 LoadBalancer

```java
@Component
public class LoadBalancer {

    /**
     * 选择服务实例
     */
    public HttpdnsServiceInstance select(
            List<HttpdnsServiceInstance> instances,
            String strategy) {

        return switch (strategy) {
            case "ROUND_ROBIN" -> roundRobin(instances);
            case "RANDOM" -> random(instances);
            case "WEIGHTED" -> weighted(instances);
            case "LEAST_CONNECTIONS" -> leastConnections(instances);
            case "LEAST_RESPONSE_TIME" -> leastResponseTime(instances);
            default -> roundRobin(instances);
        };
    }

    private HttpdnsServiceInstance roundRobin(List<HttpdnsServiceInstance> instances) {
        // 轮询策略实现
    }

    private HttpdnsServiceInstance random(List<HttpdnsServiceInstance> instances) {
        // 随机策略实现
    }

    private HttpdnsServiceInstance weighted(List<HttpdnsServiceInstance> instances) {
        // 加权策略实现
    }

    private HttpdnsServiceInstance leastConnections(List<HttpdnsServiceInstance> instances) {
        // 最小连接策略实现
    }

    private HttpdnsServiceInstance leastResponseTime(List<HttpdnsServiceInstance> instances) {
        // 最小响应时间策略实现
    }
}
```

#### 4.1.3 DnsCacheService

```java
@Service
public class DnsCacheService {

    private final RedissonClient redissonClient;

    private static final String CACHE_PREFIX = "httpdns:";
    private static final long DEFAULT_TTL = 300;

    /**
     * 从缓存获取
     */
    public DnsResolveResult getFromCache(String domain) {
        RBucket<DnsResolveResult> bucket = redissonClient.getBucket(CACHE_PREFIX + domain);
        return bucket.get();
    }

    /**
     * 缓存结果
     */
    public void cacheResult(String domain, DnsResolveResult result) {
        RBucket<DnsResolveResult> bucket = redissonClient.getBucket(CACHE_PREFIX + domain);
        bucket.set(result, Duration.ofSeconds(result.getTtl()));
    }

    /**
     * 删除缓存
     */
    public void invalidate(String domain) {
        redissonClient.getBucket(CACHE_PREFIX + domain).delete();
    }
}
```

### 4.2 路由集成设计

#### 4.2.1 HttpdnsRouteLocator

```java
@Component
public class HttpdnsRouteLocator implements RouteLocator {

    private final HttpdnsResolver httpdnsResolver;
    private final ApplicationEventPublisher publisher;

    @Override
    public Flux<Route> getRoutes() {
        return Flux.fromIterable(httpdnsService.getAllDomainConfigs())
            .filter(config -> config.getStatus() == 1)
            .map(config -> {
                String domain = config.getDomain();
                String routePattern = config.getRoutePattern();

                return Route.builder()
                    .id("httpdns-" + domain)
                    .uri("http://" + domain)  // 动态 URI
                    .predicate(exchange -> {
                        String host = exchange.getRequest().getHeaders().getFirst("Host");
                        return domain.equalsIgnoreCase(host);
                    })
                    .filters(filters -> {
                        filters.filter((exchange, chain) -> {
                            // 解析域名获取真实地址
                            DnsResolveResult result = httpdnsResolver.resolve(domain);
                            if (result == null) {
                                exchange.getResponse().setStatusCode(HttpStatus.SERVICE_UNAVAILABLE);
                                return exchange.getResponse().setComplete();
                            }

                            // 修改请求 URI
                            String realUri = String.format("http://%s:%d",
                                result.getIp(), result.getPort());
                            exchange.getAttributes().put("httpdns.realUri", realUri);

                            return chain.filter(exchange);
                        });
                    })
                    .build();
            });
    }
}
```

---

## 五、开发优先级

### 5.1 第一优先级（P0）

| 任务 | 说明 | 风险 |
|------|------|------|
| 数据库表创建 | httpdns_domain_config 和 httpdns_service_instance | 低 |
| 实体类开发 | HttpdnsDomainConfig 和 HttpdnsServiceInstance | 低 |
| HttpdnsService | 基础服务管理 | 低 |
| HttpdnsResolver | 域名解析核心 | 中 |
| 控制器开发 | 域名和实例管理 API | 低 |

### 5.2 第二优先级（P1）

| 任务 | 说明 | 风险 |
|------|------|------|
| Redis 缓存 | 解析结果缓存 | 中 |
| 负载均衡 | 多种均衡策略 | 低 |
| 健康检查 | HttpDNS 实例健康检查 | 低 |
| 路由集成 | HttpDNS 路由接入 | 中 |

### 5.3 第三优先级（P2）

| 任务 | 说明 | 风险 |
|------|------|------|
| 地理定位 | GeoIP2 集成 | 中 |
| 熔断降级 | Sentinel 集成 | 中 |
| 监控指标 | Actuator 增强 | 低 |
| 文档完善 | API 和部署文档 | 低 |

---

## 六、预计工时

| 阶段 | 任务 | 预计工时 |
|------|------|---------|
| 阶段一 | 数据库与实体类 | 0.5天 |
| 阶段二 | 核心服务类 | 1.5天 |
| 阶段三 | 控制器与API | 0.5天 |
| 阶段四 | 缓存与配置 | 0.5天 |
| 阶段五 | 集成与测试 | 1天 |
| 阶段六 | 文档与部署 | 0.5天 |
| **总计** | | **4.5天** |

---

## 七、风险评估

| 风险 | 影响 | 概率 | 应对措施 |
|------|------|------|---------|
| Redis 不可用 | 中 | 低 | 本地缓存降级 |
| DNS 查询失败 | 高 | 中 | 多 DNS 服务器 + 重试 |
| 健康检查风暴 | 中 | 中 | 限制频率 + 熔断 |
| 缓存一致性 | 中 | 中 | TTL + 主动刷新 |

---

## 八、文档更新记录

| 版本 | 日期 | 更新内容 | 更新人 |
|------|------|---------|--------|
| V1.0 | 2026-04-24 | 初始版本 | 陈晓岚 |

---

**文档状态**：待审核
**审核人**：管理员（碳基伙伴）