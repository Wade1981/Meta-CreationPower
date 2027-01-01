package com.elr.gateway.utils;

import java.net.InetAddress;
import java.util.UUID;

/**
 * 当前网关节点标识。
 *
 * <p>用于集群广播时判断消息来源，避免“自己发的消息又被自己处理”造成回环。
 * 标识由「主机名 + 进程号 + 随机后缀」组成，同一节点的多次调用返回同一值。</p>
 */
public final class ClusterInstance {

    private static final String INSTANCE_ID = build();

    private ClusterInstance() {
    }

    public static String id() {
        return INSTANCE_ID;
    }

    private static String build() {
        String host;
        try {
            host = InetAddress.getLocalHost().getHostName();
        } catch (Exception e) {
            host = "unknown-host";
        }
        long pid;
        try {
            pid = ProcessHandle.current().pid();
        } catch (Exception e) {
            pid = -1L;
        }
        return host + "-" + pid + "-" + UUID.randomUUID().toString().substring(0, 8);
    }
}
