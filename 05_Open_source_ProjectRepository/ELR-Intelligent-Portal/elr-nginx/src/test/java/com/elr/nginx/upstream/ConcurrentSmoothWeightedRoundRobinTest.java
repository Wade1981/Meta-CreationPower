package com.elr.nginx.upstream;

import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.stream.Collectors;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** 高并发无锁负载均衡：多线程下权重分布与稳定性。 */
class ConcurrentSmoothWeightedRoundRobinTest {

    @Test
    void concurrentPicksKeepWeightDistribution() throws Exception {
        SmoothWeightedRoundRobin lb = new SmoothWeightedRoundRobin();
        UpstreamServer a = new UpstreamServer("up", "a", 80, 5);
        UpstreamServer b = new UpstreamServer("up", "b", 80, 3);
        UpstreamServer c = new UpstreamServer("up", "c", 80, 2);
        List<UpstreamServer> servers = List.of(a, b, c);

        int threads = 8;
        int perThread = 5000;
        Map<String, Integer> counts = new ConcurrentHashMap<>();
        CountDownLatch start = new CountDownLatch(1);
        CountDownLatch done = new CountDownLatch(threads);
        ExecutorService pool = Executors.newFixedThreadPool(threads);
        try {
            for (int t = 0; t < threads; t++) {
                pool.submit(() -> {
                    try {
                        start.await();
                        for (int i = 0; i < perThread; i++) {
                            UpstreamServer picked = lb.pick(servers);
                            counts.merge(picked.id(), 1, Integer::sum);
                        }
                    } catch (InterruptedException e) {
                        Thread.currentThread().interrupt();
                    } finally {
                        done.countDown();
                    }
                });
            }
            start.countDown();
            assertTrue(done.await(30, TimeUnit.SECONDS));
        } finally {
            pool.shutdownNow();
        }

        long total = (long) threads * perThread;
        assertEquals(total, counts.values().stream().mapToLong(Integer::longValue).sum());
        assertEquals(0.5, counts.get("a:80") / (double) total, 0.02);
        assertEquals(0.3, counts.get("b:80") / (double) total, 0.02);
        assertEquals(0.2, counts.get("c:80") / (double) total, 0.02);
    }

    @Test
    void reconfigureDuringConcurrentPicksIsSafe() throws Exception {
        SmoothWeightedRoundRobin lb = new SmoothWeightedRoundRobin();
        List<UpstreamServer> initial = List.of(
                new UpstreamServer("up", "a", 80, 5),
                new UpstreamServer("up", "b", 80, 3));
        List<UpstreamServer> changed = List.of(
                new UpstreamServer("up", "a", 80, 5),
                new UpstreamServer("up", "b", 80, 3),
                new UpstreamServer("up", "c", 80, 2));

        ExecutorService pool = Executors.newFixedThreadPool(6);
        CountDownLatch done = new CountDownLatch(6);
        List<Throwable> errors = new ArrayList<>();
        try {
            for (int t = 0; t < 5; t++) {
                final int idx = t;
                pool.submit(() -> {
                    try {
                        for (int i = 0; i < 4000; i++) {
                            lb.pick(idx % 2 == 0 ? initial : changed);
                        }
                    } catch (Throwable e) {
                        synchronized (errors) {
                            errors.add(e);
                        }
                    } finally {
                        done.countDown();
                    }
                });
            }
            pool.submit(() -> {
                try {
                    for (int i = 0; i < 500; i++) {
                        lb.pick(i % 2 == 0 ? initial : changed);
                    }
                } catch (Throwable e) {
                    synchronized (errors) {
                        errors.add(e);
                    }
                } finally {
                    done.countDown();
                }
            });
            assertTrue(done.await(30, TimeUnit.SECONDS));
        } finally {
            pool.shutdownNow();
        }
        assertTrue(errors.isEmpty(), () -> "并发配置变更出现错误: " + errors.stream()
                .map(Throwable::getMessage).collect(Collectors.toList()));
    }
}
