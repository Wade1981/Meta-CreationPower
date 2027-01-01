package com.elr.gateway.persistence;

import com.elr.gateway.config.StorageProperties;
import com.elr.gateway.entity.ServiceInstance;
import com.elr.gateway.service.LightweightServiceRegistry;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfSystemProperty;

import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * PostgreSQL 后端集成测试（需要真实 PG 实例）。
 *
 * <p><b>如何运行</b>：默认跳过，需显式开启并注入凭据（沿用家族约定）：</p>
 * <pre>
 * set DB_USERNAME=postgres
 * set DB_PASSWORD=******
 * mvn test -Delr.pg.it=true -Dtest=PostgresBackendIT
 * </pre>
 *
 * <p><b>安全约束</b>：库名硬编码为 {@code elr_gateway_test}，并在每个用例前
 * {@code DROP TABLE ... CASCADE} 清空。这意味着它<b>永远不会</b>写入业务库，
 * 代价是每次运行都会重建该库的表。</p>
 *
 * <p><b>连接池上限刻意压到 3</b>：连接泄漏是本项目切换 PG 时最大的隐藏风险
 * （历史代码存在"只关 Statement 不关连接"的写法）。把上限调到 3 后，
 * 任何一处未归还都会在第 4 次操作立刻暴露，而不是等到生产环境连接耗尽。</p>
 */
@EnabledIfSystemProperty(named = "elr.pg.it", matches = "true")
class PostgresBackendIT {

    /** 测试专用库。绝不指向业务库。 */
    private static final String TEST_DATABASE = "elr_gateway_test";

    /** 刻意压小的连接池上限，用于放大连接泄漏问题。 */
    private static final int TEST_POOL_SIZE = 3;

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

    private StorageEngine engine;

    @BeforeEach
    void setUp() throws SQLException {
        engine = newEngine();
        DatabaseManager.install(engine);
        dropAllTables();
    }

    @AfterEach
    void tearDown() {
        if (engine != null) {
            engine.close();
        }
    }

    /**
     * 构造指向测试库的 PG 引擎。凭据来自环境变量，库名强制覆盖为测试库。
     */
    private StorageEngine newEngine() {
        StorageProperties properties = new StorageProperties();
        properties.setBackend(StorageProperties.Backend.POSTGRES);
        properties.setDeployment("standalone");

        StorageProperties.PostgresConfig pg = properties.getPostgres();
        pg.setHost(env("DB_HOST", "localhost"));
        pg.setPort(Integer.parseInt(env("DB_PORT", "5432")));
        pg.setUsername(env("DB_USERNAME", "postgres"));
        pg.setPassword(env("DB_PASSWORD", ""));
        // 硬编码测试库，杜绝误连业务库的可能
        pg.setDatabase(TEST_DATABASE);

        pg.getPool().setMaxSize(TEST_POOL_SIZE);
        pg.getPool().setMinIdle(1);
        pg.getPool().setConnectionTimeoutMs(3000);

        return StorageEngine.create(properties);
    }

    private static String env(String key, String defaultValue) {
        String value = System.getenv(key);
        return (value == null || value.isBlank()) ? defaultValue : value.trim();
    }

    /**
     * 清空当前 schema 下的全部表，让每个用例都从"真正的空库"出发。
     */
    private void dropAllTables() throws SQLException {
        List<String> tables = new ArrayList<>();
        // 先收集再删除：不能在遍历 ResultSet 的同时用同一个 Statement 执行 DDL
        try (Connection conn = engine.getProvider().getConnection();
             Statement st = conn.createStatement();
             ResultSet rs = st.executeQuery(
                     "SELECT tablename FROM pg_tables WHERE schemaname = current_schema()")) {
            while (rs.next()) {
                tables.add(rs.getString("tablename"));
            }
        }
        if (tables.isEmpty()) {
            return;
        }
        try (Connection conn = engine.getProvider().getConnection();
             Statement st = conn.createStatement()) {
            for (String table : tables) {
                st.execute("DROP TABLE IF EXISTS " + table + " CASCADE");
            }
        }
    }

    private int count(String table) throws SQLException {
        try (ResultSet rs = DatabaseManager.executeQuery("SELECT COUNT(*) AS c FROM " + table)) {
            assertTrue(rs.next(), "计数查询应返回一行");
            return rs.getInt("c");
        }
    }

    private boolean tableExists(String table) throws SQLException {
        try (Connection conn = engine.getProvider().getConnection()) {
            return engine.getSchemaManager().tableExists(conn, table);
        }
    }

