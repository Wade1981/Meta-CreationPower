package com.elr.gateway.entity;

import java.time.LocalDateTime;

/**
 * 服务实例动态记录实体
 */
public class GatewayServiceInstance {

    /**
     * 主键
     */
    private Long id;

    /**
     * 服务ID
     */
    private String serviceId;

    /**
     * 服务名称
     */
    private String serviceName;

    /**
     * 实例ID
     */
    private String instanceId;

    /**
     * IP地址
     */
    private String ip;

    /**
     * 端口
     */
    private Integer port;

    /**
     * 健康检查URL
     */
    private String healthCheckUrl;

    /**
     * 访问最大数量
     */
    private Integer maxAccessCount;

    /**
     * 并发性
     */
    private Integer concurrency;

    /**
     * 状态
     */
    private String status;

    /**
     * 操作类型
     */
    private String operationType;

    /**
     * 操作时间
     */
    private LocalDateTime operationTime;

    /**
     * 操作人
     */
    private String operationBy;

    /**
     * 元数据
     */
    private String metadata;

    // 构造方法
    public GatewayServiceInstance() {
    }

    public GatewayServiceInstance(Long id, String serviceId, String serviceName, String instanceId, String ip, Integer port, String healthCheckUrl, Integer maxAccessCount, Integer concurrency, String status, String operationType, LocalDateTime operationTime, String operationBy, String metadata) {
        this.id = id;
        this.serviceId = serviceId;
        this.serviceName = serviceName;
        this.instanceId = instanceId;
        this.ip = ip;
        this.port = port;
        this.healthCheckUrl = healthCheckUrl;
        this.maxAccessCount = maxAccessCount;
        this.concurrency = concurrency;
        this.status = status;
        this.operationType = operationType;
        this.operationTime = operationTime;
        this.operationBy = operationBy;
        this.metadata = metadata;
    }

    // Getter 和 Setter 方法
    public Long getId() {
        return id;
    }

    public void setId(Long id) {
        this.id = id;
    }

    public String getServiceId() {
        return serviceId;
    }

    public void setServiceId(String serviceId) {
        this.serviceId = serviceId;
    }

    public String getServiceName() {
        return serviceName;
    }

    public void setServiceName(String serviceName) {
        this.serviceName = serviceName;
    }

    public String getInstanceId() {
        return instanceId;
    }

    public void setInstanceId(String instanceId) {
        this.instanceId = instanceId;
    }

    public String getIp() {
        return ip;
    }

    public void setIp(String ip) {
        this.ip = ip;
    }

    public Integer getPort() {
        return port;
    }

    public void setPort(Integer port) {
        this.port = port;
    }

    public String getHealthCheckUrl() {
        return healthCheckUrl;
    }

    public void setHealthCheckUrl(String healthCheckUrl) {
        this.healthCheckUrl = healthCheckUrl;
    }

    public Integer getMaxAccessCount() {
        return maxAccessCount;
    }

    public void setMaxAccessCount(Integer maxAccessCount) {
        this.maxAccessCount = maxAccessCount;
    }

    public Integer getConcurrency() {
        return concurrency;
    }

    public void setConcurrency(Integer concurrency) {
        this.concurrency = concurrency;
    }

    public String getStatus() {
        return status;
    }

    public void setStatus(String status) {
        this.status = status;
    }

    public String getOperationType() {
        return operationType;
    }

    public void setOperationType(String operationType) {
        this.operationType = operationType;
    }

    public LocalDateTime getOperationTime() {
        return operationTime;
    }

    public void setOperationTime(LocalDateTime operationTime) {
        this.operationTime = operationTime;
    }

    public String getOperationBy() {
        return operationBy;
    }

    public void setOperationBy(String operationBy) {
        this.operationBy = operationBy;
    }

    public String getMetadata() {
        return metadata;
    }

    public void setMetadata(String metadata) {
        this.metadata = metadata;
    }
}