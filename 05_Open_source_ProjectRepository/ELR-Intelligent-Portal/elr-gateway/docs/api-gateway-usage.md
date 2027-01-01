# ELR API 网关使用指南

## 1. 网关架构概览

ELR API 网关基于 Spring Cloud Gateway 构建，提供统一的服务入口、认证授权、路由管理等核心功能。

### 1.1 架构图

```
┌─────────────────┐
│   前端应用      │
└─────────┬───────┘
          │
┌─────────▼───────┐      ┌─────────────────┐
│   API 网关      │──────►│  微服务集群      │
└─────────────────┘      └─────────────────┘
```

### 1.2 核心功能

- **统一入口**：所有微服务的统一访问入口
- **认证授权**：基于 JWT 的认证机制
- **智能路由**：动态路由配置和负载均衡
- **安全防护**：API 密钥验证、请求签名、端到端加密
- **监控管理**：实时监控和管理界面

## 2. 调用对象端 API 调用指南

### 2.1 基础路径

调用对象端的 API 基础路径为：

```
http://localhost:8080/elr_gateway_api/
```

### 2.2 认证方式

调用对象端支持两种认证方式：

#### 2.2.1 使用 Bearer Token

```javascript
const apiUrl = 'http://localhost:8080/elr_gateway_api/api/home/';

fetch(apiUrl, {
  method: 'GET',
  headers: {
    'Content-Type': 'application/json',
    'Authorization': 'Bearer eyJhbGciOiJIUzI1NiJ9...' // 调用对象的令牌
  }
})
.then(response => response.json())
.then(data => console.log('API 返回数据:', data))
.catch(error => console.error('请求失败:', error));
```

#### 2.2.2 使用 API 密钥

```javascript
const apiUrl = 'http://localhost:8080/elr_gateway_api/api/home/';

fetch(apiUrl, {
  method: 'GET',
  headers: {
    'Content-Type': 'application/json',
    'X-API-Key': 'xiu-xi-secret-123' // 调用对象的密钥
  }
})
.then(response => response.json())
.then(data => console.log('API 返回数据:', data))
.catch(error => console.error('请求失败:', error));
```

### 2.3 可复用的请求函数

```javascript
const gatewayApi = {
  baseUrl: 'http://localhost:8080/elr_gateway_api',
  
  // 设置认证信息
  auth: {
    token: 'eyJhbGciOiJIUzI1NiJ9...', // 调用对象令牌
    secret: 'xiu-xi-secret-123'        // 调用对象密钥
  },
  
  // GET 请求
  get(endpoint, options = {}) {
    return fetch(`${this.baseUrl}${endpoint}`, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${this.auth.token}`,
        ...options.headers
      },
      ...options
    }).then(response => response.json());
  },
  
  // POST 请求
  post(endpoint, data, options = {}) {
    return fetch(`${this.baseUrl}${endpoint}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${this.auth.token}`,
        ...options.headers
      },
      body: JSON.stringify(data),
      ...options
    }).then(response => response.json());
  }
};

// 使用示例
gatewayApi.get('/api/home/')
  .then(data => console.log('首页数据:', data))
  .catch(error => console.error('获取首页数据失败:', error));

gatewayApi.post('/api/user/login', { username: 'user', password: 'pass' })
  .then(data => console.log('登录成功:', data))
  .catch(error => console.error('登录失败:', error));
