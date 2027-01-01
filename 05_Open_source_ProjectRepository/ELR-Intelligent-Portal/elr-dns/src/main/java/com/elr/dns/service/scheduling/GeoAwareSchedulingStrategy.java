package com.elr.dns.service.scheduling;

import com.elr.dns.service.cache.RegionLookupCache;
import com.elr.dns.service.geo.GeoLocation;
import com.elr.dns.service.store.ServiceInstanceRecord;

import java.util.List;

/**
 * 分层就近调度策略（默认，{@code elr.dns.scheduling.mode=geo}）。
 *
 * <p>职责分成清晰的两步，彼此解耦：</p>
 * <ol>
 *   <li>{@link TieredCandidateSelector} 决定<b>候选集</b>（同地域 / 同大区 / 全局）；</li>
 *   <li>{@link SmoothWeightedRoundRobin} 决定<b>候选集内如何分配</b>（平滑加权轮询）。</li>
 * </ol>
 *
 * <p>因此「就近」不会破坏既有的权重语义：同地域的两台节点之间，仍然按各自 weight 平滑分配。</p>
 *
 * <p><b>降级安全性：</b>地域数据缺失、客户端是内网 IP、或所有实例都未声明 region 时，
 * {@link TieredCandidateSelector} 会直接落到 {@link SchedulingTier#GLOBAL}，
 * 其行为与引入本策略之前<b>完全一致</b>。</p>
 */
public class GeoAwareSchedulingStrategy implements SchedulingStrategy {

    public static final String NAME = "geo";

    private final SmoothWeightedRoundRobin roundRobin;
    private final RegionLookupCache regionLookupCache;

    public GeoAwareSchedulingStrategy(SmoothWeightedRoundRobin roundRobin,
                                      RegionLookupCache regionLookupCache) {
        this.roundRobin = roundRobin;
        this.regionLookupCache = regionLookupCache;
    }

    @Override
    public SelectionResult select(List<ServiceInstanceRecord> healthyCandidates, ResolveContext context) {
        GeoLocation clientLocation = regionLookupCache.resolve(context.clientIp());
        TierSelection tier = TieredCandidateSelector.select(healthyCandidates, clientLocation);
        ServiceInstanceRecord selected = roundRobin.select(tier.candidates());
        // 必须把 clientLocation 一并回填：否则响应中的 client_region 恒为 null，
        // 「为什么把我调度到这台机器」在接口层面无法回答（就近调度退化为黑盒）。
        return new SelectionResult(selected, tier.tier(), clientLocation);
    }

    @Override
    public void forget(long instanceId) {
        roundRobin.forget(instanceId);
    }

    @Override
    public String name() {
        return NAME;
    }
}
