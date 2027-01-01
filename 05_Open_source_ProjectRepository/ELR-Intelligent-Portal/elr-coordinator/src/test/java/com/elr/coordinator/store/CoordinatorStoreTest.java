package com.elr.coordinator.store;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * 协调服务内存存储引擎单元测试。
 *
 * <p>不依赖 Spring 容器，直接构造 {@link CoordinatorStore}，覆盖 KV / TTL / Hash / Counter /
 * 快照 / 清扫等核心语义。</p>
 */
class CoordinatorStoreTest {

    private CoordinatorStore store;

    @BeforeEach
    void setUp() {
        store = new CoordinatorStore();
    }

    @Test
    void kvLifecycle() {
        store.set("a", "1", 0);
        assertThat(store.get("a")).hasValue("1");
        assertThat(store.exists("a")).isTrue();

        store.delete("a");
        assertThat(store.get("a")).isEmpty();
        assertThat(store.exists("a")).isFalse();
    }

    @Test
    void kvTtlExpires() throws InterruptedException {
        store.set("t", "v", 1);
        assertThat(store.get("t")).hasValue("v");

        Thread.sleep(1100);
        assertThat(store.get("t")).isEmpty();
        assertThat(store.exists("t")).isFalse();
    }

    @Test
    void keysFiltersExpired() throws InterruptedException {
        store.set("p:alive", "v", 0);
        store.set("p:dead", "v", 1);
        Thread.sleep(1100);

        assertThat(store.keys("p:")).containsExactly("p:alive");
    }

    @Test
    void hashLifecycle() {
        store.hashPutAll("h", Map.of("a", "1", "b", "2"));
        assertThat(store.hashAll("h")).containsExactlyInAnyOrderEntriesOf(Map.of("a", "1", "b", "2"));
        assertThat(store.hashGet("h", "a")).hasValue("1");

        store.hashPut("h", "a", "9");
        assertThat(store.hashGet("h", "a")).hasValue("9");

        store.hashDelete("h", "b");
        assertThat(store.hashAll("h")).containsExactlyInAnyOrderEntriesOf(Map.of("a", "9"));
    }

    @Test
    void hashIncrNumericAndNonNumeric() {
        store.hashPutAll("h", Map.of("n", "5"));
        assertThat(store.hashIncr("h", "n", 3)).isEqualTo(8);
        assertThat(store.hashIncr("h", "n", -2)).isEqualTo(6);

        assertThat(store.hashIncr("h", "new", 7)).isEqualTo(7);

        store.hashPut("h", "bad", "x");
        assertThat(store.hashIncr("h", "bad", 4)).isEqualTo(4);
    }

    @Test
    void counterIncrAndNegative() {
        assertThat(store.incr("c", 1)).isEqualTo(1);
        assertThat(store.incr("c", 4)).isEqualTo(5);
        assertThat(store.incr("c", -2)).isEqualTo(3);
    }

    @Test
    void snapshotAndRestore() {
        store.set("k1", "v1", 0);
        store.hashPutAll("h", Map.of("a", "1"));
        store.incr("c", 5);

        CoordinatorStore.Snapshot snapshot = store.snapshot();
        assertThat(snapshot.kv()).containsKey("k1");
        assertThat(snapshot.hashes()).containsKey("h");
        assertThat(snapshot.counters()).containsEntry("c", 5L);

        CoordinatorStore restored = new CoordinatorStore();
        restored.restore(snapshot);
        assertThat(restored.get("k1")).hasValue("v1");
        assertThat(restored.hashGet("h", "a")).hasValue("1");
        assertThat(restored.incr("c", 0)).isEqualTo(5);
    }

    @Test
    void restoreNullClearsEverything() {
        store.set("k", "v", 0);
        store.hashPutAll("h", Map.of("x", "y"));
        store.incr("c", 1);

        store.restore(null);
        assertThat(store.get("k")).isEmpty();
        assertThat(store.hashAll("h")).isEmpty();
        assertThat(store.counterSize()).isZero();
    }

    @Test
    void sweepExpiredRemovesExpiredKv() throws InterruptedException {
        store.set("e", "v", 1);
        store.set("live", "v", 0);

        Thread.sleep(1100);
        int removed = store.sweepExpired();

        assertThat(removed).isEqualTo(1);
        assertThat(store.get("e")).isEmpty();
        assertThat(store.get("live")).hasValue("v");
    }
}
