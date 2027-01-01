package com.elr.gateway.persistence;

import com.elr.gateway.config.StorageProperties;
import com.elr.gateway.persistence.spi.ConnectionProvider;
import com.elr.gateway.persistence.spi.WriteGate;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import javax.sql.rowset.CachedRowSet;
import javax.sql.rowset.RowSetProvider;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;

/**
 * 数据库门面。
 *
 * <p>本类历史上直接持有 SQLite 连接并内联了全部 DDL，现已被重构为<b>门面层</b>：
 * 真实的连接管理、方言适配、表结构维护分别下沉到
 * {@link com.elr.gateway.persistence.spi.ConnectionProvider}、
 * {@link com.elr.gateway.persistence.dialect.SqlDialect} 与 {@link SchemaManager}，
 * 由 {@link StorageEngine} 组装。</p>
 *
 * <p><b>为什么保留静态 API</b>：全项目有 80 余处静态调用点（Controller / Service / CLI）。
 * 保留同名同签名的静态方法，可以在不触碰任何调用方的前提下完成存储层重构，
 * 把变更面收敛在存储包内部。</p>
 *
 * <p><b>后端差异</b>：默认后端为 SQLite，行为与重构前完全一致；
 * 切换到 PostgreSQL 只需修改 {@code gateway.storage.backend}。</p>
 */
public class DatabaseManager {

    private static final Logger log = LoggerFactory.getLogger(DatabaseManager.class);

    /** 当前生效的存储引擎。由 Spring 装配阶段注入，或在无容器环境下惰性创建。 */
    private static volatile StorageEngine engine;

    private DatabaseManager() {
    }

    // ------------------------------------------------------------------
    // 引擎装配
    // ------------------------------------------------------------------

    /**
     * 返回当前已安装的引擎；尚未安装时返回 {@code null}，<b>不</b>触发惰性创建。
     *
     * <p>供装配层判断"是否已预装配"，避免重复建连。</p>
     */
    public static StorageEngine currentEngine() {
        return engine;
    }

    /**
     * 安装存储引擎。由 {@code StorageBootstrap} 在 Spring 启动阶段调用。
     *
     * <p>若此前已因惰性访问创建了默认引擎，会先将其关闭，避免同一份 SQLite 文件
     * 同时被两个连接持有。</p>
     */
    public static synchronized void install(StorageEngine newEngine) {
        if (newEngine == null) {
            return;
        }
        StorageEngine previous = engine;
        engine = newEngine;
        if (previous != null && previous != newEngine) {
            log.info("存储引擎已切换：{} -> {}", previous.describe(), newEngine.describe());
            previous.close();
        }
    }

    /**
     * 取得当前引擎。无容器环境下（单元测试、CLI 直跑）惰性创建默认 SQLite 引擎，
     * 默认参数与历史版本一致。
     */
    private static StorageEngine ensureEngine() {
        StorageEngine local = engine;
        if (local != null) {
            return local;
        }
        synchronized (DatabaseManager.class) {
            if (engine == null) {
                StorageEngine created = StorageEngine.create(new StorageProperties());
                created.initialize();
                engine = created;
            }
            return engine;
        }
    }

    /**
     * 初始化数据库。保留无参签名以兼容历史调用点。
     *
     * <p>该方法在引擎已就绪时为幂等空操作。初始化失败只记录日志、不抛出，
     * 与重构前 {@code init()} 的容错行为保持一致。</p>
     */
    public static void init() {
        try {
            ensureEngine();
        } catch (Exception e) {
            log.error("数据库初始化失败: {}", e.getMessage());
        }
    }

    /**
     * 当前存储后端的可读描述，用于日志与诊断输出。
     */
    public static String describeStorage() {
        try {
            return ensureEngine().describe();
        } catch (Exception e) {
            return "unavailable(" + e.getMessage() + ")";
        }
    }

    // ------------------------------------------------------------------
    // 连接
    // ------------------------------------------------------------------

    /**
     * 获取数据库连接。
     *
     * <p><b>注意</b>：返回值语义随后端而变——SQLite 返回共享长连接（不可关闭），
     * PostgreSQL 返回池中连接（应当关闭）。跨后端通用的写法请改用
     * {@link #executeQuery}/{@link #executeUpdate}/{@link #executeBatch}。
     * 连接不可用时返回 {@code null}，与历史行为一致。</p>
     */
    public static Connection getConnection() {
        try {
            return ensureEngine().getProvider().getConnection();
        } catch (Exception e) {
            log.error("获取数据库连接失败: {}", e.getMessage());
            return null;
        }
    }

