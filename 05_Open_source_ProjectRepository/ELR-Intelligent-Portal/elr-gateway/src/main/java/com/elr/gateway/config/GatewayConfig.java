package com.elr.gateway.config;

import org.springframework.cloud.gateway.route.RouteLocator;
import org.springframework.cloud.gateway.route.builder.RouteLocatorBuilder;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/**
 * 静态路由配置。
 *
 * <p>重要约束：此处只能配置“指向下游服务”的路由。
 * 禁止配置 uri 指向网关自身（http://localhost:8080、127.0.0.1:8080）且不做 stripPrefix 的路由，
 * 否则请求会在网关内部反复自转发，形成死循环：
 * 请求 /auth/** 命中 auth_route → 转发到本机同路径 → 再次命中 auth_route → ...，
 * 每跳追加 Forwarded 等转发头，最终表现为 431 Request Header Fields Too Large，
 * 并持续消耗 CPU 与内存。
 *
 * <p>网关本地端点（/admin/**、/auth/**、/gateway/** 由本进程 {@code @RestController} 处理）
 * 不需要、也不应该在此配置路由。</p>
 */
@Configuration
public class GatewayConfig {

    @Bean
    public RouteLocator customRouteLocator(RouteLocatorBuilder builder) {
        return builder.routes()
            // 微服务端路由：转发前去掉一级前缀，避免转发后路径再次命中本路由
            .route("services_route", r -> r
                .path("/elr_gateway_services/**")
                .filters(f -> f.stripPrefix(1))
                .uri("lb://elr-services"))
            .build();
    }
}