```

### 2.4 小程序端调用示例

```javascript
// 微信小程序调用示例
const gatewayApi = {
  baseUrl: 'http://localhost:8080/elr_gateway_api',
  token: 'eyJhbGciOiJIUzI1NiJ9...',
  
  request(options) {
    wx.request({
      url: `${this.baseUrl}${options.url}`,
      method: options.method || 'GET',
      data: options.data,
      header: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${this.token}`
      },
      success: options.success,
      fail: options.fail
    });
  },
  
  getHomeData(callback) {
    this.request({
      url: '/api/home/',
      success: (res) => {
        if (callback) callback(res.data);
      }
    });
  }
};

// 使用
gatewayApi.getHomeData((data) => {
  console.log('首页数据:', data);
  // 处理数据...
});
```

## 3. 网关路由机制

### 3.1 路由配置

网关的路由配置位于 `GatewayConfig.java` 文件中：

```java
@Bean
public RouteLocator customRouteLocator(RouteLocatorBuilder builder) {
    return builder.routes()
        // 认证相关路由
        .route("auth_route", r -> r
            .path("/auth/**")
            .uri("http://localhost:8080"))
        
        // 管理员端路由
        .route("admin_route", r -> r
            .path("/admin/**")
            .uri("http://localhost:8080"))
        
        // 调用对象端路由
        .route("api_route", r -> r
            .path("/elr_gateway_api/**")
            .filters(f -> f.stripPrefix(1))
            .uri("lb://elr-services"))
        
        // 微服务端路由
        .route("services_route", r -> r
            .path("/elr_gateway_services/**")
            .filters(f -> f.stripPrefix(1))
            .uri("lb://elr-services"))
        .build();
}
```

### 3.2 路由流程

1. **请求进入**：调用对象的请求到达网关
2. **路径匹配**：网关根据路径 `/elr_gateway_api/**` 匹配到对应的路由
3. **前缀处理**：通过 `stripPrefix(1)` 移除 `/elr_gateway_api` 前缀
4. **负载均衡**：路由到 `lb://elr-services` 服务集群
5. **认证验证**：验证请求中的令牌或 API 密钥
6. **转发请求**：将请求转发到具体的微服务
7. **响应返回**：将微服务的响应返回给调用对象

### 3.3 微服务路由

系统预配置了以下微服务路由：

| 服务名称 | 服务标识 | 目标地址 |
|---------|---------|----------|
| 营销服务 | marketing-service | lb://elr-marketing |
| 支付服务 | payment-service | lb://elr-payment |
| 预约服务 | appointment-service | lb://elr-appointment |
| 知识服务 | knowledge-service | lb://elr-knowledge |
| 店铺服务 | store-service | lb://elr-store |
| 商品服务 | product-service | lb://elr-product |
| 诊断服务 | diagnosis-service | lb://elr-ai |
| 聊天服务 | chat-service | lb://elr-chat |
| 用户服务 | user-service | lb://elr-user |
| 订单服务 | order-service | lb://elr-order |

## 4. 安全配置

### 4.1 访问控制

安全配置位于 `SecurityConfig.java` 文件中：

```java
@Bean
public SecurityWebFilterChain securityWebFilterChain(ServerHttpSecurity http) {
    return http
        .authorizeExchange(exchanges -> exchanges
            // 认证相关路径允许匿名访问
            .pathMatchers("/admin/auth/**").permitAll()
            // 管理员端需要认证
            .pathMatchers("/admin/**").hasRole("ADMIN")
            // 调用对象端需要API密钥
            .pathMatchers("/elr_gateway_api/**").hasAuthority("API_KEY")
            // 微服务端允许访问（微服务系统内部通信）
            .pathMatchers("/elr_gateway_services/**").permitAll()
            .anyExchange().permitAll()
        )
        // API网关场景：完全禁用CSRF保护
        // 因为：1. API主要通过JWT/API密钥认证，不是浏览器会话
        //       2. CSRF攻击主要针对Web表单提交
        .csrf(csrf -> csrf.disable())
        .build();
}
```

### 4.2 认证模式

系统支持三种认证模式：

1. **SIMPLE_TOKEN**：简单令牌认证
2. **SIGNATURE**：请求签名认证
3. **END_TO_END_ENCRYPTION**：端到端加密认证

## 5. 调用对象注册

### 5.1 注册调用对象

调用对象需要先注册到网关，获得认证凭据。

```javascript
// 注册调用对象
function registerClient() {
    const clientData = {
        name: document.getElementById('client-name').value,
        id: document.getElementById('client-id').value,
        secret: document.getElementById('client-secret').value,
        serviceId: document.getElementById('client-service').value
    };

    fetch('http://localhost:8080/admin/registry/register-client', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify(clientData)
    })
    .then(response => response.json())
    .then(data => {
        if (data.success) {
            alert('调用对象注册成功！');
            closeRegisterClientModal();
            loadClients();
        } else {
            alert('调用对象注册失败: ' + (data.message || '未知错误'));
        }
    })
    .catch(error => {
        console.error('注册调用对象失败:', error);
        alert('调用对象注册失败: ' + error.message);
    });
}
```

### 5.2 管理调用对象

管理员可以通过管理后台管理调用对象：

- 查看调用对象列表
- 添加新的调用对象
- 编辑调用对象信息
- 删除调用对象
- 为调用对象分配路由权限

## 6. 动态路由管理

### 6.1 默认路由

系统初始化时会创建以下默认路由：

```java
// 首页服务
GatewayRouteEntity homeRoute = new GatewayRouteEntity();
homeRoute.setRouteId("route-home");
homeRoute.setRouteName("首页路由");
homeRoute.setServiceName("elr-user");
homeRoute.setServiceHost("localhost");
homeRoute.setServicePort(8081);
homeRoute.setPathPattern("/api/home/**");
homeRoute.setMethodPattern("GET,POST");
homeRoute.setRequireAuth(false);
homeRoute.setAuthMode("SIMPLE_TOKEN");
homeRoute.setWhitelist(true);
homeRoute.setStatus(true);
homeRoute.setPriority(10);
homeRoute.setDescription("小程序首页数据");

// 认证服务
GatewayRouteEntity authRoute = new GatewayRouteEntity();
authRoute.setRouteId("route-auth");
authRoute.setRouteName("认证路由");
authRoute.setServiceName("elr-user");
authRoute.setServiceHost("localhost");
authRoute.setServicePort(8081);
authRoute.setPathPattern("/api/auth/**");
authRoute.setMethodPattern("GET,POST");
authRoute.setRequireAuth(false);
authRoute.setAuthMode("SIMPLE_TOKEN");
authRoute.setWhitelist(true);
authRoute.setStatus(true);
authRoute.setPriority(5);
```

### 6.2 路由管理

管理员可以通过管理后台：

- 查看所有路由配置
- 添加新的路由
- 编辑现有路由
- 删除路由
- 启用/禁用路由
- 调整路由优先级

## 7. 最佳实践

### 7.1 开发环境

```bash
# 启动网关
java -jar target/elr-gateway-1.0.0.jar

# 访问管理后台
http://localhost:8080/admin.html

# 调用API
http://localhost:8080/elr_gateway_api/api/home/
```

### 7.2 生产环境

1. **使用HTTPS**：配置SSL证书，使用HTTPS协议
2. **环境变量**：使用环境变量管理API地址和认证信息
3. **监控**：配置日志和监控系统
4. **备份**：定期备份路由配置和数据库
5. **安全**：定期更新令牌和密钥

### 7.3 注意事项

1. **令牌管理**：令牌过期后需要重新获取
2. **API密钥**：妥善保管API密钥，避免泄露
3. **请求频率**：遵守网关的请求频率限制
4. **错误处理**：妥善处理API返回的错误信息
5. **版本控制**：注意API版本的兼容性

## 8. 故障排查

### 8.1 常见问题

| 问题 | 可能原因 | 解决方案 |
|------|---------|----------|
| 401 Unauthorized | 令牌无效或过期 | 重新获取令牌 |
| 403 Forbidden | 权限不足 | 检查API密钥权限 |
| 404 Not Found | 路由不存在 | 检查路径是否正确 |
| 500 Internal Server Error | 服务器内部错误 | 查看网关日志 |
| 502 Bad Gateway | 微服务不可用 | 检查微服务状态 |

### 8.2 日志查看

```bash
# 查看网关日志
logs/elr-gateway.log

# 查看微服务日志
logs/elr-*.log
```

## 9. 示例调用

### 9.1 获取首页数据

```javascript
// 使用令牌
const response = await fetch('http://localhost:8080/elr_gateway_api/api/home/', {
  headers: {
    'Authorization': 'Bearer eyJhbGciOiJIUzI1NiJ9...'
  }
});
const data = await response.json();
console.log('首页数据:', data);
```

### 9.2 用户登录

```javascript
// 使用API密钥
const response = await fetch('http://localhost:8080/elr_gateway_api/api/auth/login', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
    'X-API-Key': 'xiu-xi-secret-123'
  },
  body: JSON.stringify({ username: 'user', password: 'pass' })
});
const data = await response.json();
console.log('登录结果:', data);
```

### 9.3 获取商品列表

```javascript
// 使用令牌
const response = await fetch('http://localhost:8080/elr_gateway_api/api/products/', {
  headers: {
    'Authorization': 'Bearer eyJhbGciOiJIUzI1NiJ9...'
  }
});
const data = await response.json();
console.log('商品列表:', data);
```

## 10. 总结

ELR API 网关为调用对象提供了安全、高效的服务访问方式：

1. **统一入口**：所有微服务通过网关访问
2. **多重认证**：支持令牌和API密钥认证
3. **智能路由**：动态路由配置和负载均衡
4. **安全防护**：多层安全机制
5. **易于管理**：可视化管理界面

通过本指南，您可以快速上手使用ELR API 网关，构建安全、可靠的微服务调用系统。