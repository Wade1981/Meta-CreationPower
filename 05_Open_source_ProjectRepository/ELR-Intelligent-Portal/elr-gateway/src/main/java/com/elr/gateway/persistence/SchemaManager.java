package com.elr.gateway.persistence;

import com.elr.gateway.persistence.dialect.SqlDialect;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.List;

/**
 * 表结构管理：建表、补列、索引、初始化数据。
 *
 * <p>本类承接了原先分散在 {@code DatabaseManager} 中的全部 DDL，并将其改为<b>方言无关</b>：
 * 所有语句由 {@link SqlDialect} 拼装，同一份代码可在 SQLite 与 PostgreSQL 上执行。</p>
 *
 * <p>标识符一律使用小写，兼容 PostgreSQL 默认的大小写折叠行为。</p>
 */
public class SchemaManager {

    private static final Logger log = LoggerFactory.getLogger(SchemaManager.class);

    private final SqlDialect dialect;

    public SchemaManager(SqlDialect dialect) {
        this.dialect = dialect;
    }

    /**
     * 确保表结构就绪。
     *
     * <p>幂等且可重复执行：建表 / 建索引均为 {@code IF NOT EXISTS}，补列前先做存在性判断，
     * 初始化数据只在目标表为空时写入。</p>
     *
     * @return {@code true} 表示本次执行完成了全新建库（此前不存在 {@code gateway_admin}）
     */
    public boolean ensureSchema(Connection conn) throws SQLException {
        boolean fresh = !tableExists(conn, "gateway_admin");

        try (Statement st = conn.createStatement()) {
            for (String ddl : createTableStatements()) {
                st.execute(ddl);
            }
            for (String ddl : indexStatements()) {
                st.execute(ddl);
            }
        }

        addMissingColumns(conn);
        migrateLegacyColumns(conn);
        backfillAdminCreators(conn);

        // 初始化数据仅在空表时写入。
        // 历史实现使用 INSERT OR IGNORE，但 gateway_sync_record 除自增主键外没有任何唯一约束，
        // 导致每次启动都会重复插入 4 行；改为「空表才播种」以消除该数据膨胀。
        seedIfEmpty(conn, "gateway_environment", seedEnvironmentRows());
        seedIfEmpty(conn, "gateway_sync_record", seedSyncRecordRows());

        log.info("表结构检查完成（方言={}，{}）",
                dialect.name(), fresh ? "本次为全新建库" : "已有库，仅做增量补齐");
        return fresh;
    }

    /**
     * 判断表是否存在。
     */
    public boolean tableExists(Connection conn, String table) {
        try (Statement st = conn.createStatement();
             ResultSet rs = st.executeQuery(dialect.tableExistsSql(table))) {
            return rs.next();
        } catch (SQLException e) {
            log.debug("判断表 {} 是否存在时出错，按不存在处理: {}", table, e.getMessage());
            return false;
        }
    }

    // ------------------------------------------------------------------
    // 建表
    // ------------------------------------------------------------------

