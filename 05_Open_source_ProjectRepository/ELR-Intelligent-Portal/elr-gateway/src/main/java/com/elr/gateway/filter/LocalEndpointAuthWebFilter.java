package com.elr.gateway.filter;

import com.elr.gateway.entity.ApiKeyPrincipal;
import com.elr.gateway.service.ApiKeyService;
import com.elr.gateway.service.SessionManager;
import com.elr.gateway.utils.ClientIpResolver;
import com.elr.gateway.utils.JwtUtils;
import io.jsonwebtoken.Claims;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.http.HttpHeaders;
import org.springframework.http.server.reactive.ServerHttpRequest;
import org.springframework.stereotype.Component;
import org.springframework.web.server.ServerWebExchange;
import org.springframework.web.server.WebFilter;
import org.springframework.web.server.WebFilterChain;
import reactor.core.publisher.Mono;
import reactor.core.scheduler.Schedulers;

import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * 网关本地端点鉴权过滤器。
 *
 * <p><b>为什么需要它：</b>
 * Spring Cloud Gateway 的 {@code GlobalFilter}（包含 {@code AuthFilter}）只对“命中网关路由”的请求生效。
 * 路径匹配优先级上 {@code RoutePredicateHandlerMapping} 高于 {@code RequestMappingHandlerMapping}，
 * 未命中任何路由的请求会直接落到网关自身的 {@code @RestController}，从而彻底绕过 {@code GlobalFilter}。
 * 结果就是 {@code /gateway/**}（路由增删改）、{@code /admin/**}（管理接口）匿名即可写入。</p>
 *
 * <p><b>支持的凭证（二选一）：</b></p>
 * <ol>
 *   <li><b>API Key</b>（机器凭证）：{@code X-API-Key: <keyId>:<keySecret>} 或
 *       {@code Authorization: ApiKey <keyId>:<keySecret>}。
 *       面向集群内其他节点、CI/CD、第三方系统的配置 API 调用；</li>
 *   <li><b>JWT / 会话令牌</b>（交互式凭证）：{@code Authorization: Bearer <token>} 或 {@code X-Token}。</li>
 * </ol>
 *
 * <p>凭证校验（可能访问数据库 / Redis）统一在弹性线程池执行，避免阻塞 Reactor Netty 事件循环。</p>
 */
@Component
@Order(LocalEndpointAuthWebFilter.ORDER)
public class LocalEndpointAuthWebFilter implements WebFilter, Ordered {

    /** 必须在 Spring Security(-100) 之后语义上互补，但要早于 HandlerMapping；与入口守卫(-300)配合。 */
    public static final int ORDER = -200;

    private static final Logger log = LoggerFactory.getLogger(LocalEndpointAuthWebFilter.class);

    /** 匿名可访问的本地端点（认证入口本身 + 健康检查 + 服务注册协议）。 */
    private static final List<String> ANONYMOUS_PREFIXES = Arrays.asList(
            "/admin/auth/login",
            "/admin/auth/refresh",
            "/admin/auth/verify",
            "/admin/auth/check-session",
            "/api/register",
            "/admin/api/register",
            "/actuator"
    );

    /** 需要管理角色的本地端点前缀。 */
    private static final List<String> ADMIN_PREFIXES = Arrays.asList(
            "/gateway",
            "/admin"
    );

    /** 仅需“已认证”的本地端点前缀。 */
    private static final List<String> AUTHENTICATED_PREFIXES = Arrays.asList(
            "/auth"
    );

    private final SessionManager sessionManager;
    private final ApiKeyService apiKeyService;

    @Value("${gateway.security.local-endpoint-auth.enabled:true}")
    private boolean enabled = true;

    @Value("${gateway.security.local-endpoint-auth.admin-roles:SUPER_ADMIN,SERVICE_ADMIN,ROUTE_ADMIN,ADMIN}")
    private String adminRolesConfig = "SUPER_ADMIN,SERVICE_ADMIN,ROUTE_ADMIN,ADMIN";

    /** 与其他过滤器一致：仅在直连对端为可信代理时采信转发头。 */
    @Value("${gateway.security.trusted-proxies:127.0.0.1,::1,0:0:0:0:0:0:0:1}")
    private String trustedProxiesConfig = "127.0.0.1,::1,0:0:0:0:0:0:0:1";

    private volatile Set<String> adminRoles;

    private volatile List<String> trustedProxies;

    private List<String> trustedProxies() {
        List<String> cached = trustedProxies;
        if (cached == null) {
            cached = ClientIpResolver.parse(trustedProxiesConfig);
            trustedProxies = cached;
        }
        return cached;
    }

    public LocalEndpointAuthWebFilter(SessionManager sessionManager, ApiKeyService apiKeyService) {
        this.sessionManager = sessionManager;
        this.apiKeyService = apiKeyService;
    }

    @Override
    public int getOrder() {
        return ORDER;
    }

    @Override
    public Mono<Void> filter(ServerWebExchange exchange, WebFilterChain chain) {
        if (!enabled) {
            return chain.filter(exchange);
        }

        String path = exchange.getRequest().getURI().getPath();
        if (matchesAny(path, ANONYMOUS_PREFIXES)) {
            return chain.filter(exchange);
        }

        boolean needAdmin = matchesAny(path, ADMIN_PREFIXES);
        boolean needAuthenticated = matchesAny(path, AUTHENTICATED_PREFIXES);
        if (!needAdmin && !needAuthenticated) {
            // 非本地端点：交给网关路由 + AuthFilter 处理
            return chain.filter(exchange);
        }

        ServerHttpRequest request = exchange.getRequest();
        // 凭证校验可能访问 DB / Redis，放到弹性线程池，避免阻塞事件循环
        return Mono.fromCallable(() -> resolveCredentials(request))
                .subscribeOn(Schedulers.boundedElastic())
                .flatMap(credentials -> authorize(exchange, chain, path, needAdmin, credentials));
    }

    private Mono<Void> authorize(ServerWebExchange exchange, WebFilterChain chain, String path,
                                 boolean needAdmin, Credentials credentials) {
        // 1) 机器凭证（API Key）：权限由密钥自身声明
        ApiKeyPrincipal apiKey = credentials.apiKey();
        if (apiKey != null) {
            if (needAdmin && !apiKey.admin()) {
                log.warn("本地端点访问被拒绝(密钥无管理权限): path={}, keyId={}", path, apiKey.keyId());
                return WebResponses.forbidden(exchange.getResponse(), "该 API Key 无管理权限");
            }
            return chain.filter(withIdentity(exchange, apiKey.subject(), apiKey.role()));
        }

        // 2) 交互式凭证（JWT / 会话）
        AuthIdentity identity = credentials.identity();
        if (identity == null) {
            log.warn("本地端点访问被拒绝(未认证): path={}, remote={}", path,
                    exchange.getRequest().getRemoteAddress());
            return WebResponses.unauthorized(exchange.getResponse(), "未认证或令牌无效");
        }

        if (needAdmin && !isAdminRole(identity.role())) {
            log.warn("本地端点访问被拒绝(权限不足): path={}, user={}, role={}",
                    path, identity.username(), identity.role());
            return WebResponses.forbidden(exchange.getResponse(), "权限不足");
        }

        return chain.filter(withIdentity(exchange, identity.username(), identity.role()));
    }

    /** 注入由网关确认过的可信身份头，覆盖任何外部伪造值。 */
    private static ServerWebExchange withIdentity(ServerWebExchange exchange, String subject, String role) {
        ServerHttpRequest mutated = exchange.getRequest().mutate()
                .header("X-User-Id", subject == null ? "" : subject)
                .header("X-User-Role", role == null ? "" : role)
                .build();
        return exchange.mutate().request(mutated).build();
    }

    /**
     * 解析凭证：优先 API Key，其次 JWT / 会话令牌。全部失败返回空凭证。
     */
    private Credentials resolveCredentials(ServerHttpRequest request) {
        ApiKeyPrincipal apiKey = authenticateApiKey(request);
        if (apiKey != null) {
            return new Credentials(apiKey, null);
        }
        return new Credentials(null, authenticate(extractToken(request)));
    }

    /**
     * API Key 认证：{@code X-API-Key} 或 {@code Authorization: ApiKey ...}。
     */
    private ApiKeyPrincipal authenticateApiKey(ServerHttpRequest request) {
        if (apiKeyService == null || !apiKeyService.isEnabled()) {
            return null;
        }
        String rawKey = request.getHeaders().getFirst("X-API-Key");
        if (rawKey == null || rawKey.isBlank()) {
            String authorization = request.getHeaders().getFirst(HttpHeaders.AUTHORIZATION);
            if (authorization != null && authorization.regionMatches(true, 0, "ApiKey ", 0, 7)) {
                rawKey = authorization.substring(7).trim();
            }
        }
        if (rawKey == null || rawKey.isBlank()) {
            return null;
        }
        // 统一走可信代理感知的解析，避免客户端伪造 X-Forwarded-For 绕过按 IP 的风控
        return apiKeyService.authenticate(rawKey, ClientIpResolver.resolve(request, trustedProxies()));
    }

    /**
     * 令牌校验：JWT 验签通过，或为网关会话令牌。
     * 任一环节失败均返回 {@code null}，绝不降级赋予默认角色。
     */
    private AuthIdentity authenticate(String token) {
        if (token == null || token.isBlank()) {
            return null;
        }
        try {
            Claims claims = JwtUtils.parseToken(token);
            if (claims != null) {
                String username = JwtUtils.getUsernameFromToken(token);
                if (username != null && !username.isBlank()) {
                    String role = JwtUtils.getRoleFromToken(token);
                    return new AuthIdentity(username, role == null ? "" : role);
                }
            }
        } catch (Exception e) {
            log.debug("本地端点 JWT 校验失败: {}", e.getMessage());
        }

        SessionManager.SessionInfo session = sessionManager.validateSession(token);
        if (session != null) {
            return new AuthIdentity(session.getUsername(), session.getRole());
        }
        return null;
    }

    private static String extractToken(ServerHttpRequest request) {
        String authorization = request.getHeaders().getFirst(HttpHeaders.AUTHORIZATION);
        if (authorization != null && authorization.regionMatches(true, 0, "Bearer ", 0, 7)) {
            String token = authorization.substring(7).trim();
            if (!token.isEmpty()) {
                return token;
            }
        }
        String xToken = request.getHeaders().getFirst("X-Token");
        if (xToken != null && !xToken.isBlank()) {
            return xToken.trim();
        }
        return null;
    }

    private boolean isAdminRole(String role) {
        if (role == null || role.isBlank()) {
            return false;
        }
        Set<String> roles = adminRoles;
        if (roles == null) {
            roles = parseRoles();
            adminRoles = roles;
        }
        return roles.contains(role.trim().toUpperCase());
    }

    private Set<String> parseRoles() {
        Set<String> result = new HashSet<>();
        if (adminRolesConfig != null) {
            for (String role : adminRolesConfig.split(",")) {
                String trimmed = role.trim().toUpperCase();
                if (!trimmed.isEmpty()) {
                    result.add(trimmed);
                }
            }
        }
        return result;
    }

    /** 按路径段边界匹配前缀，避免 {@code /administer} 误命中 {@code /admin}。 */
    private static boolean matchesAny(String path, List<String> prefixes) {
        for (String prefix : prefixes) {
            if (path.equals(prefix) || path.startsWith(prefix + "/")) {
                return true;
            }
        }
        return false;
    }

    private record AuthIdentity(String username, String role) {
    }

    /** 一次请求解析出的凭证（API Key 与交互式令牌二者最多命中其一）。 */
    private record Credentials(ApiKeyPrincipal apiKey, AuthIdentity identity) {
    }
}
