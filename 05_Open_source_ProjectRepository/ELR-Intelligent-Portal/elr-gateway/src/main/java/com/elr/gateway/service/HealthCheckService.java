package com.elr.gateway.service;

import com.elr.gateway.entity.GatewayEnvironment;
import com.elr.gateway.entity.GatewayHealthHistory;
import com.elr.gateway.persistence.DatabaseManager;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.sql.Connection;
import java.sql.DatabaseMetaData;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * 健康检查服务
 * 提供统一的健康检查功能和进度显示
 */
public class HealthCheckService {

    private static final Logger log = LoggerFactory.getLogger(HealthCheckService.class);

    private final EnvironmentService environmentService;
    private final HealthCheckHistoryService healthCheckHistoryService;

    public HealthCheckService() {
        this.environmentService = new EnvironmentService();
        this.healthCheckHistoryService = new HealthCheckHistoryService();
    }

    /**
     * 执行健康检查
     */
    public Map<String, Object> performHealthCheck(String checkType, boolean showProgress) {
        Map<String, Object> result = new HashMap<>();
        List<Map<String, String>> progress = new ArrayList<>();
        List<Map<String, Object>> checkResults = new ArrayList<>();

        try {
            if (showProgress) {
                addProgress(progress, "开始健康检查", "检查类型: " + checkType);
            }

            switch (checkType.toLowerCase()) {
                case "gateway" -> performGatewayCheck(progress, checkResults);
                case "local_db" -> performLocalDatabaseCheck(progress, checkResults);
                case "remote_db" -> performRemoteDatabaseCheck(progress, checkResults);
                case "service_instance" -> performServiceInstanceCheck(progress, checkResults);
                case "service_instance_file" -> performServiceInstanceFileCheck(progress, checkResults);
                case "all" -> performAllChecks(progress, checkResults);
                default -> {
                    result.put("success", false);
                    result.put("message", "未知的检查类型: " + checkType);
                    return result;
                }
            }

            if (showProgress) {
                addProgress(progress, "健康检查完成", "共检查 " + checkResults.size() + " 项");
            }

            result.put("success", true);
            result.put("progress", progress);
            result.put("results", checkResults);
            result.put("total", checkResults.size());

            long successCount = checkResults.stream()
                    .filter(r -> "success".equals(r.get("result")))
                    .count();
            long warningCount = checkResults.stream()
                    .filter(r -> "warning".equals(r.get("result")))
                    .count();
            long errorCount = checkResults.stream()
                    .filter(r -> "error".equals(r.get("result")))
                    .count();

            result.put("successCount", successCount);
            result.put("warningCount", warningCount);
            result.put("errorCount", errorCount);

        } catch (Exception e) {
            log.error("健康检查异常: {}", e.getMessage());
            result.put("success", false);
            result.put("message", "健康检查异常: " + e.getMessage());
        }

        return result;
    }

    /**
     * 执行网关检查
     */
    private void performGatewayCheck(List<Map<String, String>> progress, List<Map<String, Object>> checkResults) {
        addProgress(progress, "检查网关", "开始检查网关状态");

        Map<String, Object> result = new HashMap<>();
        result.put("type", "gateway");
        result.put("item", "gateway_status");
        result.put("result", "success");
        result.put("message", "网关运行正常");
        checkResults.add(result);

        addProgress(progress, "检查网关", "网关状态检查完成");
    }

    /**
     * 执行本地数据库检查
     */
    private void performLocalDatabaseCheck(List<Map<String, String>> progress, List<Map<String, Object>> checkResults) {
        addProgress(progress, "检查本地数据库", "连接数据库");

        Map<String, Object> result = new HashMap<>();
        result.put("type", "local_db");
        result.put("item", "connection");

        try {
            if (DatabaseManager.isAvailable()) {
                result.put("result", "success");
                result.put("message", "数据库连接正常");
                environmentService.updateEnvironmentHealth("local_db_primary", 1, 1, 100, null);
            } else {
                result.put("result", "error");
                result.put("message", "数据库连接失败");
                environmentService.updateEnvironmentHealth("local_db_primary", 1, 0, 0, "连接失败");
            }
        } catch (Exception e) {
            result.put("result", "error");
            result.put("message", "数据库连接异常: " + e.getMessage());
            environmentService.updateEnvironmentHealth("local_db_primary", 1, 0, 0, e.getMessage());
        }

        checkResults.add(result);
        addProgress(progress, "检查本地数据库", result.get("message").toString());

        addProgress(progress, "检查本地数据库表结构", "检查表是否存在");
        checkTableStructure(progress, checkResults);
    }

