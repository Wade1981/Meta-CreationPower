package com.elr.nginx.admin;

import com.elr.nginx.config.ElrNginxProperties;
import com.elr.nginx.support.ClientIpSupport;
import com.elr.nginx.support.IpSupport;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.core.Ordered;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.server.reactive.ServerHttpResponse;
import org.springframework.stereotype.Component;
import org.springframework.util.AntPathMatcher;
import org.springframework.web.server.ServerWebExchange;
import org.springframework.web.server.WebFilter;
import org.springframework.web.server.WebFilterChain;
import reactor.core.publisher.Mono;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.List;

/**
 * 管理面访问控制：IP 白名单 + 可选令牌。
 *
 * <p>拦截所有 {@code elr.nginx.admin.path-prefix} 下的请求，先校验来源 IP，
 * 再校验 {@code X-Edge-Token}（如果配置了令牌）。全部通过后才放行给
 * {@link EdgeAdminController}。</p>
 *
 * <p>使用定长时间比较令牌，防止侧信道计时攻击。</p>
 */
@Component
public class EdgeAdminWebFilter implements WebFilter, Ordered {

    private static final Logger log = LoggerFactory.getLogger(EdgeAdminWebFilter.class);

    public static final int ORDER = -200;

    private final ElrNginxProperties properties;
    private final List<String> allowedIps;
    private final AntPathMatcher pathMatcher = new AntPathMatcher();

    public EdgeAdminWebFilter(ElrNginxProperties properties) {
        this.properties = properties;
        this.allowedIps = IpSupport.parse(properties.getAdmin().getAllowedIps());
    }

    @Override
    public int getOrder() {
        return ORDER;
    }

    @Override
    public Mono<Void> filter(ServerWebExchange exchange, WebFilterChain chain) {
        if (!properties.getAdmin().isEnabled()) {
            return chain.filter(exchange);
        }
        String path = exchange.getRequest().getPath().value();
        String prefix = properties.getAdmin().getPathPrefix();
        if (!path.startsWith(prefix)) {
            return chain.filter(exchange);
        }

        String clientIp = ClientIpSupport.resolve(exchange.getRequest(), List.of());

        if (!IpSupport.matches(clientIp, allowedIps)) {
            log.warn("管理面访问被拒绝（IP 不在白名单）：path={}, ip={}, allowed={}",
                    path, clientIp, allowedIps);
            return forbidden(exchange.getResponse(), "IP_NOT_ALLOWED");
        }

        String token = properties.getAdmin().getToken();
        if (token != null && !token.isBlank()) {
            String provided = exchange.getRequest().getHeaders().getFirst("X-Edge-Token");
            if (provided == null || !constantTimeEquals(provided, token)) {
                log.warn("管理面访问被拒绝（令牌无效）：path={}, ip={}", path, clientIp);
                return unauthorized(exchange.getResponse(), "INVALID_TOKEN");
            }
        }

        return chain.filter(exchange);
    }

    private Mono<Void> unauthorized(ServerHttpResponse response, String code) {
        response.setStatusCode(HttpStatus.UNAUTHORIZED);
        return writeJson(response, code, "管理接口需要有效的 X-Edge-Token");
    }

    private Mono<Void> forbidden(ServerHttpResponse response, String code) {
        response.setStatusCode(HttpStatus.FORBIDDEN);
        return writeJson(response, code, "管理接口只允许白名单 IP 访问");
    }

    private Mono<Void> writeJson(ServerHttpResponse response, String code, String message) {
        response.getHeaders().setContentType(MediaType.APPLICATION_JSON);
        String json = "{\"success\":false,\"code\":\"" + code + "\",\"message\":\"" + message + "\"}";
        byte[] bytes = json.getBytes(StandardCharsets.UTF_8);
        response.getHeaders().setContentLength(bytes.length);
        return response.writeWith(Mono.just(response.bufferFactory().wrap(bytes)));
    }

    private static boolean constantTimeEquals(String a, String b) {
        if (a == null || b == null) {
            return a == null && b == null;
        }
        byte[] ba = a.getBytes(StandardCharsets.UTF_8);
        byte[] bb = b.getBytes(StandardCharsets.UTF_8);
        if (ba.length != bb.length) {
            // 长度不等时仍做一遍摘要比较，避免泄露长度信息
            MessageDigest md;
            try {
                md = MessageDigest.getInstance("SHA-256");
            } catch (Exception e) {
                return false;
            }
            byte[] digestA = md.digest(ba);
            byte[] digestB = md.digest(bb);
            return constantTimeBytesEquals(digestA, digestB);
        }
        return constantTimeBytesEquals(ba, bb);
    }

    private static boolean constantTimeBytesEquals(byte[] a, byte[] b) {
        if (a.length != b.length) {
            return false;
        }
        int result = 0;
        for (int i = 0; i < a.length; i++) {
            result |= a[i] ^ b[i];
        }
        return result == 0;
    }
}
