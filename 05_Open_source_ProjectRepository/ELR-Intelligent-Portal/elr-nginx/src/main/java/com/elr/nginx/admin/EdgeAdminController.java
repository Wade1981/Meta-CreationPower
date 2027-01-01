package com.elr.nginx.admin;

import com.elr.nginx.config.EdgeConfig;
import com.elr.nginx.config.ElrNginxProperties;
import com.elr.nginx.config.UpstreamConfigStore;
import com.elr.nginx.health.UpstreamHealthChecker;
import com.elr.nginx.limit.PerIpConnectionLimiter;
import com.elr.nginx.limit.TokenBucketRateLimiter;
import com.elr.nginx.log.AccessLogService;
import com.elr.nginx.upstream.Upstream;
import com.elr.nginx.upstream.UpstreamRegistry;
import com.elr.nginx.upstream.UpstreamServer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 管理面 REST 接口。
 *
 * <p>所有接口均先经过 {@link EdgeAdminWebFilter} 的 IP 白名单与令牌校验。</p>
 */
@RestController
@RequestMapping("${elr.nginx.admin.path-prefix:/-/edge}")
public class EdgeAdminController {

    private static final Logger log = LoggerFactory.getLogger(EdgeAdminController.class);

    private final UpstreamRegistry registry;
    private final UpstreamConfigStore configStore;
    private final UpstreamHealthChecker healthChecker;
    private final TokenBucketRateLimiter rateLimiter;
    private final PerIpConnectionLimiter connectionLimiter;
    private final AccessLogService accessLog;
    private final ElrNginxProperties properties;

    public EdgeAdminController(UpstreamRegistry registry, UpstreamConfigStore configStore,
                               UpstreamHealthChecker healthChecker, TokenBucketRateLimiter rateLimiter,
                               PerIpConnectionLimiter connectionLimiter, AccessLogService accessLog,
                               ElrNginxProperties properties) {
        this.registry = registry;
        this.configStore = configStore;
        this.healthChecker = healthChecker;
        this.rateLimiter = rateLimiter;
        this.connectionLimiter = connectionLimiter;
        this.accessLog = accessLog;
        this.properties = properties;
    }

    @GetMapping("/status")
    public ResponseEntity<Map<String, Object>> status() {
        Map<String, Object> status = new LinkedHashMap<>();
        status.put("version", registry.getVersion());
        status.put("source", registry.getSource());
        status.put("appliedAt", registry.getAppliedAtMs());
        status.put("defaultUpstream", registry.getDefaultUpstream());
        status.put("tlsEnabled", properties.getPlainHttp().isRedirectToHttps() || properties.getRegister().getPort() == 443);
        status.put("upstreams", registry.snapshot().get("upstreams"));
        status.put("healthCheck", healthChecker.stats());
        status.put("rateLimit", rateLimiter.stats());
        status.put("connectionLimit", connectionLimiter.stats());
        status.put("accessLog", accessLog.stats());
        return ResponseEntity.ok(status);
    }

    @GetMapping("/config")
    public ResponseEntity<Map<String, Object>> config() {
        Map<String, Object> result = new LinkedHashMap<>();
        EdgeConfig current = configStore.current();
        result.put("version", current == null ? -1 : current.getVersion());
        result.put("source", current == null ? "unknown" : current.getSource());
        result.put("configFile", properties.getConfigFile());
        result.put("watchEnabled", properties.isConfigWatchEnabled());
        result.put("routes", current == null ? null : current.getRoutes());
        result.put("wsPaths", current == null ? null : current.getWsPaths());
        return ResponseEntity.ok(result);
    }

    @PostMapping("/reload")
    public ResponseEntity<Map<String, Object>> reload() {
        try {
            EdgeConfig config = configStore.reload();
            UpstreamRegistry.ApplyResult result = registry.apply(config, "管理面手动重载");
            return ResponseEntity.ok(Map.of(
                    "success", true,
                    "version", result.version(),
                    "source", result.source(),
                    "addedUpstreams", result.addedUpstreams(),
                    "removedUpstreams", result.removedUpstreams(),
                    "addedServers", result.addedServers(),
                    "removedServers", result.removedServers(),
                    "changes", result.changes()));
        } catch (Exception e) {
            log.error("管理面手动重载失败：{}", e.getMessage(), e);
            return ResponseEntity.status(500).body(Map.of(
                    "success", false,
                    "code", "RELOAD_FAILED",
                    "message", e.getMessage()));
        }
    }

    @PostMapping("/upstreams/{name}/servers/{id}/drain")
    public ResponseEntity<Map<String, Object>> drainServer(@PathVariable String name, @PathVariable String id) {
        UpstreamServer server = findServer(name, id);
        if (server == null) {
            return notFound();
        }
        server.drain();
        log.warn("管理面操作：节点 {} 已人工摘除（drain）", server);
        return ResponseEntity.ok(Map.of("success", true, "id", id, "status", server.statusText(System.currentTimeMillis())));
    }

    @PostMapping("/upstreams/{name}/servers/{id}/resume")
    public ResponseEntity<Map<String, Object>> resumeServer(@PathVariable String name, @PathVariable String id) {
        UpstreamServer server = findServer(name, id);
        if (server == null) {
            return notFound();
        }
        server.resume();
        server.clearEjection();
        log.warn("管理面操作：节点 {} 已恢复接流", server);
        return ResponseEntity.ok(Map.of("success", true, "id", id, "status", server.statusText(System.currentTimeMillis())));
    }

    @PostMapping("/upstreams/{name}/servers/{id}/clear-eject")
    public ResponseEntity<Map<String, Object>> clearEject(@PathVariable String name, @PathVariable String id) {
        UpstreamServer server = findServer(name, id);
        if (server == null) {
            return notFound();
        }
        server.clearEjection();
        log.warn("管理面操作：节点 {} 的被动熔断窗口已清除", server);
        return ResponseEntity.ok(Map.of("success", true, "id", id, "status", server.statusText(System.currentTimeMillis())));
    }

    @PostMapping("/upstreams/{name}/servers/{id}/weight")
    public ResponseEntity<Map<String, Object>> setWeight(@PathVariable String name, @PathVariable String id,
                                                         @RequestParam int value) {
        UpstreamServer server = findServer(name, id);
        if (server == null) {
            return notFound();
        }
        if (value < 0) {
            return ResponseEntity.badRequest().body(Map.of("success", false, "code", "INVALID_WEIGHT"));
        }
        server.setWeightOverride(value == 0 ? 0 : value);
        log.warn("管理面操作：节点 {} 的权重已覆写为 {}", server, value);
        return ResponseEntity.ok(Map.of("success", true, "id", id, "weight", server.getWeight(),
                "status", server.statusText(System.currentTimeMillis())));
    }

    private UpstreamServer findServer(String upstreamName, String id) {
        Upstream upstream = registry.find(upstreamName).orElse(null);
        return upstream == null ? null : upstream.findServer(id);
    }

    private ResponseEntity<Map<String, Object>> notFound() {
        return ResponseEntity.status(404).body(Map.of("success", false, "code", "NOT_FOUND"));
    }
}
