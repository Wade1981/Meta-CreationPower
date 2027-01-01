package com.elr.gateway.entity;

import java.time.LocalDateTime;

/**
 * 网关路由配置实体
 */
public class GatewayRouteEntity {

    /**
     * 路由ID
     */
    private Long id;

    /**
     * 路由唯一标识
     */
    private String routeId;

    /**
     * 路由名称
     */
    private String routeName;

    /**
     * 目标服务名称
     */
    private String serviceName;

    /**
     * 目标服务ID
     */
    private String serviceId;

    /**
     * 目标服务主机地址（加密存储）
     */
    private String serviceHost;

    /**
     * 目标服务端口
     */
    private Integer servicePort;

    /**
     * 目标服务路径前缀
     */
    private String servicePath;

    /**
     * 完整服务URL（优先使用）
     */
    private String serviceUrl;

    /**
     * 协议类型 http/https
     */
    private String protocol;

    /**
     * 负载均衡策略
     */
    private String loadBalancer;

    /**
     * 路径匹配模式
     */
    private String pathPattern;

    /**
     * HTTP方法匹配
     */
    private String methodPattern;

    /**
     * 请求头匹配条件
     */
    private String headersPattern;

    /**
     * 过滤器配置（JSON格式）
     */
    private String filters;

    /**
     * 谓词配置列表
     */
    private String predicates;

    /**
     * 是否需要认证
     */
    private Boolean requireAuth;

    /**
     * 认证模式：SIMPLE_TOKEN-简单令牌, SIGNATURE-请求签名, END_TO_END_ENCRYPTION-端到端加密
     */
    private String authMode;

    /**
     * 限流阈值
     */
    private Integer rateLimit;

    /**
     * 是否在白名单
     */
    private Boolean whitelist;

    /**
     * 状态：0禁用 1启用
     */
    private Boolean status;

    /**
     * 优先级
     */
    private Integer priority;

    /**
     * 路由描述
     */
    private String description;

    /**
     * 额外元数据
     */
    private String metadata;

    /**
     * 版本号
     */
    private Integer version;

    /**
     * 创建时间
     */
    private LocalDateTime createdAt;

    /**
     * 更新时间
     */
    private LocalDateTime updatedAt;

    /**
     * 创建人
     */
    private String createdBy;

    /**
     * 更新人
     */
    private String updatedBy;

    /**
     * 逻辑删除
     */
    private Boolean deleted;

    // 构造方法
    public GatewayRouteEntity() {
    }

    public GatewayRouteEntity(Long id, String routeId, String routeName, String serviceName, String serviceId, String serviceHost, Integer servicePort, String servicePath, String serviceUrl, String protocol, String loadBalancer, String pathPattern, String methodPattern, String headersPattern, String filters, String predicates, Boolean requireAuth, String authMode, Integer rateLimit, Boolean whitelist, Boolean status, Integer priority, String description, String metadata, Integer version, LocalDateTime createdAt, LocalDateTime updatedAt, String createdBy, String updatedBy, Boolean deleted) {
        this.id = id;
        this.routeId = routeId;
        this.routeName = routeName;
        this.serviceName = serviceName;
        this.serviceId = serviceId;
        this.serviceHost = serviceHost;
        this.servicePort = servicePort;
        this.servicePath = servicePath;
        this.serviceUrl = serviceUrl;
        this.protocol = protocol;
        this.loadBalancer = loadBalancer;
        this.pathPattern = pathPattern;
        this.methodPattern = methodPattern;
        this.headersPattern = headersPattern;
        this.filters = filters;
        this.predicates = predicates;
        this.requireAuth = requireAuth;
        this.authMode = authMode;
        this.rateLimit = rateLimit;
        this.whitelist = whitelist;
        this.status = status;
        this.priority = priority;
        this.description = description;
        this.metadata = metadata;
        this.version = version;
        this.createdAt = createdAt;
        this.updatedAt = updatedAt;
        this.createdBy = createdBy;
        this.updatedBy = updatedBy;
        this.deleted = deleted;
    }

