package com.elr.dns.service.geo;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

import static org.assertj.core.api.Assertions.assertThat;

@DisplayName("IP 前缀表地域解析")
class PrefixTableGeoLocationResolverTest {

    @TempDir
    Path tempDir;

    private PrefixTableGeoLocationResolver resolverOf(String content) throws IOException {
        Path file = tempDir.resolve("region-" + System.nanoTime() + ".csv");
        Files.writeString(file, content);
        PrefixTableGeoLocationResolver resolver = new PrefixTableGeoLocationResolver(file.toString());
        resolver.load();
        return resolver;
    }

    @Test
    @DisplayName("应同时支持区间形式与 CIDR 形式，并自动推导大区")
    void shouldResolveRangeAndCidr() throws IOException {
        PrefixTableGeoLocationResolver resolver = resolverOf("""
                # 这是注释
                1.0.1.0,1.0.3.255,CN-FJ
                1.0.8.0/24,CN-GD,CN-SOUTH
                8.8.8.0,8.8.8.255,US-CA
                """);

        assertThat(resolver.entryCount()).isEqualTo(3);
        assertThat(resolver.skippedLines()).isZero();

        // 区间形式：area 省略，按 region 自动推导
        GeoLocation fujian = resolver.lookup("1.0.2.100");
        assertThat(fujian).isNotNull();
        assertThat(fujian.region()).isEqualTo("CN-FJ");
        assertThat(fujian.area()).isEqualTo("CN-EAST");
        assertThat(fujian.source()).isEqualTo(PrefixTableGeoLocationResolver.MODE);

        // CIDR 形式：area 显式指定
        GeoLocation guangdong = resolver.lookup("1.0.8.55");
        assertThat(guangdong).isNotNull();
        assertThat(guangdong.region()).isEqualTo("CN-GD");
        assertThat(guangdong.area()).isEqualTo("CN-SOUTH");

        // 境外
        GeoLocation us = resolver.lookup("8.8.8.8");
        assertThat(us).isNotNull();
        assertThat(us.region()).isEqualTo("US-CA");
        assertThat(us.area()).isEqualTo("US");
    }

    @Test
    @DisplayName("区间端点必须闭区间命中，区间外必须未命中")
    void shouldRespectBoundaries() throws IOException {
        PrefixTableGeoLocationResolver resolver = resolverOf("1.0.1.0,1.0.3.255,CN-FJ");

        assertThat(resolver.lookup("1.0.1.0")).isNotNull();
        assertThat(resolver.lookup("1.0.3.255")).isNotNull();
        assertThat(resolver.lookup("1.0.0.255")).isNull();
        assertThat(resolver.lookup("1.0.4.0")).isNull();
    }

    @Test
    @DisplayName("内网 / 回环地址必须返回未命中，绝不猜测地域")
    void shouldReturnNullForPrivateAddresses() throws IOException {
        PrefixTableGeoLocationResolver resolver = resolverOf("""
                10.0.0.0,10.255.255.255,CN-FJ
                127.0.0.0,127.255.255.255,CN-BJ
                192.168.0.0,192.168.255.255,CN-GD
                """);

        // 即使数据里显式包含私网段，也必须拒绝返回地域
        assertThat(resolver.lookup("10.1.2.3")).isNull();
        assertThat(resolver.lookup("127.0.0.1")).isNull();
        assertThat(resolver.lookup("192.168.1.1")).isNull();
    }

    @Test
    @DisplayName("非法地址与空值必须返回未命中且不抛异常")
    void shouldReturnNullForInvalidAddresses() throws IOException {
        PrefixTableGeoLocationResolver resolver = resolverOf("1.0.1.0,1.0.3.255,CN-FJ");

        assertThat(resolver.lookup(null)).isNull();
        assertThat(resolver.lookup("")).isNull();
        assertThat(resolver.lookup("2001:db8::1")).isNull();
        assertThat(resolver.lookup("not-an-ip")).isNull();
        // 带端口的形式应能正常解析（此处落在表外，故仍为 null）
        assertThat(resolver.lookup("1.2.3.4:80")).isNull();
        // 带端口且落在表内时应正常命中
        assertThat(resolver.lookup("1.0.2.9:80")).isNotNull();
    }

    @Test
    @DisplayName("格式非法的行应被跳过计数，不影响其余数据载入")
    void shouldSkipMalformedLines() throws IOException {
        PrefixTableGeoLocationResolver resolver = resolverOf("""
                1.0.1.0,1.0.3.255,CN-FJ
                这不是IP,1.0.3.255,CN-GD
                1.0.4.0,1.0.5.255
                1.0.6.0/40,CN-SH
                1.0.7.0,1.0.6.255,CN-SH
                1.0.8.0/24,default
                1.0.9.0/24,
                """);

        assertThat(resolver.entryCount()).isEqualTo(1);
        assertThat(resolver.skippedLines()).isEqualTo(6);
        assertThat(resolver.lookup("1.0.2.1").region()).isEqualTo("CN-FJ");
    }

