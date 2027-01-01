package com.elr.gateway.persistence.spi;

import com.elr.gateway.config.StorageProperties;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.List;
import java.util.Locale;

/**
 * SQLite 连接提供者：共享单连接 + 单写者闸门。
 *
 * <p>启动时会执行以下 PRAGMA，这些设置决定了 SQLite 的并发与安全边界：</p>
 * <ul>
 *   <li>{@code journal_mode=WAL} —— 读操作不再被写操作阻塞，是控制面可用的前提</li>
 *   <li>{@code busy_timeout} —— 写冲突时等待而非立刻抛 {@code SQLITE_BUSY}</li>
 *   <li>{@code synchronous} —— 默认 {@code NORMAL}，WAL 下兼顾安全与性能</li>
 *   <li>{@code foreign_keys} —— 默认开启，为后续引入外键做前置约束</li>
 * </ul>
 *
 * <p><b>网络文件系统校验</b>：SQLite 依赖文件锁保证一致性，而 NFS / SMB / CIFS 的锁语义
 * 不可靠，会导致数据静默损坏。因此启动时会检测并默认拒绝网络路径，需在配置中显式
 * {@code gateway.storage.allow-network-file-system=true} 才可放行。</p>
 */
public class SqliteConnectionProvider implements ConnectionProvider {

    private static final Logger log = LoggerFactory.getLogger(SqliteConnectionProvider.class);

    /** 常见网络文件系统类型，出现即判定为不安全的共享挂载。 */
    private static final List<String> NETWORK_FS_TYPES = List.of(
            "nfs", "nfs2", "nfs3", "nfs4", "cifs", "smbfs", "smb2", "sshfs", "fuse.sshfs", "9p", "afs");

    private final String dbPath;
    private final StorageProperties.SqliteConfig config;
    private final boolean allowNetworkFileSystem;
    private final WriteGate writeGate = WriteGate.exclusive("sqlite");

    private volatile Connection connection;

    public SqliteConnectionProvider(StorageProperties properties) {
        this.dbPath = properties.getSqlite().getPath();
        this.config = properties.getSqlite();
        this.allowNetworkFileSystem = properties.isAllowNetworkFileSystem();
    }

    @Override
    public Connection getConnection() throws SQLException {
        Connection local = connection;
        if (local != null && !local.isClosed()) {
            return local;
        }
        synchronized (this) {
            if (connection == null || connection.isClosed()) {
                connection = open();
            }
            return connection;
        }
    }

    /**
     * 建立连接并应用 PRAGMA。
     */
    private Connection open() throws SQLException {
        try {
            Class.forName("org.sqlite.JDBC");
        } catch (ClassNotFoundException e) {
            throw new SQLException("未找到 SQLite JDBC 驱动，请检查 org.xerial:sqlite-jdbc 依赖", e);
        }

        validateFileSystem();
        ensureParentDirectory();

        String url = jdbcUrl();
        Connection conn = DriverManager.getConnection(url);
        applyPragmas(conn);
        log.info("SQLite 连接已建立: {} (journal_mode={}, busy_timeout={}ms, synchronous={})",
                url, config.getJournalMode(), config.getBusyTimeoutMs(), config.getSynchronous());
        return conn;
    }

    /**
     * 应用连接级 PRAGMA。
     *
     * <p>注意：{@code journal_mode} 是持久化的库属性，只需设置一次；其余为连接级属性，
     * 每次建立连接都要重设。</p>
     */
    private void applyPragmas(Connection conn) {
        try (Statement st = conn.createStatement()) {
            if (config.getJournalMode() != null && !config.getJournalMode().isBlank()) {
                st.execute("PRAGMA journal_mode=" + config.getJournalMode());
            }
            st.execute("PRAGMA busy_timeout=" + Math.max(0, config.getBusyTimeoutMs()));
            if (config.getSynchronous() != null && !config.getSynchronous().isBlank()) {
                st.execute("PRAGMA synchronous=" + config.getSynchronous());
            }
            st.execute("PRAGMA foreign_keys=" + (config.isForeignKeys() ? "ON" : "OFF"));
        } catch (SQLException e) {
            // PRAGMA 失败不应阻断启动：降级为告警，服务仍可在默认模式下运行
            log.warn("应用 SQLite PRAGMA 失败，将以默认参数运行: {}", e.getMessage());
        }
    }

