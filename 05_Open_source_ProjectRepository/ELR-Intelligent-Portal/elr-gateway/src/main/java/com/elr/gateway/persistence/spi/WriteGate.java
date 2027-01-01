package com.elr.gateway.persistence.spi;

import java.util.concurrent.locks.ReentrantLock;

/**
 * 写操作串行化闸门。
 *
 * <p>SQLite 只允许<b>单一写入者</b>，并发写会抛 {@code SQLITE_BUSY}。虽然 {@code busy_timeout}
 * 能让冲突方等待，但把写操作显式串行化可以从根上避免争抢、并让行为可预测。</p>
 *
 * <p>PostgreSQL 依靠 MVCC 提供真并发，写操作无需串行化，使用空实现即可。</p>
 */
public interface WriteGate {

    /** 进入写临界区。 */
    void enter();

    /** 退出写临界区。必须与 {@link #enter()} 配对，建议放在 finally 中。 */
    void exit();

    /** 空实现：不做任何串行化。供支持并发写的后端使用。 */
    static WriteGate noOp() {
        return NoopWriteGate.INSTANCE;
    }

    /** 独占实现：同一时刻只允许一个线程进入。供单写者后端使用。 */
    static WriteGate exclusive(String name) {
        return new ExclusiveWriteGate(name);
    }

    /**
     * 空闸门。
     */
    final class NoopWriteGate implements WriteGate {

        static final NoopWriteGate INSTANCE = new NoopWriteGate();

        private NoopWriteGate() {
        }

        @Override
        public void enter() {
            // 无需串行化
        }

        @Override
        public void exit() {
            // 无需串行化
        }
    }

    /**
     * 独占闸门，基于非公平 {@link ReentrantLock}。
     *
     * <p>非公平模式吞吐更高：写操作本身很短，插队带来的收益大于排队公平性损失。</p>
     */
    final class ExclusiveWriteGate implements WriteGate {

        private final ReentrantLock lock = new ReentrantLock(false);

        ExclusiveWriteGate(String name) {
            // name 仅用于诊断，当前无需额外状态
        }

        @Override
        public void enter() {
            lock.lock();
        }

        @Override
        public void exit() {
            lock.unlock();
        }
    }
}
