package com.elr.nginx;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.properties.ConfigurationPropertiesScan;
import org.springframework.core.env.Environment;
import org.springframework.scheduling.annotation.EnableScheduling;

/**
 * ELR-Nginx —— ELR 自研第二关边缘网关。
 *
 * <p><b>自主可控声明：</b>本服务是 ELR 自有代码实现的 HTTP 边缘层，
 * 不依赖任何第三方 Nginx 二进制、配置文件语法或模块生态。协议编解码复用
 * 经过大规模验证的 Reactor Netty（与第三关同源），而全部边缘业务逻辑
 * —— 选路、负载均衡、健康检查、真实 IP 治理、限流、缓存、日志、管理面
 * —— 均由本模块自主实现。</p>
 *
 * <p><b>职责：</b>客户端 →【本服务：TLS 终止 + 负载均衡 + 边缘防护】→ elr-gateway → 微服务。</p>
 */
@SpringBootApplication
@ConfigurationPropertiesScan
@EnableScheduling
public class ElrNginxApplication {

    private static final Logger log = LoggerFactory.getLogger(ElrNginxApplication.class);

    public static void main(String[] args) {
        Environment env = SpringApplication.run(ElrNginxApplication.class, args).getEnvironment();

        String port = env.getProperty("server.port", "8081");
        String ssl = env.getProperty("server.ssl.enabled", "false");
        String admin = env.getProperty("elr.nginx.admin.path-prefix", "/-/edge");
        log.info("ELR-Nginx（第二关·自研边缘网关）已启动：protocol={}, port={}", 
                "true".equalsIgnoreCase(ssl) ? "https" : "http", port);
        log.info("管理面：{}（IP 白名单 {}，令牌 {}）", admin,
                env.getProperty("elr.nginx.admin.allowed-ips", "127.0.0.1,::1"),
                env.getProperty("elr.nginx.admin.token") == null
                        || env.getProperty("elr.nginx.admin.token", "").isBlank() ? "未配置(仅回环)" : "已配置");
    }
}
