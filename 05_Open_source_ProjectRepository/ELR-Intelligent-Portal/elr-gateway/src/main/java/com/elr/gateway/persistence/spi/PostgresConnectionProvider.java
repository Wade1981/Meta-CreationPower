package com.elr.gateway.persistence.spi;

import com.elr.gateway.config.StorageProperties;
import com.zaxxer.hikari.HikariConfig;
import com.zaxxer.hikari.HikariDataSource;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.lang.reflect.InvocationHandler;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import java.sql.Connection;
import java.sql.SQLException;

/**
 * PostgreSQL 连接提供者：HikariCP 连接池 + 空写闸门（依赖 MVCC 真并发）。
 *
 * <p>适用于多节点生产：多个网关实例共享同一个中心库，配置变更天然一致。</p>
 *
 * <p><b>关于 {@link #getConnection()}</b>：从池中借出的连接<b>必须归还</b>。
 * 历史代码中存在直接调用 {@code DatabaseManager.getConnection()} 后只关闭 Statement、
 * 不关闭连接的写法（对 SQLite 共享连接是正确的，对连接池则会造成泄漏）。
 * 因此这里返回的连接被包装为动态代理，调用 {@code close()} 即归还连接池，
 * 并在首次被以"裸连接"方式使用时打印告警，提示迁移到门面方法。</p>
 */
public class PostgresConnectionProvider implements ConnectionProvider {

    private static final Logger log = LoggerFactory.getLogger(PostgresConnectionProvider.class);

    private final StorageProperties.PostgresConfig config;
    private final WriteGate writeGate = WriteGate.noOp();
    private final HikariDataSource dataSource;

    /** 裸连接使用计数器，用于一次性告警，避免刷屏。 */
    private volatile boolean legacyUsageWarned = false;

    public PostgresConnectionProvider(StorageProperties properties) {
        this.config = properties.getPostgres();
        this.dataSource = buildDataSource();
        log.info("PostgreSQL 连接池已就绪: {} (maxSize={}, minIdle={})",
                jdbcUrl(), config.getPool().getMaxSize(), config.getPool().getMinIdle());
    }

    private HikariDataSource buildDataSource() {
        HikariConfig hikari = new HikariConfig();
        hikari.setJdbcUrl(config.buildJdbcUrl());
        hikari.setUsername(config.getUsername());
        hikari.setPassword(config.getPassword());
        hikari.setDriverClassName(config.getDriverClassName());
        hikari.setMaximumPoolSize(config.getPool().getMaxSize());
        hikari.setMinimumIdle(config.getPool().getMinIdle());
        hikari.setConnectionTimeout(config.getPool().getConnectionTimeoutMs());
        hikari.setIdleTimeout(config.getPool().getIdleTimeoutMs());
        hikari.setMaxLifetime(config.getPool().getMaxLifetimeMs());
        hikari.setPoolName("elr-gateway-pg-pool");
        // 连接有效性由 PG 驱动自身的校验保证，避免额外往返
        hikari.setAutoCommit(true);
        return new HikariDataSource(hikari);
    }

    @Override
    public Connection getConnection() throws SQLException {
        Connection raw = dataSource.getConnection();
        if (!legacyUsageWarned) {
            legacyUsageWarned = true;
            log.warn("检测到通过裸连接方式访问 PostgreSQL。连接池要求主动归还连接，"
                    + "请将调用点迁移到 DatabaseManager 的门面方法（executeQuery / executeUpdate / executeBatch），"
                    + "否则连接耗尽后新请求将阻塞。");
        }
        return wrap(raw);
    }

    /**
     * 包装为"关闭即归还"的代理连接。
     *
     * <p>直接调用 {@code close()} 会把连接还给池；重复关闭是安全的空操作。</p>
     */
    private Connection wrap(Connection raw) {
        return (Connection) Proxy.newProxyInstance(
                Connection.class.getClassLoader(),
                new Class<?>[]{Connection.class},
                new ReturningConnectionHandler(raw));
    }

    @Override
    public boolean sharesSingleConnection() {
        return false;
    }

    @Override
    public WriteGate writeGate() {
        return writeGate;
    }

    @Override
    public boolean isHealthy() {
        if (dataSource.isClosed()) {
            return false;
        }
        try (Connection conn = dataSource.getConnection()) {
            return conn.isValid(2);
        } catch (SQLException e) {
            log.debug("PostgreSQL 健康检查失败: {}", e.getMessage());
            return false;
        }
    }

    @Override
    public String describe() {
        return "postgres(host=" + config.getHost() + ", port=" + config.getPort()
                + ", database=" + config.getDatabase() + ")";
    }

    @Override
    public String jdbcUrl() {
        return config.buildJdbcUrl();
    }

    @Override
    public void close() {
        if (!dataSource.isClosed()) {
            dataSource.close();
            log.info("PostgreSQL 连接池已关闭");
        }
    }

    /**
     * 连接代理：拦截 {@code close()}，改为归还连接池。
     */
    private static final class ReturningConnectionHandler implements InvocationHandler {

        private final Connection target;
        private boolean closed = false;

        ReturningConnectionHandler(Connection target) {
            this.target = target;
        }

        @Override
        public Object invoke(Object proxy, Method method, Object[] args) throws Throwable {
            String name = method.getName();
            if ("close".equals(name)) {
                if (!closed) {
                    closed = true;
                    // HikariCP 的 close() 即归还，不是真正断开物理连接
                    target.close();
                }
                return null;
            }
            if ("isClosed".equals(name)) {
                return closed || target.isClosed();
            }
            if (closed) {
                throw new SQLException("连接已归还连接池，不可继续使用");
            }
            try {
                return method.invoke(target, args);
            } catch (java.lang.reflect.InvocationTargetException e) {
                throw e.getTargetException();
            }
        }
    }
}
