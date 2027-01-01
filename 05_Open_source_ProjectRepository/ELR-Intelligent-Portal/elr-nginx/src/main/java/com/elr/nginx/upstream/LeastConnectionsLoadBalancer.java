package com.elr.nginx.upstream;

import java.util.List;
import java.util.concurrent.ThreadLocalRandom;

/**
 * 最少连接（Least Connections）。
 *
 * <p>取 {@code 活动连接数 / 权重} 最小者。除以权重是为了让"性能强的节点"能承担更多连接，
 * 否则高权重节点只有在连接数追平低权重节点后才会被选中，权重形同虚设。</p>
 *
 * <p>适用：请求耗时差异大的场景（长轮询、下载、复杂查询）。</p>
 */
public class LeastConnectionsLoadBalancer implements LoadBalancer {

    public static final String NAME = "least-conn";

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public UpstreamServer pick(List<UpstreamServer> servers) {
        if (servers == null || servers.isEmpty()) {
            return null;
        }
        if (servers.size() == 1) {
            return servers.get(0);
        }

        UpstreamServer best = null;
        // 用 double 比较连接数与权重的比值，避免整数除法丢精度
        double bestScore = Double.MAX_VALUE;
        int ties = 0;

        for (UpstreamServer server : servers) {
            int weight = Math.max(1, server.getWeight());
            double score = (double) server.getActiveConnections() / weight;
            if (score < bestScore - 1e-9) {
                bestScore = score;
                best = server;
                ties = 1;
            } else if (Math.abs(score - bestScore) <= 1e-9) {
                // 完全打平时以蓄水池抽样的方式随机打破，避免永远偏向列表里靠前的节点
                ties++;
                if (ThreadLocalRandom.current().nextInt(ties) == 0) {
                    best = server;
                }
            }
        }
        return best;
    }
}
