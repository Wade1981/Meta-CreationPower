package com.elr.gateway.config;

import com.elr.gateway.service.store.DegradingSessionStore;
import com.elr.gateway.service.store.HttpSessionStore;
import com.elr.gateway.service.store.InMemorySessionStore;
import com.elr.gateway.service.store.RedisSessionStore;
import com.elr.gateway.service.store.SessionStore;
import com.elr.gateway.utils.CoordinatorClient;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnClass;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.data.redis.core.StringRedisTemplate;

/**
 * 会话存储装配。
 *
 * <p>通过 {@code gateway.session.store-mode} 切换：</p>
 * <ul>
 *   <li>{@code memory}（默认）：单机内存，零外部依赖；</li>
 *   <li>{@code redis}：集群共享，要求 Redis 可用，开启后网关节点无状态化；</li>
 *   <li>{@code http}：集群共享，通过自研协调服务实现，无需 Redis。</li>
 * </ul>
 *
 * <p>降级策略 {@code gateway.session.degrade-policy}：</p>
 * <ul>
 *   <li>{@code fail-closed}（默认）：存储不可用时登录失败 / 已有会话返回 401，安全优先；</li>
 *   <li>{@code fail-open}（仅 http 模式有效）：后端不可用时回退到本节点宽限期缓存，可用优先。</li>
 * </ul>
 */
@Slf4j
@Configuration
public class SessionStoreConfig {

    @Bean
    @ConditionalOnProperty(name = "gateway.session.store-mode", havingValue = "redis")
    @ConditionalOnClass(StringRedisTemplate.class)
    public SessionStore redisSessionStore(
            StringRedisTemplate stringRedisTemplate,
            @Value("${gateway.session.key-prefix:elr:gw:session:}") String keyPrefix,
            @Value("${gateway.session.degrade-policy:fail-closed}") String degradePolicy) {
        log.info("会话存储模式: redis（网关节点无状态化，会话在集群内共享），keyPrefix={}", keyPrefix);
        warnIfFailOpen("redis", degradePolicy);
        return new RedisSessionStore(stringRedisTemplate, keyPrefix);
    }

    @Bean
    @ConditionalOnProperty(name = "gateway.session.store-mode", havingValue = "http")
    public SessionStore httpSessionStore(
            @Value("${gateway.session.coordinator-url}") String coordinatorUrl,
            @Value("${gateway.session.coordinator-token:}") String coordinatorToken,
            @Value("${gateway.session.key-prefix:elr:gw:session:}") String keyPrefix,
            @Value("${gateway.session.degrade-policy:fail-closed}") String degradePolicy,
            @Value("${gateway.session.degrade-grace-seconds:300}") long graceSeconds) {
        log.info("会话存储模式: http（协调服务），url={}, keyPrefix={}", coordinatorUrl, keyPrefix);
        CoordinatorClient client = new CoordinatorClient(coordinatorUrl, coordinatorToken);
        SessionStore delegate = new HttpSessionStore(client, keyPrefix);
        return wrapWithDegrade(delegate, client, degradePolicy, graceSeconds);
    }

    @Bean
    @ConditionalOnProperty(name = "gateway.session.store-mode", havingValue = "memory", matchIfMissing = true)
    public SessionStore inMemorySessionStore(
            @Value("${gateway.session.degrade-policy:fail-closed}") String degradePolicy) {
        log.info("会话存储模式: memory（单机内存）。多节点部署请切换为 gateway.session.store-mode=redis 或 http");
        warnIfFailOpen("memory", degradePolicy);
        return new InMemorySessionStore();
    }

    private SessionStore wrapWithDegrade(SessionStore delegate,
                                         CoordinatorClient probe,
                                         String policy,
                                         long graceSeconds) {
        DegradingSessionStore.Policy p;
        try {
            p = DegradingSessionStore.Policy.valueOf(policy.toUpperCase().replace("-", "_"));
        } catch (IllegalArgumentException e) {
            log.warn("未知的降级策略 '{}', 使用 fail-closed", policy);
            p = DegradingSessionStore.Policy.FAIL_CLOSED;
        }
        if (p == DegradingSessionStore.Policy.FAIL_CLOSED) {
            return delegate;
        }
        log.info("会话存储降级策略: fail-open, grace={}s", graceSeconds);
        return new DegradingSessionStore(delegate, probe, p, graceSeconds, 10000);
    }

    private void warnIfFailOpen(String mode, String policy) {
        if ("fail-open".equalsIgnoreCase(policy) || "fail_open".equalsIgnoreCase(policy)) {
            log.warn("降级策略 fail-open 对 {} 模式无效（无法精确探测后端可用性），仍按 fail-closed 处理", mode);
        }
    }
}
