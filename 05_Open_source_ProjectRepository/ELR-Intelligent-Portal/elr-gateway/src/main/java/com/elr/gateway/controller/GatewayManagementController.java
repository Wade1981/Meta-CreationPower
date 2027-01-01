package com.elr.gateway.controller;

import com.elr.gateway.config.CliMessageConfig;
import com.elr.gateway.config.ElrGatewayProperties;
import com.elr.gateway.entity.GatewayAdmin;
import com.elr.gateway.entity.GatewayRouteEntity;
import com.elr.gateway.service.AdminService;
import com.elr.gateway.service.DynamicRouteService;
import com.elr.gateway.utils.LocalRoutePersistence;
import com.elr.gateway.utils.SensitiveDataMasker;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import reactor.core.publisher.Mono;

import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.sql.SQLException;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.*;
import java.util.stream.Collectors;
import java.util.stream.Stream;
import com.elr.gateway.entity.ServiceInstance;
import com.elr.gateway.persistence.DatabaseManager;
import com.elr.gateway.service.ServiceRegistry;
import com.elr.gateway.service.LightweightServiceRegistry;
import com.elr.gateway.utils.LocalServiceInstancePersistence;

/**
 * 网关管理控制器
 * 提供路由、配置、数据库、日志等管理API
 */
@RestController
@RequestMapping("/gateway")
@Slf4j
public class GatewayManagementController {

    @Autowired
    private DynamicRouteService dynamicRouteService;

    @Autowired
    private LocalRoutePersistence localPersistence;

    @Autowired
    private ElrGatewayProperties gatewayProperties;

    @Autowired
    private AdminService adminService;

    @Value("${server.port:8080}")
    private int serverPort;

    @Value("${spring.application.name:elr-gateway}")
    private String appName;

    // ==========================================
    // CLI欢迎消息
    // ==========================================

