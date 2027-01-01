package com.elr.dns.service.cache;

import com.elr.dns.service.DnsResolveMetrics;
import com.elr.dns.service.geo.GeoLocation;
import com.elr.dns.service.geo.GeoLocationResolver;
import com.elr.dns.service.geo.IpAddresses;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.util.Iterator;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * 客户端 IP -> 归属地 的解析与缓存。
 *
 * <p><b>缓存的边界（本项目最重要的一条缓存设计判断）：只缓存「IP -> 地域」，
 * 绝不缓存「域名 -> 最终实例」。</b></p>
 *
 * <p>缓存最终实例会同时破坏两件事：</p>
 * <ol>
 *   <li><b>平滑加权轮询失效</b>：一个 TTL 窗口内所有请求都会命中同一实例，权重形同虚设；</li>
 *   <li><b>故障摘除失效</b>：实例挂掉后被摘除，但缓存里仍留着它的地址，
 *       最长一个 TTL 内会继续把用户导到死节点上。</li>
 * </ol>
 *
 * <p>而「IP -> 地域」是稳定的客观事实，长 TTL 缓存没有任何副作用，还能把地域解析
 * （二分查找 + 可能的磁盘/内存开销）从每次解析中摘出去。</p>
 *
 * <p><b>负缓存：</b>解析不出地域（内网 / 数据缺失 / 非法地址）同样写入缓存，
 * 否则同一批无法解析的客户端会反复触发表查找。内网与非法地址在进入缓存前即被拦截，
 * 不占用缓存容量。</p>
 *
 * <p><b>淘汰策略：</b>近似 LRU。超限时先按 TTL 清理过期项，仍超限则按 {@link ConcurrentHashMap}
 * 的遍历顺序淘汰约 10%。这不是精确 LRU，但胜在<b>无锁、无额外链表、写路径开销恒定</b>，
 * 对于「键空间大、访问局部性强、偶尔过淘汰也无所谓」的场景是合适的取舍。</p>
 */
public class RegionLookupCache {

    private static final Logger log = LoggerFactory.getLogger(RegionLookupCache.class);

    /** 淘汰比例：仍超限时一次性淘汰的比例。 */
    private static final double EVICT_RATIO = 0.1D;

    private final GeoLocationResolver resolver;
    private final DnsResolveMetrics metrics;
    private final boolean enabled;
    private final int maxEntries;
    private final long ttlMillis;

    private final Map<String, CacheEntry> cache = new ConcurrentHashMap<>();

    public RegionLookupCache(GeoLocationResolver resolver,
                             DnsResolveMetrics metrics,
                             boolean enabled,
                             int maxEntries,
                             long ttlSeconds) {
        this.resolver = resolver;
        this.metrics = metrics;
        this.enabled = enabled;
        this.maxEntries = Math.max(1, maxEntries);
        this.ttlMillis = Math.max(1L, ttlSeconds) * 1000L;
    }

    /**
     * 解析客户端 IP 的归属地。
     *
     * @param rawClientIp {@code X-Forwarded-For} 原始值（可含多跳与端口）
     * @return 归属地；无法解析时返回 {@code null}（调用方据此退化为全局调度）
     */
    public GeoLocation resolve(String rawClientIp) {
        if (!enabled) {
            metrics.onGeoLookup(DnsResolveMetrics.GEO_DISABLED);
            return null;
        }

        long address = IpAddresses.parseIpv4(rawClientIp);
        if (address == IpAddresses.INVALID) {
            // IPv6 / 主机名 / 空值：直接判非法，不占缓存
            metrics.onGeoLookup(DnsResolveMetrics.GEO_INVALID);
            return null;
        }
        if (IpAddresses.isPrivateOrSpecial(address)) {
            // 内网 / 回环 / 保留地址没有地域语义，不占缓存
            metrics.onGeoLookup(DnsResolveMetrics.GEO_PRIVATE);
            return null;
        }

        // 用规范化后的点分十进制做键，避免 "1.2.3.4" / "1.2.3.4:80" / " 1.2.3.4" 产生多个键
        String key = IpAddresses.format(address);
        long now = System.currentTimeMillis();

        CacheEntry cached = cache.get(key);
        if (cached != null && cached.expireAtMs() > now) {
            metrics.onGeoCache(true);
            GeoLocation location = cached.location();
            metrics.onGeoLookup(location == null ? DnsResolveMetrics.GEO_UNKNOWN : DnsResolveMetrics.GEO_RESOLVED);
            return location;
        }
        metrics.onGeoCache(false);

        GeoLocation location = lookupSafely(key);
        put(key, new CacheEntry(location, now + ttlMillis), now);
        metrics.onGeoLookup(location == null ? DnsResolveMetrics.GEO_UNKNOWN : DnsResolveMetrics.GEO_RESOLVED);
        return location;
    }

    /** 清空缓存（数据源热加载后必须调用，否则旧结果会继续生效到 TTL 到期）。 */
    public void invalidate() {
        cache.clear();
        metrics.updateRegionCacheSize(0);
    }

    public int size() {
        return cache.size();
    }

    public boolean enabled() {
        return enabled;
    }

    public String resolverMode() {
        return resolver.mode();
    }

    public GeoLocationResolver resolver() {
        return resolver;
    }

    public long ttlMillis() {
        return ttlMillis;
    }

    /**
     * 兜住数据源的一切异常。
     *
     * <p>地域解析失败绝不能影响解析接口的可用性：宁可退化为全局调度，也不能返回 5xx。</p>
     */
    private GeoLocation lookupSafely(String ip) {
        try {
            return resolver.lookup(ip);
        } catch (Throwable t) {
            log.warn("地域解析异常，本次退化为全局调度: ip={}, cause={}", ip, t.getMessage());
            return null;
        }
    }

    private void put(String key, CacheEntry entry, long now) {
        if (cache.size() >= maxEntries) {
            evict(now);
        }
        cache.put(key, entry);
        metrics.updateRegionCacheSize(cache.size());
    }

    /**
     * 近似 LRU 淘汰：先按 TTL 清理过期项，仍超限则按遍历顺序淘汰约 10%。
     *
     * <p>多线程并发淘汰只会导致「多淘汰一些」，不会破坏正确性，因此无需加锁。</p>
     */
    private void evict(long now) {
        for (Iterator<Map.Entry<String, CacheEntry>> it = cache.entrySet().iterator(); it.hasNext(); ) {
            if (it.next().getValue().expireAtMs() <= now) {
                it.remove();
            }
        }
        if (cache.size() < maxEntries) {
            return;
        }
        int target = Math.max(1, (int) (cache.size() * EVICT_RATIO));
        Iterator<String> it = cache.keySet().iterator();
        while (target > 0 && it.hasNext()) {
            it.next();
            it.remove();
            target--;
        }
        log.debug("地域缓存超限，已淘汰至 {} 条（上限 {}）", cache.size(), maxEntries);
    }

    /** @param location 可为 {@code null}，表示「查不到」的负缓存 */
    private record CacheEntry(GeoLocation location, long expireAtMs) {
    }
}
