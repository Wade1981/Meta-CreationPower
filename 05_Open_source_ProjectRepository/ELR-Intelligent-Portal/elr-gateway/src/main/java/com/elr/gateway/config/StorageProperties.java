package com.elr.gateway.config;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.stereotype.Component;

/**
 * 存储后端配置（{@code gateway.storage.*}）。
 *
 * <p>支持两种后端：</p>
 * <ul>
 *   <li>{@code sqlite}   —— 免安装、随 jar 走，与关卡同机共置，单写者语义。适用于单机 / 边缘部署。</li>
 *   <li>{@code postgres} —— 多节点生产中心库，MVCC 真并发。</li>
 * </ul>
 *
 * <p><b>SQLite 使用约束</b>：数据库文件所在文件系统必须是<b>本地文件系统</b>，
 * 禁止 NFS / SMB / CIFS 等网络共享。SQLite 依赖文件锁保证一致性，网络文件系统的锁语义
 * 不可靠，会导致数据静默损坏。跨容器部署时必须使用同一宿主机的 bind mount 或 named volume。</p>
 *
 * <p>本配置类只描述参数，不参与运行期决策；具体装配见
 * {@link com.elr.gateway.config.StorageBackendConfig}。</p>
 */
@Component
@ConfigurationProperties(prefix = "gateway.storage")
public class StorageProperties {

    /**
     * 存储后端。取值 {@code sqlite} 或 {@code postgres}。
     */
    private String backend = Backend.SQLITE;

    /**
     * 部署形态标记：{@code co-located}（与关卡同机）或 {@code standalone}（独立主机）。
     * 仅用于启动期校验与日志告警，不改变运行行为。
     */
    private String deployment = "co-located";

    /**
     * 是否允许 SQLite 落在网络文件系统上。默认 {@code false}，即检测到网络挂载时拒绝启动。
     * 仅在明确知道自己在做什么时才可打开。
     */
    private boolean allowNetworkFileSystem = false;

    private SqliteConfig sqlite = new SqliteConfig();

    private PostgresConfig postgres = new PostgresConfig();

    /** 存储后端枚举常量。 */
    public static final class Backend {
        public static final String SQLITE = "sqlite";
        public static final String POSTGRES = "postgres";

        private Backend() {
        }
    }

    public String getBackend() {
        return backend;
    }

    public void setBackend(String backend) {
        this.backend = backend;
    }

    public String getDeployment() {
        return deployment;
    }

    public void setDeployment(String deployment) {
        this.deployment = deployment;
    }

    public boolean isAllowNetworkFileSystem() {
        return allowNetworkFileSystem;
    }

    public void setAllowNetworkFileSystem(boolean allowNetworkFileSystem) {
        this.allowNetworkFileSystem = allowNetworkFileSystem;
    }

    public SqliteConfig getSqlite() {
        return sqlite;
    }

    public void setSqlite(SqliteConfig sqlite) {
        this.sqlite = sqlite;
    }

    public PostgresConfig getPostgres() {
        return postgres;
    }

    public void setPostgres(PostgresConfig postgres) {
        this.postgres = postgres;
    }

    /**
     * 当前后端是否 SQLite。
     *
     * <p>方法名刻意避开 {@code isSqlite()}——那会与 {@link #getSqlite()} 争抢同一个
     * 配置属性名 {@code sqlite}，导致 Spring 绑定冲突。</p>
     */
    public boolean isSqliteBackend() {
        return Backend.SQLITE.equalsIgnoreCase(backend);
    }

    /**
     * 当前后端是否 PostgreSQL。
     *
     * <p>命名理由同 {@link #isSqliteBackend()}。</p>
     */
    public boolean isPostgresBackend() {
        return Backend.POSTGRES.equalsIgnoreCase(backend);
    }

    /**
     * SQLite 后端参数。
     */
    public static class SqliteConfig {

        /**
         * 数据库文件路径。默认与历史版本保持一致，避免升级后数据"消失"。
         */
        private String path = "data/elr-gateway_db.odb";

        /**
         * 日志模式。{@code WAL} 让读操作不被写阻塞，是并发能力的关键，务必保持 WAL。
         */
        private String journalMode = "WAL";

