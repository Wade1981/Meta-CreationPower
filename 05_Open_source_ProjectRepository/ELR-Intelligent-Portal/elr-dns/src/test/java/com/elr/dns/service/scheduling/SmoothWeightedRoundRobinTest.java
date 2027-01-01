package com.elr.dns.service.scheduling;

import com.elr.dns.service.store.ServiceInstanceRecord;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

@DisplayName("平滑加权轮询")
class SmoothWeightedRoundRobinTest {

    private static ServiceInstanceRecord instance(long id, String ip, int weight) {
        return new ServiceInstanceRecord(id, "api.elr.com", ip, 443, weight, "default", true,
                System.currentTimeMillis());
    }

    @Test
    @DisplayName("权重 70/20/10 时连续 10 次应按 7/2/1 分配")
    void shouldDistributeByWeight() {
        ServiceInstanceRecord a = instance(1, "10.0.0.1", 70);
        ServiceInstanceRecord b = instance(2, "10.0.0.2", 20);
        ServiceInstanceRecord c = instance(3, "10.0.0.3", 10);
        List<ServiceInstanceRecord> candidates = List.of(a, b, c);

        SmoothWeightedRoundRobin roundRobin = new SmoothWeightedRoundRobin();
        Map<Long, Integer> counts = new HashMap<>();
        for (int i = 0; i < 10; i++) {
            counts.merge(roundRobin.select(candidates).id(), 1, Integer::sum);
        }

        assertThat(counts).containsEntry(1L, 7).containsEntry(2L, 2).containsEntry(3L, 1);
    }

    @Test
    @DisplayName("权重 1/1/1 时连续 9 次应严格均分，且不得出现突发")
    void shouldBeSmooth() {
        ServiceInstanceRecord a = instance(1, "10.0.0.1", 1);
        ServiceInstanceRecord b = instance(2, "10.0.0.2", 1);
        ServiceInstanceRecord c = instance(3, "10.0.0.3", 1);
        List<ServiceInstanceRecord> candidates = List.of(a, b, c);

        SmoothWeightedRoundRobin roundRobin = new SmoothWeightedRoundRobin();
        List<Long> sequence = new ArrayList<>();
        Map<Long, Integer> counts = new HashMap<>();
        for (int i = 0; i < 9; i++) {
            long id = roundRobin.select(candidates).id();
            sequence.add(id);
            counts.merge(id, 1, Integer::sum);
        }

        assertThat(counts).containsEntry(1L, 3).containsEntry(2L, 3).containsEntry(3L, 3);
        // 平滑性：相邻两次不得落到同一实例（朴素区间轮询会连续打同一台，这正是要避免的暴发）
        for (int i = 1; i < sequence.size(); i++) {
            assertThat(sequence.get(i)).isNotEqualTo(sequence.get(i - 1));
        }
    }

    @Test
    @DisplayName("非正权重应回落为默认权重，不得导致除零或空转")
    void shouldFallbackToDefaultWeight() {
        ServiceInstanceRecord zero = instance(1, "10.0.0.1", 0);
        ServiceInstanceRecord negative = instance(2, "10.0.0.2", -5);
        List<ServiceInstanceRecord> candidates = List.of(zero, negative);

        SmoothWeightedRoundRobin roundRobin = new SmoothWeightedRoundRobin();
        Map<Long, Integer> counts = new HashMap<>();
        for (int i = 0; i < 4; i++) {
            counts.merge(roundRobin.select(candidates).id(), 1, Integer::sum);
        }

        assertThat(counts).containsEntry(1L, 2).containsEntry(2L, 2);
    }

    @Test
    @DisplayName("forget 应清空动态权重，使实例恢复后不被长期冷落")
    void shouldForgetInstanceState() {
        ServiceInstanceRecord a = instance(1, "10.0.0.1", 1);
        ServiceInstanceRecord b = instance(2, "10.0.0.2", 1);

        SmoothWeightedRoundRobin roundRobin = new SmoothWeightedRoundRobin();
        roundRobin.select(List.of(a, b));
        assertThat(roundRobin.trackedInstanceCount()).isEqualTo(2);

        roundRobin.forget(1L);
        assertThat(roundRobin.trackedInstanceCount()).isEqualTo(1);
        assertThat(roundRobin.snapshot()).doesNotContainKey(1L);
    }

    @Test
    @DisplayName("空候选集必须显式失败，而不是返回 null 让调用方踩空指针")
    void shouldRejectEmptyCandidates() {
        SmoothWeightedRoundRobin roundRobin = new SmoothWeightedRoundRobin();
        assertThatThrownBy(() -> roundRobin.select(List.of()))
                .isInstanceOf(IllegalArgumentException.class);
    }
}
