package com.elr.dns.config;

import com.elr.dns.service.geo.GeoLocationResolver;
import com.elr.dns.service.geo.NoopGeoLocationResolver;
import com.elr.dns.service.geo.PrefixTableGeoLocationResolver;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/**
 * 地域数据源装配。
 *
 * <p>通过 {@code elr.dns.geoip.provider} 切换实现，业务代码只依赖 {@link GeoLocationResolver} 接口：</p>
 * <ul>
 *   <li>{@code prefix-table}（默认）：纯前缀表 + 二分查找，<b>零新增依赖</b>，离线环境可用；</li>
 *   <li>{@code maxmind}（可选，未实现）：具备 {@code com.maxmind.geoip2} 依赖时另行装配。</li>
 * </ul>
 *
 * <p><b>为什么不默认依赖 MaxMind：</b>本地仓库在受限网络下无法获取 {@code geoip2} 依赖，
 * 强行引入会让 {@code mvn package} 直接失败。把数据源抽象为接口后，
 * 「今天用零依赖实现上线、将来需要更高精度时再换实现」成为成本极低的选择。</p>
 */
@Configuration
public class GeoLocationConfig {

    private static final Logger log = LoggerFactory.getLogger(GeoLocationConfig.class);

    /**
     * 显式关闭地域解析时的实现。
     *
     * <p>用一个「永远返回 null」的实现代替 {@code null} 或 Optional，
     * 是为了让解析链路无需到处判空：关闭时等价于「所有 IP 都解析不出地域」，
     * 调度自动落到全局兜底层。</p>
     */
    @Bean
    @ConditionalOnProperty(name = "elr.dns.geoip.enabled", havingValue = "false")
    public GeoLocationResolver noopGeoLocationResolver() {
        log.info("地域解析已关闭（elr.dns.geoip.enabled=false），调度退化为全局加权轮询");
        return new NoopGeoLocationResolver();
    }

    /**
     * 默认实现：前缀表。启动时载入一次。
     *
     * <p>数据文件缺失不会导致启动失败，只是所有查询返回「未知」——这是「先上线空表、
     * 补充数据后再热加载」得以成立的前提。</p>
     */
    @Bean
    @ConditionalOnProperty(name = "elr.dns.geoip.enabled", havingValue = "true", matchIfMissing = true)
    public GeoLocationResolver prefixTableGeoLocationResolver(
            @Value("${elr.dns.geoip.data-file:data/geo/region-prefix.csv}") String dataFile) {
        PrefixTableGeoLocationResolver resolver = new PrefixTableGeoLocationResolver(dataFile);
        resolver.load();
        if (resolver.entryCount() == 0) {
            log.warn("地域前缀表条目数为 0，就近调度不会生效（解析结果自动退化为全局加权轮询）。"
                    + "补齐数据后可调用 POST /api/dns/geo/reload 热加载，无需重启。");
        }
        return resolver;
    }
}
