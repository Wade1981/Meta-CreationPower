package com.elr.gateway.controller;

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

import java.util.Map;

/**
 * 新增：网关管理员安全令牌端点（{@code /gateway/admin/api-keys}）。
 *
 * <p><b>纯新增能力，不改变原有功能：</b>把管理员后缀的令牌发放 / 停用 / 核销 / 查询
 * 委托给既有的 {@link ApiKeyManagementController}，原有 {@code /gateway/api-keys}
 * 系列端点与行为完全保持不变。</p>
 *
 * <p><b>安全边界：</b>路径位于 {@code /gateway/**} 之下，由 {@code LocalEndpointAuthWebFilter}
 * 强制要求管理员登录安全认证；受限前端令牌无法发放或核销其他令牌。</p>
 */
@RestController
@RequestMapping("/gateway/admin/api-keys")
public class GatewayAdminApiKeysController {

    @Autowired
    private ApiKeyManagementController keys;

    /** 查询密钥列表（不含密钥本体）。 */
    @GetMapping
    public Mono<ResponseEntity<Map<String, Object>>> list() {
        return keys.list();
    }

    /** 发放安全令牌（管理员密钥或受限前端 API 令牌）。 */
    @PostMapping
    public Mono<ResponseEntity<Map<String, Object>>> issue(@RequestBody Map<String, Object> body) {
        return keys.create(body);
    }

    /** 启用 / 停用令牌。 */
    @PostMapping("/{keyId}/status")
    public Mono<ResponseEntity<Map<String, Object>>> status(@PathVariable String keyId,
                                                            @RequestBody(required = false) Map<String, Object> body) {
        return keys.updateStatus(keyId, body);
    }

    /** 核销令牌。 */
    @DeleteMapping("/{keyId}")
    public Mono<ResponseEntity<Map<String, Object>>> revoke(@PathVariable String keyId) {
        return keys.delete(keyId);
    }
}