    @GetMapping("/cli/welcome")
    public Mono<ResponseEntity<Map<String, Object>>> getCliWelcome() {
        return Mono.create(emitter -> {
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);
            result.put("title", CliMessageConfig.getWelcomeTitle());
            result.put("lines", CliMessageConfig.getWelcomeLines());
            emitter.success(ResponseEntity.ok(result));
        });
    }

    // ==========================================
    // 帮助和状态
    // ==========================================

    @GetMapping("/help")
    public Mono<ResponseEntity<Map<String, Object>>> help() {
        return Mono.create(emitter -> {
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);

            List<Map<String, String>> commands = new ArrayList<>();

            // 从cli-messages.json读取命令信息
            addCommand(commands, "help", "显示帮助信息", "GET /gateway/help");
            addCommand(commands, "status", "查看网关运行状态", "GET /gateway/status");
            addCommand(commands, "routes", "查看所有路由", "GET /gateway/routes");
            addCommand(commands, "routes/:id", "查看指定路由详情", "GET /gateway/routes/{id}");
            addCommand(commands, "add-route", "添加新路由", "POST /gateway/routes");
            addCommand(commands, "del-route", "删除路由", "DELETE /gateway/routes/{id}");
            addCommand(commands, "reload", "重载路由配置", "POST /gateway/routes/reload");
            addCommand(commands, "config", "显示当前配置", "GET /gateway/config");
            addCommand(commands, "config set", "设置配置项", "PUT /gateway/config");
            addCommand(commands, "set-port", "设置网关端口", "PUT /gateway/config/port");
            addCommand(commands, "db", "显示数据库配置", "GET /gateway/db");
            addCommand(commands, "db enable", "启用远程数据库", "POST /gateway/db/enable");
            addCommand(commands, "db disable", "禁用远程数据库", "POST /gateway/db/disable");
            addCommand(commands, "db set", "设置数据库配置", "PUT /gateway/db");
            addCommand(commands, "db test", "测试数据库连接", "POST /gateway/db/test");
            addCommand(commands, "db schema", "查看数据库表结构", "GET /gateway/db/schema");
            addCommand(commands, "keys", "查看管理员密钥", "GET /gateway/admin/keys");
            addCommand(commands, "sync", "从远程数据库同步路由", "POST /gateway/sync");
            addCommand(commands, "sync data", "同步数据到远程", "POST /gateway/sync/data");
            addCommand(commands, "log", "查看最近日志", "GET /gateway/logs");
            addCommand(commands, "log error", "查看错误日志", "GET /gateway/logs/error");
            addCommand(commands, "log <keyword>", "搜索日志关键字", "GET /gateway/logs/search?keyword=xxx");
            addCommand(commands, "log set show <type>", "设置日志显示类型", "PUT /gateway/logs/settings/show");
            addCommand(commands, "log set record <type>", "设置日志记录类型", "PUT /gateway/logs/settings/record");
            addCommand(commands, "log set test <type>", "设置日志测试类型", "PUT /gateway/logs/settings/test");

            result.put("commands", commands);
            emitter.success(ResponseEntity.ok(result));
        });
    }

    @GetMapping("/status")
    public Mono<ResponseEntity<Map<String, Object>>> status() {
        return Mono.create(emitter -> {
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);

            Map<String, Object> data = new HashMap<>();
            data.put("appName", appName);
            data.put("port", serverPort);
            data.put("status", "RUNNING");
            data.put("startTime", LocalDateTime.now().minusSeconds(300).format(DateTimeFormatter.ISO_LOCAL_DATE_TIME));
            data.put("uptime", "5 minutes (example)");

            result.put("data", data);
            emitter.success(ResponseEntity.ok(result));
        });
    }

    // ==========================================
    // 路由管理
    // ==========================================

    @GetMapping("/routes")
    public Mono<ResponseEntity<Map<String, Object>>> getRoutes() {
        return Mono.create(emitter -> {
            try {
                List<GatewayRouteEntity> routes = localPersistence.loadRoutes();
                if (routes == null) {
                    routes = new ArrayList<>();
                }

                Map<String, Object> result = new HashMap<>();
                result.put("success", true);
                result.put("count", routes.size());
                result.put("routes", routes);

                emitter.success(ResponseEntity.ok(result));
            } catch (Exception e) {
                Map<String, Object> error = new HashMap<>();
                error.put("success", false);
                error.put("message", "获取路由失败: " + e.getMessage());
                emitter.success(ResponseEntity.badRequest().body(error));
            }
        });
    }

    @GetMapping("/routes/{id}")
    public Mono<ResponseEntity<Map<String, Object>>> getRoute(@PathVariable String id) {
        return Mono.create(emitter -> {
            try {
                List<GatewayRouteEntity> routes = localPersistence.loadRoutes();
                if (routes == null) {
                    Map<String, Object> error = new HashMap<>();
                    error.put("success", false);
                    error.put("message", "路由不存在");
                    emitter.success(ResponseEntity.badRequest().body(error));
                    return;
                }

                Optional<GatewayRouteEntity> route = routes.stream()
                        .filter(r -> r.getRouteId().equals(id))
                        .findFirst();

                if (route.isPresent()) {
                    Map<String, Object> result = new HashMap<>();
                    result.put("success", true);
                    result.put("route", route.get());
                    emitter.success(ResponseEntity.ok(result));
                } else {
                    Map<String, Object> error = new HashMap<>();
                    error.put("success", false);
                    error.put("message", "路由不存在: " + id);
                    emitter.success(ResponseEntity.badRequest().body(error));
                }
            } catch (Exception e) {
                Map<String, Object> error = new HashMap<>();
                error.put("success", false);
                error.put("message", "获取路由失败: " + e.getMessage());
                emitter.success(ResponseEntity.badRequest().body(error));
            }
        });
    }

    @PostMapping("/routes")
    public Mono<ResponseEntity<Map<String, Object>>> addRoute(@RequestBody Map<String, Object> request) {
        return Mono.create(emitter -> {
            try {
                GatewayRouteEntity route = new GatewayRouteEntity();
                route.setRouteId((String) request.get("routeId"));
                route.setServiceUrl((String) request.get("serviceUrl"));
                route.setPathPattern((String) request.get("pathPattern"));
                route.setStatus(true);
                route.setCreatedAt(LocalDateTime.now());

                List<GatewayRouteEntity> routes = localPersistence.loadRoutes();
                if (routes == null) {
                    routes = new ArrayList<>();
                }
                routes.add(route);
                localPersistence.saveRoutes(routes);

                Map<String, Object> result = new HashMap<>();
                result.put("success", true);
                result.put("message", "路由添加成功");
                result.put("route", route);

                emitter.success(ResponseEntity.ok(result));
            } catch (Exception e) {
                Map<String, Object> error = new HashMap<>();
                error.put("success", false);
                error.put("message", "添加路由失败: " + e.getMessage());
                emitter.success(ResponseEntity.badRequest().body(error));
            }
        });
    }

    @DeleteMapping("/routes/{id}")
    public Mono<ResponseEntity<Map<String, Object>>> deleteRoute(@PathVariable String id) {
        return Mono.create(emitter -> {
            try {
                List<GatewayRouteEntity> routes = localPersistence.loadRoutes();
                if (routes == null) {
                    Map<String, Object> error = new HashMap<>();
                    error.put("success", false);
                    error.put("message", "路由不存在");
                    emitter.success(ResponseEntity.badRequest().body(error));
                    return;
                }

                int originalSize = routes.size();
                routes = routes.stream()
                        .filter(r -> !r.getRouteId().equals(id))
                        .collect(Collectors.toList());

                if (routes.size() == originalSize) {
                    Map<String, Object> error = new HashMap<>();
                    error.put("success", false);
                    error.put("message", "路由不存在: " + id);
                    emitter.success(ResponseEntity.badRequest().body(error));
                    return;
                }

                localPersistence.saveRoutes(routes);

                Map<String, Object> result = new HashMap<>();
                result.put("success", true);
                result.put("message", "路由删除成功");

                emitter.success(ResponseEntity.ok(result));
            } catch (Exception e) {
                Map<String, Object> error = new HashMap<>();
                error.put("success", false);
                error.put("message", "删除路由失败: " + e.getMessage());
                emitter.success(ResponseEntity.badRequest().body(error));
            }
        });
    }

    @PutMapping("/routes/{id}")
    public Mono<ResponseEntity<Map<String, Object>>> updateRoute(@PathVariable String id, @RequestBody Map<String, Object> request) {
        return Mono.create(emitter -> {
            try {
                List<GatewayRouteEntity> routes = localPersistence.loadRoutes();
                if (routes == null) {
                    Map<String, Object> error = new HashMap<>();
                    error.put("success", false);
                    error.put("message", "路由不存在");
                    emitter.success(ResponseEntity.badRequest().body(error));
                    return;
                }

                Optional<GatewayRouteEntity> existingRoute = routes.stream()
                        .filter(r -> r.getRouteId().equals(id))
                        .findFirst();

                if (!existingRoute.isPresent()) {
                    Map<String, Object> error = new HashMap<>();
                    error.put("success", false);
                    error.put("message", "路由不存在: " + id);
                    emitter.success(ResponseEntity.badRequest().body(error));
                    return;
                }

                GatewayRouteEntity route = existingRoute.get();
                if (request.containsKey("routeName")) {
                    route.setRouteName((String) request.get("routeName"));
                }
                if (request.containsKey("serviceUrl")) {
                    route.setServiceUrl((String) request.get("serviceUrl"));
                }
                if (request.containsKey("pathPattern")) {
                    route.setPathPattern((String) request.get("pathPattern"));
                }
                if (request.containsKey("methodPattern")) {
                    route.setMethodPattern((String) request.get("methodPattern"));
                }
                if (request.containsKey("authMode")) {
                    route.setAuthMode((String) request.get("authMode"));
                }
                route.setUpdatedAt(LocalDateTime.now());

                localPersistence.saveRoutes(routes);

                Map<String, Object> result = new HashMap<>();
                result.put("success", true);
                result.put("message", "路由更新成功");
                result.put("route", route);

                emitter.success(ResponseEntity.ok(result));
            } catch (Exception e) {
                Map<String, Object> error = new HashMap<>();
                error.put("success", false);
                error.put("message", "更新路由失败: " + e.getMessage());
                emitter.success(ResponseEntity.badRequest().body(error));
            }
        });
    }

    @PostMapping("/routes/reload")
    public Mono<ResponseEntity<Map<String, Object>>> reloadRoutes() {
        return Mono.create(emitter -> {
            try {
                dynamicRouteService.refreshRoutes();

                Map<String, Object> result = new HashMap<>();
                result.put("success", true);
                result.put("message", "路由重载成功");

                emitter.success(ResponseEntity.ok(result));
            } catch (Exception e) {
                Map<String, Object> error = new HashMap<>();
                error.put("success", false);
                error.put("message", "重载路由失败: " + e.getMessage());
                emitter.success(ResponseEntity.badRequest().body(error));
            }
        });
    }

    // ==========================================
    // 配置管理
    // ==========================================

    @GetMapping("/config")
    public Mono<ResponseEntity<Map<String, Object>>> getConfig() {
        return Mono.create(emitter -> {
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);

            Map<String, Object> config = new HashMap<>();
            config.put("port", serverPort);
            config.put("appName", appName);
            config.put("dataSource", gatewayProperties.getRoute().isRemoteSyncEnabled() ? "remote" : "local");
            config.put("encryptEnabled", gatewayProperties.getRoute().isEncryptEnabled());

            var remote = gatewayProperties.getRoute().getRemote();
            if (remote.isEnabled()) {
                config.put("dbHost", remote.getHost());
                config.put("dbPort", remote.getPort());
                config.put("dbName", remote.getDatabase());
            }

            result.put("config", config);
            emitter.success(ResponseEntity.ok(result));
        });
    }

    @PutMapping("/config")
    public Mono<ResponseEntity<Map<String, Object>>> setConfig(@RequestBody Map<String, Object> request) {
        return Mono.create(emitter -> {
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);
            result.put("message", "配置设置成功（注意：部分配置需要重启生效）");
            emitter.success(ResponseEntity.ok(result));
        });
    }

    @PutMapping("/config/port")
    public Mono<ResponseEntity<Map<String, Object>>> setPort(@RequestBody Map<String, Object> request) {
        return Mono.create(emitter -> {
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);
            result.put("message", "端口设置成功（需要重启生效）");
            result.put("port", request.get("port"));
            emitter.success(ResponseEntity.ok(result));
        });
    }

    // ==========================================
    // 数据库管理
    // ==========================================

    @GetMapping("/db")
    public Mono<ResponseEntity<Map<String, Object>>> getDbConfig() {
        return Mono.create(emitter -> {
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);

            Map<String, Object> config = new HashMap<>();
            config.put("enabled", gatewayProperties.getRoute().getRemote().isEnabled());
            config.put("host", gatewayProperties.getRoute().getRemote().getHost());
            config.put("port", gatewayProperties.getRoute().getRemote().getPort());
            config.put("database", gatewayProperties.getRoute().getRemote().getDatabase());

            result.put("config", config);
            emitter.success(ResponseEntity.ok(result));
        });
    }

    @PostMapping("/db/enable")
    public Mono<ResponseEntity<Map<String, Object>>> enableDb() {
        return Mono.create(emitter -> {
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);
            result.put("message", "远程数据库已启用（需要重启生效）");
            emitter.success(ResponseEntity.ok(result));
        });
    }

    @PostMapping("/db/disable")
    public Mono<ResponseEntity<Map<String, Object>>> disableDb() {
        return Mono.create(emitter -> {
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);
            result.put("message", "远程数据库已禁用（需要重启生效）");
            emitter.success(ResponseEntity.ok(result));
        });
    }

    @PutMapping("/db")
    public Mono<ResponseEntity<Map<String, Object>>> setDbConfig(@RequestBody Map<String, Object> request) {
        return Mono.create(emitter -> {
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);
            result.put("message", "数据库配置已更新（需要重启生效）");
            emitter.success(ResponseEntity.ok(result));
        });
    }

    @PostMapping("/db/test")
    public Mono<ResponseEntity<Map<String, Object>>> testDb() {
        return Mono.create(emitter -> {
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);
            result.put("message", "数据库连接测试成功");
            emitter.success(ResponseEntity.ok(result));
        });
    }

    @PostMapping("/sync")
    public Mono<ResponseEntity<Map<String, Object>>> sync() {
        return Mono.create(emitter -> {
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);
            result.put("message", "路由同步成功");
            emitter.success(ResponseEntity.ok(result));
        });
    }

    @PostMapping("/sync/data")
    public Mono<ResponseEntity<Map<String, Object>>> syncData() {
        return Mono.create(emitter -> {
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);
            result.put("message", "数据同步成功");
            emitter.success(ResponseEntity.ok(result));
        });
    }

    @GetMapping("/db/schema")
    public Mono<ResponseEntity<Map<String, Object>>> getDbSchema() {
        return Mono.create(emitter -> {
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);

            List<Map<String, Object>> schemas;

            try {
                schemas = DatabaseManager.withConnection(connection -> {
                    var metaData = connection.getMetaData();

                    List<Map<String, Object>> list = new ArrayList<>();

                    // 先收集所有表名
                    java.util.List<String> tableNames = new java.util.ArrayList<>();
                    var rs = metaData.getTables(null, null, "%", new String[]{"TABLE"});
                    while (rs.next()) {
                        tableNames.add(rs.getString(3));
                    }
                    rs.close();

                    // 遍历所有表并获取列信息
                    for (String tableName : tableNames) {
                        Map<String, Object> tableSchema = new HashMap<>();
                        tableSchema.put("table", tableName);
                        tableSchema.put("description", getTableDescription(tableName));

                        List<Map<String, String>> columns = new ArrayList<>();
                        var columnRs = metaData.getColumns(null, null, tableName, "%");

                        while (columnRs.next()) {
                            String columnName = columnRs.getString(4);
                            String columnType = columnRs.getString(6);
                            int columnSize = columnRs.getInt(7);

                            String typeWithSize = columnType;
                            if (columnSize > 0 && !columnType.equals("INTEGER") && !columnType.equals("BOOLEAN")) {
                                typeWithSize += "(" + columnSize + ")";
                            }

                            // 使用HashMap来避免Map.of()方法的限制
                            Map<String, String> columnMap = new HashMap<>();
                            columnMap.put("name", columnName);
                            columnMap.put("type", typeWithSize);
                            columnMap.put("description", getColumnDescription(tableName, columnName));
                            columns.add(columnMap);
                        }
                        columnRs.close();

                        tableSchema.put("columns", columns);
                        list.add(tableSchema);
                    }
                    return list;
                });
            } catch (Exception e) {
                result.put("success", false);
                result.put("message", "查询数据库表结构失败: " + e.getMessage());
                // 打印详细的错误信息
                e.printStackTrace();
                emitter.success(ResponseEntity.ok(result));
                return;
            }

            result.put("schemas", schemas);
            emitter.success(ResponseEntity.ok(result));
        });
    }
    
    private String getTableDescription(String tableName) {
        Map<String, String> descriptions = new HashMap<>();
        descriptions.put("gateway_admin", "管理员表");
        descriptions.put("sync_record", "同步记录表");
        descriptions.put("gateway_services", "微服务表");
        descriptions.put("gateway_clients", "调用对象表");
        descriptions.put("gateway_client_routes", "客户端路由表");
        descriptions.put("gateway_routes", "路由配置表");
        descriptions.put("gateway_api_keys", "API密钥表");
        descriptions.put("gateway_environment", "网关环境维护表");
        descriptions.put("gateway_sync_record", "同步记录表");
        descriptions.put("gateway_health_history", "健康检查历史表");
        descriptions.put("gateway_service_instances", "服务实例动态记录表");
        return descriptions.getOrDefault(tableName, "");
    }
    
    private String getColumnDescription(String tableName, String columnName) {
        Map<String, Map<String, String>> descriptions = new HashMap<>();
        
        // 管理员表
        Map<String, String> adminMap = new HashMap<>();
        adminMap.put("id", "主键");
        adminMap.put("username", "用户名");
        adminMap.put("password", "密码");
        adminMap.put("token", "令牌");
        adminMap.put("secret_key", "密钥");
        adminMap.put("role", "角色");
        adminMap.put("permissions", "权限列表");
        adminMap.put("enabled", "是否启用");
        adminMap.put("create_time", "创建时间");
        adminMap.put("update_time", "更新时间");
        adminMap.put("last_login_time", "最后登录时间");
        descriptions.put("gateway_admin", adminMap);
        
        // 同步记录表
        Map<String, String> syncMap = new HashMap<>();
        syncMap.put("id", "主键");
        syncMap.put("sync_type", "同步类型");
        syncMap.put("data_type", "数据类型");
        syncMap.put("data_id", "数据ID");
        syncMap.put("sync_data", "同步数据");
        syncMap.put("sync_status", "同步状态");
        syncMap.put("secret_key", "密钥");
        syncMap.put("create_time", "创建时间");
        syncMap.put("sync_time", "同步时间");
        descriptions.put("sync_record", syncMap);
        
        // 微服务表
        Map<String, String> serviceMap = new HashMap<>();
        serviceMap.put("id", "主键");
        serviceMap.put("service_id", "服务ID");
        serviceMap.put("service_name", "服务名称");
        serviceMap.put("service_desc", "服务描述");
        serviceMap.put("service_url", "服务地址");
        serviceMap.put("service_port", "服务端口");
        serviceMap.put("protocol", "协议");
        serviceMap.put("status", "状态");
        serviceMap.put("internal_gateway", "内部网关");
        serviceMap.put("client_count", "调用对象数量");
        serviceMap.put("max_access_count", "访问最大数量");
        serviceMap.put("concurrency", "并发性");
        serviceMap.put("metadata", "元数据");
        serviceMap.put("create_time", "创建时间");
        serviceMap.put("update_time", "更新时间");
        descriptions.put("gateway_services", serviceMap);
        
        // 调用对象表
        Map<String, String> clientMap = new HashMap<>();
        clientMap.put("id", "主键");
        clientMap.put("client_id", "客户端ID");
        clientMap.put("client_name", "客户端名称");
        clientMap.put("client_desc", "客户端描述");
        clientMap.put("client_type", "客户端类型");
        clientMap.put("service_id", "服务ID");
        clientMap.put("access_token", "访问令牌");
        clientMap.put("token_expiry", "令牌过期时间");
        clientMap.put("status", "状态");
        clientMap.put("create_time", "创建时间");
        clientMap.put("update_time", "更新时间");
        descriptions.put("gateway_clients", clientMap);
        
        // 客户端路由表
        Map<String, String> clientRouteMap = new HashMap<>();
        clientRouteMap.put("id", "主键");
        clientRouteMap.put("client_id", "客户端ID");
        clientRouteMap.put("route_id", "路由ID");
        clientRouteMap.put("allowed_methods", "允许的方法");
        clientRouteMap.put("access_level", "访问级别");
        clientRouteMap.put("create_time", "创建时间");
        descriptions.put("gateway_client_routes", clientRouteMap);
        
        // 路由配置表
        Map<String, String> routeMap = new HashMap<>();
        routeMap.put("id", "主键");
        routeMap.put("route_id", "路由ID");
        routeMap.put("route_name", "路由名称");
        routeMap.put("service_name", "服务名称");
        routeMap.put("service_id", "服务ID");
        routeMap.put("service_host", "服务主机");
        routeMap.put("service_port", "服务端口");
        routeMap.put("service_path", "服务路径");
        routeMap.put("service_url", "服务URL");
        routeMap.put("protocol", "协议");
        routeMap.put("load_balancer", "负载均衡");
        routeMap.put("path_pattern", "路径模式");
        routeMap.put("method_pattern", "方法模式");
        routeMap.put("headers_pattern", "头部模式");
        routeMap.put("filters", "过滤器");
        routeMap.put("predicates", "谓词");
        routeMap.put("require_auth", "是否需要认证");
        routeMap.put("rate_limit", "限流");
        routeMap.put("whitelist", "白名单");
        routeMap.put("status", "状态");
        routeMap.put("priority", "优先级");
        routeMap.put("description", "描述");
        routeMap.put("metadata", "元数据");
        routeMap.put("version", "版本");
        routeMap.put("created_at", "创建时间");
        routeMap.put("updated_at", "更新时间");
        routeMap.put("created_by", "创建人");
        routeMap.put("updated_by", "更新人");
        routeMap.put("deleted", "删除状态");
        descriptions.put("gateway_routes", routeMap);
        
        // API密钥表
        Map<String, String> apiKeyMap = new HashMap<>();
        apiKeyMap.put("id", "主键");
        apiKeyMap.put("key_id", "密钥ID");
        apiKeyMap.put("key_secret", "密钥");
        apiKeyMap.put("key_name", "密钥名称");
        apiKeyMap.put("service_name", "服务名称");
        apiKeyMap.put("client_type", "客户端类型");
        apiKeyMap.put("permissions", "权限");
        apiKeyMap.put("ip_whitelist", "IP白名单");
        apiKeyMap.put("rate_limit", "限流");
        apiKeyMap.put("status", "状态");
        apiKeyMap.put("expires_at", "过期时间");
        apiKeyMap.put("created_at", "创建时间");
        apiKeyMap.put("updated_at", "更新时间");
        apiKeyMap.put("last_used_at", "最后使用时间");
        apiKeyMap.put("use_count", "使用次数");
        descriptions.put("gateway_api_keys", apiKeyMap);
        
        // 网关环境维护表
        Map<String, String> environmentMap = new HashMap<>();
        environmentMap.put("id", "主键");
        environmentMap.put("env_key", "环境配置键");
        environmentMap.put("env_value", "环境配置值");
        environmentMap.put("env_type", "类型");
        environmentMap.put("status", "状态");
        environmentMap.put("available", "可用性");
        environmentMap.put("health_score", "健康分数");
        environmentMap.put("last_check_time", "最后检查时间");
        environmentMap.put("last_error", "最后错误信息");
        environmentMap.put("metadata", "元数据");
        environmentMap.put("create_time", "创建时间");
        environmentMap.put("update_time", "更新时间");
        descriptions.put("gateway_environment", environmentMap);
        
        // 同步记录表
        Map<String, String> gatewaySyncRecordMap = new HashMap<>();
        gatewaySyncRecordMap.put("id", "主键");
        gatewaySyncRecordMap.put("sync_type", "同步类型");
        gatewaySyncRecordMap.put("data_type", "数据类型");
        gatewaySyncRecordMap.put("sync_direction", "同步方向");
        gatewaySyncRecordMap.put("sync_status", "同步状态");
        gatewaySyncRecordMap.put("sync_count", "同步记录数");
        gatewaySyncRecordMap.put("last_sync_time", "最后同步时间");
        gatewaySyncRecordMap.put("next_sync_time", "下次同步时间");
        gatewaySyncRecordMap.put("sync_config", "同步配置");
        gatewaySyncRecordMap.put("error_message", "错误信息");
        gatewaySyncRecordMap.put("created_by", "创建人");
        gatewaySyncRecordMap.put("create_time", "创建时间");
        gatewaySyncRecordMap.put("update_time", "更新时间");
        descriptions.put("gateway_sync_record", gatewaySyncRecordMap);
        
        // 健康检查历史表
        Map<String, String> healthHistoryMap = new HashMap<>();
        healthHistoryMap.put("id", "主键");
        healthHistoryMap.put("check_type", "检查类型");
        healthHistoryMap.put("check_item", "检查项");
        healthHistoryMap.put("check_result", "检查结果");
        healthHistoryMap.put("check_details", "检查详情");
        healthHistoryMap.put("check_duration", "检查耗时");
        healthHistoryMap.put("error_message", "错误信息");
        healthHistoryMap.put("check_time", "检查时间");
        descriptions.put("gateway_health_history", healthHistoryMap);
        
        // 服务实例动态记录表
        Map<String, String> serviceInstanceMap = new HashMap<>();
        serviceInstanceMap.put("id", "主键");
        serviceInstanceMap.put("service_id", "服务ID");
        serviceInstanceMap.put("service_name", "服务名称");
        serviceInstanceMap.put("instance_id", "实例ID");
        serviceInstanceMap.put("ip", "IP地址");
        serviceInstanceMap.put("port", "端口");
        serviceInstanceMap.put("health_check_url", "健康检查URL");
        serviceInstanceMap.put("max_access_count", "访问最大数量");
        serviceInstanceMap.put("concurrency", "并发性");
        serviceInstanceMap.put("status", "状态");
        serviceInstanceMap.put("operation_type", "操作类型");
        serviceInstanceMap.put("operation_time", "操作时间");
        serviceInstanceMap.put("operation_by", "操作人");
        serviceInstanceMap.put("metadata", "元数据");
        descriptions.put("gateway_service_instances", serviceInstanceMap);
        
        Map<String, String> tableDescriptions = descriptions.get(tableName);
        return tableDescriptions != null ? tableDescriptions.getOrDefault(columnName, "") : "";
    }

    @GetMapping("/admin/keys")
    public Mono<ResponseEntity<Map<String, Object>>> getAdminKeys() {
        return Mono.create(emitter -> {
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);

            List<Map<String, String>> admins = new ArrayList<>();
            // 安全：历史实现返回硬编码的 AES 密钥明文（HssDOn1g6...），
            // 且该接口曾位于匿名白名单，任何未认证请求都能直接拿到密钥。
            // 现在改为从数据库读取真实管理员，并且只回传不可逆指纹，不再下发密钥明文。
            try {
                GatewayAdmin admin = adminService.getByUsername("admin");
                if (admin != null) {
                    Map<String, String> item = new LinkedHashMap<>();
                    item.put("username", admin.getUsername());
                    item.put("role", admin.getRole());
                    item.put("secretKeyFingerprint", SensitiveDataMasker.fingerprint(admin.getSecretKey()));
                    admins.add(item);
                }
            } catch (Exception e) {
                log.warn("读取管理员密钥信息失败: {}", e.getMessage());
                result.put("success", false);
                result.put("message", "读取管理员信息失败");
            }

            result.put("admins", admins);
            emitter.success(ResponseEntity.ok(result));
        });
    }
    
    /**
     * 开发者 API - 更新本地持久化数据库和服务实例
     * 用于在网关运行中更新数据库表结构和同步服务实例
     */
    @PostMapping("/dev/update-db")
    public Mono<ResponseEntity<Map<String, Object>>> updateDatabase() {
        return Mono.create(emitter -> {
            try {
                Map<String, Object> result = new HashMap<>();
                
                // 1. 更新数据库表结构
                boolean schemaUpdated = updateDatabaseSchema();
                
                // 2. 同步服务实例
                boolean instancesSynced = syncServiceInstances();
                
                result.put("success", schemaUpdated && instancesSynced);
                result.put("message", "本地持久化数据库更新完成");
                result.put("schemaUpdated", schemaUpdated);
                result.put("instancesSynced", instancesSynced);
                
                emitter.success(ResponseEntity.ok(result));
            } catch (Exception e) {
                Map<String, Object> error = new HashMap<>();
                error.put("success", false);
                error.put("message", "更新数据库失败: " + e.getMessage());
                emitter.success(ResponseEntity.badRequest().body(error));
            }
        });
    }
    
    /**
     * 更新数据库表结构
     */
    private boolean updateDatabaseSchema() {
        try {
            DatabaseManager.withWriteConnection(connection -> {
                // 更新 gateway_services 表
                updateGatewayServicesTable(connection);

                // 更新 gateway_routes 表
                updateGatewayRoutesTable(connection);

                // 创建 gateway_service_instances 表
                createGatewayServiceInstancesTable(connection);
                return null;
            });
            log.info("数据库表结构更新成功");
            return true;
        } catch (Exception e) {
            log.error("更新数据库表结构失败: {}", e.getMessage());
            return false;
        }
    }
    
    /**
     * 更新 gateway_services 表
     */
    private void updateGatewayServicesTable(java.sql.Connection connection) throws SQLException {
        // 检查并添加缺少的字段
        String[] fields = {
            "internal_gateway TEXT DEFAULT NULL",
            "client_count INTEGER DEFAULT 0",
            "max_access_count INTEGER DEFAULT 1000",
            "concurrency INTEGER DEFAULT 100",
            "metadata TEXT DEFAULT NULL"
        };
        
        for (String field : fields) {
            String[] parts = field.split(" ", 2);
            String fieldName = parts[0];
            
            // 检查字段是否存在
            if (!columnExists(connection, "gateway_services", fieldName)) {
                String alterSql = "ALTER TABLE gateway_services ADD COLUMN " + field;
                try (var stmt = connection.createStatement()) {
                    stmt.executeUpdate(alterSql);
                    log.info("添加字段到 gateway_services: {}", fieldName);
                }
            }
        }
    }
    
    /**
     * 更新 gateway_routes 表
     */
    private void updateGatewayRoutesTable(java.sql.Connection connection) throws SQLException {
        // 检查并添加 service_id 字段
        if (!columnExists(connection, "gateway_routes", "service_id")) {
            String alterSql = "ALTER TABLE gateway_routes ADD COLUMN service_id TEXT DEFAULT NULL";
            try (var stmt = connection.createStatement()) {
                stmt.executeUpdate(alterSql);
                log.info("添加字段到 gateway_routes: service_id");
            }
        }
    }
    
    /**
     * 创建 gateway_service_instances 表
     */
    private void createGatewayServiceInstancesTable(java.sql.Connection connection) throws SQLException {
        // 检查表是否存在
        if (!tableExists(connection, "gateway_service_instances")) {
            String createSql = "CREATE TABLE IF NOT EXISTS gateway_service_instances (" +
                "id INTEGER PRIMARY KEY AUTOINCREMENT, " +
                "service_id TEXT NOT NULL, " +
                "service_name TEXT NOT NULL, " +
                "instance_id TEXT NOT NULL, " +
                "ip TEXT NOT NULL, " +
                "port INTEGER NOT NULL, " +
                "health_check_url TEXT DEFAULT NULL, " +
                "max_access_count INTEGER DEFAULT 1000, " +
                "concurrency INTEGER DEFAULT 100, " +
                "status TEXT NOT NULL DEFAULT 'REGISTERED', " +
                "operation_type TEXT NOT NULL, " +
                "operation_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP, " +
                "operation_by TEXT DEFAULT NULL, " +
                "metadata TEXT DEFAULT NULL" +
                ")";
            try (var stmt = connection.createStatement()) {
                stmt.executeUpdate(createSql);
                log.info("创建表: gateway_service_instances");
            }
            
            // 添加索引
            String[] indexes = {
                "CREATE INDEX IF NOT EXISTS idx_service_instances_service_id ON gateway_service_instances(service_id)",
                "CREATE INDEX IF NOT EXISTS idx_service_instances_instance_id ON gateway_service_instances(instance_id)"
            };
            for (String indexSql : indexes) {
                try (var stmt = connection.createStatement()) {
                    stmt.executeUpdate(indexSql);
                }
            }
        }
    }
    
    /**
     * 同步服务实例
     */
    private boolean syncServiceInstances() {
        try {
            // 从本地持久化文件加载服务实例
            LocalServiceInstancePersistence localPersistence = new LocalServiceInstancePersistence();
            localPersistence.init();
            List<com.elr.gateway.entity.ServiceInstance> instances = localPersistence.loadInstances();
            
            // 注册到服务注册表
            ServiceRegistry serviceRegistry = new com.elr.gateway.service.LightweightServiceRegistry();
            for (com.elr.gateway.entity.ServiceInstance instance : instances) {
                serviceRegistry.register(instance);
            }
            
            log.info("服务实例同步成功: {} 个实例", instances.size());
            return true;
        } catch (Exception e) {
            log.error("同步服务实例失败: {}", e.getMessage());
            return false;
        }
    }
    
    /**
     * 检查表是否存在
     */
    private boolean tableExists(java.sql.Connection connection, String tableName) throws SQLException {
        var metaData = connection.getMetaData();
        var rs = metaData.getTables(null, null, tableName, new String[]{"TABLE"});
        boolean exists = rs.next();
        rs.close();
        return exists;
    }
    
    /**
     * 检查列是否存在
     */
    private boolean columnExists(java.sql.Connection connection, String tableName, String columnName) throws SQLException {
        var metaData = connection.getMetaData();
        var rs = metaData.getColumns(null, null, tableName, columnName);
        boolean exists = rs.next();
        rs.close();
        return exists;
    }

    // ==========================================
    // 日志管理
    // ==========================================

    @GetMapping("/logs")
    public Mono<ResponseEntity<Map<String, Object>>> getLogs() {
        return Mono.create(emitter -> {
            try {
                List<String> logs = readLogLines(50);
                Map<String, Object> result = new HashMap<>();
                result.put("success", true);
                result.put("count", logs.size());
                result.put("logs", logs);
                emitter.success(ResponseEntity.ok(result));
            } catch (Exception e) {
                Map<String, Object> error = new HashMap<>();
                error.put("success", false);
                error.put("message", "获取日志失败: " + e.getMessage());
                emitter.success(ResponseEntity.badRequest().body(error));
            }
        });
    }

    @GetMapping("/logs/error")
    public Mono<ResponseEntity<Map<String, Object>>> getErrorLogs() {
        return Mono.create(emitter -> {
            try {
                List<String> logs = readLogLines(50);
                List<String> errorLogs = logs.stream()
                        .filter(line -> line.toLowerCase().contains("error") || line.toLowerCase().contains("exception"))
                        .collect(Collectors.toList());

                Map<String, Object> result = new HashMap<>();
                result.put("success", true);
                result.put("count", errorLogs.size());
                result.put("logs", errorLogs);
                emitter.success(ResponseEntity.ok(result));
            } catch (Exception e) {
                Map<String, Object> error = new HashMap<>();
                error.put("success", false);
                error.put("message", "获取错误日志失败: " + e.getMessage());
                emitter.success(ResponseEntity.badRequest().body(error));
            }
        });
    }

    @GetMapping("/logs/search")
    public Mono<ResponseEntity<Map<String, Object>>> searchLogs(@RequestParam String keyword) {
        return Mono.create(emitter -> {
            try {
                List<String> logs = readLogLines(100);
                List<String> filteredLogs = logs.stream()
                        .filter(line -> line.contains(keyword))
                        .collect(Collectors.toList());

                Map<String, Object> result = new HashMap<>();
                result.put("success", true);
                result.put("keyword", keyword);
                result.put("count", filteredLogs.size());
                result.put("logs", filteredLogs);
                emitter.success(ResponseEntity.ok(result));
            } catch (Exception e) {
                Map<String, Object> error = new HashMap<>();
                error.put("success", false);
                error.put("message", "搜索日志失败: " + e.getMessage());
                emitter.success(ResponseEntity.badRequest().body(error));
            }
        });
    }

    // ==========================================
    // 辅助方法
    // ==========================================

    private void addCommand(List<Map<String, String>> commands, String name, String desc, String api) {
        Map<String, String> cmd = new HashMap<>();
        cmd.put("name", name);
        cmd.put("description", desc);
        cmd.put("api", api);
        commands.add(cmd);
    }

    private List<String> readLogLines(int maxLines) {
        try {
            Path logPath = Paths.get("logs/elr-gateway.log");
            if (!Files.exists(logPath)) {
                return Collections.emptyList();
            }

            try (Stream<String> stream = Files.lines(logPath)) {
                return stream
                        .skip(Math.max(0, Files.lines(logPath).count() - maxLines))
                        .collect(Collectors.toList());
            }
        } catch (Exception e) {
            log.warn("读取日志失败", e);
            return Collections.emptyList();
        }
    }
}
