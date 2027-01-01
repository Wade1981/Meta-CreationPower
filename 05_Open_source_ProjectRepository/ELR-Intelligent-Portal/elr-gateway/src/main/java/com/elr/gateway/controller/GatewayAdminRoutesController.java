package com.elr.gateway.controller;

import com.elr.gateway.filter.AuthFilter;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import reactor.core.publisher.Mono;

import java.util.Map;

/**
 * 新增：网关管理员路由配置端点（{@code /gateway/admin/routes/**}）。
 *
 * <p><b>纯新增能力，不改变原有功能：</b>本控制器仅把管理员后缀的路由注册 / 变更 / 注销 /
 * 查询 / 热重载请求委托给既有的 {@link GatewayManagementController}，
 * 原有 {@code /gateway/routes} 系列端点与行为完全保持不变，两套入口共享同一份持久化数据。</p>
 *
 * <p><b>安全边界：</b>路径位于 {@code /gateway/**} 之下，由 {@code LocalEndpointAuthWebFilter}
 * 的 {@code ADMIN_PREFIXES} 强制要求管理员登录安全认证（管理员 JWT / 会话 / 管理级 API Key）；
 * 非管理级前端令牌无法访问本端点。</p>
 *
 * <p>新增的 {@code /reload} 在既有路由热重载成功后额外触发 {@link AuthFilter#reloadWhitelist()}，
 * 仅增强本端点行为；原有 {@code /gateway/admin/routes/refresh} 与 {@code /gateway/routes/reload}
 * 保持原映射与原行为不变（避免 Spring 映射冲突）。</p>
 */
@RestController
@RequestMapping("/gateway/admin/routes")
public class GatewayAdminRoutesController {

    @Autowired
    private GatewayManagementController management;

    @Autowired(required = false)
    private AuthFilter authFilter;

    /** 查询全部动态路由。 */
    @GetMapping
    public Mono<ResponseEntity<Map<String, Object>>> list() {
        return management.getRoutes();
    }

    /** 查询单条动态路由。 */
    @GetMapping("/{id}")
    public Mono<ResponseEntity<Map<String, Object>>> get(@PathVariable String id) {
        return management.getRoute(id);
    }

    /** 注册新应用 API 路由。 */
    @PostMapping
    public Mono<ResponseEntity<Map<String, Object>>> register(@RequestBody Map<String, Object> request) {
        return management.addRoute(request);
    }

    /** 变更已注册路由。 */
    @PutMapping("/{id}")
    public Mono<ResponseEntity<Map<String, Object>>> update(@PathVariable String id,
                                                            @RequestBody Map<String, Object> request) {
        return management.updateRoute(id, request);
    }

    /** 注销已注册路由。 */
    @DeleteMapping("/{id}")
    public Mono<ResponseEntity<Map<String, Object>>> revoke(@PathVariable String id) {
        return management.deleteRoute(id);
    }

    /** 热重载路由，并同步刷新认证白名单（新增增强端点，不与原有 /refresh 冲突）。 */
    @PostMapping("/reload")
    public Mono<ResponseEntity<Map<String, Object>>> reload() {
        return management.reloadRoutes().map(response -> {
            if (authFilter != null && response.getStatusCode().is2xxSuccessful()) {
                authFilter.reloadWhitelist();
            }
            return response;
        });
    }
}
