package com.elr.gateway.router;

import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.CommandLineRunner;
import org.springframework.cloud.gateway.route.RouteDefinition;
import org.springframework.cloud.gateway.route.RouteDefinitionWriter;
import org.springframework.stereotype.Component;
import reactor.core.publisher.Mono;

import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * ELR路由配置
 */
@Slf4j
@Component
public class ElrRouterConfig implements CommandLineRunner {

    private final RouteDefinitionWriter routeDefinitionWriter;

    @Value("${spring.cloud.gateway.discovery.locator.enabled:false}")
    private boolean discoveryEnabled;

    public ElrRouterConfig(RouteDefinitionWriter routeDefinitionWriter) {
        this.routeDefinitionWriter = routeDefinitionWriter;
    }

    @Override
    public void run(String... args) {
        log.info("初始化ELR微服务路由配置...");

        // 定义微服务路由
        List<ServiceRoute> serviceRoutes = Arrays.asList(
                new ServiceRoute("marketing-service", "lb://elr-marketing"),
                new ServiceRoute("payment-service", "lb://elr-payment"),
                new ServiceRoute("appointment-service", "lb://elr-appointment"),
                new ServiceRoute("knowledge-service", "lb://elr-knowledge"),
                new ServiceRoute("store-service", "lb://elr-store"),
                new ServiceRoute("product-service", "lb://elr-product"),
                new ServiceRoute("diagnosis-service", "lb://elr-ai"),
                new ServiceRoute("chat-service", "lb://elr-chat"),
                new ServiceRoute("user-service", "lb://elr-user"),
                new ServiceRoute("order-service", "lb://elr-order")
        );

        for (ServiceRoute route : serviceRoutes) {
            log.info("  - 路由ID: {}, 目标服务: {}", route.getId(), route.getUri());
        }

        log.info("路由配置初始化完成，共 {} 个服务路由", serviceRoutes.size());
    }

    private static class ServiceRoute {
        private final String id;
        private final String uri;

        public ServiceRoute(String id, String uri) {
            this.id = id;
            this.uri = uri;
        }

        public String getId() { return id; }
        public String getUri() { return uri; }
    }
}