    /**
     * 全部建表语句。列类型均选用两种后端通吃的写法。
     */
    List<String> createTableStatements() {
        String pk = dialect.autoIncrementPk();
        String ts = dialect.currentTimestamp();
        List<String> list = new ArrayList<>();

        list.add("""
                CREATE TABLE IF NOT EXISTS gateway_admin (
                    id %s,
                    username TEXT UNIQUE NOT NULL,
                    password TEXT NOT NULL,
                    token TEXT,
                    secret_key TEXT NOT NULL,
                    role TEXT NOT NULL,
                    permissions TEXT,
                    enabled INTEGER DEFAULT 1,
                    creator TEXT,
                    create_time TIMESTAMP DEFAULT %s,
                    update_time TIMESTAMP DEFAULT %s,
                    last_login_time TIMESTAMP
                )""".formatted(pk, ts, ts));

        list.add("""
                CREATE TABLE IF NOT EXISTS sync_record (
                    id %s,
                    sync_type TEXT NOT NULL,
                    data_type TEXT NOT NULL,
                    data_id TEXT,
                    sync_data TEXT NOT NULL,
                    sync_status TEXT DEFAULT 'PENDING',
                    secret_key TEXT NOT NULL,
                    create_time TIMESTAMP DEFAULT %s,
                    sync_time TIMESTAMP
                )""".formatted(pk, ts));

        list.add("""
                CREATE TABLE IF NOT EXISTS gateway_services (
                    id %s,
                    service_id TEXT UNIQUE NOT NULL,
                    service_name TEXT NOT NULL,
                    service_desc TEXT,
                    service_url TEXT NOT NULL,
                    service_port INTEGER NOT NULL,
                    protocol TEXT DEFAULT 'http',
                    status TEXT DEFAULT 'REGISTERED',
                    create_time TIMESTAMP DEFAULT %s,
                    update_time TIMESTAMP DEFAULT %s
                )""".formatted(pk, ts, ts));

        list.add("""
                CREATE TABLE IF NOT EXISTS gateway_clients (
                    id %s,
                    client_id TEXT UNIQUE NOT NULL,
                    client_name TEXT NOT NULL,
                    client_desc TEXT,
                    client_type TEXT DEFAULT 'miniprogram',
                    service_id TEXT NOT NULL,
                    access_token TEXT NOT NULL,
                    token_expiry INTEGER DEFAULT 7,
                    status INTEGER DEFAULT 1,
                    create_time TIMESTAMP DEFAULT %s,
                    update_time TIMESTAMP DEFAULT %s
                )""".formatted(pk, ts, ts));

        list.add("""
                CREATE TABLE IF NOT EXISTS gateway_client_routes (
                    id %s,
                    client_id TEXT NOT NULL,
                    route_id TEXT NOT NULL,
                    allowed_methods TEXT DEFAULT '*',
                    access_level TEXT DEFAULT 'READ',
                    create_time TIMESTAMP DEFAULT %s
                )""".formatted(pk, ts));

        list.add("""
                CREATE TABLE IF NOT EXISTS gateway_routes (
                    id %s,
                    route_id TEXT UNIQUE NOT NULL,
                    route_name TEXT NOT NULL,
                    service_name TEXT NOT NULL,
                    service_host TEXT NOT NULL,
                    service_port INTEGER NOT NULL,
                    service_path TEXT,
                    service_url TEXT,
                    protocol TEXT DEFAULT 'http',
                    load_balancer TEXT,
                    path_pattern TEXT NOT NULL,
                    method_pattern TEXT DEFAULT '*',
                    headers_pattern TEXT,
                    filters TEXT,
                    predicates TEXT,
                    require_auth INTEGER DEFAULT 1,
                    rate_limit INTEGER DEFAULT 0,
                    whitelist INTEGER DEFAULT 0,
                    status INTEGER DEFAULT 1,
                    priority INTEGER DEFAULT 100,
                    description TEXT,
                    metadata TEXT,
                    version INTEGER DEFAULT 1,
                    created_at TIMESTAMP DEFAULT %s,
                    updated_at TIMESTAMP DEFAULT %s,
                    created_by TEXT,
                    updated_by TEXT,
                    deleted INTEGER DEFAULT 0
                )""".formatted(pk, ts, ts));

        list.add("""
                CREATE TABLE IF NOT EXISTS gateway_api_keys (
                    id %s,
                    key_id TEXT UNIQUE NOT NULL,
                    key_secret TEXT NOT NULL,
                    key_name TEXT NOT NULL,
                    service_name TEXT,
                    client_type TEXT DEFAULT 'miniprogram',
                    permissions TEXT,
                    ip_whitelist TEXT,
                    rate_limit INTEGER DEFAULT 100,
                    status INTEGER DEFAULT 1,
                    expires_at TIMESTAMP,
                    created_at TIMESTAMP DEFAULT %s,
                    updated_at TIMESTAMP DEFAULT %s,
                    last_used_at TIMESTAMP,
                    use_count INTEGER DEFAULT 0
                )""".formatted(pk, ts, ts));

        list.add("""
                CREATE TABLE IF NOT EXISTS gateway_role_types (
                    id %s,
                    role_code TEXT UNIQUE NOT NULL,
                    role_name TEXT NOT NULL,
                    min_count INTEGER DEFAULT 0,
                    max_count INTEGER DEFAULT 999,
                    description TEXT,
                    permissions TEXT NOT NULL,
                    status INTEGER DEFAULT 1,
                    create_time TIMESTAMP DEFAULT %s,
                    update_time TIMESTAMP DEFAULT %s
                )""".formatted(pk, ts, ts));

        list.add("""
                CREATE TABLE IF NOT EXISTS gateway_permission_granules (
                    id %s,
                    permission_code TEXT UNIQUE NOT NULL,
                    permission_name TEXT NOT NULL,
                    module TEXT NOT NULL,
                    operation TEXT NOT NULL,
                    description TEXT,
                    parent_code TEXT,
                    level INTEGER DEFAULT 1,
                    status INTEGER DEFAULT 1,
                    create_time TIMESTAMP DEFAULT %s,
                    update_time TIMESTAMP DEFAULT %s
                )""".formatted(pk, ts, ts));

        list.add("""
                CREATE TABLE IF NOT EXISTS gateway_environment (
                    id %s,
                    env_key TEXT UNIQUE NOT NULL,
                    env_value TEXT,
                    env_type TEXT NOT NULL,
                    status INTEGER DEFAULT 0,
                    available INTEGER DEFAULT 0,
                    health_score INTEGER DEFAULT 0,
                    last_check_time TIMESTAMP,
                    last_error TEXT,
                    metadata TEXT,
                    create_time TIMESTAMP DEFAULT %s,
                    update_time TIMESTAMP DEFAULT %s
                )""".formatted(pk, ts, ts));

        list.add("""
                CREATE TABLE IF NOT EXISTS gateway_sync_record (
                    id %s,
                    sync_type TEXT NOT NULL,
                    data_type TEXT NOT NULL,
                    sync_direction TEXT NOT NULL,
                    sync_status TEXT DEFAULT 'pending',
                    sync_count INTEGER DEFAULT 0,
                    last_sync_time TIMESTAMP,
                    next_sync_time TIMESTAMP,
                    sync_config TEXT,
                    error_message TEXT,
                    created_by TEXT,
                    create_time TIMESTAMP DEFAULT %s,
                    update_time TIMESTAMP DEFAULT %s
                )""".formatted(pk, ts, ts));

        list.add("""
                CREATE TABLE IF NOT EXISTS gateway_health_history (
                    id %s,
                    check_type TEXT NOT NULL,
                    check_item TEXT NOT NULL,
                    check_result TEXT NOT NULL,
                    check_details TEXT,
                    check_duration INTEGER,
                    error_message TEXT,
                    check_time TIMESTAMP DEFAULT %s
                )""".formatted(pk, ts));

        list.add("""
                CREATE TABLE IF NOT EXISTS gateway_service_instances (
                    id %s,
                    service_id TEXT NOT NULL,
                    service_name TEXT NOT NULL,
                    instance_id TEXT NOT NULL,
                    ip TEXT NOT NULL,
                    port INTEGER NOT NULL,
                    health_check_url TEXT DEFAULT NULL,
                    max_access_count INTEGER DEFAULT 1000,
                    concurrency INTEGER DEFAULT 100,
                    status TEXT NOT NULL DEFAULT 'REGISTERED',
                    operation_type TEXT NOT NULL,
                    operation_time TIMESTAMP DEFAULT %s,
                    operation_by TEXT DEFAULT NULL,
                    metadata TEXT DEFAULT NULL
                )""".formatted(pk, ts));

        list.add("""
                CREATE TABLE IF NOT EXISTS httpdns_domain_config (
                    id %s,
                    domain VARCHAR(255) NOT NULL UNIQUE,
                    service_name VARCHAR(100) NOT NULL,
                    service_id VARCHAR(100) NOT NULL,
                    route_pattern VARCHAR(500),
                    health_check_url VARCHAR(500),
                    health_check_interval INTEGER DEFAULT 30,
                    dns_servers VARCHAR(500),
                    ttl INTEGER DEFAULT 300,
                    load_balance_strategy VARCHAR(50) DEFAULT 'ROUND_ROBIN',
                    status INTEGER DEFAULT 1,
                    created_at TIMESTAMP DEFAULT %s,
                    updated_at TIMESTAMP DEFAULT %s,
                    created_by VARCHAR(100),
                    updated_by VARCHAR(100),
                    deleted INTEGER DEFAULT 0
                )""".formatted(pk, ts, ts));

        list.add("""
                CREATE TABLE IF NOT EXISTS httpdns_service_instance (
                    id %s,
                    domain_id INTEGER NOT NULL,
                    service_name VARCHAR(100) NOT NULL,
                    instance_id VARCHAR(100) NOT NULL UNIQUE,
                    ip VARCHAR(50) NOT NULL,
                    port INTEGER NOT NULL,
                    weight INTEGER DEFAULT 100,
                    status VARCHAR(20) DEFAULT 'HEALTHY',
                    last_health_check TIMESTAMP,
                    last_health_check_response INTEGER,
                    metadata TEXT,
                    created_at TIMESTAMP DEFAULT %s,
                    updated_at TIMESTAMP DEFAULT %s
                )""".formatted(pk, ts, ts));

        return list;
    }

