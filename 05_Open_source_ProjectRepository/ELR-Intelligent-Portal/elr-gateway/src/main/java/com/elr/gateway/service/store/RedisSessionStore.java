package com.elr.gateway.service.store;

import com.elr.gateway.service.SessionManager;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.SerializationFeature;
import com.fasterxml.jackson.datatype.jsr310.JavaTimeModule;
import lombok.extern.slf4j.Slf4j;
import org.springframework.data.redis.core.Cursor;
import org.springframework.data.redis.core.RedisCallback;
import org.springframework.data.redis.core.ScanOptions;
import org.springframework.data.redis.core.StringRedisTemplate;

import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.LocalDateTime;
import java.util.HashSet;
import java.util.Set;

/**
 * 基于 Redis 的会话存储（集群模式实现）。
 *
 * <p>把会话 / 令牌下沉到分布式缓存后，网关节点不再持有会话状态，
 * 任意节点签发的令牌在集群内均可校验，从而实现：</p>
 * <ul>
 *   <li>节点故障时流量无缝切换，不丢会话；</li>
 *   <li>Nginx 轮询到任意节点都不会出现随机 401；</li>
 *   <li>扩容新节点无需任何会话预热。</li>
 * </ul>
 *
 * <p>键结构（{@code keyPrefix} 默认 {@code elr:gw:session:}）：</p>
 * <pre>
 *   elr:gw:session:token:&lt;令牌&gt;  -&gt; 会话 JSON（TTL 与会话过期时间对齐）
 *   elr:gw:session:user:&lt;用户名&gt;  -&gt; 当前令牌（反向索引，用于“是否已登录”判断）
 * </pre>
 *
 * <p>过期由 Redis TTL 兜底，同时{@link #cleanupExpired()} 负责回收反向索引，
 * 避免出现“令牌已过期、索引仍存在”的脏数据。</p>
 */
@Slf4j
public class RedisSessionStore implements SessionStore {

    private final StringRedisTemplate redis;
    private final ObjectMapper objectMapper;

    private final String tokenPrefix;
    private final String userPrefix;

    public RedisSessionStore(StringRedisTemplate redis, String keyPrefix) {
        this.redis = redis;
        String prefix = (keyPrefix == null || keyPrefix.isBlank()) ? "elr:gw:session:" : keyPrefix;
        this.tokenPrefix = prefix + "token:";
        this.userPrefix = prefix + "user:";
        this.objectMapper = new ObjectMapper();
        this.objectMapper.registerModule(new JavaTimeModule());
        this.objectMapper.disable(SerializationFeature.WRITE_DATES_AS_TIMESTAMPS);
        this.objectMapper.disable(DeserializationFeature.FAIL_ON_UNKNOWN_PROPERTIES);
    }

    @Override
    public void save(SessionManager.SessionInfo session) {
        if (session == null || session.getSessionToken() == null) {
            return;
        }
        Duration ttl = resolveTtl(session);
        if (ttl.isZero()) {
            // 已过期，不写入
            delete(session.getSessionToken());
            return;
        }
        try {
            String json = objectMapper.writeValueAsString(session);
            redis.opsForValue().set(tokenPrefix + session.getSessionToken(), json, ttl);
            if (session.getUsername() != null && !session.getUsername().isEmpty()) {
                redis.opsForValue().set(userPrefix + session.getUsername(), session.getSessionToken(), ttl);
            }
        } catch (Exception e) {
            log.error("写入 Redis 会话失败: {}", e.getMessage());
            throw new IllegalStateException("会话存储不可用", e);
        }
    }

    @Override
    public SessionManager.SessionInfo find(String sessionToken) {
        if (sessionToken == null || sessionToken.isEmpty()) {
            return null;
        }
        SessionManager.SessionInfo session = readToken(sessionToken);
        if (session == null) {
            return null;
        }
        if (session.isExpired()) {
            delete(sessionToken);
            return null;
        }
        return session;
    }

    @Override
    public void delete(String sessionToken) {
        if (sessionToken == null || sessionToken.isEmpty()) {
            return;
        }
        SessionManager.SessionInfo session = readToken(sessionToken);
        if (session != null && session.getUsername() != null) {
            // 仅当索引仍指向该令牌时才删除，避免误删同一用户名的新会话
            String current = redis.opsForValue().get(userPrefix + session.getUsername());
            if (sessionToken.equals(current)) {
                redis.delete(userPrefix + session.getUsername());
            }
        }
        redis.delete(tokenPrefix + sessionToken);
    }

    @Override
    public SessionManager.SessionInfo findByUsername(String username) {
        if (username == null || username.isEmpty()) {
            return null;
        }
        String token = redis.opsForValue().get(userPrefix + username);
        if (token == null) {
            return null;
        }
        SessionManager.SessionInfo session = find(token);
        if (session == null) {
            // 令牌已过期但索引残留，顺手清理
            redis.delete(userPrefix + username);
            return null;
        }
        return session;
    }

    @Override
    public boolean existsByUsername(String username) {
        return findByUsername(username) != null;
    }

    @Override
    public int size() {
        // 使用 SCAN 而非 KEYS，避免在大 key 空间下阻塞 Redis
        return scanKeys(tokenPrefix + "*").size();
    }

    @Override
    public void cleanupExpired() {
        // 1) 令牌键：Redis TTL 已兜底，这里额外清理索引
        for (String key : scanKeys(tokenPrefix + "*")) {
            String token = key.substring(tokenPrefix.length());
            SessionManager.SessionInfo session = readToken(token);
            if (session == null || session.isExpired()) {
                delete(token);
            }
        }
        // 2) 索引键：指向已不存在令牌的索引属于脏数据
        for (String key : scanKeys(userPrefix + "*")) {
            String username = key.substring(userPrefix.length());
            String token = redis.opsForValue().get(key);
            if (token == null || Boolean.FALSE.equals(redis.hasKey(tokenPrefix + token))) {
                redis.delete(key);
            }
        }
    }

    @Override
    public String mode() {
        return "redis";
    }

    private SessionManager.SessionInfo readToken(String sessionToken) {
        try {
            String json = redis.opsForValue().get(tokenPrefix + sessionToken);
            if (json == null || json.isEmpty()) {
                return null;
            }
            return objectMapper.readValue(json, SessionManager.SessionInfo.class);
        } catch (Exception e) {
            log.warn("读取 Redis 会话失败: {}", e.getMessage());
            return null;
        }
    }

    private static Duration resolveTtl(SessionManager.SessionInfo session) {
        if (session.getExpireTime() == null) {
            return Duration.ZERO;
        }
        long millis = Duration.between(LocalDateTime.now(), session.getExpireTime()).toMillis();
        return millis <= 0 ? Duration.ZERO : Duration.ofMillis(millis);
    }

    private Set<String> scanKeys(String pattern) {
        Set<String> keys = new HashSet<>();
        ScanOptions options = ScanOptions.scanOptions().match(pattern).count(500).build();
        redis.execute((RedisCallback<Void>) connection -> {
            try (Cursor<byte[]> cursor = connection.scan(options)) {
                while (cursor.hasNext()) {
                    keys.add(new String(cursor.next(), StandardCharsets.UTF_8));
                }
            } catch (Exception e) {
                log.warn("SCAN 会话键失败: {}", e.getMessage());
            }
            return null;
        });
        return keys;
    }
}
