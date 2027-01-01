package com.elr.gateway.service;

import com.elr.gateway.entity.ApiKeyPrincipal;
import org.junit.jupiter.api.Test;

import java.util.Set;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;

/** 高并发鉴权快速路径：内存命中、IP 绑定与核销失效。 */
class ApiKeyFastPathTest {

    private static final String RAW_KEY = "elk_test:secret-value";

    private final ApiKeyService service = new ApiKeyService();

    private static ApiKeyPrincipal principal(String permissions, boolean admin) {
        return new ApiKeyPrincipal("elk_test", "partner-cend", "partner", "MINIPROGRAM",
                Set.of(permissions), admin ? "API_ADMIN" : "API_CLIENT", admin);
    }

    @Test
    void missBeforeRemember() {
        assertNull(service.peekAuthenticated(RAW_KEY, "10.0.0.1"));
    }

    @Test
    void hitOnlyForSameKeyAndIp() {
        ApiKeyPrincipal p = principal("GET:/api/culture/**", false);
        service.rememberAuthenticated(RAW_KEY, "10.0.0.1", p);

        assertSame(p, service.peekAuthenticated(RAW_KEY, "10.0.0.1"));
        assertNull(service.peekAuthenticated(RAW_KEY, "10.0.0.2"), "不同来源 IP 不得复用认证缓存");
        assertNull(service.peekAuthenticated("elk_test:wrong-secret", "10.0.0.1"), "错误密钥不得命中缓存");
        assertNull(service.peekAuthenticated(RAW_KEY, null));
    }

    @Test
    void evictInvalidatesFastPathImmediately() {
        ApiKeyPrincipal p = principal("ui-config:read", false);
        service.rememberAuthenticated(RAW_KEY, "10.0.0.1", p);
        assertSame(p, service.peekAuthenticated(RAW_KEY, "10.0.0.1"));

        service.evict("elk_test");
        assertNull(service.peekAuthenticated(RAW_KEY, "10.0.0.1"), "核销后快速缓存必须立即失效");
    }

    @Test
    void remembersLatestPermissions() {
        service.rememberAuthenticated(RAW_KEY, "10.0.0.1", principal("GET:/api/culture/**", false));
        ApiKeyPrincipal updated = principal("*", true);
        service.rememberAuthenticated(RAW_KEY, "10.0.0.1", updated);

        ApiKeyPrincipal cached = service.peekAuthenticated(RAW_KEY, "10.0.0.1");
        assertEquals(updated, cached);
    }
}