    // ------------------------------------------------------------------
    // 建表
    // ------------------------------------------------------------------

    @Test
    @DisplayName("空库应自动建齐全部业务表")
    void shouldCreateAllTablesOnEmptyDatabase() throws SQLException {
        assertFalse(tableExists("gateway_admin"), "前置条件：初始化前库应为空");

        engine.initialize();

        for (String table : EXPECTED_TABLES) {
            assertTrue(tableExists(table), "缺少表: " + table);
        }
    }

    @Test
    @DisplayName("自增主键应使用 IDENTITY 且能正常生成")
    void shouldUseIdentityPrimaryKey() throws SQLException {
        engine.initialize();

        try (Connection conn = engine.getProvider().getConnection();
             Statement st = conn.createStatement();
             ResultSet rs = st.executeQuery(
                     "SELECT is_identity, data_type FROM information_schema.columns "
                             + "WHERE table_schema = current_schema() AND table_name = 'gateway_admin' "
                             + "AND column_name = 'id'")) {
            assertTrue(rs.next(), "应能查到 id 列定义");
            assertEquals("YES", rs.getString("is_identity"), "id 应为 IDENTITY 列（等价于 AUTOINCREMENT）");
            assertEquals("bigint", rs.getString("data_type"), "id 应为 bigint");
        }

        // 不指定 id 插入，验证序列自动生成
        DatabaseManager.executeUpdate(
                "INSERT INTO gateway_admin (username, password, secret_key, role) VALUES (?, ?, ?, ?)",
                "pg_identity_probe", "pwd", "sk", "admin");

        try (ResultSet rs = DatabaseManager.executeQuery(
                "SELECT id FROM gateway_admin WHERE username = ?", "pg_identity_probe")) {
            assertTrue(rs.next(), "应能查到刚插入的记录");
            assertTrue(rs.getLong("id") > 0, "自增主键应生成正整数");
        }
    }

    @Test
    @DisplayName("重复初始化应幂等，不重复播种")
    void shouldBeIdempotent() throws SQLException {
        engine.initialize();
        int firstSync = count("gateway_sync_record");
        int firstEnv = count("gateway_environment");
        assertEquals(4, firstSync, "首次初始化应写入 4 行同步记录");
        assertEquals(4, firstEnv, "首次初始化应写入 4 行环境配置");

        // 第二次初始化等价于进程重启
        boolean fresh = engine.getSchemaManager().ensureSchema(engine.getProvider().getConnection());

        assertFalse(fresh, "二次初始化不应被判定为全新建库");
        assertEquals(firstSync, count("gateway_sync_record"), "同步记录不应重复播种");
        assertEquals(firstEnv, count("gateway_environment"), "环境配置不应重复播种");
    }

    @Test
    @DisplayName("门面层 CRUD 与批处理应正常")
    void facadeShouldSupportCrudAndBatch() throws SQLException {
        engine.initialize();

        String serviceId = "svc-pg-it";
        DatabaseManager.executeUpdate(
                "INSERT INTO gateway_services (service_id, service_name, service_url, service_port, status) "
                        + "VALUES (?, ?, ?, ?, ?)",
                serviceId, "PG 联调服务", "127.0.0.1:9090", 9090, 1);

        try (ResultSet rs = DatabaseManager.executeQuery(
                "SELECT service_name, service_port FROM gateway_services WHERE service_id = ?", serviceId)) {
            assertTrue(rs.next(), "应能查询到刚插入的记录");
            assertEquals("PG 联调服务", rs.getString("service_name"), "中文应正确往返");
            assertEquals(9090, rs.getInt("service_port"));
        }

        DatabaseManager.executeUpdate(
                "UPDATE gateway_services SET status = ? WHERE service_id = ?", 0, serviceId);

        DatabaseManager.executeBatch(
                "INSERT INTO gateway_services (service_id, service_name, service_url, service_port, status) "
                        + "VALUES (?, ?, ?, ?, ?)",
                new Object[][]{
                        {"svc-pg-b1", "批量一", "127.0.0.1:9101", 9101, 1},
                        {"svc-pg-b2", "批量二", "127.0.0.1:9102", 9102, 1}
                });

        assertEquals(3, count("gateway_services"), "应有 1 条更新 + 2 条批处理记录");

        DatabaseManager.executeUpdate("DELETE FROM gateway_services WHERE service_id = ?", serviceId);
        assertEquals(2, count("gateway_services"));
    }