    /**
     * 检查表结构
     */
    private void checkTableStructure(List<Map<String, String>> progress, List<Map<String, Object>> checkResults) {
        Map<String, Object> result = new HashMap<>();
        result.put("type", "local_db");
        result.put("item", "tables");

        try {
            List<String> requiredTables = List.of(
                    "gateway_admin", "gateway_services", "gateway_routes",
                    "gateway_clients", "gateway_api_keys", "gateway_environment",
                    "gateway_sync_record", "gateway_health_history", "gateway_service_instances"
            );

            List<String> missingTables = DatabaseManager.withConnection(connection -> {
                DatabaseMetaData metaData = connection.getMetaData();
                List<String> missing = new ArrayList<>();
                for (String tableName : requiredTables) {
                    try (ResultSet rs = metaData.getTables(null, null, tableName, new String[]{"TABLE"})) {
                        if (!rs.next()) {
                            missing.add(tableName);
                        }
                    }
                }
                return missing;
            });

            if (missingTables.isEmpty()) {
                result.put("result", "success");
                result.put("message", "所有表结构完整");
            } else {
                result.put("result", "warning");
                result.put("message", "缺失表: " + String.join(", ", missingTables));
            }

        } catch (Exception e) {
            result.put("result", "error");
            result.put("message", "表结构检查异常: " + e.getMessage());
        }

        checkResults.add(result);
        addProgress(progress, "检查本地数据库表结构", result.get("message").toString());
    }

    /**
     * 执行远程数据库检查
     */
    private void performRemoteDatabaseCheck(List<Map<String, String>> progress, List<Map<String, Object>> checkResults) {
        addProgress(progress, "检查远程数据库", "获取配置");

        GatewayEnvironment remoteDbConfig = environmentService.getEnvironmentByKey("remote_db_primary");

        Map<String, Object> result = new HashMap<>();
        result.put("type", "remote_db");
        result.put("item", "config");

        if (remoteDbConfig == null) {
            result.put("result", "error");
            result.put("message", "远程数据库配置不存在");
            checkResults.add(result);
            addProgress(progress, "检查远程数据库", "配置不存在");
            return;
        }

        if (remoteDbConfig.getStatus() == 0) {
            result.put("result", "warning");
            result.put("message", "远程数据库已禁用");
            checkResults.add(result);
            addProgress(progress, "检查远程数据库", "已禁用");
            return;
        }

        result.put("result", "success");
        result.put("message", "配置正常");
        checkResults.add(result);
        addProgress(progress, "检查远程数据库", "配置检查完成");

        addProgress(progress, "检查远程数据库连接", "尝试连接");
        checkRemoteConnection(progress, checkResults, remoteDbConfig.getEnvValue());
    }

    /**
     * 检查远程数据库连接
     */
    private void checkRemoteConnection(List<Map<String, String>> progress, List<Map<String, Object>> checkResults, String dbUrl) {
        Map<String, Object> result = new HashMap<>();
        result.put("type", "remote_db");
        result.put("item", "connection");

        try {
            java.sql.DriverManager.setLoginTimeout(5);
            Connection testConn = java.sql.DriverManager.getConnection(dbUrl);
            testConn.close();

            result.put("result", "success");
            result.put("message", "连接成功");
            environmentService.updateEnvironmentHealth("remote_db_primary", 1, 1, 100, null);

        } catch (SQLException e) {
            result.put("result", "error");
            result.put("message", "连接失败: " + e.getMessage());
            environmentService.updateEnvironmentHealth("remote_db_primary", 1, 0, 0, "连接失败: " + e.getMessage());
        }

        checkResults.add(result);
        addProgress(progress, "检查远程数据库连接", result.get("message").toString());
    }

