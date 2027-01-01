package com.elr.gateway.persistence;

import com.elr.gateway.config.StorageProperties;
import com.elr.gateway.persistence.dialect.PostgresDialect;
import com.elr.gateway.persistence.dialect.SqlDialect;
import com.elr.gateway.persistence.dialect.SqliteDialect;
import com.elr.gateway.persistence.spi.ConnectionProvider;
import com.elr.gateway.persistence.spi.PostgresConnectionProvider;
import com.elr.gateway.persistence.spi.SqliteConnectionProvider;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.sql.Connection;
import java.sql.SQLException;

/**
 * 存储引擎：把「方言 + 连接 + 表结构」三者组装成一个可运行的整体。
 *
 * <p>这是存储抽象层的对外入口。业务代码不应直接依赖本类，
 * 而是通过 {@link DatabaseManager} 门面访问，以便保持 API 稳定。</p>
 */
public class StorageEngine {

    private static final Logger log = LoggerFactory.getLogger(StorageEngine.class);

    private final StorageProperties properties;
    private final SqlDialect dialect;
    private final ConnectionProvider provider;
    private final SchemaManager schemaManager;

    private StorageEngine(StorageProperties properties, SqlDialect dialect,
                          ConnectionProvider provider, SchemaManager schemaManager) {
        this.properties = properties;
        this.dialect = dialect;
        this.provider = provider;
        this.schemaManager = schemaManager;
    }

    /**
     * 依据配置装配引擎。此步骤<b>不会</b>连接数据库，仅完成对象组装。
     */
    public static StorageEngine create(StorageProperties properties) {
        SqlDialect dialect;
        ConnectionProvider provider;

        if (properties.isPostgresBackend()) {
            dialect = new PostgresDialect();
            provider = new PostgresConnectionProvider(properties);
        } else if (properties.isSqliteBackend()) {
            dialect = new SqliteDialect();
            provider = new SqliteConnectionProvider(properties);
        } else {
            throw new IllegalArgumentException(
                    "不支持的存储后端 gateway.storage.backend=" + properties.getBackend()
                            + "，可选值：sqlite、postgres");
        }

        return new StorageEngine(properties, dialect, provider, new SchemaManager(dialect));
    }

    /**
     * 建立连接并确保表结构就绪。
     *
     * <p>失败时直接抛出，让启动流程快速失败——存储不可用却继续运行，
     * 只会把问题推迟到更难排查的运行期。</p>
     */
    public void initialize() {
        Connection conn = null;
        try {
            conn = provider.getConnection();
            boolean fresh = schemaManager.ensureSchema(conn);
            log.info("存储后端就绪: {} | 方言={} | 部署形态={} | {}",
                    provider.describe(), dialect.name(), properties.getDeployment(),
                    fresh ? "本次全新建库" : "已有库增量升级");
        } catch (SQLException e) {
            throw new IllegalStateException("存储后端初始化失败: " + provider.describe(), e);
        } finally {
            releaseIfPooled(conn);
        }
    }

    /**
     * 归还连接。共享单连接后端（SQLite）不能在此关闭，否则会把全局连接关掉。
     */
    private void releaseIfPooled(Connection conn) {
        if (conn == null || provider.sharesSingleConnection()) {
            return;
        }
        try {
            conn.close();
        } catch (SQLException e) {
            log.warn("归还连接失败: {}", e.getMessage());
        }
    }

    public StorageProperties getProperties() {
        return properties;
    }

    public SqlDialect getDialect() {
        return dialect;
    }

    public ConnectionProvider getProvider() {
        return provider;
    }

    public SchemaManager getSchemaManager() {
        return schemaManager;
    }

    /**
     * 后端摘要，用于日志与诊断。
     */
    public String describe() {
        return provider.describe();
    }

    /**
     * 关闭引擎，释放后端资源。
     */
    public void close() {
        provider.close();
    }
}
