package com.elr.nginx.proxy;

import com.elr.nginx.cache.StaticCacheService;
import com.elr.nginx.config.ElrNginxProperties;
import com.elr.nginx.limit.PerIpConnectionLimiter;
import com.elr.nginx.limit.TokenBucketRateLimiter;
import com.elr.nginx.log.AccessLogService;
import com.elr.nginx.support.ClientIpSupport;
import com.elr.nginx.upstream.Upstream;
import com.elr.nginx.upstream.UpstreamRegistry;
import com.elr.nginx.upstream.UpstreamServer;
import io.netty.buffer.Unpooled;
import io.netty.handler.codec.http.HttpHeaderNames;
import io.netty.handler.codec.http.HttpMethod;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.core.Ordered;
import org.springframework.core.io.buffer.DataBuffer;
import org.springframework.core.io.buffer.DataBufferFactory;
import org.springframework.core.io.buffer.DataBufferUtils;
import org.springframework.core.io.buffer.NettyDataBufferFactory;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.MediaType;
import org.springframework.http.server.reactive.ServerHttpRequest;
import org.springframework.http.server.reactive.ServerHttpResponse;
import org.springframework.stereotype.Component;
import org.springframework.web.server.ServerWebExchange;
import org.springframework.web.server.WebFilter;
import org.springframework.web.server.WebFilterChain;
import reactor.core.publisher.Flux;
import reactor.core.publisher.Mono;
import reactor.netty.ByteBufFlux;
import reactor.netty.http.client.HttpClient;
import reactor.netty.http.client.HttpClientResponse;

import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

/**
 * 第二关核心：HTTP 反向代理 WebFilter。
 *
 * <p>职责链（按顺序）：本地路径放行 → 限流/连接数 → WebSocket 放行 → 缓存读 →
 * 上游选路 → 请求体聚合（含 413 保护）→ 转发 → 重试 → 响应写回/缓存写。</p>
 *
 * <p><b>为什么不用 Spring Cloud Gateway 现成的组件：</b>第二关要求"自主可控"，
 * 不能依赖 Gateway 的实现；而 WebFlux 的 {@link WebFilter} 是 Spring 框架原语，
 * 结合 Reactor Netty 可以完整控制连接池、Header、超时、重试、缓存、日志。</p>
 */
@Component
public class EdgeProxyWebFilter implements WebFilter, Ordered {

    private static final Logger log = LoggerFactory.getLogger(EdgeProxyWebFilter.class);

    public static final int ORDER = -100;

    private static final byte[] EMPTY_BODY = new byte[0];

    private final ElrNginxProperties properties;
    private final UpstreamRegistry registry;
    private final TokenBucketRateLimiter rateLimiter;
    private final PerIpConnectionLimiter connectionLimiter;
    private final StaticCacheService cache;
    private final AccessLogService accessLog;
    private final HttpClient client;
    private final List<String> trustedProxies;

    public EdgeProxyWebFilter(ElrNginxProperties properties, UpstreamRegistry registry,
                              TokenBucketRateLimiter rateLimiter, PerIpConnectionLimiter connectionLimiter,
                              StaticCacheService cache, AccessLogService accessLog,
                              ProxyClientFactory clientFactory) {
        this.properties = properties;
        this.registry = registry;
        this.rateLimiter = rateLimiter;
        this.connectionLimiter = connectionLimiter;
        this.cache = cache;
        this.accessLog = accessLog;
        this.client = clientFactory.httpClient();
        this.trustedProxies = ClientIpSupport.parseAndNormalize(properties.getRealIp().getTrustedProxies());
    }

    @Override
    public int getOrder() {
        return ORDER;
    }