        /**
         * 写锁等待毫秒数。写冲突时先等待而非直接抛 {@code SQLITE_BUSY}。
         */
        private int busyTimeoutMs = 5000;

        /**
         * 同步级别。{@code NORMAL} 在 WAL 下兼顾安全与性能；{@code FULL} 最安全但更慢。
         */
        private String synchronous = "NORMAL";

        /**
         * 是否开启外键约束。当前表结构未声明任何外键，开启为无害的前置约束。
         */
        private boolean foreignKeys = true;

        public String getPath() {
            return path;
        }

        public void setPath(String path) {
            this.path = path;
        }

        public String getJournalMode() {
            return journalMode;
        }

        public void setJournalMode(String journalMode) {
            this.journalMode = journalMode;
        }

        public int getBusyTimeoutMs() {
            return busyTimeoutMs;
        }

        public void setBusyTimeoutMs(int busyTimeoutMs) {
            this.busyTimeoutMs = busyTimeoutMs;
        }

        public String getSynchronous() {
            return synchronous;
        }

        public void setSynchronous(String synchronous) {
            this.synchronous = synchronous;
        }

        public boolean isForeignKeys() {
            return foreignKeys;
        }

        public void setForeignKeys(boolean foreignKeys) {
            this.foreignKeys = foreignKeys;
        }
    }

    /**
     * PostgreSQL 后端参数。
     *
     * <p>默认值对齐家族约定（{@code DB_HOST} / {@code DB_PORT} / {@code DB_USERNAME} /
     * {@code DB_PASSWORD} / {@code DB_NAME}），与 elr-agent-system、admin-v2、
     * elr-cm-api 等共用同一套命名，可同机复用同一个 PG 实例。</p>
     *
     * <p>生产环境的口令必须通过环境变量注入，禁止明文写入配置文件；此处默认留空，
     * 未注入时连接会明确失败而不是静默使用弱口令。</p>
     */
    public static class PostgresConfig {

        private String host = "localhost";

        private int port = 5432;

        private String database = "elr_gateway";

        private String username = "postgres";

        private String password = "";

        private String driverClassName = "org.postgresql.Driver";

        /**
         * 是否自动建表。生产环境可设为 {@code false}，改由 DBA 预先执行 DDL。
         */
        private boolean autoSchema = true;

        private PoolConfig pool = new PoolConfig();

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

        public boolean isAutoSchema() {
            return autoSchema;
        }

        public void setAutoSchema(boolean autoSchema) {
            this.autoSchema = autoSchema;
        }

        public PoolConfig getPool() {
            return pool;
        }

        public void setPool(PoolConfig pool) {
            this.pool = pool;
        }

        /** 组装 JDBC URL。 */
        public String buildJdbcUrl() {
            return String.format(
                    "jdbc:postgresql://%s:%d/%s?connectTimeout=5&socketTimeout=30&ApplicationName=elr-gateway",
                    host, port, database);
        }
    }

    /**
     * PostgreSQL 连接池参数（HikariCP）。
     */
    public static class PoolConfig {

        private int maxSize = 20;

        private int minIdle = 5;

        private long connectionTimeoutMs = 3000;

        private long idleTimeoutMs = 600000;

        private long maxLifetimeMs = 1800000;

        public int getMaxSize() {
            return maxSize;
        }

        public void setMaxSize(int maxSize) {
            this.maxSize = maxSize;
        }

        public int getMinIdle() {
            return minIdle;
        }

        public void setMinIdle(int minIdle) {
            this.minIdle = minIdle;
        }

        public long getConnectionTimeoutMs() {
            return connectionTimeoutMs;
        }

        public void setConnectionTimeoutMs(long connectionTimeoutMs) {
            this.connectionTimeoutMs = connectionTimeoutMs;
        }

        public long getIdleTimeoutMs() {
            return idleTimeoutMs;
        }

        public void setIdleTimeoutMs(long idleTimeoutMs) {
            this.idleTimeoutMs = idleTimeoutMs;
        }

        public long getMaxLifetimeMs() {
            return maxLifetimeMs;
        }

        public void setMaxLifetimeMs(long maxLifetimeMs) {
            this.maxLifetimeMs = maxLifetimeMs;
        }
    }
}
