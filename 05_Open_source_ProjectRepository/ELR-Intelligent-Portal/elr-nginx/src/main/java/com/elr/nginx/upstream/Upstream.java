package com.elr.nginx.upstream;

import com.elr.nginx.config.ElrNginxProperties;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * 一个上游集群：一组等价节点 + 选路策略 + 健康检查设置。
 *
 * <p><b>热重载语义：</b>同 {@code host:port} 的节点在重载时**复用原对象**，
 * 从而保留活动连接数、被动熔断窗口、近端探测结论与统计；新增节点立即可用；
 * 移除节点仅从列表摘除，不影响已在途的请求。</p>
 */
public class Upstream {

    private static final Logger log = LoggerFactory.getLogger(Upstream.class);

    /** 主动健康检查设置（可热重载，用于判断是否需要重新调度探测任务）。 */
    public record HealthCheckSettings(boolean enabled, String path, long intervalMs,
                                      long timeoutMs, int fails, int passes) {
        public static HealthCheckSettings from(ElrNginxProperties.HealthCheck hc) {
            if (hc == null) {
                return new HealthCheckSettings(true, "/actuator/health", 5000L, 2000L, 2, 2);
            }
            return new HealthCheckSettings(
                    hc.isEnabled(),
                    hc.getPath() == null || hc.getPath().isBlank() ? "/actuator/health" : hc.getPath(),
                    hc.getIntervalMs() <= 0 ? 5000L : hc.getIntervalMs(),
                    hc.getTimeoutMs() <= 0 ? 2000L : hc.getTimeoutMs(),
                    hc.getFails() <= 0 ? 2 : hc.getFails(),
                    hc.getPasses() <= 0 ? 2 : hc.getPasses());
        }
    }

    private final String name;

    private volatile String policy = SmoothWeightedRoundRobin.NAME;
    private volatile LoadBalancer loadBalancer = new SmoothWeightedRoundRobin();

    private volatile int maxFails = 3;
    private volatile long failTimeoutMs = 5000L;

    private volatile HealthCheckSettings healthCheck =
            new HealthCheckSettings(true, "/actuator/health", 5000L, 2000L, 2, 2);

    /** 节点列表（整体替换，保证读方看到一致快照）。 */
    private volatile List<UpstreamServer> servers = List.of();

    public Upstream(String name) {
        this.name = name;
    }

    // ==================================================================
    // 配置刷新
    // ==================================================================

    /**
     * 按配置重建本集群。
     *
     * @return 变更摘要，用于日志与审计
     */
    public synchronized ChangeSummary reconfigure(ElrNginxProperties.UpstreamDef def) {
        List<String> changes = new ArrayList<>();

        // ---- 策略 ----
        String newPolicy = def.getPolicy() == null || def.getPolicy().isBlank()
                ? SmoothWeightedRoundRobin.NAME
                : def.getPolicy().trim().toLowerCase();
        if (!newPolicy.equals(this.policy)) {
            this.policy = newPolicy;
            this.loadBalancer = createLoadBalancer(newPolicy);
            changes.add("policy=" + newPolicy);
        }

        if (this.maxFails != def.getMaxFails()) {
            changes.add("maxFails=" + def.getMaxFails());
            this.maxFails = def.getMaxFails();
        }
        if (this.failTimeoutMs != def.getFailTimeoutMs()) {
            changes.add("failTimeoutMs=" + def.getFailTimeoutMs());
            this.failTimeoutMs = def.getFailTimeoutMs();
        }

        HealthCheckSettings newHealthCheck = HealthCheckSettings.from(def.getHealthCheck());
        if (!newHealthCheck.equals(this.healthCheck)) {
            changes.add("healthCheck=" + newHealthCheck.path()
                    + "(" + newHealthCheck.intervalMs() + "ms)");
            this.healthCheck = newHealthCheck;
        }

        // ---- 节点（按 host:port 复用运行态）----
        Map<String, UpstreamServer> existingById = new HashMap<>();
        for (UpstreamServer server : this.servers) {
            existingById.put(server.id(), server);
        }

        List<UpstreamServer> next = new ArrayList<>();
        List<String> added = new ArrayList<>();
        for (ElrNginxProperties.ServerDef defServer : def.getServers()) {
            String id = defServer.getHost() + ":" + defServer.getPort();
            UpstreamServer server = existingById.remove(id);
            if (server == null) {
                server = new UpstreamServer(name, defServer.getHost(), defServer.getPort(), defServer.getWeight());
                added.add(id);
            } else if (server.applyConfig(defServer, def.getMaxFails(), def.getFailTimeoutMs())) {
                changes.add("server " + id + " 参数更新");
            }
            next.add(server);
        }

        List<String> removed = new ArrayList<>(existingById.keySet());
        if (!added.isEmpty()) {
            changes.add("新增节点 " + added);
        }
        if (!removed.isEmpty()) {
            changes.add("移除节点 " + removed);
        }

        this.servers = List.copyOf(next);
        return new ChangeSummary(added, removed, changes);
    }

