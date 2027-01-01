package com.elr.nginx.support;

import java.net.InetAddress;
import java.net.UnknownHostException;
import java.util.ArrayList;
import java.util.List;

/**
 * IP / CIDR 解析与匹配工具。
 *
 * <p><b>安全约束：</b>待匹配的地址来自网络（可能被攻击者控制），因此这里
 * 只接受**IP 字面量**（先做字符集白名单校验），绝不把它交给可能触发 DNS 解析的
 * {@link InetAddress#getByName}。CIDR 规则来自配置文件（可信），才允许解析。</p>
 */
public final class IpSupport {

    private IpSupport() {
    }

    /** 解析逗号分隔的规则串。 */
    public static List<String> parse(String csv) {
        if (csv == null || csv.isBlank()) {
            return List.of();
        }
        List<String> rules = new ArrayList<>();
        for (String part : csv.split(",")) {
            String trimmed = part.trim();
            if (!trimmed.isEmpty()) {
                rules.add(trimmed);
            }
        }
        return List.copyOf(rules);
    }

    /**
     * 判断 IP 是否命中规则列表。
     *
     * @param ip    IP 字面量（可能来自请求）
     * @param rules 规则列表，支持 {@code *}、精确 IP、CIDR
     */
    public static boolean matches(String ip, List<String> rules) {
        if (ip == null || rules == null || rules.isEmpty()) {
            return false;
        }
        String normalized = normalize(ip);
        for (String rule : rules) {
            if ("*".equals(rule)) {
                return true;
            }
            int slash = rule.indexOf('/');
            if (slash > 0) {
                if (cidrMatches(normalized, rule)) {
                    return true;
                }
            } else if (rule.equalsIgnoreCase(normalized)
                    || rule.equalsIgnoreCase(ip)
                    // 兼容配置写成 IPv4、请求带 IPv4-mapped IPv6 的情形
                    || normalize(rule).equalsIgnoreCase(normalized)) {
                return true;
            }
        }
        return false;
    }

    /** 归一化：去掉 IPv4-mapped IPv6 前缀与方括号。 */
    public static String normalize(String ip) {
        if (ip == null) {
            return null;
        }
        String value = ip.trim();
        if (value.startsWith("[") && value.endsWith("]")) {
            value = value.substring(1, value.length() - 1);
        }
        String lower = value.toLowerCase();
        if (lower.startsWith("::ffff:")) {
            String v4 = value.substring(7);
            if (isIpv4Literal(v4)) {
                return v4;
            }
        }
        return value;
    }

    public static boolean isLoopback(String ip) {
        String normalized = normalize(ip);
        if (normalized == null) {
            return false;
        }
        return "127.0.0.1".equals(normalized)
                || "::1".equals(normalized)
                || "0:0:0:0:0:0:0:1".equals(normalized)
                || normalized.startsWith("127.");
    }

    /**
     * CIDR 匹配。仅对可信配置调用。
     */
    private static boolean cidrMatches(String ip, String cidr) {
        if (!isLiteral(ip)) {
            return false;
        }
        int slash = cidr.indexOf('/');
        String network = cidr.substring(0, slash).trim();
        int bits;
        try {
            bits = Integer.parseInt(cidr.substring(slash + 1).trim());
        } catch (NumberFormatException e) {
            return false;
        }
        if (bits < 0) {
            return false;
        }
        try {
            byte[] addr = InetAddress.getByName(ip).getAddress();
            byte[] net = InetAddress.getByName(network).getAddress();
            if (addr.length != net.length) {
                return false;
            }
            int maxBits = addr.length * 8;
            if (bits > maxBits) {
                return false;
            }
            int fullBytes = bits / 8;
            int remainingBits = bits % 8;
            for (int i = 0; i < fullBytes; i++) {
                if (addr[i] != net[i]) {
                    return false;
                }
            }
            if (remainingBits > 0) {
                int mask = 0xFF << (8 - remainingBits) & 0xFF;
                return (addr[fullBytes] & mask) == (net[fullBytes] & mask);
            }
            return true;
        } catch (UnknownHostException e) {
            return false;
        }
    }

    /** 宽松字面量校验：只允许 IPv4/IPv6 可能出现的字符。 */
    private static boolean isLiteral(String value) {
        if (value == null || value.isEmpty()) {
            return false;
        }
        for (int i = 0; i < value.length(); i++) {
            char c = value.charAt(i);
            boolean ok = (c >= '0' && c <= '9')
                    || (c >= 'a' && c <= 'f')
                    || (c >= 'A' && c <= 'F')
                    || c == '.' || c == ':';
            if (!ok) {
                return false;
            }
        }
        return value.indexOf(':') >= 0 || value.indexOf('.') >= 0;
    }

    private static boolean isIpv4Literal(String value) {
        if (value == null || value.isEmpty()) {
            return false;
        }
        int dots = 0;
        for (int i = 0; i < value.length(); i++) {
            char c = value.charAt(i);
            if (c == '.') {
                dots++;
            } else if (c < '0' || c > '9') {
                return false;
            }
        }
        return dots == 3;
    }
}
