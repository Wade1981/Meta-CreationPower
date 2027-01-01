package com.elr.gateway.service.store;

import com.elr.gateway.service.SessionManager;
import com.elr.gateway.utils.CoordinatorClient;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.SerializationFeature;
import com.fasterxml.jackson.datatype.jsr310.JavaTimeModule;
import lombok.extern.slf4j.Slf4j;

import java.time.Duration;
import java.time.LocalDateTime;
import java.util.List;
import java.util.Optional;

/**
 * 基于自研协调服务的会话存储。
 *
 * <p>键结构（{@code keyPrefix} 默认 {@code elr:gw:session:}）：</p>
 * <pre>
 *   {keyPrefix}token:{sessionToken}  -> 会话 JSON（带 TTL）
 *   {keyPrefix}user:{username}       -> sessionToken（带 TTL，作为索引）
 * </pre>
 */
@Slf4j
public class HttpSessionStore implements SessionStore {

    private final CoordinatorClient client;
    private final String tokenPrefix;
    private final String userPrefix;
    private final ObjectMapper objectMapper;

    public HttpSessionStore(CoordinatorClient client, String keyPrefix) {
        this.client = client;
        this.tokenPrefix = keyPrefix + "token:";
        this.userPrefix = keyPrefix + "user:";
        this.objectMapper = new ObjectMapper();
        this.objectMapper.registerModule(new JavaTimeModule());
        this.objectMapper.disable(SerializationFeature.WRITE_DATES_AS_TIMESTAMPS);
        this.objectMapper.disable(DeserializationFeature.FAIL_ON_UNKNOWN_PROPERTIES);
    }

    @Override
    public void save(SessionManager.SessionInfo session) {
        try {
            long ttlSeconds = ttlOf(session.getExpireTime());
            if (ttlSeconds <= 0) {
                throw new IllegalStateException("会话已过期");
            }
            String json = objectMapper.writeValueAsString(session);
            boolean tokenOk = client.putKv(tokenKey(session.getSessionToken()), json, ttlSeconds);
            boolean userOk = client.putKv(userKey(session.getUsername()), session.getSessionToken(), ttlSeconds);
            if (!tokenOk || !userOk) {
                throw new IllegalStateException("会话存储不可用");
            }
        } catch (IllegalStateException e) {
            throw e;
        } catch (Exception e) {
            throw new IllegalStateException("会话存储不可用", e);
        }
    }

    @Override
    public SessionManager.SessionInfo find(String sessionToken) {
        try {
            Optional<String> json = client.getKv(tokenKey(sessionToken));
            if (json.isEmpty()) {
                return null;
            }
            SessionManager.SessionInfo session = objectMapper.readValue(json.get(), SessionManager.SessionInfo.class);
            if (session.isExpired()) {
                // 直接删 token，避免走 delete() 再调 find() 形成递归
                client.deleteKv(tokenKey(sessionToken));
                return null;
            }
            return session;
        } catch (Exception e) {
            return null;
        }
    }

    @Override
    public void delete(String sessionToken) {
        try {
            SessionManager.SessionInfo session = find(sessionToken);
            client.deleteKv(tokenKey(sessionToken));
            if (session != null) {
                client.deleteKv(userKey(session.getUsername()));
            }
        } catch (Exception e) {
            log.warn("删除会话失败: {}", e.getMessage());
        }
    }

    @Override
    public boolean existsByUsername(String username) {
        return findByUsername(username) != null;
    }

    @Override
    public SessionManager.SessionInfo findByUsername(String username) {
        try {
            Optional<String> token = client.getKv(userKey(username));
            if (token.isEmpty()) {
                return null;
            }
            return find(token.get());
        } catch (Exception e) {
            return null;
        }
    }

    @Override
    public int size() {
        try {
            return client.keys(tokenPrefix).size();
        } catch (Exception e) {
            return 0;
        }
    }

    @Override
    public void cleanupExpired() {
        try {
            for (String key : client.keys(tokenPrefix)) {
                String token = key.substring(tokenPrefix.length());
                SessionManager.SessionInfo session = find(token);
                if (session == null || session.isExpired()) {
                    delete(token);
                }
            }
            for (String key : client.keys(userPrefix)) {
                String username = key.substring(userPrefix.length());
                if (findByUsername(username) == null) {
                    client.deleteKv(key);
                }
            }
        } catch (Exception e) {
            log.warn("清理过期会话失败: {}", e.getMessage());
        }
    }

    @Override
    public String mode() {
        return "http";
    }

    private String tokenKey(String token) {
        return tokenPrefix + token;
    }

    private String userKey(String username) {
        return userPrefix + username;
    }

    private long ttlOf(LocalDateTime expireTime) {
        if (expireTime == null) {
            return 0;
        }
        return Duration.between(LocalDateTime.now(), expireTime).getSeconds();
    }
}
