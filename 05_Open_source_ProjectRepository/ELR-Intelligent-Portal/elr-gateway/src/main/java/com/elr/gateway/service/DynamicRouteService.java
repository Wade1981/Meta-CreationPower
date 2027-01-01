package com.elr.gateway.service;

import com.elr.gateway.config.GatewayInfoConfig;
import com.elr.gateway.entity.GatewayRouteEntity;
import com.elr.gateway.entity.ServiceInstance;
import com.elr.gateway.service.RegistryFactory;
import com.elr.gateway.service.ServiceRegistry;
import com.elr.gateway.utils.GatewayEncryptUtil;
import com.elr.gateway.utils.LocalRoutePersistence;
import jakarta.annotation.PostConstruct;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.cloud.gateway.event.RefreshRoutesEvent;
import org.springframework.cloud.gateway.route.RouteDefinition;
import org.springframework.cloud.gateway.route.RouteDefinitionWriter;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import reactor.core.publisher.Mono;

import java.net.URI;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * 动态路由管理服务
 * 1. 从本地加密文件加载路由配置
 * 2. 定时刷新路由
 * 3. 支持从远程数据库同步路由数据到本地文件
 */
@Service
public class DynamicRouteService {

    private static final Logger log = LoggerFactory.getLogger(DynamicRouteService.class);

    private static final String DYNAMIC_ROUTE_PREFIX = "DYNAMIC_";

    private final RouteDefinitionWriter routeDefinitionWriter;
    private final ApplicationEventPublisher eventPublisher;
    private final LocalRoutePersistence localPersistence;

    @Autowired
    private RegistryFactory registryFactory;

    @Autowired
    private GatewayInfoConfig gatewayInfoConfig;

    /**
     * 路由缓存（内存）
     */
    private final Map<String, RouteDefinition> routeCache = new ConcurrentHashMap<>();

    /**
     * 远程同步锁
     */
    private final AtomicBoolean syncing = new AtomicBoolean(false);

    @Autowired
    public DynamicRouteService(RouteDefinitionWriter routeDefinitionWriter, ApplicationEventPublisher eventPublisher, LocalRoutePersistence localPersistence) {
        this.routeDefinitionWriter = routeDefinitionWriter;
        this.eventPublisher = eventPublisher;
        this.localPersistence = localPersistence;
    }

    /**
     * 初始化加载路由
     * 优先级：远程数据库 > 本地文件 > 默认路由
     */
    @PostConstruct
    public void initRoutes() {
        log.info("=== 网关启动：初始化路由配置 ===");

        // 配置本地持久化管理器
        localPersistence.setLocalFilePath("config/gateway-routes.json");
        localPersistence.setEncryptEnabled(true);
        localPersistence.init();

        // 尝试从远程数据库加载（如果启用）
        boolean remoteSyncEnabled = gatewayInfoConfig.isRemoteDatabaseEnabled();
        if (remoteSyncEnabled) {
            // 远程数据库配置
            String host = "localhost";
            int port = 3306;
            String database = "elr_gateway";
            String username = "root";
            String password = "root";
            String driverClassName = "com.mysql.cj.jdbc.Driver";
            
            // 测试连接
            log.info("检测到远程数据库已启用，尝试从远程加载路由...");
            if (testRemoteDatabaseConnection(host, port, database, username, password, driverClassName)) {
                log.info("远程数据库连接成功，从远程加载路由...");
                boolean success = syncFromRemoteDatabase(host, port, database, username, password, driverClassName);
                if (success) {
                    log.info("远程路由加载成功！");
                    return;
                } else {
                    log.warn("远程数据库连接成功但获取路由失败，切换到本地持久化...");
                }
            } else {
                log.warn("远程数据库连接失败，切换到本地持久化...");
            }
        }

        // 使用本地文件加载路由
        log.info("从本地文件加载路由配置...");
        refreshRoutes();
    }

    /**
     * 测试远程数据库连接
     */
    private boolean testRemoteDatabaseConnection(String host, int port, String database, String username, String password, String driverClassName) {
        try {
            Class.forName(driverClassName);
            String url = String.format("jdbc:mysql://%s:%d/%s?useUnicode=true&characterEncoding=utf8&useSSL=false&serverTimezone=Asia/Shanghai&connectTimeout=5000",
                    host, port, database);

            try (java.sql.Connection conn = java.sql.DriverManager.getConnection(url, username, password)) {
                log.info("远程数据库连接测试成功: {}:{}/{}", host, port, database);
                return true;
            }
        } catch (Exception e) {
            log.warn("远程数据库连接测试失败: {}", e.getMessage());
            return false;
        }
    }