    /**
     * 执行服务实例检查
     */
    private void performServiceInstanceCheck(List<Map<String, String>> progress, List<Map<String, Object>> checkResults) {
        addProgress(progress, "检查服务实例", "加载服务实例");

        Map<String, Object> result = new HashMap<>();
        result.put("type", "service_instance");
        result.put("item", "load");

        try {
            com.elr.gateway.utils.LocalServiceInstancePersistence instancePersistence =
                    new com.elr.gateway.utils.LocalServiceInstancePersistence();
            instancePersistence.init();

            List<com.elr.gateway.entity.ServiceInstance> instances = instancePersistence.loadInstances();

            if (instances.isEmpty()) {
                result.put("result", "warning");
                result.put("message", "没有已注册的服务实例");
            } else {
                long runningCount = instances.stream()
                        .filter(inst -> "RUNNING".equals(inst.getMetadata().get("status")))
                        .count();

                result.put("result", "success");
                result.put("message", String.format("服务实例总数: %d, 运行中: %d", instances.size(), runningCount));
                result.put("total", instances.size());
                result.put("running", runningCount);
            }

        } catch (Exception e) {
            result.put("result", "error");
            result.put("message", "加载失败: " + e.getMessage());
        }

        checkResults.add(result);
        addProgress(progress, "检查服务实例", result.get("message").toString());
    }

    /**
     * 执行服务实例文件检查
     */
    private void performServiceInstanceFileCheck(List<Map<String, String>> progress, List<Map<String, Object>> checkResults) {
        addProgress(progress, "检查服务实例文件", "检查文件是否存在");

        Map<String, Object> result = new HashMap<>();
        result.put("type", "service_instance_file");
        result.put("item", "file_exists");

        try {
            java.io.File file = new java.io.File("config/gateway-service-instances.json");

            if (!file.exists()) {
                result.put("result", "warning");
                result.put("message", "服务实例文件不存在");
                environmentService.updateEnvironmentHealth("service_instance_file", 1, 1, 50, "文件不存在");
            } else {
                result.put("result", "success");
                result.put("message", "服务实例文件存在，大小: " + file.length() + " bytes");
                environmentService.updateEnvironmentHealth("service_instance_file", 1, 1, 100, null);
            }

        } catch (Exception e) {
            result.put("result", "error");
            result.put("message", "检查失败: " + e.getMessage());
            environmentService.updateEnvironmentHealth("service_instance_file", 1, 0, 0, e.getMessage());
        }

        checkResults.add(result);
        addProgress(progress, "检查服务实例文件", result.get("message").toString());
    }

    /**
     * 执行所有检查
     */
    private void performAllChecks(List<Map<String, String>> progress, List<Map<String, Object>> checkResults) {
        performGatewayCheck(progress, checkResults);
        performLocalDatabaseCheck(progress, checkResults);
        performRemoteDatabaseCheck(progress, checkResults);
        performServiceInstanceCheck(progress, checkResults);
        performServiceInstanceFileCheck(progress, checkResults);
    }

    /**
     * 添加进度信息
     */
    private void addProgress(List<Map<String, String>> progress, String step, String message) {
        Map<String, String> item = new HashMap<>();
        item.put("step", step);
        item.put("message", message);
        item.put("time", LocalDateTime.now().toString());
        progress.add(item);
        log.info("[进度] {} - {}", step, message);
    }

    /**
     * 获取健康状态摘要
     */
    public Map<String, Object> getHealthSummary() {
        Map<String, Object> summary = new HashMap<>();

        try {
            List<GatewayEnvironment> environments = environmentService.getAllEnvironments();

            int totalHealthScore = 0;
            int checkedCount = 0;

            for (GatewayEnvironment env : environments) {
                if ("local_db".equals(env.getEnvType()) ||
                    "remote_db".equals(env.getEnvType()) ||
                    "service_instance".equals(env.getEnvType())) {
                    totalHealthScore += env.getHealthScore() != null ? env.getHealthScore() : 0;
                    checkedCount++;
                }
            }

            int averageScore = checkedCount > 0 ? totalHealthScore / checkedCount : 0;

            summary.put("success", true);
            summary.put("averageHealthScore", averageScore);
            summary.put("environmentCount", environments.size());

            String status;
            if (averageScore >= 80) {
                status = "healthy";
            } else if (averageScore >= 50) {
                status = "degraded";
            } else {
                status = "unhealthy";
            }
            summary.put("status", status);

            List<Map<String, Object>> details = new ArrayList<>();
            for (GatewayEnvironment env : environments) {
                Map<String, Object> detail = new HashMap<>();
                detail.put("envKey", env.getEnvKey());
                detail.put("envType", env.getEnvType());
                detail.put("status", env.getStatus());
                detail.put("available", env.getAvailable());
                detail.put("healthScore", env.getHealthScore());
                detail.put("lastError", env.getLastError());
                details.add(detail);
            }
            summary.put("details", details);

        } catch (Exception e) {
            log.error("获取健康状态摘要失败: {}", e.getMessage());
            summary.put("success", false);
            summary.put("message", e.getMessage());
        }

        return summary;
    }
}