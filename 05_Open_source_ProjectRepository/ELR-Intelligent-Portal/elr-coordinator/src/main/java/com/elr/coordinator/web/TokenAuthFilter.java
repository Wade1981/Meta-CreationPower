package com.elr.coordinator.web;

import com.elr.coordinator.config.CoordinatorProperties;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

/**
 * 协调服务访问令牌校验。
 *
 * <p>仅在 {@code elr.coordinator.token} 非空时生效。健康检查端点保持开放，
 * 便于负载均衡探测。</p>
 */
@Component
public class TokenAuthFilter extends OncePerRequestFilter {

    private final CoordinatorProperties properties;

    public TokenAuthFilter(CoordinatorProperties properties) {
        this.properties = properties;
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request,
                                    HttpServletResponse response,
                                    FilterChain filterChain) throws ServletException, IOException {
        String configured = properties.getToken();
        if (configured == null || configured.isBlank()) {
            filterChain.doFilter(request, response);
            return;
        }
        String uri = request.getRequestURI();
        if ("/api/health".equals(uri) || "/actuator/health".equals(uri)) {
            filterChain.doFilter(request, response);
            return;
        }
        String provided = request.getHeader("X-ELR-Token");
        if (!constantTimeEquals(configured, provided)) {
            response.sendError(HttpServletResponse.SC_UNAUTHORIZED, "coordinator token 无效");
            return;
        }
        filterChain.doFilter(request, response);
    }

    private boolean constantTimeEquals(String expected, String provided) {
        byte[] a = expected.getBytes(StandardCharsets.UTF_8);
        byte[] b = (provided == null ? "" : provided).getBytes(StandardCharsets.UTF_8);
        return MessageDigest.isEqual(a, b);
    }
}
