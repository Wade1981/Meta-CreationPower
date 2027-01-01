package com.elr.gateway.filter;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.cloud.gateway.filter.GatewayFilterChain;
import org.springframework.cloud.gateway.filter.GlobalFilter;
import org.springframework.core.Ordered;
import org.springframework.http.server.reactive.ServerHttpRequest;
import org.springframework.http.server.reactive.ServerHttpResponse;
import org.springframework.stereotype.Component;
import org.springframework.util.AntPathMatcher;
import org.springframework.web.server.ServerWebExchange;
import com.elr.gateway.entity.ApiKeyPrincipal;
import com.elr.gateway.entity.GatewayRouteEntity;
import com.elr.gateway.service.ApiKeyService;
import com.elr.gateway.service.SessionManager;
import com.elr.gateway.utils.ClientIpResolver;
import com.elr.gateway.utils.LocalRoutePersistence;
import com.elr.gateway.utils.JwtUtils;
import io.jsonwebtoken.Claims;
import jakarta.annotation.PostConstruct;
import reactor.core.publisher.Mono;
import reactor.core.scheduler.Schedulers;

import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import com.elr.gateway.utils.ServiceManagerUtil;

/**
 * 认证过滤器（网关路由请求）。
 *
 * <p>作用范围：仅对“命中网关路由”的请求生效（{@code GlobalFilter} 的特性）。
 * 网关自身的本地端点（{@code /admin/**}、{@code /gateway/**}）由 {@code LocalEndpointAuthWebFilter} 负责。</p>
 *
 * <p>支持的凭证：</p>
 * <ol>
 *   <li><b>API Key</b>：{@code X-API-Key: <keyId>:<keySecret>} —— 供集群内节点 / CI / 第三方调用；</li>
 *   <li><b>JWT / 会话令牌</b>：{@code Authorization: Bearer <token>}。</li>
 * </ol>
 *
 * <p>安全要求：令牌必须通过 JWT 签名校验或有效会话校验，任一失败都直接 401，
 * <b>绝不允许降级赋予默认角色</b>。凭证校验可能访问数据库 / Redis，统一在弹性线程池执行。</p>
 */
@Component
@ConfigurationProperties(prefix = "gateway.auth")
public class AuthFilter implements GlobalFilter, Ordered {

    private static final Logger log = LoggerFactory.getLogger(AuthFilter.class);

    /** 内置公开端点前缀。 */
    private static final List<String> BUILTIN_WHITELIST = List.of(
            "/api/test/public/**",
            "/elr_gateway_api/api/test/public/**",
            "/actuator/**"
    );

    private volatile List<String> whitelist = new ArrayList<>();

    /** 来自 application.yml 的追加白名单。 */
    private List<String> configuredWhitelist = new ArrayList<>();

    private final AntPathMatcher pathMatcher = new AntPathMatcher();

    /** 新增：受限前端 API 令牌权限判定专用匹配器（不影响原 pathMatcher 行为）。 */
    private static final AntPathMatcher FRONTEND_PATH_MATCHER = new AntPathMatcher();

    /**
     * 新增：受限前端 API 令牌的短权限名 -> 方法:路径 映射。
     * 仅对非管理级 API Key 生效，且目标路径必须属于应用 API 后缀（/api/**）。
     * 可通过 gateway.security.frontend-api.permissions 覆盖，格式：别名=方法:路径,别名2=方法:路径2
     */
    @Value("${gateway.security.frontend-api.permissions:ui-config:read=GET:/api/ui-config/**}")
    private String frontendApiPermissionsConfig = "ui-config:read=GET:/api/ui-config/**";

    @Autowired
    private LocalRoutePersistence localRoutePersistence;

    @Autowired
    private SessionManager sessionManager;

    @Autowired
    private ApiKeyService apiKeyService;

    /**
     * 可信代理规则（IP / CIDR / *）。只有直连对端命中该列表时，才采信
     * X-Forwarded-For / X-Real-IP，避免客户端伪造来源 IP 绕过按 IP 的风控。
     * 默认包含回环地址，即「网关与 Nginx 同机部署」的常见情形。
     */
    @Value("${gateway.security.trusted-proxies:127.0.0.1,::1,0:0:0:0:0:0:0:1}")
    private String trustedProxiesConfig = "127.0.0.1,::1,0:0:0:0:0:0:0:1";

