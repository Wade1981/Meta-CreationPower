package com.elr.gateway.config;

import com.elr.gateway.filter.AuthFilter;
import com.elr.gateway.service.DynamicRouteService;
import com.elr.gateway.service.cluster.ClusterConfigReconciler;
import com.elr.gateway.service.cluster.ClusterConfigStore;
import com.elr.gateway.service.cluster.ClusterConfigSynchronizer;
import com.elr.gateway.service.cluster.ConfigChangeBroadcaster;
import com.elr.gateway.service.cluster.HttpClusterConfigStore;
import com.elr.gateway.service.cluster.HttpConfigChangeBroadcaster;
import com.elr.gateway.service.cluster.LocalConfigChangeBroadcaster;
import com.elr.gateway.service.cluster.RedisClusterConfigStore;
import com.elr.gateway.service.cluster.RedisConfigChangeBroadcaster;
import com.elr.gateway.utils.CoordinatorClient;
import com.elr.gateway.utils.LocalRoutePersistence;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnClass;
import org.springframework.boot.autoconfigure.condition.ConditionalOnExpression;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.data.redis.connection.RedisConnectionFactory;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.listener.ChannelTopic;
import org.springframework.data.redis.listener.RedisMessageListenerContainer;

/**
 * 集群配置同步装配。
 *
 * <p>通过 {@code gateway.cluster.sync-mode} 选择：</p>
 * <ul>
 *   <li>{@code memory}（默认）：单节点，无外部依赖；</li>
 *   <li>{@code redis}：多节点，路由 / 白名单变更通过 Redis 同步；</li>
 *   <li>{@code http}：多节点，通过自研协调服务同步（对账轮询，实时性 = reconcile-interval-ms）。</li>
 * </ul>
 *
 * <p>集群模式下的完整链路：</p>
 * <pre>
 *   变更方  saveRoutes() → 发事件 → 广播器
 *                                    ├─ 1. 配置快照 → ClusterConfigStore（权威副本）
 *                                    └─ 2. 版本号   → Redis Pub/Sub / HTTP 对账
 *                                                          │
 *   接收方  ClusterConfigReconciler（周期对账，兜底）        │
 *           RedisConfigChangeBroadcaster.onMessage ◀────────┘
 *                                    │
 *                                    ▼
 *                          ClusterConfigSynchronizer
 *                          （按版本号拉取 → 落盘 → 重建路由 / 重载白名单）
 * </pre>
 */
@Slf4j
@Configuration
public class ClusterSyncConfig {

    // ------------------------------------------------------------------
    // 配置权威副本
    // ------------------------------------------------------------------

    /**
     * Redis 集群配置权威副本。
     */
    @Bean
    @ConditionalOnProperty(name = "gateway.cluster.sync-mode", havingValue = "redis")
    @ConditionalOnClass(StringRedisTemplate.class)
    public ClusterConfigStore redisClusterConfigStore(
            StringRedisTemplate stringRedisTemplate,
            @Value("${gateway.cluster.config-key:elr:gw:cluster:config}") String configKey) {
        log.info("集群配置权威副本: redis（key={}）", configKey);
        return new RedisClusterConfigStore(stringRedisTemplate, configKey);
    }

    /**
     * HTTP 集群配置权威副本（自研协调服务）。
     */
    @Bean
    @ConditionalOnProperty(name = "gateway.cluster.sync-mode", havingValue = "http")
    public ClusterConfigStore httpClusterConfigStore(
            @Value("${gateway.cluster.coordinator-url}") String coordinatorUrl,
            @Value("${gateway.cluster.coordinator-token:}") String coordinatorToken,
            @Value("${gateway.cluster.config-key:elr:gw:cluster:config}") String configKey) {
        log.info("集群配置权威副本: http（key={}, url={}）", configKey, coordinatorUrl);
        CoordinatorClient client = new CoordinatorClient(coordinatorUrl, coordinatorToken);
        return new HttpClusterConfigStore(client, configKey);
    }

