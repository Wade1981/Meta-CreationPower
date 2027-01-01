package com.elr.gateway.config;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.boot.context.properties.bind.Binder;
import org.springframework.boot.env.YamlPropertySourceLoader;
import org.springframework.core.env.PropertySource;
import org.springframework.core.env.StandardEnvironment;
import org.springframework.core.io.ClassPathResource;

import java.io.IOException;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 校验 {@code application.yml} 的语法合法性及存储配置绑定。
 *
 * <p>配置文件语法错误只在应用启动时才会暴露，代价高且难以在 CI 中拦住。
 * 本测试把「YAML 可解析 + 关键配置可绑定」提前到单元测试阶段。</p>
 *
 * <p>使用带 {@link StandardEnvironment} 的 Binder，以便正确解析
 * {@code ${ENV:default}} 形式的占位符——这点与真实启动行为一致。</p>
 */
class ApplicationYamlConfigTest {

    /**
     * 构造一个装配了 application.yml 的环境，用于绑定与取值校验。
     *
     * <p>YAML 源置于最前，避免宿主机同名系统属性/环境变量干扰断言。</p>
     */
    private StandardEnvironment loadEnvironment() throws IOException {
        YamlPropertySourceLoader loader = new YamlPropertySourceLoader();
        List<PropertySource<?>> sources = loader.load("application", new ClassPathResource("application.yml"));
        assertTrue(!sources.isEmpty(), "application.yml 应至少产出一个 PropertySource");

        StandardEnvironment environment = new StandardEnvironment();
        sources.forEach(environment.getPropertySources()::addFirst);
        return environment;
    }

    @Test
    @DisplayName("application.yml 应为合法 YAML")
    void shouldBeValidYaml() throws IOException {
        assertNotNull(loadEnvironment(), "配置文件应能被成功解析");
    }

    @Test
    @DisplayName("存储配置应能绑定到 StorageProperties")
    void shouldBindStorageProperties() throws IOException {
        StorageProperties properties = Binder.get(loadEnvironment())
                .bind("gateway.storage", StorageProperties.class)
                .get();

        assertEquals("sqlite", properties.getBackend(), "默认后端应为 sqlite");
        assertEquals("co-located", properties.getDeployment(), "默认部署形态应为 co-located");
        assertTrue(properties.isSqliteBackend(), "应识别为 SQLite 后端");

        // 路径必须与历史版本一致，否则升级后会出现"数据消失"
        assertEquals("data/elr-gateway_db.odb", properties.getSqlite().getPath());
        assertEquals("WAL", properties.getSqlite().getJournalMode());
        assertEquals(5000, properties.getSqlite().getBusyTimeoutMs());

        // 占位符应被正确解析为其默认值
        assertEquals("localhost", properties.getPostgres().getHost());
        assertEquals(5432, properties.getPostgres().getPort());
        assertEquals("elr_gateway", properties.getPostgres().getDatabase());
        assertEquals("org.postgresql.Driver", properties.getPostgres().getDriverClassName());
        assertEquals(20, properties.getPostgres().getPool().getMaxSize());
        assertEquals(5, properties.getPostgres().getPool().getMinIdle());
    }

    @Test
    @DisplayName("历史配置项应保持向后兼容")
    void shouldPreserveLegacyKeys() throws IOException {
        StandardEnvironment environment = loadEnvironment();
        Binder binder = Binder.get(environment);

        ElrGatewayProperties gateway = binder.bind("gateway", ElrGatewayProperties.class).get();
        assertNotNull(gateway, "gateway 配置应可绑定");

        assertEquals("memory", binder.bind("gateway.session.store-mode", String.class).get());
        assertEquals("memory", binder.bind("gateway.cluster.sync-mode", String.class).get());
        assertEquals("elr:gw:session:", environment.getProperty("gateway.session.key-prefix"),
                "会话前缀应被完整保留（含行尾冒号）");
    }
}