    // ------------------------------------------------------------------
    // 语句执行
    // ------------------------------------------------------------------

    /**
     * 执行查询。
     *
     * <p>SQLite 返回游标式 {@link ResultSet}；PostgreSQL 返回<b>离线</b>的
     * {@link CachedRowSet}，因为池连接必须在方法返回前归还，不能把游标留在连接上。</p>
     */
    public static ResultSet executeQuery(String sql, Object... params) throws SQLException {
        StorageEngine current = requireEngine();
        ConnectionProvider provider = current.getProvider();

        if (provider.sharesSingleConnection()) {
            // 单连接后端：保持与历史一致的行为，游标直连共享连接
            Connection conn = provider.getConnection();
            PreparedStatement ps = conn.prepareStatement(sql);
            setParameters(ps, params);
            return ps.executeQuery();
        }

        return queryDisconnected(current, sql, params);
    }

    /**
     * 池化后端查询：读取到离线行集后立刻归还连接。
     */
    private static CachedRowSet queryDisconnected(StorageEngine current, String sql, Object[] params)
            throws SQLException {
        Connection conn = current.getProvider().getConnection();
        try (PreparedStatement ps = conn.prepareStatement(sql)) {
            setParameters(ps, params);
            try (ResultSet rs = ps.executeQuery()) {
                CachedRowSet rowSet = RowSetProvider.newFactory().createCachedRowSet();
                rowSet.populate(rs);
                return rowSet;
            }
        } finally {
            closeQuietly(conn);
        }
    }

    /**
     * 执行更新。
     */
    public static int executeUpdate(String sql, Object... params) throws SQLException {
        StorageEngine current = requireEngine();
        WriteGate gate = current.getProvider().writeGate();
        gate.enter();
        Connection conn = null;
        try {
            conn = current.getProvider().getConnection();
            try (PreparedStatement ps = conn.prepareStatement(sql)) {
                setParameters(ps, params);
                return ps.executeUpdate();
            }
        } finally {
            gate.exit();
            closeIfPooled(current, conn);
        }
    }

    /**
     * 执行批处理。
     */
    public static void executeBatch(String sql, Object[][] params) throws SQLException {
        StorageEngine current = requireEngine();
        WriteGate gate = current.getProvider().writeGate();
        gate.enter();
        Connection conn = null;
        try {
            conn = current.getProvider().getConnection();
            try (PreparedStatement ps = conn.prepareStatement(sql)) {
                for (Object[] param : params) {
                    setParameters(ps, param);
                    ps.addBatch();
                }
                ps.executeBatch();
            }
        } finally {
            gate.exit();
            closeIfPooled(current, conn);
        }
    }

    // ------------------------------------------------------------------
    // 借用连接（门面方法无法覆盖的场景）
    // ------------------------------------------------------------------

    /**
     * 借用连接执行自定义逻辑，返回前自动归还。
     *
     * <p>供 {@link #executeQuery}/{@link #executeUpdate}/{@link #executeBatch} 无法覆盖的场景使用，
     * 典型是必须直接读取 {@link java.sql.DatabaseMetaData} 的表结构检查。</p>
     *
     * <p><b>为什么不能让调用方自己对 {@link #getConnection()} 用 try-with-resources</b>：
     * SQLite 返回的是进程级共享长连接，关闭它会让整个网关失去数据库；
     * PostgreSQL 返回的是池连接，不关闭则会耗尽连接池。
     * 本方法按后端语义统一处理——共享连接不动，池连接必定归还。</p>
     *
     * <p><b>约定</b>：回调内<b>不得</b>调用 {@code connection.close()}，归还由本方法负责。</p>
     *
     * @param callback 自定义逻辑，入参为可用连接
     * @param <T>      回调返回值类型
     * @return 回调的返回值
     * @throws SQLException 存储后端不可用或回调抛出
     */
    public static <T> T withConnection(ConnectionCallback<T> callback) throws SQLException {
        return runWithConnection(callback, false);
    }

