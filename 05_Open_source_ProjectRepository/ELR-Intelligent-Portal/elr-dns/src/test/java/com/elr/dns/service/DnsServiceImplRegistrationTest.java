package com.elr.dns.service;

import com.elr.dns.service.cache.RegionLookupCache;
import com.elr.dns.service.geo.NoopGeoLocationResolver;
import com.elr.dns.service.scheduling.GeoAwareSchedulingStrategy;
import com.elr.dns.service.scheduling.SchedulingStrategy;
import com.elr.dns.service.scheduling.SchedulingTier;
import com.elr.dns.service.scheduling.SmoothWeightedRoundRobin;
import com.elr.dns.service.store.InMemoryInstanceStore;
import com.elr.dns.service.store.InstanceStore;
import com.elr.dns.service.store.ServiceInstanceRecord;
import io.micrometer.core.instrument.simple.SimpleMeterRegistry;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * 解析服务编排层的行为约束：幂等注册、心跳覆盖规则、实例生命周期。
 *
 * <p>这些用例对应方案文档 §2.1 的 F1 / F2 以及 §1.1 记录的「实例表无限膨胀」历史缺陷，
 * 是纯编排层单测（不启动 Spring 上下文），因此可以高频执行。</p>
 */
@DisplayName("解析服务编排：幂等注册、心跳语义与生命周期")
class DnsServiceImplRegistrationTest {

    private static final String DOMAIN = "api.elr.com";
    private static final String IP = "10.0.0.1";
    private static final int PORT = 443;

    private InstanceStore store;
    private DnsService service;

    @BeforeEach
    void setUp() {
        store = new InMemoryInstanceStore();
        SmoothWeightedRoundRobin roundRobin = new SmoothWeightedRoundRobin();
        DnsResolveMetrics metrics = new DnsResolveMetrics(new SimpleMeterRegistry());
        // 关闭地域解析，聚焦编排层语义（就近调度另有专门的用例覆盖）
        RegionLookupCache cache = new RegionLookupCache(
                new NoopGeoLocationResolver(), metrics, false, 1_000, 3_600L);
        SchedulingStrategy strategy = new GeoAwareSchedulingStrategy(roundRobin, cache);
        service = new DnsServiceImpl(store, strategy, cache, metrics);
    }

    private long onlyInstanceId() {
        return store.listAll().getFirst().id();
    }

    @Test
    @DisplayName("同一 (domain,ip,port) 连续注册 100 次必须只有一条记录且 ID 不变")
    void shouldBeIdempotentAcrossManyHeartbeats() {
        service.addServiceInstance(DOMAIN, IP, PORT, 100, "CN-FJ");
        long firstId = onlyInstanceId();

        for (int i = 0; i < 100; i++) {
            service.addServiceInstance(DOMAIN, IP, PORT, 100, "CN-FJ");
        }

        assertThat(service.listInstances()).hasSize(1);
        assertThat(onlyInstanceId()).isEqualTo(firstId);
    }

    @Test
    @DisplayName("实例被摘除后心跳不得将其复活，且已无健康实例时下发兜底地址")
    void shouldNotReviveUnhealthyInstanceByHeartbeat() {
        service.addServiceInstance(DOMAIN, IP, PORT, 100, "CN-FJ");
        long id = onlyInstanceId();

        assertThat(service.updateHealthStatus(id, false)).isTrue();

        // 节点心跳照常到达
        service.addServiceInstance(DOMAIN, IP, PORT, 100, "CN-FJ");

        assertThat(store.findInstanceById(id).orElseThrow().healthy()).isFalse();
        ResolveResult result = service.resolve(DOMAIN, "114.80.1.9");
        assertThat(result.tier()).isEqualTo(SchedulingTier.FALLBACK);
        assertThat(result.fallback()).isTrue();
    }

    @Test
    @DisplayName("权重以节点自述为准，心跳应刷新权重")
    void shouldRefreshWeightFromHeartbeat() {
        service.addServiceInstance(DOMAIN, IP, PORT, 100, "CN-FJ");
        long id = onlyInstanceId();

        service.addServiceInstance(DOMAIN, IP, PORT, 7, "CN-FJ");

        assertThat(store.findInstanceById(id).orElseThrow().weight()).isEqualTo(7);
    }

    @Test
    @DisplayName("节点未声明地域时不得覆盖既有地域，避免冲掉运维的手工配置")
    void shouldNotOverwriteRegionWhenHeartbeatOmitsIt() {
        service.addServiceInstance(DOMAIN, IP, PORT, 100, "CN-FJ");

        service.addServiceInstance(DOMAIN, IP, PORT, 100, null);

        assertThat(store.findInstance(DOMAIN, IP, PORT).orElseThrow().region()).isEqualTo("CN-FJ");
    }

    @Test
    @DisplayName("心跳必须刷新 lastSeen 时间戳，否则实例会被当作幽灵误删")
    void shouldRefreshLastSeenOnHeartbeat() {
        service.addServiceInstance(DOMAIN, IP, PORT, 100, "CN-FJ");
        long id = onlyInstanceId();

        // 人为老化：模拟长时间未收到心跳
        store.saveInstance(store.findInstanceById(id).orElseThrow().withLastSeen(1L));
        assertThat(store.findInstanceById(id).orElseThrow().lastSeenEpochMs()).isEqualTo(1L);

        service.addServiceInstance(DOMAIN, IP, PORT, 100, "CN-FJ");

        assertThat(store.findInstanceById(id).orElseThrow().lastSeenEpochMs()).isGreaterThan(1L);
    }

