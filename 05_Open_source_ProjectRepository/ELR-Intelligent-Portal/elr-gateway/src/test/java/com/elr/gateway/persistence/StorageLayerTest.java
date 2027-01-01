package com.elr.gateway.persistence;

import com.elr.gateway.config.StorageProperties;
import com.elr.gateway.persistence.dialect.PostgresDialect;
import com.elr.gateway.persistence.dialect.SqlDialect;
import com.elr.gateway.persistence.dialect.SqliteDialect;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Path;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 存储层验证：建表完整性、初始化幂等性、门面 CRUD、双方言 DDL 差异。
 *
 * <p>全部测试使用临时目录下的 SQLite 文件，不会触碰工程内的
 * {@code data/elr-gateway_db.odb}。</p>
 */
class StorageLayerTest {

    /** 全部业务表。新增表时需同步维护，用于防止建表语句被误删。 */
    private static final List<String> EXPECTED_TABLES = List.of(
            "gateway_admin",
            "sync_record",
            "gateway_services",
            "gateway_clients",
            "gateway_client_routes",
            "gateway_routes",
            "gateway_api_keys",
            "gateway_role_types",
            "gateway_permission_granules",
            "gateway_environment",
            "gateway_sync_record",
            "gateway_health_history",
            "gateway_service_instances",
            "httpdns_domain_config",
            "httpdns_service_instance"
    );

    @TempDir
    Path tempDir;

    private StorageEngine engine;

    @BeforeEach
    void setUp() {
        engine = newEngine();
    }

    @AfterEach
    void tearDown() {
        if (engine != null) {
            engine.close();
        }
    }

    /**
     * 基于临时目录创建一个已初始化的 SQLite 引擎并安装到门面。
     */
    private StorageEngine newEngine() {
        StorageProperties properties = new StorageProperties();
        properties.setBackend(StorageProperties.Backend.SQLITE);
        properties.getSqlite().setPath(tempDir.resolve("elr-test_db.odb").toString());

        StorageEngine created = StorageEngine.create(properties);
        created.initialize();
        DatabaseManager.install(created);
        return created;
    }

    @Test
    @DisplayName("SQLite 建库后应存在全部业务表")
    void shouldCreateAllTables() throws SQLException {
        Connection conn = engine.getProvider().getConnection();

        for (String table : EXPECTED_TABLES) {
            assertTrue(engine.getSchemaManager().tableExists(conn, table), "缺少表: " + table);
        }
    }

    @Test
    @DisplayName("历史库增量补齐 creator 列")
    void shouldAddCreatorColumn() throws SQLException {
        Connection conn = engine.getProvider().getConnection();

        boolean found = false;
        try (Statement st = conn.createStatement();
             ResultSet rs = st.executeQuery("PRAGMA table_info(gateway_admin)")) {
            while (rs.next()) {
                if ("creator".equals(rs.getString("name"))) {
                    found = true;
                    break;
                }
            }
        }
        assertTrue(found, "gateway_admin 应包含 creator 列");
    }

    @Test
    @DisplayName("重复初始化不应重复播种数据")
    void shouldNotSeedTwice() throws SQLException {
        int first = count("gateway_sync_record");
        assertEquals(4, first, "首次初始化应写入 4 行同步记录");

        // 二次初始化模拟进程重启
        engine.getSchemaManager().ensureSchema(engine.getProvider().getConnection());

        assertEquals(4, count("gateway_sync_record"), "重复初始化不应产生重复数据");
        assertEquals(4, count("gateway_environment"), "环境配置表同样不应重复");
    }

    @Test
    @DisplayName("门面层应支持完整增删改查")
    void facadeShouldSupportCrud() throws SQLException {
        String serviceId = "svc-storage-test";

        int inserted = DatabaseManager.executeUpdate(
                "INSERT INTO gateway_services (service_id, service_name, service_url, service_port, status) "
                        + "VALUES (?, ?, ?, ?, ?)",
                serviceId, "存储层测试服务", "127.0.0.1:9090", 9090, 1);
        assertEquals(1, inserted, "插入应影响 1 行");

        try (ResultSet rs = DatabaseManager.executeQuery(
                "SELECT service_name, service_port FROM gateway_services WHERE service_id = ?", serviceId)) {
            assertTrue(rs.next(), "应能查询到刚插入的记录");
            assertEquals("存储层测试服务", rs.getString("service_name"));
            assertEquals(9090, rs.getInt("service_port"));
        }

        int updated = DatabaseManager.executeUpdate(
                "UPDATE gateway_services SET status = ? WHERE service_id = ?", 0, serviceId);
        assertEquals(1, updated, "更新应影响 1 行");

        int deleted = DatabaseManager.executeUpdate(
                "DELETE FROM gateway_services WHERE service_id = ?", serviceId);
        assertEquals(1, deleted, "删除应影响 1 行");

        try (ResultSet rs = DatabaseManager.executeQuery(
                "SELECT COUNT(*) AS c FROM gateway_services WHERE service_id = ?", serviceId)) {
            assertTrue(rs.next());
            assertEquals(0, rs.getInt("c"), "记录应已被删除");
        }
    }