    /**
     * 全部索引语句。
     */
    List<String> indexStatements() {
        return List.of(
                "CREATE INDEX IF NOT EXISTS idx_service_instances_service_id ON gateway_service_instances(service_id)",
                "CREATE INDEX IF NOT EXISTS idx_service_instances_instance_id ON gateway_service_instances(instance_id)",
                "CREATE INDEX IF NOT EXISTS idx_httpdns_domain ON httpdns_domain_config(domain)",
                "CREATE INDEX IF NOT EXISTS idx_httpdns_service_id ON httpdns_domain_config(service_id)",
                "CREATE INDEX IF NOT EXISTS idx_httpdns_instance_domain ON httpdns_service_instance(domain_id)",
                "CREATE INDEX IF NOT EXISTS idx_httpdns_instance_service ON httpdns_service_instance(service_name)",
                "CREATE INDEX IF NOT EXISTS idx_httpdns_instance_status ON httpdns_service_instance(status)"
        );
    }

    // ------------------------------------------------------------------
    // 增量补列与数据修补
    // ------------------------------------------------------------------

    /**
     * 补齐历史库缺失的列。
     *
     * <p>新建库时这些列已包含在 CREATE 语句中，此处仅对旧库生效。</p>
     */
    private void addMissingColumns(Connection conn) throws SQLException {
        addColumnIfAbsent(conn, "gateway_admin", "creator", "TEXT");
    }

