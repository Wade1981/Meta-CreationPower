package com.elr.gateway.service;

import com.elr.gateway.entity.GatewaySyncRecord;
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
 * 同步记录服务
 */
public class SyncRecordService {

    private static final Logger log = LoggerFactory.getLogger(SyncRecordService.class);
    private static final DateTimeFormatter SQLITE_DATETIME_FORMAT = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss");

    /**
     * 获取所有同步记录
     */
    public List<GatewaySyncRecord> getAllSyncRecords() {
        List<GatewaySyncRecord> records = new ArrayList<>();
        try {
            String sql = "SELECT * FROM gateway_sync_record ORDER BY create_time DESC";
            ResultSet rs = DatabaseManager.executeQuery(sql);
            while (rs.next()) {
                GatewaySyncRecord record = extractSyncRecord(rs);
                records.add(record);
            }
        } catch (SQLException e) {
            log.error("查询同步记录失败: {}", e.getMessage());
        }
        return records;
    }

    /**
     * 根据数据类型获取同步记录
     */
    public GatewaySyncRecord getSyncRecordByDataType(String dataType) {
        try {
            String sql = "SELECT * FROM gateway_sync_record WHERE data_type = ?";
            ResultSet rs = DatabaseManager.executeQuery(sql, dataType);
            if (rs.next()) {
                return extractSyncRecord(rs);
            }
        } catch (SQLException e) {
            log.error("查询同步记录失败: {}", e.getMessage());
        }
        return null;
    }

    /**
     * 更新同步记录状态
     */
    public boolean updateSyncRecordStatus(Long id, String syncStatus, String errorMessage, Integer syncCount) {
        try {
            String sql = "UPDATE gateway_sync_record SET sync_status = ?, last_sync_time = CURRENT_TIMESTAMP, error_message = ?, sync_count = ?, update_time = CURRENT_TIMESTAMP WHERE id = ?";
            int rows = DatabaseManager.executeUpdate(sql, syncStatus, errorMessage, syncCount, id);
            return rows > 0;
        } catch (SQLException e) {
            log.error("更新同步记录失败: {}", e.getMessage());
            return false;
        }
    }

    /**
     * 增加同步计数
     */
    public boolean incrementSyncCount(String dataType) {
        try {
            String sql = "UPDATE gateway_sync_record SET sync_count = sync_count + 1, last_sync_time = CURRENT_TIMESTAMP, update_time = CURRENT_TIMESTAMP WHERE data_type = ?";
            int rows = DatabaseManager.executeUpdate(sql, dataType);
            return rows > 0;
        } catch (SQLException e) {
            log.error("更新同步计数失败: {}", e.getMessage());
            return false;
        }
    }

    /**
     * 获取同步计数
     */
    public Integer getSyncCount(String dataType) {
        try {
            String sql = "SELECT sync_count FROM gateway_sync_record WHERE data_type = ?";
            ResultSet rs = DatabaseManager.executeQuery(sql, dataType);
            if (rs.next()) {
                return rs.getInt("sync_count");
            }
        } catch (SQLException e) {
            log.error("查询同步计数失败: {}", e.getMessage());
        }
        return 0;
    }

    /**
     * 从ResultSet提取同步记录
     */
    private GatewaySyncRecord extractSyncRecord(ResultSet rs) throws SQLException {
        GatewaySyncRecord record = new GatewaySyncRecord();
        record.setId(rs.getLong("id"));
        record.setSyncType(rs.getString("sync_type"));
        record.setDataType(rs.getString("data_type"));
        record.setSyncDirection(rs.getString("sync_direction"));
        record.setSyncStatus(rs.getString("sync_status"));
        record.setSyncCount(rs.getInt("sync_count"));
        
        String lastSyncTimeStr = rs.getString("last_sync_time");
        if (lastSyncTimeStr != null && !lastSyncTimeStr.isEmpty()) {
            try {
                record.setLastSyncTime(LocalDateTime.parse(lastSyncTimeStr, SQLITE_DATETIME_FORMAT));
            } catch (Exception e) {
                log.debug("解析 last_sync_time 失败: {}", lastSyncTimeStr);
            }
        }
        
        String nextSyncTimeStr = rs.getString("next_sync_time");
        if (nextSyncTimeStr != null && !nextSyncTimeStr.isEmpty()) {
            try {
                record.setNextSyncTime(LocalDateTime.parse(nextSyncTimeStr, SQLITE_DATETIME_FORMAT));
            } catch (Exception e) {
                log.debug("解析 next_sync_time 失败: {}", nextSyncTimeStr);
            }
        }
        
        record.setSyncConfig(rs.getString("sync_config"));
        record.setErrorMessage(rs.getString("error_message"));
        record.setCreatedBy(rs.getString("created_by"));
        
        String createTimeStr = rs.getString("create_time");
        if (createTimeStr != null && !createTimeStr.isEmpty()) {
            try {
                record.setCreateTime(LocalDateTime.parse(createTimeStr, SQLITE_DATETIME_FORMAT));
            } catch (Exception e) {
                log.debug("解析 create_time 失败: {}", createTimeStr);
            }
        }
        
        String updateTimeStr = rs.getString("update_time");
        if (updateTimeStr != null && !updateTimeStr.isEmpty()) {
            try {
                record.setUpdateTime(LocalDateTime.parse(updateTimeStr, SQLITE_DATETIME_FORMAT));
            } catch (Exception e) {
                log.debug("解析 update_time 失败: {}", updateTimeStr);
            }
        }
        
        return record;
    }
}