    // Getter 和 Setter 方法
    public Long getId() {
        return id;
    }

    public void setId(Long id) {
        this.id = id;
    }

    public String getRouteId() {
        return routeId;
    }

    public void setRouteId(String routeId) {
        this.routeId = routeId;
    }

    public String getRouteName() {
        return routeName;
    }

    public void setRouteName(String routeName) {
        this.routeName = routeName;
    }

    public String getServiceName() {
        return serviceName;
    }

    public void setServiceName(String serviceName) {
        this.serviceName = serviceName;
    }

    public String getServiceId() {
        return serviceId;
    }

    public void setServiceId(String serviceId) {
        this.serviceId = serviceId;
    }

    public String getServiceHost() {
        return serviceHost;
    }

    public void setServiceHost(String serviceHost) {
        this.serviceHost = serviceHost;
    }

    public Integer getServicePort() {
        return servicePort;
    }

    public void setServicePort(Integer servicePort) {
        this.servicePort = servicePort;
    }

    public String getServicePath() {
        return servicePath;
    }

    public void setServicePath(String servicePath) {
        this.servicePath = servicePath;
    }

    public String getServiceUrl() {
        return serviceUrl;
    }

    public void setServiceUrl(String serviceUrl) {
        this.serviceUrl = serviceUrl;
    }

    public String getProtocol() {
        return protocol;
    }

    public void setProtocol(String protocol) {
        this.protocol = protocol;
    }

    public String getLoadBalancer() {
        return loadBalancer;
    }

    public void setLoadBalancer(String loadBalancer) {
        this.loadBalancer = loadBalancer;
    }

    public String getPathPattern() {
        return pathPattern;
    }

    public void setPathPattern(String pathPattern) {
        this.pathPattern = pathPattern;
    }

    public String getMethodPattern() {
        return methodPattern;
    }

    public void setMethodPattern(String methodPattern) {
        this.methodPattern = methodPattern;
    }

    public String getHeadersPattern() {
        return headersPattern;
    }

    public void setHeadersPattern(String headersPattern) {
        this.headersPattern = headersPattern;
    }

    public String getFilters() {
        return filters;
    }

    public void setFilters(String filters) {
        this.filters = filters;
    }

    public String getPredicates() {
        return predicates;
    }

    public void setPredicates(String predicates) {
        this.predicates = predicates;
    }

    public Boolean getRequireAuth() {
        return requireAuth;
    }

    public void setRequireAuth(Boolean requireAuth) {
        this.requireAuth = requireAuth;
    }

    public String getAuthMode() {
        return authMode;
    }

    public void setAuthMode(String authMode) {
        this.authMode = authMode;
    }

    public Integer getRateLimit() {
        return rateLimit;
    }

    public void setRateLimit(Integer rateLimit) {
        this.rateLimit = rateLimit;
    }

    public Boolean getWhitelist() {
        return whitelist;
    }

    public void setWhitelist(Boolean whitelist) {
        this.whitelist = whitelist;
    }

    public Boolean getStatus() {
        return status;
    }

    public void setStatus(Boolean status) {
        this.status = status;
    }

    public Integer getPriority() {
        return priority;
    }

    public void setPriority(Integer priority) {
        this.priority = priority;
    }

    public String getDescription() {
        return description;
    }

    public void setDescription(String description) {
        this.description = description;
    }

    public String getMetadata() {
        return metadata;
    }

    public void setMetadata(String metadata) {
        this.metadata = metadata;
    }

    public Integer getVersion() {
        return version;
    }

    public void setVersion(Integer version) {
        this.version = version;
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

    public String getCreatedBy() {
        return createdBy;
    }

    public void setCreatedBy(String createdBy) {
        this.createdBy = createdBy;
    }

    public String getUpdatedBy() {
        return updatedBy;
    }

    public void setUpdatedBy(String updatedBy) {
        this.updatedBy = updatedBy;
    }

    public Boolean getDeleted() {
        return deleted;
    }

    public void setDeleted(Boolean deleted) {
        this.deleted = deleted;
    }
}