    /**
     * 刷新所有路由（从本地文件）
     * 支持与 application.yml 原生路由共存
     */
    public void refreshRoutes() {
        try {
            log.info("开始刷新网关动态路由...");

            // 从本地文件加载路由
            List<GatewayRouteEntity> localRoutes = localPersistence.loadRoutes();

            if (localRoutes == null || localRoutes.isEmpty()) {
                log.warn("本地文件中未找到路由配置，使用默认路由");
                loadDefaultRoutes();
                return;
            }

            log.info("本地文件中共 {} 条路由配置", localRoutes.size());

            // 只清理动态路由（保留 application.yml 原生路由）
            clearDynamicRoutes();

            // 逐条加载新路由
            int successCount = 0;
            for (GatewayRouteEntity routeEntity : localRoutes) {
                if (routeEntity.getStatus() != null && routeEntity.getStatus()) {
                    try {
                        loadRoute(routeEntity);
                        successCount++;
                    } catch (Exception e) {
                        log.error("加载路由失败: {} - {}", routeEntity.getRouteId(), e.getMessage());
                    }
                }
            }

            // 发布刷新事件
            eventPublisher.publishEvent(new RefreshRoutesEvent(this));

            log.info("动态路由刷新完成: 成功 {} 条, 失败 {} 条", successCount, localRoutes.size() - successCount);

        } catch (Exception e) {
            log.error("刷新路由失败: {}", e.getMessage(), e);
        }
    }

    /**
     * 从远程数据库同步路由到本地文件
     */
    public boolean syncFromRemoteDatabase(String host, int port, String database, String username, String password, String driverClassName) {
        // 防止并发同步
        if (!syncing.compareAndSet(false, true)) {
            log.warn("正在同步中，跳过本次同步请求");
            return false;
        }

        try {
            // 检查远程数据库健康状态
            if (!com.elr.gateway.persistence.DatabaseManager.isRemoteDatabaseHealthy()) {
                log.warn("远程数据库不健康，跳过同步");
                return false;
            }

            log.info("开始从远程数据库同步路由配置...");

            // 创建数据库连接并查询路由
            List<GatewayRouteEntity> remoteRoutes = fetchRoutesFromDatabase(host, port, database, username, password, driverClassName);

            if (remoteRoutes == null || remoteRoutes.isEmpty()) {
                log.warn("远程数据库中未找到路由配置");
                return false;
            }

            log.info("从远程数据库获取到 {} 条路由配置", remoteRoutes.size());

            // 保存到本地文件（覆盖）
            localPersistence.saveRoutes(remoteRoutes);

            // 刷新内存中的路由
            refreshRoutes();

            log.info("路由同步完成");
            return true;

        } catch (Exception e) {
            log.error("从远程数据库同步路由失败: {}", e.getMessage(), e);
            return false;
        } finally {
            syncing.set(false);
        }
    }

