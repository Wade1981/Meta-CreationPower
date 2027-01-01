package com.elr.gateway.config;

import com.elr.gateway.persistence.DatabaseManager;
import com.elr.gateway.persistence.StorageEngine;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.BeansException;
import org.springframework.beans.factory.BeanFactory;
import org.springframework.beans.factory.config.BeanFactoryPostProcessor;
import org.springframework.beans.factory.config.ConfigurableListableBeanFactory;
import org.springframework.boot.context.properties.bind.BindResult;
import org.springframework.boot.context.properties.bind.Binder;
import org.springframework.context.EnvironmentAware;
import org.springframework.core.Ordered;
import org.springframework.core.PriorityOrdered;
import org.springframework.core.env.Environment;
import org.springframework.stereotype.Component;

/**
 * 存储后端预装配。
 *
 * <p><b>为什么需要这一层</b>：项目中有多个 Bean 在自己的 {@code @PostConstruct} 里访问
 * {@link DatabaseManager}（{@code GatewayStartupConfig}、{@code DynamicRouteService}、
 * {@code LightweightServiceRegistry} 等），而它们的实例化时机不受控，可能早于
 * {@link StorageBackendConfig} 的 {@code @Bean} 方法。一旦提前触发，
 * {@code DatabaseManager} 的惰性兜底逻辑就会按默认配置建立 SQLite 连接——
 * 即使运维已把 {@code backend} 配置为 {@code postgres}，启动阶段仍会去创建并打开本地
 * SQLite 文件，既浪费又容易误导排障。</p>
 *
 * <p>{@link BeanFactoryPostProcessor} 在<b>所有普通 Bean 实例化之前</b>执行，
 * 因此在这里完成装配可从时序上彻底消除该问题，且无需给每个调用方挂 {@code @DependsOn}，
 * 后续新增的 Bean 也自动受益。</p>
 *
 * <p>注意：此处直接使用 {@link Binder} 从 {@link Environment} 绑定配置，
 * 而不依赖 {@code @ConfigurationProperties} 后置处理器——后者尚未就绪。</p>
 */
@Component
public class StorageBootstrap implements BeanFactoryPostProcessor, EnvironmentAware, PriorityOrdered {

    private static final Logger log = LoggerFactory.getLogger(StorageBootstrap.class);

    private Environment environment;

    @Override
    public void setEnvironment(Environment environment) {
        this.environment = environment;
    }

    @Override
    public int getOrder() {
        return Ordered.HIGHEST_PRECEDENCE;
    }

    @Override
    public void postProcessBeanFactory(ConfigurableListableBeanFactory beanFactory) throws BeansException {
        StorageProperties properties = bindProperties();

        log.info("存储后端预装配：backend={}, deployment={}", properties.getBackend(), properties.getDeployment());

        StorageEngine engine = StorageEngine.create(properties);
        engine.initialize();

        // 安装到门面，令此后所有 DatabaseManager 调用都命中正确后端
        DatabaseManager.install(engine);
        log.info("存储后端预装配完成：{}", engine.describe());
    }

    /**
     * 从 Environment 绑定 {@code gateway.storage.*}，占位符会被正确解析。
     */
    private StorageProperties bindProperties() {
        BindResult<StorageProperties> result = Binder.get(environment)
                .bind("gateway.storage", StorageProperties.class);
        return result.isBound() ? result.get() : new StorageProperties();
    }
}
