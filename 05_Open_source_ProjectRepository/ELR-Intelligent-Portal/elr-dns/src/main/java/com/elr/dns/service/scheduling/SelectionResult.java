package com.elr.dns.service.scheduling;

import com.elr.dns.service.geo.GeoLocation;
import com.elr.dns.service.store.ServiceInstanceRecord;

/**
 * 一次调度的结果：选中的实例 + 命中的层号 + 客户端归属地。
 *
 * <p>层号与客户端归属地必须一路回传到接口响应与指标里，否则「就近到底有没有生效、
 * 为什么这个用户被调度到那个节点」无法被回答——这是本能力最容易被做成黑盒的地方。</p>
 *
 * @param instance       选中的实例
 * @param tier           命中的层号，见 {@link SchedulingTier}
 * @param clientLocation 客户端归属地；{@code null} 表示未解析（地域能力关闭 / 内网 IP / 数据缺失）。
 *                       在纯加权轮询策略下恒为 {@code null}。
 */
public record SelectionResult(ServiceInstanceRecord instance, int tier, GeoLocation clientLocation) {

    /** 不涉及归属地的策略（如纯加权轮询）使用。 */
    public SelectionResult(ServiceInstanceRecord instance, int tier) {
        this(instance, tier, null);
    }
}
