package com.elr.nginx.support;

import org.springframework.http.server.reactive.ServerHttpRequest;

import java.net.InetSocketAddress;
import java.util.ArrayList;
import java.util.List;

/**
 * 真实客户端 IP 解析（第二关版本）。
 *
 * <p><b>与第三关 {@code ClientIpResolver} 保持同一套语义</b>，避免两关判断不一致导致风控漏洞。</p>
 *
 * <p><b>核心原则：不可信来源的转发头一律丢弃。</b>
 * {@code X-Forwarded-For} 是客户端可以任意填写的普通请求头。若边缘无条件采信它，
 * 攻击者只要每次请求换一个假 IP，就能绕过所有按 IP 的限流与暴力破解锁定。</p>
 *
 * <p><b>本关的特点：</b>第二关通常直接面向客户端（前面只有 DNS 解析，没有反向代理），
 * 所以默认只信任回环地址。若在 CDN/WAF 之后部署，必须把其网段写入
 * {@code elr.nginx.real-ip.trusted-proxies}。</p>
 *
 * <p><b>XFF 取值算法（右向左回溯）：</b>XFF 形如 {@code 客户端, 代理1, 代理2}。
 * 由于直连对端已可信，从最右侧开始向左找第一个**不在可信列表**中的地址，即为真实客户端；
 * 若全部可信则取最左侧。这比"直接取第一个"更严格——后者在链路中夹着不可信跳时会被伪造。</p>
 */
public final class ClientIpSupport {

    private ClientIpSupport() {
    }

    public static final String UNKNOWN = "unknown";

    /** 解析并归一化可信代理规则。 */
    public static List<String> parseAndNormalize(String csv) {
        List<String> parsed = IpSupport.parse(csv);
        List<String> normalized = new ArrayList<>(parsed.size());
        for (String rule : parsed) {
            String n = IpSupport.normalize(rule);
            normalized.add(n == null ? rule : n);
        }
        return List.copyOf(normalized);
    }

    /** 直连对端是否命中可信代理规则。 */
    public static boolean isTrusted(ServerHttpRequest request, List<String> trustedProxies) {
        String remote = remoteAddress(request);
        if (remote == null) {
            return false;
        }
        return IpSupport.matches(IpSupport.normalize(remote), trustedProxies);
    }

    /**
     * 解析真实客户端 IP。
     *
     * @param request         请求
     * @param trustedProxies  可信代理规则（IP/CIDR/*）
     * @return 真实客户端 IP；无法确定时返回 {@link #UNKNOWN}
     */
    public static String resolve(ServerHttpRequest request, List<String> trustedProxies) {
        String remote = remoteAddress(request);
        if (remote == null) {
            return UNKNOWN;
        }
        String normalizedRemote = IpSupport.normalize(remote);

        // 直连对端不可信 → 它写的任何转发头都不可信，直接用 socket 对端地址
        if (!IpSupport.matches(normalizedRemote, trustedProxies)) {
            return normalizedRemote;
        }

        String fromForwarded = pickFromForwardedFor(request, trustedProxies);
        if (fromForwarded != null) {
            return fromForwarded;
        }

        String realIp = request.getHeaders().getFirst("X-Real-IP");
        if (realIp != null && !realIp.isBlank() && isUsable(realIp.trim())) {
            return IpSupport.normalize(realIp.trim());
        }

        return normalizedRemote;
    }

    /** socket 对端地址。 */
    public static String remoteAddress(ServerHttpRequest request) {
        InetSocketAddress address = request.getRemoteAddress();
        if (address == null || address.getAddress() == null) {
            return null;
        }
        return address.getAddress().getHostAddress();
    }

    private static String pickFromForwardedFor(ServerHttpRequest request, List<String> trustedProxies) {
        String header = request.getHeaders().getFirst("X-Forwarded-For");
        if (header == null || header.isBlank()) {
            return null;
        }
        List<String> hops = new ArrayList<>();
        for (String part : header.split(",")) {
            String trimmed = part.trim();
            if (!trimmed.isEmpty() && !"unknown".equalsIgnoreCase(trimmed)) {
                hops.add(trimmed);
            }
        }
        if (hops.isEmpty()) {
            return null;
        }
        for (int i = hops.size() - 1; i >= 0; i--) {
            String hop = IpSupport.normalize(hops.get(i));
            if (!IpSupport.matches(hop, trustedProxies)) {
                return hop;
            }
        }
        return IpSupport.normalize(hops.get(0));
    }

    private static boolean isUsable(String value) {
        return !"unknown".equalsIgnoreCase(value);
    }
}