    @Override
    public Mono<Void> filter(ServerWebExchange exchange, WebFilterChain chain) {
        ServerHttpRequest request = exchange.getRequest();
        String path = request.getPath().value();
        String adminPrefix = properties.getAdmin().getPathPrefix();

        // 本地路径（管理面 / 探针 / actuator）放行给后面
        if (registry.isLocalPath(path, adminPrefix)) {
            return chain.filter(exchange);
        }
        // WebSocket 路径交给 WebSocket 处理器
        if (properties.getWs().isEnabled() && registry.isWebSocketPath(path)) {
            return chain.filter(exchange);
        }

        ProxyContext ctx = new ProxyContext(exchange);

        // ---- 安全：先限流、再占并发，避免慢连接占满连接池 ----
        ElrNginxProperties.Limits.Rate rate = properties.getLimits().getRate();
        ElrNginxProperties.Limits.StrictPath strictPath = rateLimiter.matchStrictPath(path);
        String rateKey = strictPath != null ? ctx.clientIp + "@" + path : ctx.clientIp;
        int rps = strictPath != null ? strictPath.getRps() : rate.getDefaultRps();
        int burst = strictPath != null ? strictPath.getBurst() : rate.getDefaultBurst();

        if (rate.isEnabled() && !rateLimiter.tryAcquire(rateKey, rps, burst)) {
            return finishWithError(exchange, ctx, HttpStatus.TOO_MANY_REQUESTS, "RATE_LIMITED",
                    "请求过于频繁，请稍后再试");
        }

        if (properties.getLimits().getConnection().isEnabled()
                && !connectionLimiter.tryAcquire(ctx.clientIp, properties.getLimits().getConnection().getMaxPerIp())) {
            return finishWithError(exchange, ctx, HttpStatus.SERVICE_UNAVAILABLE, "CONNECTION_LIMIT",
                    "单 IP 并发连接数超限");
        }

        return doProxy(exchange, ctx)
                .doFinally(sig -> connectionLimiter.release(ctx.clientIp));
    }

    /**
     * 主体代理逻辑。
     */
    private Mono<Void> doProxy(ServerWebExchange exchange, ProxyContext ctx) {
        ServerHttpRequest request = exchange.getRequest();

        // 1) 缓存读（只读；写缓存在响应成功后）
        String cacheKey = null;
        StaticCacheService.Entry cached = null;
        if (cache.cacheableRequest(request)) {
            cacheKey = cache.buildKey(request);
            cached = cache.get(cacheKey);
            if (cached != null) {
                return serveFromCache(exchange, ctx, cacheKey, cached);
            }
        }
        final String finalCacheKey = cacheKey;

        // 2) 上游选路
        Upstream upstream = registry.resolveUpstream(ctx.path);
        if (upstream == null) {
            return finishWithError(exchange, ctx, HttpStatus.SERVICE_UNAVAILABLE, "NO_UPSTREAM",
                    "未找到可用的上游服务");
        }
        ctx.upstreamName = upstream.getName();

        // 3) 聚合请求体（413 保护）
        return readBody(request)
                .flatMap(bodyBytes -> {
                    UpstreamServer first = upstream.pick();
                    if (first == null) {
                        return finishWithError(exchange, ctx, HttpStatus.SERVICE_UNAVAILABLE, "NO_AVAILABLE_NODE",
                                "上游无可用节点");
                    }
                    List<UpstreamServer> candidates = new ArrayList<>();
                    candidates.add(first);
                    candidates.addAll(upstream.pickAlternatives(first, properties.getProxy().getNextUpstreamTries() - 1));
                    return attempt(exchange, ctx, upstream, candidates, 0, bodyBytes, finalCacheKey);
                })
                .onErrorResume(PayloadTooLargeException.class, e -> finishWithError(exchange, ctx,
                        HttpStatus.PAYLOAD_TOO_LARGE, "PAYLOAD_TOO_LARGE",
                        "请求体超过 " + properties.getProxy().getMaxRequestBodyBytes() + " 字节"));
    }

