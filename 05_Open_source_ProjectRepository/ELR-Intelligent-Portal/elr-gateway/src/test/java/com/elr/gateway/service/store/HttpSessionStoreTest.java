package com.elr.gateway.service.store;

import com.elr.gateway.service.SessionManager;
import com.elr.gateway.utils.CoordinatorClient;
import com.elr.gateway.utils.StubCoordinatorServer;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.SerializationFeature;
import com.fasterxml.jackson.datatype.jsr310.JavaTimeModule;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.time.LocalDateTime;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * {@link HttpSessionStore} 与协调服务交互测试。
 */
class HttpSessionStoreTest {

    private static final ObjectMapper MAPPER = new ObjectMapper()
            .registerModule(new JavaTimeModule())
            .disable(SerializationFeature.WRITE_DATES_AS_TIMESTAMPS);

    private StubCoordinatorServer server;
    private HttpSessionStore store;

    @BeforeEach
    void setUp() throws Exception {
        server = new StubCoordinatorServer();
        store = new HttpSessionStore(new CoordinatorClient(server.baseUrl(), ""), "elr:gw:session:");
    }

    @AfterEach
    void tearDown() {
        server.close();
    }

    private SessionManager.SessionInfo session(String token, String username) {
        LocalDateTime now = LocalDateTime.now();
        return new SessionManager.SessionInfo(
                token, username, username, "web",
                now, now.plusHours(1), "test");
    }

    private String json(SessionManager.SessionInfo session) {
        try {
            return MAPPER.writeValueAsString(session);
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }

    @Test
    void saveWritesTokenAndUserKeys() {
        store.save(session("t1", "u1"));

        assertThat(server.kv()).containsKey("elr:gw:session:token:t1");
        assertThat(server.kv()).containsKey("elr:gw:session:user:u1");
    }

    @Test
    void findReturnsSession() {
        store.save(session("t2", "u2"));

        SessionManager.SessionInfo found = store.find("t2");
        assertThat(found).isNotNull();
        assertThat(found.getSessionToken()).isEqualTo("t2");
        assertThat(found.getUsername()).isEqualTo("u2");
    }

    @Test
    void expiredSessionIsRemovedAndReturnsNull() throws Exception {
        SessionManager.SessionInfo expired = new SessionManager.SessionInfo(
                "t3", "u3", "u3", "web",
                LocalDateTime.now().minusHours(1), LocalDateTime.now().minusHours(1), "test");
        // 绕过 save() 的过期检查，直接写过期会话到协调服务
        server.kv().put("elr:gw:session:token:t3", MAPPER.writeValueAsString(expired));

        assertThat(store.find("t3")).isNull();
        assertThat(server.kv()).doesNotContainKey("elr:gw:session:token:t3");
    }

    @Test
    void deleteRemovesTokenAndUserKeys() {
        store.save(session("t4", "u4"));
        store.delete("t4");

        assertThat(server.kv()).doesNotContainKey("elr:gw:session:token:t4");
        assertThat(server.kv()).doesNotContainKey("elr:gw:session:user:u4");
    }

    @Test
    void findByUsernameReturnsSession() {
        store.save(session("t5", "u5"));

        SessionManager.SessionInfo found = store.findByUsername("u5");
        assertThat(found).isNotNull();
        assertThat(found.getSessionToken()).isEqualTo("t5");
    }

    @Test
    void existsByUsername() {
        store.save(session("t6", "u6"));
        assertThat(store.existsByUsername("u6")).isTrue();
        assertThat(store.existsByUsername("nobody")).isFalse();
    }

    @Test
    void sizeReturnsTokenCount() {
        store.save(session("t7", "u7"));
        assertThat(store.size()).isEqualTo(1);
    }
}
