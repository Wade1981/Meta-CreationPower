package com.elr.gateway.service;

import com.elr.gateway.controller.ApiKeyManagementController;
import com.elr.gateway.controller.GatewayAdminController;
import com.elr.gateway.controller.GatewayManagementController;
import com.elr.gateway.entity.GatewayRouteEntity;
import com.elr.gateway.filter.AuthFilter;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.ResponseEntity;
import org.springframework.stereotype.Service;

import java.time.Instant;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

/**
 * 新增：ELR 智能门户 · 项目化运行时配置与运行报告服务。
 *
 * <p><b>定位：</b>一套已部署的 ELR 智能门户，可在运行状态通过管理 API 配置为
 * 「ELR 体系自有门户」或「某个合作项目（如ELR 智能门护）的智能门户」——包括项目品牌 /
 * 主题 / 展示页配置、elr-gateway 层的项目路由集合与前端令牌范围，并向非技术管理员
 * 提供脱敏的运行状态报告。</p>
 *
 * <p><b>纯新增边界：</b>只操作 {@code route-<项目前缀>-} 名下本项目路由与独立的项目档案文件，
 * 原有 ELR 默认路由、微服务、管理员体系与所有旧端点均保持原语义不变。</p>
 */
@Service
public class PortalProjectService {

    private static final Logger log = LoggerFactory.getLogger(PortalProjectService.class);
    private static final Pattern ID_PATTERN = Pattern.compile("^[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}$");
    private static final Pattern USERINFO = Pattern.compile("(https?://)[^/@\\s]+@");

    private final PortalProjectStore store;
    private final GatewayManagementController management;
    private final GatewayAdminController adminController;
    private final ApiKeyManagementController apiKeyController;
    private final DynamicRouteService dynamicRouteService;
    private final ServiceRegistry serviceRegistry;

    private AuthFilter authFilter;

    /** 可选依赖：白名单热刷新；无该 Bean 时仅刷新路由，不影响原有功能。 */
    @Autowired(required = false)
    public void setAuthFilter(AuthFilter authFilter) {
        this.authFilter = authFilter;
    }

    public PortalProjectService(PortalProjectStore store,
                                GatewayManagementController management,
                                GatewayAdminController adminController,
                                ApiKeyManagementController apiKeyController,
                                DynamicRouteService dynamicRouteService,
                                ServiceRegistry serviceRegistry) {
        this.store = store;
        this.management = management;
        this.adminController = adminController;
        this.apiKeyController = apiKeyController;
        this.dynamicRouteService = dynamicRouteService;
        this.serviceRegistry = serviceRegistry;
    }

    /** 列出全部项目档案摘要（不含路由细节）。 */
    public Map<String, Object> listProjects() {
        Map<String, Object> doc = store.load();
        @SuppressWarnings("unchecked")
        Map<String, Object> projects = (Map<String, Object>) doc.get("projects");
        List<Map<String, Object>> items = new ArrayList<>();
        for (Map.Entry<String, Object> e : projects.entrySet()) {
            @SuppressWarnings("unchecked")
            Map<String, Object> p = (Map<String, Object>) e.getValue();
            items.add(summaryOf(p, doc.get("activeProjectId").equals(e.getKey())));
        }
        return Map.of("success", true, "schema", PortalProjectStore.SCHEMA,
                "activeProjectId", doc.get("activeProjectId"), "projects", items,
                "count", items.size());
    }

    /** 单个项目完整档案。 */
    public Map<String, Object> getProject(String projectId) {
        Map<String, Object> doc = store.load();
        @SuppressWarnings("unchecked")
        Map<String, Object> projects = (Map<String, Object>) doc.get("projects");
        Object found = projects.get(projectId);
        if (!(found instanceof Map)) {
            return error("项目不存在: " + projectId);
        }
        @SuppressWarnings("unchecked")
        Map<String, Object> project = (Map<String, Object>) found;
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("success", true);
        result.put("active", doc.get("activeProjectId").equals(projectId));
        result.put("project", project);
        return result;
    }