    /**
     * 顺序尝试候选节点，失败自动换下一个。
     */
    private Mono<Void> attempt(ServerWebExchange exchange, ProxyContext ctx, Upstream upstream,
                               List<UpstreamServer> candidates, int index, byte[] bodyBytes, String cacheKey) {
        if (index >= candidates.size()) {
            return finishWithError(exchange, ctx, HttpStatus.BAD_GATEWAY, "UPSTREAM_UNAVAILABLE",
                    "上游服务暂时不可用");
        }
        UpstreamServer server = candidates.get(index);
        if (!server.tryAcquire()) {
            return attempt(exchange, ctx, upstream, candidates, index + 1, bodyBytes, cacheKey);
        }
        ctx.attempt = index + 1;
        ctx.upstream = server.authority();
        server.onRequestStart();

        String uri = buildUpstreamUri(exchange.getRequest(), server);
        HttpMethod nettyMethod = HttpMethod.valueOf(exchange.getRequest().getMethod().name());

        return sendRequest(exchange, ctx, server, nettyMethod, uri, bodyBytes, cacheKey)
                .doFinally(sig -> server.release())
                .onErrorResume(error -> {
                    boolean ejected = server.onFailure(error.getMessage());
                    if (ejected) {
                        log.warn("上游节点【被动熔断】: {} 在 {}ms 窗口内满足 {} 次失败，已临时摘除",
                                server, upstream.getFailTimeoutMs(), upstream.getMaxFails());
                    }
                    boolean responseCommitted = exchange.getResponse().isCommitted();
                    if (!responseCommitted && index + 1 < candidates.size()) {
                        log.warn("转发到 {} 失败，尝试下一节点: {}（原因：{}）",
                                server, candidates.get(index + 1).authority(), error.getMessage());
                        return attempt(exchange, ctx, upstream, candidates, index + 1, bodyBytes, cacheKey);
                    }
                    return handleFinalFailure(exchange, ctx, error, responseCommitted);
                });
    }

    private Mono<Void> sendRequest(ServerWebExchange exchange, ProxyContext ctx, UpstreamServer server,
                                   HttpMethod nettyMethod, String uri, byte[] bodyBytes, String cacheKey) {
        ServerHttpRequest request = exchange.getRequest();
        ServerHttpResponse response = exchange.getResponse();
        boolean directPeerTrusted = ClientIpSupport.isTrusted(request, trustedProxies);
        String priorXff = request.getHeaders().getFirst("X-Forwarded-For");

        String xffPrefix = ProxyHeaders.usableForwardedForPrefix(directPeerTrusted, priorXff);
        String xff = xffPrefix == null ? ctx.clientIp : xffPrefix + " " + ctx.clientIp;
        String host = originalHost(request);

        return client.request(nettyMethod)
                .uri(uri)
                .send((outReq, out) -> {
                    io.netty.handler.codec.http.HttpHeaders headers = outReq.requestHeaders();
                    // 复制并清洗请求头
                    copyRequestHeaders(request.getHeaders(), headers);
                    // 转发头覆盖（安全关键）
                    headers.set("X-Real-IP", ctx.clientIp);
                    headers.set("X-Forwarded-For", xff);
                    headers.set("X-Forwarded-Proto", ctx.tls ? "https" : "http");
                    headers.set("X-Forwarded-Port", forwardedPort(request, ctx.tls));
                    headers.set("X-Forwarded-Host", host);
                    headers.set(properties.getProxy().getRequestIdHeader(), ctx.requestId);
                    if (properties.getProxy().isPreserveHost()) {
                        headers.set(HttpHeaders.HOST, host);
                    }
                    if (bodyBytes.length > 0) {
                        headers.set(HttpHeaderNames.CONTENT_LENGTH, String.valueOf(bodyBytes.length));
                        return out.send(Flux.defer(() -> Flux.just(Unpooled.wrappedBuffer(bodyBytes))));
                    } else {
                        headers.remove(HttpHeaderNames.CONTENT_LENGTH);
                        headers.remove(HttpHeaderNames.TRANSFER_ENCODING);
                        return out;
                    }
                })
                .response((upstreamResp, bodyFlux) -> writeResponse(exchange, ctx, upstreamResp, bodyFlux, cacheKey).flux())
                .then();
    }

