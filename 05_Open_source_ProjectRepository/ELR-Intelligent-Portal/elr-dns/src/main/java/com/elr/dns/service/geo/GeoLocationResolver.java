package com.elr.dns.service.geo;

/**
 * IP 归属地解析扩展点（SPI）。
 *
 * <p><b>为什么是 SPI 而不是直接依赖某个库：</b>本项目要求「离线可构建、零新增依赖即可运行」。
 * MaxMind GeoLite2 需要额外依赖 + 授权文件，在受限网络环境下会让整个模块构建失败。
 * 因此把数据源抽象为接口，提供两种实现并在装配层切换：</p>
 * <ul>
 *   <li>{@link PrefixTableGeoLocationResolver}：默认实现，纯前缀表 + 二分查找，零依赖；</li>
 *   <li>{@code MaxMindGeoLocationResolver}：可选实现，具备 {@code com.maxmind.geoip2} 依赖时启用。</li>
 * </ul>
 *
 * <p><b>契约（非常重要）：</b></p>
 * <ol>
 *   <li>解析失败、内网地址、IPv6、数据缺失一律返回 {@code null}，<b>绝不抛异常</b>。
 *       解析链路上的任何异常都会让解析接口 5xx，代价远高于「退化到全局调度」。</li>
 *   <li>返回 {@code null} 时调度必须退化为全局加权轮询，即引入就近能力之前的行为。</li>
 * </ol>
 */
public interface GeoLocationResolver {

    /**
     * 解析 IP 归属地。
     *
     * @param ipAddress 客户端 IP 文本（可为 {@code X-Forwarded-For} 原始值）
     * @return 归属地；无法解析返回 {@code null}
     */
    GeoLocation lookup(String ipAddress);

    /** 数据源标识，用于日志、指标与 {@code /api/dns/stats}。 */
    String mode();

    /**
     * 重新载入数据源（热加载）。
     *
     * @return 确实重新载入了返回 {@code true}；数据源不支持热加载返回 {@code false}（默认）
     */
    default boolean reload() {
        return false;
    }

    /**
     * 已加载的前缀条目数，仅用于运维观测「数据到底有没有加载进来」。
     *
     * @return 条目数；不适用时返回 0
     */
    default int entryCount() {
        return 0;
    }
}
