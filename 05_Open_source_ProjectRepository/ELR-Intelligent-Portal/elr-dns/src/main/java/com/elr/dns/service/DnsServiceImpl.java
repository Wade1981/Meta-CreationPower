package com.elr.dns.service;

import com.elr.dns.service.cache.RegionLookupCache;
import com.elr.dns.service.geo.IpAddresses;
import com.elr.dns.service.geo.RegionMapping;
import com.elr.dns.service.scheduling.ResolveContext;
import com.elr.dns.service.scheduling.SchedulingStrategy;
import com.elr.dns.service.scheduling.SchedulingTier;
import com.elr.dns.service.scheduling.SelectionResult;
import com.elr.dns.service.store.InstanceStore;
import com.elr.dns.service.store.ServiceInstanceRecord;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * DNS 解析服务实现：<b>「健康过滤 -> 分层就近 -> 平滑加权轮询」三段式调度</b>。
 *
 * <p>存储层抽象为可插拔的 {@link InstanceStore}：单机默认走内存，集群部署时切 Redis，
 * 从而保证「在任一节点注册的实例，所有节点都能解析到；任一节点探得的健康状态，全集群共享」。</p>
 *
 * <p><b>调度实现已从本类抽出，本类只负责编排：</b></p>
 * <ul>
 *   <li>{@link SchedulingStrategy} 决定「选哪一类实例」（纯加权 / 分层就近，可插拔）；</li>
 *   <li>{@link RegionLookupCache} 负责「客户端 IP -> 归属地」的解析与缓存。</li>
 * </ul>
 *
 * <p><b>本类不持有任何「域名 -> 最终实例」的缓存。</b>缓存最终实例会同时破坏平滑加权轮询
 * （一个 TTL 窗口内所有请求命中同一实例）与故障摘除时效性（实例挂掉后继续下发死地址）。
 * 详见 {@link RegionLookupCache} 的类注释。</p>
 *
 * <p>历史缺陷（均已修复）：</p>
 * <ul>
 *   <li>线程安全：{@code domains}/{@code instances} 原为 ArrayList，被 HTTP 线程与健康检查线程并发读写，
 *       {@code resolveDomain} 迭代期间调用 {@code addServiceInstance} 会抛
 *       {@link java.util.ConcurrentModificationException}。</li>
 *   <li>负载均衡：原实现注释写“round-robin”，实际是 random 且完全忽略 weight，导致加权失效、流量倾斜。</li>
 *   <li>健康状态更新：原实现把 instanceId 当作 List 下标，实例增删后下标错位，会更新到错误实例上。</li>
 *   <li>封装泄漏：{@code getAllDomains} 原来直接返回内部集合，调用方可随意修改服务内部状态。</li>
 *   <li><b>实例表无限膨胀</b>：{@code addServiceInstance} 原来无条件新建记录，
 *       而各节点每 30 秒心跳一次都会调用它，导致同一节点被登记成几十上百条记录、
 *       权重语义被彻底破坏。现改为按「域名 + IP + 端口」做幂等 upsert。</li>
 *   <li><b>{@code clientIp} 被完全忽略</b>：原来只做加权轮询，“地域就近”名存实亡。现接入分层就近调度。</li>
 * </ul>
 */
@Service
public class DnsServiceImpl implements DnsService {

    private static final Logger log = LoggerFactory.getLogger(DnsServiceImpl.class);

    /** 无可用实例时的兜底地址。 */
    private static final String FALLBACK_IP = "127.0.0.1";

    private static final int DEFAULT_WEIGHT = 1;
    private static final int DEFAULT_TTL = 3600;
    private static final int MAX_PORT = 65535;

    private final InstanceStore instanceStore;
    private final SchedulingStrategy schedulingStrategy;
    private final RegionLookupCache regionLookupCache;
    private final DnsResolveMetrics metrics;

