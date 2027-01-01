package com.elr.nginx.limit;

import com.elr.nginx.config.ElrNginxProperties;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.stream.Collectors;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** 高并发无锁令牌桶：burst 上限严格不被并发突破。 */
class ConcurrentTokenBucketRateLimiterTest {

    @Test
    void concurrentAcquireNeverExceedsBurst() throws Exception {
        ElrNginxProperties props = new ElrNginxProperties();
        props.setLimits(new ElrNginxProperties.Limits());
        props.getLimits().setRate(new ElrNginxProperties.Limits.Rate());
        props.getLimits().getRate().setMaxTrackedIps(1024);
        TokenBucketRateLimiter limiter = new TokenBucketRateLimiter(props);

        int threads = 16;
        int perThread = 500;
        AtomicInteger granted = new AtomicInteger();
        CountDownLatch start = new CountDownLatch(1);
        CountDownLatch done = new CountDownLatch(threads);
        ExecutorService pool = Executors.newFixedThreadPool(threads);
        List<Throwable> errors = new ArrayList<>();
        try {
            for (int t = 0; t < threads; t++) {
                pool.submit(() -> {
                    try {
                        start.await();
                        for (int i = 0; i < perThread; i++) {
                            if (limiter.tryAcquire("same-ip", 1, 20)) {
                                granted.incrementAndGet();
                            }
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
            start.countDown();
            assertTrue(done.await(30, TimeUnit.SECONDS));
        } finally {
            pool.shutdownNow();
        }
        assertTrue(errors.isEmpty(), () -> String.valueOf(errors.stream()
                .map(Throwable::getMessage).collect(Collectors.toList())));
        // 同一毫秒内补充量远小于 1，允许 1 个补充令牌误差
        assertTrue(granted.get() <= 21, "突发额度被突破: " + granted.get());
        assertTrue(granted.get() >= 20, "满桶起步未放行: " + granted.get());
        assertEquals((long) threads * perThread,
                ((Number) limiter.stats().get("allowed")).longValue()
                        + ((Number) limiter.stats().get("rejected")).longValue());
    }

    @Test
    void manyDistinctIpsRespectCapacityBound() throws Exception {
        ElrNginxProperties props = new ElrNginxProperties();
        props.setLimits(new ElrNginxProperties.Limits());
        props.getLimits().setRate(new ElrNginxProperties.Limits.Rate());
        props.getLimits().getRate().setMaxTrackedIps(1024);
        TokenBucketRateLimiter limiter = new TokenBucketRateLimiter(props);

        int threads = 8;
        int perThread = 1000;
        CountDownLatch done = new CountDownLatch(threads);
        ExecutorService pool = Executors.newFixedThreadPool(threads);
        try {
            for (int t = 0; t < threads; t++) {
                final int offset = t;
                pool.submit(() -> {
                    try {
                        for (int i = 0; i < perThread; i++) {
                            limiter.tryAcquire("ip-" + offset + "-" + i, 10, 5);
                        }
                    } finally {
                        done.countDown();
                    }
                });
            }
            assertTrue(done.await(30, TimeUnit.SECONDS));
        } finally {
            pool.shutdownNow();
        }
        assertTrue(((Number) limiter.stats().get("trackedKeys")).intValue() <= 1024 + threads,
                "限流表超出内存上界");
    }
}
