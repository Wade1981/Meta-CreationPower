# ELR API 网关 - 服务注册方案

## 一、背景

当不使用 Nacos 等外部服务注册中心时，我们需要在网关内部实现服务注册与发现功能。同时，为了提高灵活性，我们可以检测是否部署了 Nacos，让管理员可以选择使用 Nacos 或轻量级方案。

## 二、核心架构

```
┌─────────────────────────────────────────────────────────┐
│                      【网关】                            │
│  ┌────────────┐  ┌────────────┐  ┌────────────┐        │
│  │ 服务注册表  │  │ 调用对象表  │  │ 路由配置表  │        │
│  │ (内存 + 持久化) │  │ (内存 + 持久化) │  │ (数据库)   │        │
│  └────────────┘  └────────────┘  └────────────┘        │
└─────────────────────────────────────────────────────────┘
          ↑                    ↑                    ↑
          │ 注册              │ 注册              │ 配置
┌─────────┼──────────┐  ┌─────┼──────────┐  ┌────┼──────────┐
│         │          │  │     │          │  │    │          │
↓         ↓          ↓  ↓     ↓          ↓  ↓    ↓          ↓
微服务集群         ELR小程序     管理员管理端
(黑盒子)             (黑盒子)          (配置路由)
```

## 三、Nacos 检测与选择机制

### 3.1 Nacos 检测功能

**实现逻辑**：
1. 网关启动时尝试连接 Nacos 服务
2. 检测 Nacos 是否可用
3. 在管理端显示检测结果
4. 提供选择界面让管理员选择服务注册方案

**检测代码**：

```java
@Component
public class NacosDetector {
    private boolean nacosAvailable = false;
    private String nacosUrl;
    
    @PostConstruct
    public void detect() {
        // 尝试连接 Nacos
        try {
            // 默认检测地址
            String[] nacosUrls = {
                "http://localhost:8848",
                "http://127.0.0.1:8848",
                "http://nacos:8848"
            };
            
            for (String url : nacosUrls) {
                if (checkNacos(url)) {
                    nacosAvailable = true;
                    nacosUrl = url;
                    break;
                }
            }
        } catch (Exception e) {
            nacosAvailable = false;
        }
    }
    
    private boolean checkNacos(String url) {
        try {
            RestTemplate restTemplate = new RestTemplate();
            ResponseEntity<String> response = restTemplate.getForEntity(
                url + "/nacos/v1/ns/instance/list?serviceName=test", 
                String.class
            );
            return response.getStatusCode().is2xxSuccessful();
        } catch (Exception e) {
            return false;
        }
    }
    
    public boolean isNacosAvailable() {
        return nacosAvailable;
    }
    
    public String getNacosUrl() {
        return nacosUrl;
    }
}
```

### 3.2 管理端选择界面

**界面设计**：

| 检测结果 | 选择选项 | 说明 |
|----------|----------|------|
| Nacos 可用 | 使用 Nacos | 功能丰富，适合大规模系统 |
| Nacos 可用 | 使用轻量级方案 | 部署简单，适合中小规模系统 |
| Nacos 不可用 | 使用轻量级方案 | 自动选择 |

**配置存储**：

```sql
-- 存储服务注册配置
CREATE TABLE gateway_registry_config (
    id VARCHAR(36) PRIMARY KEY,
    registry_type VARCHAR(20) NOT NULL, -- NACOS / LIGHTWEIGHT
    nacos_url VARCHAR(255),
    enabled BOOLEAN DEFAULT TRUE,
    create_time TIMESTAMP,
    update_time TIMESTAMP
);
```

### 3.3 动态切换机制

**实现逻辑**：
1. 管理员在管理端选择服务注册方案
2. 网关根据选择的方案初始化相应的服务注册表
3. 支持运行时切换（需要重启网关）

**代码实现**：

```java
@Service
public class RegistryFactory {
    private final NacosDetector nacosDetector;
    private ServiceRegistry serviceRegistry;
    
    @Autowired
    public RegistryFactory(NacosDetector nacosDetector) {
        this.nacosDetector = nacosDetector;
        initRegistry();
    }
    
    public void initRegistry() {
        // 从数据库读取配置
        RegistryConfig config = getRegistryConfig();
        
        if ("NACOS".equals(config.getRegistryType()) && nacosDetector.isNacosAvailable()) {
            // 使用 Nacos
            serviceRegistry = new NacosServiceRegistry(config.getNacosUrl());
        } else {
            // 使用轻量级方案
            serviceRegistry = new LightweightServiceRegistry();
        }
    }
    
    public ServiceRegistry getServiceRegistry() {
        return serviceRegistry;
    }
    
    public void switchRegistry(String registryType, String nacosUrl) {
        // 切换服务注册方案
        // 省略实现细节
    }
}
```