    /**
     * 注册是低频操作（每节点 30 秒一次），用一把锁把「查重 -> 写入」串行化即可保证幂等，
     * 不必为它引入存储层事务或分布式锁。
     *
     * <p>残留风险：{@code store-mode=redis/http} 下若同一实例被<b>两个不同的调用方</b>同时注册，
     * 仍可能产生两条记录。正常部署下每个节点只注册自己的 IP，不会发生；如需彻底消除，
     * 应在存储层用 Lua / 原子操作实现 upsert。</p>
     */
    private final Object registrationLock = new Object();

    public DnsServiceImpl(InstanceStore instanceStore,
                          SchedulingStrategy schedulingStrategy,
                          RegionLookupCache regionLookupCache,
                          DnsResolveMetrics metrics) {
        this.instanceStore = instanceStore;
        this.schedulingStrategy = schedulingStrategy;
        this.regionLookupCache = regionLookupCache;
        this.metrics = metrics;
    }

    @Override
    public String resolveDomain(String domainName, String clientIp) {
        return resolve(domainName, clientIp).ip();
    }

    @Override
    public ResolveResult resolve(String domainName, String clientIp) {
        // 客户端 IP 先规范化：取 X-Forwarded-For 第一跳并剥离端口，
        // 既用于地域解析，也用于响应回显（回显原始值会让同一客户端看起来像不同来源）。
        String displayClientIp = IpAddresses.normalizeForDisplay(clientIp);
        String normalizedDomain = normalize(domainName);

        if (normalizedDomain == null) {
            metrics.onFallback();
            return new ResolveResult(FALLBACK_IP, displayClientIp, null, null, SchedulingTier.FALLBACK);
        }

        long startedAt = System.nanoTime();

        // 第一段：健康过滤。不可用实例绝不参与下发。
        List<ServiceInstanceRecord> available = new ArrayList<>();
        for (ServiceInstanceRecord record : instanceStore.listByDomain(normalizedDomain)) {
            if (record.healthy()) {
                available.add(record);
            }
        }

        if (available.isEmpty()) {
            metrics.onFallback();
            log.debug("域名 {} 无可用实例，下发兜底地址 {}", normalizedDomain, FALLBACK_IP);
            return new ResolveResult(FALLBACK_IP, displayClientIp, null, null, SchedulingTier.FALLBACK);
        }

        // 第二、三段：分层就近 + 层内平滑加权轮询（由 SchedulingStrategy 编排）
        SelectionResult selection = schedulingStrategy.select(
                available, new ResolveContext(normalizedDomain, clientIp));

        metrics.onResolve(selection.tier(), System.nanoTime() - startedAt);

        ServiceInstanceRecord chosen = selection.instance();
        return new ResolveResult(
                chosen.ipAddress(),
                displayClientIp,
                selection.clientLocation() == null ? null : selection.clientLocation().region(),
                chosen.region(),
                selection.tier());
    }

    @Override
    public List<String> getAllDomains() {
        // 返回副本，避免调用方直接修改内部状态
        return new ArrayList<>(instanceStore.loadDomains().keySet());
    }

    @Override
    public List<ServiceInstanceInfo> listInstances() {
        List<ServiceInstanceRecord> records = instanceStore.listAll();
        List<ServiceInstanceInfo> snapshot = new ArrayList<>(records.size());
        for (ServiceInstanceRecord record : records) {
            snapshot.add(new ServiceInstanceInfo(
                    record.id(), record.domainName(), record.ipAddress(),
                    record.port(), record.weight(), record.region(), record.healthy(),
                    record.lastSeenEpochMs()));
        }
        return snapshot;
    }

    @Override
    public void addDomain(String domainName, int ttl) {
        String normalized = normalize(domainName);
        if (normalized == null) {
            throw new IllegalArgumentException("domainName 不能为空");
        }
        // TTL 必须为正数，否则下游缓存策略会立即失效
        instanceStore.saveDomain(normalized, ttl > 0 ? ttl : DEFAULT_TTL);
    }

