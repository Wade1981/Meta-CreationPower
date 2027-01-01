package com.elr.nginx.upstream;

import com.elr.nginx.config.ElrNginxProperties;

import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;

/**
 * 一个上游节点的「运行态」。
 *
 * <p>这里刻意把「配置」与「运行态」放在一起：配置（host/port/weight）在热重载时会被更新，
 * 而运行态（活动连接数、失败窗口、健康标记、统计）必须**跨重载保留**——
 * 否则每次改配置都会把熔断状态和连接计数清零，造成流量抖动。</p>
 *
 * <p>可用性 = 配置启用 且 未被运维摘除 且 主动探测健康 且 不在被动熔断窗口 且 未达最大连接数。</p>
 */
public class UpstreamServer {

    private final String upstreamName;
    private final String host;
    private final int port;

    /** 配置里的权重。 */
    private volatile int configuredWeight;
    /** 运维临时覆写的权重（优先于配置；null 表示未覆写）。 */
    private volatile Integer weightOverride;

    /** 平滑加权轮询的当前权重（算法内部状态）。 */
    private final AtomicInteger currentWeight = new AtomicInteger(0);

    private volatile int maxConns;

    /** 配置是否启用（重载时按配置刷新）。 */
    private volatile boolean configEnabled = true;
    /** 运维是否摘除（重载不会覆盖，保证人工下线动作不被配置刷新"复活"）。 */
    private volatile boolean adminDisabled = false;

    /** 主动探测结论。 */
    private volatile boolean healthy = true;

    /** 被动熔断窗口结束时间戳（毫秒）。 */
    private volatile long ejectedUntilMs = 0L;

    private volatile int maxFails = 3;
    private volatile long failTimeoutMs = 5000L;

    // ---- 运行统计 ----
    private final AtomicInteger activeConnections = new AtomicInteger(0);
    private final AtomicLong totalRequests = new AtomicLong(0);
    private final AtomicLong totalFailures = new AtomicLong(0);
    /** 熔断窗口内的累计失败数。 */
    private final AtomicInteger activeFailureCount = new AtomicInteger(0);

    private volatile long lastFailureAtMs = 0L;
    private volatile long lastSuccessAtMs = 0L;
    private volatile long lastProbeAtMs = 0L;
    private volatile long probeLatencyMs = -1L;
    private volatile int consecutiveProbePasses = 0;
    private volatile int consecutiveProbeFails = 0;
    private volatile String lastError;

    public UpstreamServer(String upstreamName, String host, int port, int weight) {
        this.upstreamName = upstreamName;
        this.host = host;
        this.port = port;
        this.configuredWeight = weight;
    }

    // ==================================================================
    // 标识
    // ==================================================================

    public String id() {
        return host + ":" + port;
    }

    /** 转发目标 authority。 */
    public String authority() {
        return host + ":" + port;
    }

    public String getUpstreamName() { return upstreamName; }
    public String getHost() { return host; }
    public int getPort() { return port; }

    // ==================================================================
    // 权重
    // ==================================================================

    public int getWeight() {
        Integer override = weightOverride;
        return override != null ? override : configuredWeight;
    }

    public int getConfiguredWeight() { return configuredWeight; }

    public Integer getWeightOverride() { return weightOverride; }

    public void setWeightOverride(Integer weightOverride) { this.weightOverride = weightOverride; }

    public AtomicInteger currentWeightRef() { return currentWeight; }

    // ==================================================================
    // 可用性
    // ==================================================================

    public boolean available() {
        return available(System.currentTimeMillis());
    }

    public boolean available(long nowMs) {
        if (!configEnabled || adminDisabled || !healthy || nowMs < ejectedUntilMs) {
            return false;
        }
        int max = maxConns;
        return max <= 0 || activeConnections.get() < max;
    }

    /** 健康（不含连接数与熔断窗口）—— 供状态展示区分"为什么不可用"。 */
    public boolean isHealthy() { return healthy; }

    public boolean isInFailWindow(long nowMs) { return nowMs < ejectedUntilMs; }

    public boolean isEnabled() { return configEnabled && !adminDisabled; }

    // ==================================================================
    // 连接许可
    // ==================================================================

    /** 尝试占用一个并发额度；false 表示已达上限，应换节点。 */
    public boolean tryAcquire() {
        int max = maxConns;
        if (max <= 0) {
            activeConnections.incrementAndGet();
            return true;
        }
        if (activeConnections.incrementAndGet() > max) {
            activeConnections.decrementAndGet();
            return false;
        }
        return true;
    }

    public void release() {
        activeConnections.updateAndGet(v -> v > 0 ? v - 1 : 0);
    }

    public int getActiveConnections() { return activeConnections.get(); }

    // ==================================================================
    // 结果上报
    // ==================================================================

    public void onRequestStart() {
        totalRequests.incrementAndGet();
    }

    /** 转发成功：清空熔断计数与残留故障描述。 */
    public void onSuccess() {
        activeFailureCount.set(0);
        lastSuccessAtMs = System.currentTimeMillis();
        // 节点确实服务成功了，先前的故障描述已经过时
        lastError = null;
    }

    /**
     * 转发失败（连接失败 / 超时 / 上游无响应）。
     *
     * @return true 表示本次失败触发了熔断（该节点被临时摘除）
     */
    public boolean onFailure(String error) {
        long now = System.currentTimeMillis();
        totalFailures.incrementAndGet();
        lastFailureAtMs = now;
        lastError = truncate(error);
        int fails = activeFailureCount.incrementAndGet();
        int threshold = Math.max(1, maxFails);
        if (fails >= threshold) {
            activeFailureCount.set(0);
            ejectedUntilMs = now + Math.max(0L, failTimeoutMs);
            return true;
        }
        return false;
    }