## 四、技术方案

### 1. 服务注册API

#### 1.1 服务注册端点

**请求**：
```http
POST /api/register/service
Content-Type: application/json

{
  "serviceName": "elr-user",
  "serviceId": "user-123",
  "ip": "192.168.1.101",
  "port": 8081,
  "healthCheckUrl": "/health",
  "metadata": {
    "version": "1.0",
    "env": "prod"
  }
}
```

**响应**：
```json
{
  "success": true,
  "message": "服务注册成功",
  "data": {
    "serviceId": "user-123",
    "serviceName": "elr-user",
    "registerTime": "2026-04-21T10:00:00Z"
  }
}
```

#### 1.2 服务心跳端点

**请求**：
```http
POST /api/register/heartbeat
Content-Type: application/json

{
  "serviceId": "user-123",
  "serviceName": "elr-user"
}
```

**响应**：
```json
{
  "success": true,
  "message": "心跳成功",
  "data": {
    "serviceId": "user-123",
    "lastHeartbeat": "2026-04-21T10:00:30Z"
  }
}
```

#### 1.3 服务注销端点

**请求**：
```http
DELETE /api/register/service/{serviceId}
```

**响应**：
```json
{
  "success": true,
  "message": "服务注销成功"
}
```

### 2. 调用对象注册API

#### 2.1 调用对象注册端点

**请求**：
```http
POST /api/register/client
Content-Type: application/json

{
  "clientName": "elrsya-miniprogram",
  "clientId": "mp-456",
  "clientSecret": "secret-key",
  "authMode": "SIMPLE_TOKEN",
  "allowedRoutes": ["route-user", "route-order"]
}
```

**响应**：
```json
{
  "success": true,
  "message": "调用对象注册成功",
  "data": {
    "clientId": "mp-456",
    "clientName": "elrsya-miniprogram",
    "registerTime": "2026-04-21T10:00:00Z"
  }
}
```

### 3. 网关内部实现

#### 3.1 服务实例类

```java
public class ServiceInstance {
    private String serviceId;
    private String serviceName;
    private String ip;
    private int port;
    private String healthCheckUrl;
    private Map<String, String> metadata;
    private long lastHeartbeat;
    private boolean healthy;
    private long registerTime;
    // getters/setters
}
```

#### 3.2 服务注册管理

```java
@Service
public class ServiceRegistry {
    private final ConcurrentHashMap<String, List<ServiceInstance>> serviceMap = new ConcurrentHashMap<>();
    private final AtomicInteger nextIndex = new AtomicInteger(0);
    
    // 注册服务
    public void register(ServiceInstance instance) {
        serviceMap.computeIfAbsent(instance.getServiceName(), k -> new CopyOnWriteArrayList<>())
                .add(instance);
    }
    
    // 心跳更新
    public void heartbeat(String serviceId, String serviceName) {
        List<ServiceInstance> instances = serviceMap.get(serviceName);
        if (instances != null) {
            for (ServiceInstance instance : instances) {
                if (serviceId.equals(instance.getServiceId())) {
                    instance.setLastHeartbeat(System.currentTimeMillis());
                    break;
                }
            }
        }
    }
    
    // 获取服务实例
    public List<ServiceInstance> getInstances(String serviceName) {
        return serviceMap.getOrDefault(serviceName, Collections.emptyList());
    }
    
    // 负载均衡选择实例
    public ServiceInstance selectInstance(String serviceName) {
        List<ServiceInstance> instances = getInstances(serviceName);
        List<ServiceInstance> healthyInstances = instances.stream()
                .filter(ServiceInstance::isHealthy)
                .collect(Collectors.toList());
        
        if (healthyInstances.isEmpty()) {
            throw new RuntimeException("No healthy instances for service: " + serviceName);
        }
        
        // 轮询策略
        return healthyInstances.get(nextIndex.getAndIncrement() % healthyInstances.size());
    }
    
    // 注销服务
    public void unregister(String serviceId, String serviceName) {
        List<ServiceInstance> instances = serviceMap.get(serviceName);
        if (instances != null) {
            instances.removeIf(instance -> serviceId.equals(instance.getServiceId()));
        }
    }
}
```

#### 3.3 健康检查

