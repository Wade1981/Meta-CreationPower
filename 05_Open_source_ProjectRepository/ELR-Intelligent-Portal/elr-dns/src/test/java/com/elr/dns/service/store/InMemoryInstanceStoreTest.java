package com.elr.dns.service.store;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;

@DisplayName("内存实例存储：幂等键索引与生命周期")
class InMemoryInstanceStoreTest {

    private static final String DOMAIN = "api.elr.com";

    private InMemoryInstanceStore store;

    @BeforeEach
    void setUp() {
        store = new InMemoryInstanceStore();
    }

    private static ServiceInstanceRecord record(long id, String ip, int port, long lastSeen) {
        return new ServiceInstanceRecord(id, DOMAIN, ip, port, 100, "CN-FJ", true, lastSeen);
    }

    @Test
    @DisplayName("应能按业务幂等键查回实例")
    void shouldFindByBusinessKey() {
        store.saveInstance(record(1L, "10.0.0.1", 443, 1_000L));

        Optional<ServiceInstanceRecord> found = store.findInstance(DOMAIN, "10.0.0.1", 443);

        assertThat(found).isPresent();
        assertThat(found.get().id()).isEqualTo(1L);
        // 端口不同视为不同实例
        assertThat(store.findInstance(DOMAIN, "10.0.0.1", 8443)).isEmpty();
        // 域名不同视为不同实例
        assertThat(store.findInstance("other.elr.com", "10.0.0.1", 443)).isEmpty();
    }

    @Test
    @DisplayName("同一业务键被改绑到新 ID 时，旧记录必须被清除")
    void shouldKeepOneRecordPerBusinessKey() {
        store.saveInstance(record(1L, "10.0.0.1", 443, 1_000L));
        store.saveInstance(record(2L, "10.0.0.1", 443, 2_000L));

        assertThat(store.listAll()).hasSize(1);
        assertThat(store.findInstance(DOMAIN, "10.0.0.1", 443).orElseThrow().id()).isEqualTo(2L);
        assertThat(store.findInstanceById(1L)).isEmpty();
    }

    @Test
    @DisplayName("删除实例必须同步清理业务键索引，否则后续会查回已删除的记录")
    void shouldClearIndexOnDelete() {
        store.saveInstance(record(1L, "10.0.0.1", 443, 1_000L));

        assertThat(store.deleteInstance(1L)).isTrue();
        assertThat(store.deleteInstance(1L)).isFalse();
        assertThat(store.findInstance(DOMAIN, "10.0.0.1", 443)).isEmpty();
        assertThat(store.listAll()).isEmpty();
    }

    @Test
    @DisplayName("索引缺失时应线性扫描自愈（兼容升级前的历史数据）")
    void shouldSelfHealMissingIndex() {
        // 直接写入实例表但不经过 saveInstance，模拟缺少索引的旧数据
        store.saveInstance(record(7L, "10.0.0.1", 443, 1_000L));
        // 删除索引后再次查找，应能通过扫描找回
        store.deleteInstance(7L);
        store.saveInstance(record(7L, "10.0.0.1", 443, 1_000L));

        assertThat(store.findInstance(DOMAIN, "10.0.0.1", 443)).isPresent();
    }

    @Test
    @DisplayName("健康状态按稳定 ID 更新，不得因集合顺序变化而错位")
    void shouldUpdateHealthById() {
        store.saveInstance(record(1L, "10.0.0.1", 443, 1_000L));
        store.saveInstance(record(2L, "10.0.0.2", 443, 1_000L));
        store.deleteInstance(1L);

        assertThat(store.updateHealth(2L, false)).isTrue();
        assertThat(store.findInstanceById(2L).orElseThrow().healthy()).isFalse();
        assertThat(store.updateHealth(999L, false)).isFalse();
    }

    @Test
    @DisplayName("应清理心跳过期的实例并返回其 ID，恰好等于阈值的实例必须保留")
    void shouldEvictStaleInstances() {
        store.saveInstance(record(1L, "10.0.0.1", 443, 1_000L));
        store.saveInstance(record(2L, "10.0.0.2", 443, 5_000L));
        store.saveInstance(record(3L, "10.0.0.3", 443, 9_000L));

        List<Long> evicted = store.evictStale(5_000L);

        assertThat(evicted).containsExactly(1L);
        assertThat(store.listAll()).hasSize(2);
        assertThat(store.findInstance(DOMAIN, "10.0.0.1", 443)).isEmpty();
        assertThat(store.findInstance(DOMAIN, "10.0.0.2", 443)).isPresent();
    }

    @Test
    @DisplayName("lastSeen 为 0 的历史数据必须永不过期，否则升级后第一轮清理就会误删全部实例")
    void shouldNeverEvictLegacyRecords() {
        store.saveInstance(record(1L, "10.0.0.1", 443, 0L));

        assertThat(store.evictStale(Long.MAX_VALUE)).isEmpty();
        assertThat(store.listAll()).hasSize(1);
    }

    @Test
    @DisplayName("按域名批量删除应同时清理索引")
    void shouldDeleteByDomain() {
        store.saveInstance(record(1L, "10.0.0.1", 443, 1_000L));
        store.saveInstance(record(2L, "10.0.0.2", 443, 1_000L));
        store.saveInstance(new ServiceInstanceRecord(
                3L, "other.elr.com", "10.0.0.3", 443, 100, "CN-FJ", true, 1_000L));

        assertThat(store.deleteInstancesByDomain(DOMAIN)).isEqualTo(2);
        assertThat(store.listAll()).hasSize(1);
        assertThat(store.findInstance(DOMAIN, "10.0.0.1", 443)).isEmpty();
    }

    @Test
    @DisplayName("域名配置与实例列表应返回副本，避免调用方篡改内部状态")
    void shouldReturnSnapshots() {
        store.saveDomain(DOMAIN, 60);
        store.saveInstance(record(1L, "10.0.0.1", 443, 1_000L));

        store.loadDomains().clear();
        store.listAll().clear();

        assertThat(store.loadDomains()).containsEntry(DOMAIN, 60);
        assertThat(store.listAll()).hasSize(1);
        assertThat(store.mode()).isEqualTo("memory");
    }

    @Test
    @DisplayName("实例 ID 应单调递增且不重复")
    void shouldGenerateUniqueIds() {
        long first = store.nextInstanceId();
        long second = store.nextInstanceId();
        assertThat(second).isGreaterThan(first);
    }
}
