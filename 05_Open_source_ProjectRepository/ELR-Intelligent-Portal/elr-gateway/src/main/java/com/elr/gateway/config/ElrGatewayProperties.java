package com.elr.gateway.config;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.List;

/**
 * 网关配置属性
 */
@Component("ElrGatewayProperties")
@ConfigurationProperties(prefix = "gateway")
public class ElrGatewayProperties {

    /**
     * 路由配置
     */
    private RouteConfig route = new RouteConfig();

    /**
     * 鉴权配置
     */
    private AuthConfig auth = new AuthConfig();

    /**
     * 日志配置
     */
    private LogConfig log = new LogConfig();

    // Getter 和 Setter 方法
    public RouteConfig getRoute() {
        return route;
    }

    public void setRoute(RouteConfig route) {
        this.route = route;
    }

    public AuthConfig getAuth() {
        return auth;
    }

    public void setAuth(AuthConfig auth) {
        this.auth = auth;
    }

    public LogConfig getLog() {
        return log;
    }

    public void setLog(LogConfig log) {
        this.log = log;
    }

    public static class RouteConfig {
        /**
         * 本地路由配置文件路径
         */
        private String localFilePath = "config/gateway-routes.json";

        /**
         * 路由刷新间隔（秒）
         */
        private int refreshInterval = 60;

        /**
         * 加密开关
         */
        private boolean encryptEnabled = true;

        /**
         * 加密密钥
         */
        private String encryptKey = "elr-gateway-2026-secure-key";

        /**
         * 远程数据库同步开关
         */
        private boolean remoteSyncEnabled = false;

        /**
         * 远程数据库配置
         */
        private RemoteConfig remote = new RemoteConfig();

        // Getter 和 Setter 方法
        public String getLocalFilePath() {
            return localFilePath;
        }

        public void setLocalFilePath(String localFilePath) {
            this.localFilePath = localFilePath;
        }

        public int getRefreshInterval() {
            return refreshInterval;
        }

        public void setRefreshInterval(int refreshInterval) {
            this.refreshInterval = refreshInterval;
        }

        public boolean isEncryptEnabled() {
            return encryptEnabled;
        }

        public void setEncryptEnabled(boolean encryptEnabled) {
            this.encryptEnabled = encryptEnabled;
        }

        public String getEncryptKey() {
            return encryptKey;
        }

        public void setEncryptKey(String encryptKey) {
            this.encryptKey = encryptKey;
        }

        public boolean isRemoteSyncEnabled() {
            return remoteSyncEnabled;
        }

        public void setRemoteSyncEnabled(boolean remoteSyncEnabled) {
            this.remoteSyncEnabled = remoteSyncEnabled;
        }

        public RemoteConfig getRemote() {
            return remote;
        }

        public void setRemote(RemoteConfig remote) {
            this.remote = remote;
        }
    }

    public static class RemoteConfig {
        /**
         * 是否启用远程数据库
         */
        private boolean enabled = false;

        /**
         * 数据库主机
         */
        private String host = "localhost";

        /**
         * 数据库端口
         */
        private int port = 3306;

        /**
         * 数据库名称
         */
        private String database = "elr_gateway";

        /**
         * 用户名
         */
        private String username = "root";

        /**
         * 密码
         */
        private String password = "root";

        /**
         * 驱动类名
         */
        private String driverClassName = "com.mysql.cj.jdbc.Driver";

        // Getter 和 Setter 方法
        public boolean isEnabled() {
            return enabled;
        }

        public void setEnabled(boolean enabled) {
            this.enabled = enabled;
        }

        public String getHost() {
            return host;
        }

        public void setHost(String host) {
            this.host = host;
        }

        public int getPort() {
            return port;
        }

        public void setPort(int port) {
            this.port = port;
        }

        public String getDatabase() {
            return database;
        }

        public void setDatabase(String database) {
            this.database = database;
        }

        public String getUsername() {
            return username;
        }

        public void setUsername(String username) {
            this.username = username;
        }

        public String getPassword() {
            return password;
        }

        public void setPassword(String password) {
            this.password = password;
        }

        public String getDriverClassName() {
            return driverClassName;
        }

        public void setDriverClassName(String driverClassName) {
            this.driverClassName = driverClassName;
        }
    }

    public static class AuthConfig {
        /**
         * 白名单路径
         */
        private List<String> whitelist = new ArrayList<>();

        // Getter 和 Setter 方法
        public List<String> getWhitelist() {
            return whitelist;
        }

        public void setWhitelist(List<String> whitelist) {
            this.whitelist = whitelist;
        }
    }

    public static class LogConfig {
        /**
         * 是否启用日志
         */
        private boolean enabled = true;

        /**
         * 日志级别
         */
        private String logLevel = "INFO";

        // Getter 和 Setter 方法
        public boolean isEnabled() {
            return enabled;
        }

        public void setEnabled(boolean enabled) {
            this.enabled = enabled;
        }

        public String getLogLevel() {
            return logLevel;
        }

        public void setLogLevel(String logLevel) {
            this.logLevel = logLevel;
        }
    }
}
