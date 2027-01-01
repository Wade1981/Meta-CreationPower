package com.elr.nginx.config;

import jakarta.annotation.PostConstruct;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

/**
 * 启动时校验配置。
 *
 * <p>非法配置直接让进程启动失败，避免"带病上线"。</p>
 */
@Component
public class ElrNginxPropertiesValidator {

    private static final Logger log = LoggerFactory.getLogger(ElrNginxPropertiesValidator.class);

    private final ElrNginxProperties properties;

    public ElrNginxPropertiesValidator(ElrNginxProperties properties) {
        this.properties = properties;
    }

    @PostConstruct
    public void validate() {
        properties.validate();
        log.info("配置校验通过");
    }
}