    /**
     * 从数据库获取路由列表
     */
    private List<GatewayRouteEntity> fetchRoutesFromDatabase(String host, int port, String database, String username, String password, String driverClassName) {
        try {
            // 使用JDBC连接数据库
            Class.forName(driverClassName);

            String url = String.format("jdbc:mysql://%s:%d/%s?useUnicode=true&characterEncoding=utf8&useSSL=false&serverTimezone=Asia/Shanghai",
                    host, port, database);

            try (java.sql.Connection conn = java.sql.DriverManager.getConnection(url, username, password)) {
                String sql = "SELECT * FROM gateway_routes WHERE status = 1 AND deleted = 0 ORDER BY priority ASC";
                List<GatewayRouteEntity> routes = new ArrayList<>();

                try (java.sql.PreparedStatement stmt = conn.prepareStatement(sql);
                     java.sql.ResultSet rs = stmt.executeQuery()) {

                    while (rs.next()) {
                        GatewayRouteEntity entity = new GatewayRouteEntity();
                        entity.setId(rs.getLong("id"));
                        entity.setRouteId(rs.getString("route_id"));
                        entity.setRouteName(rs.getString("route_name"));
                        entity.setServiceName(rs.getString("service_name"));
                        entity.setServiceHost(rs.getString("service_host"));
                        entity.setServicePort(rs.getInt("service_port"));
                        entity.setServicePath(rs.getString("service_path"));
                        entity.setServiceUrl(rs.getString("service_url"));
                        entity.setProtocol(rs.getString("protocol"));
                        entity.setLoadBalancer(rs.getString("load_balancer"));
                        entity.setPathPattern(rs.getString("path_pattern"));
                        entity.setMethodPattern(rs.getString("method_pattern"));
                        entity.setHeadersPattern(rs.getString("headers_pattern"));
                        entity.setRequireAuth(rs.getBoolean("require_auth"));
                        entity.setAuthMode(rs.getString("auth_mode"));
                        entity.setRateLimit(rs.getInt("rate_limit"));
                        entity.setWhitelist(rs.getBoolean("whitelist"));
                        entity.setStatus(rs.getBoolean("status"));
                        entity.setPriority(rs.getInt("priority"));
                        entity.setDescription(rs.getString("description"));
                        entity.setMetadata(rs.getString("metadata"));
                        entity.setVersion(rs.getInt("version"));
                        routes.add(entity);
                    }
                }

                return routes;
            }
        } catch (Exception e) {
            log.error("数据库连接失败: {}", e.getMessage());
            throw new RuntimeException("数据库连接失败", e);
        }
    }

    /**
     * 加载默认路由
     */
    private void loadDefaultRoutes() {
        List<GatewayRouteEntity> defaultRoutes = createDefaultRoutes();
        localPersistence.saveRoutes(defaultRoutes);
        refreshRoutes();
    }

    /**
     * 创建默认路由配置
     */
    private List<GatewayRouteEntity> createDefaultRoutes() {
        List<GatewayRouteEntity> routes = new ArrayList<>();

        // 首页服务
        GatewayRouteEntity homeRoute = new GatewayRouteEntity();
        homeRoute.setRouteId("route-home");
        homeRoute.setRouteName("首页路由");
        homeRoute.setServiceName("elr-user");
        homeRoute.setServiceHost("localhost");
        homeRoute.setServicePort(8081);
        homeRoute.setPathPattern("/api/home/**");
        homeRoute.setMethodPattern("GET,POST");
        homeRoute.setRequireAuth(false);
        homeRoute.setAuthMode("SIMPLE_TOKEN");
        homeRoute.setWhitelist(true);
        homeRoute.setStatus(true);
        homeRoute.setPriority(10);
        homeRoute.setDescription("小程序首页数据");
        routes.add(homeRoute);

        // 认证服务
        GatewayRouteEntity authRoute = new GatewayRouteEntity();
        authRoute.setRouteId("route-auth");
        authRoute.setRouteName("认证路由");
        authRoute.setServiceName("elr-user");
        authRoute.setServiceHost("localhost");
        authRoute.setServicePort(8081);
        authRoute.setPathPattern("/api/auth/**");
        authRoute.setMethodPattern("GET,POST");
        authRoute.setRequireAuth(false);
        authRoute.setAuthMode("SIMPLE_TOKEN");
        authRoute.setWhitelist(true);
        authRoute.setStatus(true);
        authRoute.setPriority(5);
        authRoute.setDescription("登录认证相关");
        routes.add(authRoute);

        // 商品服务
        GatewayRouteEntity productRoute = new GatewayRouteEntity();
        productRoute.setRouteId("route-product");
        productRoute.setRouteName("商品路由");
        productRoute.setServiceName("elr-product");
        productRoute.setServiceHost("localhost");
        productRoute.setServicePort(8082);
        productRoute.setPathPattern("/api/products/**");
        productRoute.setMethodPattern("GET,POST");
        productRoute.setRequireAuth(false);
        productRoute.setAuthMode("SIMPLE_TOKEN");
        productRoute.setWhitelist(true);
        productRoute.setStatus(true);
        productRoute.setPriority(30);
        productRoute.setDescription("商品查询");
        routes.add(productRoute);

        // 订单服务
        GatewayRouteEntity orderRoute = new GatewayRouteEntity();
        orderRoute.setRouteId("route-order");
        orderRoute.setRouteName("订单路由");
        orderRoute.setServiceName("elr-order");
        orderRoute.setServiceHost("localhost");
        orderRoute.setServicePort(8083);
        orderRoute.setPathPattern("/api/orders/**");
        orderRoute.setMethodPattern("GET,POST,PUT,DELETE");
        orderRoute.setRequireAuth(true);
        orderRoute.setAuthMode("SIGNATURE");
        orderRoute.setWhitelist(false);
        orderRoute.setStatus(true);
        orderRoute.setPriority(40);
        orderRoute.setDescription("订单管理");
        routes.add(orderRoute);

        return routes;
    }