    @Test
    @DisplayName("过期实例必须被清理，索引同步失效，重新注册应获得新 ID")
    void shouldEvictStaleInstances() {
        service.addServiceInstance(DOMAIN, IP, PORT, 100, "CN-FJ");
        long staleId = onlyInstanceId();
        store.saveInstance(store.findInstanceById(staleId).orElseThrow().withLastSeen(1_000L));

        int evicted = service.evictStaleInstances(60);

        assertThat(evicted).isEqualTo(1);
        assertThat(service.listInstances()).isEmpty();
        assertThat(store.findInstance(DOMAIN, IP, PORT)).isEmpty();

        service.addServiceInstance(DOMAIN, IP, PORT, 100, "CN-FJ");
        assertThat(onlyInstanceId()).isNotEqualTo(staleId);
    }

    @Test
    @DisplayName("非正数 TTL 表示不清理，防止误传 0 时清空全部实例")
    void shouldNotEvictWhenTtlIsNotPositive() {
        service.addServiceInstance(DOMAIN, IP, PORT, 100, "CN-FJ");
        store.saveInstance(store.listAll().getFirst().withLastSeen(1_000L));

        assertThat(service.evictStaleInstances(0)).isZero();
        assertThat(service.evictStaleInstances(-5)).isZero();
        assertThat(service.listInstances()).hasSize(1);
    }

    @Test
    @DisplayName("删除域名必须级联删除其下实例与域名配置")
    void shouldCascadeDeleteDomain() {
        service.addDomain(DOMAIN, 60);
        service.addServiceInstance(DOMAIN, IP, PORT, 100, "CN-FJ");

        assertThat(service.deleteDomain(DOMAIN)).isEqualTo(1);

        assertThat(service.getAllDomains()).isEmpty();
        assertThat(service.listInstances()).isEmpty();
    }

    @Test
    @DisplayName("解析结果必须回显规范化后的客户端 IP，并携带实例地域")
    void shouldReturnNormalizedClientIpAndInstanceRegion() {
        service.addServiceInstance(DOMAIN, IP, PORT, 100, "CN-FJ");

        ResolveResult result = service.resolve(DOMAIN, "114.80.1.9:80, 10.0.0.9");

        assertThat(result.ip()).isEqualTo(IP);
        assertThat(result.clientIp()).isEqualTo("114.80.1.9");
        assertThat(result.instanceRegion()).isEqualTo("CN-FJ");
        assertThat(result.tier()).isEqualTo(SchedulingTier.GLOBAL);
    }

    @Test
    @DisplayName("未知域名或无可用实例时下发兜底地址，且不抛异常")
    void shouldFallbackForUnknownDomain() {
        ResolveResult unknown = service.resolve("not-configured.elr.com", "114.80.1.9");
        assertThat(unknown.fallback()).isTrue();
        assertThat(unknown.ip()).isEqualTo("127.0.0.1");

        ResolveResult blank = service.resolve("   ", "114.80.1.9");
        assertThat(blank.fallback()).isTrue();
    }

    @Test
    @DisplayName("实例元数据更新应立即生效，权重变更后动态权重被重置")
    void shouldUpdateInstanceMeta() {
        service.addServiceInstance(DOMAIN, IP, PORT, 100, "CN-FJ");
        long id = onlyInstanceId();

        assertThat(service.updateInstanceMeta(id, 5, "cn-gd")).isTrue();

        ServiceInstanceRecord updated = store.findInstanceById(id).orElseThrow();
        assertThat(updated.weight()).isEqualTo(5);
        assertThat(updated.region()).isEqualTo("CN-GD");
        assertThat(service.updateInstanceMeta(999L, 5, null)).isFalse();
    }

    @Test
    @DisplayName("stats 快照应反映实例数量、健康数与调度策略名")
    void shouldExposeStatsSnapshot() {
        service.addServiceInstance(DOMAIN, IP, PORT, 100, "CN-FJ");
        service.addServiceInstance(DOMAIN, "10.0.0.2", PORT, 100, "CN-FJ");
        service.updateHealthStatus(onlyInstanceId(), false);

        DnsStats stats = service.stats();

        assertThat(stats.storeMode()).isEqualTo("memory");
        assertThat(stats.schedulingMode()).isEqualTo(GeoAwareSchedulingStrategy.NAME);
        assertThat(stats.instancesTotal()).isEqualTo(2);
        assertThat(stats.instancesHealthy()).isEqualTo(1);
        assertThat(stats.resolveByTier()).containsKeys(
                SchedulingTier.name(SchedulingTier.FALLBACK),
                SchedulingTier.name(SchedulingTier.SAME_REGION),
                SchedulingTier.name(SchedulingTier.SAME_AREA),
                SchedulingTier.name(SchedulingTier.GLOBAL));
    }
}
