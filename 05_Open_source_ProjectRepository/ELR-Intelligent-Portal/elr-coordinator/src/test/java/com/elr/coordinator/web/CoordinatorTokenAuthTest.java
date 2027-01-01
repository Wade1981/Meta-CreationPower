package com.elr.coordinator.web;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.client.TestRestTemplate;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * 协调服务访问令牌鉴权测试。
 */
@SpringBootTest(
        webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
        properties = "elr.coordinator.token=secret")
class CoordinatorTokenAuthTest {

    @Autowired
    private TestRestTemplate rest;

    @Test
    void missingToken_shouldReturn401() {
        ResponseEntity<String> resp = rest.getForEntity("/api/kv/auth-test", String.class);
        assertThat(resp.getStatusCode()).isEqualTo(HttpStatus.UNAUTHORIZED);
    }

    @Test
    void wrongToken_shouldReturn401() {
        HttpHeaders headers = new HttpHeaders();
        headers.set("X-ELR-Token", "wrong");
        ResponseEntity<String> resp = rest.exchange(
                "/api/kv/auth-test", HttpMethod.GET, new HttpEntity<>(headers), String.class);
        assertThat(resp.getStatusCode()).isEqualTo(HttpStatus.UNAUTHORIZED);
    }

    @Test
    void correctToken_shouldPassAuthAndHitResource() {
        HttpHeaders headers = new HttpHeaders();
        headers.set("X-ELR-Token", "secret");
        ResponseEntity<String> resp = rest.exchange(
                "/api/kv/auth-test", HttpMethod.GET, new HttpEntity<>(headers), String.class);
        // 鉴权已通过；资源不存在，所以返回 404
        assertThat(resp.getStatusCode()).isEqualTo(HttpStatus.NOT_FOUND);
    }

    @Test
    void healthAlwaysOpenEvenWithToken() {
        ResponseEntity<String> resp = rest.getForEntity("/api/health", String.class);
        assertThat(resp.getStatusCode()).isEqualTo(HttpStatus.OK);
    }
}
