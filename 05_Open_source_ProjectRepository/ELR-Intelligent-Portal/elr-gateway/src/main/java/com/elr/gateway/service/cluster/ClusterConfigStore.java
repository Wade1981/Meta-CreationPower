package com.elr.gateway.service.cluster;

import com.elr.gateway.entity.GatewayRouteEntity;

import java.util.List;
import java.util.Optional;

/**
 * 集群配置权威副本存储（可插拔）。
 *
 * <p><b>为什么需要它：</b>
 * 路由配置的权威来源原本是各节点本地的 {@code config/gateway-routes.json}，
 * 而集群广播只传送「配置已变更」这一通知、<b>不传送配置内容本身</b>。
 * 于是节点 B 收到通知后执行「失效缓存 + 重建路由」，重建时读到的仍是
 * <b>节点 B 自己的旧文件</b>——除非所有节点共享同一份文件系统，
 * 否则「一处修改、全集群生效」实际并不成立。</p>
 *
 * <p>本接口把「配置内容」下沉为集群共享的权威副本，广播只负责通知版本变化：</p>
 * <ul>
 *   <li><b>变更方</b>：先把最新配置快照发布为权威副本，再广播版本号；</li>
 *   <li><b>接收方</b>：收到通知后按版本号拉取内容并落盘；</li>
 *   <li><b>新节点</b>：启动时直接拉取即可拿到最新配置，不必等下一次变更；</li>
 *   <li><b>周期对账</b>：只比对版本号即可发现「通知丢失」导致的落后。</li>
 * </ul>
 *
 * <p>实现：</p>
 * <ul>
 *   <li>{@link RedisClusterConfigStore}：Redis Hash 承载，集群模式（{@code sync-mode=redis}）使用；</li>
 *   <li>单机模式（{@code sync-mode=memory}）不创建实现，广播与对账均不启用。</li>
 * </ul>
 */
public interface ClusterConfigStore {

    /**
     * 把配置快照发布为集群权威副本。
     *
     * <p>实现必须自行吞掉异常：副本发布失败不能影响本地保存结果。</p>
     *
     * @return 本次发布的版本号；发布失败返回 {@code null}
     */
    String publish(List<GatewayRouteEntity> routes);

    /**
     * 拉取权威副本（版本号 + 配置内容）。
     *
     * @return 副本不存在或存储不可用时返回 {@link Optional#empty()}
     */
    Optional<Snapshot> fetch();

    /**
     * 仅读取当前权威版本号（周期对账使用，避免每次都拉取全量内容）。
     *
     * @return 副本不存在或存储不可用时返回 {@link Optional#empty()}
     */
    Optional<String> currentVersion();

    /**
     * 存储模式标识，用于启动日志与状态自检。
     */
    String mode();

    /**
     * 权威副本快照。
     *
     * @param version   版本号
     * @param timestamp 发布时间（毫秒）
     * @param routes    配置内容
     */
    record Snapshot(String version, long timestamp, List<GatewayRouteEntity> routes) {
    }
}
