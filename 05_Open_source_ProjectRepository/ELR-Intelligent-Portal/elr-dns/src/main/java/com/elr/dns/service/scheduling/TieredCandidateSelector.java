package com.elr.dns.service.scheduling;

import com.elr.dns.service.geo.GeoLocation;
import com.elr.dns.service.geo.RegionMapping;
import com.elr.dns.service.store.ServiceInstanceRecord;

import java.util.ArrayList;
import java.util.List;

/**
 * 分层候选集选择：把「就近」实现为<b>候选集硬降级</b>，而不是权重加权。
 *
 * <p><b>为什么不做「地域系数 × 权重」：</b>那样会产生一类权重被压到极低但永不归零的
 * 长尾流量（跨地域实例偶尔仍被选中），并且权重调优从一维变成二维难题。
 * 分层硬降级的语义是「同地域有节点就绝不跨地域」，可解释、可单测、可预测。</p>
 *
 * <p>降级顺序：L1 同地域 -> L2 同大区 -> L3 全局。</p>
 *
 * <p><b>为什么必须逐级降级而不是「同地域没有就报错 / 返回兜底地址」：</b>
 * 一个地域的节点全部下线时，如果直接返回兜底地址，等于把该地域的用户彻底打死；
 * 降级到同大区或全局至少还能服务，只是延迟变高。</p>
 */
public final class TieredCandidateSelector {

    /**
     * 选出候选集与层号。
     *
     * @param healthyCandidates 已完成健康过滤的候选实例（调用方保证非空）
     * @param clientLocation    客户端归属地；{@code null} 表示无法确定
     */
    public static TierSelection select(List<ServiceInstanceRecord> healthyCandidates,
                                       GeoLocation clientLocation) {
        if (clientLocation != null && clientLocation.usable()) {
            // L1：同地域
            List<ServiceInstanceRecord> sameRegion = new ArrayList<>();
            for (ServiceInstanceRecord candidate : healthyCandidates) {
                if (RegionMapping.sameRegion(clientLocation.region(), candidate.region())) {
                    sameRegion.add(candidate);
                }
            }
            if (!sameRegion.isEmpty()) {
                return new TierSelection(SchedulingTier.SAME_REGION, sameRegion);
            }

            // L2：同大区
            String clientArea = clientLocation.area() != null
                    ? clientLocation.area()
                    : RegionMapping.areaOf(clientLocation.region());
            if (clientArea != null) {
                List<ServiceInstanceRecord> sameArea = new ArrayList<>();
                for (ServiceInstanceRecord candidate : healthyCandidates) {
                    if (clientArea.equals(RegionMapping.areaOf(candidate.region()))) {
                        sameArea.add(candidate);
                    }
                }
                if (!sameArea.isEmpty()) {
                    return new TierSelection(SchedulingTier.SAME_AREA, sameArea);
                }
            }
        }

        // L3：全局兜底（地域未知 / 上层为空 / 实例未声明地域 / 就近能力关闭）
        return new TierSelection(SchedulingTier.GLOBAL, healthyCandidates);
    }

    private TieredCandidateSelector() {
    }
}
