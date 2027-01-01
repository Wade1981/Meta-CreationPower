package com.elr.gateway.service.store;

import com.elr.gateway.service.SessionManager;
import lombok.extern.slf4j.Slf4j;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * 单机内存会话存储（默认实现）。
 *
 * <p>适用于 Redis 尚未部署的当前阶段：行为与历史实现完全一致，
 * 但把“用户名 -> 令牌”反向索引的清理逻辑收敛到存储层，避免索引只增不减的内存泄漏。</p>
 *
 * <p><b>注意：</b>本实现仅对单个节点有效。多节点部署时必须切换到
 * {@link RedisSessionStore}，否则会出现跨节点会话不识别的问题。</p>
 */
@Slf4j
public class InMemorySessionStore implements SessionStore {

    /** 令牌 -> 会话。 */
    private final Map<String, SessionManager.SessionInfo> sessions = new ConcurrentHashMap<>();

    /** 用户名 -> 令牌（反向索引，必须与会话表保持同步）。 */
    private final Map<String, String> usernameToSession = new ConcurrentHashMap<>();

    @Override
    public void save(SessionManager.SessionInfo session) {
        if (session == null || session.getSessionToken() == null) {
            return;
        }
        sessions.put(session.getSessionToken(), session);
        if (session.getUsername() != null) {
            usernameToSession.put(session.getUsername(), session.getSessionToken());
        }
    }

    @Override
    public SessionManager.SessionInfo find(String sessionToken) {
        if (sessionToken == null || sessionToken.isEmpty()) {
            return null;
        }
        SessionManager.SessionInfo session = sessions.get(sessionToken);
        if (session == null) {
            return null;
        }
        if (session.isExpired()) {
            // 过期即清理，同时清掉反向索引，避免索引长期残留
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
        SessionManager.SessionInfo removed = sessions.remove(sessionToken);
        if (removed != null && removed.getUsername() != null) {
            // 仅当索引仍指向该令牌时才移除，避免误删同一用户名的新会话
            usernameToSession.remove(removed.getUsername(), sessionToken);
        }
    }

    @Override
    public SessionManager.SessionInfo findByUsername(String username) {
        if (username == null || username.isEmpty()) {
            return null;
        }
        String sessionToken = usernameToSession.get(username);
        if (sessionToken == null) {
            return null;
        }
        SessionManager.SessionInfo session = find(sessionToken);
        if (session == null) {
            usernameToSession.remove(username, sessionToken);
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
        return sessions.size();
    }

    @Override
    public void cleanupExpired() {
        sessions.entrySet().removeIf(entry -> {
            SessionManager.SessionInfo session = entry.getValue();
            if (session.isExpired()) {
                if (session.getUsername() != null) {
                    usernameToSession.remove(session.getUsername(), entry.getKey());
                }
                return true;
            }
            return false;
        });
    }

    @Override
    public String mode() {
        return "memory";
    }
}
