package com.elr.gateway.persistence;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.sql.*;
import java.util.Properties;

public class DatabaseSyncService {

    private static final Logger log = LoggerFactory.getLogger(DatabaseSyncService.class);

    /**
     * 检查远程数据库并同步表结构
     */
    public static void syncDatabaseStructure(String host, int port, String database, String username, String password) {
        log.info("开始检查远程数据库: {}:{}/{}", host, port, database);
        
        String url = String.format("jdbc:mysql://%s:%d/%s?useUnicode=true&characterEncoding=utf8&useSSL=false&serverTimezone=Asia/Shanghai",
                host, port, database);
        
        try (Connection remoteConn = DriverManager.getConnection(url, username, password)) {
            log.info("远程数据库连接成功");
            
            // 检查远程数据库表结构
            checkRemoteDatabaseStructure(remoteConn);
            
            // 同步本地和远程数据库表结构
            syncTableStructures(remoteConn);
            
        } catch (SQLException e) {
            if (e.getMessage().contains("Unknown database")) {
                // 远程数据库不存在，创建数据库
                createRemoteDatabase(host, port, username, password, database);
            } else {
                log.error("远程数据库检查失败: {}", e.getMessage());
            }
        }
    }

    /**
     * 创建远程数据库
     */
    private static void createRemoteDatabase(String host, int port, String username, String password, String database) {
        log.info("远程数据库不存在，开始创建数据库: {}", database);
        
        String url = String.format("jdbc:mysql://%s:%d?useUnicode=true&characterEncoding=utf8&useSSL=false&serverTimezone=Asia/Shanghai",
                host, port);
        
        try (Connection conn = DriverManager.getConnection(url, username, password);
             Statement stmt = conn.createStatement()) {
            
            // 创建数据库
            String createDbSql = String.format("CREATE DATABASE IF NOT EXISTS %s DEFAULT CHARACTER SET utf8mb4 DEFAULT COLLATE utf8mb4_unicode_ci", database);
            stmt.execute(createDbSql);
            log.info("远程数据库创建成功: {}", database);
            
            // 使用新创建的数据库
            stmt.execute(String.format("USE %s", database));
            
            // 创建表结构
            createRemoteTables(stmt);
            
        } catch (SQLException e) {
            log.error("创建远程数据库失败: {}", e.getMessage());
        }
    }

    /**
     * 检查远程数据库表结构
     */
    private static void checkRemoteDatabaseStructure(Connection conn) throws SQLException {
        log.info("检查远程数据库表结构");
        
        try (Statement stmt = conn.createStatement()) {
            // 检查必要的表是否存在
            String[] tables = {
                "gateway_admin",
                "sync_record",
                "gateway_services",
                "gateway_clients",
                "gateway_client_routes",
                "gateway_routes",
                "gateway_api_keys"
            };
            
            for (String table : tables) {
                if (!tableExists(conn, table)) {
                    log.info("远程数据库缺少表: {}", table);
                    createRemoteTable(stmt, table);
                }
            }
        }
    }

    /**
     * 同步本地和远程数据库表结构
     */
    private static void syncTableStructures(Connection remoteConn) throws SQLException {
        log.info("同步本地和远程数据库表结构");

        // 这里可以实现更复杂的同步逻辑
        // 例如：比较字段结构、索引等
        // 目前只检查表是否存在

        DatabaseManager.withWriteConnection(localConn -> {
            String[] tables = {
                "gateway_admin",
                "sync_record",
                "gateway_services",
                "gateway_clients",
                "gateway_client_routes",
                "gateway_routes",
                "gateway_api_keys"
            };

            for (String table : tables) {
                if (!tableExists(localConn, table)) {
                    log.info("本地数据库缺少表: {}", table);
                    // 从远程数据库同步表结构
                    syncTableFromRemote(localConn, remoteConn, table);
                }
            }
            return null;
        });
    }

    /**
     * 检查表是否存在
     */
    private static boolean tableExists(Connection conn, String tableName) throws SQLException {
        try (ResultSet rs = conn.getMetaData().getTables(null, null, tableName, new String[]{"TABLE"})) {
            return rs.next();
        }
    }

    /**
     * 在远程数据库创建表
     */
    private static void createRemoteTable(Statement stmt, String tableName) throws SQLException {
        log.info("在远程数据库创建表: {}", tableName);
        
        String sql = getCreateTableSql(tableName);
        if (sql != null) {
            stmt.execute(sql);
            log.info("表 {} 创建成功", tableName);
        }
    }