    public Map<String, Object> activeProject() {
        return getProject(String.valueOf(store.load().get("activeProjectId")));
    }

    /** 创建或更新项目档案（运行态即时持久化；网关层生效需 activate / apply）。 */
    public Map<String, Object> upsert(String projectId, Map<String, Object> updates, String operator) {
        if (projectId == null || !ID_PATTERN.matcher(projectId).matches()) {
            return error("projectId 仅允许字母、数字、下划线与连字符，长度 1-48");
        }
        if (updates == null || updates.isEmpty()) {
            return error("项目配置内容不能为空");
        }
        Map<String, Object> doc = store.load();
        @SuppressWarnings("unchecked")
        Map<String, Object> projects = (Map<String, Object>) doc.get("projects");
        @SuppressWarnings("unchecked")
        Map<String, Object> existing = projects.get(projectId) instanceof Map
                ? (Map<String, Object>) projects.get(projectId) : new LinkedHashMap<>();

        Map<String, Object> merged = new LinkedHashMap<>(existing);
        merged.put("projectId", projectId);
        for (Map.Entry<String, Object> e : updates.entrySet()) {
            String key = e.getKey();
            if ("projectId".equals(key) || "schema".equals(key)) continue;
            if ("gateway".equals(key) && e.getValue() instanceof Map<?, ?> g) {
                @SuppressWarnings("unchecked")
                Map<String, Object> gw = merged.get("gateway") instanceof Map
                        ? new LinkedHashMap<>((Map<String, Object>) merged.get("gateway"))
                        : new LinkedHashMap<>();
                for (Map.Entry<?, ?> ge : g.entrySet()) {
                    gw.put(String.valueOf(ge.getKey()), ge.getValue());
                }
                merged.put("gateway", gw);
            } else if ("portal".equals(key) && e.getValue() instanceof Map<?, ?> p) {
                @SuppressWarnings("unchecked")
                Map<String, Object> portal = merged.get("portal") instanceof Map
                        ? new LinkedHashMap<>((Map<String, Object>) merged.get("portal"))
                        : new LinkedHashMap<>();
                for (Map.Entry<?, ?> pe : p.entrySet()) {
                    portal.put(String.valueOf(pe.getKey()), pe.getValue());
                }
                merged.put("portal", portal);
            } else if ("theme".equals(key) && e.getValue() instanceof Map<?, ?> t) {
                @SuppressWarnings("unchecked")
                Map<String, Object> theme = merged.get("theme") instanceof Map
                        ? new LinkedHashMap<>((Map<String, Object>) merged.get("theme"))
                        : new LinkedHashMap<>();
                for (Map.Entry<?, ?> te : t.entrySet()) {
                    theme.put(String.valueOf(te.getKey()), te.getValue());
                }
                merged.put("theme", theme);
            } else {
                merged.put(key, e.getValue());
            }
        }
        merged.put("updatedAt", Instant.now().toString());
        merged.put("updatedBy", operator == null ? "unknown" : operator);
        projects.put(projectId, merged);
        store.save(doc);
        store.audit(projectId, "UPSERT_PROJECT", operator, "更新项目档案 " + projectId);
        return Map.of("success", true, "projectId", projectId, "project", merged,
                "hint", "档案已保存；如需网关层即时生效请调用 /activate 或 /apply");
    }

    /** 删除项目档案（仅允许非激活项目，且不注销本项目路由，避免误删线上流量）。 */
    public Map<String, Object> remove(String projectId, String operator) {
        Map<String, Object> doc = store.load();
        @SuppressWarnings("unchecked")
        Map<String, Object> projects = (Map<String, Object>) doc.get("projects");
        if (!projects.containsKey(projectId)) return error("项目不存在: " + projectId);
        if (doc.get("activeProjectId").equals(projectId)) {
            return error("不允许删除当前激活项目，请先切换到其他项目");
        }
        projects.remove(projectId);
        store.save(doc);
        store.audit(projectId, "REMOVE_PROJECT", operator, "移除项目档案 " + projectId);
        return Map.of("success", true, "projectId", projectId);
    }

