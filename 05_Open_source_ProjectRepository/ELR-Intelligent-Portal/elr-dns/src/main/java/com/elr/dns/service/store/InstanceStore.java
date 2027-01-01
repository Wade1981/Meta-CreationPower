package com.elr.dns.service.store;

import java.util.List;
import java.util.Map;
import java.util.Optional;

/**
 * 域名 / 服务实例状态存储抽象。
 *
 * <p>HttpDNS 网关以集群方式部署在 Nginx 之后，配置 API 可能落在任意节点上，
 * 而解析请求同样会被轮询到任意节点。如果域名与实例状态只存在于进程内存中，
 * 就会出现「在节点 A 注册的实例，节点 B 解析不到」的严重不一致。</p>
 *
 * <p>因此把这块状态抽象为可插拔存储：</p>
 * <ul>
 *   <li>{@link InMemoryInstanceStore}：单机默认实现，零外部依赖；</li>
 *   <li>{@link RedisInstanceStore}：集群实现，多节点共享域名 / 实例 / 健康状态，
 *       实例 ID 由 Redis 统一分发，避免跨节点 ID 冲突；</li>
 *   <li>{@link HttpInstanceStore}：集群实现，通过自研协调服务，无需 Redis。</li>
 * </ul>
 *
 * <p><b>幂等键约定：</b>实例的业务唯一性由 {@link ServiceInstanceRecord#instanceKey()}
 * （域名 + IP + 端口）决定，而非由 {@code id} 决定。因此存储实现必须：</p>
 * <ol>
 *   <li>支持按业务键查找（{@link #findInstance}）——注册时用于 upsert；</li>
 *   <li>删除记录时同步清理业务键索引，避免索引指向已不存在的记录；</li>
 *   <li>对升级前写入、尚未建立索引的旧数据，在 {@link #findInstance} 未命中时
 *       回退为线性扫描并顺手修复索引（自愈），否则会凭空多出一条重复实例。</li>
 * </ol>
 */
public interface InstanceStore {

    /**
     * 申请下一个全局唯一的实例 ID（集群模式下需跨节点唯一）。
     */
    long nextInstanceId();

    /**
     * 域名 -> TTL 快照。
     */
    Map<String, Integer> loadDomains();

    /**
     * 保存（或更新）域名及其 TTL。
     */
    void saveDomain(String domainName, int ttl);

    /**
     * 删除域名配置。
     *
     * @return 该域名原先是否存在
     */
    boolean deleteDomain(String domainName);

    /**
     * 全部实例快照。
     */
    List<ServiceInstanceRecord> listAll();

    /**
     * 指定域名下的实例快照。
     */
    List<ServiceInstanceRecord> listByDomain(String domainName);

    /**
     * 保存（或更新）实例。
     *
     * <p>当同一业务键已绑定到另一个 {@code id} 时，必须同时清除旧记录，保证「一键一记录」。</p>
     */
    void saveInstance(ServiceInstanceRecord record);

    /**
     * 按稳定 ID 查找实例。
     */
    Optional<ServiceInstanceRecord> findInstanceById(long instanceId);

    /**
     * 按业务幂等键（域名 + IP + 端口）查找实例。
     */
    Optional<ServiceInstanceRecord> findInstance(String domainName, String ipAddress, int port);

    /**
     * 更新实例健康状态。
     *
     * @return 找到并更新返回 true，实例不存在返回 false
     */
    boolean updateHealth(long instanceId, boolean healthy);

    /**
     * 物理删除单个实例（同时清理业务键索引）。
     *
     * @return 实例原先是否存在
     */
    boolean deleteInstance(long instanceId);

    /**
     * 物理删除某域名下的全部实例（同时清理业务键索引）。
     *
     * @return 实际删除的记录数
     */
    int deleteInstancesByDomain(String domainName);

    /**
     * 物理删除「心跳已过期」的实例，用于清理下线节点留下的幽灵记录。
     *
     * <p><b>{@code lastSeenEpochMs == 0}（历史数据）视为永不过期</b>——
     * 否则升级后的第一轮清理就会把升级前注册的实例全部删掉。</p>
     *
     * @param lastSeenBeforeEpochMs 早于该时间戳（毫秒）且拥有心跳时间戳的实例将被删除
     * @return 被删除实例的 ID 列表（调用方据此清理调度策略中的本地状态）
     */
    List<Long> evictStale(long lastSeenBeforeEpochMs);

    /**
     * 存储模式标识：{@code memory} / {@code redis} / {@code http}。
     */
    String mode();
}