    private volatile List<String> trustedProxies;

    private List<String> trustedProxies() {
        List<String> cached = trustedProxies;
        if (cached == null) {
            cached = ClientIpResolver.parse(trustedProxiesConfig);
            trustedProxies = cached;
        }
        return cached;
    }

    @PostConstruct
    public void init() {
        reloadWhitelist();
    }

    /**
     * 重建白名单。
     *
     * <p>仅保留真正公开的端点。注意：{@code /gateway/admin/**}、{@code /gateway/dev/**}、
     * {@code /admin/auth/**} 属于网关本地管理端点，历史版本把它们放进白名单会导致管理接口匿名可写。</p>
     *
     * <p>本方法可在路由配置被集群内其他节点更新后调用，实现白名单热重载。</p>
     */
    public void reloadWhitelist() {
        List<String> rebuilt = new ArrayList<>(BUILTIN_WHITELIST);
        if (configuredWhitelist != null) {
            rebuilt.addAll(configuredWhitelist);
        }

        // 从 gateway-routes.json 加载 whitelist: true 的路由
        try {
            List<GatewayRouteEntity> routes = localRoutePersistence.loadRoutes();
            if (routes != null && !routes.isEmpty()) {
                for (GatewayRouteEntity route : routes) {
                    if (Boolean.TRUE.equals(route.getWhitelist())
                            && route.getPathPattern() != null
                            && !route.getPathPattern().isEmpty()) {
                        rebuilt.add(route.getPathPattern());
                        log.info("从配置文件加载白名单路径: {}", route.getPathPattern());
                    }
                }
            }
        } catch (Exception e) {
            log.warn("从配置文件加载白名单失败: {}", e.getMessage());
        }

        // 整体替换，保证读线程看到的一直是完整列表
        this.whitelist = rebuilt;
    }

    public void setWhitelist(List<String> whitelist) {
        this.configuredWhitelist = whitelist != null ? whitelist : new ArrayList<>();
    }

    @Override
    public Mono<Void> filter(ServerWebExchange exchange, GatewayFilterChain chain) {
        ServerHttpRequest request = exchange.getRequest();
        String path = request.getURI().getPath();

        // 白名单放行
        if (isWhitelisted(path)) {
            return chain.filter(exchange);
        }

        // 高并发快路径：X-API-Key 命中本地已认证身份缓存时，全程纯内存，
        // 无需切换到弹性线程池；未命中仍走下方原慢路径，行为完全不变。
        AuthIdentity fastIdentity = resolveIdentityFast(request);
        if (fastIdentity != null) {
            return authorize(exchange, chain, path, fastIdentity)
                    .onErrorResume(e -> {
                        log.warn("网关鉴权异常: path={}, error={}", path, e.getMessage());
                        return unauthorized(exchange.getResponse(), "Token验证失败");
                    });
        }

        // API Key / JWT / 会话校验可能访问 DB、Redis，放到弹性线程池，避免阻塞事件循环。
        // 注意：resolveIdentity 返回 null 表示未认证，必须显式返回 401；
        // 若用 Mono.fromCallable 会将其视为 empty Mono 而跳过 authorize，产生 200 空响应。
        return Mono.defer(() -> {
                    AuthIdentity identity = resolveIdentity(request);
                    return identity == null
                            ? unauthorized(exchange.getResponse(), "未登录或Token已过期")
                            : authorize(exchange, chain, path, identity);
                })
                .subscribeOn(Schedulers.boundedElastic())
                .onErrorResume(e -> {
                    log.warn("网关鉴权异常: path={}, error={}", path, e.getMessage());
                    return unauthorized(exchange.getResponse(), "Token验证失败");
                });
    }

