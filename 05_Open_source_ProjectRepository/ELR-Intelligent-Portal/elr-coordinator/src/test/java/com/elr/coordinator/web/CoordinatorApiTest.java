package com.elr.coordinator.web;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.client.TestRestTemplate;
import org.springframework.http.*;

import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * 协调服务 REST 接口集成测试。
 *
 * <p>随机端口启动完整 Spring Boot 应用，覆盖 health / kv / hash / counter / keys /
 * 参数校验，以及 incr 接口不带 Content-Type 的回归场景。</p>
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class CoordinatorApiTest {

    private static final String API = "/api";

    @Autowired
    private TestRestTemplate rest;

    @Test
    void health() {
        ResponseEntity<Map> resp = rest.getForEntity(API + "/health", Map.class);
        assertThat(resp.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertThat(resp.getBody()).containsEntry("status", "UP");
    }

    @Test
    void kvLifecycle() {
        String url = API + "/kv/api-test:k1";
        rest.put(url, Map.of("value", "v1", "ttlSeconds", 0));

        ResponseEntity<Map> get = rest.getForEntity(url, Map.class);
        assertThat(get.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertThat(get.getBody()).containsEntry("value", "v1");

        ResponseEntity<Void> head = rest.exchange(url, HttpMethod.HEAD, null, Void.class);
        assertThat(head.getStatusCode()).isEqualTo(HttpStatus.OK);

        rest.delete(url);
        assertThat(rest.getForEntity(url, Map.class).getStatusCode()).isEqualTo(HttpStatus.NOT_FOUND);
    }

    @Test
    void kvTtl() throws InterruptedException {
        String url = API + "/kv/api-test:ttl";
        rest.put(url, Map.of("value", "x", "ttlSeconds", 1));
        assertThat(rest.getForEntity(url, Map.class).getStatusCode()).isEqualTo(HttpStatus.OK);

        Thread.sleep(1100);
        assertThat(rest.getForEntity(url, Map.class).getStatusCode()).isEqualTo(HttpStatus.NOT_FOUND);
    }

    @Test
    void hashAndIncr() {
        String hashUrl = API + "/hash/api-test:h";
        rest.put(hashUrl, Map.of("fields", Map.of("a", "1", "b", "2")));

        Map body = rest.getForEntity(hashUrl, Map.class).getBody();
        assertThat(body).containsKey("fields");
        assertThat((Map) body.get("fields")).containsEntry("a", "1");

        rest.put(hashUrl + "/a", Map.of("value", "9"));
        assertThat(rest.getForEntity(hashUrl + "/a", Map.class).getBody())
                .containsEntry("value", "9");

        ResponseEntity<Map> incr1 = rest.postForEntity(hashUrl + "/c/incr", Map.of("delta", 5), Map.class);
        assertThat(incr1.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertThat(incr1.getBody()).containsEntry("value", 5);

        ResponseEntity<Map> incr2 = rest.postForEntity(hashUrl + "/c/incr", Map.of("delta", 5), Map.class);
        assertThat(incr2.getBody()).containsEntry("value", 10);
    }

    @Test
    void counter() {
        String url = API + "/counter/api-test:c/incr";
        assertThat(rest.postForEntity(url, Map.of("delta", 3), Map.class).getBody())
                .containsEntry("value", 3);
        assertThat(rest.postForEntity(url, Map.of("delta", 4), Map.class).getBody())
                .containsEntry("value", 7);
    }

    @Test
    void incrWithoutBodyOrContentType_shouldDefaultToOne() {
        String url = API + "/counter/api-test:empty/incr";
        HttpHeaders headers = new HttpHeaders();
        headers.setContentType(MediaType.APPLICATION_FORM_URLENCODED);
        ResponseEntity<Map> resp = rest.postForEntity(url, new HttpEntity<>("", headers), Map.class);
        assertThat(resp.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertThat(resp.getBody()).containsEntry("value", 1);
    }

    @Test
    void keys() {
        rest.put(API + "/kv/api-test:keys:a", Map.of("value", "1", "ttlSeconds", 0));
        rest.put(API + "/kv/api-test:keys:b", Map.of("value", "2", "ttlSeconds", 0));

        Map body = rest.getForEntity(API + "/kv?prefix=api-test:keys:", Map.class).getBody();
        assertThat((List<String>) body.get("keys"))
                .contains("api-test:keys:a", "api-test:keys:b");
    }

    @Test
    void putKvWithoutValue_shouldReturn400() {
        ResponseEntity<Map> resp = rest.exchange(
                API + "/kv/api-test:bad", HttpMethod.PUT,
                new HttpEntity<>(Map.of("ttlSeconds", 5)),
                Map.class);
        assertThat(resp.getStatusCode()).isEqualTo(HttpStatus.BAD_REQUEST);
    }
}
