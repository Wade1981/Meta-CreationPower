package com.elr.dns.integration;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.servlet.MockMvc;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * 分层就近调度的<b>接口级</b>验收：覆盖方案文档 §6 的 L1 命中与 L3 回归两类场景。
 *
 * <p>与 {@code TieredCandidateSelectorTest}（算法单测）互补：本类验证「地域数据 -> 调度 -> HTTP 响应」
 * 整条链路，确保 {@code tier} / {@code client_region} 等可观测字段真的被回传，
 * 而不只是在算法层正确。</p>
 *
 * <p>用 {@link DynamicPropertySource} 把地域前缀表指向临时文件，并关闭健康检查
 * （否则后台探活会把 10.x 测试实例判死，造成用例随机失败）。</p>
 */
@SpringBootTest
@AutoConfigureMockMvc
@DisplayName("分层就近调度接口级验收")
class DnsTierIntegrationTest {

    /** 客户端 114.80.1.9 落在 114.80.0.0/12 -> CN-FJ（华东）。 */
    private static final Path GEO_FILE = writeGeoFile();

    private static Path writeGeoFile() {
        try {
            Path file = Files.createTempFile("elr-dns-geo-", ".csv");
            Files.writeString(file, """
                    114.80.0.0,114.95.255.255,CN-FJ
                    1.0.8.0/24,CN-GD,CN-SOUTH
                    """);
            return file;
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    @DynamicPropertySource
    static void geoProperties(DynamicPropertyRegistry registry) {
        registry.add("elr.dns.scheduling.mode", () -> "geo");
        registry.add("elr.dns.geoip.enabled", () -> "true");
        registry.add("elr.dns.geoip.provider", () -> "prefix-table");
        registry.add("elr.dns.geoip.data-file", GEO_FILE::toString);
        registry.add("elr.dns.health-check.enabled", () -> "false");
    }

    @Autowired
    private MockMvc mockMvc;

    /**
     * 注册实例。写接口由 {@code DnsAdminAuthFilter} 保护，此处显式使用回环地址来源，
     * 模拟本机运维/脚本调用（未配置 admin-api-key 时仅回环可写）。
     */
    private void register(String domain, String ip, int port, int weight, String region) throws Exception {
        String regionField = region == null ? "" : ",\"region\":\"" + region + "\"";
        String body = "{\"domain_name\":\"" + domain + "\",\"ip_address\":\"" + ip
                + "\",\"port\":" + port + ",\"weight\":" + weight + regionField + "}";
        mockMvc.perform(post("/api/dns/instances")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(body)
                        .with(request -> {
                            request.setRemoteAddr("127.0.0.1");
                            return request;
                        }))
                .andExpect(status().isOk());
    }

    @Test
    @DisplayName("FJ 客户端 + 存在 FJ 实例时命中 L1，且只在同地域两台间调度")
    void shouldPreferSameRegion() throws Exception {
        register("fj.elr.com", "10.0.0.1", 443, 100, "CN-FJ");
        register("fj.elr.com", "10.0.0.2", 443, 100, "CN-FJ");
        // 不同大区的干扰实例：L1 命中时绝不能被选中
        register("fj.elr.com", "10.0.0.3", 443, 100, "CN-GD");

        String body = mockMvc.perform(get("/api/dns/resolve")
                        .param("domain", "fj.elr.com")
                        .header("X-Forwarded-For", "114.80.1.9"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.tier").value(1))
                .andExpect(jsonPath("$.tier_name").value("same-region"))
                .andExpect(jsonPath("$.client_region").value("CN-FJ"))
                .andExpect(jsonPath("$.instance_region").value("CN-FJ"))
                .andReturn().getResponse().getContentAsString();

        assertThat(body).containsAnyOf("\"ip\":\"10.0.0.1\"", "\"ip\":\"10.0.0.2\"");
        assertThat(body).doesNotContain("\"ip\":\"10.0.0.3\"");
    }

    @Test
    @DisplayName("无同地域实例但存在同大区实例时命中 L2")
    void shouldFallbackToSameArea() throws Exception {
        register("area.elr.com", "10.3.0.1", 443, 100, "CN-ZJ");  // 华东
        register("area.elr.com", "10.3.0.2", 443, 100, "CN-SC");  // 西南（不同大区）

        mockMvc.perform(get("/api/dns/resolve")
                        .param("domain", "area.elr.com")
                        .header("X-Forwarded-For", "114.80.1.9"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.tier").value(2))
                .andExpect(jsonPath("$.tier_name").value("same-area"))
                .andExpect(jsonPath("$.ip").value("10.3.0.1"));
    }

    @Test
    @DisplayName("实例未声明地域时行为与现状一致：命中 L3 全局层")
    void shouldFallbackToGlobalWhenInstanceRegionIsDefault() throws Exception {
        register("plain.elr.com", "10.1.0.1", 443, 100, null);
        register("plain.elr.com", "10.1.0.2", 443, 100, null);

        String body = mockMvc.perform(get("/api/dns/resolve")
                        .param("domain", "plain.elr.com")
                        .header("X-Forwarded-For", "114.80.1.9"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.tier").value(3))
                .andExpect(jsonPath("$.tier_name").value("global"))
                .andExpect(jsonPath("$.client_region").value("CN-FJ"))
                .andExpect(jsonPath("$.instance_region").value("default"))
                .andReturn().getResponse().getContentAsString();

        assertThat(body).containsAnyOf("\"ip\":\"10.1.0.1\"", "\"ip\":\"10.1.0.2\"");
    }

    @Test
    @DisplayName("客户端为内网 IP 时不得猜测地域，必须退化为 L3")
    void shouldFallbackToGlobalForPrivateClientIp() throws Exception {
        register("private.elr.com", "10.2.0.1", 443, 100, "CN-FJ");

        String body = mockMvc.perform(get("/api/dns/resolve")
                        .param("domain", "private.elr.com")
                        .header("X-Forwarded-For", "10.1.2.3"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.tier").value(3))
                .andExpect(jsonPath("$.tier_name").value("global"))
                .andExpect(jsonPath("$.ip").value("10.2.0.1"))
                .andReturn().getResponse().getContentAsString();

        assertThat(body).contains("\"client_region\":null");
    }

    @Test
    @DisplayName("/stats 必须暴露地域数据加载条数与调度模式，供上线巡检")
    void shouldExposeGeoStats() throws Exception {
        mockMvc.perform(get("/api/dns/stats"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.schedulingMode").value("geo"))
                .andExpect(jsonPath("$.geoMode").value("prefix-table"))
                .andExpect(jsonPath("$.geoPrefixEntries").value(2));
    }
}