    /**
     * 定时同步任务（每5分钟尝试一次远程同步）
     * 如果远程数据库连接失败，自动使用本地持久化
     */
    @Scheduled(fixedDelay = 300000)
    public void scheduledSyncFromRemote() {
        // 远程同步由配置文件控制
        boolean remoteSyncEnabled = gatewayInfoConfig.isRemoteDatabaseEnabled();
        if (!remoteSyncEnabled) {
            return;
        }

        log.debug("执行定时远程同步任务...");

        // 远程数据库配置
        String host = "localhost";
        int port = 3306;
        String database = "elr_gateway";
        String username = "root";
        String password = "root";
        String driverClassName = "com.mysql.cj.jdbc.Driver";

        // 先测试连接
        if (!testRemoteDatabaseConnection(host, port, database, username, password, driverClassName)) {
            log.warn("定时同步：远程数据库连接失败，保持使用本地路由");
            return;
        }

        // 连接成功，执行同步
        try {
            syncFromRemoteDatabase(host, port, database, username, password, driverClassName);
        } catch (Exception e) {
            log.error("定时同步失败: {}", e.getMessage());
            log.info("保持使用本地路由配置");
        }
    }

    /**
     * 加载单条路由
     */
    private void loadRoute(GatewayRouteEntity entity) {
        RouteDefinition definition = new RouteDefinition();

        // 路由ID添加动态路由前缀，避免与 application.yml 原生路由冲突
        String routeId = DYNAMIC_ROUTE_PREFIX + entity.getRouteId();
        definition.setId(routeId);

        // 目标URI
        String uri = buildTargetUri(entity);
        definition.setUri(URI.create(uri));

        // 谓词（Path）
        definition.setPredicates(buildPredicates(entity));

        // 过滤器
        definition.setFilters(buildFilters(entity));

        // 元数据（包含认证模式）
        Map<String, Object> metadata = new HashMap<>();
        metadata.put("routeName", entity.getRouteName() != null ? entity.getRouteName() : "");
        metadata.put("serviceName", entity.getServiceName() != null ? entity.getServiceName() : "");
        metadata.put("requireAuth", entity.getRequireAuth() != null && entity.getRequireAuth());
        metadata.put("authMode", entity.getAuthMode() != null ? entity.getAuthMode() : "SIMPLE_TOKEN");
        metadata.put("priority", entity.getPriority() != null ? entity.getPriority() : 0);
        definition.setMetadata(metadata);

        // 保存到缓存
        routeCache.put(entity.getRouteId(), definition);

        // 写入Gateway
        routeDefinitionWriter.save(Mono.just(definition)).subscribe();

        log.debug("加载路由: {} -> {} [authMode={}]", entity.getRouteId(), uri, entity.getAuthMode());
    }

    /**
     * 构建目标URI
     */
    private String buildTargetUri(GatewayRouteEntity entity) {
        // 如果配置了完整URL，优先使用
        if (entity.getServiceUrl() != null && !entity.getServiceUrl().isEmpty()) {
            boolean encryptEnabled = true;
            String url = entity.getServiceUrl();
            if (encryptEnabled) {
                try {
                    url = GatewayEncryptUtil.decrypt(url);
                } catch (Exception e) {
                    log.debug("ServiceUrl解密失败，使用原文: {}", url);
                }
            }
            return url;
        }

        // 尝试从服务注册表中获取服务实例
        if (entity.getServiceName() != null && !entity.getServiceName().isEmpty()) {
            try {
                ServiceRegistry serviceRegistry = registryFactory.getServiceRegistry();
                ServiceInstance instance = serviceRegistry.selectInstance(entity.getServiceName());
                if (instance != null) {
                    String protocol = entity.getProtocol() != null ? entity.getProtocol() : "http";
                    return String.format("%s://%s:%d", protocol, instance.getIp(), instance.getPort());
                }
            } catch (Exception e) {
                log.debug("从服务注册表获取实例失败: {}", e.getMessage());
                // 继续使用配置的host和port
            }
        }

        // 否则根据 host + port 构建
        boolean encryptEnabled = true;
        String host = entity.getServiceHost();
        if (encryptEnabled && host != null && !host.isEmpty()) {
            try {
                host = GatewayEncryptUtil.decrypt(host);
            } catch (Exception e) {
                log.debug("ServiceHost解密失败，使用原文: {}", host);
            }
        }
        Integer port = entity.getServicePort();
        String protocol = entity.getProtocol() != null ? entity.getProtocol() : "http";

        return String.format("%s://%s:%d", protocol, host, port);
    }

