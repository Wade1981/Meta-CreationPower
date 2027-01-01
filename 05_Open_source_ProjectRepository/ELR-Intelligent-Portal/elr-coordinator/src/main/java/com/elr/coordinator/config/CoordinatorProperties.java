package com.elr.coordinator.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "elr.coordinator")
public class CoordinatorProperties {

    /**
     * 访问令牌。为空时不校验（仅用于开发 / 可信内网）。
     * 生产环境通过 COORDINATOR_TOKEN 环境变量注入。
     */
    private String token = "";

    /**
     * 过期键清扫间隔（毫秒）。
     */
    private long sweepIntervalMs = 60000L;

    private Persistence persistence = new Persistence();

    public String getToken() {
        return token;
    }

    public void setToken(String token) {
        this.token = token;
    }

    public long getSweepIntervalMs() {
        return sweepIntervalMs;
    }

    public void setSweepIntervalMs(long sweepIntervalMs) {
        this.sweepIntervalMs = sweepIntervalMs;
    }

    public Persistence getPersistence() {
        return persistence;
    }

    public void setPersistence(Persistence persistence) {
        this.persistence = persistence;
    }

    public static class Persistence {
        /**
         * 是否启用快照持久化。默认关闭（与 MVP "可砍持久化" 一致）。
         */
        private boolean enabled = false;

        /**
         * 快照文件路径。
         */
        private String path = "data/coordinator-snapshot.json";

        /**
         * 快照写入间隔（毫秒）。
         */
        private long intervalMs = 60000L;

        public boolean isEnabled() {
            return enabled;
        }

        public void setEnabled(boolean enabled) {
            this.enabled = enabled;
        }

        public String getPath() {
            return path;
        }

        public void setPath(String path) {
            this.path = path;
        }

        public long getIntervalMs() {
            return intervalMs;
        }

        public void setIntervalMs(long intervalMs) {
            this.intervalMs = intervalMs;
        }
    }
}
