package com.elr.gateway.service.cluster;

import com.elr.gateway.event.RouteConfigChangedEvent;
import com.elr.gateway.utils.LocalRoutePersistence;
import lombok.extern.slf4j.Slf4j;
import org.springframework.context.event.EventListener;

/**
 * 基于自研协调服务的配置变更广播器。
 *
 * <p>与 Redis 版的最大区别：没有 Pub/Sub 实时通知通道。
 * 变更方把最新配置发布为权威副本并登记版本号后，
 * 其他节点通过 {@link ClusterConfigReconciler} 的周期对账感知。</p>
 *
 * <p>实时性 = {@code gateway.cluster.reconcile-interval-ms}（默认 30s）。
 * 若需秒级，可调小对账间隔；代价是协调服务请求量上升。</p>
 */
@Slf4j
public class HttpConfigChangeBroadcaster implements ConfigChangeBroadcaster {

    private final ClusterConfigStore configStore;
    private final ClusterConfigSynchronizer synchronizer;
    private final LocalRoutePersistence localRoutePersistence;

    public HttpConfigChangeBroadcaster(ClusterConfigStore configStore,
                                        ClusterConfigSynchronizer synchronizer,
                                        LocalRoutePersistence localRoutePersistence) {
        this.configStore = configStore;
        this.synchronizer = synchronizer;
        this.localRoutePersistence = localRoutePersistence;
    }

    @EventListener
    public void onLocalChange(RouteConfigChangedEvent event) {
        broadcast(event);
    }

    @Override
    public void broadcast(RouteConfigChangedEvent event) {
        if (ClusterConfigSynchronizer.isApplyingRemote()) {
            log.debug("远程配置应用期间跳过广播: reason={}", event.reason());
            return;
        }
        try {
            String version = configStore.publish(localRoutePersistence.snapshot());
            if (version != null) {
                synchronizer.markPublished(version);
            }
            log.info("已通过协调服务发布路由配置变更: reason={}, origin={}, version={}",
                    event.reason(), event.originInstanceId(), version);
        } catch (Exception e) {
            log.warn("广播路由配置变更失败（本地配置已保存，不影响本次写入）: {}", e.getMessage());
        }
    }

    @Override
    public String mode() {
        return "http";
    }
}
