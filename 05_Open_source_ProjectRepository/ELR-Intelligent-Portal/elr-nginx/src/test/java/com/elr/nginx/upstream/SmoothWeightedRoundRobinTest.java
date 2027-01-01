package com.elr.nginx.upstream;

import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;
import java.util.stream.IntStream;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

class SmoothWeightedRoundRobinTest {

    private final SmoothWeightedRoundRobin lb = new SmoothWeightedRoundRobin();

    @Test
    void emptyReturnsNull() {
        assertNull(lb.pick(List.of()));
    }

    @Test
    void singleAlwaysSelected() {
        UpstreamServer server = server("a", 10);
        assertEquals(server, lb.pick(List.of(server)));
    }

    @Test
    void distributionMatchesWeights() {
        UpstreamServer a = server("a", 5);
        UpstreamServer b = server("b", 3);
        UpstreamServer c = server("c", 2);

        Map<String, Long> counts = IntStream.range(0, 10_000)
                .mapToObj(i -> lb.pick(List.of(a, b, c)).id())
                .collect(Collectors.groupingBy(s -> s, Collectors.counting()));

        // 平滑加权轮询在长周期内严格按权重比例（server id = host:port）
        assertEquals(5000, counts.get("a:80"), 10);
        assertEquals(3000, counts.get("b:80"), 10);
        assertEquals(2000, counts.get("c:80"), 10);
    }

    @Test
    void lowWeightStillGetsSelected() {
        UpstreamServer a = server("a", 10);
        UpstreamServer b = server("b", 1);

        // 22 次内 10:1 权重应约命中 b 两次，证明低权重节点不会被饿死
        long bCount = IntStream.range(0, 22)
                .mapToObj(i -> lb.pick(List.of(a, b)).id())
                .filter("b:80"::equals)
                .count();
        assertEquals(2, bCount);
    }

    private static UpstreamServer server(String host, int weight) {
        return new UpstreamServer("up", host, 80, weight);
    }
}
