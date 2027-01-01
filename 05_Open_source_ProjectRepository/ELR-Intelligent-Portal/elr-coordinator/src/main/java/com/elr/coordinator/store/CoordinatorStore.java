package com.elr.coordinator.store;

import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicLong;
import java.util.stream.Collectors;

/**
 * 协调服务内存存储引擎。
 *
 * <p>提供 L1 档最小能力集：</p>
 * <ul>
 *   <li>键值（可选 TTL）</li>
 *   <li>哈希表</li>
 *   <li>原子计数器 / 哈希字段递增</li>
 * </ul>
 *
 * <p>所有操作线程安全。过期键采用懒清理 + 定时清扫。</p>
 */
public class CoordinatorStore {

    private final ConcurrentHashMap<String, KvEntry> kv = new ConcurrentHashMap<>();
    private final ConcurrentHashMap<String, ConcurrentHashMap<String, String>> hashes = new ConcurrentHashMap<>();
    private final ConcurrentHashMap<String, AtomicLong> counters = new ConcurrentHashMap<>();

    public record Snapshot(Map<String, KvEntry> kv,
                           Map<String, Map<String, String>> hashes,
                           Map<String, Long> counters) {
    }

    public static class KvEntry {
        public String value;
        public long expireAtEpochMilli;

        public KvEntry() {
        }

        public KvEntry(String value, long expireAtEpochMilli) {
            this.value = value;
            this.expireAtEpochMilli = expireAtEpochMilli;
        }
    }

    // ===================== KV =====================

    public void set(String key, String value, long ttlSeconds) {
        if (value == null) {
            throw new IllegalArgumentException("value 不能为空");
        }
        long expireAt = ttlSeconds > 0
                ? System.currentTimeMillis() + ttlSeconds * 1000L
                : 0L;
        kv.put(key, new KvEntry(value, expireAt));
    }

    public Optional<String> get(String key) {
        KvEntry entry = kv.get(key);
        if (entry == null) {
            return Optional.empty();
        }
        if (isExpired(entry)) {
            kv.remove(key);
            return Optional.empty();
        }
        return Optional.of(entry.value);
    }

    public boolean exists(String key) {
        return get(key).isPresent();
    }

    public boolean delete(String key) {
        return kv.remove(key) != null;
    }

    public List<String> keys(String prefix) {
        return kv.entrySet().stream()
                .filter(e -> !isExpired(e.getValue()))
                .filter(e -> prefix == null || prefix.isBlank() || e.getKey().startsWith(prefix))
                .map(Map.Entry::getKey)
                .collect(Collectors.toList());
    }

    // ===================== Hash =====================

    public Map<String, String> hashAll(String key) {
        ConcurrentHashMap<String, String> h = hashes.get(key);
        return h == null ? Map.of() : Map.copyOf(h);
    }

    public Optional<String> hashGet(String key, String field) {
        ConcurrentHashMap<String, String> h = hashes.get(key);
        return h == null ? Optional.empty() : Optional.ofNullable(h.get(field));
    }

    public void hashPutAll(String key, Map<String, String> fields) {
        if (fields == null) {
            return;
        }
        ConcurrentHashMap<String, String> h = hashes.computeIfAbsent(key, k -> new ConcurrentHashMap<>());
        h.putAll(fields);
    }

    public void hashPut(String key, String field, String value) {
        if (value == null) {
            throw new IllegalArgumentException("value 不能为空");
        }
        ConcurrentHashMap<String, String> h = hashes.computeIfAbsent(key, k -> new ConcurrentHashMap<>());
        h.put(field, value);
    }

    public boolean hashDelete(String key, String field) {
        ConcurrentHashMap<String, String> h = hashes.get(key);
        return h != null && h.remove(field) != null;
    }

    public boolean hashDeleteAll(String key) {
        return hashes.remove(key) != null;
    }

    public long hashIncr(String key, String field, long delta) {
        ConcurrentHashMap<String, String> h = hashes.computeIfAbsent(key, k -> new ConcurrentHashMap<>());
        long[] result = new long[1];
        h.compute(field, (f, old) -> {
            long base = 0L;
            if (old != null) {
                try {
                    base = Long.parseLong(old);
                } catch (NumberFormatException ignored) {
                    // 非数字字段按 0 处理
                }
            }
            long next = base + delta;
            result[0] = next;
            return String.valueOf(next);
        });
        return result[0];
    }

    // ===================== Counter =====================

    public long incr(String key, long delta) {
        AtomicLong counter = counters.computeIfAbsent(key, k -> new AtomicLong(0L));
        return counter.addAndGet(delta);
    }

    // ===================== Maintenance =====================

    public int sweepExpired() {
        int count = 0;
        for (Map.Entry<String, KvEntry> e : kv.entrySet()) {
            if (isExpired(e.getValue())) {
                if (kv.remove(e.getKey(), e.getValue())) {
                    count++;
                }
            }
        }
        return count;
    }

    public Snapshot snapshot() {
        Map<String, KvEntry> kvCopy = new HashMap<>();
        for (Map.Entry<String, KvEntry> e : kv.entrySet()) {
            KvEntry v = e.getValue();
            if (!isExpired(v)) {
                kvCopy.put(e.getKey(), new KvEntry(v.value, v.expireAtEpochMilli));
            }
        }
        Map<String, Map<String, String>> hashCopy = new HashMap<>();
        for (Map.Entry<String, ConcurrentHashMap<String, String>> e : hashes.entrySet()) {
            hashCopy.put(e.getKey(), new HashMap<>(e.getValue()));
        }
        Map<String, Long> counterCopy = new HashMap<>();
        for (Map.Entry<String, AtomicLong> e : counters.entrySet()) {
            counterCopy.put(e.getKey(), e.getValue().get());
        }
        return new Snapshot(kvCopy, hashCopy, counterCopy);
    }

    public void restore(Snapshot snapshot) {
        kv.clear();
        hashes.clear();
        counters.clear();
        if (snapshot == null) {
            return;
        }
        if (snapshot.kv() != null) {
            for (Map.Entry<String, KvEntry> e : snapshot.kv().entrySet()) {
                KvEntry v = e.getValue();
                kv.put(e.getKey(), new KvEntry(v.value, v.expireAtEpochMilli));
            }
        }
        if (snapshot.hashes() != null) {
            for (Map.Entry<String, Map<String, String>> e : snapshot.hashes().entrySet()) {
                hashes.put(e.getKey(), new ConcurrentHashMap<>(e.getValue()));
            }
        }
        if (snapshot.counters() != null) {
            for (Map.Entry<String, Long> e : snapshot.counters().entrySet()) {
                counters.put(e.getKey(), new AtomicLong(e.getValue()));
            }
        }
    }

    public int kvSize() {
        return kv.size();
    }

    public int hashSize() {
        return hashes.size();
    }

    public int hashFieldCount() {
        int count = 0;
        for (ConcurrentHashMap<String, String> h : hashes.values()) {
            count += h.size();
        }
        return count;
    }

    public int counterSize() {
        return counters.size();
    }

    private boolean isExpired(KvEntry entry) {
        return entry.expireAtEpochMilli > 0
                && System.currentTimeMillis() > entry.expireAtEpochMilli;
    }
}
