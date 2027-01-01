package com.elr.dns.service.store;

/**
 * 服务实例的存储模型（可持久化 / 可跨节点共享）。
 *
 * <p>与只读视图 {@code ServiceInstanceInfo} 字段一致，但语义不同：
 * 本类型是“存储层的事实”，{@code ServiceInstanceInfo} 是“对外展示的快照”。
 * 分开后，存储实现（内存 / Redis / 协调服务）替换时不会牵动对外的 API 契约。</p>
 *
 * @param id              全局唯一实例 ID（集群模式下由 Redis / 协调服务递增生成，保证跨节点不冲突）
 * @param domainName      所属域名
 * @param ipAddress       IP 地址
 * @param port            端口
 * @param weight          加权轮询权重
 * @param region          地域（用于就近解析）
 * @param healthy         健康状态（由健康检查线程写入，跨节点共享）
 * @param lastSeenEpochMs 最后一次收到注册/心跳的时间戳（毫秒）。
 *                        <b>{@code 0} 表示“未知”</b>——升级前写入的旧数据没有该字段，
 *                        此时不参与过期摘除，避免把老数据误删。
 */
public record ServiceInstanceRecord(
        long id,
        String domainName,
        String ipAddress,
        int port,
        int weight,
        String region,
        boolean healthy,
        long lastSeenEpochMs) {

    /**
     * 兼容构造器：不提供心跳时间戳时视为 {@code 0}（未知，不受过期摘除约束）。
     *
     * <p>保留它是为了不让历史调用点与既有测试因新增字段而全部失改。</p>
     */
    public ServiceInstanceRecord(long id,
                                 String domainName,
                                 String ipAddress,
                                 int port,
                                 int weight,
                                 String region,
                                 boolean healthy) {
        this(id, domainName, ipAddress, port, weight, region, healthy, 0L);
    }

    /**
     * 实例的业务幂等键：<b>同一域名下的同一 (IP, 端口) 只应存在一条记录</b>。
     *
     * <p>这是修复“节点每 30 秒心跳一次就新增一条记录、实例表无限膨胀”缺陷的核心：
     * 注册请求按此键做 upsert，而不是无条件 insert。</p>
     */
    public String instanceKey() {
        return instanceKey(domainName, ipAddress, port);
    }

    /** 业务幂等键的静态形式（在没有完整记录时构造键用）。 */
    public static String instanceKey(String domainName, String ipAddress, int port) {
        return domainName + "|" + ipAddress + "|" + port;
    }

    /** 是否带有心跳时间戳（{@code false} 表示升级前的历史数据）。 */
    public boolean hasLastSeen() {
        return lastSeenEpochMs > 0L;
    }

    public ServiceInstanceRecord withHealthy(boolean newHealthy) {
        return new ServiceInstanceRecord(
                id, domainName, ipAddress, port, weight, region, newHealthy, lastSeenEpochMs);
    }

    /** 更新权重 / 地域，同时刷新心跳时间戳。 */
    public ServiceInstanceRecord withMeta(int newWeight, String newRegion, long nowEpochMs) {
        return new ServiceInstanceRecord(
                id, domainName, ipAddress, port, newWeight, newRegion, healthy, nowEpochMs);
    }

    /** 仅刷新心跳时间戳，其余字段保持不变。 */
    public ServiceInstanceRecord withLastSeen(long nowEpochMs) {
        return new ServiceInstanceRecord(
                id, domainName, ipAddress, port, weight, region, healthy, nowEpochMs);
    }
}
