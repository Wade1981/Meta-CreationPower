package com.elr.gateway.entity;

import java.time.LocalDateTime;

public class HttpdnsServiceInstance {

    private Long id;
    private Long domainId;
    private String serviceName;
    private String instanceId;
    private String ip;
    private Integer port;
    private Integer weight;
    private String status;
    private LocalDateTime lastHealthCheck;
    private Integer lastHealthCheckResponse;
    private String metadata;
    private LocalDateTime createdAt;
    private LocalDateTime updatedAt;

    public HttpdnsServiceInstance() {
    }

    public HttpdnsServiceInstance(Long id, Long domainId, String serviceName, String instanceId, String ip,
                                   Integer port, Integer weight, String status, LocalDateTime lastHealthCheck,
                                   Integer lastHealthCheckResponse, String metadata, LocalDateTime createdAt,
                                   LocalDateTime updatedAt) {
        this.id = id;
        this.domainId = domainId;
        this.serviceName = serviceName;
        this.instanceId = instanceId;
        this.ip = ip;
        this.port = port;
        this.weight = weight;
        this.status = status;
        this.lastHealthCheck = lastHealthCheck;
        this.lastHealthCheckResponse = lastHealthCheckResponse;
        this.metadata = metadata;
        this.createdAt = createdAt;
        this.updatedAt = updatedAt;
    }

    public Long getId() {
        return id;
    }

    public void setId(Long id) {
        this.id = id;
    }

    public Long getDomainId() {
        return domainId;
    }

    public void setDomainId(Long domainId) {
        this.domainId = domainId;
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

    public Integer getWeight() {
        return weight;
    }

    public void setWeight(Integer weight) {
        this.weight = weight;
    }

    public String getStatus() {
        return status;
    }

    public void setStatus(String status) {
        this.status = status;
    }

    public LocalDateTime getLastHealthCheck() {
        return lastHealthCheck;
    }

    public void setLastHealthCheck(LocalDateTime lastHealthCheck) {
        this.lastHealthCheck = lastHealthCheck;
    }

    public Integer getLastHealthCheckResponse() {
        return lastHealthCheckResponse;
    }

    public void setLastHealthCheckResponse(Integer lastHealthCheckResponse) {
        this.lastHealthCheckResponse = lastHealthCheckResponse;
    }

    public String getMetadata() {
        return metadata;
    }

    public void setMetadata(String metadata) {
        this.metadata = metadata;
    }

    public LocalDateTime getCreatedAt() {
        return createdAt;
    }

    public void setCreatedAt(LocalDateTime createdAt) {
        this.createdAt = createdAt;
    }

    public LocalDateTime getUpdatedAt() {
        return updatedAt;
    }

    public void setUpdatedAt(LocalDateTime updatedAt) {
        this.updatedAt = updatedAt;
    }
}