```java
@Component
public class HealthChecker {
    private final ServiceRegistry serviceRegistry;
    private final RestTemplate restTemplate;
    
    @Autowired
    public HealthChecker(ServiceRegistry serviceRegistry, RestTemplate restTemplate) {
        this.serviceRegistry = serviceRegistry;
        this.restTemplate = restTemplate;
    }
    
    @Scheduled(fixedRate = 30000) // 30秒检查一次
    public void healthCheck() {
        // 遍历所有服务实例进行健康检查
        // 省略实现细节
    }
    
    private boolean checkHealth(ServiceInstance instance) {
        try {
            String url = "http://" + instance.getIp() + ":" + instance.getPort() + instance.getHealthCheckUrl();
            ResponseEntity<String> response = restTemplate.getForEntity(url, String.class);
            return response.getStatusCode().is2xxSuccessful();
        } catch (Exception e) {
            return false;
        }
    }
}
```

#### 3.4 数据持久化

```java
@Component
public class ServiceRegistryPersistence {
    private final ServiceRegistry serviceRegistry;
    private final String persistenceFile = "service-registry.json";
    
    @Autowired
    public ServiceRegistryPersistence(ServiceRegistry serviceRegistry) {
        this.serviceRegistry = serviceRegistry;
        loadFromFile();
    }
    
    @Scheduled(fixedRate = 60000) // 1分钟持久化一次
    public void persistToFile() {
        // 将服务注册表写入文件
        // 省略实现细节
    }
    
    private void loadFromFile() {
        // 从文件加载服务注册表
        // 省略实现细节
    }
}
```

### 4. 路由配置

#### 4.1 数据库表扩展

```sql
-- 扩展路由表，添加服务名字段
ALTER TABLE gateway_routes ADD COLUMN service_name VARCHAR(100);
```

#### 4.2 路由解析

```java
public class ServiceRouteLocator {
    private final ServiceRegistry serviceRegistry;
    
    @Autowired
    public ServiceRouteLocator(ServiceRegistry serviceRegistry) {
        this.serviceRegistry = serviceRegistry;
    }
    
    public URI resolveServiceUri(String serviceName) {
        ServiceInstance instance = serviceRegistry.selectInstance(serviceName);
        if (instance == null) {
            throw new RuntimeException("No available instance for service: " + serviceName);
        }
        return URI.create("http://" + instance.getIp() + ":" + instance.getPort());
    }
}
```

## 五、管理界面扩展

### 5.1 服务注册方案选择页面

**功能**：
- 显示 Nacos 检测结果
- 选择服务注册方案（Nacos 或轻量级）
- 配置 Nacos 连接信息
- 保存配置并重启网关

**界面示例**：

