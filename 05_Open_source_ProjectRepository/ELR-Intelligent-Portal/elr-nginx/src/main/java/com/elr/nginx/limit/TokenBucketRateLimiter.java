package com.elr.nginx.limit;

import com.elr.nginx.config.ElrNginxProperties;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.AtomicReference;

/**
 * 令牌桶限流（按真实客户端 IP）。
 *
 * <p><b>为什么用令牌桶而不是固定窗口：</b>固定窗口在窗口切换瞬间允许 2 倍突发
 * （前一窗口末尾 + 后一窗口开头），对登录接口这种"必须严格"的场景很危险。
 * 令牌桶以恒定速率补充令牌，天然平滑，且 {@code burst} 能精确表达"允许多大突发"。</p>
 *
 * <p><b>内存安全：</b>限流表必须有容量上限——否则攻击者用海量伪造 IP 打表就能把内存撑爆。
 * 这里以 lastAccess 时间戳做近似 LRU 淘汰，保持内存上界。</p>
 *
 * <p><b>单机语义：</b>本限流是**单节点**计数。多节点精确全局限流需要接入
 * elr-coordinator（自研协调服务），属规划项（见设计文档 §12-R4）。</p>
 *
 * <p><b>高并发改造：</b>原实现用全局 synchronizedMap + 每 IP synchronized(bucket)，
 * 每请求都要在事件循环线程上抢锁。现改为 {@link ConcurrentHashMap} + 每桶不可变状态
 * {@link AtomicReference} CAS 循环，读改令牌完全无锁，且严格保持令牌桶语义。</p>
 */
@Component
public class TokenBucketRateLimiter {

    private record TokenState(double tokens, long lastRefillMs) {
    }

    private static final class Bucket {
        private final AtomicReference<TokenState> state;
        private final AtomicLong lastAccessMs = new AtomicLong();

        private Bucket(int capacity, long nowMs) {
            // 新 IP 以满桶起步：正常用户首请求不该被误伤
            this.state = new AtomicReference<>(new TokenState(capacity, nowMs));
            this.lastAccessMs.set(nowMs);
        }
    }

    private final ConcurrentHashMap<String, Bucket> buckets = new ConcurrentHashMap<>();
    private final Map<String, ElrNginxProperties.Limits.StrictPath> strictPaths;
    private final int maxTracked;
    private final AtomicBoolean evicting = new AtomicBoolean();

    private final AtomicLong allowed = new AtomicLong();
    private final AtomicLong rejected = new AtomicLong();
    private final AtomicLong evicted = new AtomicLong();

    public TokenBucketRateLimiter(ElrNginxProperties properties) {
        this.maxTracked = Math.max(1024, properties.getLimits().getRate().getMaxTrackedIps());

        Map<String, ElrNginxProperties.Limits.StrictPath> map = new LinkedHashMap<>();
        for (ElrNginxProperties.Limits.StrictPath sp : properties.getLimits().getRate().getStrictPaths()) {
            if (sp.getPath() != null && !sp.getPath().isBlank()) {
                map.put(sp.getPath(), sp);
            }
        }
        this.strictPaths = Map.copyOf(map);
    }

    /**
     * 尝试取一个令牌。
     *
     * @param key   限流键（IP，或 IP + 严格路径）
     * @param rps   每秒补充令牌数，&lt;=0 表示不限流
     * @param burst 桶容量（允许的突发达额）
     * @return true 允许通过
     */
    public boolean tryAcquire(String key, int rps, int burst) {
        if (rps <= 0) {
            return true;
        }
        int capacity = Math.max(1, burst);
        long now = System.currentTimeMillis();
        Bucket bucket = buckets.computeIfAbsent(key, k -> new Bucket(capacity, now));
        bucket.lastAccessMs.set(now);

        for (;;) {
            TokenState current = bucket.state.get();
            long elapsed = now - current.lastRefillMs();
            double tokens = current.tokens();
            long stamp = current.lastRefillMs();
            if (elapsed > 0) {
                tokens = Math.min(capacity, tokens + (double) elapsed * rps / 1000.0);
                stamp = now;
            }
            boolean granted = tokens >= 1.0;
            TokenState next = new TokenState(granted ? tokens - 1.0 : tokens, stamp);
            if (bucket.state.compareAndSet(current, next)) {
                (granted ? allowed : rejected).incrementAndGet();
                if (buckets.size() > maxTracked) {
                    evictIfNeeded();
                }
                return granted;
            }
        }
    }

    /** 精确匹配的严格限流路径（登录/注册等）。 */
    public ElrNginxProperties.Limits.StrictPath matchStrictPath(String path) {
        if (path == null || strictPaths.isEmpty()) {
            return null;
        }
        return strictPaths.get(path);
    }

    public Map<String, Object> stats() {
        return Map.of(
                "trackedKeys", buckets.size(),
                "allowed", allowed.get(),
                "rejected", rejected.get(),
                "evicted", evicted.get(),
                "strictPaths", strictPaths.keySet());
    }

    /** 近似 LRU：仅在超过容量上限时批量淘汰最久未访问的键，避免每请求排序。 */
    private void evictIfNeeded() {
        if (!evicting.compareAndSet(false, true)) {
            return;
        }
        try {
            int excess = buckets.size() - maxTracked;
            if (excess <= 0) {
                return;
            }
            List<Map.Entry<String, Bucket>> candidates = new ArrayList<>(buckets.entrySet());
            candidates.sort(Comparator.comparingLong(e -> e.getValue().lastAccessMs.get()));
            int count = Math.min(candidates.size(), Math.max(excess, maxTracked / 20));
            for (int i = 0; i < count; i++) {
                Map.Entry<String, Bucket> candidate = candidates.get(i);
                if (buckets.remove(candidate.getKey(), candidate.getValue())) {
                    evicted.incrementAndGet();
                }
            }
        } finally {
            evicting.set(false);
        }
    }
}
