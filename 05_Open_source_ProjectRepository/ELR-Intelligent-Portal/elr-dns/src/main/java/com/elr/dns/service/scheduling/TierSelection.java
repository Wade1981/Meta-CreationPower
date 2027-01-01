package com.elr.dns.service.scheduling;

import com.elr.dns.service.store.ServiceInstanceRecord;

import java.util.List;

/**
 * 分层结果：命中的层号 + 该层的候选实例集。
 *
 * @param tier       命中的层号，见 {@link SchedulingTier}
 * @param candidates 该层的候选实例集（非空）
 */
public record TierSelection(int tier, List<ServiceInstanceRecord> candidates) {
}
