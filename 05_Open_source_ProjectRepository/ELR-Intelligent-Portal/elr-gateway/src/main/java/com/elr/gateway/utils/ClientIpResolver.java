package com.elr.gateway.utils;

import org.springframework.http.server.reactive.ServerHttpRequest;

import java.net.InetSocketAddress;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * 真实客户端 IP 解析（可信代理感知）。
 *
 * <p><b>为什么需要它：</b>网关部署在 Nginx（第二关）之后，{@code getRemoteAddress()} 看到的是
 * Nginx 主机的地址（通常为 {@code 127.0.0.1}）。若直接取 socket 对端地址，则按 IP 绑定的
 * API Key、按 IP 的限流与风控会全部失效；但若无条件相信 {@code X-Forwarded-For}，
 * 客户端又能随手伪造来源而绕过风控。两种做法都不安全。</p>
 *
 * <p><b>正确做法：</b>只有在「直连对端本身是可信代理」时才采信转发头，否则一律使用
 * socket 对端地址。判断依据由 {@code gateway.security.trusted-proxies} 给出，支持：</p>
 * <ul>
 *   <li>精确 IP：{@code 127.0.0.1}、{@code ::1}；</li>
 *   <li>IPv4 CIDR：{@code 10.0.0.0/8}、{@code 172.16.0.0/12}、{@code 192.168.0.0/16}；</li>
 *   <li>通配 {@code *}（**仅限本地联调**，生产禁用）。</li>
 * </ul>
 *
 * <p>取值顺序（仅当对端可信）：{@code X-Forwarded-For} 最左第一个有效值 → {@code X-Real-IP} → socket 对端。</p>
 */
public final class ClientIpResolver {

    /** 无法确定来源时返回的占位值。 */
    public static final String UNKNOWN = "unknown";

    private ClientIpResolver() {
    }

    /**
     * 解析客户端 IP（无可信代理配置，等价于直接使用 socket 对端地址）。
     */
    public static String resolve(ServerHttpRequest request) {
        return resolve(request, Collections.emptyList());
    }

    /**
     * 解析客户端 IP。
     *
     * @param request        请求
     * @param trustedProxies 可信代理规则列表（IP / CIDR / *）
     * @return 客户端 IP，无法确定时返回 {@link #UNKNOWN}（不会返回 null）
     */
    public static String resolve(ServerHttpRequest request, List<String> trustedProxies) {
        if (request == null) {
            return UNKNOWN;
        }
        String remote = remoteAddress(request);
        if (!isTrusted(remote, trustedProxies)) {
            // 对端不是可信代理：忽略一切可伪造的转发头，防止绕过风控
            return remote == null ? UNKNOWN : remote;
        }

        String forwarded = firstValidOfForwardedFor(request.getHeaders().getFirst("X-Forwarded-For"));
        if (forwarded != null) {
            return forwarded;
        }
        String realIp = normalize(request.getHeaders().getFirst("X-Real-IP"));
        if (realIp != null) {
            return realIp;
        }
        return remote == null ? UNKNOWN : remote;
    }

    /**
     * 把逗号分隔的配置解析为规则列表（去空、去重）。
     */
    public static List<String> parse(String csv) {
        if (csv == null || csv.isBlank()) {
            return Collections.emptyList();
        }
        List<String> rules = new ArrayList<>();
        for (String token : csv.split(",")) {
            String trimmed = token.trim();
            if (!trimmed.isEmpty() && !rules.contains(trimmed)) {
                rules.add(trimmed);
            }
        }
        return rules;
    }

    /**
     * 判断给定 IP 是否命中可信代理规则。
     */
    public static boolean isTrusted(String ip, List<String> rules) {
        if (ip == null || rules == null || rules.isEmpty()) {
            return false;
        }
        for (String rule : rules) {
            if (rule == null || rule.isBlank()) {
                continue;
            }
            String candidate = rule.trim();
            if ("*".equals(candidate) || "0.0.0.0/0".equals(candidate)) {
                return true;
            }
            int slash = candidate.indexOf('/');
            if (slash < 0) {
                if (ip.equalsIgnoreCase(candidate)) {
                    return true;
                }
            } else if (inIpv4Cidr(ip, candidate)) {
                return true;
            }
        }
        return false;
    }

    // ------------------------------------------------------------------
    // 内部实现
    // ------------------------------------------------------------------

    private static String remoteAddress(ServerHttpRequest request) {
        InetSocketAddress address = request.getRemoteAddress();
        if (address == null || address.getAddress() == null) {
            return null;
        }
        return normalize(address.getAddress().getHostAddress());
    }

    /**
     * 取 {@code X-Forwarded-For} 列表中第一个有效值。
     *
     * <p>格式形如 {@code client, proxy1, proxy2}；最左侧为原始客户端。
     * 代理通常以追加方式写入，因此左侧值最可信（前提是对端可信）。</p>
     */
    private static String firstValidOfForwardedFor(String header) {
        if (header == null || header.isBlank()) {
            return null;
        }
        for (String part : header.split(",")) {
            String candidate = normalize(part);
            if (candidate != null && !UNKNOWN.equalsIgnoreCase(candidate)) {
                return candidate;
            }
        }
        return null;
    }

    /**
     * 归一化 IP 字面量：去空白、去引号、去掉 IPv4-mapped IPv6 前缀。
     */
    private static String normalize(String value) {
        if (value == null) {
            return null;
        }
        String trimmed = value.trim();
        if (trimmed.isEmpty() || UNKNOWN.equalsIgnoreCase(trimmed)) {
            return null;
        }
        if ((trimmed.startsWith("\"") && trimmed.endsWith("\"")) && trimmed.length() > 1) {
            trimmed = trimmed.substring(1, trimmed.length() - 1).trim();
        }
        // ::ffff:127.0.0.1 -> 127.0.0.1
        if (trimmed.regionMatches(true, 0, "::ffff:", 0, 7)) {
            trimmed = trimmed.substring(7);
        }
        return trimmed.isEmpty() ? null : trimmed;
    }

    /**
     * IPv4 CIDR 归属判断。非 IPv4 字面量（含 IPv6 精确匹配）一律返回 false。
     */
    private static boolean inIpv4Cidr(String ip, String cidr) {
        int slash = cidr.indexOf('/');
        String network = cidr.substring(0, slash).trim();
        int prefix;
        try {
            prefix = Integer.parseInt(cidr.substring(slash + 1).trim());
        } catch (NumberFormatException e) {
            return false;
        }
        if (prefix < 0 || prefix > 32) {
            return false;
        }
        long ipValue = ipv4ToLong(ip);
        long netValue = ipv4ToLong(network);
        if (ipValue < 0 || netValue < 0) {
            return false;
        }
        long mask = prefix == 0 ? 0L : (0xFFFFFFFFL << (32 - prefix)) & 0xFFFFFFFFL;
        return (ipValue & mask) == (netValue & mask);
    }

    /**
     * IPv4 点分十进制转 long；非法返回 -1。
     */
    private static long ipv4ToLong(String ip) {
        if (ip == null) {
            return -1L;
        }
        String[] parts = ip.split("\\.");
        if (parts.length != 4) {
            return -1L;
        }
        long value = 0L;
        for (String part : parts) {
            int octet;
            try {
                octet = Integer.parseInt(part.trim());
            } catch (NumberFormatException e) {
                return -1L;
            }
            if (octet < 0 || octet > 255) {
                return -1L;
            }
            value = (value << 8) | octet;
        }
        return value;
    }
}
