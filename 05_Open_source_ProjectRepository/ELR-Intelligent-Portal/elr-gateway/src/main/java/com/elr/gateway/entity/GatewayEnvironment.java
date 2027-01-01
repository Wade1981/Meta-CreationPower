package com.elr.gateway.entity;

import java.time.LocalDateTime;

/**
 * 网关环境配置实体
 */
public class GatewayEnvironment {

    /**
     * 主键
     */
    private Long id;

    /**
     * 环境配置键
     */
    private String envKey;

    /**
     * 环境配置值
     */
    private String envValue;

    /**
     * 类型：remote_db, local_db, service_instance, route
     */
    private String envType;

    /**
     * 状态：0-关闭, 1-开启
     */
    private Integer status;

    /**
     * 可用性：0-不可用, 1-可用
     */
    private Integer available;

    /**
     * 健康分数：0-100
     */
    private Integer healthScore;

    /**
     * 最后检查时间
     */
    private LocalDateTime lastCheckTime;

    /**
     * 最后错误信息
     */
    private String lastError;

    /**
     * 扩展配置JSON
     */
    private String metadata;

    /**
     * 创建时间
     */
    private LocalDateTime createTime;

    /**
     * 更新时间
     */
    private LocalDateTime updateTime;

    // 构造方法
    public GatewayEnvironment() {
    }

    public GatewayEnvironment(Long id, String envKey, String envValue, String envType, Integer status, Integer available, Integer healthScore, LocalDateTime lastCheckTime, String lastError, String metadata, LocalDateTime createTime, LocalDateTime updateTime) {
        this.id = id;
        this.envKey = envKey;
        this.envValue = envValue;
        this.envType = envType;
        this.status = status;
        this.available = available;
        this.healthScore = healthScore;
        this.lastCheckTime = lastCheckTime;
        this.lastError = lastError;
        this.metadata = metadata;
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

    public String getEnvKey() {
        return envKey;
    }

    public void setEnvKey(String envKey) {
        this.envKey = envKey;
    }

    public String getEnvValue() {
        return envValue;
    }

    public void setEnvValue(String envValue) {
        this.envValue = envValue;
    }

    public String getEnvType() {
        return envType;
    }

    public void setEnvType(String envType) {
        this.envType = envType;
    }

    public Integer getStatus() {
        return status;
    }

    public void setStatus(Integer status) {
        this.status = status;
    }

    public Integer getAvailable() {
        return available;
    }

    public void setAvailable(Integer available) {
        this.available = available;
    }

    public Integer getHealthScore() {
        return healthScore;
    }

    public void setHealthScore(Integer healthScore) {
        this.healthScore = healthScore;
    }

    public LocalDateTime getLastCheckTime() {
        return lastCheckTime;
    }

    public void setLastCheckTime(LocalDateTime lastCheckTime) {
        this.lastCheckTime = lastCheckTime;
    }

    public String getLastError() {
        return lastError;
    }

    public void setLastError(String lastError) {
        this.lastError = lastError;
    }

    public String getMetadata() {
        return metadata;
    }

    public void setMetadata(String metadata) {
        this.metadata = metadata;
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