    /**
     * 与 {@link #withConnection} 相同，但会先进入写闸门。
     *
     * <p>用于表结构变更（{@code ALTER TABLE} / {@code CREATE TABLE}）等写操作：
     * SQLite 单写者模型下并发写会抛 {@code SQLITE_BUSY}，必须串行化。
     * 闸门基于 {@link java.util.concurrent.locks.ReentrantLock}，可重入，嵌套调用不会死锁。</p>
     */
    public static <T> T withWriteConnection(ConnectionCallback<T> callback) throws SQLException {
        return runWithConnection(callback, true);
    }

    private static <T> T runWithConnection(ConnectionCallback<T> callback, boolean write) throws SQLException {
        StorageEngine current = requireEngine();
        WriteGate gate = write ? current.getProvider().writeGate() : null;
        if (gate != null) {
            gate.enter();
        }
        Connection conn = null;
        try {
            conn = current.getProvider().getConnection();
            return callback.apply(conn);
        } finally {
            if (gate != null) {
                gate.exit();
            }
            closeIfPooled(current, conn);
        }
    }

    /**
     * 借用连接时的回调逻辑。
     */
    @FunctionalInterface
    public interface ConnectionCallback<T> {

        /**
         * @param connection 可用连接；<b>不要</b>关闭它
         */
        T apply(Connection connection) throws SQLException;
    }

    /**
     * 设置 SQL 参数。
     */
    private static void setParameters(PreparedStatement ps, Object... params) throws SQLException {
        for (int i = 0; i < params.length; i++) {
            ps.setObject(i + 1, params[i]);
        }
    }

    // ------------------------------------------------------------------
    // 生命周期与状态
    // ------------------------------------------------------------------

    /**
     * 关闭数据库连接。保留静态签名以兼容 {@code shutdown} 钩子。
     */
    public static void close() {
        StorageEngine current = engine;
        if (current == null) {
            return;
        }
        try {
            current.close();
        } catch (Exception e) {
            log.error("关闭数据库连接失败: {}", e.getMessage());
        }
    }

    /**
     * 检查数据库是否可用。
     */
    public static boolean isAvailable() {
        try {
            StorageEngine current = engine;
            if (current == null) {
                current = ensureEngine();
            }
            return current.getProvider().isHealthy();
        } catch (Exception e) {
            return false;
        }
    }

    /**
     * 检查远程数据库是否健康。
     *
     * <p>从 {@code gateway_environment} 表读取远程库配置并检查其状态位。</p>
     */
    public static boolean isRemoteDatabaseHealthy() {
        try {
            if (!isAvailable()) {
                log.debug("本地数据库不可用，无法检查远程数据库状态");
                return false;
            }

            String sql = "SELECT status, available FROM gateway_environment WHERE env_key = ?";
            try (ResultSet rs = executeQuery(sql, "remote_db_primary")) {
                if (rs.next()) {
                    int status = rs.getInt("status");
                    int available = rs.getInt("available");
                    boolean healthy = (status == 1 && available == 1);
                    log.debug("远程数据库健康状态: {}, 启用状态: {}, 可用状态: {}", healthy, status, available);
                    return healthy;
                }
                log.warn("未找到远程数据库配置");
                return false;
            }
        } catch (SQLException e) {
            log.error("检查远程数据库健康状态失败: {}", e.getMessage());
            return false;
        }
    }

    // ------------------------------------------------------------------
    // 内部工具
    // ------------------------------------------------------------------

    private static StorageEngine requireEngine() throws SQLException {
        try {
            return ensureEngine();
        } catch (Exception e) {
            throw new SQLException("存储后端不可用: " + e.getMessage(), e);
        }
    }

    /**
     * 仅归还池化连接；共享单连接后端不做任何处理。
     */
    private static void closeIfPooled(StorageEngine current, Connection conn) {
        if (conn == null || current.getProvider().sharesSingleConnection()) {
            return;
        }
        closeQuietly(conn);
    }

    private static void closeQuietly(Connection conn) {
        try {
            conn.close();
        } catch (SQLException e) {
            log.debug("归还连接失败: {}", e.getMessage());
        }
    }

    /**
     * 供存储包内部使用的引擎访问器。
     */
    public static StorageEngine engine() {
        return ensureEngine();
    }

    /**
     * 兼容保留：部分历史代码通过本方法持有 Statement 句柄。
     *
     * <p>该重载用于明确表达"需要自行管理 Statement"的调用意图。</p>
     */
    public static Statement createStatement() throws SQLException {
        StorageEngine current = requireEngine();
        return current.getProvider().getConnection().createStatement();
    }
}
