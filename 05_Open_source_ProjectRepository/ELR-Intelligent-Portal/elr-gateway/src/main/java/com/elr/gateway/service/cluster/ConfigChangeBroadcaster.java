package com.elr.gateway.service.cluster;

import com.elr.gateway.event.RouteConfigChangedEvent;

/**
 * 配置变更广播器。
 *
 * <p>ELR 网关以集群方式对外提供服务，任一节点通过 API 修改路由 / 服务配置后，
 * 其他节点必须尽快感知，否则会出现“同一域名在不同节点解析到不同路由”的不一致问题。</p>
 *
 * <p>实现可插拔：</p>
 * <ul>
 *   <li>{@link LocalConfigChangeBroadcaster}：单节点，不做广播（默认）；</li>
 *   <li>{@link RedisConfigChangeBroadcaster}：通过 Redis Pub/Sub 广播，
 *       由 {@code gateway.cluster.sync-mode=redis} 开启。</li>
 * </ul>
 */
public interface ConfigChangeBroadcaster {

    /**
     * 广播一次配置变更。实现必须自行吞掉异常——广播失败不能影响本地保存结果。
     */
    void broadcast(RouteConfigChangedEvent event);

    /**
     * 同步模式标识：{@code memory} 或 {@code redis}。
     */
    String mode();
}
