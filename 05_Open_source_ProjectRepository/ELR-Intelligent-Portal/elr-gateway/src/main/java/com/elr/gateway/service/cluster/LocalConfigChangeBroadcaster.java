package com.elr.gateway.service.cluster;

import com.elr.gateway.event.RouteConfigChangedEvent;
import lombok.extern.slf4j.Slf4j;
import org.springframework.context.event.EventListener;

/**
 * 单节点配置变更广播器（默认实现）。
 *
 * <p>只有一个网关节点时不存在“跨节点同步”问题，因此这里只记录日志、不做任何广播，
 * 也就不需要引入 Redis 依赖。多节点部署时切换 {@code gateway.cluster.sync-mode=redis} 即可。</p>
 */
@Slf4j
public class LocalConfigChangeBroadcaster implements ConfigChangeBroadcaster {

    @EventListener
    public void onLocalChange(RouteConfigChangedEvent event) {
        log.debug("单节点模式：路由配置变更无需广播。reason={}, origin={}", event.reason(), event.originInstanceId());
    }

    @Override
    public void broadcast(RouteConfigChangedEvent event) {
        // 单节点无需广播
    }

    @Override
    public String mode() {
        return "memory";
    }
}
