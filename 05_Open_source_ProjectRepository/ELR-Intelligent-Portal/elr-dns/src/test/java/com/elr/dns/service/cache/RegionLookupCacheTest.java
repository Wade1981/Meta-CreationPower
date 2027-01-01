package com.elr.dns.service.cache;

import com.elr.dns.service.DnsResolveMetrics;
import com.elr.dns.service.geo.GeoLocation;
import com.elr.dns.service.geo.GeoLocationResolver;
import io.micrometer.core.instrument.simple.SimpleMeterRegistry;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.atomic.AtomicInteger;

import static org.assertj.core.api.Assertions.assertThat;

@DisplayName("客户端 IP 归属地解析缓存")
class RegionLookupCacheTest {

    /** 可控的桩数据源，用于区分「真正查表」与「命中缓存」。 */
    private static final class StubResolver implements GeoLocationResolver {
        private final Map<String, GeoLocation> data = new HashMap<>();
        private final AtomicInteger lookupCalls = new AtomicInteger();
        private boolean fail;

        StubResolver put(String ip, String region, String area) {
            data.put(ip, new GeoLocation(region, area, "stub"));
            return this;
        }

        @Override
        public GeoLocation lookup(String ipAddress) {
            lookupCalls.incrementAndGet();
            if (fail) {
                throw new IllegalStateException("数据源故障");
            }
            return data.get(ipAddress);
        }

        @Override
        public String mode() {
            return "stub";
        }
    }

    private static RegionLookupCache cache(StubResolver resolver, DnsResolveMetrics metrics,
                                           boolean enabled, int maxEntries) {
        return new RegionLookupCache(resolver, metrics, enabled, maxEntries, 3600);
    }

    @Test
    @DisplayName("同一客户端 IP 的第二次解析必须命中缓存，不再查表")
    void shouldCacheLookupResult() {
        StubResolver resolver = new StubResolver().put("1.0.2.1", "CN-FJ", "CN-EAST");
        DnsResolveMetrics metrics = new DnsResolveMetrics(new SimpleMeterRegistry());
        RegionLookupCache cache = cache(resolver, metrics, true, 1000);

        assertThat(cache.resolve("1.0.2.1").region()).isEqualTo("CN-FJ");
        assertThat(cache.resolve("1.0.2.1").region()).isEqualTo("CN-FJ");
        assertThat(cache.resolve("1.0.2.1").region()).isEqualTo("CN-FJ");

        assertThat(resolver.lookupCalls).hasValue(1);
        assertThat(metrics.geoCacheHitCount()).isEqualTo(2);
        assertThat(metrics.geoCacheMissCount()).isEqualTo(1);
    }

    @Test
    @DisplayName("不同写法（端口 / 多跳 / 空白）必须收敛到同一个缓存键")
    void shouldNormalizeCacheKey() {
        StubResolver resolver = new StubResolver().put("1.0.2.1", "CN-FJ", "CN-EAST");
        DnsResolveMetrics metrics = new DnsResolveMetrics(new SimpleMeterRegistry());
        RegionLookupCache cache = cache(resolver, metrics, true, 1000);

        cache.resolve("1.0.2.1");
        cache.resolve("1.0.2.1:8080");
        cache.resolve("1.0.2.1, 5.6.7.8");
        cache.resolve("  1.0.2.1  ");

        assertThat(resolver.lookupCalls).hasValue(1);
        assertThat(cache.size()).isEqualTo(1);
    }

    @Test
    @DisplayName("查不到地域的 IP 也必须负缓存，避免反复查表")
    void shouldNegativelyCacheUnknownIp() {
        StubResolver resolver = new StubResolver();
        DnsResolveMetrics metrics = new DnsResolveMetrics(new SimpleMeterRegistry());
        RegionLookupCache cache = cache(resolver, metrics, true, 1000);

        assertThat(cache.resolve("8.8.8.8")).isNull();
        assertThat(cache.resolve("8.8.8.8")).isNull();

        assertThat(resolver.lookupCalls).hasValue(1);
        assertThat(cache.size()).isEqualTo(1);
        assertThat(metrics.geoCount(DnsResolveMetrics.GEO_UNKNOWN)).isEqualTo(2);
    }