    /**
     * 迁移历史 schema 中的不一致列类型。
     *
     * <p>旧版本将 {@code gateway_services.status} 声明为 {@code INTEGER DEFAULT 1}，
     * 但业务代码一直使用字符串状态（{@code REGISTERED/RUNNING/STOPPED/UNREGISTERED}）。
     * SQLite 动态类型下该问题被掩盖；PostgreSQL 强类型下会直接拒绝插入。</p>
     */
    private void migrateLegacyColumns(Connection conn) throws SQLException {
        if (!tableExists(conn, "gateway_services")) {
            return;
        }
        String product = conn.getMetaData().getDatabaseProductName();
        if (!product.contains("PostgreSQL")) {
            return;
        }
        try (Statement st = conn.createStatement();
             ResultSet rs = conn.getMetaData().getColumns(null, null, "gateway_services", "status")) {
            if (rs.next()) {
                int dataType = rs.getInt("DATA_TYPE");
                if (dataType == java.sql.Types.INTEGER) {
                    st.executeUpdate("ALTER TABLE gateway_services ALTER COLUMN status TYPE TEXT USING status::TEXT");
                    log.info("历史 schema 迁移：gateway_services.status INTEGER -> TEXT");
                }
            }
        }
    }

    /**
     * 若目标列不存在则新增。
     */
    private void addColumnIfAbsent(Connection conn, String table, String column, String type)
            throws SQLException {
        if (columnExists(conn, table, column)) {
            return;
        }
        try (Statement st = conn.createStatement()) {
            st.execute("ALTER TABLE " + table + " ADD COLUMN " + column + " " + type);
            log.info("已为表 {} 补齐列 {} {}", table, column, type);
        }
    }