    @Test
    @DisplayName("查询结果应为离线行集，连接已提前归还")
    void queryShouldReturnDisconnectedRowSet() throws SQLException {
        engine.initialize();
        engine.getSchemaManager().ensureSchema(engine.getProvider().getConnection());

        try (ResultSet rs = DatabaseManager.executeQuery("SELECT COUNT(*) AS c FROM gateway_environment")) {
            // 方法已返回、连接已归还，此处仍能读取——证明是离线 CachedRowSet 而非挂在连接上的游标
            assertTrue(rs.next());
            assertEquals(4, rs.getInt("c"));
        }
    }

    @Test
    @DisplayName("查询不应泄漏连接（池上限 3 时连续 30 次查询仍应成功）")
    void repeatedQueriesShouldNotLeakConnections() throws SQLException {
        engine.initialize();

        // 若存在任何一处未归还，第 4 次就会因池耗尽而超时失败
        for (int i = 0; i < 30; i++) {
            try (ResultSet rs = DatabaseManager.executeQuery("SELECT ? AS n", i)) {
                assertTrue(rs.next());
                assertEquals(i, rs.getInt("n"));
            }
        }
    }

    @Test
    @DisplayName("写操作不应泄漏连接（池上限 3 时连续 30 次写仍应成功）")
    void repeatedWritesShouldNotLeakConnections() throws SQLException {
        engine.initialize();

        for (int i = 0; i < 30; i++) {
            DatabaseManager.executeUpdate(
                    "INSERT INTO gateway_health_history (check_type, check_item, check_result) VALUES (?, ?, ?)",
                    "pool_probe", "item_" + i, "ok");
        }

        assertEquals(30, count("gateway_health_history"));
    }

    @Test
    @DisplayName("裸连接被关闭时应归还连接池，而非真正断连")
    void rawConnectionCloseShouldReturnToPool() throws SQLException {
        engine.initialize();

        // 借出并关闭 10 次（池上限仅 3）。若 close() 未归还，第 4 次就会超时。
        for (int i = 0; i < 10; i++) {
            try (Connection conn = engine.getProvider().getConnection()) {
                assertNotNull(conn);
                assertTrue(conn.isValid(2), "连接应可用");
            }
        }
    }

    @Test
    @DisplayName("PostgreSQL 保留字列名应可正常读写")
    void reservedWordColumnsShouldWork() throws SQLException {
        engine.initialize();

        // module / operation / level 均为易踩坑的列名，需实际插入验证
        DatabaseManager.executeUpdate(
                "INSERT INTO gateway_permission_granules "
                        + "(permission_code, permission_name, module, operation, level, status) "
                        + "VALUES (?, ?, ?, ?, ?, ?)",
                "route:read", "路由读取", "route", "read", 1, 1);

        DatabaseManager.executeUpdate(
                "INSERT INTO gateway_role_types (role_code, role_name, permissions, status) VALUES (?, ?, ?, ?)",
                "OPS", "运维角色", "route:read", 1);

        try (ResultSet rs = DatabaseManager.executeQuery(
                "SELECT module, operation, level FROM gateway_permission_granules WHERE permission_code = ?",
                "route:read")) {
            assertTrue(rs.next());
            assertEquals("route", rs.getString("module"));
            assertEquals("read", rs.getString("operation"));
            assertEquals(1, rs.getInt("level"));
        }
    }

    @Test
    @DisplayName("健康检查应反映后端可用性")
    void shouldReportHealthy() throws SQLException {
        engine.initialize();

        assertTrue(engine.getProvider().isHealthy(), "PG 连接池应健康");
        assertTrue(DatabaseManager.isAvailable(), "门面层应报告可用");
        assertTrue(DatabaseManager.describeStorage().startsWith("postgres(host="), 
                "描述应标明后端类型，实际: " + DatabaseManager.describeStorage());
    }

    @Test
    @DisplayName("服务注册/注销路径不应泄漏连接（覆盖历史裸连接调用点）")
    void serviceRegistryPathShouldNotLeakConnections() throws SQLException {
        engine.initialize();

        LightweightServiceRegistry registry = new LightweightServiceRegistry();

        // 连续 10 次注册 + 注销，每次都会触发 gateway_services 的 upsert / status 更新
        for (int i = 0; i < 10; i++) {
            ServiceInstance instance = new ServiceInstance();
            instance.setServiceId("svc-pg-registry-" + i);
            instance.setServiceName("PG Registry Probe " + i);
            instance.setIp("127.0.0.1");
            instance.setPort(9000 + i);
            registry.register(instance);
            registry.unregister(instance.getServiceId(), instance.getServiceName());
        }

        assertEquals(10, count("gateway_services"), "10 次注册应留下 10 条服务记录");
    }
}
