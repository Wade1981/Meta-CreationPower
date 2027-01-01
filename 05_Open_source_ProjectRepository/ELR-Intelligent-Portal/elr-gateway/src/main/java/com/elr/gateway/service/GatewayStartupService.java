package com.elr.gateway.service;

import com.elr.gateway.entity.GatewayEnvironment;
import com.elr.gateway.entity.GatewayHealthHistory;
import com.elr.gateway.entity.GatewaySyncRecord;
import com.elr.gateway.persistence.DatabaseManager;
import com.elr.gateway.utils.LocalServiceInstancePersistence;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.sql.Connection;
import java.sql.DatabaseMetaData;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.LocalDateTime;
import java.util.List;

/**
 * 网关启动环境检查服务
 * 负责网关启动时的环境检查和服务实例加载
 */
public class GatewayStartupService {

    private static final Logger log = LoggerFactory.getLogger(GatewayStartupService.class);

    private final EnvironmentService environmentService;
    private final HealthCheckHistoryService healthCheckHistoryService;
    private final SyncRecordService syncRecordService;

    public GatewayStartupService() {
        this.environmentService = new EnvironmentService();
        this.healthCheckHistoryService = new HealthCheckHistoryService();
        this.syncRecordService = new SyncRecordService();
    }

    /**
     * 执行网关启动环境检查
     */
    public void performStartupChecks() {
        log.info("========== 网关启动环境检查开始 ==========");
        long startTime = System.currentTimeMillis();

        try {
            checkLocalDatabase();
            checkRemoteDatabase();
            loadServiceInstances();
            log.info("网关启动环境检查完成");

            long duration = System.currentTimeMillis() - startTime;
            log.info("========== 网关启动环境检查完成，耗时: {}ms ==========", duration);
        } catch (Exception e) {
            log.error("网关启动环境检查失败: {}", e.getMessage(), e);
            recordHealthCheck("gateway", "startup_check", "error", null, e.getMessage());
        }
    }

    /**
     * 检查本地数据库
     */
    private void checkLocalDatabase() {
        log.info("检查本地数据库...");
        long startTime = System.currentTimeMillis();

        try {
            boolean adminTablePresent = DatabaseManager.withConnection(connection -> {
                DatabaseMetaData metaData = connection.getMetaData();
                try (ResultSet tables = metaData.getTables(null, null, "gateway_admin", new String[]{"TABLE"})) {
                    return tables.next();
                }
            });

            if (adminTablePresent) {
                log.info("本地数据库检查成功");
                environmentService.updateEnvironmentHealth("local_db_primary", 1, 1, 100, null);
                recordHealthCheck("local_db", "connection", "success", "数据库连接正常", null);
            } else {
                log.warn("本地数据库表结构不完整");
                environmentService.updateEnvironmentHealth("local_db_primary", 1, 0, 50, "表结构不完整");
                recordHealthCheck("local_db", "tables", "warning", null, "表结构不完整");
            }

            long duration = System.currentTimeMillis() - startTime;
            log.info("本地数据库检查完成，耗时: {}ms", duration);

        } catch (Exception e) {
            log.error("本地数据库检查异常: {}", e.getMessage());
            environmentService.updateEnvironmentHealth("local_db_primary", 0, 0, 0, e.getMessage());
            recordHealthCheck("local_db", "connection", "error", null, e.getMessage());
        }
    }

