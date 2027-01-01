package com.elr.gateway.handler;

import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.web.reactive.error.ErrorWebExceptionHandler;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.annotation.Order;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.server.reactive.ServerHttpRequest;
import org.springframework.http.server.reactive.ServerHttpResponse;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.web.server.ServerWebExchange;
import reactor.core.publisher.Mono;

import com.elr.gateway.entity.GatewayRouteEntity;
import com.elr.gateway.service.DynamicRouteService;
import com.elr.gateway.utils.LocalRoutePersistence;

import com.fasterxml.jackson.databind.ObjectMapper;

import java.io.IOException;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * 全局错误处理器。
 *
 * <p>注意：本处理器运行在 Reactor Netty 事件循环上，其中的<b>任何阻塞调用都会卡住整个事件循环</b>。
 * 因此对数据库同步（同步 JDBC）与可用性探测（阻塞 socket）都做了节流/缓存，
 * 避免外部流量通过持续制造 404 把网关打死。</p>
 */
@Slf4j
@Configuration
@Order(-1)
public class GlobalErrorHandler implements ErrorWebExceptionHandler {

    /** 复用同一个 ObjectMapper，避免每个错误响应都 new 一个（错误路径可被外部流量放大）。 */
    private static final ObjectMapper ERROR_MAPPER = new ObjectMapper();

    /** 远程数据库同步最小间隔，避免每次 404 都触发阻塞式 JDBC 同步。 */
    private static final long REMOTE_SYNC_INTERVAL_MS = 60_000L;

    /** 服务可用性探测结果缓存时长。 */
    private static final long AVAILABILITY_CACHE_MS = 5_000L;

    /** 可用性缓存容量上限，超出后整体清理，避免被任意主机名无限撑大。 */
    private static final int AVAILABILITY_CACHE_MAX = 1024;

    private volatile long lastRemoteSyncAt = 0L;

    private final Map<String, CachedAvailability> availabilityCache = new ConcurrentHashMap<>();

    @Autowired
    private LocalRoutePersistence localRoutePersistence;

    @Autowired
    private DynamicRouteService dynamicRouteService;

    @Override
    public Mono<Void> handle(ServerWebExchange exchange, Throwable ex) {
        ServerHttpRequest request = exchange.getRequest();
        ServerHttpResponse response = exchange.getResponse();
        String path = request.getURI().getPath();
        
        // 构建错误响应
        Map<String, Object> errorResponse = new HashMap<>();
        
        // 检查是否是404错误
        if (ex instanceof ResponseStatusException && ((ResponseStatusException) ex).getStatusCode() == HttpStatus.NOT_FOUND) {
            // 网关本地端点白名单：直接让Spring Boot处理默认404
            if (isGatewayLocalEndpoint(path)) {
                return Mono.error(ex);
            }
            
            // 404错误：查询路由管理表
            GatewayRouteEntity matchedRoute = findMatchedRoute(path);
            if (matchedRoute != null) {
                // 存在路由，检查微服务状态
                boolean serviceAvailable = checkServiceAvailability(matchedRoute);
                if (!serviceAvailable) {
                    // 微服务未启动
                    errorResponse.put("code", 503);
                    errorResponse.put("message", "服务暂时不可用，请稍后重试");
                    errorResponse.put("path", path);
                    response.setStatusCode(HttpStatus.SERVICE_UNAVAILABLE);
                } else {
                    // 微服务已启动，但路径不存在
                    errorResponse.put("code", 404);
                    errorResponse.put("message", "路径不存在");
                    errorResponse.put("path", path);
                    response.setStatusCode(HttpStatus.NOT_FOUND);
                }
            } else {
                // 不存在路由，非法访问
                errorResponse.put("code", 404);
                errorResponse.put("message", "非法访问的API无需路由");
                errorResponse.put("path", path);
                response.setStatusCode(HttpStatus.NOT_FOUND);
            }
        } else if (ex.getMessage() != null && ex.getMessage().contains("Connection refused")) {
            // 连接拒绝异常（后端服务未启动）
            errorResponse.put("code", 503);
            errorResponse.put("message", "服务暂时不可用，请稍后重试");
            errorResponse.put("path", path);
            response.setStatusCode(HttpStatus.SERVICE_UNAVAILABLE);
        } else if (ex instanceof ResponseStatusException) {
            // 处理其他HTTP状态异常
            ResponseStatusException statusException = (ResponseStatusException) ex;
            errorResponse.put("code", statusException.getStatusCode().value());
            errorResponse.put("message", statusException.getReason() != null ? statusException.getReason() : "请求失败");
            errorResponse.put("path", path);
            response.setStatusCode(statusException.getStatusCode());
        } else {
            // 其他未处理的异常
            errorResponse.put("code", 500);
            errorResponse.put("message", "服务器内部错误");
            errorResponse.put("path", path);
            response.setStatusCode(HttpStatus.INTERNAL_SERVER_ERROR);
        }
        
        // 记录错误日志（仅记录错误信息，不记录完整堆栈）
        log.warn("Error processing request: {} - {}", path, ex.getMessage());
        
        // 设置响应头和响应体
        response.getHeaders().setContentType(MediaType.APPLICATION_JSON);
        try {
            byte[] bytes = ERROR_MAPPER.writeValueAsBytes(errorResponse);
            return response.writeWith(Mono.just(response.bufferFactory().wrap(bytes)));
        } catch (com.fasterxml.jackson.core.JsonProcessingException e) {
            log.error("Error writing error response: {}", e.getMessage());
            String errorJson = "{\"code\":500,\"message\":\"服务器内部错误\",\"path\":\"" + path + "\"}";
            byte[] errorBytes = errorJson.getBytes(StandardCharsets.UTF_8);
            return response.writeWith(Mono.just(response.bufferFactory().wrap(errorBytes)));
        }
    }

