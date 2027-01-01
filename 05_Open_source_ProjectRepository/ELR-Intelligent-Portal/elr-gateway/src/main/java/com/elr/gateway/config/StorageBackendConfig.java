package com.elr.gateway.config;

import com.elr.gateway.persistence.DatabaseManager;
import com.elr.gateway.persistence.StorageEngine;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/**
 * 存储后端装配。
 *
 * <p>依据 {@link StorageProperties} 选择 SQLite 或 PostgreSQL，构建 {@link StorageEngine}
 * 并安装到 {@link DatabaseManager} 门面，使既有的静态调用点无需任何改动即可使用新后端。</p>
 *
 * <p>初始化失败会直接抛出，让应用启动失败。存储不可用却继续运行，
 * 只会把问题推迟到更难排查的运行期。</p>
 */
@Configuration
public class StorageBackendConfig {

    private static final Logger log = LoggerFactory.getLogger(StorageBackendConfig.class);

    private final StorageProperties properties;

    public StorageBackendConfig(StorageProperties properties) {
        this.properties = properties;
    }

    /**
     * 创建并初始化存储引擎。
     *
     * <p>{@code destroyMethod = "close"} 保证应用关闭时释放连接池 / 关闭 SQLite 连接。</p>
     */
    @Bean(destroyMethod = "close")
    public StorageEngine storageEngine() {
        // 正常情况下 StorageBootstrap 已在所有普通 Bean 实例化前完成预装配。
        // 这里复用同一实例，交由 Spring 管理其生命周期（destroyMethod="close"）。
        StorageEngine preInstalled = DatabaseManager.currentEngine();
        if (preInstalled != null) {
            log.info("复用已预装配的存储引擎：{}", preInstalled.describe());
            return preInstalled;
        }

        // 兜底：预装配未生效时（例如只加载了本配置的切片测试）按配置即时创建
        log.info("未检测到预装配引擎，按配置即时装配：backend={}, deployment={}",
                properties.getBackend(), properties.getDeployment());

        StorageEngine engine = StorageEngine.create(properties);
        engine.initialize();
        DatabaseManager.install(engine);
        return engine;
    }
}
