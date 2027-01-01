package com.elr.dns.service.scheduling;

/**
 * 分层就近调度的层号定义。
 *
 * <p>层号越小优先级越高，逐级降级：同地域 → 同大区 → 全局兜底。
 * 只要上一层有可用实例，就不会使用下一层。</p>
 *
 * <p>{@link #FALLBACK} 不是「层」，而是「一个健康实例都没有」时下发兜底地址的标记，
 * 用于指标上把它与正常的全局兜底区分开。</p>
 */
public final class SchedulingTier {

    /** 无任何健康实例，已下发兜底地址。 */
    public static final int FALLBACK = 0;

    /** L1：与客户端同地域。 */
    public static final int SAME_REGION = 1;

    /** L2：与客户端同大区。 */
    public static final int SAME_AREA = 2;

    /** L3：全局兜底（地域未知 / 上层为空 / 功能关闭）。 */
    public static final int GLOBAL = 3;

    /** 层号的可读名称，用于日志与指标标签。 */
    public static String name(int tier) {
        return switch (tier) {
            case FALLBACK -> "fallback";
            case SAME_REGION -> "same-region";
            case SAME_AREA -> "same-area";
            case GLOBAL -> "global";
            default -> "unknown";
        };
    }

    private SchedulingTier() {
    }
}
