package com.elr.nginx.limit;

import org.springframework.stereotype.Component;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;

/**
 * 单 IP 并发连接限制。
 *
 * <p><b>为什么限流之外还要限连接数：</b>令牌桶限的是"请求速率"，
 * 挡不住"少量慢请求长期占住连接"的资源耗尽型攻击（如慢速下载、长轮询刷量）。
 * 限制并发数才能保证单个来源无法把边缘的连接与内存吃光。</p>
 *
 * <p><b>无泄漏：</b>计数归零时立刻从表中移除条目，因此表的大小 = 当前活跃来源数，
 * 不会随时间无限增长。</p>
 */
@Component
public class PerIpConnectionLimiter {

    private final ConcurrentHashMap<String, AtomicInteger> counters = new ConcurrentHashMap<>();

    private final AtomicLong rejected = new AtomicLong();
    private final AtomicLong peakConcurrent = new AtomicLong();

    /**
     * 占用一个并发额度。
     *
     * @param ip  CPU 视角的客户端标识（真实 IP）
     * @param max 单 IP 上限；&lt;=0 表示不限
     * @return true 允许
     */
    public boolean tryAcquire(String ip, int max) {
        if (max <= 0 || ip == null) {
            return true;
        }
        AtomicInteger counter = counters.computeIfAbsent(ip, k -> new AtomicInteger());
        int current = counter.incrementAndGet();
        if (current > max) {
            counter.decrementAndGet();
            // 可能在本次递增期间已归零并被其他线程移除，这里再检查一次，避免残留空计数
            removeIfEmpty(ip, counter);
            rejected.incrementAndGet();
            return false;
        }
        updatePeak(current);
        return true;
    }

    public void release(String ip) {
        if (ip == null) {
            return;
        }
        AtomicInteger counter = counters.get(ip);
        if (counter == null) {
            return;
        }
        counter.decrementAndGet();
        removeIfEmpty(ip, counter);
    }

    private void removeIfEmpty(String ip, AtomicInteger counter) {
        if (counter.get() <= 0) {
            // 只有仍是同一个计数器对象时才移除，避免误删并发的其他计数
            counters.remove(ip, counter);
        }
    }

    private void updatePeak(int current) {
        long peak = peakConcurrent.get();
        while (current > peak && !peakConcurrent.compareAndSet(peak, current)) {
            peak = peakConcurrent.get();
        }
    }

    public Map<String, Object> stats() {
        return Map.of(
                "activeIps", counters.size(),
                "peakConcurrentPerIp", peakConcurrent.get(),
                "rejected", rejected.get());
    }
}
