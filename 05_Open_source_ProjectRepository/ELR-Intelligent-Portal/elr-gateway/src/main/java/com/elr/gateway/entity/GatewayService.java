package com.elr.gateway.entity;

import java.time.LocalDateTime;

/**
 * 微服务实体
 */
public class GatewayService {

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
     * 服务描述
     */
    private String serviceDesc;

    /**
     * 服务地址
     */
    private String serviceUrl;

    /**
     * 服务端口
     */
    private Integer servicePort;

    /**
     * 协议
     */
    private String protocol;

    /**
     * 状态
     */
    private Integer status;

    /**
     * 内部网关
     */
    private String internalGateway;

    /**
     * 调用对象数量
     */
    private Integer clientCount;

    /**
     * 访问最大数量
     */
    private Integer maxAccessCount;

    /**
     * 并发性
     */
    private Integer concurrency;

    /**
     * 元数据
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
    public GatewayService() {
    }

    public GatewayService(Long id, String serviceId, String serviceName, String serviceDesc, String serviceUrl, Integer servicePort, String protocol, Integer status, String internalGateway, Integer clientCount, Integer maxAccessCount, Integer concurrency, String metadata, LocalDateTime createTime, LocalDateTime updateTime) {
        this.id = id;
        this.serviceId = serviceId;
        this.serviceName = serviceName;
        this.serviceDesc = serviceDesc;
        this.serviceUrl = serviceUrl;
        this.servicePort = servicePort;
        this.protocol = protocol;
        this.status = status;
        this.internalGateway = internalGateway;
        this.clientCount = clientCount;
        this.maxAccessCount = maxAccessCount;
        this.concurrency = concurrency;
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

    public String getServiceDesc() {
        return serviceDesc;
    }

    public void setServiceDesc(String serviceDesc) {
        this.serviceDesc = serviceDesc;
    }

    public String getServiceUrl() {
        return serviceUrl;
    }

    public void setServiceUrl(String serviceUrl) {
        this.serviceUrl = serviceUrl;
    }

    public Integer getServicePort() {
        return servicePort;
    }

    public void setServicePort(Integer servicePort) {
        this.servicePort = servicePort;
    }

    public String getProtocol() {
        return protocol;
    }

    public void setProtocol(String protocol) {
        this.protocol = protocol;
    }

    public Integer getStatus() {
        return status;
    }

    public void setStatus(Integer status) {
        this.status = status;
    }

    public String getInternalGateway() {
        return internalGateway;
    }

    public void setInternalGateway(String internalGateway) {
        this.internalGateway = internalGateway;
    }

    public Integer getClientCount() {
        return clientCount;
    }

    public void setClientCount(Integer clientCount) {
        this.clientCount = clientCount;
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