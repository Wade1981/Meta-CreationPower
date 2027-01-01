package com.elr.gateway.controller;

import com.elr.gateway.service.PortalProjectService;
import org.springframework.http.server.reactive.ServerHttpRequest;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import reactor.core.publisher.Mono;
import reactor.core.scheduler.Schedulers;

import java.util.Map;

/**
 * 新增：ELR 智能门户 · 项目化运行时配置管理端点（{@code /gateway/admin/portal/**}）。
 *
 * <p>已部署的 ELR 智能门户可在运行状态通过本组 API 配置为任意合作项目（如ELR 智能门护）
 * 的智能门户：登记项目品牌 / 主题 / 展示页配置，应用 elr-gateway 层项目路由集合，
 * 切换当前门户身份，并输出面向非技术管理员的脱敏运行报告。</p>
 *
 * <p><b>纯新增、安全边界：</b>路径位于 {@code /gateway/admin/**}，由
 * {@code LocalEndpointAuthWebFilter} 强制管理员登录安全认证；原有
 * {@code /gateway/admin/routes}、{@code /gateway/routes} 等端点与语义完全不变。
 * 项目路由仅作用于 {@code route-<项目>-} 自有前缀，绝不触碰 ELR 默认路由。</p>
 */
@RestController
@RequestMapping("/gateway/admin/portal")
public class GatewayAdminPortalController {

    private final PortalProjectService service;

    public GatewayAdminPortalController(PortalProjectService service) {
        this.service = service;
    }

    @GetMapping({"", "/projects"})
    public Mono<Map<String, Object>> list() {
        return async(() -> service.listProjects());
    }

    @GetMapping("/active")
    public Mono<Map<String, Object>> active() {
        return async(service::activeProject);
    }

    @GetMapping("/report")
    public Mono<Map<String, Object>> activeReport() {
        return async(() -> service.report(String.valueOf(service.listProjects().get("activeProjectId"))));
    }

    @GetMapping("/audit")
    public Mono<Map<String, Object>> audit(@RequestParam(defaultValue = "20") int limit) {
        return async(() -> service.audit(limit));
    }

    @GetMapping("/projects/{projectId}")
    public Mono<Map<String, Object>> get(@PathVariable String projectId) {
        return async(() -> service.getProject(projectId));
    }

    @GetMapping("/projects/{projectId}/report")
    public Mono<Map<String, Object>> report(@PathVariable String projectId) {
        return async(() -> service.report(projectId));
    }

    /** 创建项目：请求体必须带 projectId。 */
    @PostMapping("/projects")
    public Mono<Map<String, Object>> create(@RequestBody Map<String, Object> body,
                                            ServerHttpRequest request) {
        return async(() -> {
            String projectId = body.get("projectId") == null ? "" : String.valueOf(body.get("projectId"));
            return service.upsert(projectId, body, operator(request));
        });
    }

    /** 更新项目档案（运行态保存；网关层生效请调用 activate 或 apply）。 */
    @PutMapping("/projects/{projectId}")
    public Mono<Map<String, Object>> upsert(@PathVariable String projectId,
                                            @RequestBody Map<String, Object> body,
                                            ServerHttpRequest request) {
        return async(() -> service.upsert(projectId, body, operator(request)));
    }

    @DeleteMapping("/projects/{projectId}")
    public Mono<Map<String, Object>> remove(@PathVariable String projectId,
                                            ServerHttpRequest request) {
        return async(() -> service.remove(projectId, operator(request)));
    }

    /** 激活项目并即时应用网关配置 + 热重载。 */
    @PostMapping("/projects/{projectId}/activate")
    public Mono<Map<String, Object>> activate(@PathVariable String projectId,
                                              ServerHttpRequest request) {
        return async(() -> service.activate(projectId, operator(request)));
    }

    /** 仅应用项目网关路由配置（不切换当前门户）。 */
    @PostMapping("/projects/{projectId}/apply")
    public Mono<Map<String, Object>> apply(@PathVariable String projectId,
                                           ServerHttpRequest request) {
        return async(() -> service.applyGateway(projectId, operator(request)));
    }

    private static Mono<Map<String, Object>> async(java.util.concurrent.Callable<Map<String, Object>> task) {
        return Mono.fromCallable(task).subscribeOn(Schedulers.boundedElastic());
    }

    /** 认证过滤器已注入可信身份头，外部伪造值会被覆盖。 */
    private static String operator(ServerHttpRequest request) {
        String user = request.getHeaders().getFirst("X-User-Id");
        return user == null || user.isBlank() ? "admin" : user;
    }
}
