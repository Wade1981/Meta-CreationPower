package com.elr.gateway.service;

import com.elr.gateway.service.store.SessionStore;
import com.elr.gateway.utils.SensitiveDataMasker;
import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.annotation.JsonIgnore;
import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;

import java.time.LocalDateTime;
import java.util.UUID;

/**
 * 会话期令牌管理服务。
 *
 * <p>管理 CLI 与 API 的会话期令牌。自本版本起，会话状态<b>不再固化在进程内存中</b>，
 * 而是委托给可插拔的 {@link SessionStore}：单机默认走内存（行为与历史一致），
 * 集群部署时切换为 Redis，实现网关节点无状态化，避免 Nginx 轮询到不同节点时出现随机 401。</p>
 */
@Slf4j
@Service
public class SessionManager {

    private final SessionStore sessionStore;

    public SessionManager(SessionStore sessionStore) {
        this.sessionStore = sessionStore;
        log.info("会话存储已装配: mode={}", sessionStore.mode());
    }

    /**
     * 会话信息。
     *
     * <p>该对象需要被序列化到分布式缓存（集群模式），因此标注了 Jackson 注解并提供
     * 还原构造器。</p>
     */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class SessionInfo {
        private final String sessionToken;
        private final String adminId;
        private final String username;
        private final String role;
        private final LocalDateTime loginTime;
        private final LocalDateTime expireTime;
        private final String source;

        /**
         * 新建会话：自动生成令牌，过期时间为 15 天。
         */
        public SessionInfo(String adminId, String username, String role, String source) {
            this.sessionToken = UUID.randomUUID().toString().replace("-", "");
            this.adminId = adminId;
            this.username = username;
            this.role = role;
            this.loginTime = LocalDateTime.now();
            this.expireTime = loginTime.plusDays(15);
            this.source = source;
        }

        /**
         * 从存储还原会话（Redis 反序列化 / 集群共享）。
         */
        @JsonCreator
        public SessionInfo(@JsonProperty("sessionToken") String sessionToken,
                           @JsonProperty("adminId") String adminId,
                           @JsonProperty("username") String username,
                           @JsonProperty("role") String role,
                           @JsonProperty("loginTime") LocalDateTime loginTime,
                           @JsonProperty("expireTime") LocalDateTime expireTime,
                           @JsonProperty("source") String source) {
            this.sessionToken = sessionToken;
            this.adminId = adminId;
            this.username = username;
            this.role = role;
            this.loginTime = loginTime;
            this.expireTime = expireTime;
            this.source = source;
        }

        public String getSessionToken() {
            return sessionToken;
        }

        public String getAdminId() {
            return adminId;
        }

        public String getUsername() {
            return username;
        }

        public String getRole() {
            return role;
        }

        public LocalDateTime getLoginTime() {
            return loginTime;
        }

        public LocalDateTime getExpireTime() {
            return expireTime;
        }

        public String getSource() {
            return source;
        }

        /** 派生属性，不需要参与序列化。 */
        @JsonIgnore
        public boolean isExpired() {
            return expireTime == null || LocalDateTime.now().isAfter(expireTime);
        }
    }

    /**
     * 创建新会话。
     */
    public SessionInfo createSession(String adminId, String username, String role, String source) {
        SessionInfo session = new SessionInfo(adminId, username, role, source);
        sessionStore.save(session);
        // 令牌属于“拿到即可用”的凭据，日志中只记录不可逆指纹，避免日志泄露凭据
        log.info("创建会话: 用户={}, 管理员ID={}, 来源={}, 令牌指纹={}, 过期时间={}, store={}",
            username, adminId, source,
            SensitiveDataMasker.fingerprint(session.getSessionToken()), session.getExpireTime(),
            sessionStore.mode());
        return session;
    }

    /**
     * 验证会话令牌。
     */
    public SessionInfo validateSession(String sessionToken) {
        if (sessionToken == null || sessionToken.isEmpty()) {
            return null;
        }

        SessionInfo session = sessionStore.find(sessionToken);
        if (session == null) {
            log.warn("会话令牌无效或已过期: 指纹={}", SensitiveDataMasker.fingerprint(sessionToken));
            return null;
        }
        return session;
    }

    /**
     * 验证会话令牌，如果无效则抛出异常。
     */
    public SessionInfo requireValidSession(String sessionToken) {
        SessionInfo session = validateSession(sessionToken);
        if (session == null) {
            throw new RuntimeException("会话已失效，请重新登录");
        }
        return session;
    }

    /**
     * 销毁会话。
     */
    public void destroySession(String sessionToken) {
        SessionInfo session = sessionStore.find(sessionToken);
        if (session != null) {
            sessionStore.delete(sessionToken);
            log.info("销毁会话: 用户={}, 来源={}", session.getUsername(), session.getSource());
        } else {
            // 即使已过期也要清掉可能残留的索引
            sessionStore.delete(sessionToken);
        }
    }

    /**
     * 根据用户名检查是否存在有效会话。
     */
    public boolean hasSession(String username) {
        return sessionStore.existsByUsername(username);
    }

    /**
     * 根据用户名获取会话信息。
     */
    public SessionInfo getSessionByUsername(String username) {
        return sessionStore.findByUsername(username);
    }

    /**
     * 获取当前有效会话数（集群模式下为全局数量）。
     */
    public int getSessionCount() {
        return sessionStore.size();
    }

    /**
     * 清理过期会话及索引。
     */
    public void cleanupExpiredSessions() {
        sessionStore.cleanupExpired();
    }

    /**
     * 当前会话存储模式，便于状态接口与排障。
     */
    public String getStoreMode() {
        return sessionStore.mode();
    }
}