    /**
     * 检查远程数据库
     */
    private void checkRemoteDatabase() {
        log.info("检查远程数据库...");
        long startTime = System.currentTimeMillis();

        GatewayEnvironment remoteDbConfig = environmentService.getEnvironmentByKey("remote_db_primary");

        if (remoteDbConfig == null) {
            log.warn("远程数据库配置不存在");
            environmentService.updateEnvironmentHealth("remote_db_primary", 0, 0, 0, "配置不存在");
            return;
        }

        if (remoteDbConfig.getStatus() == 0) {
            log.info("远程数据库已被禁用");
            environmentService.updateEnvironmentHealth("remote_db_primary", 0, 0, 0, "已被禁用");
            return;
        }

        try {
            String dbUrl = remoteDbConfig.getEnvValue();
            if (dbUrl == null || dbUrl.isEmpty()) {
                log.error("远程数据库URL为空");
                environmentService.updateEnvironmentHealth("remote_db_primary", 1, 0, 0, "数据库URL为空");
                recordHealthCheck("remote_db", "connection", "error", null, "数据库URL为空");
                return;
            }

            boolean canConnect = testRemoteConnection(dbUrl);

            if (canConnect) {
                boolean isAvailable = testRemoteAvailability(dbUrl);
                if (isAvailable) {
                    log.info("远程数据库检查成功，可用");
                    environmentService.updateEnvironmentHealth("remote_db_primary", 1, 1, 100, null);
                    recordHealthCheck("remote_db", "connection", "success", "数据库连接正常", null);
                } else {
                    log.error("远程数据库不可用");
                    environmentService.updateEnvironmentHealth("remote_db_primary", 1, 0, 50, "数据库不可用");
                    recordHealthCheck("remote_db", "availability", "error", null, "数据库不可用");
                }
            } else {
                log.error("远程数据库连接失败");
                environmentService.updateEnvironmentHealth("remote_db_primary", 1, 0, 0, "连接失败");
                recordHealthCheck("remote_db", "connection", "error", null, "连接失败");
            }

            long duration = System.currentTimeMillis() - startTime;
            log.info("远程数据库检查完成，耗时: {}ms", duration);

        } catch (Exception e) {
            log.error("远程数据库检查异常: {}", e.getMessage());
            environmentService.updateEnvironmentHealth("remote_db_primary", 1, 0, 0, e.getMessage());
            recordHealthCheck("remote_db", "connection", "error", null, e.getMessage());
        }
    }

    /**
     * 测试远程数据库连接
     */
    private boolean testRemoteConnection(String dbUrl) {
        try {
            java.sql.DriverManager.setLoginTimeout(5);
            Connection testConn = java.sql.DriverManager.getConnection(dbUrl);
            testConn.close();
            return true;
        } catch (SQLException e) {
            log.debug("远程数据库连接测试失败: {}", e.getMessage());
            return false;
        }
    }

    /**
     * 测试远程数据库可用性
     */
    private boolean testRemoteAvailability(String dbUrl) {
        try {
            Connection testConn = java.sql.DriverManager.getConnection(dbUrl);
            DatabaseMetaData metaData = testConn.getMetaData();
            ResultSet rs = metaData.getTables(null, null, "gateway_admin", new String[]{"TABLE"});
            boolean available = rs.next();
            rs.close();
            testConn.close();
            return available;
        } catch (SQLException e) {
            log.debug("远程数据库可用性测试失败: {}", e.getMessage());
            return false;
        }
    }

    /**
     * 加载服务实例
     */
    private void loadServiceInstances() {
        log.info("加载服务实例...");
        long startTime = System.currentTimeMillis();

        try {
            LocalServiceInstancePersistence instancePersistence = new LocalServiceInstancePersistence();
            instancePersistence.init();

            List<com.elr.gateway.entity.ServiceInstance> instances = instancePersistence.loadInstances();

            log.info("从本地文件加载了 {} 个服务实例", instances.size());

            if (instances.isEmpty()) {
                log.info("服务实例文件为空或不存在");
                environmentService.updateEnvironmentHealth("service_instance_file", 1, 1, 100, null);
                recordHealthCheck("service_instance_file", "load", "success", "0 个实例", null);
            } else {
                int runningCount = 0;
                for (com.elr.gateway.entity.ServiceInstance instance : instances) {
                    if ("RUNNING".equals(instance.getMetadata().get("status"))) {
                        runningCount++;
                    }
                }

                log.info("服务实例状态: 总数={}, 运行中={}", instances.size(), runningCount);
                environmentService.updateEnvironmentHealth("service_instance_file", 1, 1, 100, null);
                recordHealthCheck("service_instance_file", "load", "success", String.format("总数=%d, 运行中=%d", instances.size(), runningCount), null);
            }

            long duration = System.currentTimeMillis() - startTime;
            log.info("服务实例加载完成，耗时: {}ms", duration);

        } catch (Exception e) {
            log.error("加载服务实例异常: {}", e.getMessage());
            environmentService.updateEnvironmentHealth("service_instance_file", 1, 0, 0, e.getMessage());
            recordHealthCheck("service_instance_file", "load", "error", null, e.getMessage());
        }
    }

    /**
     * 记录健康检查历史
     */
    private void recordHealthCheck(String checkType, String checkItem, String checkResult, String details, String errorMessage) {
        try {
            healthCheckHistoryService.recordHealthCheck(checkType, checkItem, checkResult, details, null, errorMessage);
        } catch (Exception e) {
            log.debug("记录健康检查历史失败: {}", e.getMessage());
        }
    }

    /**
     * 关闭资源（不需要定时检查，所以直接返回）
     */
    public void shutdown() {
        log.info("网关关闭，不需要清理健康检查线程资源");
    }
}