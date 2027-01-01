package com.elr.nginx.upstream;

import com.elr.nginx.config.EdgeConfig;
import com.elr.nginx.config.ElrNginxProperties;
import com.elr.nginx.config.UpstreamConfigStore;
import jakarta.annotation.PostConstruct;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.atomic.AtomicLong;

/**
 * 上游与路由的全局注册表（第二关的"配置大脑"）。
 *
 * <p>对外只暴露不可变快照，热重载时整体替换引用，读方无需加锁、也不会读到半更新状态。</p>
 */
@Component
public class UpstreamRegistry {

    private static final Logger log = LoggerFactory.getLogger(UpstreamRegistry.class);

    private final UpstreamConfigStore configStore;
    private final ElrNginxProperties properties;

    private volatile Map<String, Upstream> upstreams = Map.of();
    private volatile List<EdgeConfig.Route> routes = List.of();
    private volatile List<String> wsPaths = List.of();
    private volatile String defaultUpstream = "elr_gateway";

    private volatile long version;
    private volatile String source = "unknown";
    private volatile long appliedAtMs;
    private final AtomicLong applyCount = new AtomicLong();

    public UpstreamRegistry(UpstreamConfigStore configStore, ElrNginxProperties properties) {
        this.configStore = configStore;
        this.properties = properties;
    }

    @PostConstruct
    public void init() {
        apply(configStore.loadInitial(), "启动加载");
    }

    // ==================================================================
    // 应用配置（热重载入口）
    // ==================================================================

    /**
     * 应用一份配置快照。
     *
     * @param origin 触发来源（启动加载 / 文件变更 / 管理接口），用于审计日志
     */
    public synchronized ApplyResult apply(EdgeConfig config, String origin) {
        Map<String, Upstream> previous = this.upstreams;
        Map<String, Upstream> next = new LinkedHashMap<>();

        List<String> changeLog = new ArrayList<>();
        List<String> addedUpstreams = new ArrayList<>();
        List<String> removedUpstreams = new ArrayList<>();
        int addedServers = 0;
        int removedServers = 0;

        for (ElrNginxProperties.UpstreamDef def : config.getUpstreams()) {
            Upstream existing = previous.get(def.getName());
            if (existing == null) {
                existing = new Upstream(def.getName());
                addedUpstreams.add(def.getName());
            }
            Upstream.ChangeSummary summary = existing.reconfigure(def);
            addedServers += summary.addedServers().size();
            removedServers += summary.removedServers().size();
            if (!summary.isEmpty()) {
                changeLog.add("[" + def.getName() + "] " + String.join(", ", summary.changes()));
            }
            next.put(def.getName(), existing);
        }

        for (String name : previous.keySet()) {
            if (!next.containsKey(name)) {
                removedUpstreams.add(name);
            }
        }

        // 原子替换（先算完再赋值）
        this.upstreams = Map.copyOf(next);
        this.routes = config.sortedRoutes();
        this.wsPaths = List.copyOf(config.getWsPaths());
        this.defaultUpstream = config.getDefaultUpstream() == null || config.getDefaultUpstream().isBlank()
                ? properties.getDefaultUpstream()
                : config.getDefaultUpstream();
        this.version = config.getVersion();
        this.source = config.getSource();
        this.appliedAtMs = System.currentTimeMillis();
        this.applyCount.incrementAndGet();

        ApplyResult result = new ApplyResult(origin, version, source,
                addedUpstreams, removedUpstreams, addedServers, removedServers, changeLog);

        if (changeLog.isEmpty() && addedUpstreams.isEmpty() && removedUpstreams.isEmpty()) {
            log.info("配置应用完成（无实际变更）：origin={}, version={}, source={}", origin, version, source);
        } else {
            log.warn("配置应用完成：origin={}, version={}, source={}, 上游 +{} -{}, 节点 +{} -{}, 明细={}",
                    origin, version, source, addedUpstreams, removedUpstreams,
                    addedServers, removedServers, changeLog);
        }
        return result;
    }

    /**
     * 定时检测配置文件变更并自动热重载。
     *
     * <p>重载失败（例如有人写坏了 JSON）**不会**影响当前生效配置：保留旧配置并告警。</p>
     */
    @Scheduled(fixedDelayString = "${elr.nginx.config-watch-interval-ms:5000}")
    public void watchConfigFile() {
        if (!properties.isConfigWatchEnabled()) {
            return;
        }
        try {
            if (!configStore.fileChanged()) {
                return;
            }
            log.info("检测到配置文件变更，开始热重载 ...");
            EdgeConfig config = configStore.reload();
            apply(config, "文件变更");
        } catch (Exception e) {
            log.error("配置热重载失败，已保留当前生效配置（服务不受影响）：{}", e.getMessage(), e);
        }
    }