    /**
     * 判断列是否存在。
     *
     * <p>采用「零行探测」而非 {@code DatabaseMetaData}：各驱动对表名/列名大小写与
     * 模式匹配的处理差异较大，而 {@code SELECT col FROM tbl WHERE 1=0} 的语义在所有
     * 后端完全一致——能执行说明列存在，抛异常说明列缺失。</p>
     */
    private boolean columnExists(Connection conn, String table, String column) {
        try (Statement st = conn.createStatement();
             ResultSet rs = st.executeQuery("SELECT " + column + " FROM " + table + " WHERE 1 = 0")) {
            return true;
        } catch (SQLException e) {
            return false;
        }
    }

    /**
     * 补齐管理员账号的创建者归属。仅对 creator 为空的记录生效，不会覆盖已有值。
     */
    private void backfillAdminCreators(Connection conn) {
        update(conn, "UPDATE gateway_admin SET creator = 'system' "
                + "WHERE username = 'admin' AND (creator IS NULL OR creator = '')");
        update(conn, "UPDATE gateway_admin SET creator = 'admin' "
                + "WHERE username = 'x54sir' AND (creator IS NULL OR creator = '')");
        update(conn, "UPDATE gateway_admin SET creator = 'x54sir' "
                + "WHERE username IN ('x54sirtest', 'x54sirtest12') AND (creator IS NULL OR creator = '')");
    }

    private void update(Connection conn, String sql) {
        try (Statement st = conn.createStatement()) {
            st.executeUpdate(sql);
        } catch (SQLException e) {
            log.warn("执行数据修补失败（不影响启动）: {} -> {}", sql, e.getMessage());
        }
    }

    // ------------------------------------------------------------------
    // 初始化数据
    // ------------------------------------------------------------------

    /**
     * 目标表为空时才写入初始化数据。
     *
     * @return {@code true} 表示本次执行了写入
     */
    private boolean seedIfEmpty(Connection conn, String table, String[][] rows) throws SQLException {
        if (!tableExists(conn, table)) {
            return false;
        }
        if (count(conn, table) > 0) {
            return false;
        }
        String sql = dialect.insertIgnore(table, seedColumns(table), rows);
        try (Statement st = conn.createStatement()) {
            int affected = st.executeUpdate(sql);
            log.info("初始化 {} 数据 {} 行", table, affected);
            return affected > 0;
        }
    }

    private long count(Connection conn, String table) throws SQLException {
        try (Statement st = conn.createStatement();
             ResultSet rs = st.executeQuery("SELECT COUNT(*) FROM " + table)) {
            return rs.next() ? rs.getLong(1) : 0L;
        }
    }

    private String[] seedColumns(String table) {
        return switch (table) {
            case "gateway_environment" ->
                    new String[]{"env_key", "env_value", "env_type", "status", "available", "health_score"};
            case "gateway_sync_record" ->
                    new String[]{"sync_type", "data_type", "sync_direction", "sync_status"};
            default -> throw new IllegalArgumentException("未定义初始化列: " + table);
        };
    }

    private String[][] seedEnvironmentRows() {
        return new String[][]{
                {"'remote_db_primary'", "'jdbc:mysql://localhost:3306/elr_gateway'", "'remote_db'", "0", "0", "0"},
                {"'local_db_primary'", "'data/elr-gateway_db.odb'", "'local_db'", "1", "1", "100"},
                {"'service_instance_file'", "'config/gateway-service-instances.json'", "'service_instance'", "1", "1", "100"},
                {"'route_config_file'", "'config/gateway-routes.json'", "'route'", "1", "1", "100"}
        };
    }

    private String[][] seedSyncRecordRows() {
        return new String[][]{
                {"'full'", "'service'", "'local_to_remote'", "'pending'"},
                {"'full'", "'admin'", "'local_to_remote'", "'pending'"},
                {"'full'", "'route'", "'local_to_remote'", "'pending'"},
                {"'full'", "'service_instance'", "'local_to_remote'", "'pending'"}
        };
    }
}
