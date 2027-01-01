package com.elr.dns.service.scheduling;

import com.elr.dns.service.store.ServiceInstanceRecord;

import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * 平滑加权轮询（Smooth Weighted Round-Robin，与 Nginx upstream 采用的算法一致）。
 *
 * <p>朴素的“按权重划分连续区间”虽然也是加权轮询，但会产生突发：
 * 权重 70/20/10 时前 70 个请求会连续打到同一实例。平滑加权轮询通过给每个实例维护
 * 动态权重 {@code currentWeight}，使总量分配在时间轴上交错开，例如 10 次请求约 7/2/1。</p>
 *
 * <p><b>两点关键设计：</b></p>
 * <ol>
 *   <li><b>动态权重属于节点本地状态</b>，不写入共享存储。否则多节点会互相干扰轮询节奏。</li>
 *   <li><b>不缓存选中结果</b>。任何"域名 / 客户端 IP → 最终实例"的缓存都会同时破坏两件事：
 *       轮询的平滑性（一段 TTL 内所有请求命中同一实例）与故障摘除的时效性
 *       （实例挂掉后仍可能持续下发死地址）。</li>
 * </ol>
 *
 * <p>本类被刻意从 {@code DnsServiceImpl} 中抽出，使「分层就近」与「权重分配」两件事解耦：
 * 前者决定<b>候选集</b>，后者决定<b>候选集内如何分配</b>。</p>
 */
public class SmoothWeightedRoundRobin {

    private static final int DEFAULT_WEIGHT = 1;

    /** 实例 ID -> 动态权重。 */
    private final Map<Long, Integer> currentWeights = new ConcurrentHashMap<>();

    /** 需要读-改-写动态权重，必须串行化。 */
    private final Object lock = new Object();

    /**
     * 选出一个实例。
     *
     * @param candidates 非空候选集
     */
    public ServiceInstanceRecord select(List<ServiceInstanceRecord> candidates) {
        if (candidates == null || candidates.isEmpty()) {
            throw new IllegalArgumentException("候选实例集不能为空");
        }
        synchronized (lock) {
            ServiceInstanceRecord best = null;
            int bestWeight = Integer.MIN_VALUE;
            int totalWeight = 0;

            for (ServiceInstanceRecord candidate : candidates) {
                int weight = Math.max(candidate.weight(), DEFAULT_WEIGHT);
                int current = currentWeights.merge(candidate.id(), weight, Integer::sum);
                totalWeight += weight;
                if (best == null || current > bestWeight) {
                    best = candidate;
                    bestWeight = current;
                }
            }

            currentWeights.merge(best.id(), -totalWeight, Integer::sum);
            return best;
        }
    }

    /** 清空某实例的动态权重（实例被摘除 / 删除时调用）。 */
    public void forget(long instanceId) {
        currentWeights.remove(instanceId);
    }

    /** 动态权重快照，仅用于排障观测。 */
    public Map<Long, Integer> snapshot() {
        return Map.copyOf(currentWeights);
    }

    /** 参与过轮询的实例数量，用于判断是否需要清理陈旧权重。 */
    public int trackedInstanceCount() {
        return currentWeights.size();
    }
}
