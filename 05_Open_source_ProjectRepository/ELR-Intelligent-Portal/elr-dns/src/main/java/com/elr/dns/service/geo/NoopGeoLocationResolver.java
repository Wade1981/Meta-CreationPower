package com.elr.dns.service.geo;

/**
 * 不做任何解析的实现（{@code elr.dns.geoip.enabled=false}）。
 *
 * <p>显式提供一个「关闭」实现，而不是用 {@code null} 或 Optional 表示，
 * 是为了让解析链路无需到处判空：关闭时就等价于「所有 IP 都解析不出来」，
 * 调度自动落到全局兜底层。</p>
 */
public class NoopGeoLocationResolver implements GeoLocationResolver {

    public static final String MODE = "noop";

    @Override
    public GeoLocation lookup(String ipAddress) {
        return null;
    }

    @Override
    public String mode() {
        return MODE;
    }
}
