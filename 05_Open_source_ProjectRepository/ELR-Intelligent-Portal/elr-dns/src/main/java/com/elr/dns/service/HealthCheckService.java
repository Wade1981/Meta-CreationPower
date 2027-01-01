package com.elr.dns.service;

import jakarta.annotation.PostConstruct;
import jakarta.annotation.PreDestroy;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.net.InetSocketAddress;
import java.net.Socket;
import java.util.List;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;

/**
 * 服务实例健康检查 + 幽灵实例清理。
 *
 * <p>相对于历史实现，修复了以下问题：</p>
 * <ul>
 *   <li>{@code performHealthChecks} 原来是空实现（只打印一行），健康状态永远为 true，
 *       不可用实例会一直参与解析结果下发；现真正遍历实例并回写健康状态。</li>
 *   <li>{@code isHealthy} 原来用 {@code new Socket(host, port)}，<b>没有连接超时</b>，
 *       遇到丢包或防火墙丢包时会一直阻塞，把调度线程池（5 个线程）全部占死；
 *       现改用 {@code connect(addr, timeout)}。</li>
 *   <li>线程池原来永不关闭（非守护线程会导致 JVM 无法退出）；现改为单线程守护线程池 + {@code @PreDestroy} 关闭。</li>
 *   <li>由于定时任务一旦抛出异常就会被永久取消，这里统一兜住异常。</li>
 *   <li>使用 {@code scheduleWithFixedDelay} 替代 {@code scheduleAtFixedRate}，避免单次检查超时后任务重叠堆积。</li>
 *   <li><b>新增幽灵实例清理</b>：节点下线 / 缩容后，只在实例表里留下 {@code healthy=false} 的记录，
 *       永不删除，实例表只增不减。现每轮顺带清理「心跳已过期」的实例。</li>
 * </ul>
 */
@Service
public class HealthCheckService {

    private static final Logger log = LoggerFactory.getLogger(HealthCheckService.class);

    /** 连接超时（毫秒）。必须有超时，否则不可达地址会让检查线程永久阻塞。 */
    private static final int CONNECT_TIMEOUT_MS = 2000;

    private static final long DEFAULT_INTERVAL_SECONDS = 30L;
    private static final long DEFAULT_INSTANCE_TTL_SECONDS = 120L;

    private final ScheduledExecutorService executorService;
    private final DnsService dnsService;
    private final DnsResolveMetrics metrics;

    @Value("${elr.dns.health-check.enabled:true}")
    private boolean enabled = true;

    @Value("${elr.dns.health-check.interval:30}")
    private long intervalSeconds = DEFAULT_INTERVAL_SECONDS;

    /**
     * 心跳有效期（秒）。超过该时长未收到注册/心跳的实例，视为节点已下线并被物理删除。
     *
     * <p>取值应 ≥ 3 × 各节点 {@code register.interval-ms}（{@code elr-nginx} 默认 30 秒），
     * 否则网络抖动会造成正常节点被反复误删、反复重建。</p>
     */
    @Value("${elr.dns.instance.ttl-seconds:120}")
    private long instanceTtlSeconds = DEFAULT_INSTANCE_TTL_SECONDS;

    public HealthCheckService(DnsService dnsService, DnsResolveMetrics metrics) {
        this.dnsService = dnsService;
        this.metrics = metrics;
        this.executorService = Executors.newSingleThreadScheduledExecutor(runnable -> {
            Thread thread = new Thread(runnable, "elr-dns-health-check");
            thread.setDaemon(true);
            return thread;
        });
    }

    /**
     * 启动健康检查调度。放在 {@code @PostConstruct} 中，确保 {@code @Value} 配置已完成注入。
     */
    @PostConstruct
    public void start() {
        if (!enabled) {
            log.info("实例健康检查已关闭（elr.dns.health-check.enabled=false）");
            return;
        }
        long interval = intervalSeconds > 0 ? intervalSeconds : DEFAULT_INTERVAL_SECONDS;
        executorService.scheduleWithFixedDelay(this::performHealthChecksSafely, interval, interval, TimeUnit.SECONDS);
        log.info("实例健康检查已启动: interval={}s, connectTimeout={}ms, instanceTtl={}s",
                interval, CONNECT_TIMEOUT_MS, instanceTtlSeconds);
    }

    private void performHealthChecksSafely() {
        try {
            performHealthChecks();
        } catch (Throwable t) {
            // 定时任务抛异常会被永久取消，这里必须兜住
            log.warn("实例健康检查执行失败: {}", t.getMessage());
        }
    }

    /**
     * 先清理幽灵实例，再探测连通性并回写健康状态。
     *
     * <p>顺序很关键：先清理可以避免为一个已经下线的节点白做一次连接探测（每次最长阻塞 2 秒）。</p>
     */
    private void performHealthChecks() {
        // 1) 清理心跳已过期的实例（节点下线 / 缩容后留下的记录）
        int evicted = dnsService.evictStaleInstances(instanceTtlSeconds);

        // 2) 探测连通性
        List<ServiceInstanceInfo> instances = dnsService.listInstances();
        if (instances.isEmpty()) {
            metrics.updateInstanceStats(0, 0);
            return;
        }

        int healthyCount = 0;
        for (ServiceInstanceInfo instance : instances) {
            boolean healthy = isHealthy(instance.ipAddress(), instance.port());
            if (healthy != instance.healthy()) {
                dnsService.updateHealthStatus(instance.id(), healthy);
                log.info("实例健康状态变化: {}:{} -> {}",
                        instance.ipAddress(), instance.port(), healthy ? "健康" : "不可用");
            }
            if (healthy) {
                healthyCount++;
            }
        }

        metrics.updateInstanceStats(instances.size(), healthyCount);
        log.debug("实例健康检查完成: total={}, healthy={}, evicted={}",
                instances.size(), healthyCount, evicted);
    }

    /**
     * Check if a service instance is healthy
     *
     * @param ipAddress IP address
     * @param port      port number
     * @return true if healthy, false otherwise
     */
    public boolean isHealthy(String ipAddress, int port) {
        if (ipAddress == null || ipAddress.isBlank() || port <= 0 || port > 65535) {
            return false;
        }
        try (Socket socket = new Socket()) {
            // 必须指定连接超时：new Socket(host, port) 默认无超时，可能永久阻塞
            socket.connect(new InetSocketAddress(ipAddress, port), CONNECT_TIMEOUT_MS);
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    /**
     * Shutdown the executor service
     */
    @PreDestroy
    public void shutdown() {
        executorService.shutdownNow();
        try {
            if (!executorService.awaitTermination(2, TimeUnit.SECONDS)) {
                log.warn("健康检查线程池未能在 2 秒内关闭");
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }
}
