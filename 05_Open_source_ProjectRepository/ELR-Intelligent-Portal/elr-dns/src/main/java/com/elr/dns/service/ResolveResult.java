package com.elr.dns.service;

import com.elr.dns.service.scheduling.SchedulingTier;

/**
 * 域名解析的完整结果。
 *
 * <p>为什么不让 {@code resolveDomain} 只返回一个 IP 字符串：就近调度上线后，
 * 「为什么这个用户被调度到这台机器」变成必须可回答的问题。把客户端归属地、
 * 命中层号一并返回，排障时无需再看日志推断。</p>
 *
 * @param ip             下发的 IP 地址（无可用实例时为兜底地址）
 * @param clientIp       规范化后的客户端 IP（已取 X-Forwarded-For 第一跳并剥离端口）
 * @param clientRegion   客户端归属地；无法解析时为 {@code null}
 * @param instanceRegion 被选中实例声明的归属地；未声明时为 {@code default}
 * @param tier           命中的调度层号，见 {@link SchedulingTier}
 */
public record ResolveResult(
        String ip,
        String clientIp,
        String clientRegion,
        String instanceRegion,
        int tier) {

    /** 层号的可读名称，用于响应与日志。 */
    public String tierName() {
        return SchedulingTier.name(tier);
    }

    /** 是否下发了兜底地址（无任何健康实例）。 */
    public boolean fallback() {
        return tier == SchedulingTier.FALLBACK;
    }
}
