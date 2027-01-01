package com.elr.gateway.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.annotation.JsonInclude.Include;
import com.elr.gateway.entity.ServiceInstance;
import com.elr.gateway.persistence.DatabaseManager;
import com.elr.gateway.utils.LocalServiceInstancePersistence;
import org.springframework.stereotype.Service;

import javax.annotation.PostConstruct;
import javax.annotation.PreDestroy;
import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.stream.Collectors;

@Service
public class LightweightServiceRegistry implements ServiceRegistry {
    private final ConcurrentHashMap<String, List<ServiceInstance>> serviceMap = new ConcurrentHashMap<>();
    private final AtomicInteger nextIndex = new AtomicInteger(0);
    private final String PERSISTENCE_FILE = "service-registry.json";
    private final ObjectMapper objectMapper = new ObjectMapper();
    private final LocalServiceInstancePersistence localPersistence = new LocalServiceInstancePersistence();
    
    public LightweightServiceRegistry() {
        // 配置objectMapper，确保正确处理UTF-8编码
        objectMapper.setSerializationInclusion(Include.NON_NULL);
        // 确保使用UTF-8编码
        objectMapper.setDefaultPrettyPrinter(new com.fasterxml.jackson.core.util.DefaultPrettyPrinter());
    }
    private final ScheduledExecutorService scheduler = Executors.newSingleThreadScheduledExecutor();
    
    @PostConstruct
    public void init() {
        // 初始化本地持久化
        localPersistence.init();
        // 从本地持久化加载服务实例
        loadInstancesFromLocal();
        // 从文件加载服务实例
        loadFromFile();
        // 启动定期持久化任务
        scheduler.scheduleAtFixedRate(this::persistToFile, 1, 5, TimeUnit.MINUTES);
        
        // 自动创建gateway-admin-service服务实例（如果不存在）
        ensureAdminServiceExists();
    }
    
    private void ensureAdminServiceExists() {
        // 检查gateway-admin-service是否已存在
        List<ServiceInstance> adminInstances = getInstances("gateway-admin-service");
        if (adminInstances == null || adminInstances.isEmpty()) {
            // 创建gateway-admin-service服务实例
            ServiceInstance adminInstance = new ServiceInstance();
            adminInstance.setServiceId("gateway-admin-service-XG-20260422192700-0001");
            adminInstance.setServiceName("gateway-admin-service");
            adminInstance.setIp("localhost");
            adminInstance.setPort(8080);
            adminInstance.setHealthCheckUrl("/health");
            adminInstance.setLastHeartbeat(System.currentTimeMillis());
            adminInstance.setHealthy(true);
            adminInstance.setRegisterTime(System.currentTimeMillis());
            
            // 注册服务实例
            register(adminInstance);
            System.out.println("自动创建了gateway-admin-service服务实例");
        }
    }
    
    @PreDestroy
    public void destroy() {
        // 关闭定时任务
        scheduler.shutdown();
        // 最后持久化一次
        persistToFile();
    }
    
    @Override
    public void register(ServiceInstance instance) {
        serviceMap.computeIfAbsent(instance.getServiceId(), k -> new ArrayList<>())
                .add(instance);
        // 注册后立即持久化
        persistToFile();
        // 更新数据库
        updateServiceInDatabase(instance, "REGISTERED");
    }
    
    @Override
    public void heartbeat(String serviceId, String serviceName) {
        List<ServiceInstance> instances = serviceMap.get(serviceId);
        if (instances != null) {
            for (ServiceInstance instance : instances) {
                if (serviceId.equals(instance.getServiceId())) {
                    instance.setLastHeartbeat(System.currentTimeMillis());
                    break;
                }
            }
        }
    }
    
    @Override
    public List<ServiceInstance> getInstances(String serviceId) {
        return serviceMap.getOrDefault(serviceId, Collections.emptyList());
    }
    
    @Override
    public ServiceInstance selectInstance(String serviceId) {
        List<ServiceInstance> instances = getInstances(serviceId);
        List<ServiceInstance> healthyInstances = instances.stream()
                .filter(ServiceInstance::isHealthy)
                .collect(java.util.stream.Collectors.toList());
        
        if (healthyInstances.isEmpty()) {
            throw new RuntimeException("No healthy instances for service: " + serviceId);
        }
        
        // 轮询策略
        return healthyInstances.get(nextIndex.getAndIncrement() % healthyInstances.size());
    }
    
    @Override
    public void unregister(String serviceId, String serviceName) {
        // 不允许注销gateway-admin-service
        if (serviceId.contains("gateway-admin-service") || serviceName.contains("gateway-admin-service")) {
            System.out.println("不允许注销gateway-admin-service服务");
            return;
        }
        
        // 尝试使用服务ID作为键查找服务
        List<ServiceInstance> instances = serviceMap.get(serviceId);
        
        // 如果找不到，尝试使用服务名称作为键查找服务（兼容旧数据）
        if (instances == null || instances.isEmpty()) {
            instances = serviceMap.get(serviceName);
        }
        
        if (instances != null) {
            instances.removeIf(instance -> serviceId.equals(instance.getServiceId()));
            if (instances.isEmpty()) {
                // 同时尝试从serviceMap中移除服务ID和服务名称作为键的条目（兼容旧数据）
                serviceMap.remove(serviceId);
                serviceMap.remove(serviceName);
            }
            // 注销后立即持久化
            persistToFile();
            // 更新数据库
            updateServiceStatusInDatabase(serviceId, "UNREGISTERED");
        }
    }

    @Override
    public List<String> getServiceNames() {
        return new ArrayList<>(serviceMap.keySet());
    }
    