    /** 激活项目：切换当前门户身份 + 应用项目网关配置 + 热重载（无需重启网关）。 */
    public Map<String, Object> activate(String projectId, String operator) {
        Map<String, Object> doc = store.load();
        @SuppressWarnings("unchecked")
        Map<String, Object> projects = (Map<String, Object>) doc.get("projects");
        if (!projects.containsKey(projectId)) return error("项目不存在: " + projectId);
        doc.put("activeProjectId", projectId);
        store.save(doc);
        Map<String, Object> applied = applyGateway(projectId, operator);
        store.audit(projectId, "ACTIVATE_PROJECT", operator, "设为当前智能门户: " + projectId);
        Map<String, Object> result = new LinkedHashMap<>(applied);
        result.put("activeProjectId", projectId);
        return result;
    }

    /**
     * 将项目档案中的 gateway.routes 应用至 elr-gateway 运行态：
     * 新增→注册、变更→更新、项目前缀下多余路由→注销，最后热重载路由与白名单。
     * 只操作 {@code gateway.routeIdPrefix} 前缀内的路由。
     */
    @SuppressWarnings("unchecked")
    public Map<String, Object> applyGateway(String projectId, String operator) {
        Map<String, Object> found = getProject(projectId);
        if (!Boolean.TRUE.equals(found.get("success"))) return found;
        Map<String, Object> project = (Map<String, Object>) found.get("project");
        Map<String, Object> gw = project.get("gateway") instanceof Map
                ? (Map<String, Object>) project.get("gateway") : new LinkedHashMap<>();
        String prefix = str(gw.get("routeIdPrefix"), "route-" + projectId + "-");
        Object desiredObj = gw.get("routes");
        List<Map<String, Object>> desired = new ArrayList<>();
        if (desiredObj instanceof List<?> list) {
            for (Object o : list) {
                if (o instanceof Map<?, ?> m) desired.add((Map<String, Object>) m);
            }
        }

        Map<String, Object> currentResp = bodyOf(management.getRoutes().block());
        List<GatewayRouteEntity> current = currentResp != null && currentResp.get("routes") instanceof List
                ? (List<GatewayRouteEntity>) currentResp.get("routes") : Collections.emptyList();
        Set<String> currentIds = new HashSet<>();
        for (GatewayRouteEntity r : current) {
            if (r.getRouteId() != null) currentIds.add(r.getRouteId());
        }

        List<String> registered = new ArrayList<>();
        List<String> updated = new ArrayList<>();
        Set<String> desiredIds = new HashSet<>();
        for (Map<String, Object> route : desired) {
            String routeId = str(route.get("routeId"), "");
            if (routeId.isBlank() || !routeId.startsWith(prefix)) {
                return error("项目路由 routeId 必须以项目前缀开头: " + prefix);
            }
            desiredIds.add(routeId);
            Map<String, Object> body = new LinkedHashMap<>(route);
            body.put("routeId", routeId);
            Map<String, Object> resp = bodyOf(currentIds.contains(routeId)
                    ? management.updateRoute(routeId, body).block()
                    : management.addRoute(body).block());
            if (resp == null || !Boolean.TRUE.equals(resp.get("success"))) {
                return error("应用项目路由失败: " + routeId + " -> " + (resp == null ? "no response" : resp.get("message")));
            }
            if (currentIds.contains(routeId)) updated.add(routeId);
            else registered.add(routeId);
        }

        List<String> revoked = new ArrayList<>();
        for (String id : currentIds) {
            if (id.startsWith(prefix) && !desiredIds.contains(id)) {
                Map<String, Object> resp = bodyOf(management.deleteRoute(id).block());
                if (resp != null && Boolean.TRUE.equals(resp.get("success"))) revoked.add(id);
            }
        }

        Map<String, Object> reload = bodyOf(management.reloadRoutes().block());
        if (authFilter != null) authFilter.reloadWhitelist();
        store.audit(projectId, "APPLY_GATEWAY", operator,
                "注册=" + registered + ", 更新=" + updated + ", 注销=" + revoked);
        log.info("项目门户网关配置已应用: project={}, registered={}, updated={}, revoked={}",
                projectId, registered.size(), updated.size(), revoked.size());

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("success", true);
        result.put("projectId", projectId);
        result.put("routeIdPrefix", prefix);
        result.put("registered", registered);
        result.put("updated", updated);
        result.put("revoked", revoked);
        result.put("reload", reload == null ? Map.of("success", false) : reload);
        return result;
    }

