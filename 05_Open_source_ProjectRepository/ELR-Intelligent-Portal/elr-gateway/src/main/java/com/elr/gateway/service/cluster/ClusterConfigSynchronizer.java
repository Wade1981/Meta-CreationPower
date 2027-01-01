package com.elr.gateway.service.cluster;

import com.elr.gateway.filter.AuthFilter;
import com.elr.gateway.service.DynamicRouteService;
import com.elr.gateway.utils.LocalRoutePersistence;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.ObjectProvider;

import java.util.Optional;

/**
 * 集群配置同步器。
 *
 * <p>把「拉取权威副本 → 落盘 → 重建路由 / 重载白名单」这条链路收敛在一处，
 * 供两个入口复用：</p>
 * <ul>
 *   <li>{@link RedisConfigChangeBroadcaster}：收到其他节点的变更通知（实时，秒级）；</li>
 *   <li>{@link ClusterConfigReconciler}：启动拉取与周期对账（兜底）。</li>
 * </ul>
 *
 * <p><b>为什么必须有兜底：</b>Pub/Sub 不保证投递。节点当时离线（重启、网络抖动、
 * Redis 闪断）就会永久错过那次通知，而本地缓存不会自动失效，会一直按旧配置转发。
 * 用「权威版本号 + 周期比对」把这类落后收敛回来——这也是对账机制存在的唯一理由。</p>
 *
 * <p><b>回环抑制：</b>应用远程配置期间会触发本地保存（典型场景：本地文件为空时
 * 回写默认路由），若不加抑制就会再次广播、形成跨节点回环。这里用线程级标记
 * {@link #isApplyingRemote()} 统一挡掉，广播方据此跳过发布。</p>
 */
@Slf4j
public class ClusterConfigSynchronizer {

    /**
     * 标记「当前线程正在应用来自集群的配置」。广播方据此跳过发布，避免回环。
     */
    private static final ThreadLocal<Boolean> REMOTE_APPLYING = ThreadLocal.withInitial(() -> Boolean.FALSE);

    private final ClusterConfigStore configStore;
    private final LocalRoutePersistence localRoutePersistence;
    private final ObjectProvider<DynamicRouteService> dynamicRouteService;
    private final ObjectProvider<AuthFilter> authFilter;

    /**
     * 本节点已知的权威版本号。用于：
     * 1) 收到通知时判断是否已是最新，避免重复拉取；
     * 2) 周期对账时判断是否落后。
     */
    private volatile String knownVersion;

    public ClusterConfigSynchronizer(ClusterConfigStore configStore,
                                     LocalRoutePersistence localRoutePersistence,
                                     ObjectProvider<DynamicRouteService> dynamicRouteService,
                                     ObjectProvider<AuthFilter> authFilter) {
        this.configStore = configStore;
        this.localRoutePersistence = localRoutePersistence;
        this.dynamicRouteService = dynamicRouteService;
        this.authFilter = authFilter;
    }

    /**
     * 当前线程是否正在应用远程配置。
     */
    public static boolean isApplyingRemote() {
        return Boolean.TRUE.equals(REMOTE_APPLYING.get());
    }

    /**
     * 本节点已发布（或已应用）的权威版本号，便于状态自检与排障。
     */
    public String knownVersion() {
        return knownVersion;
    }

    /**
     * 本节点成功发布新版本后登记，避免自己再拉一次自己的内容。
     */
    public void markPublished(String version) {
        if (version != null) {
            this.knownVersion = version;
        }
    }

    /**
     * 处理来自其他节点的变更通知。
     *
     * @param remoteVersion 通知携带的版本号，可能为 {@code null}（旧版本消息或发布方未取到副本）
     * @param reason        变更原因
     */
    public void onRemoteChange(String remoteVersion, String reason) {
        if (remoteVersion != null && remoteVersion.equals(knownVersion)) {
            log.debug("配置版本已最新，跳过拉取: version={}", remoteVersion);
            return;
        }
        withRemoteMark(() -> {
            Optional<ClusterConfigStore.Snapshot> snapshot = configStore.fetch();
            if (snapshot.isEmpty()) {
                // 权威副本不可用：退化为「失效 + 重建」，即改造前的行为
                log.warn("未取到集群配置权威副本，退化为本地重建: reason={}", reason);
                localRoutePersistence.invalidateCache();
                refreshLocal(reason);
                return;
            }
            applySnapshot(snapshot.get(), reason);
        });
    }

    /**
     * 对账：比对权威版本号，落后则拉取。
     *
     * @param reason 触发原因（{@code startup} / {@code reconcile}）
     * @return {@code true} 表示本次发现了落后并完成了同步
     */
    public boolean reconcile(String reason) {
        Optional<String> remote = configStore.currentVersion();
        if (remote.isEmpty()) {
            log.debug("未取到集群配置版本号，跳过对账: reason={}", reason);
            return false;
        }
        String remoteVersion = remote.get();
        if (remoteVersion.equals(knownVersion)) {
            return false;
        }
        log.info("对账发现配置落后: local={}, remote={}, reason={}", knownVersion, remoteVersion, reason);
        final boolean[] synced = {false};
        withRemoteMark(() -> {
            Optional<ClusterConfigStore.Snapshot> snapshot = configStore.fetch();
            if (snapshot.isEmpty()) {
                log.warn("对账时未取到权威副本，跳过本次同步: reason={}", reason);
                return;
            }
            synced[0] = applySnapshot(snapshot.get(), reason);
        });
        return synced[0];
    }

    /**
     * 应用权威副本：落盘 → 更新版本标记 → 重建路由 / 重载白名单。
     *
     * <p>若落盘失败，则<b>不更新版本标记</b>，让下一次对账继续重试——
     * 否则配置没生效却标记为已同步，就再也不会重试了。</p>
     *
     * @return 是否成功应用
     */
    private boolean applySnapshot(ClusterConfigStore.Snapshot snapshot, String reason) {
        if (!localRoutePersistence.applyRemoteRoutes(snapshot.routes())) {
            // 退回「失效 + 重建」，避免出现「内存缓存与磁盘文件不一致」的中间态
            localRoutePersistence.invalidateCache();
            log.warn("集群配置未能落盘，本次不更新版本标记，待下次对账重试: version={}, reason={}",
                    snapshot.version(), reason);
            refreshLocal(reason);
            return false;
        }
        knownVersion = snapshot.version();
        log.info("已应用集群配置: version={}, routes={}, reason={}",
                snapshot.version(), snapshot.routes().size(), reason);
        refreshLocal(reason);
        return true;
    }

    /**
     * 重建本地路由并重载鉴权白名单。
     *
     * <p>走的是「失效后重建」而非「保存」路径，因此不会再次触发变更事件；
     * 即便内部意外触发了保存，也会被 {@link #isApplyingRemote()} 标记挡下。</p>
     */
    private void refreshLocal(String reason) {
        DynamicRouteService routeService = dynamicRouteService.getIfAvailable();
        if (routeService != null) {
            try {
                routeService.refreshRoutes();
            } catch (Exception e) {
                log.warn("刷新动态路由失败: {}", e.getMessage());
            }
        }

        AuthFilter filter = authFilter.getIfAvailable();
        if (filter != null) {
            try {
                filter.reloadWhitelist();
            } catch (Exception e) {
                log.warn("重载鉴权白名单失败: {}", e.getMessage());
            }
        }
        log.debug("集群配置刷新完成: reason={}", reason);
    }

    private void withRemoteMark(Runnable action) {
        REMOTE_APPLYING.set(Boolean.TRUE);
        try {
            action.run();
        } finally {
            REMOTE_APPLYING.remove();
        }
    }
}