    @Override
    public void addServiceInstance(String domainName, String ipAddress, int port, int weight, String region) {
        String normalizedDomain = normalize(domainName);
        if (normalizedDomain == null) {
            throw new IllegalArgumentException("domainName 不能为空");
        }
        String normalizedIp = normalize(ipAddress);
        if (normalizedIp == null) {
            throw new IllegalArgumentException("ipAddress 不能为空");
        }
        if (port <= 0 || port > MAX_PORT) {
            throw new IllegalArgumentException("port 必须在 1-" + MAX_PORT + " 之间");
        }

        int declaredWeight = Math.max(weight, DEFAULT_WEIGHT);
        // null 表示「节点未声明地域」，而不是「地域为空」——两者语义不同
        String declaredRegion = RegionMapping.normalize(region);
        long now = System.currentTimeMillis();

        synchronized (registrationLock) {
            ServiceInstanceRecord existing =
                    instanceStore.findInstance(normalizedDomain, normalizedIp, port).orElse(null);

            if (existing != null) {
                // 幂等刷新：
                //  - 保留 id 与 healthy（健康状态只由健康检查线程改写，心跳不得“复活”实例）
                //  - weight 以节点自述为准
                //  - region 仅在节点显式声明时覆盖，避免把运维手工设置的地域冲掉
                instanceStore.saveInstance(new ServiceInstanceRecord(
                        existing.id(),
                        existing.domainName(),
                        existing.ipAddress(),
                        existing.port(),
                        declaredWeight,
                        declaredRegion != null ? declaredRegion : existing.region(),
                        existing.healthy(),
                        now));
                return;
            }

            instanceStore.saveInstance(new ServiceInstanceRecord(
                    instanceStore.nextInstanceId(),
                    normalizedDomain,
                    normalizedIp,
                    port,
                    declaredWeight,
                    declaredRegion != null ? declaredRegion : RegionMapping.DEFAULT_REGION,
                    true,
                    now));
        }
    }

    @Override
    public boolean updateHealthStatus(long instanceId, boolean healthStatus) {
        // 按稳定 ID 定位，而不是把 ID 当 List 下标使用
        boolean updated = instanceStore.updateHealth(instanceId, healthStatus);
        if (updated && !healthStatus) {
            // 实例被摘除期间不再参与加权轮询，需清空其动态权重，
            // 否则恢复后可能因累计的负权重被长期“冷落”。
            schedulingStrategy.forget(instanceId);
        }
        return updated;
    }

    @Override
    public boolean updateInstanceMeta(long instanceId, Integer weight, String region) {
        ServiceInstanceRecord existing = instanceStore.findInstanceById(instanceId).orElse(null);
        if (existing == null) {
            return false;
        }
        int newWeight = weight == null ? existing.weight() : Math.max(weight, DEFAULT_WEIGHT);
        String newRegion = existing.region();
        if (region != null) {
            String normalized = RegionMapping.normalize(region);
            newRegion = normalized != null ? normalized : RegionMapping.DEFAULT_REGION;
        }
        instanceStore.saveInstance(existing.withMeta(newWeight, newRegion, System.currentTimeMillis()));
        // 权重变化后清空动态权重，让新权重的分配比例立即从零开始累计，
        // 而不是被旧权重累积出的偏差拖住。
        schedulingStrategy.forget(instanceId);
        return true;
    }

    @Override
    public boolean deleteInstance(long instanceId) {
        boolean removed = instanceStore.deleteInstance(instanceId);
        if (removed) {
            schedulingStrategy.forget(instanceId);
        }
        return removed;
    }

