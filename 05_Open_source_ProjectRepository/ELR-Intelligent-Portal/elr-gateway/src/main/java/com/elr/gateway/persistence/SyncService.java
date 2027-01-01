package com.elr.gateway.persistence;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.util.ArrayList;
import java.util.List;

@Service
public class SyncService {

    private static final Logger log = LoggerFactory.getLogger(SyncService.class);

    public enum SyncType {
        ADD, UPDATE, DELETE
    }

    public enum DataType {
        ADMIN, ROUTE, SERVICE
    }

    public enum SyncStatus {
        PENDING, SYNCED
    }

    /**
     * 添加同步记录
     */
    public static long addSyncRecord(SyncType syncType, DataType dataType, String dataId, 
                                   String syncData, String secretKey) {
        try {
            String sql = "INSERT INTO sync_record (sync_type, data_type, data_id, sync_data, secret_key) VALUES (?, ?, ?, ?, ?)";
            int affectedRows = DatabaseManager.executeUpdate(sql, 
                syncType.name(), dataType.name(), dataId, syncData, secretKey);
            
            if (affectedRows > 0) {
                // 获取生成的ID
                ResultSet rs = DatabaseManager.executeQuery("SELECT last_insert_rowid()");
                if (rs.next()) {
                    return rs.getLong(1);
                }
            }
        } catch (SQLException e) {
            log.error("添加同步记录失败: {}", e.getMessage());
        }
        return -1;
    }

    /**
     * 更新同步状态
     */
    public static boolean updateSyncStatus(long id, SyncStatus status) {
        try {
            String sql = "UPDATE sync_record SET sync_status = ?, sync_time = ? WHERE id = ?";
            int affectedRows = DatabaseManager.executeUpdate(sql, 
                status.name(), new Timestamp(System.currentTimeMillis()), id);
            return affectedRows > 0;
        } catch (SQLException e) {
            log.error("更新同步状态失败: {}", e.getMessage());
            return false;
        }
    }

    /**
     * 获取待同步的记录
     */
    public static List<SyncRecord> getPendingSyncRecords() {
        List<SyncRecord> records = new ArrayList<>();
        try {
            String sql = "SELECT * FROM sync_record WHERE sync_status = ? ORDER BY create_time ASC";
            ResultSet rs = DatabaseManager.executeQuery(sql, SyncStatus.PENDING.name());
            while (rs.next()) {
                SyncRecord record = new SyncRecord();
                record.setId(rs.getLong("id"));
                record.setSyncType(SyncType.valueOf(rs.getString("sync_type")));
                record.setDataType(DataType.valueOf(rs.getString("data_type")));
                record.setDataId(rs.getString("data_id"));
                record.setSyncData(rs.getString("sync_data"));
                record.setSyncStatus(SyncStatus.valueOf(rs.getString("sync_status")));
                record.setSecretKey(rs.getString("secret_key"));
                record.setCreateTime(rs.getTimestamp("create_time"));
                record.setSyncTime(rs.getTimestamp("sync_time"));
                records.add(record);
            }
            rs.close();
        } catch (SQLException e) {
            log.error("获取待同步记录失败: {}", e.getMessage());
        }
        return records;
    }

    /**
     * 根据数据类型获取同步记录
     */
    public static List<SyncRecord> getSyncRecordsByDataType(DataType dataType) {
        List<SyncRecord> records = new ArrayList<>();
        try {
            String sql = "SELECT * FROM sync_record WHERE data_type = ? ORDER BY create_time DESC";
            ResultSet rs = DatabaseManager.executeQuery(sql, dataType.name());
            while (rs.next()) {
                SyncRecord record = new SyncRecord();
                record.setId(rs.getLong("id"));
                record.setSyncType(SyncType.valueOf(rs.getString("sync_type")));
                record.setDataType(DataType.valueOf(rs.getString("data_type")));
                record.setDataId(rs.getString("data_id"));
                record.setSyncData(rs.getString("sync_data"));
                record.setSyncStatus(SyncStatus.valueOf(rs.getString("sync_status")));
                record.setSecretKey(rs.getString("secret_key"));
                record.setCreateTime(rs.getTimestamp("create_time"));
                record.setSyncTime(rs.getTimestamp("sync_time"));
                records.add(record);
            }
            rs.close();
        } catch (SQLException e) {
            log.error("获取同步记录失败: {}", e.getMessage());
        }
        return records;
    }