    /**
     * 写响应。流式优先；可缓存路径才聚合写缓存。
     */
    private Mono<Void> writeResponse(ServerWebExchange exchange, ProxyContext ctx,
                                     HttpClientResponse upstreamResp, ByteBufFlux bodyFlux, String cacheKey) {
        ServerHttpResponse response = exchange.getResponse();
        int status = upstreamResp.status().code();
        ctx.status = status;
        response.setStatusCode(HttpStatusCode.valueOf(status));

        io.netty.handler.codec.http.HttpHeaders nettyHeaders = upstreamResp.responseHeaders();
        copyResponseHeaders(nettyHeaders, response.getHeaders());
        addSecurityHeaders(response.getHeaders());

        // 缓存候选判定（只看状态和长度）
        long cl = contentLength(nettyHeaders);
        boolean shouldCache = cacheKey != null
                && cache.cacheableResponse(status, cl >= 0 && cl <= Integer.MAX_VALUE ? (int) cl : 0);

        // 304：如果 ETag 命中且上游没改，上游回 304，这里直接转发即可；后续逻辑自然 body 为空
        if (shouldCache && status == 200 && cacheKey != null) {
            return bodyFlux.aggregate()
                    .asByteArray()
                    .defaultIfEmpty(EMPTY_BODY)
                    .flatMap(bodyBytes -> {
                        String contentType = nettyHeaders.get(HttpHeaderNames.CONTENT_TYPE);
                        cache.put(cacheKey, StaticCacheService.defaultContentType(contentType), bodyBytes);
                        ctx.bytes = bodyBytes.length;
                        return writeBody(response, bodyBytes, ctx);
                    })
                    .doOnSuccess(v -> ctx.markSuccess());
        }

        // 流式转发（常见路径）
        if (cl >= 0) {
            ctx.bytes = cl;
        }
        DataBufferFactory factory = response.bufferFactory();
        NettyDataBufferFactory nettyFactory = (NettyDataBufferFactory) factory;
        Flux<DataBuffer> outFlux = bodyFlux
                .retain()
                .map(buf -> (DataBuffer) nettyFactory.wrap(buf))
                .doOnNext(buf -> ctx.bytes += buf.readableByteCount());
        return response.writeWith(outFlux)
                .doOnSuccess(v -> ctx.markSuccess());
    }

    // ==================================================================
    // 缓存响应
    // ==================================================================

    private Mono<Void> serveFromCache(ServerWebExchange exchange, ProxyContext ctx,
                                      String cacheKey, StaticCacheService.Entry cached) {
        ServerHttpResponse response = exchange.getResponse();
        ctx.cache = "HIT";
        ctx.upstream = "CACHE";
        ctx.status = 200;

        if (cache.etagMatches(exchange.getRequest(), cached)) {
            ctx.cache = "HIT-304";
            response.setStatusCode(HttpStatus.NOT_MODIFIED);
            addSecurityHeaders(response.getHeaders());
            response.getHeaders().set(HttpHeaders.ETAG, cached.etag());
            return response.setComplete().doOnSuccess(v -> ctx.markSuccess());
        }

        response.setStatusCode(HttpStatus.OK);
        response.getHeaders().setContentType(MediaType.parseMediaType(cached.contentType()));
        response.getHeaders().set(HttpHeaders.ETAG, cached.etag());
        addSecurityHeaders(response.getHeaders());
        byte[] body = cached.body();
        ctx.bytes = body.length;
        return writeBody(response, body, ctx);
    }

    // ==================================================================
    // 请求/响应体处理
    // ==================================================================

    /**
     * 聚合请求体，带最大长度保护。GET/HEAD/DELETE/OPTIONS 且明确无体时短路。
     */
    private Mono<byte[]> readBody(ServerHttpRequest request) {
        String method = request.getMethod().name().toUpperCase();
        long contentLength = request.getHeaders().getContentLength();
        int max = properties.getProxy().getMaxRequestBodyBytes();

        if ((method.equals("GET") || method.equals("HEAD") || method.equals("DELETE") || method.equals("OPTIONS"))
                && contentLength <= 0
                && request.getHeaders().getFirst(HttpHeaders.TRANSFER_ENCODING) == null) {
            return Mono.just(EMPTY_BODY);
        }
        if (contentLength > max) {
            return Mono.error(new PayloadTooLargeException("请求体超过 " + max + " 字节"));
        }
        if (contentLength == 0) {
            return Mono.just(EMPTY_BODY);
        }
        return DataBufferUtils.join(request.getBody(), max)
                .map(buf -> {
                    byte[] bytes = new byte[buf.readableByteCount()];
                    buf.read(bytes);
                    DataBufferUtils.release(buf);
                    return bytes;
                })
                .defaultIfEmpty(EMPTY_BODY)
                .onErrorMap(Exception.class, e -> new PayloadTooLargeException("请求体超过 " + max + " 字节", e));
    }