    private Mono<Void> authorize(ServerWebExchange exchange, GatewayFilterChain chain,
                                 String path, AuthIdentity identity) {
        ServerHttpRequest request = exchange.getRequest();

        if (identity == null) {
            log.warn("网关鉴权失败: path={}, remote={}", path, request.getRemoteAddress());
            return unauthorized(exchange.getResponse(), "未登录或Token已过期");
        }

        try {
            // 获取服务ID
            String serviceId = request.getHeaders().getFirst("X-Service-Id");
            if (serviceId != null && !serviceId.isEmpty()) {
                // 解密服务ID
                String decryptedServiceId = ServiceManagerUtil.decryptServiceId(serviceId);
                // 验证服务ID是否符合规则（管理级凭证跳过验证）
                if (!identity.apiKeyAdmin() && !ServiceManagerUtil.validateServiceId(decryptedServiceId)) {
                    return forbidden(exchange.getResponse(), "无效的服务ID");
                }
                // 检查用户是否有权限访问该服务
                if (!identity.apiKeyAdmin() && !hasServicePermission(identity.role(), decryptedServiceId)) {
                    return forbidden(exchange.getResponse(), "无权访问该服务");
                }
                serviceId = decryptedServiceId;
            }

            // 权限检查（管理级 API Key 的权限由密钥自身声明，跳过路径级角色校验）
            // 新增：非管理级身份在原角色判定未放行时，可再按「管理员发放的受限前端 API 令牌」判定，
            // 仅放行 /api/** 应用 API 后缀；原有 hasPermission 判定与语义完全保留。
            if (!identity.apiKeyAdmin()
                    && !hasPermission(identity.role(), path)
                    && !hasFrontendApiPermission(identity.permissions(), path,
                            request.getMethod().name(), frontendApiPermissionsConfig)) {
                return forbidden(exchange.getResponse(), "权限不足");
            }

            ServerHttpRequest mutatedRequest = request.mutate()
                    .header("X-User-Id", identity.username())
                    .header("X-User-Role", identity.role())
                    .header("X-Service-Id", serviceId)
                    .build();

            return chain.filter(exchange.mutate().request(mutatedRequest).build());

        } catch (Exception e) {
            log.warn("Token 验证失败: {}", e.getMessage());
            return unauthorized(exchange.getResponse(), "Token验证失败");
        }
    }

    /**
     * 纯内存快速路径：仅当 API Key 命中已认证身份缓存时返回身份，否则返回 null 交由慢路径处理。
     * 不做任何 I/O，不修改原有 401 / 403 语义。
     */
    private AuthIdentity resolveIdentityFast(ServerHttpRequest request) {
        if (apiKeyService == null || !apiKeyService.isEnabled()) {
            return null;
        }
        String rawKey = rawApiKey(request);
        if (rawKey == null) {
            return null;
        }
        String clientIp = ClientIpResolver.resolve(request, trustedProxies());
        ApiKeyPrincipal apiKey = apiKeyService.peekAuthenticated(rawKey, clientIp);
        if (apiKey == null) {
            return null;
        }
        return new AuthIdentity(apiKey.subject(), apiKey.role(), apiKey.admin(), apiKey.permissions());
    }

    private static String rawApiKey(ServerHttpRequest request) {
        String rawKey = request.getHeaders().getFirst("X-API-Key");
        if (rawKey == null || rawKey.isBlank()) {
            String authorization = request.getHeaders().getFirst("Authorization");
            if (authorization != null && authorization.regionMatches(true, 0, "ApiKey ", 0, 7)) {
                rawKey = authorization.substring(7).trim();
            }
        }
        return rawKey == null || rawKey.isBlank() ? null : rawKey;
    }

    /**
     * 解析凭证：优先 API Key（机器凭证），其次 JWT / 会话令牌（交互式凭证）。
     */
    private AuthIdentity resolveIdentity(ServerHttpRequest request) {
        ApiKeyPrincipal apiKey = authenticateApiKey(request);
        if (apiKey != null) {
            return new AuthIdentity(apiKey.subject(), apiKey.role(), apiKey.admin(), apiKey.permissions());
        }

        String authHeader = request.getHeaders().getFirst("Authorization");
        if (authHeader == null || !authHeader.startsWith("Bearer ")) {
            return null;
        }
        return authenticate(authHeader.substring(7).trim());
    }