    // ------------------------------------------------------------------
    // 配置同步器 / 对账（redis / http 共用）
    // ------------------------------------------------------------------

    @Bean
    @ConditionalOnExpression("'${gateway.cluster.sync-mode:memory}' != 'memory'")
    public ClusterConfigSynchronizer clusterConfigSynchronizer(
            ClusterConfigStore clusterConfigStore,
            LocalRoutePersistence localRoutePersistence,
            ObjectProvider<DynamicRouteService> dynamicRouteService,
            ObjectProvider<AuthFilter> authFilter) {
        return new ClusterConfigSynchronizer(
                clusterConfigStore, localRoutePersistence, dynamicRouteService, authFilter);
    }

    @Bean
    @ConditionalOnExpression("'${gateway.cluster.sync-mode:memory}' != 'memory'")
    public ClusterConfigReconciler clusterConfigReconciler(ClusterConfigSynchronizer synchronizer) {
        log.info("集群配置对账已启用（间隔由 gateway.cluster.reconcile-interval-ms 控制）");
        return new ClusterConfigReconciler(synchronizer);
    }

    // ------------------------------------------------------------------
    // 变更广播
    // ------------------------------------------------------------------

    @Bean
    @ConditionalOnProperty(name = "gateway.cluster.sync-mode", havingValue = "redis")
    @ConditionalOnClass(StringRedisTemplate.class)
    public ConfigChangeBroadcaster redisConfigChangeBroadcaster(
            StringRedisTemplate stringRedisTemplate,
            @Value("${gateway.cluster.config-channel:elr:gw:config:changed}") String channel,
            LocalRoutePersistence localRoutePersistence,
            ClusterConfigStore clusterConfigStore,
            ClusterConfigSynchronizer clusterConfigSynchronizer) {
        log.info("集群配置同步模式: redis（路由变更通过 Pub/Sub 广播），channel={}", channel);
        return new RedisConfigChangeBroadcaster(
                stringRedisTemplate, channel, localRoutePersistence,
                clusterConfigStore, clusterConfigSynchronizer);
    }

    @Bean
    @ConditionalOnProperty(name = "gateway.cluster.sync-mode", havingValue = "http")
    public ConfigChangeBroadcaster httpConfigChangeBroadcaster(
            ClusterConfigStore clusterConfigStore,
            ClusterConfigSynchronizer clusterConfigSynchronizer,
            LocalRoutePersistence localRoutePersistence) {
        log.info("集群配置同步模式: http（路由变更通过对账轮询传播）");
        return new HttpConfigChangeBroadcaster(clusterConfigStore, clusterConfigSynchronizer, localRoutePersistence);
    }

    @Bean
    @ConditionalOnProperty(name = "gateway.cluster.sync-mode", havingValue = "redis")
    public RedisMessageListenerContainer clusterConfigListenerContainer(
            RedisConnectionFactory connectionFactory,
            ConfigChangeBroadcaster configChangeBroadcaster) {
        RedisMessageListenerContainer container = new RedisMessageListenerContainer();
        container.setConnectionFactory(connectionFactory);
        if (configChangeBroadcaster instanceof RedisConfigChangeBroadcaster redisBroadcaster) {
            container.addMessageListener(redisBroadcaster, new ChannelTopic(redisBroadcaster.getChannel()));
            log.info("已订阅集群配置变更频道: {}", redisBroadcaster.getChannel());
        }
        return container;
    }

    @Bean
    @ConditionalOnProperty(name = "gateway.cluster.sync-mode", havingValue = "memory", matchIfMissing = true)
    public ConfigChangeBroadcaster localConfigChangeBroadcaster() {
        log.info("集群配置同步模式: memory（单节点，仅本地生效）");
        return new LocalConfigChangeBroadcaster();
    }
}