    // ==================================================================
    // 查询
    // ==================================================================

    public Optional<Upstream> find(String name) {
        if (name == null) {
            return Optional.empty();
        }
        return Optional.ofNullable(upstreams.get(name));
    }

    public Upstream require(String name) {
        Upstream upstream = upstreams.get(name);
        if (upstream == null) {
            throw new IllegalStateException("上游不存在: " + name);
        }
        return upstream;
    }

    public Collection<Upstream> all() {
        return upstreams.values();
    }

    /**
     * 按请求路径解析目标上游（最长前缀优先，未命中则用默认上游）。
     */
    public Upstream resolveUpstream(String path) {
        for (EdgeConfig.Route route : routes) {
            String prefix = route.pathPrefix();
            if (prefix != null && path.startsWith(prefix)) {
                Upstream upstream = upstreams.get(route.upstream());
                if (upstream != null) {
                    return upstream;
                }
            }
        }
        return upstreams.get(defaultUpstream);
    }

    public boolean isWebSocketPath(String path) {
        if (path == null) {
            return false;
        }
        for (String ws : wsPaths) {
            if (!ws.isEmpty() && path.startsWith(ws)) {
                return true;
            }
        }
        return false;
    }

    /** 该路径是否由本服务自己处理（绝不转发上游）。 */
    public boolean isLocalPath(String path, String adminPrefix) {
        if (path == null) {
            return false;
        }
        return path.equals("/healthz")
                || path.equals("/edge/ping")
                || path.startsWith(adminPrefix)
                || path.startsWith("/actuator");
    }

    // ==================================================================
    // 状态快照
    // ==================================================================

    public Map<String, Object> snapshot() {
        long now = System.currentTimeMillis();
        Map<String, Object> root = new LinkedHashMap<>();
        root.put("version", version);
        root.put("source", source);
        root.put("appliedAt", appliedAtMs);
        root.put("applyCount", applyCount.get());
        root.put("defaultUpstream", defaultUpstream);

        Map<String, Object> upstreamMap = new LinkedHashMap<>();
        for (Upstream upstream : upstreams.values()) {
            Map<String, Object> node = new LinkedHashMap<>();
            node.put("policy", upstream.getPolicy());
            node.put("maxFails", upstream.getMaxFails());
            node.put("failTimeoutMs", upstream.getFailTimeoutMs());
            node.put("healthCheck", Map.of(
                    "enabled", upstream.getHealthCheck().enabled(),
                    "path", upstream.getHealthCheck().path(),
                    "intervalMs", upstream.getHealthCheck().intervalMs()));
            List<Map<String, Object>> serverList = new ArrayList<>();
            for (UpstreamServer server : upstream.getServers()) {
                Map<String, Object> s = new LinkedHashMap<>();
                s.put("id", server.id());
                s.put("status", server.statusText(now));
                s.put("weight", server.getWeight());
                s.put("activeConnections", server.getActiveConnections());
                s.put("totalRequests", server.getTotalRequests());
                s.put("totalFailures", server.getTotalFailures());
                s.put("probeLatencyMs", server.getProbeLatencyMs());
                s.put("lastError", server.getLastError());
                serverList.add(s);
            }
            node.put("servers", serverList);
            upstreamMap.put(upstream.getName(), node);
        }
        root.put("upstreams", upstreamMap);

        List<Map<String, String>> routeList = new ArrayList<>();
        for (EdgeConfig.Route route : routes) {
            routeList.add(Map.of("pathPrefix", route.pathPrefix(), "upstream", route.upstream()));
        }
        root.put("routes", routeList);
        root.put("wsPaths", wsPaths);
        return root;
    }

    public long getVersion() { return version; }
    public String getSource() { return source; }
    public long getAppliedAtMs() { return appliedAtMs; }
    public String getDefaultUpstream() { return defaultUpstream; }
    public List<String> getWsPaths() { return wsPaths; }
    public List<EdgeConfig.Route> getRoutes() { return routes; }

    /** 配置应用结果。 */
    public record ApplyResult(String origin, long version, String source,
                              List<String> addedUpstreams, List<String> removedUpstreams,
                              int addedServers, int removedServers, List<String> changes) {
    }
}
