package com.elr.dns.service.geo;

/**
 * IP 归属地解析结果。
 *
 * @param region 地域，形如 {@code CN-FJ}；无法确定时为 {@code null}
 * @param area   大区，形如 {@code CN-EAST}；无法确定时为 {@code null}
 * @param source 数据来源标识（{@code prefix-table} / {@code maxmind}），便于排障时判断使用了哪套数据
 */
public record GeoLocation(String region, String area, String source) {

    /**
     * 是否可用作就近调度的依据。
     *
     * <p>{@code region == default} 视为不可用：那只是实例侧「未声明地域」的占位值，
     * 不能被当作一个真实地域去匹配。</p>
     */
    public boolean usable() {
        return region != null && !region.isBlank() && !RegionMapping.isDefault(region);
    }
}
