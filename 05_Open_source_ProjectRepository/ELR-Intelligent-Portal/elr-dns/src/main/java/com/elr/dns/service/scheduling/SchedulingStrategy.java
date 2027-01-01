package com.elr.dns.service.scheduling;

import com.elr.dns.service.store.ServiceInstanceRecord;

import java.util.List;

/**
 * 调度策略扩展点。
 *
 * <p>存在的意义是让「选哪一类实例」这件事可替换，而不必改动 {@code DnsServiceImpl}：</p>
 * <ul>
 *   <li>{@link WeightedSchedulingStrategy}：纯平滑加权轮询，等价历史行为；</li>
 *   <li>{@link GeoAwareSchedulingStrategy}：分层就近 + 层内平滑加权轮询（默认）。</li>
 * </ul>
 *
 * <p>后续若要实现「最小延迟」策略（主动探测各节点 RTT 后择优），实现本接口即可接入，
 * 无需触碰解析链路与存储层。</p>
 */
public interface SchedulingStrategy {

    /**
     * 从候选实例中选出一个。
     *
     * <p><b>调用方契约：</b>{@code healthyCandidates} 非空。空集场景由调用方直接下发兜底地址。</p>
     *
     * @param healthyCandidates 已完成健康过滤的候选实例
     * @param context           本次解析的上下文
     */
    SelectionResult select(List<ServiceInstanceRecord> healthyCandidates, ResolveContext context);

    /**
     * 实例被摘除或删除时通知策略清空其本地状态。
     *
     * <p>平滑加权轮询会为每个实例累计动态权重；若实例下线期间不清空，
     * 它恢复后可能因累计的负权重被长期“冷落”。</p>
     */
    void forget(long instanceId);

    /** 策略名称，用于日志、指标与 {@code /api/dns/stats}。 */
    String name();
}