    /** 生成面向非技术管理员的项目运行报告（全部字段脱敏，绝不含密钥明文）。 */
    @SuppressWarnings("unchecked")
    public Map<String, Object> report(String projectId) {
        Map<String, Object> found = getProject(projectId);
        if (!Boolean.TRUE.equals(found.get("success"))) return found;
        Map<String, Object> project = (Map<String, Object>) found.get("project");
        Map<String, Object> gw = project.get("gateway") instanceof Map
                ? (Map<String, Object>) project.get("gateway") : new LinkedHashMap<>();
        String prefix = str(gw.get("routeIdPrefix"), "route-" + projectId + "-");

        Map<String, Object> statusResp = adminController.getRouteStatus().block();
        Map<String, Object> routesResp = bodyOf(management.getRoutes().block());
        Map<String, Object> servicesResp = bodyOf(adminController.getServices().block());
        Map<String, Object> keysResp = bodyOf(apiKeyController.list().block());

        List<GatewayRouteEntity> allRoutes = routesResp != null && routesResp.get("routes") instanceof List
                ? (List<GatewayRouteEntity>) routesResp.get("routes") : Collections.emptyList();
        List<Map<String, Object>> projectRoutes = new ArrayList<>();
        for (GatewayRouteEntity r : allRoutes) {
            if (r.getRouteId() != null && r.getRouteId().startsWith(prefix)) {
                Map<String, Object> item = new LinkedHashMap<>();
                item.put("routeId", r.getRouteId());
                item.put("routeName", nullToEmpty(r.getRouteName()));
                item.put("pathPattern", nullToEmpty(r.getPathPattern()));
                item.put("serviceName", nullToEmpty(r.getServiceName()));
                item.put("serviceUrl", safeUrl(nullToEmpty(r.getServiceUrl())));
                item.put("requireAuth", Boolean.TRUE.equals(r.getRequireAuth()));
                item.put("status", r.getStatus() == null || r.getStatus() ? "启用" : "停用");
                item.put("description", nullToEmpty(r.getDescription()));
                projectRoutes.add(item);
            }
        }

        List<Map<String, Object>> services = new ArrayList<>();
        if (servicesResp != null && servicesResp.get("services") instanceof List<?> list) {
            for (Object o : list) {
                if (!(o instanceof Map<?, ?> m)) continue;
                Map<String, Object> s = new LinkedHashMap<>();
                s.put("name", nullToEmpty(m.get("name")));
                s.put("address", nullToEmpty(m.get("address")));
                s.put("port", m.get("port"));
                s.put("protocol", nullToEmpty(m.get("protocol")));
                services.add(s);
            }
        }

        List<Map<String, Object>> tokens = new ArrayList<>();
        int enabledTokens = 0;
        if (keysResp != null && keysResp.get("data") instanceof List<?> list) {
            for (Object o : list) {
                if (!(o instanceof Map<?, ?> m)) continue;
                int st = m.get("status") instanceof Number n ? n.intValue() : 1;
                boolean enabled = st == 1;
                if (enabled) enabledTokens++;
                String keyName = nullToEmpty(m.get("keyName"));
                String permissions = nullToEmpty(m.get("permissions"));
                boolean belongs = keyName.toLowerCase().contains(projectId.toLowerCase())
                        || belongsToProject(permissions, gw.get("frontendPermissions"));
                if (!belongs) continue;
                Map<String, Object> t = new LinkedHashMap<>();
                t.put("keyId", nullToEmpty(m.get("keyId")));
                t.put("keyName", keyName);
                t.put("clientType", nullToEmpty(m.get("clientType")));
                t.put("permissions", permissions);
                t.put("status", enabled ? "启用" : "已停用");
                t.put("expiresAt", m.get("expiresAt"));
                tokens.add(t);
            }
        }

        Map<String, Object> gateway = new LinkedHashMap<>();
        gateway.put("status", statusResp == null ? "UNKNOWN" : statusResp.get("status"));
        gateway.put("routeTotal", statusResp == null ? allRoutes.size() : statusResp.get("routeCount"));
        gateway.put("refreshInterval", statusResp == null ? null : statusResp.get("refreshInterval"));
        gateway.put("projectRoutePrefix", prefix);
        gateway.put("apiPrefix", nullToEmpty(gw.get("apiPrefix")));

        Map<String, Object> summary = new LinkedHashMap<>();
        summary.put("gatewayStatus", "RUNNING".equals(gateway.get("status")) ? "运行正常" : "检查中");
        summary.put("routeTotal", gateway.get("routeTotal"));
        summary.put("projectRouteCount", projectRoutes.size());
        summary.put("serviceCount", services.size());
        summary.put("enabledTokenCount", enabledTokens);
        summary.put("projectTokenCount", tokens.size());
        summary.put("activeProjectId", store.load().get("activeProjectId"));
        summary.put("isActive", store.load().get("activeProjectId").equals(projectId));

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("success", true);
        result.put("schema", "elr.portal.report/v1");
        result.put("generatedAt", Instant.now().toString());
        result.put("project", summaryOf(project, store.load().get("activeProjectId").equals(projectId)));
        result.put("summary", summary);
        result.put("gateway", gateway);
        result.put("routes", projectRoutes);
        result.put("services", services);
        result.put("tokens", tokens);
        result.put("audit", store.audit(12));
        return result;
    }

