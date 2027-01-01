package com.elr.nginx.upstream;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * {@link UpstreamServer} 故障描述（{@code lastError}）生命周期的回归测试。
 *
 * <p><b>回归背景：</b>{@code lastError} 原先只在失败路径（{@code onFailure} /
 * {@code onProbeFailure}）写入，<b>没有任何成功路径会清除它</b>。于是节点从 UNHEALTHY
 * 恢复为 UP 之后，运维看板上仍然显示
 * 「{@code status=UP, lastError=Connection refused}」，极易被误读为故障尚未恢复。</p>
 *
 * <p>修复后的语义：<b>任何「节点确实可用」的证据都会清掉残留描述</b>（转发成功、探测成功、
 * 健康状态下的人工恢复/手动清除熔断）；而节点仍不可用时<b>保留</b>原因，不丢排障线索。</p>
 */
class UpstreamServerTest {

    private static UpstreamServer server() {
        return new UpstreamServer("demo", "127.0.0.1", 8080, 10);
    }

    @Test
    @DisplayName("转发失败会记录故障描述")
    void failureRecordsLastError() {
        UpstreamServer s = server();
        assertNull(s.getLastError());

        s.onFailure("Connection refused");

        assertEquals("Connection refused", s.getLastError());
    }

    @Test
    @DisplayName("转发成功后清除故障描述")
    void successClearsLastError() {
        UpstreamServer s = server();
        s.onFailure("Connection refused");

        s.onSuccess();

        assertNull(s.getLastError());
    }

    @Test
    @DisplayName("探测恢复过程中清除故障描述（核心回归点）")
    void probeSuccessClearsLastError() {
        UpstreamServer s = server();

        assertFalse(s.onProbeFailure("Connection refused", 2), "首次失败未达阈值，状态不变");
        assertTrue(s.onProbeFailure("Connection refused", 2), "连续第二次失败应判定为不可用");
        assertFalse(s.isHealthy());
        assertEquals("Connection refused", s.getLastError());

        s.onProbeSuccess(12L, 2);

        assertNull(s.getLastError());
    }

    @Test
    @DisplayName("探测成功但尚未到恢复阈值时也不残留旧错误")
    void probeSuccessClearsBeforeHealthyThreshold() {
        UpstreamServer s = server();
        // 1 次失败未达 5 次阈值，节点仍健康，但描述已写入
        s.onProbeFailure("timeout", 5);
        assertTrue(s.isHealthy());
        assertEquals("timeout", s.getLastError());

        s.onProbeSuccess(5L, 3);

        assertNull(s.getLastError());
    }

    @Test
    @DisplayName("人工恢复接流且节点健康时清除故障描述")
    void resumeClearsWhenHealthy() {
        UpstreamServer s = server();
        s.onFailure("Connection refused");
        assertTrue(s.isHealthy());

        s.resume();

        assertNull(s.getLastError());
    }

    @Test
    @DisplayName("节点仍不健康时人工恢复保留故障描述，避免丢失排障线索")
    void resumeKeepsErrorWhenUnhealthy() {
        UpstreamServer s = server();
        assertTrue(s.onProbeFailure("Connection refused", 1));
        assertFalse(s.isHealthy());

        s.resume();

        assertEquals("Connection refused", s.getLastError());
    }

    @Test
    @DisplayName("手动清除熔断窗口时，健康节点上的故障描述一并清除")
    void clearEjectionClearsWhenHealthy() {
        UpstreamServer s = server();
        s.onFailure("boom-1");
        s.onFailure("boom-2");
        assertTrue(s.onFailure("boom-3"), "第 3 次失败应触发熔断");
        assertFalse(s.available());
        assertEquals("boom-3", s.getLastError());

        s.clearEjection();

        assertTrue(s.available());
        assertNull(s.getLastError());
    }
}