    /**
     * 校验数据库文件所在位置是否为本地文件系统。
     */
    private void validateFileSystem() {
        if (allowNetworkFileSystem) {
            log.warn("已显式放行网络文件系统（allow-network-file-system=true）。"
                    + "SQLite 在网络共享上存在数据损坏风险，请确认这是经过评估的决定。");
            return;
        }

        Path path = Paths.get(dbPath).toAbsolutePath().normalize();
        String raw = path.toString();

        // Windows UNC 路径，例如 \\server\share\db.odb
        if (raw.startsWith("\\\\") || raw.startsWith("//")) {
            throw new IllegalStateException(
                    "SQLite 数据库位于 UNC 网络路径，存在数据损坏风险: " + raw
                            + "。请改用本地磁盘，或显式设置 gateway.storage.allow-network-file-system=true。");
        }

        String fsType = detectMountFsType(path);
        if (fsType != null && NETWORK_FS_TYPES.contains(fsType.toLowerCase(Locale.ROOT))) {
            throw new IllegalStateException(
                    "SQLite 数据库位于网络文件系统（" + fsType + "）: " + raw
                            + "。SQLite 依赖文件锁，网络共享会导致锁失效与数据静默损坏。"
                            + "请改用本地磁盘，或显式设置 gateway.storage.allow-network-file-system=true。");
        }
    }

    /**
     * 通过 {@code /proc/mounts} 判断目标路径所属挂载的文件系统类型。
     *
     * <p>非 Linux 平台或读取失败时返回 {@code null}（不做判定，不阻断启动）。</p>
     */
    private String detectMountFsType(Path target) {
        Path mounts = Paths.get("/proc/mounts");
        if (!Files.isReadable(mounts)) {
            return null;
        }
        try {
            String best = null;
            String bestFsType = null;
            for (String line : Files.readAllLines(mounts, StandardCharsets.UTF_8)) {
                String[] parts = line.split("\\s+");
                if (parts.length < 3) {
                    continue;
                }
                String mountPoint = parts[1].replace("\\040", " ");
                if (target.startsWith(Paths.get(mountPoint))) {
                    // 取最长匹配的挂载点，才是最精确的那一层
                    if (best == null || mountPoint.length() > best.length()) {
                        best = mountPoint;
                        bestFsType = parts[2];
                    }
                }
            }
            return bestFsType;
        } catch (IOException e) {
            log.debug("读取 /proc/mounts 失败，跳过文件系统类型校验: {}", e.getMessage());
            return null;
        }
    }

    /**
     * 创建数据库文件的父目录。
     */
    private void ensureParentDirectory() {
        Path parent = Paths.get(dbPath).toAbsolutePath().getParent();
        if (parent == null || Files.exists(parent)) {
            return;
        }
        try {
            Files.createDirectories(parent);
            log.info("已创建数据库目录: {}", parent);
        } catch (IOException e) {
            throw new IllegalStateException("创建数据库目录失败: " + parent, e);
        }
    }

    @Override
    public boolean sharesSingleConnection() {
        return true;
    }

    @Override
    public WriteGate writeGate() {
        return writeGate;
    }

    @Override
    public boolean isHealthy() {
        try {
            Connection local = connection;
            return local != null && !local.isClosed();
        } catch (SQLException e) {
            return false;
        }
    }

    @Override
    public String describe() {
        return "sqlite(path=" + dbPath + ")";
    }

    @Override
    public String jdbcUrl() {
        return "jdbc:sqlite:" + dbPath;
    }

    @Override
    public void close() {
        Connection local = connection;
        if (local == null) {
            return;
        }
        try {
            if (!local.isClosed()) {
                local.close();
                log.info("SQLite 连接已关闭");
            }
        } catch (SQLException e) {
            log.error("关闭 SQLite 连接失败: {}", e.getMessage());
        } finally {
            connection = null;
        }
    }
}
