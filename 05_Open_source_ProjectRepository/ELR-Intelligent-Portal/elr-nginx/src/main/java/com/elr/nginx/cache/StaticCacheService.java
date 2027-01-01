package com.elr.nginx.cache;

import com.elr.nginx.config.ElrNginxProperties;
import org.springframework.http.HttpHeaders;
import org.springframework.http.server.reactive.ServerHttpRequest;
import org.springframework.stereotype.Component;

import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicLong;

/**
 * 【缓存模块】静态资源内存缓存（近似 LRU + TTL + ETag/304）。
 *
 * <p>只缓存满足全部条件的响应：</p>
 * <ol>
 *   <li>请求方法为 GET；</li>
 *   <li>路径后缀在配置白名单内（js/css/图片/字体等）；</li>
 *   <li>上游返回 200；</li>
 *   <li>响应体不超过 {@code max-entry-bytes}（避免大文件挤占内存）。</li>
 * </ol>
 *
 * <p><b>双约束淘汰：</b>条目数与总字节数都有上限——只限条目数会让"很多大文件"打爆内存，
 * 只限字节数会让"很多小文件"拖慢查找。两个都要有。</p>
 *
 * <p><b>ETag：</b>基于响应体内容计算强 ETag，客户端带 {@code If-None-Match} 命中时直接回 304，
 * 连响应体都不用发，这是静态资源最重要的性能优化。</p>
 *
 * <p><b>高并发改造：</b>原实现所有读请求都要抢同一把 {@code synchronized(entries)} 锁，
 * 在事件循环线程上串行化。现改为 {@link ConcurrentHashMap} 读路径完全无锁，
 * 仅写入/淘汰使用独立写锁；LRU 以 lastAccess 时间戳做近似淘汰，保持双约束内存上界。</p>
 */
@Component
public class StaticCacheService {

    /** 缓存条目（不可变）。 */
    public record Entry(byte[] body, String etag, String contentType, long contentEncodingAwareSize,
                        long expiresAtMs) {
        public boolean expired(long nowMs) {
            return nowMs > expiresAtMs;
        }
    }

    private final ElrNginxProperties properties;
    private final ConcurrentHashMap<String, Entry> entries = new ConcurrentHashMap<>();
    private final ConcurrentHashMap<String, Long> lastAccess = new ConcurrentHashMap<>();
    private final Object writeLock = new Object();

    private final AtomicLong hits = new AtomicLong();
    private final AtomicLong misses = new AtomicLong();
    private final AtomicLong puts = new AtomicLong();
    private final AtomicLong evictions = new AtomicLong();
    private final AtomicLong notModified = new AtomicLong();
    private final AtomicLong totalBytes = new AtomicLong();

    public StaticCacheService(ElrNginxProperties properties) {
        this.properties = properties;
    }

    // ==================================================================
    // 判定
    // ==================================================================

    /** 该请求/响应组合是否适合缓存。 */
    public boolean cacheableRequest(ServerHttpRequest request) {
        if (!properties.getCache().isEnabled()) {
            return false;
        }
        if (!"GET".equalsIgnoreCase(request.getMethod().name())) {
            return false;
        }
        // 带 Authorization 的请求不缓存：响应可能因人而异，缓存会造成越权数据串号
        if (request.getHeaders().getFirst(HttpHeaders.AUTHORIZATION) != null) {
            return false;
        }
        String path = request.getPath().value();
        String lower = path.toLowerCase(Locale.ROOT);
        for (String ext : properties.getCache().getExtensions()) {
            if (lower.endsWith(ext.toLowerCase(Locale.ROOT))) {
                return true;
            }
        }
        return false;
    }

    public boolean cacheableResponse(int status, int bodyLength) {
        return status == 200 && bodyLength > 0 && bodyLength <= properties.getCache().getMaxEntryBytes();
    }

    public String buildKey(ServerHttpRequest request) {
        String path = request.getPath().value();
        String query = request.getURI().getRawQuery();
        return query == null || query.isEmpty() ? path : path + "?" + query;
    }

    // ==================================================================
    // 读写（读路径完全无锁）
    // ==================================================================

    /** 读取；过期即移除并计入未命中。 */
    public Entry get(String key) {
        if (!properties.getCache().isEnabled()) {
            return null;
        }
        long now = System.currentTimeMillis();
        Entry entry = entries.get(key);
        if (entry == null) {
            misses.incrementAndGet();
            return null;
        }
        if (entry.expired(now)) {
            synchronized (writeLock) {
                if (entries.remove(key, entry)) {
                    totalBytes.addAndGet(-entry.body().length);
                    lastAccess.remove(key);
                }
            }
            misses.incrementAndGet();
            return null;
        }
        lastAccess.put(key, now);
        hits.incrementAndGet();
        return entry;
    }

