package com.elr.gateway.controller;

import com.elr.gateway.service.PortalProjectService;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.mock.http.server.reactive.MockServerHttpRequest;
import org.springframework.mock.web.server.MockServerWebExchange;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/**
 * 新增能力单测：/gateway/admin/portal 端点委托与操作人身份头。
 */
@ExtendWith(MockitoExtension.class)
class GatewayAdminPortalControllerTest {

    @Mock
    private PortalProjectService service;

    @InjectMocks
    private GatewayAdminPortalController controller;

    private static MockServerWebExchange exchange(String user) {
        return MockServerWebExchange.from(MockServerHttpRequest.get("/gateway/admin/portal/projects")
                .header("X-User-Id", user).build());
    }

    @Test
    void delegatesListActiveReportAndAudit() {
        Map<String, Object> ok = Map.of("success", true);
        when(service.listProjects()).thenReturn(ok);
        when(service.activeProject()).thenReturn(ok);
        when(service.report("partner")).thenReturn(ok);
        when(service.audit(10)).thenReturn(ok);

        assertEquals(true, controller.list().block().get("success"));
        assertEquals(true, controller.active().block().get("success"));
        assertEquals(true, controller.report("partner").block().get("success"));
        assertEquals(true, controller.audit(10).block().get("success"));
    }

    @Test
    void usesInjectedOperatorIdentity() {
        Map<String, Object> ok = Map.of("success", true);
        when(service.upsert("partner", Map.of("projectId", "partner", "displayName", "ELR 合作项目"), "管理员")).thenReturn(ok);
        when(service.activate("partner", "管理员")).thenReturn(ok);
        when(service.applyGateway("partner", "管理员")).thenReturn(ok);
        when(service.remove("partner", "管理员")).thenReturn(ok);

        var req = exchange("管理员").getRequest();
        assertEquals(true, controller.create(Map.of("projectId", "partner", "displayName", "ELR 合作项目"), req).block().get("success"));
        assertEquals(true, controller.activate("partner", req).block().get("success"));
        assertEquals(true, controller.apply("partner", req).block().get("success"));
        assertEquals(true, controller.remove("partner", req).block().get("success"));
        verify(service).activate("partner", "管理员");
    }
}
