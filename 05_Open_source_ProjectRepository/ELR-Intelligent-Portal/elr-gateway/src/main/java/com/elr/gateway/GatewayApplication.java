package com.elr.gateway;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.autoconfigure.jdbc.DataSourceAutoConfiguration;
import org.springframework.boot.web.embedded.netty.NettyReactiveWebServerFactory;
import org.springframework.boot.web.server.WebServerFactoryCustomizer;
import org.springframework.cloud.client.discovery.EnableDiscoveryClient;
import org.springframework.context.annotation.Bean;
import org.springframework.scheduling.annotation.EnableScheduling;

import java.io.File;
import java.util.ArrayList;
import java.util.List;
import java.util.logging.Logger;

@EnableScheduling
@SpringBootApplication(exclude = DataSourceAutoConfiguration.class)
public class GatewayApplication {

    private static final Logger logger = Logger.getLogger(GatewayApplication.class.getName());

    static {
        // 检测并创建Sentinel日志目录
        String logDir = "logs/csp";
        File logDirectory = new File(logDir);
        
        if (!logDirectory.exists()) {
            boolean created = logDirectory.mkdirs();
            if (created) {
                logger.info("Created Sentinel log directory: " + logDirectory.getAbsolutePath());
            } else {
                logger.warning("Failed to create Sentinel log directory: " + logDirectory.getAbsolutePath());
            }
        } else {
            logger.info("Sentinel log directory already exists: " + logDirectory.getAbsolutePath());
        }
        
        // 设置Sentinel日志目录系统属性
        System.setProperty("csp.sentinel.log.dir", logDir);
        logger.info("Set csp.sentinel.log.dir to: " + logDir);
        
        // 设置字符编码系统属性
        System.setProperty("file.encoding", "UTF-8");
        System.setProperty("sun.jnu.encoding", "UTF-8");
        logger.info("Set file.encoding to: UTF-8");
        logger.info("Set sun.jnu.encoding to: UTF-8");
    }

    public static void main(String[] args) {
        SpringApplication.run(GatewayApplication.class, args);
    }
    
    @Bean
    public WebServerFactoryCustomizer<NettyReactiveWebServerFactory> webServerFactoryCustomizer() {
        return factory -> {
            // 配置默认端口
            factory.setPort(8080);  // 管理员端
            
            logger.info("Gateway configured to listen on port: 8080 (admin), 8081 (api), 8082 (services)");
        };
    }
}
