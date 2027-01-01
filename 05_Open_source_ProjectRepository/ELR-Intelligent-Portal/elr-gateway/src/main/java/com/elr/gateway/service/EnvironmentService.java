package com.elr.gateway.service;

import com.elr.gateway.entity.GatewayEnvironment;
import com.elr.gateway.persistence.DatabaseManager;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;

/**
 * 网关环境维护服务
 */
public class EnvironmentService {

    private static final Logger log = LoggerFactory.getLogger(EnvironmentService.class);
    private static final DateTimeFormatter SQLITE_DATETIME_FORMAT = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss");

    /**
     * 获取所有环境配置
     */
    public List<GatewayEnvironment> getAllEnvironments() {
        List<GatewayEnvironment> environments = new ArrayList<>();
        try {
            String sql = "SELECT * FROM gateway_environment ORDER BY env_type, env_key";
            ResultSet rs = DatabaseManager.executeQuery(sql);
            while (rs.next()) {
                GatewayEnvironment env = extractEnvironment(rs);
                environments.add(env);
            }
        } catch (SQLException e) {
            log.error("查询环境配置失败: {}", e.getMessage());
        }
        return environments;
    }

    /**
     * 根据类型获取环境配置
     */
    public List<GatewayEnvironment> getEnvironmentsByType(String envType) {
        List<GatewayEnvironment> environments = new ArrayList<>();
        try {
            String sql = "SELECT * FROM gateway_environment WHERE env_type = ? ORDER BY env_key";
            ResultSet rs = DatabaseManager.executeQuery(sql, envType);
            while (rs.next()) {
                GatewayEnvironment env = extractEnvironment(rs);
                environments.add(env);
            }
        } catch (SQLException e) {
            log.error("查询环境配置失败: {}", e.getMessage());
        }
        return environments;
    }

    /**
     * 根据键获取环境配置
     */
    public GatewayEnvironment getEnvironmentByKey(String envKey) {
        try {
            String sql = "SELECT * FROM gateway_environment WHERE env_key = ?";
            ResultSet rs = DatabaseManager.executeQuery(sql, envKey);
            if (rs.next()) {
                return extractEnvironment(rs);
            }
        } catch (SQLException e) {
            log.error("查询环境配置失败: {}", e.getMessage());
        }
        return null;
    }

    /**
     * 更新环境配置
     */
    public boolean updateEnvironment(GatewayEnvironment environment) {
        try {
            String sql = "UPDATE gateway_environment SET env_value = ?, status = ?, available = ?, health_score = ?, last_check_time = ?, last_error = ?, metadata = ?, update_time = CURRENT_TIMESTAMP WHERE env_key = ?";
            int rows = DatabaseManager.executeUpdate(sql, 
                    environment.getEnvValue(),
                    environment.getStatus(),
                    environment.getAvailable(),
                    environment.getHealthScore(),
                    environment.getLastCheckTime(),
                    environment.getLastError(),
                    environment.getMetadata(),
                    environment.getEnvKey());
            return rows > 0;
        } catch (SQLException e) {
            log.error("更新环境配置失败: {}", e.getMessage());
            return false;
        }
    }

    /**
     * 更新环境健康状态
     */
    public boolean updateEnvironmentHealth(String envKey, Integer status, Integer available, Integer healthScore, String errorMessage) {
        try {
            String sql = "UPDATE gateway_environment SET status = ?, available = ?, health_score = ?, last_check_time = CURRENT_TIMESTAMP, last_error = ?, update_time = CURRENT_TIMESTAMP WHERE env_key = ?";
            int rows = DatabaseManager.executeUpdate(sql, status, available, healthScore, errorMessage, envKey);
            return rows > 0;
        } catch (SQLException e) {
            log.error("更新环境健康状态失败: {}", e.getMessage());
            return false;
        }
    }

    /**
     * 从ResultSet提取环境实体
     */
    private GatewayEnvironment extractEnvironment(ResultSet rs) throws SQLException {
        GatewayEnvironment env = new GatewayEnvironment();
        env.setId(rs.getLong("id"));
        env.setEnvKey(rs.getString("env_key"));
        env.setEnvValue(rs.getString("env_value"));
        env.setEnvType(rs.getString("env_type"));
        env.setStatus(rs.getInt("status"));
        env.setAvailable(rs.getInt("available"));
        env.setHealthScore(rs.getInt("health_score"));

        String lastCheckTimeStr = rs.getString("last_check_time");
        if (lastCheckTimeStr != null && !lastCheckTimeStr.isEmpty()) {
            try {
                env.setLastCheckTime(LocalDateTime.parse(lastCheckTimeStr, SQLITE_DATETIME_FORMAT));
            } catch (Exception e) {
                log.debug("解析 last_check_time 失败: {}", lastCheckTimeStr);
            }
        }
        env.setLastError(rs.getString("last_error"));
        env.setMetadata(rs.getString("metadata"));
        
        String createTimeStr = rs.getString("create_time");
        if (createTimeStr != null && !createTimeStr.isEmpty()) {
            try {
                env.setCreateTime(LocalDateTime.parse(createTimeStr, SQLITE_DATETIME_FORMAT));
            } catch (Exception e) {
                log.debug("解析 create_time 失败: {}", createTimeStr);
            }
        }
        
        String updateTimeStr = rs.getString("update_time");
        if (updateTimeStr != null && !updateTimeStr.isEmpty()) {
            try {
                env.setUpdateTime(LocalDateTime.parse(updateTimeStr, SQLITE_DATETIME_FORMAT));
            } catch (Exception e) {
                log.debug("解析 update_time 失败: {}", updateTimeStr);
            }
        }
        return env;
    }
}