    private Mono<Void> writeBody(ServerHttpResponse response, byte[] body, ProxyContext ctx) {
        response.getHeaders().setContentLength(body.length);
        DataBuffer buffer = response.bufferFactory().wrap(body);
        return response.writeWith(Mono.just(buffer))
                .doOnSuccess(v -> ctx.markSuccess());
    }

    // ==================================================================
    // Header 治理
    // ==================================================================

    private void copyRequestHeaders(HttpHeaders springHeaders, io.netty.handler.codec.http.HttpHeaders target) {
        springHeaders.forEach((name, values) -> {
            String lower = name.toLowerCase();
            if (!ProxyHeaders.forwardable(lower)) {
                return;
            }
            target.set(name, values);
        });
    }

    private void copyResponseHeaders(io.netty.handler.codec.http.HttpHeaders nettyHeaders, HttpHeaders target) {
        nettyHeaders.forEach(entry -> {
            String lower = entry.getKey().toLowerCase();
            if (ProxyHeaders.isHopByHop(lower)) {
                return;
            }
            target.add(entry.getKey(), entry.getValue());
        });
    }

    private void addSecurityHeaders(HttpHeaders headers) {
        setHeaderIfAbsent(headers, "X-Content-Type-Options", "nosniff");
        setHeaderIfAbsent(headers, "X-Frame-Options", "DENY");
        setHeaderIfAbsent(headers, "Referrer-Policy", "strict-origin-when-cross-origin");
        setHeaderIfAbsent(headers, "X-DNS-Prefetch-Control", "off");
        setHeaderIfAbsent(headers, "Server", "ELR-Nginx");
    }

    private static void setHeaderIfAbsent(HttpHeaders headers, String name, String value) {
        if (!headers.containsKey(name)) {
            headers.set(name, value);
        }
    }

    private String originalHost(ServerHttpRequest request) {
        String host = request.getHeaders().getFirst(HttpHeaders.HOST);
        return host == null || host.isBlank() ? "-" : host;
    }

    private String forwardedPort(ServerHttpRequest request, boolean tls) {
        String host = request.getHeaders().getFirst(HttpHeaders.HOST);
        if (host != null && host.contains(":")) {
            return host.substring(host.indexOf(':') + 1);
        }
        return tls ? "443" : "80";
    }

    private String buildUpstreamUri(ServerHttpRequest request, UpstreamServer server) {
        String rawPath = request.getURI().getRawPath();
        String rawQuery = request.getURI().getRawQuery();
        return "http://" + server.authority() + rawPath + (rawQuery == null || rawQuery.isEmpty() ? "" : "?" + rawQuery);
    }

    private long contentLength(io.netty.handler.codec.http.HttpHeaders headers) {
        String value = headers.get(HttpHeaderNames.CONTENT_LENGTH);
        if (value == null) {
            return -1;
        }
        try {
            return Long.parseLong(value);
        } catch (NumberFormatException e) {
            return -1;
        }
    }

    // ==================================================================
    // 错误处理
    // ==================================================================

    private Mono<Void> finishWithError(ServerWebExchange exchange, ProxyContext ctx,
                                       HttpStatus status, String code, String message) {
        ctx.status = status.value();
        ctx.error = message;
        return writeError(exchange, status, code, message, ctx.requestId)
                .doOnSuccess(v -> ctx.markSuccess());
    }

    private Mono<Void> handleFinalFailure(ServerWebExchange exchange, ProxyContext ctx,
                                          Throwable error, boolean responseCommitted) {
        String cause = error.getMessage();
        log.warn("上游最终不可达：path={}, upstream={}, error={}", ctx.path, ctx.upstream, cause);
        ctx.error = cause;
        if (responseCommitted) {
            return Mono.error(error);
        }
        return finishWithError(exchange, ctx, HttpStatus.BAD_GATEWAY, "UPSTREAM_ERROR",
                "上游服务暂时不可用");
    }