    private static LoadBalancer createLoadBalancer(String policy) {
        return switch (policy) {
            case LeastConnectionsLoadBalancer.NAME -> new LeastConnectionsLoadBalancer();
            case SmoothWeightedRoundRobin.NAME -> new SmoothWeightedRoundRobin();
            // 未知策略退回默认，避免配置笔误导致整个边缘不可用
            default -> {
                log.warn("未知负载均衡策略 '{}'，回退为 {}", policy, SmoothWeightedRoundRobin.NAME);
                yield new SmoothWeightedRoundRobin();
            }
        };
    }

    /** 变更摘要。 */
    public record ChangeSummary(List<String> addedServers, List<String> removedServers, List<String> changes) {
        public boolean isEmpty() {
            return addedServers.isEmpty() && removedServers.isEmpty() && changes.isEmpty();
        }
    }

    // ==================================================================
    // 选路
    // ==================================================================

    public List<UpstreamServer> availableServers() {
        long now = System.currentTimeMillis();
        List<UpstreamServer> all = this.servers;
        List<UpstreamServer> available = new ArrayList<>(all.size());
        for (UpstreamServer server : all) {
            if (server.available(now)) {
                available.add(server);
            }
        }
        return available;
    }

    /** 正常路径：一次选路（与 Nginx 行为一致，只推进一次权重）。 */
    public UpstreamServer pick() {
        List<UpstreamServer> available = availableServers();
        if (available.isEmpty()) {
            return null;
        }
        return loadBalancer.pick(available);
    }

    /**
     * 失败重试路径：排除已失败的节点后，再选最多 {@code count} 个**不同**候选。
     *
     * <p>只在失败时才调用，因此常见路径不承担额外的权重推进开销。</p>
     */
    public List<UpstreamServer> pickAlternatives(UpstreamServer exclude, int count) {
        List<UpstreamServer> pool = availableServers();
        pool.remove(exclude);
        List<UpstreamServer> picked = new ArrayList<>();
        while (picked.size() < count && !pool.isEmpty()) {
            UpstreamServer server = loadBalancer.pick(pool);
            if (server == null) {
                break;
            }
            picked.add(server);
            pool.remove(server);
        }
        return picked;
    }

    public boolean hasAvailable() {
        long now = System.currentTimeMillis();
        for (UpstreamServer server : this.servers) {
            if (server.available(now)) {
                return true;
            }
        }
        return false;
    }

    // ==================================================================
    // getter
    // ==================================================================

    public String getName() { return name; }
    public String getPolicy() { return policy; }
    public int getMaxFails() { return maxFails; }
    public long getFailTimeoutMs() { return failTimeoutMs; }
    public HealthCheckSettings getHealthCheck() { return healthCheck; }
    public List<UpstreamServer> getServers() { return servers; }

    public UpstreamServer findServer(String id) {
        for (UpstreamServer server : this.servers) {
            if (server.id().equals(id)) {
                return server;
            }
        }
        return null;
    }

    @Override
    public String toString() {
        return "Upstream{" + name + ", policy=" + policy + ", servers=" + servers.size() + "}";
    }
}
