package com.elr.dns.service;

/**
 * 服务实例的只读视图。
 *
 * <p>用于把内部实例数据暴露给健康检查与展示逻辑，而不用把可变的内部实现类泄露出去。</p>
 *
 * @param id              稳定实例 ID（不再使用 List 下标，避免实例增删后错位）
 * @param domainName      所属域名
 * @param ipAddress       IP 地址
 * @param port            端口
 * @param weight          加权轮询权重
 * @param region          地域（用于就近解析）
 * @param healthy         当前健康状态
 * @param lastSeenEpochMs 最后一次收到注册/心跳的时间戳（毫秒）；{@code 0} 表示升级前的历史数据
 */
public record ServiceInstanceInfo(
        long id,
        String domainName,
        String ipAddress,
        int port,
        int weight,
        String region,
        boolean healthy,
        long lastSeenEpochMs) {
}
