package com.elr.gateway.service;

import com.elr.gateway.entity.ApiKeyPrincipal;
import com.elr.gateway.persistence.DatabaseManager;
import com.elr.gateway.utils.SensitiveDataMasker;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

/**
 * API Key 认证与生命周期管理。
 *
 * <p><b>为什么需要它：</b>
 * ELR 网关的配置（路由 / 服务 / 环境 / 密钥）支持通过 API 下发。这类调用来自
 * 集群内其他节点、CI/CD 流水线或第三方系统，它们<b>没有交互式会话</b>。
 * 若只认 JWT / 会话令牌，机器调用会被鉴权层直接拦掉，配置接口形同不可用。</p>
 *
 * <p><b>凭证格式：</b>{@code <keyId>:<keySecret>}，通过 {@code X-API-Key} 头
 * 或 {@code Authorization: ApiKey <keyId>:<keySecret>} 传递。</p>
 *
 * <p><b>存储安全：</b>数据库 {@code key_secret} 列仅保存
 * {@code sha256:<salt>:<hash>} 形式的加盐摘要，明文密钥只在创建时返回一次；
 * 同时兼容历史明文行，便于平滑迁移。校验使用常量时间比较，避免时序侧信道。</p>
 *
 * <p><b>性能：</b>每条请求都查库在集群 + 远程 MySQL 场景下开销较大，
 * 这里用短 TTL 本地缓存（默认 30s）承接，密钥创建 / 停用 / 删除时主动失效，
 * 保证变更几乎即时生效。</p>
 */
@Slf4j
@Service
public class ApiKeyService {

    /** 加盐摘要前缀，用于区分历史明文行。 */
    private static final String HASH_PREFIX = "sha256:";

    private static final String CACHE_ALL = "*";

    private final SecureRandom secureRandom = new SecureRandom();

    /** keyId -> 数据库行（含摘要），带 TTL 的本地缓存。 */
    private final Map<String, CachedRow> rowCache = new ConcurrentHashMap<>();

    /**
     * 高并发改造：已认证身份的短 TTL 本地快速缓存。
     * key = 密钥指纹 + 客户端 IP，命中时跳过加盐摘要校验与 IP 白名单计算，
     * 仅用于内存快路径；未命中仍走原 authenticate() 慢路径，不引入任何阻塞。
     */
    private final Map<String, AuthCacheEntry> authCache = new ConcurrentHashMap<>();
    private static final int AUTH_CACHE_MAX_ENTRIES = 20_000;

    @Value("${gateway.security.api-key-auth.enabled:true}")
    private boolean enabled = true;

    /** 视为“管理权限”的权限标识，默认 * 表示全部。 */
    @Value("${gateway.security.api-key-auth.admin-permissions:*}")
    private String adminPermissionsConfig = CACHE_ALL;

    /** 具备管理权限时映射出的角色。 */
    @Value("${gateway.security.api-key-auth.admin-role:API_ADMIN}")
    private String adminRole = "API_ADMIN";

    /** 无管理权限时映射出的角色。 */
    @Value("${gateway.security.api-key-auth.client-role:API_CLIENT}")
    private String clientRole = "API_CLIENT";

    /** 本地缓存 TTL（秒），0 表示关闭缓存。 */
    @Value("${gateway.security.api-key-auth.cache-seconds:30}")
    private long cacheSeconds = 30L;

    /** 已认证身份快速缓存 TTL（秒），默认 5s，且不超过 rowCache TTL。 */
    @Value("${gateway.security.api-key-auth.auth-cache-seconds:5}")
    private long authCacheSeconds = 5L;

    public boolean isEnabled() {
        return enabled;
    }

    /**
     * 纯内存快路径：仅返回已认证身份缓存，未命中返回 null（由调用方走原鉴权流程）。
     * 不做任何 I/O、不访问数据库，可在 Reactor 事件循环线程安全调用。
     */
    public ApiKeyPrincipal peekAuthenticated(String rawKey, String clientIp) {
        if (!enabled || rawKey == null || rawKey.isBlank() || authCacheSeconds <= 0) {
            return null;
        }
        AuthCacheEntry entry = authCache.get(authCacheKey(rawKey, clientIp));
        return entry != null && entry.expiresAtMs() > System.currentTimeMillis()
                ? entry.principal() : null;
    }

    /** 在慢路径认证成功后写入快速缓存。 */
    public void rememberAuthenticated(String rawKey, String clientIp, ApiKeyPrincipal principal) {
        if (!enabled || rawKey == null || rawKey.isBlank() || principal == null || authCacheSeconds <= 0) {
            return;
        }
        long effectiveTtl = Math.min(authCacheSeconds, Math.max(1L, cacheSeconds));
        if (authCache.size() >= AUTH_CACHE_MAX_ENTRIES) {
            authCache.clear();
        }
        authCache.put(authCacheKey(rawKey, clientIp),
                new AuthCacheEntry(principal, System.currentTimeMillis() + effectiveTtl * 1000L));
    }

