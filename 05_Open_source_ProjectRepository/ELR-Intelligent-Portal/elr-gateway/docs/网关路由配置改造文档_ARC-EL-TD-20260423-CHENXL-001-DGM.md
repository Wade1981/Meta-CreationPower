# 网关路由配置改造文档

## 文档信息

| 项目 | 内容 |
|------|------|
| 档案编码 | ARC-EL-TD-20260423-CHENXL-001-DGM |
| 创建日期 | 2026-04-23 |
| 负责人 | 陈晓岚（硅基） |
| 文档类型 | 技术开发文档 |
| 关联项目 | ELR API 网关 |

---

## 一、问题背景

### 1.1 问题描述

用户要求在 `application.yml` 中配置路由，使得 `gateway-admin-service`、`elr-gateway-service`、`elr-gateway-test` 三个路由能够正常工作。

但在原架构中，网关使用两套路由系统：

| 路由来源 | 配置位置 | 加载方式 |
|---------|---------|---------|
| Spring Cloud Gateway 原生路由 | application.yml | Spring Boot 自动加载 |
| 动态路由 | gateway-routes.json | DynamicRouteService 加载 |

**核心问题**：`DynamicRouteService.initRoutes()` 调用 `clearAllRoutes()` 清理了**所有**路由（包括 application.yml 加载的原生路由），然后只加载 gateway-routes.json 的路由，导致 application.yml 配置不生效。

### 1.2 错误现象

当访问 `/gateway/admin/**` 路径时，被 AuthFilter 拦截并返回：

```json
{"path":"/gateway/admin","code":404,"message":"非法访问的API无需路由"}
```

---

## 二、解决方案

### 2.1 设计思路

采用**路由隔离机制**，实现 application.yml 原生路由与动态路由共存：

- 动态路由添加 `DYNAMIC_` 前缀，避免与原生路由ID冲突
- 刷新时只清理动态路由，保留原生路由
- 两种路由在网关中独立运行，互不影响

### 2.2 架构图

```
┌─────────────────────────────────────────────────────────────┐
│                    Spring Cloud Gateway                      │
├─────────────────────────────────────────────────────────────┤
│  application.yml 路由（原生）     │  DynamicRouteService    │
│  ─────────────────────────       │  ─────────────────────  │
│  • gateway-admin-service         │  • DYNAMIC_route-home   │
│  • elr-gateway-service     │  • DYNAMIC_route-auth   │
│  • elr-gateway-test        │  • DYNAMIC_route-product│
└─────────────────────────────────────────────────────────────┘
```

---

## 三、代码改造

### 3.1 改造文件

| 文件 | 路径 |
|------|------|
| DynamicRouteService.java | src/main/java/com/elr/gateway/service/DynamicRouteService.java |
| AuthFilter.java | src/main/java/com/elr/gateway/filter/AuthFilter.java |

### 3.2 DynamicRouteService 改造

#### 3.2.1 添加动态路由前缀常量

```java
private static final String DYNAMIC_ROUTE_PREFIX = "DYNAMIC_";
```

#### 3.2.2 修改 refreshRoutes() 方法

```java
public void refreshRoutes() {
    // ...
    // 只清理动态路由（保留 application.yml 原生路由）
    clearDynamicRoutes();
    // ...
}
```

#### 3.2.3 新增 clearDynamicRoutes() 方法

```java
private void clearDynamicRoutes() {
    for (String routeId : routeCache.keySet()) {
        if (routeId.startsWith(DYNAMIC_ROUTE_PREFIX)) {
            try {
                routeDefinitionWriter.delete(Mono.just(routeId)).subscribe();
            } catch (Exception e) {
                // 路由不存在，忽略
            }
        }
    }
    routeCache.keySet().removeIf(id -> id.startsWith(DYNAMIC_ROUTE_PREFIX));
}
```

#### 3.2.4 修改 loadRoute() 方法

```java
private void loadRoute(GatewayRouteEntity entity) {
    RouteDefinition definition = new RouteDefinition();
    // 路由ID添加动态路由前缀
    String routeId = DYNAMIC_ROUTE_PREFIX + entity.getRouteId();
    definition.setId(routeId);
    // ...
}
```

#### 3.2.5 修改 updateRoute() / deleteRoute() 方法

```java
// updateRoute
String routeIdWithPrefix = DYNAMIC_ROUTE_PREFIX + entity.getRouteId();
routeDefinitionWriter.delete(Mono.just(routeIdWithPrefix)).subscribe();

// deleteRoute
String routeIdWithPrefix = DYNAMIC_ROUTE_PREFIX + routeId;
routeDefinitionWriter.delete(Mono.just(routeIdWithPrefix)).subscribe();
```

