package com.elr.gateway.service;

import com.elr.gateway.entity.ServiceInstance;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestTemplate;
import org.springframework.http.ResponseEntity;

import java.util.List;

@Component
public class HealthChecker {
    private final RegistryFactory registryFactory;
    private final RestTemplate restTemplate;
    
    @Autowired
    public HealthChecker(RegistryFactory registryFactory) {
        this.registryFactory = registryFactory;
        this.restTemplate = new RestTemplate();
    }
    
    @Scheduled(fixedRate = 30000) // 30秒检查一次
    public void healthCheck() {
        ServiceRegistry registry = registryFactory.getServiceRegistry();
        List<String> serviceNames = registry.getServiceNames();
        
        for (String serviceName : serviceNames) {
            List<ServiceInstance> instances = registry.getInstances(serviceName);
            for (ServiceInstance instance : instances) {
                boolean isHealthy = checkHealth(instance);
                instance.setHealthy(isHealthy);
            }
        }
    }
    
    private boolean checkHealth(ServiceInstance instance) {
        try {
            String url = "http://" + instance.getIp() + ":" + instance.getPort() + instance.getHealthCheckUrl();
            ResponseEntity<String> response = restTemplate.getForEntity(url, String.class);
            return response.getStatusCode().is2xxSuccessful();
        } catch (Exception e) {
            return false;
        }
    }
}