    @Override
    public int deleteDomain(String domainName) {
        String normalized = normalize(domainName);
        if (normalized == null) {
            throw new IllegalArgumentException("domainName 不能为空");
        }
        // 先取快照再删除：删除后无法再知道有哪些实例需要清理调度策略中的动态权重
        List<ServiceInstanceRecord> existing = instanceStore.listByDomain(normalized);
        int removedInstances = instanceStore.deleteInstancesByDomain(normalized);
        for (ServiceInstanceRecord record : existing) {
            schedulingStrategy.forget(record.id());
        }
        instanceStore.deleteDomain(normalized);
        log.info("删除域名 {} 及其 {} 个实例", normalized, removedInstances);
        return removedInstances;
    }

    @Override
    public int evictStaleInstances(long ttlSeconds) {
        if (ttlSeconds <= 0) {
            return 0;
        }
        long threshold = System.currentTimeMillis() - ttlSeconds * 1000L;
        List<Long> evicted = instanceStore.evictStale(threshold);
        for (Long instanceId : evicted) {
            schedulingStrategy.forget(instanceId);
        }
        if (!evicted.isEmpty()) {
            log.info("清理心跳过期实例: count={}, ttl={}s", evicted.size(), ttlSeconds);
        }
        return evicted.size();
    }

    @Override
    public boolean reloadGeoData() {
        boolean reloaded = regionLookupCache.resolver().reload();
        // 必须清缓存：否则旧结果会继续生效到 TTL 到期，热加载看起来「没生效」
        regionLookupCache.invalidate();
        log.info("地域数据热加载: reloaded={}, mode={}, entries={}",
                reloaded, regionLookupCache.resolverMode(), regionLookupCache.resolver().entryCount());
        return reloaded;
    }

    @Override
    public DnsStats stats() {
        List<ServiceInstanceRecord> all = instanceStore.listAll();
        int healthy = 0;
        for (ServiceInstanceRecord record : all) {
            if (record.healthy()) {
                healthy++;
            }
        }
        // 顺手刷新仪表盘：这两个值只在健康检查周期与显式查询时更新，不必放到解析热路径上
        metrics.updateInstanceStats(all.size(), healthy);
        metrics.updateRegionCacheSize(regionLookupCache.size());

        Map<String, Long> resolveByTier = new LinkedHashMap<>();
        for (int tier = SchedulingTier.FALLBACK; tier <= SchedulingTier.GLOBAL; tier++) {
            resolveByTier.put(SchedulingTier.name(tier), metrics.tierCount(tier));
        }

        Map<String, Long> geoByResult = new LinkedHashMap<>();
        geoByResult.put(DnsResolveMetrics.GEO_RESOLVED, metrics.geoCount(DnsResolveMetrics.GEO_RESOLVED));
        geoByResult.put(DnsResolveMetrics.GEO_UNKNOWN, metrics.geoCount(DnsResolveMetrics.GEO_UNKNOWN));
        geoByResult.put(DnsResolveMetrics.GEO_PRIVATE, metrics.geoCount(DnsResolveMetrics.GEO_PRIVATE));
        geoByResult.put(DnsResolveMetrics.GEO_INVALID, metrics.geoCount(DnsResolveMetrics.GEO_INVALID));
        geoByResult.put(DnsResolveMetrics.GEO_DISABLED, metrics.geoCount(DnsResolveMetrics.GEO_DISABLED));

        return new DnsStats(
                instanceStore.mode(),
                schedulingStrategy.name(),
                regionLookupCache.resolverMode(),
                regionLookupCache.enabled(),
                regionLookupCache.resolver().entryCount(),
                regionLookupCache.size(),
                instanceStore.loadDomains().size(),
                all.size(),
                healthy,
                resolveByTier,
                metrics.fallbackCount(),
                geoByResult,
                metrics.geoCacheHitCount(),
                metrics.geoCacheMissCount());
    }

    private static String normalize(String value) {
        if (value == null) {
            return null;
        }
        String trimmed = value.trim();
        return trimmed.isEmpty() ? null : trimmed;
    }
}