    // ==================================================================
    // 主动探测结论
    // ==================================================================

    /**
     * 探测成功。
     *
     * @param passesNeeded 连续成功多少次判定为恢复
     * @return true 表示健康状态发生了变化
     */
    public boolean onProbeSuccess(long latencyMs, int passesNeeded) {
        lastProbeAtMs = System.currentTimeMillis();
        probeLatencyMs = latencyMs;
        consecutiveProbeFails = 0;
        // 探测可达即说明节点已恢复：清除残留故障描述，否则会出现
        // 「status=UP 但 lastError 仍显示 Connection refused」的误读。
        lastError = null;
        int passes = consecutiveProbePasses + 1;
        consecutiveProbePasses = passes;
        if (!healthy && passes >= Math.max(1, passesNeeded)) {
            healthy = true;
            activeFailureCount.set(0);
            return true;
        }
        return false;
    }

    /**
     * 探测失败。
     *
     * @param failsNeeded 连续失败多少次判定为不可用
     * @return true 表示健康状态发生了变化
     */
    public boolean onProbeFailure(String error, int failsNeeded) {
        lastProbeAtMs = System.currentTimeMillis();
        lastError = truncate(error);
        consecutiveProbePasses = 0;
        int fails = consecutiveProbeFails + 1;
        consecutiveProbeFails = fails;
        if (healthy && fails >= Math.max(1, failsNeeded)) {
            healthy = false;
            return true;
        }
        return false;
    }

    /** 被主动探测判定失败时也要记录失败时间，便于排障。 */
    public void markProbeLatency(long latencyMs) {
        this.probeLatencyMs = latencyMs;
        this.lastProbeAtMs = System.currentTimeMillis();
    }

    /** 探测开始：仅更新时间戳，用于间隔控制与防重入。 */
    public void markProbeStarted() {
        this.lastProbeAtMs = System.currentTimeMillis();
    }

    // ==================================================================
    // 配置刷新（热重载）——保留运行态
    // ==================================================================

    /**
     * 用配置刷新本节点，保留运行态。
     *
     * @return true 表示配置确实发生了变化
     */
    public boolean applyConfig(ElrNginxProperties.ServerDef def, int maxFails, long failTimeoutMs) {
        boolean changed = false;
        if (configuredWeight != def.getWeight()) {
            configuredWeight = def.getWeight();
            changed = true;
        }
        if (maxConns != def.getMaxConns()) {
            maxConns = def.getMaxConns();
            changed = true;
        }
        if (configEnabled != def.isEnabled()) {
            configEnabled = def.isEnabled();
            changed = true;
        }
        if (this.maxFails != maxFails) {
            this.maxFails = maxFails;
            changed = true;
        }
        if (this.failTimeoutMs != failTimeoutMs) {
            this.failTimeoutMs = failTimeoutMs;
            changed = true;
        }
        return changed;
    }

    // ==================================================================
    // 运维动作
    // ==================================================================

    /** 摘除（排空）：不再接新流量，在途请求不受影响。 */
    public void drain() { this.adminDisabled = true; }

    /**
     * 恢复接流。
     *
     * <p>节点健康时一并清除残留故障描述：运维看板上「状态 UP 却仍显示旧错误」极易被误读为
     * 故障尚未恢复。节点仍不健康时**保留**原因，避免排障线索丢失。</p>
     */
    public void resume() {
        this.adminDisabled = false;
        if (healthy) {
            this.lastError = null;
        }
    }

    public boolean isAdminDisabled() { return adminDisabled; }

    /** 清除被动熔断窗口（排障用：确认上游已恢复但窗口未到时手动放行）。 */
    public void clearEjection() {
        this.ejectedUntilMs = 0L;
        this.activeFailureCount.set(0);
        if (healthy) {
            this.lastError = null;
        }
    }

    // ==================================================================
    // 状态输出
    // ==================================================================

    public String statusText(long nowMs) {
        if (!configEnabled) return "DISABLED";
        if (adminDisabled) return "DRAINED";
        if (!healthy) return "UNHEALTHY";
        if (nowMs < ejectedUntilMs) return "EJECTED";
        if (!available(nowMs)) return "SATURATED";
        return "UP";
    }

    public long getActiveFailureCount() { return activeFailureCount.get(); }
    public long getTotalRequests() { return totalRequests.get(); }
    public long getTotalFailures() { return totalFailures.get(); }
    public long getLastFailureAtMs() { return lastFailureAtMs; }
    public long getLastSuccessAtMs() { return lastSuccessAtMs; }
    public long getLastProbeAtMs() { return lastProbeAtMs; }
    public long getEjectedUntilMs() { return ejectedUntilMs; }
    public long getProbeLatencyMs() { return probeLatencyMs; }
    public int getConsecutiveProbeFails() { return consecutiveProbeFails; }
    public int getConsecutiveProbePasses() { return consecutiveProbePasses; }
    public String getLastError() { return lastError; }
    public int getMaxConns() { return maxConns; }

    private static String truncate(String text) {
        if (text == null) {
            return null;
        }
        return text.length() <= 200 ? text : text.substring(0, 200);
    }

    @Override
    public String toString() {
        return upstreamName + "/" + id();
    }
}