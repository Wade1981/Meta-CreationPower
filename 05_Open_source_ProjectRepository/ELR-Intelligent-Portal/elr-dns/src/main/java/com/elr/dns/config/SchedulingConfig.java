package com.elr.dns.config;

import com.elr.dns.service.DnsResolveMetrics;
import com.elr.dns.service.cache.RegionLookupCache;
import com.elr.dns.service.geo.GeoLocationResolver;
import com.elr.dns.service.scheduling.GeoAwareSchedulingStrategy;
import com.elr.dns.service.scheduling.SchedulingStrategy;
import com.elr.dns.service.scheduling.SmoothWeightedRoundRobin;
import com.elr.dns.service.scheduling.WeightedSchedulingStrategy;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/**
 * 调度策略与地域缓存装配。
 *
 * <p>{@code elr.dns.scheduling.mode} 是灰度与回滚的总开关：</p>
 * <ul>
 *   <li>{@code weighted}：纯平滑加权轮询，行为与引入就近调度之前<b>完全一致</b>；</li>
 *   <li>{@code geo}（默认）：分层就近。地域数据缺失 / 客户端为内网 IP / 实例未声明 region 时
 *       自动退化为 {@code weighted} 的行为。</li>
 * </ul>
 *
 * <p>因此回滚只需改一个配置项并重启，无需回滚代码。</p>
 */
@Configuration
public class SchedulingConfig {

    private static final Logger log = LoggerFactory.getLogger(SchedulingConfig.class);

    @Bean
    public SmoothWeightedRoundRobin smoothWeightedRoundRobin() {
        return new SmoothWeightedRoundRobin();
    }

    /**
     * 客户端 IP -> 归属地 的解析与缓存。
     *
     * <p>注意这里只缓存「IP -> 地域」。「域名 -> 最终实例」永不缓存
     * （会破坏轮询平滑性与故障摘除时效性），原因见 {@link RegionLookupCache}。</p>
     */
    @Bean
    public RegionLookupCache regionLookupCache(
            GeoLocationResolver geoLocationResolver,
            DnsResolveMetrics dnsResolveMetrics,
            @Value("${elr.dns.cache.enabled:true}") boolean cacheEnabled,
            @Value("${elr.dns.cache.region-max-entries:100000}") int maxEntries,
            @Value("${elr.dns.cache.region-ttl-seconds:3600}") long regionTtlSeconds) {
        log.info("地域解析缓存: enabled={}, maxEntries={}, regionTtl={}s, provider={}",
                cacheEnabled, maxEntries, regionTtlSeconds, geoLocationResolver.mode());
        return new RegionLookupCache(
                geoLocationResolver, dnsResolveMetrics, cacheEnabled, maxEntries, regionTtlSeconds);
    }

    @Bean
    public SchedulingStrategy schedulingStrategy(
            @Value("${elr.dns.scheduling.mode:geo}") String mode,
            SmoothWeightedRoundRobin smoothWeightedRoundRobin,
            RegionLookupCache regionLookupCache) {
        if (WeightedSchedulingStrategy.NAME.equalsIgnoreCase(mode == null ? "" : mode.trim())) {
            log.info("调度策略: weighted（纯平滑加权轮询，不区分地域）");
            return new WeightedSchedulingStrategy(smoothWeightedRoundRobin);
        }
        log.info("调度策略: geo（分层就近：同地域 -> 同大区 -> 全局兜底）");
        return new GeoAwareSchedulingStrategy(smoothWeightedRoundRobin, regionLookupCache);
    }
}
