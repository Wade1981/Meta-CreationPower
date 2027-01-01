package com.elr.gateway.service;

import com.elr.gateway.entity.GatewayHealthHistory;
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
 * 健康检查历史服务
 */
public class HealthCheckHistoryService {

    private static final Logger log = LoggerFactory.getLogger(HealthCheckHistoryService.class);
    private static final DateTimeFormatter SQLITE_DATETIME_FORMAT = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss");

    /**
     * 记录健康检查
     */
    public boolean recordHealthCheck(String checkType, String checkItem, String checkResult, String checkDetails, Integer checkDuration, String errorMessage) {
        try {
            String sql = "INSERT INTO gateway_health_history (check_type, check_item, check_result, check_details, check_duration, error_message) VALUES (?, ?, ?, ?, ?, ?)";
            int rows = DatabaseManager.executeUpdate(sql, checkType, checkItem, checkResult, checkDetails, checkDuration, errorMessage);
            return rows > 0;
        } catch (SQLException e) {
            log.error("记录健康检查失败: {}", e.getMessage());
            return false;
        }
    }

    /**
     * 获取最近的健康检查历史
     */
    public List<GatewayHealthHistory> getRecentHealthChecks(int limit) {
        List<GatewayHealthHistory> histories = new ArrayList<>();
        try {
            String sql = "SELECT * FROM gateway_health_history ORDER BY check_time DESC LIMIT ?";
            ResultSet rs = DatabaseManager.executeQuery(sql, limit);
            while (rs.next()) {
                GatewayHealthHistory history = extractHealthHistory(rs);
                histories.add(history);
            }
        } catch (SQLException e) {
            log.error("查询健康检查历史失败: {}", e.getMessage());
        }
        return histories;
    }

    /**
     * 根据类型获取健康检查历史
     */
    public List<GatewayHealthHistory> getHealthChecksByType(String checkType, int limit) {
        List<GatewayHealthHistory> histories = new ArrayList<>();
        try {
            String sql = "SELECT * FROM gateway_health_history WHERE check_type = ? ORDER BY check_time DESC LIMIT ?";
            ResultSet rs = DatabaseManager.executeQuery(sql, checkType, limit);
            while (rs.next()) {
                GatewayHealthHistory history = extractHealthHistory(rs);
                histories.add(history);
            }
        } catch (SQLException e) {
            log.error("查询健康检查历史失败: {}", e.getMessage());
        }
        return histories;
    }

    /**
     * 清理旧的健康检查记录
     */
    public boolean cleanupOldRecords(int keepDays) {
        try {
            String sql = "DELETE FROM gateway_health_history WHERE check_time < date('now', '-' || ? || ' days')";
            int rows = DatabaseManager.executeUpdate(sql, keepDays);
            log.info("清理了 {} 条旧健康检查记录", rows);
            return rows >= 0;
        } catch (SQLException e) {
            log.error("清理健康检查记录失败: {}", e.getMessage());
            return false;
        }
    }

    /**
     * 从ResultSet提取健康检查记录
     */
    private GatewayHealthHistory extractHealthHistory(ResultSet rs) throws SQLException {
        GatewayHealthHistory history = new GatewayHealthHistory();
        history.setId(rs.getLong("id"));
        history.setCheckType(rs.getString("check_type"));
        history.setCheckItem(rs.getString("check_item"));
        history.setCheckResult(rs.getString("check_result"));
        history.setCheckDetails(rs.getString("check_details"));
        history.setCheckDuration(rs.getInt("check_duration"));
        history.setErrorMessage(rs.getString("error_message"));
        
        String checkTimeStr = rs.getString("check_time");
        if (checkTimeStr != null && !checkTimeStr.isEmpty()) {
            try {
                history.setCheckTime(LocalDateTime.parse(checkTimeStr, SQLITE_DATETIME_FORMAT));
            } catch (Exception e) {
                log.debug("解析 check_time 失败: {}", checkTimeStr);
            }
        }
        
        return history;
    }
}