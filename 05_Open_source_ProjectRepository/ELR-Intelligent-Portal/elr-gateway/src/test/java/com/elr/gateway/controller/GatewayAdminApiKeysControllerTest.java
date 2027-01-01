package com.elr.gateway.controller;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.http.ResponseEntity;
import reactor.core.publisher.Mono;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/**
 * 新增能力单测：/gateway/admin/api-keys 委托既有实现。
 */
@ExtendWith(MockitoExtension.class)
class GatewayAdminApiKeysControllerTest {

    private static final ResponseEntity<Map<String, Object>> OK =
            ResponseEntity.ok(Map.of("success", true));

    @Mock
    private ApiKeyManagementController keys;

    @InjectMocks
    private GatewayAdminApiKeysController controller;

    @Test
    void delegatesKeyLifecycleToExistingController() {
        Map<String, Object> body = Map.of("keyName", "partner-cend-weapp");
        when(keys.list()).thenReturn(Mono.just(OK));
        when(keys.create(body)).thenReturn(Mono.just(OK));
        when(keys.updateStatus("elk_1", body)).thenReturn(Mono.just(OK));
        when(keys.delete("elk_1")).thenReturn(Mono.just(OK));

        assertTrue(controller.list().block().getStatusCode().is2xxSuccessful());
        assertTrue(controller.issue(body).block().getStatusCode().is2xxSuccessful());
        assertTrue(controller.status("elk_1", body).block().getStatusCode().is2xxSuccessful());
        assertTrue(controller.revoke("elk_1").block().getStatusCode().is2xxSuccessful());

        verify(keys).list();
        verify(keys).create(body);
        verify(keys).updateStatus("elk_1", body);
        verify(keys).delete("elk_1");
    }
}
