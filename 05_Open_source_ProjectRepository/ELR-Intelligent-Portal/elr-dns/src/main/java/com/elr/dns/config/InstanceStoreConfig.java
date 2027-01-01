package com.elr.dns.config;

import com.elr.dns.service.store.HttpInstanceStore;
import com.elr.dns.service.store.InMemoryInstanceStore;
import com.elr.dns.service.store.InstanceStore;
import com.elr.dns.service.store.RedisInstanceStore;
import com.elr.dns.utils.CoordinatorClient;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnClass;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.data.redis.core.StringRedisTemplate;

/**
 * DNS 状态存储装配。
 *
 * <p>通过 {@code elr.dns.store-mode} 切换：</p>
 * <ul>
 *   <li>{@code memory}（默认）：单机内存，Redis 未部署时可直接运行；</li>
 *   <li>{@code redis}：集群共享，域名 / 实例 / 健康状态在多节点间一致；</li>
 *   <li>{@code http}：集群共享，通过自研协调服务实现，无需 Redis。</li>
 * </ul>
 */
@Configuration
public class InstanceStoreConfig {

    private static final Logger log = LoggerFactory.getLogger(InstanceStoreConfig.class);

    @Bean
    @ConditionalOnProperty(name = "elr.dns.store-mode", havingValue = "redis")
    @ConditionalOnClass(StringRedisTemplate.class)
    public InstanceStore redisInstanceStore(
            StringRedisTemplate stringRedisTemplate,
            @Value("${elr.dns.store.key-prefix:elr:dns:}") String keyPrefix) {
        log.info("DNS 状态存储模式: redis（域名/实例/健康状态跨节点共享），keyPrefix={}", keyPrefix);
        return new RedisInstanceStore(stringRedisTemplate, keyPrefix);
    }

    @Bean
    @ConditionalOnProperty(name = "elr.dns.store-mode", havingValue = "http")
    public InstanceStore httpInstanceStore(
            @Value("${elr.dns.coordinator-url}") String coordinatorUrl,
            @Value("${elr.dns.coordinator-token:}") String coordinatorToken,
            @Value("${elr.dns.store.key-prefix:elr:dns:}") String keyPrefix) {
        log.info("DNS 状态存储模式: http（协调服务，域名/实例/健康状态跨节点共享），url={}, keyPrefix={}", coordinatorUrl, keyPrefix);
        CoordinatorClient client = new CoordinatorClient(coordinatorUrl, coordinatorToken);
        return new HttpInstanceStore(client, keyPrefix);
    }

    @Bean
    @ConditionalOnProperty(name = "elr.dns.store-mode", havingValue = "memory", matchIfMissing = true)
    public InstanceStore inMemoryInstanceStore() {
        log.info("DNS 状态存储模式: memory（单机内存）。多节点部署请切换为 elr.dns.store-mode=redis 或 http");
        return new InMemoryInstanceStore();
    }
}