    /**
     * API Key 认证：{@code X-API-Key} 或 {@code Authorization: ApiKey <keyId>:<keySecret>}。
     */
    private ApiKeyPrincipal authenticateApiKey(ServerHttpRequest request) {
        if (apiKeyService == null || !apiKeyService.isEnabled()) {
            return null;
        }
        String rawKey = request.getHeaders().getFirst("X-API-Key");
        if (rawKey == null || rawKey.isBlank()) {
            String authorization = request.getHeaders().getFirst("Authorization");
            if (authorization != null && authorization.regionMatches(true, 0, "ApiKey ", 0, 7)) {
                rawKey = authorization.substring(7).trim();
            }
        }
        if (rawKey == null || rawKey.isBlank()) {
            return null;
        }
        // 经 Nginx 后 getRemoteAddress() 恒为代理地址，必须走可信代理感知的解析，
        // 否则按 IP 绑定的 API Key 会全部校验失败、按 IP 的限流也会失效。
        String clientIp = ClientIpResolver.resolve(request, trustedProxies());
        ApiKeyPrincipal principal = apiKeyService.authenticate(rawKey, clientIp);
        if (principal != null) {
            apiKeyService.rememberAuthenticated(rawKey, clientIp, principal);
        }
        return principal;
    }

    /**
     * 令牌校验：JWT 验签通过，或为有效的网关会话令牌。
     *
     * <p>历史实现只判断“长度 ≥ 10 且包含点”，并用解析失败兜底为 {@code ROUTE_ADMIN}，
     * 导致任意形如 {@code aaaaaaaaaa.bbbbbbbbbb} 的字符串即可获得路由管理员权限。
     * 现在任一环节失败均返回 {@code null}，调用方直接 401。</p>
     */
    private AuthIdentity authenticate(String token) {
        if (token == null || token.isEmpty()) {
            return null;
        }
        try {
            Claims claims = JwtUtils.parseToken(token);
            if (claims != null) {
                String username = JwtUtils.getUsernameFromToken(token);
                if (username != null && !username.isBlank()) {
                    String role = JwtUtils.getRoleFromToken(token);
                    return new AuthIdentity(username, role == null ? "" : role, false);
                }
            }
        } catch (Exception e) {
            log.debug("JWT 校验失败: {}", e.getMessage());
        }

        SessionManager.SessionInfo session = sessionManager.validateSession(token);
        if (session != null) {
            return new AuthIdentity(session.getUsername(),
                    session.getRole() == null ? "" : session.getRole(), false);
        }
        return null;
    }

    /**
     * 已通过网关校验的身份。
     *
     * @param apiKeyAdmin 是否为具备管理权限的 API Key（机器凭证），
     *                    为 true 时权限由密钥自身声明，不再做路径级角色校验
     */
    private record AuthIdentity(String username, String role, boolean apiKeyAdmin,
                                Set<String> permissions) {
        /** 保留原有三参构造，兼容一切既有调用点。 */
        private AuthIdentity(String username, String role, boolean apiKeyAdmin) {
            this(username, role, apiKeyAdmin, Set.of());
        }
    }

    /**
     * 检查用户是否有权限访问指定路径
     * 规则：只要是登录成功的管理员（在会话期内），就可以访问管理路径
     */
    private boolean hasPermission(String role, String path) {
        log.debug("管理员权限检查: role={}, path={}", role, path);

        // 只要是登录成功的管理员，在会话期内就可以访问这些管理路径
        if (path.startsWith("/gateway/routes") ||
            path.startsWith("/gateway/services") ||
            path.startsWith("/gateway/admin")) {
            // 只要有有效的 Token（role 不为 null 且不是匿名用户），就放行
            return role != null && !role.isEmpty() && !"ANONYMOUS".equals(role);
        }

        // 其他路径继续使用角色检查
        if ("SUPER_ADMIN".equals(role)) {
            return true;
        }

        // 微服务管理员权限
        if ("SERVICE_ADMIN".equals(role)) {
            // 可以访问微服务和路由相关接口
            return path.startsWith("/gateway/services") ||
                   path.startsWith("/gateway/clients") ||
                   path.startsWith("/gateway/routes") ||
                   path.startsWith("/api/test/protected");
        }

        // 路由管理员权限
        if ("ROUTE_ADMIN".equals(role)) {
            // 可以访问路由和服务相关接口
            return path.startsWith("/gateway/routes") ||
                   path.startsWith("/gateway/services") ||
                   path.startsWith("/api/test/protected");
        }

        return false;
    }

