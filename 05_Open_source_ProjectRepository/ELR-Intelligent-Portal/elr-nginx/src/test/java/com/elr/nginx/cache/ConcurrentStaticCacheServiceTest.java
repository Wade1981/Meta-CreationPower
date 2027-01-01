package com.elr.nginx.cache;

import com.elr.nginx.config.ElrNginxProperties;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.stream.Collectors;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** 高并发读路径无锁缓存：读多写少场景下计数与容量约束一致。 */
class ConcurrentStaticCacheServiceTest {

    @Test
    void concurrentReadsAndWritesAreConsistent() throws Exception {
        ElrNginxProperties props = new ElrNginxProperties();
        props.setCache(new ElrNginxProperties.Cache());
        props.getCache().setEnabled(true);
        props.getCache().setMaxEntries(8);
        props.getCache().setMaxEntryBytes(1024);
        props.getCache().setMaxTotalBytes(4096);
        props.getCache().setTtlSeconds(60);
        props.getCache().setExtensions(List.of(".js"));
        StaticCacheService cache = new StaticCacheService(props);

        for (int i = 0; i < 8; i++) {
            cache.put("/a" + i + ".js", "application/javascript", ("body-" + i).getBytes());
        }

        int threads = 8;
        int perThread = 4000;
        CountDownLatch start = new CountDownLatch(1);
        CountDownLatch done = new CountDownLatch(threads);
        ExecutorService pool = Executors.newFixedThreadPool(threads);
        List<Throwable> errors = new ArrayList<>();
        try {
            for (int t = 0; t < threads; t++) {
                final int idx = t;
                pool.submit(() -> {
                    try {
                        start.await();
                        for (int i = 0; i < perThread; i++) {
                            if (idx == 0 && i % 50 == 0) {
                                cache.put("/a" + (i % 8) + ".js", "application/javascript",
                                        ("body-" + i).getBytes());
                            } else {
                                StaticCacheService.Entry entry = cache.get("/a" + (i % 8) + ".js");
                                assertTrue(entry == null || entry.body().length > 0);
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
        assertTrue(((Number) cache.stats().get("entries")).intValue() <= 8);
        assertTrue(((Number) cache.stats().get("bytes")).longValue() <= 4096);
        int puts = perThread / 50;
        assertEquals((long) threads * perThread - puts,
                ((Number) cache.stats().get("hits")).longValue()
                        + ((Number) cache.stats().get("misses")).longValue());
    }
}
