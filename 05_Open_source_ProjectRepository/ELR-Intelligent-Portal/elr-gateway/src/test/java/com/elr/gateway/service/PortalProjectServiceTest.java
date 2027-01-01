package com.elr.gateway.service;

import com.elr.gateway.controller.ApiKeyManagementController;
import com.elr.gateway.controller.GatewayAdminController;
import com.elr.gateway.controller.GatewayManagementController;
import com.elr.gateway.entity.GatewayRouteEntity;
import com.elr.gateway.filter.AuthFilter;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.api.io.TempDir;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.http.ResponseEntity;
import reactor.core.publisher.Mono;

import java.nio.file.Path;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/**
 * 新增能力单测：项目档案运行时配置、项目网关路由对账与脱敏运行报告。
 */
@ExtendWith(MockitoExtension.class)
class PortalProjectServiceTest {

    @TempDir
    Path tempDir;

    @Mock
    private GatewayManagementController management;
    @Mock
    private GatewayAdminController adminController;
    @Mock
    private ApiKeyManagementController apiKeyController;
    @Mock
    private DynamicRouteService dynamicRouteService;
    @Mock
    private ServiceRegistry serviceRegistry;
    @Mock
    private AuthFilter authFilter;

    private PortalProjectStore store;
    private PortalProjectService service;

    @BeforeEach
    void setUp() {
        store = new PortalProjectStore(tempDir.resolve("portal-projects.json").toString());
        service = new PortalProjectService(store, management, adminController,
                apiKeyController, dynamicRouteService, serviceRegistry);
        service.setAuthFilter(authFilter);
    }

    @Test
    void defaultsContainOnlyElrProject() {
        Map<String, Object> list = service.listProjects();
        assertEquals(true, list.get("success"));
        assertEquals(1, list.get("count"));
        assertEquals("elr", list.get("activeProjectId"));
        assertEquals(true, service.getProject("elr").get("success"));
        assertEquals(false, service.getProject("partner").get("success"));
    }

    @Test
    void upsertPersistsAndRefusesActiveProjectRemoval() {
        Map<String, Object> res = service.upsert("partner",
                Map.of("displayName", "ELR 合作项目 · 智能门户", "portal", Map.of("pageTitle", "ELR 合作项目运行总览")),
                "管理员");
        assertEquals(true, res.get("success"));
        assertEquals("ELR 合作项目运行总览",
                ((Map<?, ?>) service.getProject("partner").get("project")).get("portal") instanceof Map<?, ?> p
                        ? p.get("pageTitle") : null);
        assertEquals(false, service.remove("elr", "管理员").get("success"));
        assertEquals(true, service.remove("partner", "管理员").get("success"));
    }

    @Test
    void applyGatewayReconcilesOnlyProjectScopedRoutesAndReloads() {
        GatewayRouteEntity stale = new GatewayRouteEntity();
        stale.setRouteId("route-partner-stale");
        when(management.getRoutes()).thenReturn(Mono.just(ResponseEntity.ok(
                Map.of("success", true, "routes", List.of(stale)))));
        when(management.addRoute(any())).thenReturn(Mono.just(ResponseEntity.ok(Map.of("success", true))));
        when(management.deleteRoute("route-partner-stale"))
                .thenReturn(Mono.just(ResponseEntity.ok(Map.of("success", true))));
        when(management.reloadRoutes()).thenReturn(Mono.just(ResponseEntity.ok(Map.of("success", true))));

        Map<String, Object> desired = Map.of(
                "gateway", Map.of("routeIdPrefix", "route-partner-", "routes", List.of(
                        Map.of("routeId", "route-partner-ui-config", "pathPattern", "/api/ui-config/**"))));
        service.upsert("partner", desired, "管理员");
        Map<String, Object> result = service.applyGateway("partner", "管理员");

        assertEquals(true, result.get("success"));
        assertEquals(List.of("route-partner-ui-config"), result.get("registered"));
        assertEquals(List.of("route-partner-stale"), result.get("revoked"));
        verify(management, never()).deleteRoute(eq("route-elr-default"));
        verify(authFilter).reloadWhitelist();
    }

