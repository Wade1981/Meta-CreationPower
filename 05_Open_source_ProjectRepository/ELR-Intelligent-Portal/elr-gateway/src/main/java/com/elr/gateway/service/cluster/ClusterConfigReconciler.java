package com.elr.gateway.service.cluster;

import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.scheduling.annotation.Scheduled;

/**
 * 集群配置对账任务：启动拉取 + 周期比对。
 *
 * <p>解决的正是 Pub/Sub 的固有短板——<b>不保证投递</b>：</p>
 * <ul>
 *   <li><b>启动拉取</b>：新上线节点的本地文件可能是旧的甚至是空的。若只等增量通知，
 *       在「下一次有人改配置」之前它会一直按旧配置转发，且永远不会自愈；</li>
 *   <li><b>周期对账</b>：节点重启、网络抖动、Redis 闪断期间错过的通知，
 *       由版本号比对兜回来，把不一致的窗口从「无限长」压缩到一个对账周期。</li>
 * </ul>
 *
 * <p>任务本身极轻：正常情况下每次只做一次 {@code HGET}（读版本号字段）,
 * 版本一致就直接返回，不会产生配置内容的传输。</p>
 *
 * <p>仅在 {@code gateway.cluster.sync-mode=redis} 时装配。</p>
 */
@Slf4j
public class ClusterConfigReconciler implements ApplicationRunner {

    private final ClusterConfigSynchronizer synchronizer;

    public ClusterConfigReconciler(ClusterConfigSynchronizer synchronizer) {
        this.synchronizer = synchronizer;
    }

    /**
     * 启动完成后拉取一次权威副本。
     *
     * <p>用 {@link ApplicationRunner} 而非 {@code @PostConstruct}：路由初始化
     * （{@code DynamicRouteService.initRoutes}）也是初始化回调，与其争抢执行顺序
     * 容易出问题；放在容器启动完成之后执行，语义上也更清晰——先按本地配置起来，
     * 再向集群对齐到最新。</p>
     */
    @Override
    public void run(ApplicationArguments args) {
        try {
            log.info("集群配置：启动拉取检查");
            if (synchronizer.reconcile("startup")) {
                log.info("集群配置：启动时已同步至最新权威副本, version={}", synchronizer.knownVersion());
            } else {
                log.info("集群配置：本地已是最新（或权威副本暂不可用），继续使用本地配置");
            }
        } catch (Exception e) {
            // 绝不因配置同步失败而阻断启动：拉取不到就用本地配置
            log.warn("启动拉取集群配置失败，继续使用本地配置: {}", e.getMessage());
        }
    }

    /**
     * 周期对账。
     *
     * <p>间隔可配置（{@code gateway.cluster.reconcile-interval-ms}，默认 30 秒）。
     * 首次执行延后一个周期，避免与启动拉取重叠。</p>
     */
    @Scheduled(fixedDelayString = "${gateway.cluster.reconcile-interval-ms:30000}",
            initialDelayString = "${gateway.cluster.reconcile-interval-ms:30000}")
    public void reconcilePeriodically() {
        try {
            synchronizer.reconcile("reconcile");
        } catch (Exception e) {
            log.warn("集群配置对账异常: {}", e.getMessage());
        }
    }
}
