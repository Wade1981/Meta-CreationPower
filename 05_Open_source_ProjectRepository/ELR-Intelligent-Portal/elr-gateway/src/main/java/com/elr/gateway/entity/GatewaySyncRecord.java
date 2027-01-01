package com.elr.gateway.entity;

import java.time.LocalDateTime;

/**
 * 同步记录实体
 */
public class GatewaySyncRecord {

    /**
     * 主键
     */
    private Long id;

    /**
     * 同步类型：full, incremental
     */
    private String syncType;

    /**
     * 数据类型：service, admin, route, service_instance
     */
    private String dataType;

    /**
     * 同步方向：local_to_remote, remote_to_local
     */
    private String syncDirection;

    /**
     * 同步状态：pending, processing, completed, failed
     */
    private String syncStatus;

    /**
     * 同步记录数
     */
    private Integer syncCount;

    /**
     * 最后同步时间
     */
    private LocalDateTime lastSyncTime;

    /**
     * 下次同步时间
     */
    private LocalDateTime nextSyncTime;

    /**
     * 同步配置JSON
     */
    private String syncConfig;

    /**
     * 错误信息
     */
    private String errorMessage;

    /**
     * 创建人
     */
    private String createdBy;

    /**
     * 创建时间
     */
    private LocalDateTime createTime;

    /**
     * 更新时间
     */
    private LocalDateTime updateTime;

    // 构造方法
    public GatewaySyncRecord() {
    }

    public GatewaySyncRecord(Long id, String syncType, String dataType, String syncDirection, String syncStatus, Integer syncCount, LocalDateTime lastSyncTime, LocalDateTime nextSyncTime, String syncConfig, String errorMessage, String createdBy, LocalDateTime createTime, LocalDateTime updateTime) {
        this.id = id;
        this.syncType = syncType;
        this.dataType = dataType;
        this.syncDirection = syncDirection;
        this.syncStatus = syncStatus;
        this.syncCount = syncCount;
        this.lastSyncTime = lastSyncTime;
        this.nextSyncTime = nextSyncTime;
        this.syncConfig = syncConfig;
        this.errorMessage = errorMessage;
        this.createdBy = createdBy;
        this.createTime = createTime;
        this.updateTime = updateTime;
    }

    // Getter 和 Setter 方法
    public Long getId() {
        return id;
    }

    public void setId(Long id) {
        this.id = id;
    }

    public String getSyncType() {
        return syncType;
    }

    public void setSyncType(String syncType) {
        this.syncType = syncType;
    }

    public String getDataType() {
        return dataType;
    }

    public void setDataType(String dataType) {
        this.dataType = dataType;
    }

    public String getSyncDirection() {
        return syncDirection;
    }

    public void setSyncDirection(String syncDirection) {
        this.syncDirection = syncDirection;
    }

    public String getSyncStatus() {
        return syncStatus;
    }

    public void setSyncStatus(String syncStatus) {
        this.syncStatus = syncStatus;
    }

    public Integer getSyncCount() {
        return syncCount;
    }

    public void setSyncCount(Integer syncCount) {
        this.syncCount = syncCount;
    }

    public LocalDateTime getLastSyncTime() {
        return lastSyncTime;
    }

    public void setLastSyncTime(LocalDateTime lastSyncTime) {
        this.lastSyncTime = lastSyncTime;
    }

    public LocalDateTime getNextSyncTime() {
        return nextSyncTime;
    }

    public void setNextSyncTime(LocalDateTime nextSyncTime) {
        this.nextSyncTime = nextSyncTime;
    }

    public String getSyncConfig() {
        return syncConfig;
    }

    public void setSyncConfig(String syncConfig) {
        this.syncConfig = syncConfig;
    }

    public String getErrorMessage() {
        return errorMessage;
    }

    public void setErrorMessage(String errorMessage) {
        this.errorMessage = errorMessage;
    }

    public String getCreatedBy() {
        return createdBy;
    }

    public void setCreatedBy(String createdBy) {
        this.createdBy = createdBy;
    }

    public LocalDateTime getCreateTime() {
        return createTime;
    }

    public void setCreateTime(LocalDateTime createTime) {
        this.createTime = createTime;
    }

    public LocalDateTime getUpdateTime() {
        return updateTime;
    }

    public void setUpdateTime(LocalDateTime updateTime) {
        this.updateTime = updateTime;
    }
}