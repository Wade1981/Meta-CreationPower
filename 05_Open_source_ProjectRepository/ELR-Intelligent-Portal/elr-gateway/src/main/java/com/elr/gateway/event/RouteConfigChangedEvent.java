package com.elr.gateway.event;

/**
 * 路由配置变更事件（节点内 Spring 事件）。
 *
 * <p>由 {@code LocalRoutePersistence#saveRoutes} 在配置落盘成功后发布，
 * 集群广播器监听该事件后把变更同步到其他节点，实现「一处修改、全集群生效」。</p>
 *
 * @param reason           变更原因（便于排障）
 * @param originInstanceId 发起变更的节点标识，用于避免广播回环
 * @param timestamp        事件时间戳
 */
public record RouteConfigChangedEvent(String reason, String originInstanceId, long timestamp) {

    public RouteConfigChangedEvent(String reason, String originInstanceId) {
        this(reason, originInstanceId, System.currentTimeMillis());
    }
}
