package com.elr.gateway.filter;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.http.server.reactive.ServerHttpRequest;
import org.springframework.stereotype.Component;
import org.springframework.web.server.ServerWebExchange;
import org.springframework.web.server.WebFilter;
import org.springframework.web.server.WebFilterChain;
import reactor.core.publisher.Mono;

import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * 网关入口守卫（最先执行）。
 *
 * <p>解决两个问题：</p>
 *
 * <p><b>1. 内部身份头伪造越权。</b>
 * {@code X-User-Id} / {@code X-User-Role} / {@code X-Service-Id} 等是网关鉴权通过后写入、
 * 下游服务无条件信任的身份头。对于白名单路由，鉴权过滤器会直接放行且不会覆盖请求头，
 * 客户端自带的伪造身份头便会原样透传到下游，造成任意越权。
 * 因此必须在请求进入网关的第一时间清洗这些头，保证“内部身份头只能由网关自己产生”。</p>
 *
 * <p><b>2. 嵌套前缀自转发放大。</b>
 * 指向网关自身的路由会先 stripPrefix(1) 再转发。若把入口前缀在路径中嵌套两层，
 * 转发后仍能命中同一条路由，逐跳追加转发头并反复转发，形成放大攻击（CPU/带宽/日志）。
 * 这里在入口处直接拒绝同一前缀重复出现的请求。</p>
 */
@Component
@Order(GatewayEntryGuardWebFilter.ORDER)
public class GatewayEntryGuardWebFilter implements WebFilter, Ordered {

    /** 必须早于 Spring Security(-100) 与本地端点鉴权(-200)。 */
    public static final int ORDER = -300;

    private static final Logger log = LoggerFactory.getLogger(GatewayEntryGuardWebFilter.class);

    /** 只允许由网关自身产生、必须从一开始就从外部请求中剥离的内部身份头。 */
    private static final Set<String> TRUSTED_INTERNAL_HEADERS = new HashSet<>(Arrays.asList(
            "X-User-Id",
            "X-User-Role",
            "X-Service-Id",
            "X-Service-ID",
            "X-Gateway-User",
            "X-Gateway-Role",
            "X-Gateway-Route",
            "X-Gateway-Auth-Mode",
            "X-Authenticated-User",
            "X-Forwarded-User",
            "X-Real-User"
    ));

    /** 会 stripPrefix 后转发给网关自身或本地 Controller 的入口前缀。 */
    private static final List<String> SELF_FORWARD_PREFIXES = Arrays.asList(
            "/elr-gateway-test",
            "/elr-gateway-service",
            "/elr_gateway_services",
            "/elr_gateway_api"
    );

    @Override
    public int getOrder() {
        return ORDER;
    }

    @Override
    public Mono<Void> filter(ServerWebExchange exchange, WebFilterChain chain) {
        ServerHttpRequest request = exchange.getRequest();
        String path = request.getURI().getPath();

        for (String prefix : SELF_FORWARD_PREFIXES) {
            if (countOccurrences(path, prefix) > 1) {
                log.warn("拒绝嵌套自转发请求: path={}, prefix={}, remote={}",
                        path, prefix, request.getRemoteAddress());
                return WebResponses.badRequest(exchange.getResponse(), "非法请求路径");
            }
        }

        // 剥离客户端伪造的内部身份头
        ServerHttpRequest sanitized = request.mutate()
                .headers(headers -> TRUSTED_INTERNAL_HEADERS.forEach(headers::remove))
                .build();

        return chain.filter(exchange.mutate().request(sanitized).build());
    }

    /**
     * 按路径段边界统计前缀出现次数，避免 {@code /elr-gateway-testxxx} 这类误判。
     */
    private static int countOccurrences(String path, String prefix) {
        int count = 0;
        int from = 0;
        int index;
        while ((index = path.indexOf(prefix, from)) >= 0) {
            int end = index + prefix.length();
            boolean startBoundary = index == 0 || path.charAt(index - 1) == '/';
            boolean endBoundary = end == path.length() || path.charAt(end) == '/';
            if (startBoundary && endBoundary) {
                count++;
            }
            from = index + prefix.length();
        }
        return count;
    }
}
