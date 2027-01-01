package com.elr.gateway.controller;

import com.elr.gateway.filter.AuthFilter;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.http.ResponseEntity;
import reactor.core.publisher.Mono;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/**
 * 新增能力单测：/gateway/admin/routes 委托既有实现，原端点行为不变。
 */
@ExtendWith(MockitoExtension.class)
class GatewayAdminRoutesControllerTest {

    private static final ResponseEntity<Map<String, Object>> OK =
            ResponseEntity.ok(Map.of("success", true));

    @Mock
    private GatewayManagementController management;

    @Mock
    private AuthFilter authFilter;

    @InjectMocks
    private GatewayAdminRoutesController controller;

    @Test
    void delegatesCrudToExistingManagementController() {
        Map<String, Object> body = Map.of("routeId", "r1");
        when(management.getRoutes()).thenReturn(Mono.just(OK));
        when(management.getRoute("r1")).thenReturn(Mono.just(OK));
        when(management.addRoute(body)).thenReturn(Mono.just(OK));
        when(management.updateRoute("r1", body)).thenReturn(Mono.just(OK));
        when(management.deleteRoute("r1")).thenReturn(Mono.just(OK));

        assertTrue(controller.list().block().getStatusCode().is2xxSuccessful());
        assertTrue(controller.get("r1").block().getStatusCode().is2xxSuccessful());
        assertTrue(controller.register(body).block().getStatusCode().is2xxSuccessful());
        assertTrue(controller.update("r1", body).block().getStatusCode().is2xxSuccessful());
        assertTrue(controller.revoke("r1").block().getStatusCode().is2xxSuccessful());

        verify(management).getRoutes();
        verify(management).getRoute("r1");
        verify(management).addRoute(body);
        verify(management).updateRoute("r1", body);
        verify(management).deleteRoute("r1");
    }

    @Test
    void reloadAlsoReloadsAuthWhitelist() {
        when(management.reloadRoutes()).thenReturn(Mono.just(OK));

        ResponseEntity<Map<String, Object>> response = controller.reload().block();

        assertEquals(OK, response);
        verify(management).reloadRoutes();
        verify(authFilter).reloadWhitelist();
    }
}