    /**
     * 新增：受限前端 API 令牌权限判定（仅放行应用 API 后缀 {@code /api/**}）。
     *
     * <p>管理员通过 {@code /gateway/api-keys} 发放非管理级密钥时，可在 permissions 中声明：</p>
     * <ol>
     *   <li>短权限别名，如 {@code ui-config:read}，由 {@code frontendApiPermissionsConfig}
     *       翻译为 {@code GET:/api/ui-config/**}；</li>
     *   <li>显式 {@code METHOD:/api/...} 规则，如 {@code GET:/api/ui-config/**}；</li>
     *   <li>纯路径规则 {@code /api/...}，仅放行 GET / HEAD / OPTIONS 只读方法。</li>
     * </ol>
     * 任何指向 {@code /gateway/**}、{@code /admin/**}、{@code /actuator/**} 或非 {@code /api/**}
     * 的声明一律不生效，因此受限前端令牌不可能获得网关管理端点权限。
     */
    static boolean hasFrontendApiPermission(Set<String> permissions, String path, String method,
                                            String mappingConfig) {
        if (permissions == null || permissions.isEmpty() || path == null || !path.startsWith("/api/")) {
            return false;
        }
        if (isManagementPath(path)) {
            return false;
        }
        String httpMethod = method == null ? "" : method.trim().toUpperCase();
        Set<String> rules = new LinkedHashSet<>(permissions);
        if (mappingConfig != null && !mappingConfig.isBlank()) {
            for (String entry : mappingConfig.split(",")) {
                int eq = entry.indexOf('=');
                if (eq > 0 && eq < entry.length() - 1) {
                    String alias = entry.substring(0, eq).trim();
                    String rule = entry.substring(eq + 1).trim();
                    if (permissions.contains(alias)) {
                        rules.add(rule);
                    }
                }
            }
        }
        for (String rawRule : rules) {
            if (rawRule == null || rawRule.isBlank()) {
                continue;
            }
            String rule = rawRule.trim().replace("[", "").replace("]", "").replace("\"", "");
            String requiredMethod = null;
            String pattern = rule;
            int colon = rule.indexOf(':');
            if (colon > 0 && rule.substring(0, colon).matches("[A-Za-z]+")
                    && rule.substring(colon + 1).startsWith("/")) {
                requiredMethod = rule.substring(0, colon).toUpperCase();
                pattern = rule.substring(colon + 1).trim();
            }
            if (!pattern.startsWith("/api/") || isManagementPath(pattern)) {
                continue;
            }
            if (requiredMethod != null) {
                boolean methodMatched = requiredMethod.equals(httpMethod)
                        || ("GET".equals(requiredMethod) && "HEAD".equals(httpMethod));
                if (methodMatched && FRONTEND_PATH_MATCHER.match(pattern, path)) {
                    return true;
                }
            } else if (("GET".equals(httpMethod) || "HEAD".equals(httpMethod) || "OPTIONS".equals(httpMethod))
                    && FRONTEND_PATH_MATCHER.match(pattern, path)) {
                return true;
            }
        }
        return false;
    }

    private static boolean isManagementPath(String path) {
        return path.equals("/gateway") || path.startsWith("/gateway/")
                || path.equals("/admin") || path.startsWith("/admin/")
                || path.equals("/actuator") || path.startsWith("/actuator/");
    }

    /**
     * 检查用户是否有权限访问指定服务
     */
    private boolean hasServicePermission(String role, String serviceId) {
        // 超级管理员拥有所有权限
        if ("SUPER_ADMIN".equals(role)) {
            return true;
        }

        // 微服务管理员可以访问所有服务
        if ("SERVICE_ADMIN".equals(role)) {
            return true;
        }

        // 路由管理员只能访问指定的服务
        if ("ROUTE_ADMIN".equals(role)) {
            // 这里可以根据实际需求配置路由管理员可以访问的服务列表
            // 目前允许访问测试服务
            return "elr-gateway-test".equals(serviceId);
        }

        return false;
    }

    private Mono<Void> forbidden(ServerHttpResponse response, String message) {
        return WebResponses.forbidden(response, message);
    }

    private boolean isWhitelisted(String path) {
        List<String> patterns = whitelist;
        if (patterns == null) return false;
        return patterns.stream().anyMatch(pattern -> {
            if (pattern.contains("**")) {
                String regex = pattern.replace("**", ".*");
                return path.matches(regex) || pathMatcher.match(pattern, path);
            }
            return path.equals(pattern) || pathMatcher.match(pattern, path);
        });
    }

    private Mono<Void> unauthorized(ServerHttpResponse response, String message) {
        return WebResponses.unauthorized(response, message);
    }

    @Override
    public int getOrder() {
        return -100; // 优先级最高
    }
}
