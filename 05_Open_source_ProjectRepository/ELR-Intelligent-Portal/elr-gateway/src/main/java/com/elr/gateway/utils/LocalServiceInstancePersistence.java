package com.elr.gateway.utils;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.elr.gateway.entity.ServiceInstance;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;

/**
 * 服务实例本地持久化管理类
 * 用于管理服务实例的本地JSON文件存储
 */
public class LocalServiceInstancePersistence {

    private static final Logger log = LoggerFactory.getLogger(LocalServiceInstancePersistence.class);
    private static final ObjectMapper objectMapper = new ObjectMapper();
    
    private String localFilePath = "config/gateway-service-instances.json";
    private boolean encryptEnabled = false;
    
    private final List<ServiceInstance> serviceInstances = new CopyOnWriteArrayList<>();
    
    /**
     * 初始化
     */
    public void init() {
        try {
            loadInstances();
            log.info("服务实例本地持久化初始化成功: {}", localFilePath);
        } catch (Exception e) {
            log.warn("服务实例本地持久化初始化失败: {}", e.getMessage());
        }
    }
    
    /**
     * 从本地文件加载服务实例
     */
    public List<ServiceInstance> loadInstances() {
        try {
            File file = new File(localFilePath);
            if (file.exists()) {
                String content = readFile(file);
                if (encryptEnabled) {
                    content = GatewayEncryptUtil.decrypt(content);
                }
                List<ServiceInstance> instances = objectMapper.readValue(content, new TypeReference<List<ServiceInstance>>() {});
                serviceInstances.clear();
                serviceInstances.addAll(instances);
                log.info("从本地文件加载服务实例成功: {} 个实例", instances.size());
                return instances;
            } else {
                log.info("服务实例文件不存在，使用空列表");
                return new ArrayList<>();
            }
        } catch (Exception e) {
            log.error("加载服务实例失败: {}", e.getMessage());
            return new ArrayList<>();
        }
    }
    
    /**
     * 保存服务实例到本地文件
     */
    public void saveInstances(List<ServiceInstance> instances) {
        try {
            String content = objectMapper.writeValueAsString(instances);
            if (encryptEnabled) {
                content = GatewayEncryptUtil.encrypt(content);
            }
            writeFile(new File(localFilePath), content);
            serviceInstances.clear();
            serviceInstances.addAll(instances);
            log.info("服务实例保存成功: {} 个实例", instances.size());
        } catch (Exception e) {
            log.error("保存服务实例失败: {}", e.getMessage());
        }
    }
    
    /**
     * 读取文件内容
     */
    private String readFile(File file) throws IOException {
        try (java.io.FileReader reader = new java.io.FileReader(file, java.nio.charset.StandardCharsets.UTF_8)) {
            java.io.StringWriter writer = new java.io.StringWriter();
            char[] buffer = new char[1024];
            int read;
            while ((read = reader.read(buffer)) != -1) {
                writer.write(buffer, 0, read);
            }
            return writer.toString();
        }
    }
    
    /**
     * 写入文件内容
     */
    private void writeFile(File file, String content) throws IOException {
        // 确保父目录存在
        java.io.File parentDir = file.getParentFile();
        if (parentDir != null && !parentDir.exists()) {
            parentDir.mkdirs();
        }
        try (java.io.FileWriter writer = new java.io.FileWriter(file, java.nio.charset.StandardCharsets.UTF_8)) {
            writer.write(content);
        }
    }
    
    /**
     * 注册服务实例
     */
    public void registerInstance(ServiceInstance instance) {
        try {
            List<ServiceInstance> instances = loadInstances();
            // 检查是否已存在
            boolean exists = instances.stream()
                    .anyMatch(i -> i.getServiceId().equals(instance.getServiceId()));
            if (!exists) {
                instances.add(instance);
                saveInstances(instances);
                log.info("服务实例注册成功: {}", instance.getServiceId());
            } else {
                log.warn("服务实例已存在: {}", instance.getServiceId());
            }
        } catch (Exception e) {
            log.error("注册服务实例失败: {}", e.getMessage());
        }
    }
    
    /**
     * 注销服务实例
     */
    public void unregisterInstance(String serviceId) {
        try {
            List<ServiceInstance> instances = loadInstances();
            boolean removed = instances.removeIf(i -> i.getServiceId().equals(serviceId));
            if (removed) {
                saveInstances(instances);
                log.info("服务实例注销成功: {}", serviceId);
            } else {
                log.warn("服务实例不存在: {}", serviceId);
            }
        } catch (Exception e) {
            log.error("注销服务实例失败: {}", e.getMessage());
        }
    }
    
    /**
     * 获取所有服务实例
     */
    public List<ServiceInstance> getInstances() {
        return new ArrayList<>(serviceInstances);
    }
    
    /**
     * 根据服务ID获取服务实例
     */
    public ServiceInstance getInstance(String serviceId) {
        return serviceInstances.stream()
                .filter(i -> i.getServiceId().equals(serviceId))
                .findFirst()
                .orElse(null);
    }
    
    /**
     * 检查服务实例是否存在
     */
    public boolean exists(String serviceId) {
        return serviceInstances.stream()
                .anyMatch(i -> i.getServiceId().equals(serviceId));
    }
    
    // Getters and Setters
    public String getLocalFilePath() {
        return localFilePath;
    }
    
    public void setLocalFilePath(String localFilePath) {
        this.localFilePath = localFilePath;
    }
    
    public boolean isEncryptEnabled() {
        return encryptEnabled;
    }
    
    public void setEncryptEnabled(boolean encryptEnabled) {
        this.encryptEnabled = encryptEnabled;
    }
}
