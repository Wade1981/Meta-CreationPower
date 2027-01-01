package com.elr.dns.service;

import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.Gauge;
import io.micrometer.core.instrument.MeterRegistry;
import io.micrometer.core.instrument.Timer;
import org.springframework.stereotype.Component;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.TimeUnit;

/**
 * 第一关解析链路可观测指标。
 *
 * <p><b>为什么必须有：</b>就近调度最容易被做成黑盒——上线后没人知道「就近到底有没有生效」，
 * 只能靠用户投诉延迟。因此把「命中了哪一层」变成一等指标：</p>
 * <ul>
 *   <li>{@code elr.dns.resolve.total{tier}}：分层命中分布。若 {@code tier=1} 占比长期为 0，
 *       说明实例没有声明 region 或地域数据没加载；</li>
 *   <li>{@code elr.dns.resolve.fallback}：下发兜底地址的次数，<b>正常应恒为 0</b>；</li>
 *   <li>{@code elr.dns.geo.lookup{result}}：地域解析结果分布，用于判断数据覆盖率；</li>
 *   <li>{@code elr.dns.resolve.latency}：解析耗时分布（地域解析不能让解析变慢）。</li>
 * </ul>
 *
 * <p>计数器的标签取值是<b>有界枚举</b>（层号 0-3、解析结果 5 种），因此可以在构造时一次性
 * 预建并缓存引用，避免在解析热路径上反复做 meter 查找或产生无界标签基数。</p>
 */
@Component
public class DnsResolveMetrics {

    /** 地域解析成功。 */
    public static final String GEO_RESOLVED = "resolved";
    /** IP 合法但数据表中查不到。 */
    public static final String GEO_UNKNOWN = "unknown";
    /** 内网 / 回环 / 保留地址，无地域语义。 */
    public static final String GEO_PRIVATE = "private";
    /** 非法地址（IPv6、主机名、空值等）。 */
    public static final String GEO_INVALID = "invalid";
    /** 就近能力被配置关闭。 */
    public static final String GEO_DISABLED = "disabled";

    private static final String[] GEO_RESULTS = {
            GEO_RESOLVED, GEO_UNKNOWN, GEO_PRIVATE, GEO_INVALID, GEO_DISABLED};

    private final Counter[] tierCounters = new Counter[4];
    private final Counter fallbackCounter;
    private final Timer resolveTimer;
    private final Map<String, Counter> geoCounters = new LinkedHashMap<>();
    private final Counter geoCacheHit;
    private final Counter geoCacheMiss;

    private volatile int regionCacheSize;
    private volatile int instancesTotal;
    private volatile int instancesHealthy;

    public DnsResolveMetrics(MeterRegistry meterRegistry) {
        for (int tier = 0; tier < tierCounters.length; tier++) {
            tierCounters[tier] = Counter.builder("elr.dns.resolve.total")
                    .description("按命中层号统计的解析次数（0=兜底 1=同地域 2=同大区 3=全局）")
                    .tag("tier", String.valueOf(tier))
                    .register(meterRegistry);
        }
        fallbackCounter = Counter.builder("elr.dns.resolve.fallback")
                .description("无可用实例、下发兜底地址的次数（正常应恒为 0）")
                .register(meterRegistry);
        resolveTimer = Timer.builder("elr.dns.resolve.latency")
                .description("解析耗时（包含地域解析与调度）")
                .publishPercentiles(0.5, 0.95, 0.99)
                .register(meterRegistry);
        for (String result : GEO_RESULTS) {
            geoCounters.put(result, Counter.builder("elr.dns.geo.lookup")
                    .description("地域解析结果分布")
                    .tag("result", result)
                    .register(meterRegistry));
        }
        geoCacheHit = Counter.builder("elr.dns.geo.cache")
                .description("地域解析缓存命中 / 未命中")
                .tag("result", "hit")
                .register(meterRegistry);
        geoCacheMiss = Counter.builder("elr.dns.geo.cache")
                .description("地域解析缓存命中 / 未命中")
                .tag("result", "miss")
                .register(meterRegistry);

        Gauge.builder("elr.dns.geo.cache.entries", this, DnsResolveMetrics::regionCacheSize)
                .description("地域解析缓存条目数")
                .register(meterRegistry);
        Gauge.builder("elr.dns.instances.total", this, DnsResolveMetrics::instancesTotal)
                .description("已注册实例总数")
                .register(meterRegistry);
        Gauge.builder("elr.dns.instances.healthy", this, DnsResolveMetrics::instancesHealthy)
                .description("健康实例数")
                .register(meterRegistry);
    }

    /** 记录一次成功调度。 */
    public void onResolve(int tier, long elapsedNanos) {
        int index = (tier >= 0 && tier < tierCounters.length) ? tier : 3;
        tierCounters[index].increment();
        resolveTimer.record(elapsedNanos, TimeUnit.NANOSECONDS);
    }

    /** 记录一次兜底下发（无任何健康实例）。 */
    public void onFallback() {
        tierCounters[0].increment();
        fallbackCounter.increment();
    }

    /** 记录一次地域解析结果。 */
    public void onGeoLookup(String result) {
        Counter counter = geoCounters.get(result);
        if (counter != null) {
            counter.increment();
        }
    }

    /** 记录一次地域解析缓存命中 / 未命中。 */
    public void onGeoCache(boolean hit) {
        (hit ? geoCacheHit : geoCacheMiss).increment();
    }

    public void updateRegionCacheSize(int size) {
        this.regionCacheSize = size;
    }

    public void updateInstanceStats(int total, int healthy) {
        this.instancesTotal = total;
        this.instancesHealthy = healthy;
    }

    public long tierCount(int tier) {
        return (tier >= 0 && tier < tierCounters.length) ? (long) tierCounters[tier].count() : 0L;
    }

    public long fallbackCount() {
        return (long) fallbackCounter.count();
    }

    public long geoCount(String result) {
        Counter counter = geoCounters.get(result);
        return counter == null ? 0L : (long) counter.count();
    }

    public long geoCacheHitCount() {
        return (long) geoCacheHit.count();
    }

    public long geoCacheMissCount() {
        return (long) geoCacheMiss.count();
    }

    public int regionCacheSize() {
        return regionCacheSize;
    }

    public int instancesTotal() {
        return instancesTotal;
    }

    public int instancesHealthy() {
        return instancesHealthy;
    }
}
