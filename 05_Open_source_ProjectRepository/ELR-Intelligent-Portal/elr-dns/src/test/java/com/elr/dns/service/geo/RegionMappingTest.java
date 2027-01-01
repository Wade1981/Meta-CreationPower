package com.elr.dns.service.geo;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

@DisplayName("地域规范化与大区映射")
class RegionMappingTest {

    @Test
    @DisplayName("规范化应去空白并统一大小写")
    void shouldNormalize() {
        assertThat(RegionMapping.normalize(" cn-fj ")).isEqualTo("CN-FJ");
        assertThat(RegionMapping.normalize("cn-fj")).isEqualTo("CN-FJ");
        assertThat(RegionMapping.normalize("")).isNull();
        assertThat(RegionMapping.normalize("   ")).isNull();
        assertThat(RegionMapping.normalize(null)).isNull();
    }

    @Test
    @DisplayName("default 与空值都应视为未指定地域")
    void shouldDetectDefault() {
        assertThat(RegionMapping.isDefault(null)).isTrue();
        assertThat(RegionMapping.isDefault("")).isTrue();
        assertThat(RegionMapping.isDefault("default")).isTrue();
        assertThat(RegionMapping.isDefault("DEFAULT")).isTrue();
        assertThat(RegionMapping.isDefault("CN-FJ")).isFalse();
    }

    @Test
    @DisplayName("同地域判定必须忽略大小写，且 default / 空值不参与匹配")
    void shouldCompareRegion() {
        assertThat(RegionMapping.sameRegion("CN-FJ", "cn-fj")).isTrue();
        assertThat(RegionMapping.sameRegion("CN-FJ", "CN-GD")).isFalse();
        // 「未指定」不等于「同地域」，否则所有未声明地域的实例都会被判为同地域，就近直接失效
        assertThat(RegionMapping.sameRegion("default", "default")).isFalse();
        assertThat(RegionMapping.sameRegion("default", "CN-FJ")).isFalse();
        assertThat(RegionMapping.sameRegion(null, "CN-FJ")).isFalse();
        assertThat(RegionMapping.sameRegion("CN-FJ", "")).isFalse();
    }

    @Test
    @DisplayName("中国省级 code 应映射到正确的大区")
    void shouldMapCnArea() {
        assertThat(RegionMapping.areaOf("CN-FJ")).isEqualTo("CN-EAST");
        assertThat(RegionMapping.areaOf("CN-GD")).isEqualTo("CN-SOUTH");
        assertThat(RegionMapping.areaOf("CN-BJ")).isEqualTo("CN-NORTH");
        assertThat(RegionMapping.areaOf("CN-SC")).isEqualTo("CN-SOUTHWEST");
        assertThat(RegionMapping.areaOf("CN-XJ")).isEqualTo("CN-NORTHWEST");
        assertThat(RegionMapping.areaOf("CN-HL")).isEqualTo("CN-NORTHEAST");
        assertThat(RegionMapping.areaOf("CN-HK")).isEqualTo("CN-HMT");
    }

    @Test
    @DisplayName("境外地域以国家代码为大区；未收录省份回落为国家级别")
    void shouldMapForeignAndUnknownArea() {
        assertThat(RegionMapping.areaOf("US-CA")).isEqualTo("US");
        assertThat(RegionMapping.areaOf("JP-13")).isEqualTo("JP");
        // 未收录的中国省份：同国家视为同一大区，比“不匹配”更宽松
        assertThat(RegionMapping.areaOf("CN-XX")).isEqualTo("CN");
        // 省略国家码时按中国省级处理
        assertThat(RegionMapping.areaOf("FJ")).isEqualTo("CN-EAST");
        assertThat(RegionMapping.areaOf("ZZ")).isEqualTo("CN");
    }

    @Test
    @DisplayName("未指定地域不得推导出大区")
    void shouldReturnNullAreaForDefault() {
        assertThat(RegionMapping.areaOf(null)).isNull();
        assertThat(RegionMapping.areaOf("")).isNull();
        assertThat(RegionMapping.areaOf("default")).isNull();
    }
}
