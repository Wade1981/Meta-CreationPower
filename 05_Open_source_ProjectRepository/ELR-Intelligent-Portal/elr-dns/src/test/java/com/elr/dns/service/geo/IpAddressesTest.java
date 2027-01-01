package com.elr.dns.service.geo;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

@DisplayName("IPv4 文本处理与 X-Forwarded-For 规范化")
class IpAddressesTest {

    @Test
    @DisplayName("应能解析合法 IPv4")
    void shouldParseValidIpv4() {
        assertThat(IpAddresses.parseIpv4("1.2.3.4")).isEqualTo(0x01020304L);
        assertThat(IpAddresses.parseIpv4("0.0.0.0")).isZero();
        assertThat(IpAddresses.parseIpv4("255.255.255.255")).isEqualTo(0xFFFFFFFFL);
        assertThat(IpAddresses.parseIpv4("  114.80.1.9  ")).isEqualTo(0x72500109L);
    }

    @Test
    @DisplayName("应从多跳 X-Forwarded-For 中取第一跳")
    void shouldTakeFirstHopFromForwardedFor() {
        assertThat(IpAddresses.parseIpv4("1.2.3.4, 5.6.7.8")).isEqualTo(0x01020304L);
        assertThat(IpAddresses.parseIpv4("1.2.3.4,5.6.7.8,9.10.11.12")).isEqualTo(0x01020304L);
        assertThat(IpAddresses.firstHop("1.2.3.4, 5.6.7.8")).isEqualTo("1.2.3.4");
    }

    @Test
    @DisplayName("应剥离端口号")
    void shouldStripPort() {
        assertThat(IpAddresses.parseIpv4("1.2.3.4:5678")).isEqualTo(0x01020304L);
        assertThat(IpAddresses.parseIpv4("1.2.3.4:5678, 5.6.7.8")).isEqualTo(0x01020304L);
    }

    @Test
    @DisplayName("IPv6 与主机名必须判为非法，且绝不触发 DNS 解析")
    void shouldRejectIpv6AndHostnames() {
        assertThat(IpAddresses.parseIpv4("::1")).isEqualTo(IpAddresses.INVALID);
        assertThat(IpAddresses.parseIpv4("2001:db8::1")).isEqualTo(IpAddresses.INVALID);
        assertThat(IpAddresses.parseIpv4("fe80::1%eth0")).isEqualTo(IpAddresses.INVALID);
        assertThat(IpAddresses.parseIpv4("example.com")).isEqualTo(IpAddresses.INVALID);
        assertThat(IpAddresses.parseIpv4("localhost")).isEqualTo(IpAddresses.INVALID);
        // 形如纯数字的“主机名”也不能被 DNS 解析器接受
        assertThat(IpAddresses.parseIpv4("1.2.3")).isEqualTo(IpAddresses.INVALID);
    }

    @Test
    @DisplayName("畸形地址必须判为非法")
    void shouldRejectMalformedAddresses() {
        assertThat(IpAddresses.parseIpv4(null)).isEqualTo(IpAddresses.INVALID);
        assertThat(IpAddresses.parseIpv4("")).isEqualTo(IpAddresses.INVALID);
        assertThat(IpAddresses.parseIpv4("   ")).isEqualTo(IpAddresses.INVALID);
        assertThat(IpAddresses.parseIpv4("256.1.1.1")).isEqualTo(IpAddresses.INVALID);
        assertThat(IpAddresses.parseIpv4("1.2.3.4.5")).isEqualTo(IpAddresses.INVALID);
        assertThat(IpAddresses.parseIpv4("1.2.3.")).isEqualTo(IpAddresses.INVALID);
        assertThat(IpAddresses.parseIpv4("-1.2.3.4")).isEqualTo(IpAddresses.INVALID);
        assertThat(IpAddresses.parseIpv4("1.2.3.4a")).isEqualTo(IpAddresses.INVALID);
    }

