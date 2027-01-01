package com.elr.gateway.service;

import com.elr.gateway.config.NacosDetector;
import com.elr.gateway.entity.RegistryConfig;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

@Service
public class RegistryFactory {
    private final NacosDetector nacosDetector;
    private ServiceRegistry serviceRegistry;
    
    @Autowired
    public RegistryFactory(NacosDetector nacosDetector) {
        this.nacosDetector = nacosDetector;
        initRegistry();
    }
    
    public void initRegistry() {
        // 从数据库读取配置
        RegistryConfig config = getRegistryConfig();
        
        if ("NACOS".equals(config.getRegistryType()) && nacosDetector.isNacosAvailable()) {
            // 使用 Nacos
            serviceRegistry = new NacosServiceRegistry(config.getNacosUrl());
        } else {
            // 使用轻量级方案
            serviceRegistry = new LightweightServiceRegistry();
        }
    }
    
    public ServiceRegistry getServiceRegistry() {
        return serviceRegistry;
    }
    
    public void switchRegistry(String registryType, String nacosUrl) {
        // 切换服务注册方案
        if ("NACOS".equals(registryType) && nacosDetector.isNacosAvailable()) {
            serviceRegistry = new NacosServiceRegistry(nacosUrl);
        } else {
            serviceRegistry = new LightweightServiceRegistry();
        }
    }

    private RegistryConfig getRegistryConfig() {
        // 从数据库读取配置，这里返回默认配置
        RegistryConfig config = new RegistryConfig();
        config.setId("1");
        config.setRegistryType("LIGHTWEIGHT");
        config.setEnabled(true);
        return config;
    }
}