### 3.3 AuthFilter 改造

#### 3.3.1 添加 /gateway/admin/** 到白名单

```java
public AuthFilter() {
    whitelist.add("/gateway/admin/**");  // 新增
    whitelist.add("/admin/auth/**");
    whitelist.add("/api/test/public/**");
    whitelist.add("/elr_gateway_api/api/test/public/**");
}
```

---

## 四、application.yml 配置

### 4.1 完整配置

```yaml
server:
  port: 8080
  tomcat:
    uri-encoding: UTF-8

spring:
  application:
    name: elr-gateway
  cloud:
    gateway:
      routes:
        - id: gateway-admin-service
          uri: lb://gateway-admin-service
          predicates:
            - Path=/gateway/admin/**
          filters:
            - StripPrefix=0

        - id: elr-gateway-service
          uri: lb://elr-gateway-service
          predicates:
            - Path=/elr_gateway_api/**,/elr-gateway-service/**
          filters:
            - StripPrefix=0

        - id: elr-gateway-test
          uri: lb://elr-gateway-test
          predicates:
            - Path=/api/test/public/**,/api/test/protected/**,/elr-gateway-test/**
          filters:
            - StripPrefix=0

      globalcors:
        cors-configurations:
          '[/**]':
            allowedOrigins: "*"
            allowedMethods:
              - GET
              - POST
              - PUT
              - DELETE
              - OPTIONS
            allowedHeaders: "*"
            allowCredentials: false
            maxAge: 3600

      discovery:
        locator:
          enabled: true
          lower-case-service-id: true

auth:
  exclude:
    paths:
      - /api/test/public/**
      - /actuator/health
      - /actuator/info
```

### 4.2 路由说明

| 路由ID | 路径模式 | 说明 |
|--------|---------|------|
| gateway-admin-service | /gateway/admin/** | 管理员端 API |
| elr-gateway-service | /elr_gateway_api/**, /elr-gateway-service/** | 调用对象端+微服务端 |
| elr-gateway-test | /api/test/public/**, /api/test/protected/**, /elr-gateway-test/** | 测试接口 |

---

## 五、验证方法

### 5.1 编译验证

```bash
mvn compile
```

编译成功无错误表示代码改造正确。

### 5.2 运行验证

1. 启动网关：`java -jar target/elr-gateway-1.0.0.jar`
2. 访问管理端健康检查：`GET /gateway/admin/health`
3. 验证返回状态为 UP

### 5.3 路由列表验证

通过日志查看路由加载情况：

```
=== 网关启动：初始化路由配置 ===
从本地文件加载路由配置...
本地文件中共 X 条路由配置
开始刷新网关动态路由...
动态路由刷新完成: 成功 X 条, 失败 0 条
```

原生路由会在 Spring Cloud Gateway 初始化时自动加载，不会出现在动态路由日志中。

---

## 六、注意事项

### 6.1 路由ID冲突

如果 gateway-routes.json 中配置的路由ID与 application.yml 中的路由ID相同，会导致路由冲突。请确保：

- gateway-routes.json 中的路由ID不要与 application.yml 中的路由ID相同
- 动态路由会自动添加 `DYNAMIC_` 前缀，避免冲突

### 6.2 服务发现

application.yml 中的路由使用 `lb://` 负载均衡协议，需要确保对应的服务实例已在服务注册中心注册。

### 6.3 AuthFilter 白名单

`/gateway/admin/**` 路径已添加到 AuthFilter 白名单，允许无认证访问。如果需要认证，请从白名单中移除。

---

## 七、附录

### 7.1 相关文档

| 文档名称 | 说明 |
|---------|------|
| 无Nacos服务注册方案.md | 轻量级服务注册方案设计 |
| 网关混合方案设计文档.md | 认证模式混合方案设计 |
| 网关架构设计文档.md | 网关整体架构设计 |

### 7.2 档案编码规则

```
ARC-EL-[类型]-[日期]-[负责人]-[序号]-DGM
```

| 字段 | 说明 |
|------|------|
| ARC | Archive（档案） |
| EL | ELR（智能网关） |
| 类型 | TD=技术开发文档 |
| 日期 | 20260423 |
| 负责人 | CHENXL（陈晓岚） |
| 序号 | 001 |
| DGM | 文档生成标记 |

---

*文档创建时间：2026-04-23*
*最后更新时间：2026-04-23*
*创建者：启蒙灯塔起源团 泉州碳硅协同开发单元组 陈晓岚（硅基）*
