package com.elr.gateway.config;

import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.annotation.PostConstruct;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import java.io.File;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.Map;

@Component
public class GatewayInfoConfig {

    private static final Logger log = LoggerFactory.getLogger(GatewayInfoConfig.class);

    private static final String CONFIG_FILE_PATH = "config/gateway-info.json";

    private boolean nacosEnabled = false;
    private boolean remoteDatabaseEnabled = false;

    @PostConstruct
    public void init() {
        loadConfig();
    }

    private void loadConfig() {
        ObjectMapper mapper = new ObjectMapper();
        try {
            File configFile = new File(CONFIG_FILE_PATH);
            if (configFile.exists()) {
                try (InputStreamReader reader = new InputStreamReader(
                        new java.io.FileInputStream(configFile), StandardCharsets.UTF_8)) {
                    Map<String, Object> config = mapper.readValue(reader, Map.class);

                    Map<String, Object> gateway = (Map<String, Object>) config.get("gateway");
                    if (gateway != null) {
                        Map<String, Object> nacos = (Map<String, Object>) gateway.get("nacos");
                        if (nacos != null) {
                            nacosEnabled = Boolean.TRUE.equals(nacos.get("enabled"));
                        }

                        Map<String, Object> remoteDatabase = (Map<String, Object>) gateway.get("remoteDatabase");
                        if (remoteDatabase != null) {
                            remoteDatabaseEnabled = Boolean.TRUE.equals(remoteDatabase.get("enabled"));
                        }
                    }

                    log.info("网关配置加载成功: nacosEnabled={}, remoteDatabaseEnabled={}",
                            nacosEnabled, remoteDatabaseEnabled);
                }
            } else {
                log.info("网关配置文件不存在，使用默认配置: nacosEnabled={}, remoteDatabaseEnabled={}",
                        nacosEnabled, remoteDatabaseEnabled);
            }
        } catch (Exception e) {
            log.warn("加载网关配置文件失败，使用默认配置: {}", e.getMessage());
        }
    }

    public boolean isNacosEnabled() {
        return nacosEnabled;
    }

    public boolean isRemoteDatabaseEnabled() {
        return remoteDatabaseEnabled;
    }
}