    /**
     * 创建远程数据库的所有表
     */
    private static void createRemoteTables(Statement stmt) throws SQLException {
        log.info("在远程数据库创建所有表");
        
        String[] tables = {
            "gateway_admin",
            "sync_record",
            "gateway_services",
            "gateway_clients",
            "gateway_client_routes",
            "gateway_routes",
            "gateway_api_keys"
        };
        
        for (String table : tables) {
            String sql = getCreateTableSql(table);
            if (sql != null) {
                stmt.execute(sql);
                log.info("表 {} 创建成功", table);
            }
        }
    }

    /**
     * 从远程数据库同步表结构到本地
     */
    private static void syncTableFromRemote(Connection localConn, Connection remoteConn, String tableName) throws SQLException {
        log.info("从远程数据库同步表结构: {}", tableName);
        
        // 获取远程表结构
        // 这里可以实现更复杂的同步逻辑
        // 目前直接使用预定义的表结构
        
        String sql = getCreateTableSql(tableName);
        if (sql != null) {
            try (Statement stmt = localConn.createStatement()) {
                stmt.execute(sql);
                log.info("表 {} 同步成功", tableName);
            }
        }
    }

    /**
     * 获取创建表的SQL语句
     */
    private static String getCreateTableSql(String tableName) {
        switch (tableName) {
            case "gateway_admin":
                return """
                    CREATE TABLE IF NOT EXISTS gateway_admin (
                        id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
                        username VARCHAR(50) NOT NULL UNIQUE COMMENT '用户名',
                        password VARCHAR(255) NOT NULL COMMENT '密码',
                        token VARCHAR(500) COMMENT '令牌',
                        secret_key VARCHAR(255) NOT NULL COMMENT '密钥',
                        role VARCHAR(20) NOT NULL COMMENT '角色',
                        permissions TEXT COMMENT '权限列表',
                        enabled BOOLEAN DEFAULT 1 COMMENT '是否启用',
                        create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
                        update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
                        last_login_time TIMESTAMP COMMENT '最后登录时间',
                        INDEX idx_username (username),
                        INDEX idx_role (role),
                        INDEX idx_enabled (enabled)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='管理员表'
                """;
            
            case "sync_record":
                return """
                    CREATE TABLE IF NOT EXISTS sync_record (
                        id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
                        sync_type VARCHAR(20) NOT NULL COMMENT '同步类型',
                        data_type VARCHAR(100) NOT NULL COMMENT '数据类型',
                        data_id VARCHAR(100) COMMENT '数据ID',
                        sync_data TEXT NOT NULL COMMENT '同步数据',
                        sync_status VARCHAR(20) DEFAULT 'PENDING' COMMENT '同步状态',
                        secret_key VARCHAR(255) NOT NULL COMMENT '密钥',
                        create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
                        sync_time TIMESTAMP COMMENT '同步时间',
                        INDEX idx_sync_type (sync_type),
                        INDEX idx_data_type (data_type),
                        INDEX idx_sync_status (sync_status),
                        INDEX idx_create_time (create_time)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='同步记录表'
                """;
            
            case "gateway_services":
                return """
                    CREATE TABLE IF NOT EXISTS gateway_services (
                        id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '服务ID',
                        service_id VARCHAR(64) NOT NULL UNIQUE COMMENT '服务唯一标识',
                        service_name VARCHAR(128) NOT NULL COMMENT '服务名称',
                        service_desc VARCHAR(512) COMMENT '服务描述',
                        service_url VARCHAR(255) NOT NULL COMMENT '服务地址',
                        service_port INT NOT NULL COMMENT '服务端口',
                        protocol VARCHAR(16) DEFAULT 'http' COMMENT '协议类型',
                        status TINYINT(1) DEFAULT 1 COMMENT '状态',
                        create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
                        update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
                        INDEX idx_service_id (service_id),
                        INDEX idx_service_name (service_name),
                        INDEX idx_status (status)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='微服务表'
                """;
            
            case "gateway_clients":
                return """
                    CREATE TABLE IF NOT EXISTS gateway_clients (
                        id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '客户端ID',
                        client_id VARCHAR(64) NOT NULL UNIQUE COMMENT '客户端唯一标识',
                        client_name VARCHAR(128) NOT NULL COMMENT '客户端名称',
                        client_desc VARCHAR(512) COMMENT '客户端描述',
                        client_type VARCHAR(32) DEFAULT 'miniprogram' COMMENT '客户端类型',
                        service_id VARCHAR(64) NOT NULL COMMENT '关联服务ID',
                        access_token VARCHAR(256) NOT NULL COMMENT '访问令牌',
                        token_expiry INT DEFAULT 7 COMMENT '令牌过期时间（天）',
                        status TINYINT(1) DEFAULT 1 COMMENT '状态',
                        create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
                        update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
                        INDEX idx_client_id (client_id),
                        INDEX idx_service_id (service_id),
                        INDEX idx_status (status)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='调用对象表'
                """;
            
            case "gateway_client_routes":
                return """
                    CREATE TABLE IF NOT EXISTS gateway_client_routes (
                        id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT 'ID',
                        client_id VARCHAR(64) NOT NULL COMMENT '客户端ID',
                        route_id VARCHAR(64) NOT NULL COMMENT '路由ID',
                        allowed_methods VARCHAR(64) DEFAULT '*' COMMENT '允许的HTTP方法',
                        access_level VARCHAR(20) DEFAULT 'READ' COMMENT '访问级别',
                        create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
                        INDEX idx_client_id (client_id),
                        INDEX idx_route_id (route_id)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='客户端路由表'
                """;
            
            case "gateway_routes":
                return """
                    CREATE TABLE IF NOT EXISTS gateway_routes (
                        id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '路由ID',
                        route_id VARCHAR(64) NOT NULL UNIQUE COMMENT '路由唯一标识',
                        route_name VARCHAR(128) NOT NULL COMMENT '路由名称',
                        service_name VARCHAR(64) NOT NULL COMMENT '目标服务名称',
                        service_host VARCHAR(255) NOT NULL COMMENT '目标服务主机地址',
                        service_port INT NOT NULL COMMENT '目标服务端口',
                        service_path VARCHAR(512) COMMENT '目标服务路径前缀',
                        service_url VARCHAR(512) COMMENT '完整服务URL（优先使用）',
                        protocol VARCHAR(16) DEFAULT 'http' COMMENT '协议类型 http/https',
                        load_balancer VARCHAR(32) COMMENT '负载均衡策略',
                        path_pattern VARCHAR(256) NOT NULL COMMENT '路径匹配模式',
                        method_pattern VARCHAR(64) DEFAULT '*' COMMENT 'HTTP方法匹配',
                        headers_pattern VARCHAR(512) COMMENT '请求头匹配条件',
                        filters JSON COMMENT '过滤器配置列表',
                        predicates JSON COMMENT '谓词配置列表',
                        require_auth TINYINT(1) DEFAULT 1 COMMENT '是否需要认证',
                        rate_limit INT DEFAULT 0 COMMENT '限流阈值（0表示不限）',
                        whitelist TINYINT(1) DEFAULT 0 COMMENT '是否在白名单',
                        status TINYINT(1) DEFAULT 1 COMMENT '状态：0禁用 1启用',
                        priority INT DEFAULT 100 COMMENT '优先级（数字越小优先级越高）',
                        description VARCHAR(512) COMMENT '路由描述',
                        metadata JSON COMMENT '额外元数据',
                        version INT DEFAULT 1 COMMENT '版本号',
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
                        created_by VARCHAR(64) COMMENT '创建人',
                        updated_by VARCHAR(64) COMMENT '更新人',
                        deleted TINYINT(1) DEFAULT 0 COMMENT '逻辑删除',
                        INDEX idx_route_id (route_id),
                        INDEX idx_service_name (service_name),
                        INDEX idx_status (status),
                        INDEX idx_priority (priority)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='网关路由配置表'
                """;
            
            case "gateway_api_keys":
                return """
                    CREATE TABLE IF NOT EXISTS gateway_api_keys (
                        id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT 'ID',
                        key_id VARCHAR(64) NOT NULL UNIQUE COMMENT '密钥ID',
                        key_secret VARCHAR(256) NOT NULL COMMENT '密钥（加密存储）',
                        key_name VARCHAR(128) NOT NULL COMMENT '密钥名称',
                        service_name VARCHAR(64) COMMENT '关联服务',
                        client_type VARCHAR(32) DEFAULT 'miniprogram' COMMENT '客户端类型：miniprogram/app/web',
                        permissions JSON COMMENT '允许访问的路由列表',
                        ip_whitelist VARCHAR(512) COMMENT 'IP白名单',
                        rate_limit INT DEFAULT 100 COMMENT '每分钟请求限制',
                        status TINYINT(1) DEFAULT 1 COMMENT '状态',
                        expires_at TIMESTAMP NULL COMMENT '过期时间',
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                        last_used_at TIMESTAMP NULL COMMENT '最后使用时间',
                        use_count BIGINT DEFAULT 0 COMMENT '累计使用次数',
                        INDEX idx_key_id (key_id),
                        INDEX idx_status (status)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='网关API密钥表'
                """;
            
            default:
                return null;
        }
    }
}