    /**
     * 构建谓词列表
     */
    private List<org.springframework.cloud.gateway.handler.predicate.PredicateDefinition> buildPredicates(GatewayRouteEntity entity) {
        List<org.springframework.cloud.gateway.handler.predicate.PredicateDefinition> predicates = new ArrayList<>();

        // Path谓词
        org.springframework.cloud.gateway.handler.predicate.PredicateDefinition pathPredicate = 
            new org.springframework.cloud.gateway.handler.predicate.PredicateDefinition();
        pathPredicate.setName("Path");
        pathPredicate.addArg("pattern", entity.getPathPattern());
        predicates.add(pathPredicate);

        // Method谓词（如果有）
        if (entity.getMethodPattern() != null && !"*".equals(entity.getMethodPattern())) {
            org.springframework.cloud.gateway.handler.predicate.PredicateDefinition methodPredicate = 
                new org.springframework.cloud.gateway.handler.predicate.PredicateDefinition();
            methodPredicate.setName("Method");
            methodPredicate.addArg("method", entity.getMethodPattern());
            predicates.add(methodPredicate);
        }

        return predicates;
    }

    /**
     * 构建过滤器列表
     */
    private List<org.springframework.cloud.gateway.filter.FilterDefinition> buildFilters(GatewayRouteEntity entity) {
        List<org.springframework.cloud.gateway.filter.FilterDefinition> filters = new ArrayList<>();

        // StripPrefix过滤器
        int stripPrefix = countPathSegments(entity.getPathPattern());
        if (stripPrefix > 0) {
            org.springframework.cloud.gateway.filter.FilterDefinition stripFilter = 
                new org.springframework.cloud.gateway.filter.FilterDefinition();
            stripFilter.setName("StripPrefix");
            stripFilter.addArg("_genkey_0", String.valueOf(stripPrefix));
            filters.add(stripFilter);
        }

        // 添加自定义元数据过滤器
        org.springframework.cloud.gateway.filter.FilterDefinition metaFilter = 
            new org.springframework.cloud.gateway.filter.FilterDefinition();
        metaFilter.setName("AddRequestHeader");
        metaFilter.addArg("_genkey_0", "X-Gateway-Route");
        metaFilter.addArg("_genkey_1", entity.getRouteId());
        filters.add(metaFilter);

        // 添加认证模式到请求头（供下游服务使用）
        if (entity.getAuthMode() != null) {
            org.springframework.cloud.gateway.filter.FilterDefinition authModeFilter = 
                new org.springframework.cloud.gateway.filter.FilterDefinition();
            authModeFilter.setName("AddRequestHeader");
            authModeFilter.addArg("_genkey_0", "X-Gateway-Auth-Mode");
            authModeFilter.addArg("_genkey_1", entity.getAuthMode());
            filters.add(authModeFilter);
        }

        return filters;
    }

    /**
     * 计算路径段数
     * 对于像 /elr_gateway_api/api/test/public/** 这样的路径，
     * 我们只去掉前缀 /elr_gateway_api/，保留后面的 /api/test/public/**
     */
    private int countPathSegments(String path) {
        if (path == null || path.isEmpty()) {
            return 0;
        }
        // 特殊处理：对于常见的前缀模式，只去掉前缀段
        if (path.startsWith("/elr_gateway_api")) {
            return 1; // 只去掉 /elr_gateway_api 这一段
        }
        if (path.startsWith("/elr-gateway-service")) {
            return 1; // 只去掉 /elr-gateway-service 这一段
        }
        if (path.startsWith("/elr-gateway-test")) {
            return 1; // 只去掉 /elr-gateway-test 这一段
        }
        // 默认：计算 / 的数量
        String cleanPath = path.replace("/**", "").replace("*", "");
        return (int) cleanPath.chars().filter(ch -> ch == '/').count();
    }