    /**
     * 查找匹配的路由
     */
    private GatewayRouteEntity findMatchedRoute(String path) {
        // 从本地文件加载路由（LocalRoutePersistence 内部已做解析缓存）
        List<GatewayRouteEntity> localRoutes = localRoutePersistence.loadRoutes();
        GatewayRouteEntity matched = matchRoute(localRoutes, path);
        if (matched != null) {
            return matched;
        }

        // 本地没有匹配的路由，尝试从远程数据库同步。
        // 注意：syncFromRemoteDatabase 是阻塞式 JDBC 调用，而本方法运行在事件循环线程上，
        // 若每个 404 都同步一次，攻击者只要持续请求不存在的路径即可压住事件循环。因此做时间节流。
        long now = System.currentTimeMillis();
        if (now - lastRemoteSyncAt < REMOTE_SYNC_INTERVAL_MS) {
            return null;
        }
        lastRemoteSyncAt = now;

        try {
            // 检查远程数据库健康状态
            if (com.elr.gateway.persistence.DatabaseManager.isRemoteDatabaseHealthy()) {
                boolean synced = dynamicRouteService.syncFromRemoteDatabase("localhost", 3306, "elr_gateway", "root", "root", "com.mysql.cj.jdbc.Driver");
                if (synced) {
                    // 重新从本地文件加载路由
                    return matchRoute(localRoutePersistence.loadRoutes(), path);
                }
            } else {
                log.debug("远程数据库不健康，跳过同步");
            }
        } catch (Exception e) {
            log.warn("从远程数据库同步路由失败: {}", e.getMessage());
        }

        return null;
    }

    private static GatewayRouteEntity matchRoute(List<GatewayRouteEntity> routes, String path) {
        if (routes == null) {
            return null;
        }
        for (GatewayRouteEntity route : routes) {
            if (route.getStatus() != null && route.getStatus() && matchesPath(route.getPathPattern(), path)) {
                return route;
            }
        }
        return null;
    }

