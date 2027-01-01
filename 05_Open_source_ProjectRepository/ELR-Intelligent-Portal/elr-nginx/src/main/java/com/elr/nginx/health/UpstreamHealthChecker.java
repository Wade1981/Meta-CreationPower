package com.elr.nginx.health;

import com.elr.nginx.upstream.Upstream;
import com.elr.nginx.upstream.UpstreamRegistry;
import com.elr.nginx.upstream.UpstreamServer;
import io.netty.channel.ChannelOption;
import jakarta.annotation.PostConstruct;
import jakarta.annotation.PreDestroy;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import io.netty.handler.codec.http.HttpMethod;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import reactor.core.publisher.Mono;
import reactor.netty.http.client.HttpClient;
import reactor.netty.resources.ConnectionProvider;

import java.time.Duration;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicLong;

/**
 * 【健康检查模块】上游节点的主动探测与故障剔除。
 *
 * <p>本模块补齐了第三方 Nginx 开源版的最大短板：开源版只有"被动失败计数"，
 * 没有主动探测（{@code health_check} 是 Nginx Plus 商业版专属指令）。
 * 结果是：节点在两次真实请求之间挂掉时，必须**牺牲真实用户流量**才能发现。</p>
 *
 * <p><b>双重判定：</b></p>
 * <ul>
 *   <li><b>主动</b>：定时 GET 上游健康端点，连续 {@code fails} 次失败 → 剔除；
 *       连续 {@code passes} 次成功 → 恢复。</li>
 *   <li><b>被动</b>：真实转发失败由代理层调用 {@link UpstreamServer#onFailure}，
 *       在 {@code failTimeoutMs} 窗口内累计 {@code maxFails} 次 → 临时熔断。</li>
 * </ul>
 *
 * <p><b>调度方式：</b>单一秒级 tick + 每节点"距上次探测是否超过自身间隔"，
 * 而不是给每个上游开线程池 —— 节点数量与上游数量变化时无需重建调度器。</p>
 */
@Component
public class UpstreamHealthChecker {

    private static final Logger log = LoggerFactory.getLogger(UpstreamHealthChecker.class);

    private static final String PROBE_CONNECTION_POOL = "elr-edge-health";

    private final UpstreamRegistry registry;

    /** 正在探测中的节点，避免探测堆积（慢上游 + 短间隔）。 */
    private final Set<String> inFlight = ConcurrentHashMap.newKeySet();

    private final AtomicLong probeTotal = new AtomicLong();
    private final AtomicLong probeFailed = new AtomicLong();

    private HttpClient client;

    public UpstreamHealthChecker(UpstreamRegistry registry) {
        this.registry = registry;
    }

    @PostConstruct
    public void init() {
        ConnectionProvider provider = ConnectionProvider.builder(PROBE_CONNECTION_POOL)
                .maxConnections(64)
                .pendingAcquireTimeout(Duration.ofSeconds(2))
                .maxIdleTime(Duration.ofSeconds(30))
                .build();
        this.client = HttpClient.create(provider)
                .option(ChannelOption.CONNECT_TIMEOUT_MILLIS, 2000)
                .compress(false)
                .followRedirect(false)
                .keepAlive(true);
        log.info("主动健康检查已就绪：探测池={}, 并发上限=64", PROBE_CONNECTION_POOL);
    }

    @PreDestroy
    public void shutdown() {
        // 释放探测连接池，避免进程退出时线程/句柄悬挂
        try {
            this.client.configuration().connectionProvider().dispose();
        } catch (Exception e) {
            log.debug("释放健康检查连接池时出现异常（忽略）：{}", e.getMessage());
        }
    }

    /**
     * 秒级调度：对到期节点发起探测。
     *
     * <p>探测为异步 fire-and-forget；结果回写到节点的健康标记上。</p>
     */
    @Scheduled(fixedDelay = 1000)
    public void tick() {
        long now = System.currentTimeMillis();
        for (Upstream upstream : registry.all()) {
            Upstream.HealthCheckSettings hc = upstream.getHealthCheck();
            if (!hc.enabled()) {
                continue;
            }
            for (UpstreamServer server : upstream.getServers()) {
                if (!server.isEnabled()) {
                    continue;
                }
                if (now - server.getLastProbeAtMs() < hc.intervalMs()) {
                    continue;
                }
                if (!inFlight.add(server.id())) {
                    continue;
                }
                server.markProbeStarted();
                probe(server, hc);
            }
        }
    }

    /** 对单个节点发起一次探测。 */
    private void probe(UpstreamServer server, Upstream.HealthCheckSettings hc) {
        String uri = "http://" + server.authority() + hc.path();
        long startNanos = System.nanoTime();
        Duration timeout = Duration.ofMillis(hc.timeoutMs());

        Mono<Integer> probe = client.request(HttpMethod.GET)
                .uri(uri)
                // 探测连接池已在初始化时设置响应超时；这里只负责读取并丢弃响应体
                .responseSingle((resp, bodyMono) -> bodyMono.then().thenReturn(resp.status().code()))
                .timeout(timeout.plusMillis(500));

        probe.subscribe(
                statusCode -> {
                    probeTotal.incrementAndGet();
                    long latencyMs = (System.nanoTime() - startNanos) / 1_000_000;
                    inFlight.remove(server.id());
                    if (statusCode >= 200 && statusCode < 400) {
                        if (server.onProbeSuccess(latencyMs, hc.passes())) {
                            log.warn("上游节点【恢复】: {} 已重新可用（探测延迟 {}ms）", server, latencyMs);
                        }
                    } else {
                        probeFailed.incrementAndGet();
                        if (server.onProbeFailure("HTTP " + statusCode, hc.fails())) {
                            log.error("上游节点【不可用】: {} 健康端点返回 HTTP {}（已满足连续 {} 次失败）",
                                    server, statusCode, hc.fails());
                        }
                    }
                },
                error -> {
                    probeTotal.incrementAndGet();
                    probeFailed.incrementAndGet();
                    inFlight.remove(server.id());
                    String reason = error.getClass().getSimpleName()
                            + (error.getMessage() == null ? "" : ": " + error.getMessage());
                    if (server.onProbeFailure(reason, hc.fails())) {
                        log.error("上游节点【不可用】: {} 探测失败（已满足连续 {} 次失败）: {}",
                                server, hc.fails(), reason);
                    }
                });
    }

    /** 探测统计（供管理面展示）。 */
    public Map<String, Object> stats() {
        return Map.of(
                "probeTotal", probeTotal.get(),
                "probeFailed", probeFailed.get(),
                "inFlight", inFlight.size());
    }
}