    @Test
    @DisplayName("内网 / 回环 / 保留 / 文档示例段必须被识别为无地域语义")
    void shouldDetectPrivateAndSpecialRanges() {
        // 私网
        assertThat(IpAddresses.isPrivateOrSpecial(IpAddresses.parseIpv4("10.1.2.3"))).isTrue();
        assertThat(IpAddresses.isPrivateOrSpecial(IpAddresses.parseIpv4("172.16.0.1"))).isTrue();
        assertThat(IpAddresses.isPrivateOrSpecial(IpAddresses.parseIpv4("172.31.255.255"))).isTrue();
        assertThat(IpAddresses.isPrivateOrSpecial(IpAddresses.parseIpv4("192.168.1.1"))).isTrue();
        // 回环
        assertThat(IpAddresses.isPrivateOrSpecial(IpAddresses.parseIpv4("127.0.0.1"))).isTrue();
        // CGNAT
        assertThat(IpAddresses.isPrivateOrSpecial(IpAddresses.parseIpv4("100.64.0.1"))).isTrue();
        // 链路本地
        assertThat(IpAddresses.isPrivateOrSpecial(IpAddresses.parseIpv4("169.254.1.1"))).isTrue();
        // 组播与保留
        assertThat(IpAddresses.isPrivateOrSpecial(IpAddresses.parseIpv4("224.0.0.1"))).isTrue();
        assertThat(IpAddresses.isPrivateOrSpecial(IpAddresses.parseIpv4("240.0.0.1"))).isTrue();
        // 文档示例段
        assertThat(IpAddresses.isPrivateOrSpecial(IpAddresses.parseIpv4("192.0.2.1"))).isTrue();
        assertThat(IpAddresses.isPrivateOrSpecial(IpAddresses.parseIpv4("198.51.100.1"))).isTrue();
        assertThat(IpAddresses.isPrivateOrSpecial(IpAddresses.parseIpv4("203.0.113.1"))).isTrue();

        // 边界外的公网地址不能被误判
        assertThat(IpAddresses.isPrivateOrSpecial(IpAddresses.parseIpv4("172.32.0.1"))).isFalse();
        assertThat(IpAddresses.isPrivateOrSpecial(IpAddresses.parseIpv4("100.128.0.1"))).isFalse();
        assertThat(IpAddresses.isPrivateOrSpecial(IpAddresses.parseIpv4("8.8.8.8"))).isFalse();
        assertThat(IpAddresses.isPrivateOrSpecial(IpAddresses.parseIpv4("114.114.114.114"))).isFalse();
        assertThat(IpAddresses.isPrivateOrSpecial(IpAddresses.parseIpv4("1.0.1.1"))).isFalse();
    }

    @Test
    @DisplayName("展示用规范化应收敛同一客户端的多种写法")
    void shouldNormalizeForDisplay() {
        assertThat(IpAddresses.normalizeForDisplay("1.2.3.4")).isEqualTo("1.2.3.4");
        assertThat(IpAddresses.normalizeForDisplay("1.2.3.4:80")).isEqualTo("1.2.3.4");
        assertThat(IpAddresses.normalizeForDisplay("1.2.3.4, 5.6.7.8")).isEqualTo("1.2.3.4");
        assertThat(IpAddresses.normalizeForDisplay(" 1.2.3.4 ")).isEqualTo("1.2.3.4");
        // 无法解析时原样回显，方便排障
        assertThat(IpAddresses.normalizeForDisplay("2001:db8::1")).isEqualTo("2001:db8::1");
        assertThat(IpAddresses.normalizeForDisplay(null)).isNull();
    }

    @Test
    @DisplayName("地址值格式化应与解析互逆")
    void shouldFormatRoundTrip() {
        for (String ip : new String[]{"0.0.0.0", "1.2.3.4", "255.255.255.255", "114.80.1.9"}) {
            assertThat(IpAddresses.format(IpAddresses.parseIpv4(ip))).isEqualTo(ip);
        }
    }
}