    private static String authCacheKey(String rawKey, String clientIp) {
        return SensitiveDataMasker.fingerprint(rawKey) + "@" + (clientIp == null ? "" : clientIp);
    }

    // ------------------------------------------------------------------
    // 认证
    // ------------------------------------------------------------------

    /**
     * 校验 API Key。
     *
     * @param rawKey   形如 {@code <keyId>:<keySecret>} 的原始密钥
     * @param clientIp 调用方 IP，用于 IP 白名单校验，可为 null
     * @return 认证通过返回身份信息，否则返回 {@code null}
     */
    public ApiKeyPrincipal authenticate(String rawKey, String clientIp) {
        if (!enabled || rawKey == null || rawKey.isBlank()) {
            return null;
        }

        ParsedKey parsed = parse(rawKey);
        if (parsed == null) {
            log.warn("API Key 格式非法: 指纹={}", SensitiveDataMasker.fingerprint(rawKey));
            return null;
        }

        ApiKeyRow row = loadRowCached(parsed.keyId());
        if (row == null) {
            log.warn("API Key 不存在: keyId={}", parsed.keyId());
            return null;
        }
        if (row.status() != 1) {
            log.warn("API Key 已被停用: keyId={}", parsed.keyId());
            return null;
        }
        if (row.expiresAt() != null && row.expiresAt().toLocalDateTime().isBefore(LocalDateTime.now())) {
            log.warn("API Key 已过期: keyId={}, expiresAt={}", parsed.keyId(), row.expiresAt());
            return null;
        }
        if (!isClientAllowed(row.ipWhitelist(), clientIp)) {
            log.warn("API Key 调用来源不在白名单: keyId={}, clientIp={}", parsed.keyId(), clientIp);
            return null;
        }
        if (!verifySecret(parsed.secret(), row.keySecretStored())) {
            log.warn("API Key 密钥不匹配: keyId={}", parsed.keyId());
            return null;
        }

        Set<String> permissions = parsePermissions(row.permissions());
        boolean admin = isAdmin(permissions);
        String role = admin ? normalizeRole(adminRole, "API_ADMIN") : normalizeRole(clientRole, "API_CLIENT");

        log.debug("API Key 认证通过: keyId={}, service={}, admin={}", row.keyId(), row.serviceName(), admin);

        return new ApiKeyPrincipal(
                row.keyId(), row.keyName(), row.serviceName(), row.clientType(),
                permissions, role, admin);
    }

    // ------------------------------------------------------------------
    // 生命周期管理（供配置 API 调用）
    // ------------------------------------------------------------------

    /**
     * 创建密钥，返回的明文密钥仅此一次可见。
     */
    public CreatedKey createKey(String keyName, String serviceName, String clientType,
                                String permissions, String ipWhitelist, Integer rateLimit,
                                LocalDateTime expiresAt, String creator) {
        if (keyName == null || keyName.isBlank()) {
            throw new IllegalArgumentException("keyName 不能为空");
        }
        String keyId = "elk_" + randomHex(8);
        String secret = randomHex(24);
        String stored = hashSecret(secret);

        String sql = "INSERT INTO gateway_api_keys "
                + "(key_id, key_secret, key_name, service_name, client_type, permissions, ip_whitelist, "
                + "rate_limit, status, expires_at, created_at, updated_at) "
                + "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)";
        try {
            DatabaseManager.executeUpdate(sql,
                    keyId,
                    stored,
                    keyName,
                    serviceName,
                    clientType == null || clientType.isBlank() ? "service" : clientType,
                    permissions == null || permissions.isBlank() ? clientRole : permissions,
                    ipWhitelist,
                    rateLimit == null ? 100 : rateLimit,
                    1,
                    expiresAt == null ? null : Timestamp.valueOf(expiresAt),
                    Timestamp.valueOf(LocalDateTime.now()),
                    Timestamp.valueOf(LocalDateTime.now()));
        } catch (SQLException e) {
            log.error("创建 API Key 失败: {}", e.getMessage());
            throw new IllegalStateException("创建 API Key 失败: " + e.getMessage(), e);
        }

        evict(keyId);
        log.info("API Key 创建成功: keyId={}, name={}, service={}, creator={}, 密钥指纹={}",
                keyId, keyName, serviceName, creator, SensitiveDataMasker.fingerprint(keyId + ":" + secret));
        // 明文密钥仅在此处返回一次，不落日志
        return new CreatedKey(keyId, keyId + ":" + secret, keyName);
    }

