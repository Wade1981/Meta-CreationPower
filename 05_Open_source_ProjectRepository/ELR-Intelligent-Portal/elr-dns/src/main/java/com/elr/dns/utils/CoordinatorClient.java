package com.elr.dns.utils;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Collections;
import java.util.HashMap;
import java.util.Map;
import java.util.Optional;

/**
 * 自研协调服务 HTTP 客户端（基于 JDK HttpClient）。
 *
 * <p>与 elr-gateway 中的实现同构；两个模块暂无公共依赖，故各自维护一份，
 * 避免引入新的共享模块破坏现有工程结构。</p>
 */
public class CoordinatorClient {

    private static final Logger log = LoggerFactory.getLogger(CoordinatorClient.class);

    /** 协调服务 REST API 前缀，需与 {@code CoordinatorController} 的 {@code @RequestMapping} 保持一致。 */
    private static final String API_PREFIX = "/api";

    private final HttpClient http;
    private final String baseUrl;
    private final String token;
    private final ObjectMapper objectMapper;

    public CoordinatorClient(String baseUrl, String token) {
        this.baseUrl = baseUrl.endsWith("/") ? baseUrl.substring(0, baseUrl.length() - 1) : baseUrl;
        this.token = token;
        this.objectMapper = new ObjectMapper();
        this.http = HttpClient.newBuilder()
                .connectTimeout(Duration.ofSeconds(5))
                .build();
    }

    // ===================== Hash =====================

    public Map<String, String> getHash(String key) {
        HttpResponse<String> resp = send(request("/hash/" + encode(key)).GET().build());
        if (resp == null || resp.statusCode() != 200) {
            return Collections.emptyMap();
        }
        return extractHash(resp.body());
    }

    public Optional<String> getHashField(String key, String field) {
        HttpResponse<String> resp = send(request("/hash/" + encode(key) + "/" + encode(field)).GET().build());
        if (resp == null || resp.statusCode() == 404) {
            return Optional.empty();
        }
        if (resp.statusCode() >= 200 && resp.statusCode() < 300) {
            return extractString(resp.body(), "value");
        }
        return Optional.empty();
    }

    public boolean putHashField(String key, String field, String value) {
        String body = json(Map.of("value", value));
        HttpResponse<String> resp = send(request("/hash/" + encode(key) + "/" + encode(field))
                .PUT(HttpRequest.BodyPublishers.ofString(body, StandardCharsets.UTF_8))
                .header("Content-Type", "application/json")
                .build());
        return resp != null && resp.statusCode() >= 200 && resp.statusCode() < 300;
    }

    public boolean deleteHashField(String key, String field) {
        HttpResponse<String> resp = send(request("/hash/" + encode(key) + "/" + encode(field)).DELETE().build());
        return resp != null && resp.statusCode() >= 200 && resp.statusCode() < 300;
    }

    // ===================== Counter =====================

    public Optional<Long> incrCounter(String key, long delta) {
        String body = json(Map.of("delta", delta));
        HttpResponse<String> resp = send(request("/counter/" + encode(key) + "/incr")
                .POST(HttpRequest.BodyPublishers.ofString(body, StandardCharsets.UTF_8))
                .header("Content-Type", "application/json")
                .build());
        if (resp == null || resp.statusCode() != 200) {
            return Optional.empty();
        }
        return extractCounter(resp.body());
    }

    // ===================== internals =====================

    private HttpRequest.Builder request(String path) {
        HttpRequest.Builder builder = HttpRequest.newBuilder()
                .uri(URI.create(baseUrl + API_PREFIX + path))
                .timeout(Duration.ofSeconds(5));
        if (token != null && !token.isBlank()) {
            builder.header("X-ELR-Token", token);
        }
        return builder;
    }

    private HttpResponse<String> send(HttpRequest req) {
        try {
            return http.send(req, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
        } catch (IOException | InterruptedException e) {
            if (log.isDebugEnabled()) {
                log.debug("协调服务请求失败: {}", e.getMessage());
            }
            return null;
        }
    }

    private String encode(String value) {
        return java.net.URLEncoder.encode(value, StandardCharsets.UTF_8);
    }

    private String json(Object value) {
        try {
            return objectMapper.writeValueAsString(value);
        } catch (Exception e) {
            throw new IllegalStateException("JSON 序列化失败", e);
        }
    }

    private Optional<String> extractString(String body, String field) {
        try {
            JsonNode node = objectMapper.readTree(body);
            JsonNode value = node.get(field);
            return value == null || value.isNull() ? Optional.empty() : Optional.of(value.asText());
        } catch (Exception e) {
            return Optional.empty();
        }
    }

    private Map<String, String> extractHash(String body) {
        try {
            JsonNode node = objectMapper.readTree(body);
            JsonNode fields = node.get("fields");
            if (fields == null || !fields.isObject()) {
                return Collections.emptyMap();
            }
            Map<String, String> result = new HashMap<>();
            fields.fields().forEachRemaining(e -> result.put(e.getKey(), e.getValue().asText()));
            return result;
        } catch (Exception e) {
            return Collections.emptyMap();
        }
    }

    private Optional<Long> extractCounter(String body) {
        try {
            JsonNode node = objectMapper.readTree(body);
            JsonNode value = node.get("value");
            return value == null || !value.canConvertToLong() ? Optional.empty() : Optional.of(value.asLong());
        } catch (Exception e) {
            return Optional.empty();
        }
    }
}
