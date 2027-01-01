package com.elr.gateway.service.cluster;

import com.elr.gateway.event.RouteConfigChangedEvent;
import com.elr.gateway.utils.ClusterInstance;
import com.elr.gateway.utils.LocalRoutePersistence;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.extern.slf4j.Slf4j;
import org.springframework.context.event.EventListener;
import org.springframework.data.redis.connection.Message;
import org.springframework.data.redis.connection.MessageListener;
import org.springframework.data.redis.core.StringRedisTemplate;

import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 基于 Redis Pub/Sub 的配置变更广播器（集群模式）。
 *
 * <p>工作方式：</p>
 * <ol>
 *   <li>本节点保存路由配置 → 发布 Spring 事件 → 本类 {@code @EventListener} 收到；</li>
 *   <li>先把最新配置快照发布为<b>集群权威副本</b>（{@link ClusterConfigStore}），
 *       再把「版本号」投递到 Redis 频道；</li>
 *   <li>其他节点收到通知后按版本号拉取配置内容，落盘并重建路由、重载白名单；</li>
 *   <li>消息携带来源节点标识，来源节点忽略自己发出的消息；</li>
 *   <li>应用远程配置期间由 {@link ClusterConfigSynchronizer#isApplyingRemote()} 抑制二次广播，
 *       避免跨节点回环。</li>
 * </ol>
 *
 * <p><b>为什么通知里只放版本号、不放配置内容：</b></p>
 * <ul>
 *   <li>消息体保持轻量——Pub/Sub 并不适合承载大对象；</li>
 *   <li>顺带解决「新节点启动拉取」：内容常驻在权威副本里，任何节点任何时候都能按版本号取到，
 *       不必寄希望于「恰好收到了某一次广播」。</li>
 * </ul>
 *
 * <p>广播失败只记警告：配置已在本地落盘成功，不能因为 Redis 抖动而影响写入结果。</p>
 */
@Slf4j
public class RedisConfigChangeBroadcaster implements ConfigChangeBroadcaster, MessageListener {

    private final StringRedisTemplate redis;
    private final ObjectMapper objectMapper;
    private final String channel;

    private final LocalRoutePersistence localRoutePersistence;
    private final ClusterConfigStore configStore;
    private final ClusterConfigSynchronizer synchronizer;

    public RedisConfigChangeBroadcaster(StringRedisTemplate redis,
                                        String channel,
                                        LocalRoutePersistence localRoutePersistence,
                                        ClusterConfigStore configStore,
                                        ClusterConfigSynchronizer synchronizer) {
        this.redis = redis;
        this.channel = channel;
        this.localRoutePersistence = localRoutePersistence;
        this.configStore = configStore;
        this.synchronizer = synchronizer;
        this.objectMapper = new ObjectMapper();
    }

    public String getChannel() {
        return channel;
    }

    /** 本节点配置变更 → 广播到集群。 */
    @EventListener
    public void onLocalChange(RouteConfigChangedEvent event) {
        broadcast(event);
    }

    @Override
    public void broadcast(RouteConfigChangedEvent event) {
        if (ClusterConfigSynchronizer.isApplyingRemote()) {
            // 应用远程配置过程中触发的本地保存，不再向外广播，避免回环
            log.debug("远程配置应用期间跳过广播: reason={}", event.reason());
            return;
        }
        try {
            // 1) 先把最新配置发布为集群权威副本，其他节点据此拉取内容
            String version = configStore.publish(localRoutePersistence.snapshot());
            if (version != null) {
                // 自己就是该版本的产生者，无需再向自己拉取
                synchronizer.markPublished(version);
            }

            // 2) 再广播版本号，通知其他节点「有新版本可拉取」
            Map<String, Object> payload = new LinkedHashMap<>();
            payload.put("origin", event.originInstanceId());
            payload.put("reason", event.reason());
            payload.put("ts", event.timestamp());
            payload.put("version", version);
            redis.convertAndSend(channel, objectMapper.writeValueAsString(payload));
            log.info("已广播路由配置变更: channel={}, reason={}, origin={}, version={}",
                    channel, event.reason(), event.originInstanceId(), version);
        } catch (Exception e) {
            log.warn("广播路由配置变更失败（本地配置已保存，不影响本次写入）: {}", e.getMessage());
        }
    }

    /** 收到其他节点的变更通知 → 拉取并应用。 */
    @Override
    public void onMessage(Message message, byte[] pattern) {
        try {
            String body = new String(message.getBody(), StandardCharsets.UTF_8);
            @SuppressWarnings("unchecked")
            Map<String, Object> payload = objectMapper.readValue(body, Map.class);
            Object origin = payload.get("origin");
            if (ClusterInstance.id().equals(String.valueOf(origin))) {
                // 自己发出的消息，忽略
                return;
            }
            Object version = payload.get("version");
            synchronizer.onRemoteChange(
                    version == null ? null : String.valueOf(version),
                    String.valueOf(payload.get("reason")));
        } catch (Exception e) {
            log.warn("处理集群配置变更消息失败: {}", e.getMessage());
        }
    }

    @Override
    public String mode() {
        return "redis";
    }
}
