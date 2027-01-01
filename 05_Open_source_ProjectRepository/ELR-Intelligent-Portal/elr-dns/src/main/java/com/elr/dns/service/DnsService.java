package com.elr.dns.service;

import java.util.List;

/**
 * DNS 解析与配置服务。
 *
 * <p><b>注册接口的语义</b>：{@link #addServiceInstance} 是<b>幂等 upsert</b>，
 * 而不是「新增一条记录」。幂等键为「域名 + IP + 端口」。这一点是硬要求：
 * 各 {@code elr-nginx} 节点每 30 秒心跳一次都会调用它，若实现为无条件 insert，
 * 实例表会随时间线性膨胀，同一个节点被登记成几十上百条，权重语义被彻底破坏。</p>
 */
public interface DnsService {

    /**
     * 解析域名（仅返回 IP，兼容既有调用方）。
     *
     * @param domainName 域名
     * @param clientIp   客户端 IP（{@code X-Forwarded-For} 原始值，可含多跳与端口）
     * @return 解析出的 IP；无可用实例时返回兜底地址
     */
    String resolveDomain(String domainName, String clientIp);

    /**
     * 解析域名并返回完整结果（含客户端归属地与命中层号）。
     *
     * @param domainName 域名
     * @param clientIp   客户端 IP（{@code X-Forwarded-For} 原始值）
     * @return 解析结果
     */
    ResolveResult resolve(String domainName, String clientIp);

    /**
     * 获取所有已配置域名（不可变快照）。
     */
    List<String> getAllDomains();

    /**
     * 获取当前所有服务实例的只读快照，供健康检查与展示使用。
     */
    List<ServiceInstanceInfo> listInstances();

    /**
     * 新增或更新域名配置。
     *
     * @param domainName 域名
     * @param ttl        缓存时间（秒），非正数时回落为默认值
     */
    void addDomain(String domainName, int ttl);

    /**
     * 幂等注册服务实例（存在则刷新，不存在则新建）。
     *
     * <p><b>字段覆盖规则：</b></p>
     * <ul>
     *   <li>{@code healthy} <b>不被心跳覆盖</b>：健康状态只由健康检查线程写入。
     *       否则实例刚被探活判死，一个心跳就把它「复活」，健康检查形同虚设；</li>
     *   <li>{@code weight} 以节点自述为准（便于改配置后无需重启即生效）；</li>
     *   <li>{@code region} <b>仅在节点显式声明时覆盖</b>（空值不覆盖），
     *       否则节点持续上报空 region 会把运维手工设置的地域冲掉。</li>
     * </ul>
     *
     * @param domainName 域名
     * @param ipAddress  IP 地址
     * @param port       端口
     * @param weight     权重，非正数时回落为默认权重
     * @param region     地域，可为空（表示节点未声明）
     */
    void addServiceInstance(String domainName, String ipAddress, int port, int weight, String region);

    /**
     * 更新实例健康状态。
     *
     * @return 实例存在并更新返回 true
     */
    boolean updateHealthStatus(long instanceId, boolean healthStatus);

    /**
     * 更新实例的权重 / 地域（运维手工干预）。
     *
     * <p>注意：{@code weight} 会在下一次心跳到达时被节点自述值覆盖（见 {@link #addServiceInstance}）。</p>
     *
     * @param instanceId 实例 ID
     * @param weight     新权重；{@code null} 表示不修改
     * @param region     新地域；{@code null} 表示不修改
     * @return 实例存在并更新返回 true
     */
    boolean updateInstanceMeta(long instanceId, Integer weight, String region);

    /**
     * 物理删除实例。
     *
     * @return 实例原先存在返回 true
     */
    boolean deleteInstance(long instanceId);

    /**
     * 删除域名及其下全部实例。
     *
     * @return 被级联删除的实例数量
     */
    int deleteDomain(String domainName);

    /**
     * 清理「心跳已过期」的实例（节点下线 / 缩容后留下的幽灵记录）。
     *
     * @param ttlSeconds 心跳有效期（秒）；非正数表示不清理
     * @return 被清理的实例数量
     */
    int evictStaleInstances(long ttlSeconds);

    /**
     * 重新载入地域数据并清空地域解析缓存。
     *
     * @return 数据源确实重新载入返回 true
     */
    boolean reloadGeoData();

    /**
     * 运行时快照，供 {@code GET /api/dns/stats} 使用。
     */
    DnsStats stats();
}