| 项目 | 内容 |
|------|------|
| Nacos 检测 | ✅ 可用（http://localhost:8848） |
| 注册方案 | ◉ Nacos ◉ 轻量级 |
| Nacos 地址 | [ http://localhost:8848 ] |
| 操作 | 保存配置 |

### 5.2 服务管理页面

**功能**：
- 查看已注册服务列表
- 手动注册/注销服务
- 查看服务健康状态
- 配置服务权重
- 查看服务实例详情

**界面示例**：

| 服务名 | 实例数 | 健康实例 | 状态 | 操作 |
|--------|--------|----------|------|------|
| elr-user | 3 | 2 | 警告 | 查看/编辑 |
| elr-order | 2 | 2 | 健康 | 查看/编辑 |

### 5.3 调用对象管理页面

**功能**：
- 查看已注册调用对象
- 手动注册/注销调用对象
- 配置调用对象权限
- 生成/重置密钥
- 查看调用对象详情

**界面示例**：

| 调用对象名 | 认证模式 | 状态 | 操作 |
|------------|----------|------|------|
| elrsya-miniprogram | SIMPLE_TOKEN | 启用 | 编辑/删除 |
| test-client | SIGNATURE | 启用 | 编辑/删除 |

## 六、部署与使用

### 6.1 微服务接入

**步骤**：
1. 微服务启动时调用注册API
2. 定期发送心跳
3. 关闭时调用注销API

**示例代码**：

```java
@Component
public class ServiceRegistrar {
    private final RestTemplate restTemplate;
    private final String gatewayUrl = "http://localhost:8080";
    private String serviceId;
    
    @PostConstruct
    public void register() {
        // 注册服务
        Map<String, Object> request = new HashMap<>();
        request.put("serviceName", "elr-user");
        request.put("serviceId", UUID.randomUUID().toString());
        request.put("ip", getLocalIp());
        request.put("port", 8081);
        request.put("healthCheckUrl", "/health");
        
        ResponseEntity<Map> response = restTemplate.postForEntity(
            gatewayUrl + "/api/register/service",
            request,
            Map.class
        );
        
        Map<String, Object> data = (Map<String, Object>) response.getBody().get("data");
        serviceId = (String) data.get("serviceId");
    }
    
    @Scheduled(fixedRate = 15000) // 15秒发送一次心跳
    public void sendHeartbeat() {
        Map<String, Object> request = new HashMap<>();
        request.put("serviceId", serviceId);
        request.put("serviceName", "elr-user");
        
        restTemplate.postForEntity(
            gatewayUrl + "/api/register/heartbeat",
            request,
            Map.class
        );
    }
    
    @PreDestroy
    public void unregister() {
        restTemplate.delete(gatewayUrl + "/api/register/service/" + serviceId);
    }
}
```

### 6.2 小程序接入

**步骤**：
1. 在管理端注册调用对象
2. 获取 clientId 和 clientSecret
3. 小程序携带认证信息访问网关

**示例代码**：

```javascript
// 小程序调用示例
const API_BASE = 'http://api.elr.com:8080';
const CLIENT_ID = 'mp-456';
const CLIENT_SECRET = 'secret-key';

// 生成签名
function generateSignature() {
  const timestamp = Date.now();
  const nonce = Math.random().toString(36).substr(2, 9);
  const signature = md5(CLIENT_ID + timestamp + nonce + CLIENT_SECRET);
  return { timestamp, nonce, signature };
}

// 调用API
wx.request({
  url: `${API_BASE}/api/user/profile`,
  header: {
    'X-Client-Id': CLIENT_ID,
    'X-Timestamp': signature.timestamp,
    'X-Nonce': signature.nonce,
    'X-Signature': signature.signature
  },
  success: (res) => {
    console.log(res.data);
  }
});
```

## 七、优势与局限性

### 7.1 优势

1. **灵活性** - 可根据环境选择合适的服务注册方案
2. **无外部依赖** - 不依赖 Nacos 等外部服务
3. **轻量级** - 内置在网关中，部署简单
4. **定制化** - 完全控制注册和发现逻辑
5. **实时性** - 服务状态实时更新
6. **安全可控** - 所有注册都经过网关验证
7. **成本低** - 无需额外的服务器资源

### 7.2 局限性

1. **规模限制** - 轻量级方案适合中小规模系统（<100 实例）
2. **可靠性** - 单节点网关存在单点故障
3. **功能有限** - 轻量级方案缺乏 Nacos 的高级功能
4. **扩展性** - 集群部署需要额外开发

## 八、适用场景

- **中小规模系统** - 服务实例数量在 100 以内
- **快速部署** - 不想部署额外的注册中心
- **定制需求** - 需要特殊的注册和发现逻辑
- **资源受限** - 服务器资源有限，不想运行多个服务
- **开发环境** - 快速搭建开发测试环境
- **混合环境** - 既有 Nacos 又需要轻量级方案的场景

## 九、与 Nacos 对比

| 特性 | 轻量级方案 | Nacos |
|------|----------|-------|
| **部署复杂度** | 低（内置） | 中（独立服务） |
| **功能完整性** | 中（核心功能） | 高（完整生态） |
| **扩展性** | 中（需要自定义） | 高（插件化） |
| **可靠性** | 中（单节点） | 高（集群） |
| **适用规模** | 中小规模 | 大规模 |
| **开发成本** | 低（内置实现） | 无（直接使用） |
| **维护成本** | 中（自行维护） | 低（成熟方案） |

## 十、开发计划

| 阶段 | 功能 | 时间 |
|------|------|------|
| 第一阶段 | Nacos 检测功能 | 1周 |
| 第二阶段 | 服务注册API + 注册表 | 2周 |
| 第三阶段 | 调用对象注册API | 1周 |
| 第四阶段 | 健康检查 + 负载均衡 | 2周 |
| 第五阶段 | 管理界面扩展 | 2周 |
| 第六阶段 | 数据持久化 | 1周 |
| 第七阶段 | 测试与优化 | 1周 |

## 十一、结论

本方案提供了一种灵活的服务注册与发现机制，通过检测 Nacos 是否可用，让管理员可以选择使用 Nacos 或轻量级方案。

对于不使用 Nacos 的场景，网关内置服务注册中心是一个轻量级、可行的解决方案。它通过简单的 API 实现服务和调用对象的注册与管理，无需外部依赖，适合中小规模系统和快速部署场景。

虽然轻量级方案功能上不如 Nacos 丰富，但对于大多数中小规模应用来说，已经足够满足需求。如果系统规模扩大，未来可以考虑迁移到 Nacos 等成熟的服务注册中心。

---

*文档创建时间：2026-04-21*