    @Test
    @DisplayName("门面层应支持批处理")
    void facadeShouldSupportBatch() throws SQLException {
        DatabaseManager.executeBatch(
                "INSERT INTO gateway_services (service_id, service_name, service_url, service_port, status) "
                        + "VALUES (?, ?, ?, ?, ?)",
                new Object[][]{
                        {"svc-batch-1", "批量一", "127.0.0.1:9101", 9101, 1},
                        {"svc-batch-2", "批量二", "127.0.0.1:9102", 9102, 1}
                });

        assertEquals(2, count("gateway_services"), "批处理应写入 2 行");
    }

    @Test
    @DisplayName("健康检查应反映后端可用性")
    void shouldReportAvailability() {
        assertTrue(DatabaseManager.isAvailable(), "SQLite 后端应可用");
        assertTrue(engine.getProvider().isHealthy(), "provider 健康状态应为 true");
    }

    @Test
    @DisplayName("引擎应报告正确的后端描述")
    void shouldDescribeBackend() {
        assertTrue(DatabaseManager.describeStorage().startsWith("sqlite(path="),
                "描述应包含后端类型与路径，实际: " + DatabaseManager.describeStorage());
        assertEquals("sqlite", engine.getDialect().name());
    }

    @Test
    @DisplayName("SQLite 与 PostgreSQL 方言差异应正确")
    void dialectsShouldDifferAsExpected() {
        SqlDialect sqlite = new SqliteDialect();
        SqlDialect postgres = new PostgresDialect();

        String[] columns = {"env_key", "env_type"};
        String[][] rows = {{"'k'", "'t'"}};

        String sqliteInsert = sqlite.insertIgnore("gateway_environment", columns, rows);
        assertTrue(sqliteInsert.startsWith("INSERT OR IGNORE INTO"), "SQLite 应使用 INSERT OR IGNORE");
        assertFalse(sqliteInsert.contains("ON CONFLICT"), "SQLite 语句不应包含 ON CONFLICT");

        String postgresInsert = postgres.insertIgnore("gateway_environment", columns, rows);
        assertTrue(postgresInsert.startsWith("INSERT INTO"), "PostgreSQL 应使用标准 INSERT");
        assertTrue(postgresInsert.endsWith("ON CONFLICT DO NOTHING"), "PostgreSQL 应追加 ON CONFLICT");

        assertEquals("INTEGER PRIMARY KEY AUTOINCREMENT", sqlite.autoIncrementPk());
        assertEquals("BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY", postgres.autoIncrementPk());

        assertFalse(sqlite.supportsUpdateTimeTrigger());
        assertTrue(postgres.supportsUpdateTimeTrigger());
    }

    @Test
    @DisplayName("PostgreSQL 建表语句不应残留 SQLite 专有语法")
    void postgresDdlShouldBePortable() {
        SchemaManager postgresSchema = new SchemaManager(new PostgresDialect());
        List<String> statements = postgresSchema.createTableStatements();

        assertEquals(EXPECTED_TABLES.size(), statements.size(), "建表语句数量应与表数量一致");

        for (String ddl : statements) {
            assertFalse(ddl.contains("AUTOINCREMENT"),
                    "PostgreSQL DDL 不应包含 AUTOINCREMENT:\n" + ddl);
            assertTrue(ddl.contains("GENERATED BY DEFAULT AS IDENTITY"),
                    "PostgreSQL DDL 应使用 IDENTITY 自增:\n" + ddl);
        }
    }

    @Test
    @DisplayName("建表语句数量应与预期表数量一致")
    void shouldGenerateDdlForEveryTable() {
        SchemaManager sqliteSchema = new SchemaManager(new SqliteDialect());
        assertEquals(EXPECTED_TABLES.size(), sqliteSchema.createTableStatements().size());

        for (String ddl : sqliteSchema.createTableStatements()) {
            String lower = ddl.toLowerCase();
            assertTrue(lower.contains("create table if not exists"),
                    "建表语句必须幂等:\n" + ddl);
        }
    }

    @Test
    @DisplayName("网络文件系统路径应被拒绝")
    void shouldRejectUncPath() {
        StorageProperties properties = new StorageProperties();
        properties.setBackend(StorageProperties.Backend.SQLITE);
        properties.getSqlite().setPath("\\\\server\\share\\elr_db.odb");

        StorageEngine uncEngine = StorageEngine.create(properties);
        try {
            IllegalStateException error = org.junit.jupiter.api.Assertions.assertThrows(
                    IllegalStateException.class, uncEngine::initialize,
                    "UNC 路径应被拒绝");
            assertNotNull(error.getMessage());
        } finally {
            uncEngine.close();
        }
    }

    /**
     * 统计表行数。
     */
    private int count(String table) throws SQLException {
        try (ResultSet rs = DatabaseManager.executeQuery("SELECT COUNT(*) AS c FROM " + table)) {
            assertTrue(rs.next(), "计数查询应有结果");
            return rs.getInt("c");
        }
    }
}
