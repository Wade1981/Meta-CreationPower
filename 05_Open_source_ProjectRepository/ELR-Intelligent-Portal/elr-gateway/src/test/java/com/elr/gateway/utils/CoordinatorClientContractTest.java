package com.elr.gateway.utils;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.util.Map;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * {@link CoordinatorClient} 与服务端契约测试。
 *
 * <p>重点校验：客户端请求路径必须包含 {@code /api} 前缀（之前这里出现过真实 bug），
 * 以及后端可用性探测、Token 透传、404 不误判为后端故障等行为。</p>
 */
class CoordinatorClientContractTest {

    private StubCoordinatorServer server;
    private CoordinatorClient client;

    @BeforeEach
    void setUp() throws Exception {
        server = new StubCoordinatorServer();
        client = new CoordinatorClient(server.baseUrl(), "");
    }

    @AfterEach
    void tearDown() {
        server.close();
    }

    @Test
    void isBackendAvailable_initiallyTrue() {
        assertThat(client.isBackendAvailable()).isTrue();
    }

    @Test
    void kvPathsIncludeApiPrefix() {
        client.putKv("k", "v", 0);
        assertThat(server.last().path()).isEqualTo("/api/kv/k");

        Optional<String> got = client.getKv("k");
        assertThat(got).hasValue("v");
        assertThat(server.last().method()).isEqualTo("GET");
        assertThat(server.last().path()).isEqualTo("/api/kv/k");

        client.deleteKv("k");
        assertThat(server.last().method()).isEqualTo("DELETE");
        assertThat(server.last().path()).isEqualTo("/api/kv/k");
    }

    @Test
    void hashPathsIncludeApiPrefix() {
        client.putHash("h", Map.of("a", "1"));
        assertThat(server.last().path()).isEqualTo("/api/hash/h");

        Map<String, String> all = client.getHash("h");
        assertThat(all).containsEntry("a", "1");
        assertThat(server.last().path()).isEqualTo("/api/hash/h");

        Optional<String> field = client.getHashField("h", "a");
        assertThat(field).hasValue("1");
        assertThat(server.last().path()).isEqualTo("/api/hash/h/a");

        Optional<Long> incr = client.hashIncr("h", "c", 5);
        assertThat(incr).hasValue(5L);
        assertThat(server.last().path()).isEqualTo("/api/hash/h/c/incr");
    }

    @Test
    void counterPathIncludesApiPrefix() {
        Optional<Long> v = client.incrCounter("c", 3);
        assertThat(v).hasValue(3L);
        assertThat(server.last().path()).isEqualTo("/api/counter/c/incr");
    }

    @Test
    void tokenIsSentAsHeader() throws Exception {
        server.close();
        server = new StubCoordinatorServer();
        server.requireToken("secret");
        client = new CoordinatorClient(server.baseUrl(), "secret");

        client.putKv("k", "v", 0);
        assertThat(server.last().token()).isEqualTo("secret");
    }

    @Test
    void backendUnavailableAfterServerFailure() {
        assertThat(client.isBackendAvailable()).isTrue();
        server.forceStatus(503);
        client.putKv("k", "v", 0);
        assertThat(client.isBackendAvailable()).isFalse();
    }

    @Test
    void notFoundDoesNotMarkBackendUnavailable() {
        client.getKv("missing");
        assertThat(client.isBackendAvailable()).isTrue();
    }
}
