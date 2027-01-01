package com.elr.dns.service.scheduling;

import com.elr.dns.service.store.ServiceInstanceRecord;

import java.util.List;

/**
 * 纯平滑加权轮询策略（{@code elr.dns.scheduling.mode=weighted}）。
 *
 * <p>行为与引入就近调度之前完全一致，用于灰度对比与快速回滚：
 * 只做权重分配，不区分地域，所有请求都落在 {@link SchedulingTier#GLOBAL} 层。</p>
 */
public class WeightedSchedulingStrategy implements SchedulingStrategy {

    public static final String NAME = "weighted";

    private final SmoothWeightedRoundRobin roundRobin;

    public WeightedSchedulingStrategy(SmoothWeightedRoundRobin roundRobin) {
        this.roundRobin = roundRobin;
    }

    @Override
    public SelectionResult select(List<ServiceInstanceRecord> healthyCandidates, ResolveContext context) {
        return new SelectionResult(roundRobin.select(healthyCandidates), SchedulingTier.GLOBAL);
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
