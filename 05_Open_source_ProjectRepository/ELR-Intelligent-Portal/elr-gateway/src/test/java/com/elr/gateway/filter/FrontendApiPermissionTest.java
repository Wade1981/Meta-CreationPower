package com.elr.gateway.filter;

import org.junit.jupiter.api.Test;

import java.util.Set;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 新增能力单测：受限前端 API 令牌权限判定。
 * 验证「前端令牌只能读指定 /api/**，绝不能触碰 /gateway/** 管理端点」。
 */
class FrontendApiPermissionTest {

    private static final String MAPPING = "ui-config:read=GET:/api/ui-config/**";

    @Test
    void shortAliasAllowsOnlyMatchingApiGet() {
        Set<String> permissions = Set.of("ui-config:read");
        assertTrue(AuthFilter.hasFrontendApiPermission(permissions, "/api/ui-config/bundle", "GET", MAPPING));
        assertTrue(AuthFilter.hasFrontendApiPermission(permissions, "/api/ui-config/theme", "HEAD", MAPPING));
        assertFalse(AuthFilter.hasFrontendApiPermission(permissions, "/api/ui-config/bundle", "POST", MAPPING));
        assertFalse(AuthFilter.hasFrontendApiPermission(permissions, "/api/ui-config/bundle", "DELETE", MAPPING));
        assertFalse(AuthFilter.hasFrontendApiPermission(permissions, "/api/other/data", "GET", MAPPING));
    }

    @Test
    void explicitMethodAndPathRuleWorks() {
        Set<String> permissions = Set.of("GET:/api/ui-config/**");
        assertTrue(AuthFilter.hasFrontendApiPermission(permissions, "/api/ui-config/manifest", "GET", ""));
        assertFalse(AuthFilter.hasFrontendApiPermission(permissions, "/api/ui-config/manifest", "PUT", ""));
    }

    @Test
    void plainPathRuleIsReadOnly() {
        Set<String> permissions = Set.of("/api/ui-config/**");
        assertTrue(AuthFilter.hasFrontendApiPermission(permissions, "/api/ui-config/pages/home", "GET", ""));
        assertTrue(AuthFilter.hasFrontendApiPermission(permissions, "/api/ui-config/pages/home", "OPTIONS", ""));
        assertFalse(AuthFilter.hasFrontendApiPermission(permissions, "/api/ui-config/pages/home", "POST", ""));
    }

    @Test
    void managementPathsAreNeverAllowed() {
        Set<String> permissions = Set.of("ui-config:read", "/api/ui-config/**", "GET:/gateway/admin/routes");
        assertFalse(AuthFilter.hasFrontendApiPermission(permissions, "/gateway/admin/routes", "GET", MAPPING));
        assertFalse(AuthFilter.hasFrontendApiPermission(permissions, "/gateway/routes", "DELETE", MAPPING));
        assertFalse(AuthFilter.hasFrontendApiPermission(permissions, "/admin/auth/login", "GET", MAPPING));
        assertFalse(AuthFilter.hasFrontendApiPermission(permissions, "/actuator/health", "GET", MAPPING));
        assertFalse(AuthFilter.hasFrontendApiPermission(permissions, "/api/register", "POST", MAPPING));
    }

    @Test
    void emptyOrNonApiPermissionsAreRejected() {
        assertFalse(AuthFilter.hasFrontendApiPermission(Set.of(), "/api/ui-config/bundle", "GET", MAPPING));
        assertFalse(AuthFilter.hasFrontendApiPermission(Set.of("ROUTE_ADMIN"), "/api/ui-config/bundle", "GET", MAPPING));
        assertFalse(AuthFilter.hasFrontendApiPermission(Set.of("ui-config:read"), null, "GET", MAPPING));
        assertFalse(AuthFilter.hasFrontendApiPermission(null, "/api/ui-config/bundle", "GET", MAPPING));
    }
}