    public List<ApiKeyView> listKeys() {
        List<ApiKeyView> result = new ArrayList<>();
        String sql = "SELECT key_id, key_name, service_name, client_type, permissions, ip_whitelist, "
                + "rate_limit, status, expires_at, last_used_at, use_count FROM gateway_api_keys ORDER BY id";
        try {
            ResultSet rs = DatabaseManager.executeQuery(sql);
            while (rs.next()) {
                result.add(new ApiKeyView(
                        rs.getString("key_id"),
                        rs.getString("key_name"),
                        rs.getString("service_name"),
                        rs.getString("client_type"),
                        rs.getString("permissions"),
                        rs.getString("ip_whitelist"),
                        rs.getInt("rate_limit"),
                        rs.getInt("status"),
                        toLocalDateTime(rs.getTimestamp("expires_at")),
                        toLocalDateTime(rs.getTimestamp("last_used_at")),
                        rs.getLong("use_count")));
            }
            rs.close();
        } catch (SQLException e) {
            log.error("查询 API Key 列表失败: {}", e.getMessage());
        }
        return result;
    }

    public boolean updateStatus(String keyId, boolean active) {
        try {
            int affected = DatabaseManager.executeUpdate(
                    "UPDATE gateway_api_keys SET status = ?, updated_at = ? WHERE key_id = ?",
                    active ? 1 : 0, Timestamp.valueOf(LocalDateTime.now()), keyId);
            evict(keyId);
            return affected > 0;
        } catch (SQLException e) {
            log.error("更新 API Key 状态失败: {}", e.getMessage());
            return false;
        }
    }

    public boolean deleteKey(String keyId) {
        try {
            int affected = DatabaseManager.executeUpdate("DELETE FROM gateway_api_keys WHERE key_id = ?", keyId);
            evict(keyId);
            return affected > 0;
        } catch (SQLException e) {
            log.error("删除 API Key 失败: {}", e.getMessage());
            return false;
        }
    }

    // ------------------------------------------------------------------
    // 内部实现
    // ------------------------------------------------------------------

    private ApiKeyRow loadRowCached(String keyId) {
        long now = System.currentTimeMillis();
        CachedRow cached = rowCache.get(keyId);
        if (cached != null && cached.expireAtMillis() > now) {
            return cached.row();
        }

        ApiKeyRow row = loadRow(keyId);
        if (cacheSeconds > 0) {
            // 缓存空结果（负缓存），避免不存在的 keyId 反复打库
            rowCache.put(keyId, new CachedRow(row, now + cacheSeconds * 1000L));
        }
        if (row != null) {
            // 仅在真正命中数据库时更新使用统计，避免每请求一次写库
            touch(keyId);
        }
        return row;
    }

    private ApiKeyRow loadRow(String keyId) {
        String sql = "SELECT key_id, key_secret, key_name, service_name, client_type, permissions, "
                + "ip_whitelist, status, expires_at FROM gateway_api_keys WHERE key_id = ?";
        try {
            ResultSet rs = DatabaseManager.executeQuery(sql, keyId);
            if (rs.next()) {
                ApiKeyRow row = new ApiKeyRow(
                        rs.getString("key_id"),
                        rs.getString("key_secret"),
                        rs.getString("key_name"),
                        rs.getString("service_name"),
                        rs.getString("client_type"),
                        rs.getString("permissions"),
                        rs.getString("ip_whitelist"),
                        rs.getInt("status"),
                        safeTimestamp(rs, "expires_at"));
                rs.close();
                return row;
            }
            rs.close();
        } catch (SQLException e) {
            log.error("查询 API Key 失败: {}", e.getMessage());
        }
        return null;
    }

    private void touch(String keyId) {
        try {
            DatabaseManager.executeUpdate(
                    "UPDATE gateway_api_keys SET last_used_at = ?, use_count = COALESCE(use_count, 0) + 1 WHERE key_id = ?",
                    Timestamp.valueOf(LocalDateTime.now()), keyId);
        } catch (SQLException e) {
            log.debug("更新 API Key 使用统计失败: {}", e.getMessage());
        }
    }

    public void evict(String keyId) {
        if (keyId != null) {
            rowCache.remove(keyId);
        }
        authCache.clear();
    }

    /** 解析 {@code keyId:secret}。 */
    private static ParsedKey parse(String rawKey) {
        String trimmed = rawKey.trim();
        // 兼容 Authorization: ApiKey xxx / Bearer xxx 前缀被上层透传的情况
        int idx = trimmed.indexOf(':');
        if (idx <= 0 || idx == trimmed.length() - 1) {
            return null;
        }
        return new ParsedKey(trimmed.substring(0, idx).trim(), trimmed.substring(idx + 1).trim());
    }