    /** 写入（带双约束淘汰）。 */
    public void put(String key, String contentType, byte[] body) {
        if (!properties.getCache().isEnabled() || !cacheableResponse(200, body.length)) {
            return;
        }
        long ttlMillis = Math.max(1L, properties.getCache().getTtlSeconds()) * 1000L;
        Entry entry = new Entry(body, etagOf(body), contentType, body.length,
                System.currentTimeMillis() + ttlMillis);
        synchronized (writeLock) {
            Entry previous = entries.put(key, entry);
            lastAccess.put(key, System.currentTimeMillis());
            if (previous != null) {
                totalBytes.addAndGet(-previous.body().length);
            }
            totalBytes.addAndGet(body.length);
            // 条目数上限淘汰
            int maxEntries = properties.getCache().getMaxEntries();
            while (entries.size() > maxEntries && !entries.isEmpty()) {
                String oldest = eldestKey();
                if (oldest == null) {
                    break;
                }
                evict(oldest);
            }
            // 字节上限淘汰：从最久未访问的开始丢
            long maxTotal = properties.getCache().getMaxTotalBytes();
            while (totalBytes.get() > maxTotal && !entries.isEmpty()) {
                String oldest = eldestKey();
                if (oldest == null) {
                    break;
                }
                evict(oldest);
            }
        }
        puts.incrementAndGet();
    }

    /** ETag 是否命中（用于回 304）。 */
    public boolean etagMatches(ServerHttpRequest request, Entry entry) {
        String ifNoneMatch = request.getHeaders().getFirst(HttpHeaders.IF_NONE_MATCH);
        if (ifNoneMatch == null || ifNoneMatch.isBlank()) {
            return false;
        }
        String value = ifNoneMatch.trim();
        if ("*".equals(value)) {
            return true;
        }
        // 可能是逗号分隔的多个 ETag
        for (String candidate : value.split(",")) {
            String trimmed = candidate.trim();
            if (trimmed.startsWith("W/")) {
                trimmed = trimmed.substring(2).trim();
            }
            if (entry.etag().equals(trimmed)) {
                notModified.incrementAndGet();
                return true;
            }
        }
        return false;
    }

    public void clear() {
        synchronized (writeLock) {
            entries.clear();
            lastAccess.clear();
            totalBytes.set(0);
        }
    }

    public Map<String, Object> stats() {
        return Map.of(
                "enabled", properties.getCache().isEnabled(),
                "entries", entries.size(),
                "bytes", totalBytes.get(),
                "hits", hits.get(),
                "misses", misses.get(),
                "puts", puts.get(),
                "evictions", evictions.get(),
                "notModified", notModified.get(),
                "maxEntries", properties.getCache().getMaxEntries(),
                "maxTotalBytes", properties.getCache().getMaxTotalBytes());
    }

    // ==================================================================
    // 内部工具（调用方须持有 writeLock）
    // ==================================================================

    private String eldestKey() {
        String key = null;
        long oldest = Long.MAX_VALUE;
        for (Map.Entry<String, Long> candidate : lastAccess.entrySet()) {
            long stamp = candidate.getValue();
            if (stamp < oldest) {
                oldest = stamp;
                key = candidate.getKey();
            }
        }
        if (key == null) {
            for (String candidate : entries.keySet()) {
                key = candidate;
                break;
            }
        }
        return key;
    }

    private void evict(String key) {
        Entry removed = entries.remove(key);
        lastAccess.remove(key);
        if (removed != null) {
            totalBytes.addAndGet(-removed.body().length);
            evictions.incrementAndGet();
        }
    }

    private static String etagOf(byte[] body) {
        try {
            MessageDigest digest = MessageDigest.getInstance("MD5");
            byte[] hash = digest.digest(body);
            StringBuilder sb = new StringBuilder(2 + hash.length * 2);
            sb.append('"');
            for (byte b : hash) {
                sb.append(Character.forDigit((b >> 4) & 0xF, 16));
                sb.append(Character.forDigit(b & 0xF, 16));
            }
            sb.append('"');
            return sb.toString();
        } catch (NoSuchAlgorithmException e) {
            // 理论上不会发生（MD5 是所有 JDK 的必备算法）
            return "\"" + body.length + "\"";
        }
    }

    /** 内容类型兜底。 */
    public static String defaultContentType(String contentType) {
        return contentType == null ? "application/octet-stream" : contentType;
    }
}
