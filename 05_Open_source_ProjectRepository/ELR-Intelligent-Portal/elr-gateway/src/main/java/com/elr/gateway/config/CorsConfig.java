package com.elr.gateway.config;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.cors.CorsConfiguration;
import org.springframework.web.cors.reactive.CorsWebFilter;
import org.springframework.web.cors.reactive.UrlBasedCorsConfigurationSource;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * 跨域配置。
 *
 * <p>安全约束：{@code allowCredentials=true} 与通配符来源（{@code *}）不能同时使用。
 * 二者叠加时浏览器会带上 Cookie/Authorization，等于允许任意站点以受害者身份发起
 * 携带凭据的跨站请求，属于严重 CORS 配置错误。</p>
 *
 * <p>因此：只有显式配置了可信来源（{@code gateway.cors.allowed-origins}）时才开启携带凭据；
 * 未配置时退化为“允许任意来源但不允许携带凭据”。网关鉴权基于 Bearer Token（请求头）而非 Cookie，
 * 关闭携带凭据不影响正常业务。</p>
 */
@Configuration
public class CorsConfig {

    /**
     * 可信来源白名单，多个用英文逗号分隔，例如：
     * gateway.cors.allowed-origins=https://admin.elr-system.com,https://elr-system.com
     */
    @Value("${gateway.cors.allowed-origins:}")
    private String allowedOrigins;

    @Bean
    public CorsWebFilter corsWebFilter() {
        CorsConfiguration config = new CorsConfiguration();

        List<String> origins = parseOrigins();
        if (origins.isEmpty()) {
            config.addAllowedOriginPattern("*");
            config.setAllowCredentials(false);
        } else {
            origins.forEach(config::addAllowedOrigin);
            config.setAllowCredentials(true);
        }

        config.addAllowedHeader("*");
        config.setAllowedMethods(Arrays.asList("GET", "POST", "PUT", "DELETE", "OPTIONS"));
        config.setMaxAge(3600L);

        UrlBasedCorsConfigurationSource source = new UrlBasedCorsConfigurationSource();
        source.registerCorsConfiguration("/**", config);

        return new CorsWebFilter(source);
    }

    private List<String> parseOrigins() {
        List<String> result = new ArrayList<>();
        if (allowedOrigins == null || allowedOrigins.isBlank()) {
            return result;
        }
        for (String origin : allowedOrigins.split(",")) {
            String trimmed = origin.trim();
            if (!trimmed.isEmpty() && !"*".equals(trimmed)) {
                result.add(trimmed);
            }
        }
        return result;
    }
}