    private Mono<Void> writeError(ServerWebExchange exchange, HttpStatus status, String code,
                                  String message, String requestId) {
        ServerHttpResponse response = exchange.getResponse();
        response.setStatusCode(status);
        response.getHeaders().setContentType(MediaType.APPLICATION_JSON);
        response.getHeaders().set("X-Edge-Error", code);
        response.getHeaders().set(properties.getProxy().getRequestIdHeader(), requestId);
        addSecurityHeaders(response.getHeaders());
        String json = "{\"success\":false,\"code\":\"" + escapeJson(code)
                + "\",\"message\":\"" + escapeJson(message)
                + "\",\"requestId\":\"" + escapeJson(requestId) + "\"}";
        byte[] bytes = json.getBytes(StandardCharsets.UTF_8);
        response.getHeaders().setContentLength(bytes.length);
        return response.writeWith(Mono.just(response.bufferFactory().wrap(bytes)));
    }

    private static String escapeJson(String value) {
        if (value == null) {
            return "";
        }
        return value.replace("\\", "\\\\")
                .replace("\"", "\\\"")
                .replace("\n", "\\n")
                .replace("\r", "\\r");
    }

    /** 请求ID最大长度：防止超长头撑爆日志与内存。 */
    private static final int MAX_REQUEST_ID_LENGTH = 64;

    /**
     * 归一化请求ID：过滤控制字符并限长；缺失或全非法时生成新值。
     *
     * <p><b>为什么必须有兜底：</b>{@code X-Request-Id} 按设计由「首个入口」生成，而第二关通常
     * 就是首个入口。若外部未携带该头而又直接透传 {@code null}，Netty 写请求头会抛
     * {@code NullPointerException: value}，表现为所有代理请求 502。</p>
     *
     * <p>只保留可打印 ASCII：头值含 CR/LF 属于头注入，Netty 同样会拒绝并断连。</p>
     */
    private static String sanitizeRequestId(String raw) {
        if (raw == null) {
            return newRequestId();
        }
        StringBuilder sb = new StringBuilder(Math.min(raw.length(), MAX_REQUEST_ID_LENGTH));
        for (int i = 0; i < raw.length() && sb.length() < MAX_REQUEST_ID_LENGTH; i++) {
            char c = raw.charAt(i);
            if (c > 0x20 && c < 0x7F) {
                sb.append(c);
            }
        }
        return sb.length() == 0 ? newRequestId() : sb.toString();
    }

    /** 生成新的请求ID（与 Nginx {@code $request_id} 同为 32 位十六进制）。 */
    private static String newRequestId() {
        return UUID.randomUUID().toString().replace("-", "");
    }

    // ==================================================================
    // 上下文
    // ==================================================================

    private final class ProxyContext {
        final String requestId;
        final String clientIp;
        final String method;
        final String path;
        final String query;
        final String userAgent;
        final boolean tls;
        final long startNanos;

        String upstream = "-";
        String upstreamName = "-";
        int status;
        String cache = "MISS";
        long bytes;
        int attempt = 1;
        String error;
        boolean success;

        ProxyContext(ServerWebExchange exchange) {
            ServerHttpRequest request = exchange.getRequest();
            this.requestId = sanitizeRequestId(
                    request.getHeaders().getFirst(properties.getProxy().getRequestIdHeader()));
            this.clientIp = ClientIpSupport.resolve(request, trustedProxies);
            this.method = request.getMethod().name();
            this.path = request.getPath().value();
            this.query = request.getURI().getRawQuery();
            this.userAgent = request.getHeaders().getFirst(HttpHeaders.USER_AGENT);
            this.tls = isSecure(request);
            this.startNanos = System.nanoTime();
        }

        void markSuccess() {
            if (success) {
                return;
            }
            success = true;
            long rtMs = (System.nanoTime() - startNanos) / 1_000_000;
            accessLog.record(new AccessLogService.AccessLogEntry(
                    requestId, clientIp, method, path, query,
                    status, upstream, bytes, rtMs, cache, attempt, tls, userAgent, error));
        }
    }

    private boolean isSecure(ServerHttpRequest request) {
        String scheme = request.getURI().getScheme();
        if ("https".equalsIgnoreCase(scheme)) {
            return true;
        }
        return request.getSslInfo() != null;
    }

    /** 抛给上层翻译为 413。 */
    private static class PayloadTooLargeException extends RuntimeException {
        PayloadTooLargeException(String message) {
            super(message);
        }

        PayloadTooLargeException(String message, Throwable cause) {
            super(message, cause);
        }
    }
}
