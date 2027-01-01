package com.elr.gateway.config;

import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.security.config.web.server.ServerHttpSecurity;
import org.springframework.security.web.server.SecurityWebFilterChain;

@Configuration
public class SecurityConfig {
    
    @Bean
    public SecurityWebFilterChain securityWebFilterChain(ServerHttpSecurity http) {
        return http
            .authorizeExchange(exchanges -> exchanges
                // 暂时完全允许所有访问（用于测试）
                .anyExchange().permitAll()
            )
            // API网关场景：完全禁用CSRF保护
            // 因为：1. API主要通过JWT/API密钥认证，不是浏览器会话
            //       2. CSRF攻击主要针对Web表单提交
            .csrf(csrf -> csrf.disable())
            .build();
    }
}
