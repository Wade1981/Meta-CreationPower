package com.elr.dns.service;

import java.util.Map;

/**
 * 解析服务的运行时快照，供 {@code GET /api/dns/stats} 输出。
 *
 * <p>存在的意义是让运维不必接 Prometheus 就能做一次巡检：
 * 「就近到底有没有生效」「地域数据到底加载进来没有」「节点是不是都在上报心跳」，
 * 一次请求全部看得到。</p>
 *
 * @param storeMode           状态存储模式：{@code memory} / {@code redis} / {@code http}
 * @param schedulingMode      调度策略：{@code weighted} / {@code geo}
 * @param geoMode             地域数据源：{@code prefix-table} / {@code maxmind} / {@code noop}
 * @param geoEnabled          地域解析是否启用
 * @param geoPrefixEntries    <b>已加载的地域前缀条目数</b>。为 0 说明数据文件缺失或为空，
 *                            此时就近调度不会生效（会自动退化为全局加权轮询）
 * @param regionCacheEntries  地域解析缓存条目数
 * @param domainCount         已配置域名数
 * @param instancesTotal      实例总数
 * @param instancesHealthy    健康实例数
 * @param resolveByTier       按命中层号统计的解析次数
 * @param resolveFallback     下发兜底地址的次数（正常应恒为 0）
 * @param geoLookupByResult   地域解析结果分布（判断数据覆盖率）
 * @param geoCacheHit         地域缓存命中次数
 * @param geoCacheMiss        地域缓存未命中次数
 */
public record DnsStats(
        String storeMode,
        String schedulingMode,
        String geoMode,
        boolean geoEnabled,
        int geoPrefixEntries,
        int regionCacheEntries,
        int domainCount,
        int instancesTotal,
        int instancesHealthy,
        Map<String, Long> resolveByTier,
        long resolveFallback,
        Map<String, Long> geoLookupByResult,
        long geoCacheHit,
        long geoCacheMiss) {
}
