package com.elr.gateway.config;

import com.elr.gateway.service.GatewayStartupService;
import jakarta.annotation.PostConstruct;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.context.annotation.Configuration;

/**
 * 网关启动配置类
 * 负责在应用启动后执行环境检查
 */
@Configuration
public class GatewayStartupConfig {

    private static final Logger log = LoggerFactory.getLogger(GatewayStartupConfig.class);

    private final GatewayStartupService gatewayStartupService;

    public GatewayStartupConfig() {
        this.gatewayStartupService = new GatewayStartupService();
    }

    @PostConstruct
    public void init() {
        log.info("========== 网关启动，环境检查模块初始化 ==========");
        try {
            gatewayStartupService.performStartupChecks();
            log.info("========== 网关启动环境检查完成 ==========");
        } catch (Exception e) {
            log.error("网关启动环境检查失败: {}", e.getMessage(), e);
        }
    }
}