    @Test
    @DisplayName("内网与非法地址必须直接拦截，不占用缓存也不查表")
    void shouldRejectPrivateAndInvalidWithoutCaching() {
        StubResolver resolver = new StubResolver();
        DnsResolveMetrics metrics = new DnsResolveMetrics(new SimpleMeterRegistry());
        RegionLookupCache cache = cache(resolver, metrics, true, 1000);

        assertThat(cache.resolve("10.1.2.3")).isNull();
        assertThat(cache.resolve("127.0.0.1")).isNull();
        assertThat(cache.resolve("192.168.1.1")).isNull();
        assertThat(cache.resolve("2001:db8::1")).isNull();
        assertThat(cache.resolve("not-an-ip")).isNull();
        assertThat(cache.resolve(null)).isNull();

        assertThat(resolver.lookupCalls).hasValue(0);
        assertThat(cache.size()).isZero();
        assertThat(metrics.geoCount(DnsResolveMetrics.GEO_PRIVATE)).isEqualTo(3);
        assertThat(metrics.geoCount(DnsResolveMetrics.GEO_INVALID)).isEqualTo(3);
    }

    @Test
    @DisplayName("功能关闭时应直接返回未解析，且不查表")
    void shouldReturnNullWhenDisabled() {
        StubResolver resolver = new StubResolver().put("1.0.2.1", "CN-FJ", "CN-EAST");
        DnsResolveMetrics metrics = new DnsResolveMetrics(new SimpleMeterRegistry());
        RegionLookupCache cache = cache(resolver, metrics, false, 1000);

        assertThat(cache.resolve("1.0.2.1")).isNull();
        assertThat(resolver.lookupCalls).hasValue(0);
        assertThat(metrics.geoCount(DnsResolveMetrics.GEO_DISABLED)).isEqualTo(1);
    }

    @Test
    @DisplayName("数据源抛异常时必须降级为未解析，绝不能把异常抛到解析链路上")
    void shouldSwallowResolverFailure() {
        StubResolver resolver = new StubResolver();
        resolver.fail = true;
        DnsResolveMetrics metrics = new DnsResolveMetrics(new SimpleMeterRegistry());
        RegionLookupCache cache = cache(resolver, metrics, true, 1000);

        assertThat(cache.resolve("1.0.2.1")).isNull();
        assertThat(metrics.geoCount(DnsResolveMetrics.GEO_UNKNOWN)).isEqualTo(1);
    }

    @Test
    @DisplayName("热加载后必须清空缓存，否则旧结果会继续生效到 TTL 到期")
    void shouldInvalidateCache() {
        StubResolver resolver = new StubResolver().put("1.0.2.1", "CN-FJ", "CN-EAST");
        DnsResolveMetrics metrics = new DnsResolveMetrics(new SimpleMeterRegistry());
        RegionLookupCache cache = cache(resolver, metrics, true, 1000);

        cache.resolve("1.0.2.1");
        assertThat(cache.size()).isEqualTo(1);

        cache.invalidate();
        assertThat(cache.size()).isZero();
        assertThat(metrics.regionCacheSize()).isZero();

        cache.resolve("1.0.2.1");
        assertThat(resolver.lookupCalls).hasValue(2);
    }

    @Test
    @DisplayName("条目数必须被上限约束，防止海量客户端 IP 打爆内存")
    void shouldRespectMaxEntries() {
        StubResolver resolver = new StubResolver();
        DnsResolveMetrics metrics = new DnsResolveMetrics(new SimpleMeterRegistry());
        RegionLookupCache cache = cache(resolver, metrics, true, 100);

        for (int i = 0; i < 1000; i++) {
            // 1.0.0.0/8 段内的公网地址，逐一不同
            String ip = "1." + (i / 250) + "." + (i % 250) + ".9";
            cache.resolve(ip);
        }

        assertThat(cache.size()).isLessThanOrEqualTo(100);
        assertThat(metrics.regionCacheSize()).isLessThanOrEqualTo(100);
    }

    @Test
    @DisplayName("TTL 为 0 或负数时必须回落，不得让缓存变成永不过期")
    void shouldClampTtl() {
        StubResolver resolver = new StubResolver().put("1.0.2.1", "CN-FJ", "CN-EAST");
        DnsResolveMetrics metrics = new DnsResolveMetrics(new SimpleMeterRegistry());
        RegionLookupCache cache = new RegionLookupCache(resolver, metrics, true, 1000, 0);

        assertThat(cache.ttlMillis()).isPositive();
    }
}