    /**
     * 删除同步记录
     */
    public static boolean deleteSyncRecord(long id) {
        try {
            String sql = "DELETE FROM sync_record WHERE id = ?";
            int affectedRows = DatabaseManager.executeUpdate(sql, id);
            return affectedRows > 0;
        } catch (SQLException e) {
            log.error("删除同步记录失败: {}", e.getMessage());
            return false;
        }
    }

    /**
     * 获取待同步记录数量
     */
    public int getPendingSyncCount() {
        try {
            String sql = "SELECT COUNT(*) FROM sync_record WHERE sync_status = ?";
            ResultSet rs = DatabaseManager.executeQuery(sql, SyncStatus.PENDING.name());
            if (rs.next()) {
                return rs.getInt(1);
            }
            rs.close();
        } catch (SQLException e) {
            log.error("获取待同步记录数量失败: {}", e.getMessage());
        }
        return 0;
    }

    /**
     * 同步到远程数据库
     */
    public boolean syncToRemote() {
        List<SyncRecord> pendingRecords = getPendingSyncRecords();
        if (pendingRecords.isEmpty()) {
            return true;
        }

        log.info("开始同步 {} 条记录到远程数据库", pendingRecords.size());
        
        for (SyncRecord record : pendingRecords) {
            try {
                // TODO: 实现实际的远程同步逻辑
                // 目前只是标记为已同步
                updateSyncStatus(record.getId(), SyncStatus.SYNCED);
            } catch (Exception e) {
                log.error("同步记录 {} 失败: {}", record.getId(), e.getMessage());
                return false;
            }
        }
        
        log.info("同步完成");
        return true;
    }

    /**
     * 清理已同步的记录
     */
    public int cleanupSyncedRecords() {
        try {
            String sql = "DELETE FROM sync_record WHERE sync_status = ? AND sync_time < datetime('now', '-7 days')";
            return DatabaseManager.executeUpdate(sql, SyncStatus.SYNCED.name());
        } catch (SQLException e) {
            log.error("清理同步记录失败: {}", e.getMessage());
            return 0;
        }
    }

    /**
     * 同步记录实体类
     */
    public static class SyncRecord {
        private long id;
        private SyncType syncType;
        private DataType dataType;
        private String dataId;
        private String syncData;
        private SyncStatus syncStatus;
        private String secretKey;
        private Timestamp createTime;
        private Timestamp syncTime;

        // Getters and Setters
        public long getId() { return id; }
        public void setId(long id) { this.id = id; }
        public SyncType getSyncType() { return syncType; }
        public void setSyncType(SyncType syncType) { this.syncType = syncType; }
        public DataType getDataType() { return dataType; }
        public void setDataType(DataType dataType) { this.dataType = dataType; }
        public String getDataId() { return dataId; }
        public void setDataId(String dataId) { this.dataId = dataId; }
        public String getSyncData() { return syncData; }
        public void setSyncData(String syncData) { this.syncData = syncData; }
        public SyncStatus getSyncStatus() { return syncStatus; }
        public void setSyncStatus(SyncStatus syncStatus) { this.syncStatus = syncStatus; }
        public String getSecretKey() { return secretKey; }
        public void setSecretKey(String secretKey) { this.secretKey = secretKey; }
        public Timestamp getCreateTime() { return createTime; }
        public void setCreateTime(Timestamp createTime) { this.createTime = createTime; }
        public Timestamp getSyncTime() { return syncTime; }
        public void setSyncTime(Timestamp syncTime) { this.syncTime = syncTime; }
    }
}