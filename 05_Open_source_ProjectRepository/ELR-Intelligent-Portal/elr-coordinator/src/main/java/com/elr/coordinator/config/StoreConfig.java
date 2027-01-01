package com.elr.coordinator.config;

import com.elr.coordinator.store.CoordinatorStore;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/**
 * 存储引擎装配。
 *
 * <p>{@link CoordinatorStore} 是纯内存实现，刻意不依赖 Spring 容器，
 * 便于单元测试直接构造；此处只做 Bean 注册。</p>
 */
@Configuration
public class StoreConfig {

    @Bean
    public CoordinatorStore coordinatorStore() {
        return new CoordinatorStore();
    }
}
