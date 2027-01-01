package com.elr.dns.service.store;

import com.elr.dns.utils.CoordinatorClient;
import com.elr.dns.utils.StubCoordinatorServer;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * {@link HttpInstanceStore} 与协调服务交互测试。
 */
class HttpInstanceStoreTest {

    private StubCoordinatorServer server;
    private HttpInstanceStore store;

    @BeforeEach
    void setUp() throws Exception {
        server = new StubCoordinatorServer();
        store = new HttpInstanceStore(new CoordinatorClient(server.baseUrl(), ""), "elr:dns:");
    }

    @AfterEach
    void tearDown() {
        server.close();
    }

    @Test
    void nextInstanceIdIncrements() {
        assertThat(store.nextInstanceId()).isEqualTo(1L);
        assertThat(store.nextInstanceId()).isEqualTo(2L);
        assertThat(store.nextInstanceId()).isEqualTo(3L);
    }

    @Test
    void saveDomainAndLoadDomains() {
        store.saveDomain("svc.local", 60);
        store.saveDomain("api.local", 120);

        Map<String, Integer> domains = store.loadDomains();
        assertThat(domains).containsEntry("svc.local", 60);
        assertThat(domains).containsEntry("api.local", 120);
    }

    @Test
    void saveAndListInstances() {
        ServiceInstanceRecord r1 = new ServiceInstanceRecord(
                store.nextInstanceId(), "svc.local", "10.0.0.1", 80, 5, "bj", true);
        store.saveInstance(r1);

        List<ServiceInstanceRecord> all = store.listAll();
        assertThat(all).hasSize(1);
        assertThat(all.get(0).ipAddress()).isEqualTo("10.0.0.1");
        assertThat(all.get(0).domainName()).isEqualTo("svc.local");

        List<ServiceInstanceRecord> byDomain = store.listByDomain("svc.local");
        assertThat(byDomain).hasSize(1);
    }

    @Test
    void updateHealth() {
        ServiceInstanceRecord r = new ServiceInstanceRecord(
                store.nextInstanceId(), "svc.local", "10.0.0.2", 8080, 3, "sh", true);
        store.saveInstance(r);

        assertThat(store.updateHealth(r.id(), false)).isTrue();
        List<ServiceInstanceRecord> all = store.listAll();
        assertThat(all.get(0).healthy()).isFalse();

        assertThat(store.updateHealth(99999L, true)).isFalse();
    }
}