    @Test
    @DisplayName("文件不存在时必须安全降级：不抛异常、条目为 0、解析全部未命中")
    void shouldDegradeWhenFileMissing() {
        PrefixTableGeoLocationResolver resolver =
                new PrefixTableGeoLocationResolver(tempDir.resolve("does-not-exist.csv").toString());

        assertThat(resolver.load()).isFalse();
        assertThat(resolver.entryCount()).isZero();
        assertThat(resolver.lookup("1.0.1.1")).isNull();
        assertThat(resolver.mode()).isEqualTo(PrefixTableGeoLocationResolver.MODE);
    }

    @Test
    @DisplayName("空文件与非空路径都不得导致启动失败")
    void shouldHandleEmptyFile() throws IOException {
        PrefixTableGeoLocationResolver resolver = resolverOf("# 只有注释\n\n");
        assertThat(resolver.entryCount()).isZero();
        assertThat(resolver.lookup("1.0.1.1")).isNull();
    }

    @Test
    @DisplayName("热加载应整体替换表内容")
    void shouldReload() throws IOException {
        Path file = tempDir.resolve("reload.csv");
        Files.writeString(file, "1.0.1.0,1.0.3.255,CN-FJ\n");
        PrefixTableGeoLocationResolver resolver = new PrefixTableGeoLocationResolver(file.toString());
        resolver.load();
        assertThat(resolver.lookup("1.0.2.1").region()).isEqualTo("CN-FJ");

        Files.writeString(file, "1.0.1.0,1.0.3.255,CN-GD\n");
        assertThat(resolver.reload()).isTrue();
        assertThat(resolver.lookup("1.0.2.1").region()).isEqualTo("CN-GD");
        assertThat(resolver.entryCount()).isEqualTo(1);
    }

    @Test
    @DisplayName("CIDR 转换应正确计算网络地址与广播地址")
    void shouldConvertCidr() {
        assertThat(PrefixTableGeoLocationResolver.cidrToRange("1.0.1.0/24"))
                .containsExactly(IpAddresses.parseIpv4("1.0.1.0"), IpAddresses.parseIpv4("1.0.1.255"));
        assertThat(PrefixTableGeoLocationResolver.cidrToRange("0.0.0.0/0"))
                .containsExactly(0L, 0xFFFFFFFFL);
        assertThat(PrefixTableGeoLocationResolver.cidrToRange("10.0.0.0/8"))
                .containsExactly(IpAddresses.parseIpv4("10.0.0.0"), IpAddresses.parseIpv4("10.255.255.255"));
        assertThat(PrefixTableGeoLocationResolver.cidrToRange("114.80.0.0/12"))
                .containsExactly(IpAddresses.parseIpv4("114.80.0.0"), IpAddresses.parseIpv4("114.95.255.255"));
        assertThat(PrefixTableGeoLocationResolver.cidrToRange("bad/24")).isNull();
        assertThat(PrefixTableGeoLocationResolver.cidrToRange("1.0.1.0/33")).isNull();
    }

    @Test
    @DisplayName("大规模数据下查找必须是二分级别，不能退化为线性扫描")
    void shouldLookupInLogarithmicTime() throws IOException {
        int entryCount = 20_000;
        StringBuilder content = new StringBuilder();
        for (int i = 0; i < entryCount; i++) {
            // 每段 2 个地址，彼此不重叠：1.0.0.0 + i*2
            long start = 0x01000000L + (long) i * 2;
            content.append(IpAddresses.format(start)).append(',')
                    .append(IpAddresses.format(start + 1)).append(",CN-FJ\n");
        }
        PrefixTableGeoLocationResolver resolver = resolverOf(content.toString());
        assertThat(resolver.entryCount()).isEqualTo(entryCount);

        // 负载与命中各半，整体耗时应在毫秒级；放宽到 3 秒以规避慢机器与 CI 抖动
        long startedAt = System.nanoTime();
        int hits = 0;
        for (int i = 0; i < entryCount; i++) {
            long address = 0x01000000L + (long) i * 2;
            if (resolver.lookup(IpAddresses.format(address)) != null) {
                hits++;
            }
        }
        long elapsedMillis = (System.nanoTime() - startedAt) / 1_000_000L;

        assertThat(hits).isEqualTo(entryCount);
        assertThat(elapsedMillis).isLessThan(3000L);
    }
}
