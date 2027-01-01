package com.elr.nginx.upstream;

import java.util.List;
import java.util.concurrent.atomic.AtomicReference;

/**
 * 平滑加权轮询（Smooth Weighted Round-Robin）—— 等价 Nginx 默认的 upstream 派发算法。
 *
 * <p><b>为什么不用朴素加权轮询：</b>权重 5:1 时，朴素做法会连续 5 次打 A 再打 1 次 B，
 * 造成明显的流量突发（A 瞬间压力、B 长时间空闲）。平滑算法把同样的比例**打散**到每个周期，
 * 长周期内比例精确，任意短窗口内也接近均匀。</p>
 *
 * <p><b>算法：</b></p>
 * <pre>
 * 每个节点维护 currentWeight，totalWeight = Σ weight
 * 每次选择：
 *   1) 对每个候选： currentWeight += weight
 *   2) 选中 currentWeight 最大的节点
 *   3) 被选中节点： currentWeight -= totalWeight
 * </pre>
 *
 * <p><b>并发（高并发改造）：</b>原实现用 {@code synchronized} 串行化整个 pick，
 * 在 Reactor 事件循环线程上形成每请求一次的全局临界区。现改为
 * {@link AtomicReference} 不可变状态 + CAS 循环：一次 pick 对应一次原子状态推进，
 * 算法与权重分布完全等价，但不再阻塞事件循环线程；配置热变更（节点增删或权重调整）
 * 时自动重建状态。</p>
 */
public class SmoothWeightedRoundRobin implements LoadBalancer {

    public static final String NAME = "smooth-wrr";

    private record State(List<UpstreamServer> servers, int[] weights) {
    }

    private final AtomicReference<State> state = new AtomicReference<>();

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

        State current = state.get();
        if (!matches(current, servers)) {
            State fresh = new State(List.copyOf(servers), new int[servers.size()]);
            if (state.compareAndSet(current, fresh)) {
                current = fresh;
            } else {
                current = state.get();
            }
        }

        for (;;) {
            if (!matches(current, servers)) {
                State fresh = new State(List.copyOf(servers), new int[servers.size()]);
                if (state.compareAndSet(current, fresh)) {
                    current = fresh;
                } else {
                    current = state.get();
                    continue;
                }
            }

            int[] updated = current.weights().clone();
            long totalWeight = 0;
            int bestIndex = -1;
            int bestWeight = Integer.MIN_VALUE;

            for (int i = 0; i < servers.size(); i++) {
                int weight = Math.max(1, servers.get(i).getWeight());
                totalWeight += weight;
                updated[i] += weight;
                if (updated[i] > bestWeight) {
                    bestWeight = updated[i];
                    bestIndex = i;
                }
            }
            if (bestIndex < 0) {
                return null;
            }

            updated[bestIndex] -= (int) totalWeight;
            State next = new State(current.servers(), updated);
            if (state.compareAndSet(current, next)) {
                return servers.get(bestIndex);
            }
            current = state.get();
        }
    }

    /** 列表引用、顺序与权重未变时复用当前推进状态；热变更时重建。 */
    private static boolean matches(State state, List<UpstreamServer> servers) {
        if (state == null || state.servers().size() != servers.size()) {
            return false;
        }
        for (int i = 0; i < servers.size(); i++) {
            UpstreamServer a = state.servers().get(i);
            UpstreamServer b = servers.get(i);
            if (a != b || a.getWeight() != b.getWeight()) {
                return false;
            }
        }
        return true;
    }
}
