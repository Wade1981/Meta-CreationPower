package com.elr.dns.service.geo;

/**
 * IPv4 文本处理工具（零依赖，不触发任何 DNS 解析）。
 *
 * <p><b>为什么不直接用 {@code InetAddress.getByName()}：</b>该方法对非字面量入参会发起
 * <b>真实 DNS 查询</b>。而 {@code X-Forwarded-For} 是客户端可控的字符串，攻击者只要填入
 * 一个恶意域名，就能让解析接口去查 DNS——既造成阻塞（解析路径上出现秒级阻塞），
 * 又可能被利用做 DNS 放大/端口探测。因此这里只做严格的字面量解析。</p>
 *
 * <p>同时承担 {@code X-Forwarded-For} 的规范化：取第一跳、去空白、剥离端口。</p>
 */
public final class IpAddresses {

    /** 解析失败标记。 */
    public static final long INVALID = -1L;

    /**
     * 解析 IPv4 字面量。
     *
     * <p>兼容以下形态并从中提取第一个地址：</p>
     * <ul>
     *   <li>{@code "1.2.3.4"}</li>
     *   <li>{@code "1.2.3.4, 5.6.7.8"}（X-Forwarded-For 多跳）</li>
     *   <li>{@code "1.2.3.4:5678"}（带端口）</li>
     *   <li>{@code " 1.2.3.4 "}（首尾空白）</li>
     * </ul>
     *
     * @return 32 位无符号地址值；无法解析或为 IPv6 / 主机名时返回 {@link #INVALID}
     */
    public static long parseIpv4(String raw) {
        String token = firstHop(raw);
        if (token == null) {
            return INVALID;
        }
        int colon = token.indexOf(':');
        if (colon >= 0) {
            // IPv6 含有多个冒号，直接判非法；单个冒号视为「地址:端口」
            if (token.indexOf(':', colon + 1) >= 0) {
                return INVALID;
            }
            token = token.substring(0, colon);
        }
        return parseStrict(token);
    }

    /**
     * 提取 {@code X-Forwarded-For} 的第一跳并去空白。
     *
     * @return 规范化后的地址文本；输入为空时返回 {@code null}
     */
    public static String firstHop(String raw) {
        if (raw == null) {
            return null;
        }
        String value = raw.trim();
        if (value.isEmpty()) {
            return null;
        }
        int comma = value.indexOf(',');
        if (comma >= 0) {
            value = value.substring(0, comma).trim();
        }
        return value.isEmpty() ? null : value;
    }

    /**
     * 归一化为可展示 / 可缓存的地址文本：能解析就输出标准点分十进制，否则原样返回（去空白）。
     *
     * <p>作用是把 {@code "1.2.3.4, 5.6.7.8"} 与 {@code "1.2.3.4:80"} 都收敛到 {@code "1.2.3.4"}，
     * 避免同一客户端在缓存里产生多个键。</p>
     */
    public static String normalizeForDisplay(String raw) {
        String token = firstHop(raw);
        if (token == null) {
            return null;
        }
        long value = parseIpv4(token);
        return value == INVALID ? token : format(value);
    }

    /** 32 位地址值 -> 点分十进制。 */
    public static String format(long value) {
        return ((value >> 24) & 0xFF) + "." + ((value >> 16) & 0xFF) + "."
                + ((value >> 8) & 0xFF) + "." + (value & 0xFF);
    }

    /**
     * 是否为「无地域语义」的特殊地址：内网、回环、链路本地、CGNAT、组播、保留段、文档示例段。
     *
     * <p>这些地址必须返回 {@code null} 而非猜测地域——强行给内网 IP 匹配一个“最近节点”
     * 只会把流量导向错误的位置。</p>
     */
    public static boolean isPrivateOrSpecial(long value) {
        return inRange(value, 0x00000000L, 0x00FFFFFFL)   // 0.0.0.0/8    本网络
                || inRange(value, 0x0A000000L, 0x0AFFFFFFL)   // 10.0.0.0/8   私网
                || inRange(value, 0x64400000L, 0x647FFFFFL)   // 100.64.0.0/10 CGNAT
                || inRange(value, 0x7F000000L, 0x7FFFFFFFL)   // 127.0.0.0/8  回环
                || inRange(value, 0xA9FE0000L, 0xA9FEFFFFL)   // 169.254.0.0/16 链路本地
                || inRange(value, 0xAC100000L, 0xAC1FFFFFL)   // 172.16.0.0/12 私网
                || inRange(value, 0xC0000000L, 0xC00000FFL)   // 192.0.0.0/24
                || inRange(value, 0xC0000200L, 0xC00002FFL)   // 192.0.2.0/24  文档示例
                || inRange(value, 0xC0A80000L, 0xC0A8FFFFL)   // 192.168.0.0/16 私网
                || inRange(value, 0xC6120000L, 0xC613FFFFL)   // 198.18.0.0/15 基准测试
                || inRange(value, 0xC6336400L, 0xC63364FFL)   // 198.51.100.0/24 文档示例
                || inRange(value, 0xCB007100L, 0xCB0071FFL)   // 203.0.113.0/24 文档示例
                || inRange(value, 0xE0000000L, 0xEFFFFFFFL)   // 224.0.0.0/4   组播
                || inRange(value, 0xF0000000L, 0xFFFFFFFFL);  // 240.0.0.0/4   保留
    }

    /**
     * 严格解析点分十进制（恰好四段、每段 0-255、不含前导符号与其它字符）。
     */
    private static long parseStrict(String text) {
        int length = text.length();
        if (length < 7 || length > 15) {
            return INVALID;
        }
        long result = 0L;
        int part = 0;
        int current = 0;
        int digits = 0;
        for (int i = 0; i < length; i++) {
            char c = text.charAt(i);
            if (c >= '0' && c <= '9') {
                current = current * 10 + (c - '0');
                if (++digits > 3 || current > 255) {
                    return INVALID;
                }
            } else if (c == '.') {
                if (digits == 0 || part == 3) {
                    return INVALID;
                }
                result = (result << 8) | current;
                part++;
                current = 0;
                digits = 0;
            } else {
                return INVALID;
            }
        }
        if (part != 3 || digits == 0) {
            return INVALID;
        }
        return (result << 8) | current;
    }

    private static boolean inRange(long value, long start, long end) {
        return value >= start && value <= end;
    }

    private IpAddresses() {
    }
}
