package com.elr.nginx.proxy;

import java.util.List;
import java.util.Locale;
import java.util.Set;

/**
 * Header 治理：跳接口头清洗、内部身份头清洗、转发头写入。
 *
 * <p>这是第二关**最容易出错也最影响安全**的一环，因此单独成类并配单元测试。</p>
 *
 * <h3>1) 跳接口头（Hop-by-Hop）必须由每一跳自行决定</h3>
 * 按 RFC 7230 §6.1，{@code Connection}、{@code Keep-Alive}、{@code TE}、
 * {@code Transfer-Encoding}、{@code Upgrade} 等只对单跳有意义。
 * 若原样透传，会导致"客户端要求关闭连接"之类语义错误地作用到下一跳。
 *
 * <h3>2) 内部身份头必须清洗（安全关键）</h3>
 * {@code X-User-Id} / {@code X-User-Role} / {@code X-Service-Id} 等是网关鉴权通过后
 * 写入、下游服务**无条件信任**的身份头。第三关已在入口清洗（见
 * {@code GatewayEntryGuardWebFilter}），第二关再清洗一遍是纵深防御：
 * 这些头根本不应该有机会进入内网。本列表与第三关保持完全一致。
 *
 * <h3>3) 真实 IP 与追踪头由第二关写入</h3>
 * {@code X-Real-IP} 直接覆盖；{@code X-Forwarded-For} **仅在直连对端可信时**沿用旧值
 * （追加一跳），否则丢弃重建——否则客户端伪造 XFF 即可绕过按 IP 的风控。
 */
public final class ProxyHeaders {

    private ProxyHeaders() {
    }

    /** 跳接口头（不转发）。 */
    public static final Set<String> HOP_BY_HOP = Set.of(
            "connection",
            "keep-alive",
            "proxy-authenticate",
            "proxy-authorization",
            "proxy-connection",
            "te",
            "trailer",
            "transfer-encoding",
            "upgrade");

    /**
     * 内部身份头（外部一律清洗）。
     * 与第三关 {@code GatewayEntryGuardWebFilter.TRUSTED_INTERNAL_HEADERS} 严格对齐。
     */
    public static final Set<String> INTERNAL_IDENTITY = Set.of(
            "x-user-id",
            "x-user-role",
            "x-service-id",
            "x-gateway-user",
            "x-gateway-role",
            "x-gateway-route",
            "x-gateway-auth-mode",
            "x-authenticated-user",
            "x-forwarded-user",
            "x-real-user");

    /** 需要由第二关覆盖（而非追加）的转发头。 */
    public static final List<String> OVERRIDE_FORWARD_HEADERS = List.of(
            "x-real-ip",
            "x-forwarded-proto",
            "x-forwarded-port",
            "x-forwarded-host");

    /** 是否跳接口头。 */
    public static boolean isHopByHop(String name) {
        return name != null && HOP_BY_HOP.contains(name.toLowerCase(Locale.ROOT));
    }

    /** 是否内部身份头。 */
    public static boolean isInternalIdentity(String name) {
        return name != null && INTERNAL_IDENTITY.contains(name.toLowerCase(Locale.ROOT));
    }

    /**
     * 该请求头是否允许转发到上游。
     */
    public static boolean forwardable(String name) {
        if (name == null || name.isEmpty()) {
            return false;
        }
        return !isHopByHop(name) && !isInternalIdentity(name);
    }

    /**
     * 判断转发头中的 {@code X-Forwarded-For} 是否可以沿用。
     *
     * @param directPeerTrusted 直连对端是否属于可信代理
     * @param priorXff          原始请求里的 XFF
     * @return 可沿用的前缀（含结尾逗号）或 null
     */
    public static String usableForwardedForPrefix(boolean directPeerTrusted, String priorXff) {
        if (!directPeerTrusted || priorXff == null || priorXff.isBlank()) {
            return null;
        }
        String trimmed = priorXff.trim();
        return trimmed.endsWith(",") ? trimmed : trimmed + ",";
    }
}