    private void loadFromFile() {
        try {
            File file = new File(PERSISTENCE_FILE);
            if (file.exists()) {
                // 使用UTF-8编码读取文件
                try (InputStreamReader reader = new InputStreamReader(new FileInputStream(file), StandardCharsets.UTF_8)) {
                    Map<String, List<ServiceInstance>> loadedMap = objectMapper.readValue(reader, objectMapper.getTypeFactory().constructMapType(Map.class, String.class, List.class));
                    for (Map.Entry<String, List<ServiceInstance>> entry : loadedMap.entrySet()) {
                        serviceMap.put(entry.getKey(), entry.getValue());
                    }
                }
            }
        } catch (IOException e) {
            e.printStackTrace();
        }
    }
    
    private void persistToFile() {
        try {
            File file = new File(PERSISTENCE_FILE);
            // 使用UTF-8编码写入文件
            String jsonString = objectMapper.writeValueAsString(serviceMap);
            try (OutputStreamWriter writer = new OutputStreamWriter(new FileOutputStream(file), StandardCharsets.UTF_8)) {
                writer.write(jsonString);
            }
        } catch (IOException e) {
            e.printStackTrace();
        }
    }
    
    private void updateServiceInDatabase(ServiceInstance instance, String status) {
        try {
            String checkSql = "SELECT COUNT(*) FROM gateway_services WHERE service_id = ?";
            boolean exists;
            try (var rs = DatabaseManager.executeQuery(checkSql, instance.getServiceId())) {
                exists = rs.next() && rs.getInt(1) > 0;
            }

            if (exists) {
                String updateSql = "UPDATE gateway_services SET service_name = ?, service_desc = ?, service_url = ?, service_port = ?, status = ?, update_time = CURRENT_TIMESTAMP WHERE service_id = ?";
                DatabaseManager.executeUpdate(updateSql,
                        instance.getServiceName(),
                        "服务实例: " + instance.getServiceId(),
                        instance.getIp() + ":" + instance.getPort(),
                        instance.getPort(),
                        status,
                        instance.getServiceId());
            } else {
                String insertSql = "INSERT INTO gateway_services (service_id, service_name, service_desc, service_url, service_port, protocol, status, create_time, update_time) VALUES (?, ?, ?, ?, ?, 'HTTP', ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)";
                DatabaseManager.executeUpdate(insertSql,
                        instance.getServiceId(),
                        instance.getServiceName(),
                        "服务实例: " + instance.getServiceId(),
                        instance.getIp() + ":" + instance.getPort(),
                        instance.getPort(),
                        status);
            }
        } catch (Exception e) {
            e.printStackTrace();
        }
    }
    
    private void updateServiceStatusInDatabase(String serviceId, String status) {
        try {
            String updateSql = "UPDATE gateway_services SET status = ?, update_time = CURRENT_TIMESTAMP WHERE service_id = ?";
            DatabaseManager.executeUpdate(updateSql, status, serviceId);
        } catch (Exception e) {
            e.printStackTrace();
        }
    }
    
    @Override
    public void startInstance(String serviceId, String serviceName) {
        List<ServiceInstance> instances = serviceMap.get(serviceId);
        if (instances != null) {
            for (ServiceInstance instance : instances) {
                if (serviceId.equals(instance.getServiceId())) {
                    instance.setHealthy(true);
                    instance.setLastHeartbeat(System.currentTimeMillis());
                    break;
                }
            }
        }
        persistToFile();
        saveInstancesToLocal();
        updateServiceStatusInDatabase(serviceId, "RUNNING");
    }
    
    @Override
    public void stopInstance(String serviceId, String serviceName) {
        List<ServiceInstance> instances = serviceMap.get(serviceId);
        if (instances != null) {
            for (ServiceInstance instance : instances) {
                if (serviceId.equals(instance.getServiceId())) {
                    instance.setHealthy(false);
                    break;
                }
            }
        }
        persistToFile();
        saveInstancesToLocal();
        updateServiceStatusInDatabase(serviceId, "STOPPED");
    }
    
    @Override
    public void updateInstanceConfig(String serviceId, Integer maxAccessCount, Integer concurrency) {
        List<ServiceInstance> instances = serviceMap.get(serviceId);
        if (instances != null) {
            for (ServiceInstance instance : instances) {
                if (serviceId.equals(instance.getServiceId())) {
                    if (maxAccessCount != null) {
                        instance.setMaxAccessCount(maxAccessCount);
                    }
                    if (concurrency != null) {
                        instance.setConcurrency(concurrency);
                    }
                    break;
                }
            }
        }
        persistToFile();
        saveInstancesToLocal();
    }
    
    @Override
    public boolean canDeleteService(String serviceId) {
        // 不允许删除gateway-admin-service
        if (serviceId.contains("gateway-admin-service")) {
            return false;
        }
        
        // 检查是否有注册的服务实例
        List<ServiceInstance> instances = serviceMap.get(serviceId);
        if (instances != null && !instances.isEmpty()) {
            return false;
        }
        
        // 检查本地持久化中是否有该服务的实例
        return !localPersistence.exists(serviceId);
    }
    
    @Override
    public void loadInstancesFromLocal() {
        try {
            List<ServiceInstance> instances = localPersistence.loadInstances();
            for (ServiceInstance instance : instances) {
                register(instance);
            }
        } catch (Exception e) {
            e.printStackTrace();
        }
    }
    
    @Override
    public void saveInstancesToLocal() {
        try {
            List<ServiceInstance> allInstances = new ArrayList<>();
            for (List<ServiceInstance> instances : serviceMap.values()) {
                allInstances.addAll(instances);
            }
            localPersistence.saveInstances(allInstances);
        } catch (Exception e) {
            e.printStackTrace();
        }
    }
}