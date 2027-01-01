package com.elr.gateway.controller;

import com.elr.gateway.service.ApiKeyService;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import reactor.core.publisher.Mono;

import java.time.LocalDateTime;
import java.time.format.DateTimeParseException;
import java.util.HashMap;
import java.util.Map;

/**
 * API Key 管理接口（属于配置 API 的一部分）。
 *
 * <p>集群内节点 / CI / 第三方需要以机器凭证调用网关配置接口，本控制器提供密钥的发放与回收。
 * 路径位于 {@code /gateway/**} 之下，由 {@code LocalEndpointAuthWebFilter} 强制要求管理权限。</p>
 *
 * <p><b>安全约定：</b>明文密钥仅在创建响应中返回一次，列表接口永不返回密钥本体。</p>
 */
@RestController
@RequestMapping("/gateway/api-keys")
@Slf4j
public class ApiKeyManagementController {

    @Autowired
    private ApiKeyService apiKeyService;

    /**
     * 查询密钥列表（不含密钥本体）。
     */
    @GetMapping
    public Mono<ResponseEntity<Map<String, Object>>> list() {
        return Mono.create(emitter -> {
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);
            result.put("data", apiKeyService.listKeys());
            emitter.success(ResponseEntity.ok(result));
        });
    }

    /**
     * 创建密钥。
     *
     * <p>请求体示例：</p>
     * <pre>
     * {
     *   "keyName": "ci-deploy",
     *   "serviceName": "elr-gateway",
     *   "clientType": "service",
     *   "permissions": "ROUTE_ADMIN",
     *   "ipWhitelist": "10.0.*,192.168.1.10",
     *   "rateLimit": 200,
     *   "expiresAt": "2027-01-01T00:00"
     * }
     * </pre>
     */
    @PostMapping
    public Mono<ResponseEntity<Map<String, Object>>> create(@RequestBody Map<String, Object> body) {
        return Mono.create(emitter -> {
            Map<String, Object> result = new HashMap<>();
            try {
                LocalDateTime expiresAt = parseDateTime(asString(body.get("expiresAt")));
                ApiKeyService.CreatedKey created = apiKeyService.createKey(
                        asString(body.get("keyName")),
                        asString(body.get("serviceName")),
                        asString(body.get("clientType")),
                        asString(body.get("permissions")),
                        asString(body.get("ipWhitelist")),
                        asInt(body.get("rateLimit")),
                        expiresAt,
                        asString(body.get("creator")));

                result.put("success", true);
                result.put("message", "密钥创建成功，请立即保存，明文密钥仅此一次可见");
                result.put("data", Map.of(
                        "keyId", created.keyId(),
                        "keyName", created.keyName() == null ? "" : created.keyName(),
                        "apiKey", created.rawKey()));
                emitter.success(ResponseEntity.ok(result));
            } catch (IllegalArgumentException e) {
                result.put("success", false);
                result.put("message", e.getMessage());
                emitter.success(ResponseEntity.badRequest().body(result));
            } catch (Exception e) {
                log.error("创建 API Key 失败: {}", e.getMessage());
                result.put("success", false);
                result.put("message", "创建失败: " + e.getMessage());
                emitter.success(ResponseEntity.internalServerError().body(result));
            }
        });
    }

    /**
     * 启用 / 停用密钥：{@code enabled=true} 启用，{@code false} 停用。
     */
    @PostMapping("/{keyId}/status")
    public Mono<ResponseEntity<Map<String, Object>>> updateStatus(@PathVariable String keyId,
                                                                 @RequestBody(required = false) Map<String, Object> body) {
        return Mono.create(emitter -> {
            boolean enabled = body == null || !Boolean.FALSE.equals(firstBoolean(body, "enabled", "status"));
            boolean updated = apiKeyService.updateStatus(keyId, enabled);
            Map<String, Object> result = new HashMap<>();
            result.put("success", updated);
            result.put("message", updated
                    ? (enabled ? "密钥已启用" : "密钥已停用")
                    : "密钥不存在");
            emitter.success(updated ? ResponseEntity.ok(result)
                    : ResponseEntity.status(404).body(result));
        });
    }

    /**
     * 删除密钥。
     */
    @DeleteMapping("/{keyId}")
    public Mono<ResponseEntity<Map<String, Object>>> delete(@PathVariable String keyId) {
        return Mono.create(emitter -> {
            boolean deleted = apiKeyService.deleteKey(keyId);
            Map<String, Object> result = new HashMap<>();
            result.put("success", deleted);
            result.put("message", deleted ? "密钥已删除" : "密钥不存在");
            emitter.success(deleted ? ResponseEntity.ok(result)
                    : ResponseEntity.status(404).body(result));
        });
    }

    // ------------------------------------------------------------------

    private static Boolean firstBoolean(Map<String, Object> body, String... keys) {
        for (String key : keys) {
            Object value = body.get(key);
            if (value instanceof Boolean b) {
                return b;
            }
            if (value instanceof String s && !s.isBlank()) {
                return Boolean.parseBoolean(s.trim());
            }
            if (value instanceof Number n) {
                return n.intValue() != 0;
            }
        }
        return null;
    }

    private static String asString(Object value) {
        return value == null ? null : String.valueOf(value);
    }

    /** 兼容 JSON 数字与字符串两种端口 / 限流写法，避免 ClassCastException。 */
    private static Integer asInt(Object value) {
        if (value == null) {
            return null;
        }
        if (value instanceof Number n) {
            return n.intValue();
        }
        try {
            return Integer.parseInt(String.valueOf(value).trim());
        } catch (NumberFormatException e) {
            return null;
        }
    }

    private static LocalDateTime parseDateTime(String raw) {
        if (raw == null || raw.isBlank()) {
            return null;
        }
        String value = raw.trim();
        try {
            // 支持 2027-01-01T00:00 与 2027-01-01T00:00:00
            return value.length() <= 16 ? LocalDateTime.parse(value + ":00") : LocalDateTime.parse(value);
        } catch (DateTimeParseException e) {
            log.warn("expiresAt 解析失败，忽略过期时间: {}", raw);
            return null;
        }
    }
}