    private static boolean verifySecret(String presented, String stored) {
        if (presented == null || stored == null) {
            return false;
        }
        if (stored.startsWith(HASH_PREFIX)) {
            String[] parts = stored.split(":", 3);
            if (parts.length != 3) {
                return false;
            }
            String expected = sha256Hex(parts[1] + ":" + presented);
            return MessageDigest.isEqual(
                    expected.getBytes(StandardCharsets.UTF_8),
                    parts[2].getBytes(StandardCharsets.UTF_8));
        }
        // 历史明文行：常量时间比较
        return MessageDigest.isEqual(
                presented.getBytes(StandardCharsets.UTF_8),
                stored.getBytes(StandardCharsets.UTF_8));
    }

    private static String hashSecret(String secret) {
        String salt = randomHexStatic(8);
        return HASH_PREFIX + salt + ":" + sha256Hex(salt + ":" + secret);
    }

    private static String sha256Hex(String value) {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            return HexFormat.of().formatHex(digest.digest(value.getBytes(StandardCharsets.UTF_8)));
        } catch (Exception e) {
            throw new IllegalStateException("SHA-256 不可用", e);
        }
    }

    private String randomHex(int bytes) {
        byte[] buf = new byte[bytes];
        secureRandom.nextBytes(buf);
        return HexFormat.of().formatHex(buf);
    }

    private static String randomHexStatic(int bytes) {
        byte[] buf = new byte[bytes];
        new SecureRandom().nextBytes(buf);
        return HexFormat.of().formatHex(buf);
    }

    private boolean isAdmin(Set<String> permissions) {
        if (permissions == null || permissions.isEmpty()) {
            return false;
        }
        if (permissions.contains(CACHE_ALL)) {
            return true;
        }
        for (String configured : adminPermissionsConfig.split(",")) {
            String p = configured.trim();
            if (!p.isEmpty() && permissions.contains(p)) {
                return true;
            }
        }
        return false;
    }

    private static String normalizeRole(String role, String fallback) {
        return (role == null || role.isBlank()) ? fallback : role.trim().toUpperCase();
    }

    /** 容忍逗号分隔、JSON 数组两种写法。 */
    private static Set<String> parsePermissions(String raw) {
        Set<String> result = new LinkedHashSet<>();
        if (raw == null || raw.isBlank()) {
            return result;
        }
        String cleaned = raw.replace("[", "").replace("]", "").replace("\"", "");
        for (String part : cleaned.split(",")) {
            String p = part.trim();
            if (!p.isEmpty()) {
                result.add(p);
            }
        }
        return result;
    }

    private static boolean isClientAllowed(String ipWhitelist, String clientIp) {
        if (ipWhitelist == null || ipWhitelist.isBlank()) {
            return true;
        }
        if (clientIp == null || clientIp.isBlank()) {
            // 配置了白名单但拿不到来源 IP：保守拒绝
            return false;
        }
        String ip = clientIp.startsWith("/") ? clientIp.substring(1) : clientIp;
        for (String entry : ipWhitelist.split(",")) {
            String pattern = entry.trim();
            if (pattern.isEmpty()) {
                continue;
            }
            if (CACHE_ALL.equals(pattern) || pattern.equals(ip)) {
                return true;
            }
            if (pattern.endsWith("*") && ip.startsWith(pattern.substring(0, pattern.length() - 1))) {
                return true;
            }
        }
        return false;
    }

    private static Timestamp safeTimestamp(ResultSet rs, String column) {
        try {
            return rs.getTimestamp(column);
        } catch (SQLException e) {
            return null;
        }
    }

    private static LocalDateTime toLocalDateTime(Timestamp ts) {
        return ts == null ? null : ts.toLocalDateTime();
    }

    /** 解析后的原始密钥。 */
    private record ParsedKey(String keyId, String secret) {
    }

    /** 数据库中的密钥行（含加盐摘要，不落日志）。 */
    private record ApiKeyRow(String keyId, String keySecretStored, String keyName, String serviceName,
                             String clientType, String permissions, String ipWhitelist,
                             int status, Timestamp expiresAt) {
    }

    private record CachedRow(ApiKeyRow row, long expireAtMillis) {
    }

    private record AuthCacheEntry(ApiKeyPrincipal principal, long expiresAtMs) {
    }

    /** 创建结果：明文密钥仅返回一次。 */
    public record CreatedKey(String keyId, String rawKey, String keyName) {
    }

    /** 列表视图：绝不包含密钥本身。 */
    public record ApiKeyView(String keyId, String keyName, String serviceName, String clientType,
                             String permissions, String ipWhitelist, int rateLimit, int status,
                             LocalDateTime expiresAt, LocalDateTime lastUsedAt, long useCount) {
    }
}
