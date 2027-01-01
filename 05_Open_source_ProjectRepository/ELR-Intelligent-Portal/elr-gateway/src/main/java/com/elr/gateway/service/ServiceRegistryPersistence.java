package com.elr.gateway.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.elr.gateway.entity.ServiceInstance;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

@Component
public class ServiceRegistryPersistence {
    private final RegistryFactory registryFactory;
    private final ObjectMapper objectMapper;
    private final String persistenceFile = "service-registry.json";
    
    @Autowired
    public ServiceRegistryPersistence(RegistryFactory registryFactory) {
        this.registryFactory = registryFactory;
        this.objectMapper = new ObjectMapper();
        loadFromFile();
    }
    
    @Scheduled(fixedRate = 60000) // 1分钟持久化一次
    public void persistToFile() {
        try {
            ServiceRegistry registry = registryFactory.getServiceRegistry();
            List<String> serviceNames = registry.getServiceNames();
            Map<String, List<ServiceInstance>> serviceMap = new ConcurrentHashMap<>();
            
            for (String serviceName : serviceNames) {
                serviceMap.put(serviceName, registry.getInstances(serviceName));
            }
            
            objectMapper.writeValue(new File(persistenceFile), serviceMap);
        } catch (IOException e) {
            e.printStackTrace();
        }
    }
    
    private void loadFromFile() {
        try {
            File file = new File(persistenceFile);
            if (file.exists()) {
                // 简化处理，实际项目中需要使用TypeReference来正确反序列化
                System.out.println("Loading service registry from file: " + persistenceFile);
            }
        } catch (Exception e) {
            e.printStackTrace();
        }
    }
}