    /**
     * 检查路径是否匹配
     */
    private static boolean matchesPath(String pattern, String path) {
        if (pattern == null || path == null) {
            return false;
        }
        
        // 简单的路径匹配逻辑
        if (pattern.endsWith("/**")) {
            String prefix = pattern.substring(0, pattern.length() - 3);
            return path.startsWith(prefix);
        } else if (pattern.endsWith("*")) {
            String prefix = pattern.substring(0, pattern.length() - 1);
            return path.startsWith(prefix);
        }
        
        return pattern.equals(path);
    }

    /**
     * 检查微服务是否可用（带结果缓存，避免持续 404 触发阻塞式 socket 探测）。
     */
    private boolean checkServiceAvailability(GatewayRouteEntity route) {
        String serviceUrl = buildServiceUrl(route);
        if (serviceUrl == null) {
            return false;
        }

        // 如果是本地测试的情况（localhost:8080），直接返回 true，避免发送请求到自己
        if (serviceUrl.contains("localhost:8080") || serviceUrl.contains("127.0.0.1:8080")) {
            return true;
        }

        long now = System.currentTimeMillis();
        CachedAvailability cached = availabilityCache.get(serviceUrl);
        if (cached != null && now - cached.timestamp() < AVAILABILITY_CACHE_MS) {
            return cached.available();
        }

        boolean available = doCheckServiceAvailability(route, serviceUrl);

        if (availabilityCache.size() >= AVAILABILITY_CACHE_MAX) {
            availabilityCache.clear();
        }
        availabilityCache.put(serviceUrl, new CachedAvailability(available, now));
        return available;
    }

    private boolean doCheckServiceAvailability(GatewayRouteEntity route, String serviceUrl) {
        try {
            URL url = new URL(serviceUrl);
            HttpURLConnection connection = (HttpURLConnection) url.openConnection();
            connection.setConnectTimeout(3000);
            connection.setReadTimeout(3000);
            connection.setRequestMethod("HEAD");

            int responseCode = connection.getResponseCode();
            return responseCode >= 200 && responseCode < 400;
        } catch (IOException e) {
            log.warn("检查微服务可用性失败: {}", e.getMessage());
            // 如果是本地的情况，也返回 true
            return (route.getServiceHost() != null &&
                    (route.getServiceHost().contains("localhost") || route.getServiceHost().contains("127.0.0.1")) &&
                    route.getServicePort() != null && route.getServicePort() == 8080);
        }
    }

    /** 服务可用性探测结果缓存项。 */
    private record CachedAvailability(boolean available, long timestamp) {
    }

    /**
     * 构建微服务URL
     */
    private String buildServiceUrl(GatewayRouteEntity route) {
        // 如果有完整的服务URL，直接使用
        if (route.getServiceUrl() != null && !route.getServiceUrl().isEmpty()) {
            return route.getServiceUrl();
        }
        
        // 否则根据服务主机、端口和路径构建
        if (route.getServiceHost() == null || route.getServicePort() == null) {
            return null;
        }
        
        String protocol = route.getProtocol() != null ? route.getProtocol() : "http";
        String path = route.getServicePath() != null ? route.getServicePath() : "";
        
        return String.format("%s://%s:%d%s", protocol, route.getServiceHost(), route.getServicePort(), path);
    }

    /**
     * 检查是否是网关本地端点
     */
    private boolean isGatewayLocalEndpoint(String path) {
        // 网关管理端点
        if (path.startsWith("/gateway/admin")) {
            return true;
        }
        // 网关测试端点
        if (path.startsWith("/elr-gateway-test")) {
            return true;
        }
        // 网关服务端点
        if (path.startsWith("/elr-gateway-service")) {
            return true;
        }
        // 原有的管理端点（向后兼容）
        if (path.startsWith("/admin")) {
            return true;
        }
        // 静态资源
        if (path.startsWith("/static")) {
            return true;
        }
        // Actuator端点
        if (path.startsWith("/actuator")) {
            return true;
        }
        // 直接访问admin.html等页面
        if (path.equals("/") || path.equals("/admin.html")) {
            return true;
        }
        return false;
    }
}