    @Test
    void applyGatewayRejectsRouteOutsideProjectPrefix() {
        GatewayRouteEntity none = new GatewayRouteEntity();
        none.setRouteId("route-elr-keep");
        when(management.getRoutes()).thenReturn(Mono.just(ResponseEntity.ok(
                Map.of("success", true, "routes", List.of(none)))));
        service.upsert("partner", Map.of("gateway", Map.of("routeIdPrefix", "route-partner-",
                "routes", List.of(Map.of("routeId", "route-elr-hijack")))), "管理员");
        Map<String, Object> result = service.applyGateway("partner", "管理员");
        assertEquals(false, result.get("success"));
        verify(management, never()).addRoute(any());
    }

    @Test
    void activateSwitchesActiveProject() {
        service.upsert("partner", Map.of("displayName", "ELR 合作项目"), "管理员");
        when(management.getRoutes()).thenReturn(Mono.just(ResponseEntity.ok(
                Map.of("success", true, "routes", List.of()))));
        when(management.reloadRoutes()).thenReturn(Mono.just(ResponseEntity.ok(Map.of("success", true))));
        Map<String, Object> result = service.activate("partner", "管理员");
        assertEquals(true, result.get("success"));
        assertEquals("partner", result.get("activeProjectId"));
        assertEquals("partner", service.listProjects().get("activeProjectId"));
    }

    @Test
    @SuppressWarnings("unchecked")
    void reportIsSanitizedAndNonTechnicalFriendly() {
        service.upsert("partner", Map.of("displayName", "ELR 合作项目"), "管理员");
        GatewayRouteEntity r = new GatewayRouteEntity();
        r.setRouteId("route-partner-ui-config");
        r.setRouteName("动态内容与UI配置分发");
        r.setPathPattern("/api/ui-config/**");
        r.setServiceName("partner-frontend-center");
        r.setServiceUrl("http://user:secret@127.0.0.1:6288");
        r.setRequireAuth(true);
        r.setStatus(true);

        when(adminController.getRouteStatus()).thenReturn(Mono.just(
                Map.of("status", "RUNNING", "routeCount", 1, "refreshInterval", 30000)));
        when(management.getRoutes()).thenReturn(Mono.just(ResponseEntity.ok(
                Map.of("success", true, "routes", List.of(r)))));
        when(adminController.getServices()).thenReturn(Mono.just(ResponseEntity.ok(
                Map.of("success", true, "services", List.of(Map.of("name", "partner-frontend-center", "port", 6288))))));
        when(apiKeyController.list()).thenReturn(Mono.just(ResponseEntity.ok(
                Map.of("success", true, "data", List.of(Map.of(
                        "keyId", "elr-1", "keyName", "partner-cend-weapp",
                        "clientType", "API_CLIENT", "permissions", "ui-config:read", "status", 1))))));

        Map<String, Object> report = service.report("partner");
        assertEquals(true, report.get("success"));
        assertEquals("elr.portal.report/v1", report.get("schema"));
        Map<String, Object> summary = (Map<String, Object>) report.get("summary");
        assertEquals("运行正常", summary.get("gatewayStatus"));
        assertEquals(1, summary.get("projectRouteCount"));
        assertEquals(1, summary.get("projectTokenCount"));
        String json = report.toString();
        assertFalse(json.contains("secret@"), "报告不得包含 URL 中的访问凭据");
        assertFalse(json.contains("keySecret"), "报告不得包含密钥明文");
        assertTrue(json.contains("动态内容与UI配置分发"));
    }

    @Test
    void auditRecordsOperations() {
        service.upsert("partner", Map.of("displayName", "ELR 合作项目"), "管理员");
        Map<String, Object> audit = service.audit(5);
        assertEquals(true, audit.get("success"));
        assertEquals(1, ((List<?>) audit.get("events")).size());
    }
}