    /**
     * 清理所有路由
     */
    private void clearAllRoutes() {
        for (String routeId : routeCache.keySet()) {
            try {
                routeDefinitionWriter.delete(Mono.just(routeId)).subscribe();
            } catch (Exception e) {
                // 路由不存在，忽略
            }
        }
        routeCache.clear();
    }

    /**
     * 只清理动态路由（保留 application.yml 原生路由）
     */
    private void clearDynamicRoutes() {
        for (String routeId : routeCache.keySet()) {
            if (routeId.startsWith(DYNAMIC_ROUTE_PREFIX)) {
                try {
                    routeDefinitionWriter.delete(Mono.just(routeId)).subscribe();
                    log.debug("删除动态路由: {}", routeId);
                } catch (Exception e) {
                    // 路由不存在，忽略
                }
            }
        }
        // 只清除动态路由的缓存
        routeCache.keySet().removeIf(id -> id.startsWith(DYNAMIC_ROUTE_PREFIX));
    }

    /**
     * 添加路由（动态新增）
     */
    public void addRoute(GatewayRouteEntity entity) {
        loadRoute(entity);
        eventPublisher.publishEvent(new RefreshRoutesEvent(this));

        // 保存到本地文件
        List<GatewayRouteEntity> routes = localPersistence.loadRoutes();
        routes.add(entity);
        localPersistence.saveRoutes(routes);

        log.info("动态添加路由: {}", entity.getRouteId());
    }

    /**
     * 更新路由
     */
    public void updateRoute(GatewayRouteEntity entity) {
        // 删除旧路由（带前缀）
        String routeIdWithPrefix = DYNAMIC_ROUTE_PREFIX + entity.getRouteId();
        try {
            routeDefinitionWriter.delete(Mono.just(routeIdWithPrefix)).subscribe();
            routeCache.remove(routeIdWithPrefix);
        } catch (Exception e) {
            // 忽略
        }

        // 加载新路由
        loadRoute(entity);
        eventPublisher.publishEvent(new RefreshRoutesEvent(this));

        // 更新本地文件
        List<GatewayRouteEntity> routes = localPersistence.loadRoutes();
        routes.removeIf(r -> r.getRouteId().equals(entity.getRouteId()));
        routes.add(entity);
        localPersistence.saveRoutes(routes);

        log.info("动态更新路由: {}", entity.getRouteId());
    }

    /**
     * 删除路由
     */
    public void deleteRoute(String routeId) {
        String routeIdWithPrefix = DYNAMIC_ROUTE_PREFIX + routeId;
        try {
            routeDefinitionWriter.delete(Mono.just(routeIdWithPrefix)).subscribe();
            routeCache.remove(routeIdWithPrefix);
            eventPublisher.publishEvent(new RefreshRoutesEvent(this));

            // 从本地文件删除
            List<GatewayRouteEntity> routes = localPersistence.loadRoutes();
            routes.removeIf(r -> r.getRouteId().equals(routeId));
            localPersistence.saveRoutes(routes);

            log.info("删除路由: {}", routeId);
        } catch (Exception e) {
            log.warn("删除路由失败: {}", e.getMessage());
        }
    }

    /**
     * 获取当前路由数量
     */
    public int getRouteCount() {
        return routeCache.size();
    }

    /**
     * 获取路由刷新间隔
     */
    public int getRefreshInterval() {
        return 60;
    }

    /**
     * 获取本地文件路径
     */
    public String getLocalFilePath() {
        return localPersistence.getFilePath();
    }

    /**
     * 导出所有路由到本地文件
     */
    public void exportToLocal() {
        List<GatewayRouteEntity> routes = new ArrayList<>(routeCache.values()).stream()
            .map(def -> {
                GatewayRouteEntity entity = new GatewayRouteEntity();
                entity.setRouteId(def.getId());
                entity.setStatus(true);
                return entity;
            })
            .toList();
        localPersistence.saveRoutes(routes);
        log.info("已导出 {} 条路由到本地文件", routes.size());
    }
}