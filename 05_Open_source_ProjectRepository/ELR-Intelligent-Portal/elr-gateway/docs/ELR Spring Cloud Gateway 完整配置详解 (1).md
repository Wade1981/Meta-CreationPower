# ELR Spring Cloud Gateway 完整配置详解

# ELR Spring Cloud Gateway 完整配置（可直接复制使用）

包含 **路由配置 + 权限白名单 + 跨域 + 过滤器**，完全匹配你提供的 5 类访问路径，开箱即用。

## 一、完整 `application.yml` 配置文件

```YAML

server:
  port: 8080
  tomcat:
    uri-encoding: UTF-8

spring:
  application:
    name: elr-gateway
  cloud:
    # 网关核心配置
    gateway:
      # 路由规则（严格匹配你的需求）
      routes:
        # 1. 管理员端 - 隐藏服务ID
        - id: gateway-admin-service
          uri: lb://gateway-admin-service
          predicates:
            - Path=/gateway/admin/**
          filters:
            - StripPrefix=0

        # 2. 调用对象端 + 微服务端（共用服务ID）
        - id: elr-gateway-service
          uri: lb://elr-gateway-service
          predicates:
            - Path=/elr_gateway_api/**,/elr-gateway-service/**
          filters:
            - StripPrefix=0

        # 3. 测试接口 + 测试API实际地址
        - id: elr-gateway-test
          uri: lb://elr-gateway-test
          predicates:
            - Path=/api/test/public/**,/api/test/protected/**,/elr-gateway-test/**
          filters:
            - StripPrefix=0

      # 全局跨域配置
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

      # 开启服务发现
      discovery:
        locator:
          enabled: true
          lower-case-service-id: true

# 放行白名单（不需要登录/认证的接口）
auth:
  exclude:
    paths:
      # 公开测试接口
      - /api/test/public/**
      # 健康检查
      - /actuator/health
      - /actuator/info
```

---

## 二、放行白名单（无需登录认证）

```Plain Text

/api/test/public/**
/actuator/health
/actuator/info
```

---

## 三、网关可访问**后缀白名单**（最终版）

```Plain Text

/gateway/admin/**
/elr_gateway_api/**
/elr-gateway-service/**
/api/test/public/**
/api/test/protected/**
/elr-gateway-test/**
```

---

## 四、配置说明

1. **端口**：`8080`（和你要求一致）

2. **路由**：完全匹配你提供的 5 类访问路径

3. **服务发现**：自动从注册中心发现微服务

4. **跨域**：全放开，适配小程序/前端/H5

5. **白名单**：公开测试接口直接放行，无需token

---

## 
> （注：文档部分内容可能由 AI 生成）