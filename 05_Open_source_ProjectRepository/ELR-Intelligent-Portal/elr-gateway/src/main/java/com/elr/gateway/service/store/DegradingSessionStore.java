package com.elr.gateway.service.store;

import com.elr.gateway.service.SessionManager;
import com.elr.gateway.utils.CoordinatorClient;
import lombok.extern.slf4j.Slf4j;

import java.time.LocalDateTime;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 会话存储降级包装器。
 *
 * <p>仅对 {@code http} 存储模式生效（因为需要精确探测后端可用性）。
 * 默认策略 {@code fail-closed} 行为与现有实现完全一致；
 * {@code fail-open} 在后端不可用时返回本节点宽限期内的缓存会话。</p>
 *
 * <p><b>注意：</b>{@code fail-open} 是可用性优先的安全降级，需要碳基显式决策开启。</p>
 */
@Slf4j
public class DegradingSessionStore implements SessionStore {

    public enum Policy {
        FAIL_CLOSED,
        FAIL_OPEN
    }

    private final SessionStore delegate;
    private final CoordinatorClient availabilityProbe;
    private final Policy policy;
    private final long graceSeconds;
    private final int maxCacheSize;

    private final Map<String, CachedSession> cache;

    public DegradingSessionStore(SessionStore delegate,
                                 CoordinatorClient availabilityProbe,
                                 Policy policy,
                                 long graceSeconds,
                                 int maxCacheSize) {
        this.delegate = delegate;
        this.availabilityProbe = availabilityProbe;
        this.policy = policy;
        this.graceSeconds = graceSeconds;
        this.maxCacheSize = maxCacheSize;
        this.cache = new LinkedHashMap<>(16, 0.75f, true) {
            @Override
            protected boolean removeEldestEntry(Map.Entry<String, CachedSession> eldest) {
                return size() > maxCacheSize;
            }
        };
    }

    @Override
    public void save(SessionManager.SessionInfo session) {
        try {
            delegate.save(session);
            cache.put(session.getSessionToken(), new CachedSession(session, LocalDateTime.now()));
        } catch (RuntimeException e) {
            if (policy == Policy.FAIL_OPEN) {
                cache.put(session.getSessionToken(), new CachedSession(session, LocalDateTime.now()));
                log.warn("会话存储后端不可用，已降级为本地宽限会话: tokenFingerprint={}, grace={}s",
                        mask(session.getSessionToken()), graceSeconds);
            } else {
                throw e;
            }
        }
    }

    @Override
    public SessionManager.SessionInfo find(String sessionToken) {
        SessionManager.SessionInfo session = delegate.find(sessionToken);
        if (session != null) {
            cache.put(sessionToken, new CachedSession(session, LocalDateTime.now()));
            return session;
        }
        if (policy == Policy.FAIL_OPEN && !availabilityProbe.isBackendAvailable()) {
            CachedSession cached = cache.get(sessionToken);
            if (cached != null && withinGrace(cached)) {
                log.warn("会话存储后端不可用，返回本地宽限会话: tokenFingerprint={}", mask(sessionToken));
                return cached.session();
            }
        }
        return null;
    }

    @Override
    public void delete(String sessionToken) {
        cache.remove(sessionToken);
        try {
            delegate.delete(sessionToken);
        } catch (RuntimeException e) {
            if (policy != Policy.FAIL_OPEN) {
                throw e;
            }
            log.warn("删除会话失败（已本地移除）: {}", e.getMessage());
        }
    }

    @Override
    public boolean existsByUsername(String username) {
        return findByUsername(username) != null;
    }

    @Override
    public SessionManager.SessionInfo findByUsername(String username) {
        return delegate.findByUsername(username);
    }

    @Override
    public int size() {
        return delegate.size();
    }

    @Override
    public void cleanupExpired() {
        delegate.cleanupExpired();
        cache.entrySet().removeIf(e -> e.getValue().session().isExpired());
    }

    @Override
    public String mode() {
        return delegate.mode() + "+" + (policy == Policy.FAIL_OPEN ? "fail-open" : "fail-closed");
    }

    private boolean withinGrace(CachedSession cached) {
        return LocalDateTime.now().minusSeconds(graceSeconds).isBefore(cached.cachedAt());
    }

    private String mask(String token) {
        if (token == null || token.length() < 8) {
            return "***";
        }
        return token.substring(0, 4) + "****" + token.substring(token.length() - 4);
    }

    private record CachedSession(SessionManager.SessionInfo session, LocalDateTime cachedAt) {
    }
}