    public Map<String, Object> audit(int limit) {
        return Map.of("success", true, "events", store.audit(limit));
    }

    private static Map<String, Object> summaryOf(Map<String, Object> p, boolean active) {
        Map<String, Object> s = new LinkedHashMap<>();
        for (String key : List.of("projectId", "displayName", "description", "category", "owner",
                "status", "domain", "theme", "portal", "updatedAt", "updatedBy")) {
            if (p.containsKey(key)) s.put(key, p.get(key));
        }
        if (p.get("gateway") instanceof Map<?, ?> gw) {
            Map<String, Object> g = new LinkedHashMap<>();
            for (String key : List.of("routeIdPrefix", "apiPrefix", "frontendPermissions")) {
                if (gw.containsKey(key)) g.put(key, gw.get(key));
            }
            s.put("gateway", g);
        }
        s.put("active", active);
        return s;
    }

    private static boolean belongsToProject(String permissions, Object declared) {
        if (!(declared instanceof List<?> list)) return false;
        for (Object d : list) {
            if (permissions.contains(String.valueOf(d))) return true;
        }
        return false;
    }

    private static String str(Object o, String fallback) {
        return o == null ? fallback : String.valueOf(o);
    }

    private static String nullToEmpty(Object o) {
        return o == null ? "" : String.valueOf(o);
    }

    private static String safeUrl(String url) {
        return USERINFO.matcher(url).replaceFirst("$1***@");
    }

    private static Map<String, Object> error(String message) {
        return Map.of("success", false, "message", message);
    }

    private static Map<String, Object> bodyOf(ResponseEntity<Map<String, Object>> response) {
        return response == null ? null : response.getBody();
    }
}
